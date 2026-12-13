# Windows x64, run after building the React frontend in desktop/.
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

root = Path(SPECPATH)
assets = root / "build/assets"
frontend = root / "desktop"
scenes = ("alps", "coast", "tokyo", "forest", "desert", "aurora", "lake", "highway")
data = [
    (str(frontend / "Tauri.toml"), "desktop"),
    (str(frontend / "capabilities/default.toml"), "desktop/capabilities"),
    (str(assets / "media/ffmpeg.exe"), "media"),
    (str(root / "pyproject.toml"), "."),
    (str(root / "build/THIRD-PARTY-NOTICES.txt"), "."),
    *copy_metadata("pytauri-wheel"),
    *copy_metadata("pytauri"),
]
for name in ("index.html", "main.css", "main.js", "main.js.LEGAL.txt"):
    path = frontend / "dist" / name
    if path.is_file() or name != "main.js.LEGAL.txt":
        data.append((str(path), "desktop/dist"))
for name in scenes:
    data.append((str(assets / "showcase/media" / (name + ".mp4")), "showcase/media"))

analysis = Analysis(
    [str(root / "desktop_app.py")],
    pathex=[str(root)],
    datas=data,
    hiddenimports=[
        "pytauri_wheel.ext_mod", "anyio._backends._asyncio",
        *collect_submodules("pytauri"),
        *collect_submodules("pytauri_plugins.dialog"),
        *collect_submodules("pytauri_plugins.single_instance"),
    ],
    excludes=["tkinter", "pytest", "imageio_ffmpeg"],
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, analysis.binaries, analysis.datas, [],
    name="CacheFlow",
    version=str(root / "build/version.txt"),
    console=False,
    upx=False,
    icon=str(frontend / "CacheFlow.ico"),
)
