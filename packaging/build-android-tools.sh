#!/bin/bash
# Build static arm64-v8a FFmpeg, ffprobe and QuickJS for the Android APK.
set -euo pipefail

build_dir=$1
jobs=$2
ndk=${ANDROID_NDK:?set ANDROID_NDK}
api=31
source_dir="$build_dir/sources"
tools_dir="$build_dir/tools"
ffmpeg_version=7.1.6
x264_revision=31e19f92f00c7003fa115047ce50978bc98c3a0d
quickjs_version=2026-06-04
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

toolchain="$ndk/toolchains/llvm/prebuilt/darwin-x86_64"
export PATH="$toolchain/bin:/usr/bin:/bin:/usr/sbin:/sbin"
target=aarch64-linux-android
export CC="$target$api-clang"
export CXX="$target$api-clang++"
export AR=llvm-ar RANLIB=llvm-ranlib NM=llvm-nm STRIP=llvm-strip
export AS="$CC"
sysroot="$toolchain/sysroot"
export PKG_CONFIG_LIBDIR="$tools_dir/lib/pkgconfig"
unset PKG_CONFIG_PATH

if [[ ! -f "$tools_dir/lib/libx264.a" ]]; then
    rm -rf "$build_dir/x264-$x264_revision"
    tar -xf "$source_dir/x264-$x264_revision.tar.gz" -C "$build_dir"
    (
        cd "$build_dir/x264-$x264_revision"
        ./configure --prefix="$tools_dir" --host="$target" --sysroot="$sysroot" \
            --cross-prefix=llvm- --enable-static --enable-pic \
            --disable-cli --disable-opencl --disable-asm
        make -j "$jobs"
        make install
    )
fi

if [[ ! -x "$tools_dir/bin/ffmpeg" || ! -x "$tools_dir/bin/ffprobe" ]]; then
    rm -rf "$build_dir/ffmpeg-$ffmpeg_version"
    tar -xf "$source_dir/ffmpeg-$ffmpeg_version.tar.xz" -C "$build_dir"
    (
        cd "$build_dir/ffmpeg-$ffmpeg_version"
        ./configure --prefix="$tools_dir" --target-os=android --arch=aarch64 \
            --enable-cross-compile --sysroot="$sysroot" \
            --cc="$CC" --cxx="$CXX" --ar="$AR" --ranlib="$RANLIB" --nm="$NM" --strip="$STRIP" \
            --disable-autodetect --disable-debug --disable-doc --disable-ffplay \
            --disable-avdevice --disable-shared --enable-static --enable-pic \
            --enable-gpl --enable-libx264 --enable-zlib \
            --extra-cflags="-I$tools_dir/include -fPIE" \
            --extra-ldflags="-L$tools_dir/lib -pie" \
            --pkg-config="$pkg_config" --pkg-config-flags=--static --extra-libs="-lm"
        make -j "$jobs"
        make install
    )
fi

if [[ ! -x "$tools_dir/bin/qjs" ]]; then
    rm -rf "$build_dir/quickjs-$quickjs_version"
    tar -xf "$source_dir/quickjs-$quickjs_version.tar.xz" -C "$build_dir"
    # QuickJS only helps yt-dlp solve signature challenges faster, so a
    # failure here must not stop the rest of the toolchain.
    if make -C "$build_dir/quickjs-$quickjs_version" -j "$jobs" \
        CONFIG_CLANG=y CROSS_PREFIX="" CC="$CC" AR="$AR" qjs; then
        install -m 755 "$build_dir/quickjs-$quickjs_version/qjs" "$tools_dir/bin/qjs"
    else
        echo "warning: QuickJS did not build for Android; yt-dlp will use its own interpreter"
    fi
fi

for tool in ffmpeg ffprobe qjs; do
    [[ -x "$tools_dir/bin/$tool" ]] && file "$tools_dir/bin/$tool"
done
exit 0
