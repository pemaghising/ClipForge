#!/bin/bash
# Assemble the ClipForge Android APK (arm64-v8a, minSdk 31).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
toolchain="${ANDROID_TOOLCHAIN:-$HOME/android-toolchain}"
export JAVA_HOME="${JAVA_HOME:-$(find "$toolchain/jdk" -maxdepth 4 -name Home -type d | head -1)}"
export ANDROID_HOME="${ANDROID_HOME:-$toolchain/sdk}"
export ANDROID_NDK="${ANDROID_NDK:-$(ls -d "$ANDROID_HOME"/ndk/* | head -1)}"
gradle="${GRADLE:-$(ls -d "$toolchain"/gradle-*/bin/gradle | head -1)}"
variant="${1:-debug}"

build="${CLIPFORGE_ANDROID_BUILD:-$root/.android-build}"
tools="$build/tools/bin"
jni="$root/android/app/src/main/jniLibs/arm64-v8a"

if [[ ! -x "$tools/ffmpeg" ]]; then
    bash "$root/packaging/build-android-tools.sh" "$build" "$(sysctl -n hw.ncpu)"
fi

# Android only unpacks and allows execution of files named lib*.so.
mkdir -p "$jni"
for tool in ffmpeg ffprobe qjs; do
    [[ -x "$tools/$tool" ]] && install -m 755 "$tools/$tool" "$jni/lib$tool.so"
done

printf 'sdk.dir=%s\nndk.dir=%s\n' "$ANDROID_HOME" "$ANDROID_NDK" > "$root/android/local.properties"

cd "$root/android"
"$gradle" --no-daemon "assemble${variant^}"

apk=$(find app/build/outputs/apk -name "*.apk" -newermt '-10 minutes' | head -1)
mkdir -p "$root/release"
out="$root/release/ClipForge-1.0.2-android-arm64.apk"
cp "$apk" "$out"
( cd "$root/release" && shasum -a 256 "$(basename "$out")" | tee "$(basename "$out").sha256" )
ls -lh "$out"
