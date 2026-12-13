"""Version and opt-in update checks. Never execute a remote artifact."""
import json
from pathlib import Path
import re
import sys
import tomllib
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import webbrowser

from packaging.version import Version

ROOT = Path(__file__).resolve().parent
PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
VERSION = PROJECT["version"]
TAG = "v" + VERSION
REPO = PROJECT["urls"]["Repository"].removeprefix("https://github.com/")
RELEASES = f"https://github.com/{REPO}/releases"
TAG_PATTERN = re.compile(r"v\d+\.\d+\.\d+(?:-(?:alpha|beta|rc)\.\d+)?")
STEM = f"CacheFlow-{TAG}-windows-x64"


def notice_path():
    root = ROOT if getattr(sys, "frozen", False) else ROOT / "build"
    return root / "THIRD-PARTY-NOTICES.txt"


def newest(items, current):
    installed = Version(current)
    candidates = []
    for item in items:
        tag = item.get("tag_name", "")
        if item.get("draft") or not TAG_PATTERN.fullmatch(tag):
            continue
        version = Version(tag)
        if not installed.is_prerelease and (item.get("prerelease") or version.is_prerelease):
            continue
        expected = f"CacheFlow-{tag}-windows-x64.exe"
        if version > installed and any(asset.get("name") == expected for asset in item.get("assets", [])):
            candidates.append((version, tag))
    return max(candidates)[1] if candidates else None


def check():
    request = Request(f"https://api.github.com/repos/{REPO}/releases?per_page=100",
                      headers={"Accept": "application/vnd.github+json", "User-Agent": "CacheFlow"})
    try:
        with urlopen(request, timeout=10) as response:
            items = json.load(response)
    except HTTPError as exc:
        if exc.code == 404:
            return {"message": "暂未找到公开的发布仓库。"}
        return {"message": f"GitHub 返回 HTTP {exc.code}，请稍后再试。"}
    except (URLError, OSError, ValueError):
        return {"message": "暂时无法访问 GitHub，请检查网络后重试。"}
    if not items:
        return {"message": "仓库暂未发布版本。"}
    tag = newest(items, VERSION)
    if tag:
        return {"tag": tag, "message": f"发现新版 {tag}，可前往发布页查看更新和下载。"}
    return {"message": "暂未发现更新的 Windows x64 版本。"}


def open_page(tag):
    if not TAG_PATTERN.fullmatch(tag):
        raise ValueError("无效版本号")
    if not webbrowser.open(f"{RELEASES}/tag/{tag}"):
        raise OSError("请检查 Windows 默认浏览器设置。")


if __name__ == "__main__":
    print(TAG)
