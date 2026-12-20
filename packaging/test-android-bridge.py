"""Exercise the Android bridge on the build machine.

This cannot test the arm64 binaries, but it does check that the Android code
path works end to end: the platform layer's directories, the bundled fonts, the
Devanagari fallback that replaces Qt, and the bridge's JSON API.
"""

import json
import os
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent.parent
work = Path(tempfile.mkdtemp(prefix="clipforge-android-"))
os.environ.update(
    CLIPFORGE_PLATFORM="android",
    CLIPFORGE_HOME=str(work),
    CLIPFORGE_TOOLS=str(root / "dist/catalina/native/bin"),
    CLIPFORGE_FONTS=str(root / "android/app/src/main/assets/fonts"),
    CLIPFORGE_MOVIES=str(work / "Movies"),
)
sys.path.insert(0, str(root))
sys.path.insert(0, str(root / "android/app/src/main/python"))

import cfbridge

assert cfbridge.configure(
    os.environ["CLIPFORGE_HOME"],
    os.environ["CLIPFORGE_TOOLS"],
    os.environ["CLIPFORGE_FONTS"],
    os.environ["CLIPFORGE_MOVIES"],
) == "ready"

import cfplatform

assert cfplatform.ANDROID, "platform layer did not switch to Android"
assert cfplatform.HW_ENCODER == "h264_mediacodec"

fonts = json.loads(cfbridge.fonts())
assert {"Anton", "Archivo Black", "Bebas Neue", "Oswald"} <= set(fonts), fonts
print("Bundled fonts:", ", ".join(fonts))

presets = json.loads(cfbridge.presets())
assert "Viral Hook" in presets

media = json.dumps(cfbridge._engine.probe(root / "demo.mp4"), default=str)
style = {
    "hook": "This changed everything",
    "layout": "Blur", "font": "Anton", "animation": "Reveal",
    "nepali_font": "Noto Sans Devanagari",
    "color": "#ffffff", "accent": "#ffdb45", "keyword": "",
    "size": 104, "outline": 5, "x": 50, "y": 17, "hold": 3,
    "zoom": 0, "pan": 50, "blur": 12, "contrast": 100,
    "normalize": True, "quality": "Fast", "music": "", "music_volume": 10,
    "frame_zoom": 0, "preserve_case": False,
}

progress = []


class Listener:
    def onProgress(self, stage, value):
        progress.append((stage, value))


# Exercise the packages actually available on the phone.
sys.modules["numpy"] = None
question = json.loads(cfbridge.suggest(media, "0", "3"))["question"]
assert question.endswith("?")
story = dict(style, open_loop=True, hook="What changed? => The colors!")
story_out = work / "story.mp4"
cfbridge.export(media, "0", "3", json.dumps(story), str(story_out), Listener())
story_info = cfbridge._engine.probe(story_out)
assert 5.7 < story_info["duration"] < 6.1, story_info
assert abs(story_info["duration"] - story_info["audio_duration"]) < 0.12

out = work / "clip.mp4"
cfbridge.export(media, "0.5", "3.5", json.dumps(style), str(out), Listener())
info = cfbridge._engine.probe(out)
assert (info["w"], info["h"], info["codec"]) == (1080, 1920, "h264"), info
assert info["audio"] == "aac", info
print(f"Export passed: {info['w']} x {info['h']} {info['codec']}/{info['audio']}, "
      f"{len(progress)} progress updates")

# The Qt based Devanagari renderer is desktop only; Android must fall back to
# Pillow with the bundled Noto face instead of raising ImportError. Hide PySide6
# so this machine takes the same path a phone would.
sys.modules["PySide6"] = None
sys.modules["PySide6.QtGui"] = None
cfbridge._engine.text_layer(
    dict(style, hook="नयाँ बानी बनाउनुहोस्"), work / "nepali.png"
)
assert (work / "nepali.png").stat().st_size > 0
print("Devanagari Pillow fallback passed")

batch = cfbridge.export_batch(
    media, "0.5 - 2.0 | first\n2.0 - 3.5 | second",
    str(work / "batch"), json.dumps(dict(style, hook="")), Listener(),
)
result = json.loads(batch)
assert result["count"] == 2, result
clips = sorted((work / "batch").glob("**/*.mp4"))
assert len(clips) >= 2, clips
print(f"Batch passed: {result['count']} clips, {len(clips)} files written")
print("Android bridge checks passed")
