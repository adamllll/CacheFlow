"""Recover a selected Telegram Desktop MP4 from the local Windows media cache."""
import argparse
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

import xxhash
from third_party import desktop_crypto

DATA = Path(os.environ["LOCALAPPDATA"]) / "TGCacheVideo"
ROOT = Path(__file__).resolve().parent
RESOURCES = ROOT if getattr(sys, "frozen", False) else ROOT / "build" / "assets"
TDATA = Path(os.environ["APPDATA"]) / "Telegram Desktop/tdata"
CACHE = TDATA / "user_data/media_cache"
DEST = Path.home() / "Videos" / "CacheFlow"
PART = 128 * 1024
SLICE = 64 * PART


def load_local_key():
    return desktop_crypto.load_modern_key(desktop_crypto.key_file(TDATA))


def scan(key):
    root = CACHE / str(int.from_bytes((CACHE / "version").read_bytes(), "little"))
    index = desktop_crypto.read_tdef(root / "binlog", key)
    files = {}
    for path in root.glob("??/????????????"):
        name = path.parent.name + path.name
        place = bytes.fromhex("".join(name[i:i+2][::-1] for i in range(0, 14, 2)))
        try:
            files[place] = path, path.stat()
        except FileNotFoundError:
            continue
    groups = defaultdict(dict)
    # Official compact Store records are aligned to 16 bytes. Match the physical
    # place, length and checksum, including entries inside MultiStore records.
    for pos in range(16, len(index)-31, 16):
        found = files.get(index[pos+5:pos+12])
        if not found:
            continue
        path, stat = found
        size = int.from_bytes(index[pos+2:pos+5], "little")
        if not 0 <= stat.st_size - 116 - size < 16:
            continue
        checksum, high, low = struct.unpack_from("<IQQ", index, pos+12)
        tag = sha256(struct.pack("<QQ", high, low >> 16)).hexdigest()[:16]
        groups[tag][low & 65535] = path, size, checksum, stat.st_mtime_ns
    return groups


def read_entry(entry, key):
    if key is None and hasattr(entry, "read"):
        return entry.read()
    path, size, checksum, _ = entry
    raw = desktop_crypto.read_tdef(path, key)[:size]
    if len(raw) != size or xxhash.xxh32(raw).intdigest() != checksum:
        raise ValueError("分片已变化，需重新扫描")
    return raw


def blocks(raw, number):
    # Header offsets are absolute. Slice 1 can be packed into the header.
    base = max(0, number-1) * SLICE
    if len(raw) % PART == 0 or raw[4:8] == b"ftyp":
        return [(base, raw)]
    pieces = []
    pos = 0
    for _ in range(1 if number else 2):
        if pos + 4 > len(raw):
            break
        count = int.from_bytes(raw[pos:pos+4], "little")
        if not 1 <= count <= 80:
            break
        pos += 4
        for _ in range(count):
            if pos + 8 > len(raw):
                raise ValueError("分片表截断")
            offset, length = struct.unpack_from("<II", raw, pos)
            pos += 8
            if offset % PART or not 0 < length <= PART or pos + length > len(raw):
                raise ValueError("无效分片表")
            pieces.append((base + offset, raw[pos:pos+length]))
            pos += length
    if pieces and len(raw)-pos <= 1:
        return pieces
    if number and len(raw) <= SLICE:
        return [(base, raw)]
    raise ValueError("无法识别的头部分片")


def duration(parts):
    for _, block in parts:
        pos = block.find(b"mvhd")
        if pos < 4 or pos + 36 > len(block):
            continue
        if block[pos+4] == 1:
            rate, ticks = struct.unpack_from(">IQ", block, pos+24)
        else:
            rate, ticks = struct.unpack_from(">II", block, pos+16)
        if rate and 0 < ticks / rate < 86400:
            return time.strftime("%H:%M:%S", time.gmtime(round(ticks / rate)))
    return "--:--:--"


def catalog(groups, key):
    rows = []
    for tag, items in groups.items():
        if 0 not in items:
            continue
        try:
            parts = blocks(read_entry(items[0], key), 0)
        except (OSError, ValueError):
            continue
        head = next((b for off, b in parts if off == 0), b"")
        if head[4:8] != b"ftyp":
            continue
        latest = max(item[3] for item in items.values())
        rows.append((latest, tag, sum(item[1] for item in items.values()), duration(parts)))
    return sorted(rows, reverse=True)


