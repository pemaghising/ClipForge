"""Platform layer shared by the macOS app and the Android (Chaquopy) build.

Everything that differs between the two targets lives here: where user data is
stored, where the bundled command line tools are, which fonts exist and which
hardware encoder to ask FFmpeg for.
"""

import os
import sys
from pathlib import Path

ANDROID = hasattr(sys, "getandroidapilevel") or os.environ.get("CLIPFORGE_PLATFORM") == "android"


def _tool(name):
    """Resolve a bundled command line tool, falling back to PATH lookup."""
    override = os.environ.get(f"CLIPFORGE_{name.upper()}")
    if override:
        return override
    home = os.environ.get("CLIPFORGE_TOOLS")
    if home:
        candidate = Path(home) / name
        if candidate.exists():
            return str(candidate)
    return name


if ANDROID:
    ROOT = Path(os.environ.get("CLIPFORGE_HOME", "/data/local/tmp/ClipForge"))
    FONTS = Path(os.environ.get("CLIPFORGE_FONTS", str(ROOT / "fonts")))
    EMOJI_FONT = str(FONTS / "NotoColorEmoji.ttf")
    # Android exposes H.264 through MediaCodec rather than VideoToolbox.
    HW_ENCODER = "h264_mediacodec"
    HW_ARGS = []
    MOVIES = Path(os.environ.get("CLIPFORGE_MOVIES", str(ROOT / "Movies")))
else:
    ROOT = Path(os.environ.get("CLIPFORGE_HOME", str(Path.home() / "Library/Application Support/ClipForge")))
    FONTS = Path(os.environ.get("CLIPFORGE_FONTS", "/System/Library/Fonts/Supplemental"))
    EMOJI_FONT = "/System/Library/Fonts/Apple Color Emoji.ttc"
    HW_ENCODER = "h264_videotoolbox"
    HW_ARGS = ["-allow_sw", "0"]
    MOVIES = Path(os.environ.get("CLIPFORGE_MOVIES", str(Path.home() / "Movies")))

CACHE = ROOT / "Sources"
FFMPEG = _tool("ffmpeg")
FFPROBE = _tool("ffprobe")
