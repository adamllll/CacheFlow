# CacheFlow third-party notices

CacheFlow's original code is provided under the MIT license. The following
components retain their own licenses.

- `third_party/desktop_crypto.py` is an unmodified copy of the
  [TG Cache Lens module](https://github.com/gongfpp/tg-cache-lens/blob/f21b637eafe23d12410988276c72f46b041bb44e/src/tg_cache_lens/desktop_crypto.py),
  copyright 2026 gongfpp, MIT. See `third_party/TG-Cache-Lens.txt`.
- PyTauri, pytauri-wheel and tauri-plugin-pytauri-api are Apache-2.0.
  See `third_party/PyTauri.txt`. Tauri and the Tauri dialog plugin are used
  under their MIT option. The system supplies Microsoft Edge WebView2.
- The standalone FFmpeg executable communicates with CacheFlow through
  files and pipes. It is built with libx264 under GPL v2 or later.
  For each Windows release, download the matching media-source ZIP alongside
  the executable at https://github.com/adamllll/CacheFlow/releases.
  It contains the FFmpeg and x264 source archives, their licenses and the
  complete build script. Keep the corresponding source available when
  redistributing a binary. The imageio-ffmpeg build tool used to render the
  sample footage is excluded from distribution.
- The release notice bundle includes the Python license, Python package
  notices, frontend license texts, and the media component license texts.
  The PyInstaller bootloader is covered by its distribution exception.

The eight landscape covers were generated for CacheFlow. The demo clips
are rendered from those covers, with synthetic gaps. No account data or
user videos are required to build them. Magpie inspired the visual design.
Telegram is a trademark of its respective owner. CacheFlow is an independent project.
