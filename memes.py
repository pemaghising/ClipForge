"""Reaction endings appended after a clip: built-in emoji cards or the user's own GIF/MP4 files."""

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FOLDER = Path.home() / "Movies" / "ClipForge" / "Memes"
EMOJI_FONT = "/System/Library/Fonts/Apple Color Emoji.ttc"
FILE_TYPES = (".gif", ".mp4", ".mov", ".webm", ".m4v", ".png", ".jpg", ".jpeg")
NONE = "No meme"

SFX = Path(__file__).with_name("assets") / "sfx"
AUTO = "Auto (matches meme)"
SILENT = "No sound"
# Sound name: list of (file, start offset in seconds).
SOUNDS = {
    "Laugh": [("laugh", 0)],
    "Short laugh": [("laugh-short", 0)],
    "Ba-dum-tss + laugh": [("rimshot", 0), ("laugh-short", 0.55)],
    "Ba-dum-tss": [("rimshot", 0)],
    "Boom": [("boom", 0)],
    "Record scratch": [("scratch", 0)],
    "Sad trombone": [("sad-trombone", 0)],
    "Pop": [("pop", 0)],
}

# name: (emoji, caption, default sound)
BUILT_IN = {
    "😂 Crying laughing": ("😂😂😂", "", "Laugh"),
    "🤣 LOL": ("🤣", "LOL", "Short laugh"),
    "😂 हाहाहा": ("😂", "हाहाहा", "Laugh"),
    "🥁 Ba-dum-tss": ("🥁", "BA DUM TSS", "Ba-dum-tss + laugh"),
    "💀 I'm dead": ("💀", "I'M DEAD", "Boom"),
    "😳 Wait what?": ("😳", "WAIT WHAT?", "Record scratch"),
    "😐 Bruh": ("😐", "BRUH", "Sad trombone"),
}


def sound_choices():
    return [AUTO, *SOUNDS, SILENT]


def _sounds(sound, fallback):
    """Resolve a sound choice into [(wav path, offset)] and the length it needs."""
    name = fallback if sound in (None, "", AUTO) else sound
    if name not in SOUNDS:
        return [], 0
    parts = [(SFX / f"{file}.wav", offset) for file, offset in SOUNDS[name]]
    parts = [(path, offset) for path, offset in parts if path.is_file()]
    length = max((offset + _probe(path)[0] for path, offset in parts), default=0)
    return parts, length


def files():
    FOLDER.mkdir(parents=True, exist_ok=True)
    return sorted(
        p.name
        for p in FOLDER.iterdir()
        if p.suffix.lower() in FILE_TYPES and not p.name.startswith(".")
    )


def choices():
    return [NONE, *BUILT_IN, *files()]


def _probe(path):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    ).stdout
    data = json.loads(out or "{}")
    kinds = {s.get("codec_type") for s in data.get("streams", [])}
    try:
        seconds = float(data.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        seconds = 0
    return seconds, "audio" in kinds


def _card(emoji, caption, style, path, text_layer):
    """Draw one transparent card: big emoji with an optional caption below."""
    font = ImageFont.truetype(EMOJI_FONT, 160)  # Apple's emoji font only renders at 160.
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    width = int(probe.textlength(emoji, font=font)) + 40
    strip = Image.new("RGBA", (max(width, 200), 220))
    ImageDraw.Draw(strip).text((20, 20), emoji, font=font, embedded_color=True)
    strip = strip.crop(strip.getbbox())
    scale = min(3.0, 880 / strip.width)
    strip = strip.resize((int(strip.width * scale), int(strip.height * scale)), Image.LANCZOS)
    parts = [strip]
    if caption:
        label = path.with_name("meme-caption.png")
        text_layer(
            dict(
                style,
                hook=caption,
                keyword="",
                size=150,
                color="#ffdb45",
                accent="#ffdb45",
                outline=7,
                preserve_case=True,
            ),
            label,
        )
        with Image.open(label) as im:
            text = im.convert("RGBA")
        if text.getbbox():
            parts.append(text.crop(text.getbbox()))
    gap = 30
    card = Image.new("RGBA", (960, sum(p.height for p in parts) + gap * (len(parts) - 1)))
    y = 0
    for p in parts:
        card.alpha_composite(p, ((960 - p.width) // 2, y))
        y += p.height + gap
    card.save(path)


def _still(path, seconds):
    return ["-loop", "1", "-framerate", "30", "-t", str(seconds), "-i", str(path)]


def prepare(name, style, folder, text_layer, sound=AUTO):
    """Return ffmpeg input args, the ending length, own-audio flag and sound effects."""
    if name in BUILT_IN:
        emoji, caption, default = BUILT_IN[name]
        sounds, need = _sounds(sound, default)
        seconds = round(min(3.0, max(2.0, need)), 2)
        path = Path(folder) / "meme.png"
        _card(emoji, caption, style, path, text_layer)
        return dict(args=_still(path, seconds), seconds=seconds, audio=False, pop=True, sounds=sounds)
    path = FOLDER / name
    if not path.is_file():
        raise ValueError(f"Meme file not found: {name}")
    length, audio = _probe(path)
    if path.suffix.lower() in (".png", ".jpg", ".jpeg"):
        # Pictures have no sound of their own, so Auto adds a laugh.
        sounds, need = _sounds(sound, "Laugh")
        seconds = round(min(3.0, max(2.0, need)), 2)
        return dict(args=_still(path, seconds), seconds=seconds, audio=False, pop=True, sounds=sounds)
    seconds = round(min(4.0, max(1.5, length or 2.5)), 2)
    # Auto keeps the clip's own sound; silent GIFs get a laugh.
    sounds, _ = _sounds(sound, "" if audio else "Laugh")
    loop = ["-ignore_loop", "0"] if path.suffix.lower() == ".gif" else ["-stream_loop", "-1"]
    args = loop + ["-t", str(seconds), "-i", str(path)]
    return dict(args=args, seconds=seconds, audio=audio, pop=False, sounds=sounds)
