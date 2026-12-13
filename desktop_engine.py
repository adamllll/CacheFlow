"""CacheFlow application state. All filesystem operations stay on the desktop side."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import math
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Event, Lock, RLock, Thread
from uuid import uuid4

import batch
import management
import releases
import recover as core
import showcase
import timeline

CREATE = subprocess.CREATE_NO_WINDOW


def transcode(args, stop):
    with subprocess.Popen(batch.ffmpeg() + args, creationflags=CREATE,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as proc:
        while proc.poll() is None:
            if stop.wait(.2):
                proc.terminate()
                raise InterruptedError("已取消")
        if proc.returncode:
            raise ValueError("视频处理失败，请检查分片是否完整")


@contextmanager
def source_file(items, key, saved, meta, start=None):
    if saved:
        if management.identity(saved[0]) != saved[1]:
            raise ValueError("导出文件已变化，请重新扫描")
        yield saved[0]
        return
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "source.mp4"
        needed = items
        if start is not None and meta.get("points"):
            # Include the preceding keyframe and enough bytes for a preview window.
            key_time = max((t for t in meta["sync"] if t <= start), default=0)
            left = max((a for a,t in meta["points"] if t <= key_time), default=0)
            right = next((a for a,t in meta["points"] if t >= start+20), meta["end"])
            if right:
                needed = {n:e for n,e in items.items() if not n or
                          left//core.SLICE <= n <= right//core.SLICE+2}
        with source.open("w+b") as stream:
            spans = []
            core.collect(stream, needed, key, spans, set())
            if not spans or spans[0][0]:
                raise ValueError("缺少文件头，请重新扫描")
            if meta.get("end"):
                stream.truncate(meta["end"])
        yield source


def movie_clip(items, key, saved, meta, start):
    if not math.isfinite(start) or not 0 <= start < meta["duration"]:
        raise ValueError("无效预览位置")
    stop = min(start+15, meta["duration"])
    if not saved and meta["end"]:
        segment = next((s for s in timeline.intervals(meta)
                        if s["type"]=="cached" and s["start"] <= start < s["end"]), None)
        if not segment:
            raise ValueError("当前时间点缺片")
        stop = min(stop, segment["end"])
    with source_file(items, key, saved, meta, start) as source:
        # WebView2 may lack HEVC. Only the in-memory player preview is transcoded.
        cmd = batch.ffmpeg() + ["-ss", str(start), "-i", str(source), "-t", str(stop-start),
              "-map", "0:v:0", "-map", "0:a:0?", "-vf", "scale=854:480:force_original_aspect_ratio=decrease:force_divisible_by=2",
              "-c:v", "libx264", "-threads", "3", "-preset", "veryfast", "-crf", "24",
              "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
              "-movflags", "frag_keyframe+empty_moov+default_base_moof", "-f", "mp4", "pipe:1"]
        result = subprocess.run(cmd, capture_output=True, creationflags=CREATE, timeout=40)
        if result.returncode or len(result.stdout) < 1500:
            raise ValueError("此处缺少可解码的关键帧，请换一个时间点")
        return result.stdout


def merge_clips(source, folder, meta, ids, stop):
    segments = [s for s in timeline.intervals(meta) if s["type"]=="cached" and s["id"] in ids]
    if not segments or len(segments) != len(ids):
        raise ValueError("片段已变化，请重新选择")
    parts = []
    for i, segment in enumerate(segments):
        start, end = segment["start"], segment["end"]
        if start and meta["sync"]:
            start = next((t for t in meta["sync"] if t >= start + .1), end)
        if end < meta["duration"]:
            end -= .25
        if end-start <= .1:
            raise ValueError("所选片段缺少可独立播放的关键帧")
        part = folder / f"clip{i}.mp4"
        transcode(["-ss", str(start), "-i", str(source), "-t", str(end-start),
                   "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-avoid_negative_ts",
                   "make_zero", "-abort_on", "empty_output", str(part)], stop)
        parts.append(f"file '{part.name}'\n")
    playlist = folder / "clips.txt"
    playlist.write_text("".join(parts), encoding="ascii")
    return ["-f", "concat", "-safe", "1", "-i", str(playlist)]


class Library:
    def __init__(self, demo=True):
        self.demo = demo
        self.completed = set()
        self.removed = set()
        self.set_destination()
        self.lock = RLock()
        self.preview_lock = Lock()
        self.workers = ThreadPoolExecutor(max_workers=2)
        self.jobs = {}
        self.rows = {}
        self.media = {}
        self.groups = {}
        self.saved = {}
        self.key = None
        self.generation = 0

    def set_destination(self):
        if self.demo:
            core.DEST = showcase.HOME / "exports"
            core.DEST.mkdir(parents=True, exist_ok=True)
        else:
            core.DEST = management.destination()
            if core.DEST == management.DEFAULT:
                core.DEST.mkdir(parents=True, exist_ok=True)

    def close(self):
        for job in list(self.jobs.values()):
            job["stop"].set()
        self.workers.shutdown(wait=True)

    def running(self):
        return any(not j["finished"] for j in self.jobs.values())

    def scan(self):
        with self.lock:
            if self.demo:
                self.key = None
                self.rows, self.media, self.groups, self.saved = showcase.catalog(self.completed, self.removed)
                self.generation += 1
                return dict(videos=list(self.rows.values()), generation=self.generation, demo=True,
                            source="风景样片 · 独立展示库", destination=str(core.DEST),
                            warning="" if self.rows else "当前没有样片，可重新打开应用或切换至个人库。")
            warning = ""
            try:
                key = core.load_local_key()
                groups = core.scan(key)
            except (OSError, ValueError):
                key, groups = None, {}
                warning = "缓存暂时无法读取，当前仅显示导出文件。"
            catalog, saved = management.library(groups, key)
            rows, media = {}, {}
            for stamp, tag, _, duration in catalog:
                row, meta = timeline.index_row(tag, stamp, duration, groups.get(tag, {}), key, saved.get(tag))
                rows[tag], media[tag] = row, meta
            self.key, self.groups, self.saved = key, groups, saved
            self.rows, self.media = rows, media
            self.generation += 1
            return dict(videos=list(rows.values()), generation=self.generation, demo=False,
                        hidden=bool(management.hidden()),
                        source=str(core.CACHE), destination=str(core.DEST), warning=warning)

    def check(self, request):
        if request.get("generation") != self.generation:
            raise ValueError("列表已更新，请重新选择")
        tags = list(dict.fromkeys(request.get("ids", [])))
        if not tags or any(t not in self.rows for t in tags):
            raise ValueError("所选视频已失效")
        return tags

    def preview(self, request, thumb):
        with self.preview_lock:
            with self.lock:
                tag = self.check(request)[0]
                items, saved = self.groups.get(tag, {}), self.saved.get(tag)
                meta, key = self.media[tag], self.key
            if thumb:
                data = batch.preview(items, key, saved[0] if saved else None, width=512)
                return "data:image/jpeg;base64,"+base64.b64encode(data).decode() if data else ""
            return movie_clip(items, key, saved, meta, float(request["start"]))

    def dispatch(self, req):
        action = req["action"]
        if action == "about":
            return {"version": releases.VERSION}
        if action == "check_update":
            return releases.check()
        if action == "open_release":
            return releases.open_page(req["tag"])
        if action == "notices":
            os.startfile(releases.notice_path())
            return
        if action == "scan":
            return self.scan()
        if action == "thumb":
            return self.preview(req, True)
        with self.lock:
            if action == "tasks":
                return [dict(j["view"]) for j in reversed(self.jobs.values())]
            if action == "stop":
                self.jobs[req["id"]]["stop"].set()
                return
            if action == "clear":
                self.jobs = {k:v for k,v in self.jobs.items() if not v["finished"]}
                return
            if action == "folder":
                os.startfile(core.DEST)
                return
            if action in ("destination", "source", "cache", "trash", "mode", "hide", "restore") and self.running():
                raise ValueError("请先停止或完成当前任务")
            if action == "mode":
                self.demo = req.get("demo") is not False
                self.set_destination()
                self.jobs.clear()
                return self.scan()
            if self.demo and action in ("source","destination","restore","hide"):
                raise ValueError("展示模式使用独立样片目录")
            if action == "restore":
                management.set_hidden(set())
                return self.scan()
            if action == "destination":
                management.choose(req["folder"])
                return self.scan()
            if action == "source":
                folder = Path(req["folder"]).resolve(strict=True)
                if folder.name != "media_cache" or not (folder/"version").is_file() or not (folder.parent.parent/"key_datas").is_file():
                    raise ValueError("请选择 Telegram 的 tdata/user_data/media_cache 文件夹")
                core.CACHE, core.TDATA = folder, folder.parent.parent
                return self.scan()
            tags = self.check(req)
            if action == "hide":
                from hashlib import sha256
                aliases = {sha256(self.saved[tag][0].name.encode()).hexdigest()[:16]
                           for tag in tags if tag in self.saved}
                management.set_hidden(management.hidden() | set(tags) | aliases)
                self.jobs = {k:v for k,v in self.jobs.items() if v["view"]["videoId"] not in tags}
                return self.scan()
            if action == "locate":
                path = self.saved[tags[0]][0]
                subprocess.Popen(["explorer.exe", "/select,", str(path)])
            elif action == "open":
                path, expected = self.saved[tags[0]]
                if management.identity(path) != expected:
                    raise ValueError("文件已变化，请重新扫描")
                os.startfile(path)
            elif action == "cache":
                if self.demo:
                    self.removed.update(tags)
                else:
                    management.clear_cache(self.key, {t:self.groups[t] for t in tags})
            elif action == "trash":
                for tag in tags:
                    management.trash_export(*self.saved[tag])
            elif action == "start":
                return self.start(tags, req)
            else:
                raise ValueError("操作无效")

    def start(self, tags, req):
        fmt = req.get("format","MP4").lower()
        if fmt not in ("mp4","mkv"):
            raise ValueError("导出格式无效")
        clips = req.get("clips", [])
        if clips and len(tags)!=1:
            raise ValueError("请一次选择一个视频的片段")
        started = 0
        for tag in tags:
            if any(j["view"]["videoId"]==tag and not j["finished"] for j in self.jobs.values()):
                continue
            if not clips and tag in self.saved and self.saved[tag][0].suffix.lower()=="."+fmt:
                continue
            if not clips and tag not in self.saved and not self.groups.get(tag):
                continue
            jid = uuid4().hex
            kind = "片段合并" if clips else ("补片后导出" if tag not in self.saved and not self.rows[tag]["complete"] else "导出")
            view = dict(id=jid, videoId=tag, title=self.rows[tag]["title"], kind=kind+" "+fmt.upper(),
                        detail="排队中", progress=0, status="running")
            job = dict(view=view, stop=Event(), finished=False)
            self.jobs[jid] = job
            args = (job, tag, fmt, clips, self.groups.get(tag,{}), self.key, self.saved.get(tag), self.media[tag])
            Thread(target=self.process, args=args).start()
            started += 1
        return started

    def process(self, job, tag, fmt, clips, items, key, saved, meta):
        view, stop = job["view"], job["stop"]
        name = f"Telegram-{tag}" + (f"-clips-{view['id'][:6]}" if clips else "")
        target = core.DEST / f"{name}.{fmt}"
        try:
            if target.exists():
                raise FileExistsError("目标已存在，跳过")
            with tempfile.TemporaryDirectory(dir=core.DEST, prefix=".tg-") as directory:
                folder = Path(directory)
                source = folder / "assembling.mp4"
                if saved and not clips:
                    if management.identity(saved[0]) != saved[1]:
                        raise ValueError("文件已变化，请重新扫描")
                    source = saved[0]
                else:
                    spans, done = [], set()
                    with source.open("w+b") as stream:
                        while not stop.is_set():
                            view.update(detail="正在校验并合并缓存")
                            core.collect(stream, items, key, spans, done, stop)
                            end = core.mp4_end(stream, spans)
                            if clips:
                                if not end or spans != meta["spans"]:
                                    raise ValueError("缓存范围已变化，请重新扫描后再选择片段")
                                stream.truncate(end)
                                break
                            if end and spans == [(0,end)]:
                                break
                            total = sum(b-a for a,b in spans)
                            pct = min(99, int(total*100/end)) if end else 0
                            view.update(status="watching", progress=pct, cachedMB=total/timeline.MB,
                                        detail=f"已收集 {total/timeline.MB:.1f} MiB，等待 Telegram 播放补片",
                                        segments=timeline.intervals(meta,spans) if meta.get("end") else [])
                            if stop.wait(3):
                                break
                            if self.demo:
                                items = {0:showcase.Sample(items[0].path, [])}
                                self.completed.add(tag)
                            else:
                                items = core.scan(key).get(tag,{})
                if stop.is_set():
                    raise InterruptedError()
                view.update(status="running", progress=99, detail="正在封装及逐帧验证")
                result = self.workers.submit(self.finish, source, target, folder, meta, clips, stop).result()
                if result!="已保存":
                    raise ValueError(result)
                view.update(status="done", progress=100, detail=str(target))
        except Exception as exc:
            view.update(status="cancelled" if stop.is_set() else "failed",
                        detail="已取消" if stop.is_set() else str(exc))
        finally:
            job["finished"] = True

    @staticmethod
    def finish(source, target, folder, meta, clips, stop):
        if clips or source.suffix.lower()!=target.suffix.lower() or source.parent!=folder:
            inputs = merge_clips(source, folder, meta, clips, stop) if clips else ["-i", str(source)]
            source = folder / ("output" + target.suffix)
            transcode(inputs + ["-map","0:v:0","-map","0:a?","-c","copy",str(source)], stop)
        return batch.verify_and_save(source, target, stop)
