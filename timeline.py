"""Translate Telegram byte ranges to MP4 video chunk times for the inspector."""
from bisect import bisect_right
from datetime import datetime
import re
import subprocess
import struct
import tempfile

import batch
import recover as core

MB = 1024 * 1024


def boxes(data):
    pos = 0
    while pos + 8 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, pos)
        head = 8
        if size == 1:
            size = struct.unpack_from(">Q", data, pos + 8)[0]
            head = 16
        if size < head or pos + size > len(data):
            break
        yield kind, data[pos + head:pos + size]
        pos += size


def table(box, fmt):
    count = struct.unpack_from(">I", box, 4)[0]
    width = struct.calcsize(fmt)
    if count > 2000000 or 8 + count * width > len(box):
        raise ValueError("MP4 索引长度异常")
    return struct.iter_unpack(fmt, box[8:8 + count * width])


def read_movie(stream):
    stream.seek(0)
    while header := stream.read(8):
        length, kind = struct.unpack(">I4s", header)
        head = 8
        if length == 1:
            length = struct.unpack(">Q", stream.read(8))[0]
            head = 16
        if length < head:
            break
        if kind == b"moov" and length <= 64 * MB:
            return memoryview(stream.read(length - head))
        stream.seek(length - head, 1)
    raise ValueError("缺少 MP4 索引")


def track_info(stream):
    codecs = []
    video = None
    for kind, track in boxes(read_movie(stream)):
        if kind != b"trak":
            continue
        media = dict(boxes(dict(boxes(track))[b"mdia"]))
        handler = bytes(media[b"hdlr"][8:12])
        if handler not in (b"vide", b"soun"):
            continue
        tables = dict(boxes(dict(boxes(media[b"minf"]))[b"stbl"]))
        sample = tables[b"stsd"]
        codec = bytes(sample[12:16]).decode("ascii", "replace")
        codecs.append({"avc1":"H.264", "avc3":"H.264", "hev1":"HEVC",
                       "hvc1":"HEVC", "mp4a":"AAC"}.get(codec, codec))
        if handler != b"vide" or video:
            continue
        width, height = struct.unpack_from(">HH", sample, 40)
        mdhd = media[b"mdhd"]
        rate, ticks = (struct.unpack_from(">IQ", mdhd, 20) if mdhd[0]
                       else struct.unpack_from(">II", mdhd, 12))
        duration = ticks / rate
        if duration <= 0:
            raise ValueError("无效时长")
        offsets = (table(tables[b"stco"], ">I") if b"stco" in tables
                   else table(tables[b"co64"], ">Q"))
        layout = list(table(tables[b"stsc"], ">III"))
        times = list(table(tables[b"stts"], ">II"))
        points = []
        sample_index = elapsed = layout_i = time_i = consumed = 0
        def seconds(frame):
            nonlocal time_i, consumed, elapsed
            while time_i < len(times) and consumed + times[time_i][0] <= frame:
                count, delta = times[time_i]
                consumed += count
                elapsed += delta * count
                time_i += 1
            delta = times[time_i][1] if time_i < len(times) else 0
            return (elapsed + (frame-consumed)*delta) / rate
        for index, (offset,) in enumerate(offsets, 1):
            if layout_i+1 < len(layout) and index >= layout[layout_i+1][0]:
                layout_i += 1
            points.append((offset, seconds(sample_index)))
            sample_index += layout[layout_i][1]
        if not points or any(b[0] <= a[0] for a, b in zip(points, points[1:])):
            raise ValueError("索引顺序异常")
        time_i = consumed = elapsed = 0
        sync = [seconds(n-1) for (n,) in table(tables[b"stss"], ">I")] if b"stss" in tables else []
        video = dict(duration=duration, width=width, height=height,
                     fps=round(sample_index / duration, 2), points=points, sync=sync)
    if not video:
        raise ValueError("未找到视频轨道")
    return dict(video, codec=" · ".join(codecs))


def joined(spans):
    result = []
    for a,b in sorted(spans):
        if result and result[-1][1] >= a:
            result[-1] = (result[-1][0], max(result[-1][1], b))
        else:
            result.append((a,b))
    return result


