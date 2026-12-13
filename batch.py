"""Local previews and cancellable batch export for the desktop window."""
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
import subprocess
import tempfile

import recover as core


def ffmpeg():
    exe = core.RESOURCES / "media/ffmpeg.exe"
    if not exe.is_file():
        raise FileNotFoundError("缺少 FFmpeg，请按 README 准备媒体资源")
    return [str(exe), "-nostdin", "-v", "error"]


def preview(items, key, saved=None, clip=None, width=160):
    with tempfile.TemporaryDirectory() as folder:
        source = saved or Path(folder) / "preview.mp4"
        if not saved:
            spans = []
            initial = {n: entry for n, entry in items.items() if n < (5 if clip else 2)}
            with source.open("w+b") as stream:
                core.collect(stream, initial, key, spans, set())
            if not spans or spans[0][0]:
                raise ValueError("缺少视频开头，请从头播放后重新扫描")
        if clip:
            # Discard packets crossing the first cache hole, including partial frames.
            limit = spans[0][1]
            subprocess.run(ffmpeg() + ["-i", str(source), "-t", "30", "-map", "0:v:0",
                           "-map", "0:a:0?", "-c", "copy", "-bsf", f"noise=drop='gt(pos+size,{limit})'",
                           "-abort_on", "empty_output", "-movflags", "+faststart", str(clip)],
                           stderr=subprocess.DEVNULL, check=True, timeout=30,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            if clip.stat().st_size < 1024:
                raise ValueError("开头分片不足，请从头播放后重新扫描")
            return
        for timestamp in ("1", "0"):
            result = subprocess.run(
                ffmpeg() + ["-ss", timestamp, "-i", str(source), "-map", "0:v:0",
                            "-frames:v", "1", "-vf", f"scale={width}:{width*9//16}:force_original_aspect_ratio=decrease,"
                            f"pad={width}:{width*9//16}:(ow-iw)/2:(oh-ih)/2,setsar=1", "-c:v", "mjpeg", "-q:v", "3",
                            "-f", "image2pipe", "pipe:1"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode == 0 and result.stdout.startswith(b"\xff\xd8"):
                return result.stdout
    return None


def verify_and_save(path, target, stop):
    if stop.is_set():
        return "已取消"
    command = ffmpeg() + ["-xerror", "-i", str(path), "-map", "0:v:0",
                          "-map", "0:a?", "-f", "null", "-"]
    with subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW,
                          stderr=subprocess.DEVNULL) as process:
        while process.poll() is None:
            if stop.wait(0.25):
                process.terminate()
                return "已取消"
        if process.returncode:
            return "解码检查失败"
    if stop.is_set():
        return "已取消"
    path.rename(target)
    return "已保存"


def export(tags, key, stop, update):
    pending = {}
    for tag in tags:
        target = core.DEST / f"Telegram-{tag}.mp4"
        if target.exists():
            update(tag, "已存在，跳过")
        else:
            pending[tag] = (target, [], set())
    with tempfile.TemporaryDirectory(dir=core.DEST, prefix=".tg-") as folder, \
            ThreadPoolExecutor(max_workers=1) as verifier:
        checking = {}
        while pending or checking:
            if stop.is_set():
                for tag in pending:
                    update(tag, "已取消")
                pending.clear()
            for tag, task in list(checking.items()):
                if task.done():
                    try:
                        update(tag, task.result())
                    except OSError as exc:
                        update(tag, f"保存失败：{exc.strerror}")
                    del checking[tag]
            if not pending:
                if checking:
                    wait(checking.values(), timeout=0.25)
                continue
            groups = core.scan(key)
            for tag, (target, spans, done) in list(pending.items()):
                if stop.is_set():
                    break
                path = Path(folder) / (tag + ".part")
                try:
                    with path.open("r+b" if path.exists() else "w+b") as stream:
                        core.collect(stream, groups.get(tag, {}), key, spans, done, stop)
                        end = core.mp4_end(stream, spans)
                    if end and spans == [(0, end)]:
                        update(tag, "等待或正在校验…")
                        checking[tag] = verifier.submit(verify_and_save, path, target, stop)
                        del pending[tag]
                    else:
                        total = sum(b-a for a, b in spans)
                        first = spans[0][1] if spans and spans[0][0] == 0 else 0
                        progress = f"{100*total/end:.1f}%" if end else f"{total/1048576:.1f} MiB"
                        update(tag, f"{progress}  ·  缺口 {first/1048576:.1f} MiB 处")
                except (OSError, ValueError) as exc:
                    update(tag, f"提取失败：{exc}")
                    del pending[tag]
            if pending:
                stop.wait(3)
