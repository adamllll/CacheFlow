# Windows media build

Build host: Ubuntu 24.04 x86-64. The target is a standalone Windows x64
FFmpeg process with libx264 linked statically. CacheFlow calls it through
files and pipes. FFmpeg network protocols are disabled. The release includes
the GPL v2 text and x264's COPYING file. This binary is GPL v2 or later.

Install the build dependencies on the build host:

```sh
sudo apt-get update
sudo apt-get install -y --no-install-recommends gcc-mingw-w64-x86-64-posix nasm pkg-config make curl xz-utils
```

From the project root (or WSL in the Windows checkout), run:

```sh
bash tools/build-media.sh build/media
```

To rebuild using the released source archive without downloading either
source tarball, extract the ZIP on Linux and run inside the extracted folder:

```sh
mkdir -p out/sources
cp ./*.tar.xz ./*.tar.gz out/sources/
bash ./build-media.sh out
```

Both upstream archives are verified by SHA-256 before extraction.
The script includes configuration, compilation and linking steps.
The result is `out/ffmpeg.exe`. To use this locally with the app, copy
the binary and its `sources/` sibling to the project's `build/media/`.
CacheFlow verifies the source hashes, script and selected packaged executable.
The build-only sample renderer is separate from the shipped executable.
