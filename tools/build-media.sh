#!/usr/bin/env bash
# Ubuntu 24.04 host, Windows x64 target. Run outside the source tree.
set -euo pipefail
out="${1:?usage: build-media.sh OUTPUT_DIR}"
mkdir -p "$out/sources"
out="$(cd "$out" && pwd)"
src="$out/sources"
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
script="$(realpath "$0")"
cd "$work"
get() {
    local file="$src/${1##*/}"
    if [[ ! -s "$file" ]]; then
        curl -fLSs --retry 3 "$1" -o "$file.download"
        mv "$file.download" "$file"
    fi
    echo "$2  $file" | sha256sum --check
    mkdir "$3"
    tar -xf "$file" --strip-components=1 -C "$3"
}
get 'https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz' \
    8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac ffmpeg
get 'https://deb.debian.org/debian/pool/main/x/x264/x264_0.164.3108+git31e19f9.orig.tar.gz' \
    41606cb8e788a7f8c4514290646d4ba5c7bc68d9e1ccd1a73f446a90546913eb x264
cp "$script" "$src/build-media.sh"
cp ffmpeg/COPYING.GPLv2 "$src/FFmpeg-GPL.txt"
cp x264/COPYING "$src/x264-COPYING.txt"
prefix="$work/prefix"
cross=x86_64-w64-mingw32-
jobs="${JOBS:-4}"
cd x264
./configure --host=x86_64-w64-mingw32 --cross-prefix="$cross" --prefix="$prefix" \
    --enable-static --disable-cli --disable-opencl --disable-avs --disable-lavf --disable-ffms
make -j"$jobs" install
cd ../ffmpeg
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
./configure --target-os=mingw32 --arch=x86_64 --cross-prefix="$cross" \
    --enable-cross-compile --pkg-config=pkg-config --pkg-config-flags=--static \
    --extra-ldflags=-static --disable-autodetect --disable-network --disable-debug \
    --disable-doc --disable-ffprobe --disable-everything --enable-ffmpeg --enable-gpl \
    --enable-libx264 --enable-protocol=file,pipe --enable-demuxer=mov,matroska,concat \
    --enable-muxer=mp4,matroska,null,image2pipe --enable-parser=h264,hevc,av1,vp9,aac,opus,mpegaudio \
    --enable-decoder=h264,hevc,av1,vp9,mpeg4,mjpeg,aac,mp3,opus,vorbis,flac,ac3,eac3,alac,pcm_s16le \
    --enable-encoder=libx264,aac,mjpeg,wrapped_avframe,pcm_s16le \
    --enable-filter=scale,pad,setsar,format,aresample,aformat,trim,atrim,null,anull,hflip,vflip,transpose \
    --enable-bsf=aac_adtstoasc,h264_mp4toannexb,hevc_mp4toannexb,noise
make -j"$jobs" ffmpeg.exe
cp ffmpeg.exe "$out/ffmpeg.exe"