def merge(stream, spans, offset, data):
    end = offset + len(data)
    for left, right in spans:
        start, stop = max(left, offset), min(right, end)
        if start < stop:
            stream.seek(start)
            if stream.read(stop-start) != data[start-offset:stop-offset]:
                raise ValueError("同一位置出现不同内容，已停止合并")
    stream.seek(offset)
    stream.write(data)
    result = []
    for left, right in sorted(spans + [(offset, end)]):
        if result and left <= result[-1][1]:
            result[-1] = (result[-1][0], max(result[-1][1], right))
        else:
            result.append((left, right))
    return result


def mp4_end(stream, spans):
    # Follow box lengths across gaps. A missing tail must not count as EOF.
    offset = 0
    seen = set()
    while True:
        limit = next((b for a, b in spans if a <= offset < b), offset)
        if limit - offset < 8:
            break
        stream.seek(offset)
        size, kind = struct.unpack(">I4s", stream.read(8))
        if size == 1:
            if limit - offset < 16:
                return None
            size = int.from_bytes(stream.read(8), "big")
            if size < 16:
                return None
        if size < 8:
            return None
        seen.add(kind)
        offset += size
    if {b"ftyp", b"moov", b"mdat"} <= seen and offset >= spans[-1][1]:
        return offset
    return None


def collect(stream, items, key, spans, done, stop=None):
    for number, entry in sorted(items.items()):
        if stop is not None and stop.is_set():
            return
        if entry in done:
            continue
        try:
            pieces = blocks(read_entry(entry, key), number)
        except (FileNotFoundError, PermissionError):
            continue
        for offset, data in pieces:
            if offset + len(data) > 4000 * 1024**2 + SLICE:
                raise ValueError("分片偏移超出支持范围")
            spans[:] = merge(stream, spans, offset, data)
        done.add(entry)


def verify(path):
    print("正在逐帧验证音视频，请等待…", flush=True)
    subprocess.run([str(RESOURCES / "media/ffmpeg.exe"), "-nostdin", "-v", "error", "-xerror",
                    "-stats", "-i", str(path), "-map", "0:v:0", "-map", "0:a?",
                    "-f", "null", "-"], check=True)


def recover(tag, key):
    target = DEST / f"Telegram-{tag}.mp4"
    if target.exists():
        raise FileExistsError(f"已存在，跳过导出：{target}")
    spans, done = [], set()
    with tempfile.TemporaryDirectory(dir=DEST, prefix=".tg-") as tmp:
        partial = Path(tmp) / "assembling.part"
        with partial.open("w+b") as stream:
            while True:
                items = scan(key).get(tag, {})
                collect(stream, items, key, spans, done)
                end = mp4_end(stream, spans)
                if end and spans == [(0, end)]:
                    break
                total = sum(b-a for a, b in spans)
                progress = f"{total/1048576:.1f} MiB"
                if end:
                    progress += f" / {end/1048576:.1f} MiB"
                first = spans[0][1] if spans and spans[0][0] == 0 else 0
                print(f"\r已收集 {progress}，首个缺口 {first/1048576:.1f} MiB。请继续播放或回拖。   ",
                      end="", flush=True)
                time.sleep(3)
        print()
        verify(partial)
        partial.rename(target)  # Windows refuses to replace an existing file.
    print(f"已保存：{target}")


def hidden():
    path = DATA / "hidden.txt"
    return set(path.read_text(encoding="utf-8").splitlines()) if path.exists() else set()


def main():
    global TDATA, CACHE, DEST
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--tdata", type=Path, default=TDATA)
    parser.add_argument("--output", type=Path, default=DEST)
    args = parser.parse_args()
    TDATA = args.tdata.resolve()
    CACHE = TDATA / "user_data/media_cache"
    DEST = args.output.resolve()
    key = load_local_key()
    excluded = hidden()
    rows = [row for row in catalog(scan(key), key) if row[1] not in excluded]
    print("序号  最近写入          视频时长    缓存大小          视频标识")
    for i, (stamp, tag, size, length) in enumerate(rows, 1):
        when = datetime.fromtimestamp(stamp / 1e9).strftime("%m-%d %H:%M:%S")
        print(f"{i:2}    {when}    {length}  {size/1048576:8.1f} MiB   {tag}")
    if not rows:
        print("没有找到带文件头的 MP4，请在 Telegram 从开头播放后重试。")
    if args.list or not rows:
        return
    choice = input("输入序号开始收集，回车退出。Ctrl+C 取消并清理本次临时文件：").strip()
    if not choice:
        return
    if not choice.isdecimal() or not 1 <= int(choice) <= len(rows):
        raise ValueError("序号超出范围")
    DEST.mkdir(parents=True, exist_ok=True)
    recover(rows[int(choice)-1][1], key)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已取消。")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"恢复失败：{error}")