def matroska(path):
    result = subprocess.run(batch.ffmpeg() + ["-hide_banner", "-v", "info", "-i", str(path)],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=15)
    text = result.stderr.decode("utf-8", "replace")
    duration = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
    video = re.search(r"Video: (\w+).*? (\d+)x(\d+)[, ].*?([\d.]+) fps", text)
    if not duration:
        raise ValueError("无法解析 MKV 时长")
    h, m, s = map(float, duration.groups())
    meta = dict(duration=h*3600 + m*60 + s, codec="MKV")
    if video:
        meta.update(codec=video[1].upper(), width=int(video[2]), height=int(video[3]), fps=float(video[4]))
    return meta


def inspect(items, key):
    """Read the index and sparse chunks only. Full chunks are verified on use."""
    spans = []
    meta = {}
    end = None
    with tempfile.TemporaryFile() as stream:
        for n, entry in sorted(items.items()):
            if n and entry[1] == core.SLICE:
                spans.append(((n-1)*core.SLICE, n*core.SLICE))
                continue
            for offset, block in core.blocks(core.read_entry(entry, key), n):
                spans.append((offset, offset + len(block)))
                if not n:
                    stream.seek(offset)
                    stream.write(block)
        spans = joined(spans)
        if spans:
            end = core.mp4_end(stream, spans)
            meta = track_info(stream)
    return dict(meta, end=end, spans=spans)


def intervals(meta, spans=None):
    spans = meta["spans"] if spans is None else spans
    total = meta["end"]
    duration = meta["duration"]
    points = meta.get("points", [])
    if not spans:
        return []
    def seconds(pos):
        if pos == 0:
            return 0
        if pos == total:
            return duration
        if not points:
            return pos * duration / total
        i = bisect_right(points, (pos, float("inf"))) - 1
        if i < 0:
            return 0
        a, t = points[i]
        b, u = points[i+1] if i+1 < len(points) else (total, duration)
        return min(duration, t+(u-t)*(pos-a)/max(1,b-a))
    pieces = []
    def add(a,b,kind):
        if b <= a:
            return
        start, stop = seconds(a), seconds(b)
        if stop <= start:
            return
        pieces.append(dict(id=f"{kind}-{a}", type=kind, start=start, end=stop,
                           sizeMB=(b-a)/MB, status="missing" if kind=="gap" else "cached"))
    last = 0
    for a,b in spans:
        add(last,a,"gap")
        add(a,b,"cached")
        last = b
    add(last,total,"gap")
    return pieces


def index_row(tag, stamp, duration, items, key, saved):
    path = saved[0] if saved else None
    seconds = 0 if duration.startswith("-") else sum(int(p)*m for p,m in zip(duration.split(":"),(3600,60,1)))
    try:
        meta = inspect(items, key)
    except (OSError, ValueError, KeyError, IndexError, struct.error, ZeroDivisionError):
        meta = dict(spans=[], end=None, duration=seconds)
    if saved and not meta.get("duration"):
        if path.suffix.lower() == ".mkv":
            meta.update(matroska(path))
        else:
            with path.open("rb") as src:
                try:
                    meta.update(track_info(src))
                except (ValueError, KeyError, IndexError, struct.error, ZeroDivisionError):
                    meta["duration"] = seconds
    meta.setdefault("duration", seconds)
    end = meta.get("end")
    size = sum(b-a for a,b in meta["spans"])
    if not items and saved:
        size = saved[1][1]
        meta["spans"] = [(0,size)]
    if not end and saved:
        end = meta["end"] = saved[1][1]
    duration = meta["duration"] or 1
    height = meta.get("height")
    row = dict(id=tag, title=path.stem if path else f"视频 · {tag[:8].upper()}",
               updatedAt=datetime.fromtimestamp(stamp/1e9).strftime("%m-%d %H:%M"),
               updatedTs=stamp//1000000, duration=duration, timeKnown=bool(meta["duration"]),
               totalMB=(end or size)/MB, cachedMB=size/MB,
               resolution=f"{meta['width']}×{height}" if height else "未知分辨率",
               resShort=f"{height}p" if height else "MP4", fps=meta.get("fps","—"),
               codec=meta.get("codec","MP4"), chunks=len(items), exported=bool(saved),
               path=str(path) if path else "", fileMB=saved[1][1]/MB if saved else 0,
               hasCache=bool(items),
               complete=bool(end and meta["spans"]==[(0,end)]),
               indexed=bool(end and meta.get("points")), segments=intervals(meta) if end else [])
    return row, meta
