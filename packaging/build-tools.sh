#!/bin/bash
set -euo pipefail

build_dir=$1
jobs=$2
source_dir="$build_dir/sources"
tools_dir="$build_dir/tools"
ffmpeg_version=7.1.6
x264_revision=31e19f92f00c7003fa115047ce50978bc98c3a0d
quickjs_version=2026-06-04
nasm_version=2.16.03
pkg_config=$(command -v pkg-config)

mkdir -p "$source_dir" "$tools_dir/bin"
fetch() {
    local url=$1 sha256=$2 archive="$source_dir/${3:-${1##*/}}"
    if [[ ! -f "$archive" ]]; then
        curl --fail --location --silent --show-error --retry 2 "$url" -o "$archive.part"
        mv "$archive.part" "$archive"
    fi
    printf '%s  %s\n' "$sha256" "$archive" | shasum -a 256 -c -
}

fetch "https://ffmpeg.org/releases/ffmpeg-$ffmpeg_version.tar.xz" \
    d1406dea139dba8b99409d78222272fe25fe30cc5dad7e11c70874f45e4ed17f
fetch "https://codeload.github.com/mirror/x264/tar.gz/$x264_revision" \
    d053c9d86988d6bc78237ca5205865c5ddf99c98ef4cd9927eec8f6d388f6dd9 "x264-$x264_revision.tar.gz"
fetch "https://bellard.org/quickjs/quickjs-$quickjs_version.tar.xz" \
    b376e839b322978313d929fd20663b11ba58b75df5a46c126dd19ea2fa70ad2a
fetch "https://www.nasm.us/pub/nasm/releasebuilds/$nasm_version/macosx/nasm-$nasm_version-macosx.zip" \
    0d29bcd8a5fc617333f4549c7c1f93d1866a4a0915c40359e0a8585bb1a5aa75

# Keep the toolchain independent of libraries installed on the build Mac.
export MACOSX_DEPLOYMENT_TARGET=10.15
export PATH="$build_dir/nasm-$nasm_version:/usr/bin:/bin:/usr/sbin:/sbin"
export PKG_CONFIG_LIBDIR="$tools_dir/lib/pkgconfig"
unset PKG_CONFIG_PATH
unzip -oq "$source_dir/nasm-$nasm_version-macosx.zip" "nasm-$nasm_version/nasm" -d "$build_dir"

if [[ ! -f "$tools_dir/lib/libx264.a" ]]; then
    tar -xf "$source_dir/x264-$x264_revision.tar.gz" -C "$build_dir"
    (
        cd "$build_dir/x264-$x264_revision"
        ./configure --prefix="$tools_dir" --host=x86_64-apple-darwin \
            --enable-static --disable-cli --disable-opencl
        make -j "$jobs"
        make install
    )
fi

if [[ ! -x "$tools_dir/bin/ffmpeg" || ! -x "$tools_dir/bin/ffprobe" ]]; then
    tar -xf "$source_dir/ffmpeg-$ffmpeg_version.tar.xz" -C "$build_dir"
    (
        cd "$build_dir/ffmpeg-$ffmpeg_version"
        ./configure --prefix="$tools_dir" --arch=x86_64 \
            --pkg-config="$pkg_config" --pkg-config-flags=--static \
            --disable-autodetect --disable-debug --disable-doc --disable-ffplay \
            --disable-avdevice --enable-gpl --enable-libx264 --enable-securetransport \
            --enable-videotoolbox --enable-audiotoolbox --enable-zlib --enable-bzlib \
            --extra-cflags="-I$tools_dir/include" --extra-ldflags="-L$tools_dir/lib"
        make -j "$jobs"
        make install
    )
fi

if [[ ! -x "$tools_dir/bin/qjs" ]]; then
    tar -xf "$source_dir/quickjs-$quickjs_version.tar.xz" -C "$build_dir"
    make -C "$build_dir/quickjs-$quickjs_version" -j "$jobs" qjs
    install -m 755 "$build_dir/quickjs-$quickjs_version/qjs" "$tools_dir/bin/qjs"
fi
