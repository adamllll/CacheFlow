"""An isolated, reproducible video library for live UI demonstrations."""
from hashlib import sha256
import struct

import recover as core
import management
import timeline

HOME = core.DATA / "showcase"
SCENES = [
    ("alps", "阿尔卑斯 · 日照金山", [(0.18, 0.30), (0.66, 0.73)]),
    ("coast", "落日海岸 · 潮汐", []),
    ("tokyo", "东京 · 雨夜街景", []),
    ("forest", "晨雾森林 · 林间小径", [(0.47, 0.68)]),
    ("desert", "撒哈拉 · 流沙", []),
    ("aurora", "冰岛 · 极光之夜", [(0.34, 0.5)]),
    ("lake", "山间湖畔 · 清晨", []),
    ("highway", "一号公路 · 海岸自驾", [(0.12, 0.29), (0.78, 0.9)]),
]


class Sample:
    def __init__(self, path, gaps):
        self.path = path
        self.gaps = gaps
        self.size = path.stat().st_size

    def read(self):
        data = self.path.read_bytes()
        if not self.gaps:
            return data
        parts = []
        for offset in range(0, self.size, core.PART):
            if any(start <= offset/self.size < end for start,end in self.gaps):
                continue
            block = data[offset:offset+core.PART]
            parts.append(struct.pack("<II",offset,len(block))+block)
        return struct.pack("<I",len(parts))+b"".join(parts)


def catalog(completed, removed):
    rows, media, groups, saved = {}, {}, {}, {}
    for i, (name, title, gaps) in enumerate(SCENES):
        path = core.RESOURCES / "showcase/media" / (name+".mp4")
        tag = sha256(("showcase:"+name).encode()).hexdigest()[:16]
        if not path.is_file():
            continue
        for ext in ("mp4","mkv"):
            target = core.DEST / f"Telegram-{tag}.{ext}"
            if target.is_file():
                saved[tag] = (target, management.identity(target))
                break
        if tag in removed and tag not in saved:
            continue
        if tag not in removed:
            sample = Sample(path, [] if tag in completed or tag in saved else gaps)
            groups[tag] = {0:sample}
        stamp = path.stat().st_mtime_ns
        row, meta = timeline.index_row(tag, stamp, "--:--:--", groups.get(tag,{}), None, saved.get(tag))
        row.update(title=title, updatedTs=-i, updatedAt="风景样片")
        rows[tag], media[tag] = row, meta
    return rows, media, groups, saved
