"""Local library discovery and scoped file operations for the desktop window."""
from hashlib import sha256
import os
from pathlib import Path
import re
import tempfile

import recover as core
from send2trash import send2trash


SETTING = core.DATA / "destination.txt"
HIDDEN = core.DATA / "hidden.txt"
DEFAULT = core.DEST
OUTPUT_NAME = re.compile(r"Telegram-([a-f0-9]{16}|\d{8}-\d{4}-Original)\.(?:mp4|mkv)", re.I)


def hidden():
    return core.hidden()


def set_hidden(tags):
    with tempfile.NamedTemporaryFile(dir=HIDDEN.parent, delete=False) as tmp:
        tmp.write("\n".join(sorted(tags)).encode("ascii"))
    Path(tmp.name).replace(HIDDEN)


def destination():
    if SETTING.exists():
        return Path(SETTING.read_text(encoding="utf-8"))
    return DEFAULT


def choose(folder):
    folder = Path(folder).resolve(strict=True)
    if not folder.is_dir() or folder.is_relative_to(core.TDATA.resolve()):
        raise ValueError("请选择 Telegram 数据目录以外的文件夹")
    with tempfile.NamedTemporaryFile(dir=SETTING.parent, delete=False) as tmp:
        tmp.write(str(folder).encode("utf-8"))
    Path(tmp.name).replace(SETTING)
    core.DEST = folder


def identity(path):
    stat = path.stat(follow_symlinks=False)
    if not path.is_file() or stat.st_file_attributes & 0x400:
        raise ValueError("已跳过链接或异常文件")
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def movie_duration(path):
    with path.open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        while stream.tell() + 8 <= size:
            pos = stream.tell()
            header = stream.read(8)
            length = int.from_bytes(header[:4], "big")
            if length == 1:
                length = int.from_bytes(stream.read(8), "big")
            if length < 8 or pos + length > size:
                break
            if header[4:] == b"moov":
                return core.duration([(0, stream.read(min(length, 65536)))])
            stream.seek(pos + length)
    return "--:--:--"


def library(groups, key):
    rows = core.catalog(groups, key)
    saved = {}
    headers = {}
    excluded = hidden()
    for path in sorted(core.DEST.glob("Telegram-*.*"), key=lambda p: len(p.name)):
        match = OUTPUT_NAME.fullmatch(path.name)
        if not match:
            continue
        try:
            info = identity(path)
            tag = match[1].lower()
            if len(tag) != 16:
                # The original manual export predates tag-based names.
                tag = sha256(path.name.encode()).hexdigest()[:16]
                if tag in excluded:
                    continue
                with path.open("rb") as stream:
                    for _, candidate, _, _ in rows:
                        if candidate in saved:
                            continue
                        if candidate not in headers:
                            raw = core.read_entry(groups[candidate][0], key)
                            headers[candidate] = core.blocks(raw, 0)
                        parts = headers[candidate]
                        if max(a+len(b) for a, b in parts) != info[1]:
                            continue
                        for offset, block in parts:
                            stream.seek(offset)
                            if stream.read(len(block)) != block:
                                break
                        else:
                            tag = candidate
                            break
            if tag in saved:
                tag = sha256(path.name.encode()).hexdigest()[:16]
            saved[tag] = path, info
        except (OSError, ValueError):
            continue
    cached = {row[1] for row in rows}
    for tag, (path, (_, size, stamp)) in saved.items():
        if tag not in cached:
            try:
                duration = movie_duration(path) if path.suffix.lower() == ".mp4" else "--:--:--"
                rows.append((stamp, tag, size, duration))
            except OSError:
                continue
    return [row for row in rows if row[1] not in excluded], {
        tag: entry for tag, entry in saved.items() if tag not in excluded
    }


def trash_export(path, expected):
    if (path.parent != core.DEST or not OUTPUT_NAME.fullmatch(path.name)
            or path.resolve().parent != core.DEST.resolve() or identity(path) != expected):
        raise ValueError("文件或目录已变化，请重新扫描")
    send2trash(str(path))
    if path.exists():
        raise OSError("文件仍在原目录，回收站操作未完成")


def clear_cache(key, selected):
    current = core.scan(key)
    root = core.CACHE.resolve()
    targets = []
    for tag, items in selected.items():
        if not items or current.get(tag) != items:
            raise ValueError("缓存已变化，请重新扫描后再选择")
        # Keep the header until last so a partial failure remains discoverable.
        for number in sorted(items, reverse=True):
            entry = items[number]
            path, _, _, stamp = entry
            relative = path.resolve().relative_to(root).as_posix()
            if not re.fullmatch(r"\d+/[0-9a-fA-F]{2}/[0-9a-fA-F]{12}", relative):
                raise ValueError("缓存路径异常")
            info = identity(path)
            if info[2] != stamp:
                raise ValueError("缓存写入中，请重新扫描")
            core.read_entry(entry, key)
            targets.append((path, info))
    for path, info in targets:
        if identity(path) != info:
            raise ValueError("缓存已变化，已停止后续删除")
        path.unlink()
