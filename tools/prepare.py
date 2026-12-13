"""Create only public build inputs. Never scan the user's data directory."""
import hashlib
from importlib import metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from releases import TAG, VERSION
from showcase import SCENES

BUILD = ROOT / "build"
ASSETS = BUILD / "assets"
MEDIA = BUILD / "media"


def verify_media():
    source = MEDIA / "sources"
    script = (ROOT / "tools/build-media.sh").read_bytes()
    if (source / "build-media.sh").read_bytes() != script:
        raise ValueError("Media tools changed. Rebuild the media binary and its sources together.")
    for archive in ("ffmpeg-8.1.4.tar.xz", "x264_0.164.3108+git31e19f9.orig.tar.gz"):
        digest = hashlib.sha256((source / archive).read_bytes()).hexdigest()
        if digest.encode() not in script:
            raise ValueError(f"Media source hash failed: {archive}")
    output = ASSETS / "media/ffmpeg.exe"
    output.parent.mkdir(exist_ok=True, parents=True)
    shutil.copyfile(MEDIA / "ffmpeg.exe", output)
    subprocess.run([output, "-version"], check=True, stdout=subprocess.DEVNULL)


def samples():
    import imageio_ffmpeg
    encoder = imageio_ffmpeg.get_ffmpeg_exe()
    output = ASSETS / "showcase/media"
    output.mkdir(exist_ok=True, parents=True)
    durations = (28, 19, 24, 32, 18, 26, 22, 30)
    for index, (name, _, _) in enumerate(SCENES):
        picture = ROOT / "assets/covers" / f"{name}.webp"
        path = output / f"{name}.mp4"
        if path.exists() and path.stat().st_mtime > max(picture.stat().st_mtime, Path(__file__).stat().st_mtime):
            continue
        frames = durations[index] * 24
        zoom = f"1.18-0.14*on/{frames}" if index % 2 else f"1.04+0.14*on/{frames}"
        motion = (f"scale=3200:1800:flags=lanczos,zoompan=z='{zoom}':x='iw/2-iw/zoom/2':"
                  f"y='ih/2-ih/zoom/2':d={frames}:s=1280x720:fps=24,format=yuv420p")
        print(f"Rendering {name}", flush=True)
        temp = path.with_suffix(".tmp.mp4")
        subprocess.run([encoder, "-v", "error", "-y", "-i", picture, "-vf", motion, "-an",
                        "-c:v", "libx264", "-preset", "veryfast", "-threads", "4", "-g", "24",
                        "-crf", "19", "-movflags", "+faststart", temp], check=True)
        temp.replace(path)


def notices():
    parts = []
    def add(title, path):
        parts.extend([title, "=" * len(title), path.read_text(encoding="utf-8-sig"), ""])

    add(f"CacheFlow {TAG}", ROOT / "LICENSE")
    add("Components and sources", ROOT / "THIRD_PARTY_NOTICES.md")
    add("Python", Path(sys.base_prefix) / "LICENSE.txt")
    for path in sorted((ROOT / "third_party").glob("*.txt")):
        add(path.stem, path)
    for path in sorted((MEDIA / "sources").glob("*.txt")):
        add(path.stem, path)
    for dist in sorted(metadata.distributions(), key=lambda d: d.name.lower()):
        if dist.name.lower() in {"imageio-ffmpeg", "setuptools"}:
            continue
        for file in dist.files or []:
            if file.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")) and ".dist-info" in str(file):
                add(f"{dist.name} {dist.version} / {file.name}", Path(dist.locate_file(file)))
    modules = ROOT / "desktop/node_modules"
    for package in ("react", "react-dom", "scheduler", "lucide-react", "@tauri-apps/api",
                    "@tauri-apps/plugin-dialog", "tauri-plugin-pytauri-api"):
        directory = modules / package
        version = json.loads((directory / "package.json").read_text(encoding="utf-8"))["version"]
        licenses = sorted(directory.glob("LICENSE*"))
        if not licenses:
            raise ValueError(f"No license file for {package}")
        for path in licenses:
            add(f"{package} {version}", path)
    (BUILD / "THIRD-PARTY-NOTICES.txt").write_text("\n".join(parts), encoding="utf-8")


def windows_version():
    import re
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-(alpha|beta|rc)\.(\d+))?", VERSION)
    if not match:
        raise ValueError("Use a release version such as 0.1.0-beta.1")
    major, minor, patch, stage, number = match.groups()
    ordinal = {None: 65535, "alpha": 0, "beta": 10000, "rc": 20000}[stage] + int(number or 0)
    numeric = (int(major), int(minor), int(patch), ordinal)
    values = {"CompanyName": "CacheFlow contributors", "ProductName": "CacheFlow",
              "FileDescription": "CacheFlow", "FileVersion": VERSION,
              "ProductVersion": VERSION, "OriginalFilename": "CacheFlow.exe"}
    strings = ", ".join(f"StringStruct({k!r}, {v!r})" for k,v in values.items())
    resource = (f"VSVersionInfo(ffi=FixedFileInfo(filevers={numeric}, prodvers={numeric}, "
                f"fileType=1, flags={2 if stage else 0}), kids=[StringFileInfo(["
                f"StringTable('040904B0', [{strings}])]), "
                "VarFileInfo([VarStruct('Translation', [1033,1200])])])")
    (BUILD / "version.txt").write_text(resource, encoding="utf-8")


if __name__ == "__main__":
    verify_media()
    notices()
    windows_version()
    samples()
