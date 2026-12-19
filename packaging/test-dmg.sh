#!/bin/bash
set -euo pipefail
project="$PWD"
test_dir=$(mktemp -d "$project/dist/catalina/release-test.XXXXXX")
mount="$test_dir/disk"
mkdir -p "$mount" "$test_dir/Applications With Spaces" "$test_dir/home" "$test_dir/tests"
trap 'hdiutil detach "$mount" >/dev/null' EXIT
hdiutil attach -readonly -nobrowse -mountpoint "$mount" "$project/dist/ClipForge-1.0.1-Intel.dmg"
test "$(readlink "$mount/Applications")" = /Applications
test -f "$mount/Read Me.txt"
app="$test_dir/Applications With Spaces/ClipForge.app"
ditto "$mount/ClipForge.app" "$app"
codesign --verify --strict "$app"
test "$(/usr/libexec/PlistBuddy -c "Print :LSMinimumSystemVersion" "$app/Contents/Info.plist")" = 10.15.7
runtime="$app/Contents/Resources"
export PATH="$runtime/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export LC_ALL=en_US.UTF-8 QT_MEDIA_BACKEND=darwin
unset PYTHONPATH PYTHONHOME QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH
for tool in ffmpeg ffprobe yt-dlp qjs; do
    test "$(command -v "$tool")" = "$runtime/bin/$tool"
done
ffmpeg -version | sed -n 1p
ffmpeg -hide_banner -protocols | awk '/^  https$/ { found=1 } END {exit !found}'
yt-dlp --version
qjs -e 'console.log("Bundled QuickJS works")'
cp "$project"/{demo.mp4,test_render.py,test_production.py,test_edges.py,smoke.py} "$test_dir/tests/"
cd "$test_dir/tests"
python="$runtime/python/bin/python3.11"
for script in test_render.py test_production.py test_edges.py smoke.py; do
    env HOME="$test_dir/home" "$python" -EsB -c 'import runpy, sys; sys.path.insert(0, sys.argv[1]); runpy.run_path(sys.argv[2], run_name="__main__")' "$runtime/editor" "$script"
done
env HOME="$test_dir/home" "$python" -EsB - "$runtime/editor" <<'PY'
import json
import subprocess
import sys
import threading
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import engine
import memes
import framing
import numpy as np
assert framing.detector().detect(np.zeros((288, 480, 3), dtype=np.uint8))[1] is None
from main import app
from test_render import base

qt = app()
settings = dict(base, meme=next(name for name in memes.BUILT_IN if "Ba-dum-tss" in name))
engine.render(
    engine.probe("demo.mp4"), 0, 2, settings, "meme.mp4",
    lambda *args: None, threading.Event(), software=True,
)
meta = engine.probe("meme.mp4")
assert meta["duration"] > 3, meta
streams = json.loads(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
    "-of", "json", "meme.mp4",
]))["streams"]
assert streams == [
    {"codec_name": "h264", "width": 1080, "height": 1920},
    {"codec_name": "aac"},
], streams
sound = subprocess.run([
    "ffmpeg", "-hide_banner", "-ss", "2.2", "-i", "meme.mp4",
    "-map", "0:a", "-af", "volumedetect", "-f", "null", "-",
], capture_output=True, text=True, check=True).stderr
volume = float(sound.split("max_volume: ")[1].split()[0])
assert volume > -40, sound
print(f"Meme export passed, 1080 × 1920 H.264/AAC, ending peak {volume} dB")
PY
