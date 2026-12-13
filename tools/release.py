"""Assemble the files uploaded to a draft GitHub Release."""
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from PyInstaller.archive.readers import CArchiveReader
import pefile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from releases import STEM, VERSION, TAG, TAG_PATTERN
from showcase import SCENES


def validate(exe):
    pe = pefile.PE(str(exe), fast_load=True)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
    fields = pe.FileInfo[0][0].StringTable[0].entries
    if pe.FILE_HEADER.Machine != 0x8664 or fields[b"FileVersion"].decode() != VERSION:
        raise ValueError("Unexpected architecture or file version")
    pe.close()
    pkg = CArchiveReader(str(exe))
    names = {path.replace("\\", "/") for path in pkg.toc}
    wanted = {f"showcase/media/{name}.mp4" for name, _, _ in SCENES}
    media = {name for name in names if name.lower().endswith((".mp4", ".mkv", ".mov", ".webm"))}
    if wanted != media or "media/ffmpeg.exe" not in names:
        raise ValueError("Unexpected media payload")
    if any(part in s.lower() for s in names for part in
           ("tdata/", "key_datas", "hidden.txt", "destination.txt", ".env", "tdecrypt", "imageio_ffmpeg")):
        raise ValueError("Private files or legacy dependencies detected")
    modules = pkg.open_embedded_archive("PYZ.pyz").toc
    if "third_party.desktop_crypto" not in modules or "tdecrypt" in modules:
        raise ValueError("Unexpected cache reader")
    with (ROOT / "build/assets/media/ffmpeg.exe").open("rb") as stream:
        if stream.read() != pkg.extract(r"media\ffmpeg.exe"):
            raise ValueError("Different FFmpeg binary")
    if pkg.extract("THIRD-PARTY-NOTICES.txt") != (ROOT / "build/THIRD-PARTY-NOTICES.txt").read_bytes():
        raise ValueError("Outdated third-party notices")


def package():
    if not TAG_PATTERN.fullmatch(TAG):
        raise ValueError(TAG)
    exe = ROOT / "dist/CacheFlow.exe"
    validate(exe)
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    heading = "## " + TAG + "\n"
    if changelog.count(heading) != 1:
        raise ValueError(f"Expected one changelog entry for {TAG}")
    notes = changelog.split(heading)[1].split("\n## ")[0].strip()
    folder = ROOT / "release" / TAG
    folder.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as temp:
        stage = Path(temp)
        shutil.copyfile(exe, stage / (STEM + ".exe"))
        shutil.copyfile(ROOT / "build/THIRD-PARTY-NOTICES.txt", stage / "THIRD-PARTY-NOTICES.txt")
        (stage / "RELEASE.md").write_text(notes + "\n", encoding="utf-8")
        with ZipFile(stage / f"CacheFlow-{TAG}-media-source.zip", "w", ZIP_DEFLATED) as archive:
            for name in ("FFmpeg-GPL.txt", "x264-COPYING.txt", "build-media.sh",
                         "ffmpeg-8.1.4.tar.xz", "x264_0.164.3108+git31e19f9.orig.tar.gz"):
                archive.write(ROOT / "build/media/sources" / name, name)
            archive.write(ROOT / "tools/MEDIA.md", "README.md")
        lines = []
        for path in sorted(stage.iterdir()):
            lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
        (stage / "SHA256SUMS.txt").write_text("".join(lines), encoding="ascii", newline="\n")
        if folder.exists():
            raise FileExistsError(f"Move the previous local output first: {folder}")
        stage.rename(folder)
    print(folder)


if __name__ == "__main__":
    package()
