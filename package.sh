#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
export LC_ALL=en_US.UTF-8

if [[ "$(uname -s)-$(uname -m)" != Darwin-x86_64 ]]; then
    echo "Build the Intel DMG on an Intel macOS machine." >&2
    exit 1
fi

for tool in uv pkg-config; do
    command -v "$tool" >/dev/null || { echo "Install $tool to build the DMG." >&2; exit 1; }
done

build_dir="$PWD/dist/catalina"
mkdir -p "$build_dir"
work=$(mktemp -d "$build_dir/package.XXXXXX")
trap 'rm -r -- "$work"' EXIT
stage="$work/image"

app="$stage/ClipForge.app"
contents="$app/Contents"
resources="$contents/Resources"
python="$resources/python"
site="$python/lib/python3.11/site-packages"
notices="$resources/Notices"
mkdir -p "$contents/MacOS" "$resources/bin" "$resources/editor" "$python/bin" "$notices"

uv python install 3.11.18
python_source="$(uv python find --managed-python 3.11.18)"
install -m 755 "$python_source" "$python/bin/python3.11"
mkdir -p "$python/lib/python3.11"
rsync -a --exclude site-packages --exclude __pycache__ \
    "$(dirname "$python_source")/../lib/python3.11/" "$python/lib/python3.11/"
uv pip sync --require-hashes --only-binary :all: --python-version 3.11 \
    --target "$build_dir/site-packages" packaging/requirements-macos.txt

# Only the Qt modules, frameworks and plugins used by the widget editor.
rsync -a --exclude /bin --exclude /PySide6 --exclude __pycache__ "$build_dir/site-packages/" "$site/"
qt_source="$build_dir/site-packages/PySide6"
qt="$site/PySide6"
mkdir -p "$qt/Qt/lib"
cp "$qt_source"/{__init__.py,_config.py,_git_pyside_version.py,libpyside6.abi3.6.4.dylib} "$qt/"
for module in Core Gui Widgets Network Multimedia MultimediaWidgets; do
    cp "$qt_source/Qt$module.abi3.so" "$qt/"
done
for framework in Core DBus Gui Widgets Network PrintSupport Multimedia MultimediaWidgets; do
    cp -R "$qt_source/Qt/lib/Qt$framework.framework" "$qt/Qt/lib/"
done
for plugin in platforms/libqcocoa.dylib platforms/libqoffscreen.dylib \
    multimedia/libdarwinmediaplugin.dylib styles/libqmacstyle.dylib \
    imageformats/libqjpeg.dylib imageformats/libqgif.dylib imageformats/libqwebp.dylib; do
    mkdir -p "$qt/Qt/plugins/$(dirname "$plugin")"
    cp "$qt_source/Qt/plugins/$plugin" "$qt/Qt/plugins/$plugin"
done

# The published OpenCV wheels link libraries built for Big Sur.
packaging/build-opencv.sh "$build_dir" "$python_source"
cp "$build_dir"/native/lib/python3/cv2*.so "$site/"
cp "$build_dir/opencv-4.8.1/LICENSE" "$notices/OpenCV.txt"
for lib in protobuf zlib quirc; do
    cp "$build_dir/opencv-4.8.1/3rdparty/$lib/LICENSE" "$notices/$lib.txt"
done

cp packaging/Info.plist "$contents/"
install -m 755 packaging/launch-app "$contents/MacOS/ClipForge"
install -m 755 packaging/yt-dlp "$resources/bin/yt-dlp"
cp packaging/ClipForge.icns "$resources/"
cp main.py cfplatform.py engine.py production.py framing.py memes.py gemini.txt "$resources/editor/"
cp -R assets "$resources/editor/"
cp "$python/lib/python3.11/LICENSE.txt" "$notices/Python.txt"
for license in LGPL-3.0-only GPL-3.0-only; do
    curl --fail --location --silent --show-error --retry 2 \
        "https://raw.githubusercontent.com/qt/qtbase/v6.4.3/LICENSES/$license.txt" \
        -o "$notices/$license.txt"
done

packaging/build-tools.sh "$build_dir" "$(sysctl -n hw.logicalcpu)"
install -m 755 "$build_dir"/tools/bin/{ffmpeg,ffprobe,qjs} "$resources/bin/"
cp "$build_dir"/ffmpeg-*/COPYING.GPLv2 "$notices/FFmpeg-GPL-2.0.txt"
cp "$build_dir"/x264-*/COPYING "$notices/x264-GPL-2.0.txt"
cp "$build_dir"/quickjs-*/LICENSE "$notices/QuickJS.txt"

"$python/bin/python3.11" -IB packaging/verify-binaries.py "$app"
plutil -lint "$contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --strict "$app"

ln -s /Applications "$stage/Applications"
cp packaging/README.txt "$stage/Read Me.txt"
mkdir "$stage/Sources"
cp "$build_dir"/sources/{ffmpeg-*.tar.xz,x264-*.tar.gz,quickjs-*.tar.xz} "$stage/Sources/"
cp packaging/build-tools.sh "$stage/Sources/"

dmg="$work/ClipForge-1.0.3-Intel.dmg"
cp packaging/ClipForge.icns "$stage/.VolumeIcon.icns"
SetFile -a C "$stage"
hdiutil create -volname ClipForge -srcfolder "$stage" -fs HFS+ -format UDZO "$dmg"
hdiutil verify "$dmg"
(
    cd "$work"
    shasum -a 256 "${dmg##*/}" > "${dmg##*/}.sha256"
)
mv "$dmg" "$dmg.sha256" dist/
