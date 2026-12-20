import production
import time, math
import json, re, subprocess as sp, tempfile, shutil, os, signal
from pathlib import Path
from urllib.parse import urlparse, urlencode
from PIL import Image, ImageDraw, ImageFont

from cfplatform import ANDROID, ROOT, CACHE, FONTS, FFMPEG, FFPROBE, HW_ENCODER, HW_ARGS

CACHE.mkdir(parents=True, exist_ok=True)
PRESETS = {
    "Viral Hook": ("Auto", "Impact", "Reveal", "#ffdb45", 17, 0),
    "Podcast": ("Blur", "Arial Black", "Reveal", "#91f3cc", 20, 0),
    "Cinematic": ("Crop", "Georgia Bold", "Fade", "#ffe1bd", 62, 3),
    "High Energy": ("Crop", "DIN Condensed Bold", "Words", "#ff804a", 22, 0),
    "Minimal": ("Fit", "Arial Bold", "Static", "#ffffff", 18, 0),
    "Meme": ("Blur", "Impact", "Reveal", "#ffffff", 23, 0),
}


def seconds(s):
    s = str(s).strip()
    if not re.fullmatch(r"(?:\d+:){0,2}\d+(?:\.\d{1,3})?", s):
        raise ValueError("Use seconds or HH:MM:SS.fff")
    parts = list(map(float, s.split(":")))
    if any(p >= 60 for p in parts[1:]):
        raise ValueError("Invalid timestamp")
    return sum(v * 60**i for i, v in enumerate(parts[::-1]))


def check_range(a, b, start, end):
    if not start <= a < b <= end + 0.001:
        raise ValueError(f"Enter a start and end within {start:g}–{end:g} seconds")


def source_bounds(media):
    section = media.get("section")
    if section is not None:
        return tuple(section)
    return 0, media["duration"]


def rows(data, duration, start=0):
    result = []
    for line in data.splitlines():
        if not line.strip():
            continue
        span, _, note = line.partition("|")
        a, sep, b = span.partition("-")
        if not sep:
            raise ValueError("Expected start - end | optional topic")
        a, b = seconds(a), seconds(b)
        check_range(a, b, start, duration)
        result.append((a, b, note.strip()))
    return result


def post(m, a, note="", i=0, open_loop=False):
    chapter = next(
        (
            c["title"]
            for c in m.get("chapters") or []
            if c["start_time"] <= a < c["end_time"]
        ),
        None,
    )
    if open_loop:
        note = note.partition("=>")[0].strip()
    topic = (note or chapter or m["title"]).split(" | ")[0].strip()[:95]
    words = re.findall(r"[^\W_]+", topic)
    short = topic if len(topic) <= 44 else " ".join(words[:5])[:42]
    if re.search(r"[\u0900-\u097f]", topic):
        # Keep vowel signs and conjuncts attached to the original words.
        words = re.findall(r"[\w\u0900-\u0963\u0966-\u097f\u200c\u200d]+", topic)
        sentence = re.split(r"(?<=[?।!])\s+", topic, maxsplit=1)[0]
        short = sentence if len(sentence) <= 60 else " ".join(sentence.split()[:5])
    hook = [
        short,
        "A closer look at " + short,
        short + " — your take?",
        "Let’s talk about " + short,
        "A moment from " + short,
    ][i % 5]
    if open_loop:
        if short.endswith(("?", "？")):
            hook = short
        elif re.search(r"[\u0900-\u097f]", topic):
            hook = ["त्यसपछि के भयो?", "तपाईंले याद गर्नुभयो?", "किन यस्तो भयो?"][i % 3]
        else:
            hook = ["What happened next?", "Did you catch it?", "What would you do?"][i % 3]
    tags = list(
        dict.fromkeys(
            "#" + w.capitalize()
            for w in words
            if len(w) > 3
            and w.lower()
            not in "with this that from what your about when episode".split()
        )
    )[:6]
    title = [topic, "A closer look at " + topic, "In focus — " + topic][i % 3]
    caption = [
        topic + "\nWhat stood out to you?",
        topic + "\nDo you agree?",
        topic + "\nWhat would you add?",
    ][i % 3]
    return hook, title + "\n\n" + caption + "\n\n" + " ".join(tags)


def probe(path):
    p = json.loads(
        sp.check_output(
            [
                FFPROBE,
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(path),
            ]
        )
    )
    v = next(
        (
            v
            for v in p["streams"]
            if v["codec_type"] == "video" and not v["disposition"]["attached_pic"]
        ),
        None,
    )
    if not v:
        raise ValueError("No usable video")
    rotation = next(
        (
            item["rotation"]
            for item in v.get("side_data_list", [])
            if "rotation" in item
        ),
        0,
    )
    width, height = v["width"], v["height"]
    if abs(rotation) % 180 == 90:
        width, height = height, width
    return dict(
        path=str(path),
        title=Path(path).stem,
        duration=float(p["format"]["duration"]),
        w=width,
        h=height,
        codec=v["codec_name"],
        audio_duration=next(
            (
                float(stream["duration"])
                for stream in p["streams"]
                if stream["codec_type"] == "audio"
                and stream.get("duration") not in (None, "N/A")
            ),
            None,
        ),
        audio=next(
            (x["codec_name"] for x in p["streams"] if x["codec_type"] == "audio"), None
        ),
    )


class Cancelled(Exception):
    pass


def run(cmd, report, event, length=0):
    lines = []
    with tempfile.TemporaryFile() as err:
        p = sp.Popen(cmd, stdout=sp.PIPE, stderr=err, text=True, start_new_session=True)
        import threading

        done = threading.Event()

        def watch():
            while not done.wait(0.15):
                if event.is_set() and p.poll() is None:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    return

        threading.Thread(target=watch, daemon=True).start()
        try:
            for line in p.stdout:
                if line.startswith("out_time_us=") and length:
                    t = line.split("=")[1].strip()
                    if t.isdigit():
                        report("Rendering", min(99, int(float(t) / 10000 / length)))
                elif line.startswith("DL"):
                    n = re.search(r"([\d.]+)%", line)
                    if n:
                        report("Downloading", int(float(n[1])))
                else:
                    lines.append(line)
            p.wait()
        finally:
            done.set()
        if event.is_set():
            raise Cancelled()
        if p.returncode:
            err.seek(0)
            raise RuntimeError(
                err.read().decode(errors="replace")[-650:] or "Process failed"
            )
    return "".join(lines)


def downloader():
    local_downloader = Path(__file__).resolve().parent / ".runtime/bin/yt-dlp"
    return [
        str(local_downloader) if local_downloader.exists() else "yt-dlp",
        "--ignore-config",
        "--no-warnings",
        "--socket-timeout",
        "15",
    ]


def search_youtube(
    query, recent, report, event, hours=0, ranking="Relevance", channel=None
):
    report("Searching YouTube", 0)
    target = f"ytsearch15:{query}"
    if recent:
        target = "https://www.youtube.com/results?" + urlencode(
            {"search_query": query, "sp": "CAI="}
        )
    if channel:
        if not re.fullmatch(r"UC[\w-]{22}", channel):
            raise ValueError("Choose a YouTube channel")
        target = f"https://www.youtube.com/channel/{channel}/videos"
    output = run(
        downloader()
        + ["--extractor-args", "youtubetab:approximate_date"]
        + ["--flat-playlist", "--playlist-end", "15", "--dump-json", target],
        report,
        event,
    )
    results = []
    for line in output.splitlines():
        video = json.loads(line)
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video.get("id", "")):
            continue
        if video.get("live_status") in ("is_live", "is_upcoming") or not video.get(
            "duration"
        ):
            continue
        video["url"] = "https://www.youtube.com/watch?v=" + video["id"]
        timestamp = video.get("timestamp") or video.get("release_timestamp")
        age = max(1, (time.time() - timestamp) / 3600) if timestamp else None
        if hours and (not age or age > hours):
            continue
        video["age_hours"] = age
        results.append(video)
    if ranking == "Hidden gems":
        # Only inspect a few channels at a time on low-memory machines.
        results = results[:5]
        for index, video in enumerate(results):
            report("Checking channel reach", int(100 * index / len(results)))
            try:
                meta = youtube_metadata(video["url"], lambda *_: None, event)
            except (RuntimeError, ValueError):
                continue
            video["channel_id"] = meta.get("channel_id") or video.get("channel_id")
            video["followers"] = meta.get("channel_follower_count")
            video["likes"] = meta.get("like_count")
    for video in results:
        views = video.get("view_count") or 0
        age = video["age_hours"] or 720
        reach = views / video["followers"] if video.get("followers") else 0
        engagement = (video.get("likes") or 0) / max(1, views)
        video["score"] = round(
            min(
                100,
                12 * math.log10(1 + views / age)
                + 25 / (1 + age / 72)
                + min(20, reach * 10)
                + min(10, engagement * 200),
            )
        )
        video["reach"] = reach
    if ranking in ("Trending Nepal", "Hidden gems"):
        results.sort(
            key=lambda v: (v["reach"] if ranking == "Hidden gems" else 0, v["score"]),
            reverse=True,
        )
    return results


def youtube_metadata(url, report, event, comments=False):
    u = urlparse(url)
    if u.scheme != "https" or u.hostname not in (
        "www.youtube.com",
        "youtube.com",
        "m.youtube.com",
        "youtu.be",
        "music.youtube.com",
    ):
        raise ValueError("Enter an HTTPS YouTube link")
    base = downloader() + ["--no-playlist"]
    if comments:
        base += [
            "--write-comments",
            "--extractor-args",
            "youtube:max_comments=60,60,0,0;comment_sort=top",
        ]
    report("Reading YouTube metadata", 0)
    meta = json.loads(run(base + ["-J", url], report, event))
    if meta.get("is_live") or not re.fullmatch("[A-Za-z0-9_-]{11}", meta.get("id", "")):
        raise ValueError("Choose a single recorded video")
    return meta


def moments(url, report, event):
    meta = youtube_metadata(url, report, event, comments=True)
    duration = meta.get("duration") or 0
    items = list(meta.get("chapters") or [])
    seen = set()
    for comment in meta.get("comments") or []:
        text = comment.get("text", "")
        for match in re.findall(r"(?<![\d:])(?:\d+:)?\d+:[0-5]\d(?![\d:])", text):
            try:
                start = seconds(match)
            except ValueError:
                continue
            if start >= duration or start in seen:
                continue
            seen.add(start)
            items.append(
                dict(
                    start_time=start,
                    end_time=min(duration, start + 30),
                    title="Comment · " + text[:85],
                )
            )
    return dict(chapters=sorted(items, key=lambda c: c["start_time"]))


def youtube(url, quality, report, event, section=None, metadata=None):
    base = downloader() + ["--no-playlist"]
    meta = metadata or youtube_metadata(url, report, event)
    cache_key = f"{meta['id']}-{quality}"
    section_args = []
    container = "mkv"
    formats = f"bv[height<={quality}]+ba/b[height<={quality}]/bv[height<={quality}]"
    if section is not None:
        a, b = section
        if not meta.get("duration"):
            raise ValueError("YouTube did not report a duration for this video")
        check_range(a, b, 0, meta["duration"])
        # Reuse a previously verified containing section during batch production.
        if metadata is not None:
            for candidate in CACHE.glob(cache_key + "-section-*"):
                match = re.fullmatch(
                    r"([0-9.]+)-([0-9.]+)", candidate.stem.split("-section-")[-1]
                )
                if not match:
                    continue
                low, high = map(float, match.groups())
                if low <= a < b <= high:
                    cached = probe(candidate)
                    if abs(cached["duration"] - (high - low)) <= 0.18:
                        report("Using cached range", 0)
                        return dict(
                            cached,
                            section=(low, high),
                            title=meta["title"],
                            chapters=meta.get("chapters"),
                            url=url,
                        )
        cache_key += f"-section-{a:.3f}-{b:.3f}"
        # Decode from the preceding keyframe so the file starts at the requested time.
        section_args = [
            "--download-sections",
            f"*{a:.3f}-{b:.3f}",
            "--force-keyframes-at-cuts",
            "--downloader-args",
            "ffmpeg_o:-f matroska -c:v libx264 -preset veryfast -crf 18 -threads 2 -c:a aac -b:a 192k",
        ]
        # MP4 edit lists preserve the requested start while copying H.264/AAC.
        streams = meta.get("formats", [])
        video = [
            f
            for f in streams
            if f.get("protocol") == "https"
            and (f.get("vcodec") or "").startswith("avc1")
            and f.get("acodec") == "none"
            and 0 < (f.get("height") or 0) <= int(quality)
        ]
        audio = [
            f
            for f in streams
            if f.get("protocol") == "https"
            and f.get("vcodec") == "none"
            and f.get("ext") == "m4a"
        ]
        if video and audio:
            best = max(video, key=lambda f: f["height"])
            formats = best["format_id"] + "+" + audio[-1]["format_id"]
            container = "mp4"
            section_args = [
                "--download-sections",
                f"*{a:.3f}-{b:.3f}",
                "--downloader-args",
                "ffmpeg_o:-progress pipe:1 -nostats",
            ]
    dest = CACHE / f"{cache_key}.{container}"
    if (CACHE / f"{cache_key}.mkv").exists():
        dest = CACHE / f"{cache_key}.mkv"
    if dest.exists():
        report("Using cached footage", 0)
        media = probe(dest)
    else:
        report("Downloading range" if section is not None else "Downloading video", 0)
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            download = [
                "--newline",
                "--progress-template",
                "download:DL%(progress._percent_str)s",
                "-f",
                formats,
                "--merge-output-format",
                container,
                "--remux-video",
                container,
                "-o",
                tmp + "/video.%(ext)s",
            ]
            info = Path(tmp) / "source.json"
            info.write_text(json.dumps(meta))
            run(
                base + download + section_args + ["--load-info-json", str(info)],
                lambda stage, n: report("Downloading range" if section else stage, n),
                event,
                b - a if section else 0,
            )
            downloaded = Path(tmp) / f"video.{container}"
            media = probe(downloaded)
            if section is not None and abs(media["duration"] - (b - a)) > 0.18:
                raise RuntimeError(
                    "YouTube returned an unexpected duration for this range"
                )
            if event.is_set():
                raise Cancelled()
            downloaded.replace(dest)
    media.update(
        path=str(dest), title=meta["title"], chapters=meta.get("chapters"), url=url
    )
    if section is not None:
        media["section"] = section
    return media


NEPALI_FONTS = {
    "Mukta ExtraBold": ("Mukta", "ExtraBold"),
    "Khand Bold": ("Khand", "Bold"),
    "Yantramanav Black": ("Yantramanav", "Black"),
    "Tiro Devanagari": ("Tiro Devanagari Hindi", "Regular"),
    "Kohinoor Bold": ("Kohinoor Devanagari", "Bold"),
}


def register_nepali_fonts(app):
    from PySide6.QtGui import QFontDatabase

    if app.property("nepaliFontsLoaded"):
        return
    directory = Path(__file__).resolve().parent / "assets" / "fonts"
    for file in directory.glob("*.ttf"):
        QFontDatabase.addApplicationFontFromData(file.read_bytes())
    app.setProperty("nepaliFontsLoaded", True)


def devanagari_layer(s, words, path, bands=None):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import (
        QColor,
        QFont,
        QGuiApplication,
        QImage,
        QPainter,
        QPainterPath,
        QPen,
    )

    # Desktop workers reuse the application's font and text shaping engine.
    app = QGuiApplication.instance() or QGuiApplication([])
    register_nepali_fonts(app)
    family, weight = NEPALI_FONTS.get(
        s.get("nepali_font"), NEPALI_FONTS["Yantramanav Black"]
    )
    font = QFont(family)
    font.setStyleName(weight)
    for size in range(s["size"], 15, -2):
        font.setPixelSize(size)
        font.setLetterSpacing(QFont.AbsoluteSpacing, -size * 0.02)
        # Measure shaped words by their ink, including marks above and below the baseline.
        gap = max(size * 0.155, 2 * s["outline"] + 3)
        lines = []
        line = QPainterPath()
        placed = []
        for word in words:
            glyphs = QPainterPath()
            glyphs.addText(0, 0, font, word)
            glyphs.setFillRule(Qt.WindingFill)
            bounds = glyphs.boundingRect()
            left = line.boundingRect().right() + gap if placed else 0
            if placed and left + bounds.width() > 880:
                lines.append((line.boundingRect(), placed))
                line = QPainterPath()
                placed = []
                left = 0
            glyphs.translate(left - bounds.left(), 0)
            line.addPath(glyphs)
            placed.append((word, glyphs))
        lines.append((line.boundingRect(), placed))
        leading = max(size * 0.12, 2 * s["outline"] + 5)
        height = sum(rect.height() for rect, _ in lines) + leading * (len(lines) - 1)
        if height <= 700 and all(rect.width() <= 880 for rect, _ in lines):
            break
    else:
        raise ValueError("Shorten the hook to fit the frame")
    image = QImage(960, int(height + 57), QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    highlight = s.get("keyword", "").upper().strip() or max(words, key=len)
    outline = QPen(QColor("#101014"), 2 * s["outline"])
    outline.setJoinStyle(Qt.RoundJoin)
    count = 0
    try:
        top = 24
        for rect, placed in lines:
            x = (960 - rect.width()) / 2
            visible = []
            for word, path_word in placed:
                count += 1
                if count > s.get("limit", 999):
                    break
                glyphs = path_word.translated(x, top - rect.top())
                visible.append((word, glyphs))
                painter.fillPath(glyphs.translated(0, 5), QColor(0, 0, 0, 140))
                if s["outline"]:
                    painter.strokePath(glyphs, outline)
            for word, glyphs in visible:
                painter.fillPath(
                    glyphs, QColor(s["accent"] if word == highlight else s["color"])
                )
            if bands is not None:
                bands.append(
                    (round(top - leading / 2), round(top + rect.height() + leading / 2))
                )
            top += rect.height() + leading
    finally:
        painter.end()
    if not image.save(str(path)):
        raise OSError("Could not save text overlay")
    return image.height()


def text_layer(s, path, bands=None):
    words = (s["hook"] if s.get("preserve_case") else s["hook"].upper()).split()
    if not words:
        return
    if len(s["hook"]) > 320:
        raise ValueError("Use a shorter hook (320 characters maximum)")
    if re.search(r"[\u0900-\u097f]", s["hook"]):
        try:
            return devanagari_layer(s, words, path, bands)
        except ImportError:
            # Android has no Qt; fall through to the Pillow renderer using the
            # bundled Devanagari face.
            s = dict(s, font="Noto Sans Devanagari")
    draw = ImageDraw.Draw(Image.new("L", (1, 1)))
    for size in range(s["size"], 15, -2):
        font = ImageFont.truetype(str(FONTS / (s["font"] + ".ttf")), size)
        lines = [""]
        for word in words:
            t = (lines[-1] + " " + word).strip()
            if lines[-1] and draw.textlength(t, font) > 880:
                lines.append(word)
            else:
                lines[-1] = t
        if (
            max(draw.textlength(t, font) for t in lines) <= 880
            and len(lines) * size < 560
        ):
            break
    else:
        raise ValueError("Shorten the hook to fit the frame")
    step = int(size * 1.22)
    im = Image.new("RGBA", (960, step * len(lines) + 50))
    d = ImageDraw.Draw(im)
    highlight = s.get("keyword", "").upper().strip() or max(words, key=len)
    count = 0
    for j, line in enumerate(lines):
        if bands is not None:
            bands.append(
                (j * step, (j + 1) * step if j + 1 < len(lines) else im.height)
            )
        x = (960 - d.textlength(line, font)) / 2
        for w in line.split():
            count += 1
            if count > s.get("limit", 999):
                continue
            for offset, color in [
                (6, "#00000099"),
                (0, s["accent"] if w == highlight else s["color"]),
            ]:
                d.text(
                    (x, 23 + j * step + offset),
                    w,
                    font=font,
                    anchor="lt",
                    fill=color,
                    stroke_width=s["outline"],
                    stroke_fill="#101014",
                )
            x += d.textlength(w + " ", font)
    im.save(path)
    return im.height


def reveal_frames(style, layer, folder, end):
    """Animate fixed line positions once, then let FFmpeg hold the last frame."""
    with Image.open(layer) as original:
        title = original.convert("RGBA")
    bands = []
    # Preserve outlines and shadows while bringing in the accent.
    text_layer(dict(style, accent=style["color"]), folder / "plain.png", bands)
    bands[0] = (0, bands[0][1])
    bands[-1] = (bands[-1][0], title.height)
    with Image.open(folder / "plain.png") as base:
        plain = base.convert("RGBA")
    frames = max(2, min(19, int(end * 15)))
    for index in range(frames):
        t = index / (frames - 1)
        accent = min(1, max(0, (t - 0.52) / 0.40))
        ink = Image.blend(plain, title, accent)
        canvas = Image.new("RGBA", title.size)
        for line, (top, bottom) in enumerate(bands):
            delay = 0.28 * line / max(1, len(bands) - 1)
            phase = min(1, max(0, (t - delay) / 0.56))
            eased = 1 - (1 - phase) ** 3
            part = ink.crop((0, top, title.width, bottom))
            opacity = min(1, (0.65 if line == 0 else 0) + phase * 2)
            part.putalpha(part.getchannel("A").point(lambda v: v * opacity))
            offset = round(min(18, (bottom - top) * 0.16) * (1 - eased))
            canvas.alpha_composite(part, (0, top + offset))
        canvas.save(folder / f"rise{index:02}.png", compress_level=1)
    return frames


def render(m, a, b, s, out, report, event, mode="export", software=False):
    start, end = source_bounds(m)
    check_range(a, b, start, end)
    duration = b - a
    W, H = (1080, 1920) if mode in ("export", "cover") else (360, 640)
    if mode == "cover":
        mode = "still"
    story = s.get("open_loop", False)
    payoff = ""
    if story:
        question, _, payoff = s["hook"].partition("=>")
        s = dict(s, hook=question.strip(), hold=min(s["hold"] or 3, 3))
        if mode != "still" and duration < 3:
            raise ValueError("Choose at least 3 seconds for Open loop, or turn it off.")
        s.update(replay=True, loop=True, meme="")
    layout = s["layout"]
    if layout == "Top / bottom":
        s = dict(s, zoom=0, punch=False, y=50)
    if layout == "Auto":
        layout = "Blur" if m["w"] > m["h"] * 0.8 else "Crop"
    src = [
        FFMPEG,
        "-nostdin",
        "-v",
        "error",
        "-y",
        "-filter_complex_threads",
        "2",
        "-threads",
        "2",
        "-ss",
        str(a - start),
        "-t",
        str(duration),
        "-i",
        m["path"],
    ]
    filt = "[0:V:0]fps=30,setsar=1,format=yuv420p,"
    fit = f"scale={W}:{H}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    if layout in ("Auto Frame", "Speaker", "Split screen"):
        import framing

        sample_duration = min(duration, 1) if mode == "still" else duration
        points = framing.track(
            m,
            a - start,
            sample_duration,
            report,
            event,
            Cancelled,
            layout,
            collect_motion=bool(s.get("replay")) and mode != "still",
        )
        filt += "{tracking_crop}"
    elif layout == "Top / bottom":
        # A fixed pair of overlapping crops retains the full width of a 16:9 shot.
        half = H // 2
        filt += (
            f"scale={W}:{half}:force_original_aspect_ratio=increase:force_divisible_by=2,"
            f"split[left][right];[left]crop={W}:{half}:0:(ih-oh)/2[top];"
            f"[right]crop={W}:{half}:iw-ow:(ih-oh)/2[bottom];"
            "[top][bottom]vstack,setsar=1,"
        )
    elif layout == "Blur":
        filt += f"split[bg][fg];[bg]scale=180:320:force_original_aspect_ratio=increase,crop=180:320,boxblur={s['blur']}:1,eq=brightness=-0.16,scale={W}:{H}[back];[fg]{fit}[front];[back][front]overlay=(W-w)/2:(H-h)/2,"
    elif layout == "Fit":
        filt += fit + f",pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,"
    else:
        filt += f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}:(iw-ow)*{s['pan'] / 100}:(ih-oh)/2,"
    if s["zoom"]:
        # Fractional sampling avoids whole-pixel jumps during a slow push-in.
        frames = max(1, round(min(duration, 8) * 30) - 1)
        inset = f"(1-1/(1+{s['zoom'] / 200}*(1-cos(PI*min(on/{frames},1)))))/2"
        coords = [
            f"{axis}*{inset}" if side == 0 else f"{axis}*(1-{inset})"
            for corner in range(4)
            for axis, side in (("W", corner % 2), ("H", corner // 2))
        ]
        filt += "perspective='" + ":".join(coords) + "':eval=frame,"
    filt += "eq=contrast=" + str(s["contrast"] / 100)
    with tempfile.TemporaryDirectory() as tmp:
        if layout in ("Auto Frame", "Speaker", "Split screen"):
            if layout == "Split screen" and points[0]:
                crop = framing.split_filter(m, points, s, Path(tmp), W, H)
            elif layout == "Split screen":
                crop = fit + f",pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black,"
            else:
                crop = framing.crop_filter(m, points, s, Path(tmp) / "crop.txt", W, H)
            filt = filt.replace("{tracking_crop}", crop)
        voice = None
        inputs = 1
        if mode != "still":
            db = []
            if any(s.get(k) for k in ("jump", "silence", "punch", "replay")):
                db = production.levels(m, a - start, duration, run, report, event)
            reaction = None
            reactions = []
            if s.get("replay") and duration > 1 and not ANDROID:
                import framing

                reactions = framing.track(
                    m, a - start, duration, report, event, Cancelled, "Reactions"
                )
                if reactions:
                    reaction = max(reactions, key=lambda x: x[1])[0]
            if story:
                reaction = production.story_peak(db, reactions, duration)
                teaser = min(45, max(36, round(duration * 6))) / 30
                offset = min(duration - teaser, max(0, reaction - .25))
                src += ["-ss", str(a - start + offset), "-t", str(teaser), "-i", m["path"]]
                inputs += 1
            filt, duration, label = production.edit_graph(
                filt, m, s, duration, W, H, db, reaction
            )
            if m["audio"]:
                voice = label
            if story:
                filt, voice = production.prepend_teaser(filt, voice, W, H, teaser)
                duration += teaser
        if layout == "Split screen" and s["y"] == 17:
            s = dict(s, y=50)
        layer = tmp + "/title.png"
        height = text_layer(s, layer)
        if height:
            anim = s["animation"]
            end = min(duration, s["hold"] or duration)
            src += ["-i", layer]
            scale = "(1-0.16*exp(-10*t)*cos(18*t))" if anim == "Pop" else "1"
            title_scale = f",scale=w='round({W * 8 // 9}*{scale})':h=-1:eval=frame"
            title_filters = f"format=rgba,loop=loop=-1:size=1:start=0,setpts=N/(30*TB),trim=duration={end}"
            frame_filters = None
            if anim in production.ANIMATIONS[:9] and mode != "still" and end >= 0.2:
                if anim == "Reveal":
                    count = reveal_frames(s, layer, Path(tmp), end)
                else:
                    count = production.animate(s, layer, Path(tmp), end, text_layer)
                if count:
                    src = src[:-2] + ["-framerate", "30", "-i", tmp + "/rise%02d.png"]
                    frame_filters = (
                        f"format=rgba,scale={W * 8 // 9}:-1,"
                        f"tpad=stop_mode=clone:stop_duration={end},trim=duration={end},"
                        f"fade=out:st={end - min(0.22, end / 4)}:d={min(0.22, end / 4)}:alpha=1"
                    )
            elif anim == "Words" and mode != "still":
                # Reveal whole words with cached transparent frames.
                frames = Path(tmp) / "words"
                frames.mkdir()
                final = s["hook"].split()
                for i in range(1, min(len(final), 12) + 1):
                    text_layer(
                        dict(s, limit=i if i < 12 else 999), frames / f"{i:02}.png"
                    )
                src = src[:-2] + [
                    "-framerate",
                    "7",
                    "-start_number",
                    "1",
                    "-i",
                    str(frames / "%02d.png"),
                ]
                frame_filters = f"format=rgba,scale={W * 8 // 9}:-1"
            elif anim != "Static" and mode != "still":
                # Fade at a stable size before the frame-by-frame pop scaling.
                title_filters += f",fade=in:st=0:d={min(0.12, end / 4)}:alpha=1,fade=out:st={max(0, end - 0.2)}:d=0.2:alpha=1"
            slide = f"+{H * 0.04}*exp(-12*t)" if anim == "Slide" else ""
            filt += f"[v];[{inputs}:v]{frame_filters or (title_filters + title_scale)}"
            filt += f"[txt];[v][txt]overlay=x='(W-w)*{s['x'] / 100}':y='(H-h)*{s['y'] / 100}{slide}':enable='lt(t,{end})'"
            inputs += 1
        if payoff.strip() and mode != "still":
            answer = Path(tmp) / "payoff.png"
            text_layer(dict(s, hook=payoff.strip(), keyword=""), answer)
            src += ["-i", str(answer)]
            reveal = duration - 2
            filt += (
                f"[beforeAnswer];[{inputs}:v]scale={W * 8 // 9}:-1[answer];"
                f"[beforeAnswer][answer]overlay=x=(W-w)*{s['x']/100}:y=(H-h)*{s['y']/100}:"
                f"enable='between(t,{reveal},{duration-.36})'"
            )
            inputs += 1
        if s.get("handle", "").strip() or s.get("logo"):
            production.brand_layer(s, Path(tmp), text_layer)
            src += ["-i", tmp + "/brand.png"]
            filt += f"[clean];[{inputs}:v]scale={W * 8 // 9}:-1[logo];[clean][logo]overlay=x=W*0.06:y=(H-h)*{s.get('brand_y', 82) / 100}"
            inputs += 1
        meme = s.get("meme", "") if mode != "still" else ""
        tail = None
        if meme and meme != "No meme":
            import memes

            tail = memes.prepare(
                meme, s, Path(tmp), text_layer, s.get("meme_sound", memes.AUTO)
            )
            src += tail["args"]
            k, extra = inputs, tail["seconds"]
            inputs += 1
            effects = []
            for path, offset in tail["sounds"]:
                src += ["-i", str(path)]
                effects.append((inputs, offset))
                inputs += 1
            pop = "(1-0.22*exp(-9*t)*cos(16*t))" if tail["pop"] else "1"
            # Apply the size cap in the animated scale to keep framesync stable.
            meme_scale = f"min(min({W},{W * 0.82}*{pop})/iw,{H * 0.7}/ih)"
            # Freeze and dim the last frame, then pop the reaction on top of it.
            filt += (
                f",tpad=stop_mode=clone:stop_duration={extra},"
                f"eq=brightness=-0.22:saturation=0.6:enable='gte(t,{duration})'[pre];"
                f"[{k}:v]fps=30,format=rgba,"
                f"scale=w='max(2,trunc(iw*{meme_scale}/2)*2)':"
                f"h='max(2,trunc(ih*{meme_scale}/2)*2)':eval=frame,"
                f"setsar=1,setpts=PTS-STARTPTS+{duration}/TB[meme];"
                f"[pre][meme]overlay=x=(W-w)/2:y=(H-h)/2:eof_action=pass:enable='gte(t,{duration})'"
            )
        elif s.get("loop") and mode != "still" and duration >= 1:
            filt, voice, duration = production.loop_graph(filt, voice, duration)
        filt += ",format=yuv420p[out]"
        music = s.get("music", "")
        audio_map = voice or "0:a:0?"
        if music and mode != "still":
            if not Path(music).is_file():
                raise ValueError("Select an existing music file")
            src += ["-stream_loop", "-1", "-i", music]
            filt += f";[{inputs}:a:0]volume={s['music_volume'] / 100},atrim=duration={duration}[bed]"
            if voice:
                filt += f";{voice}[bed]amix=inputs=2:duration=first:normalize=0[mix]"
            audio_map = "[mix]" if voice else "[bed]"
        if (voice or music) and mode != "still" and s["normalize"]:
            filt += ";" + audio_map + "loudnorm=I=-14:TP=-1:LRA=11[normalized]"
            audio_map = "[normalized]"
        if tail:
            if voice or music:
                filt += f";{audio_map}apad=whole_dur={duration + extra}[padded]"
                audio_map = "[padded]"
                layers = []
                if tail["audio"]:
                    filt += (
                        f";[{k}:a]aresample=48000,atrim=duration={extra},"
                        f"adelay={int(duration * 1000)}:all=1[memeaudio]"
                    )
                    layers.append("[memeaudio]")
                for n, (index, offset) in enumerate(effects):
                    room = max(0.1, extra - offset)
                    filt += (
                        f";[{index}:a]aresample=48000,volume=0.85,atrim=duration={room},"
                        f"afade=out:st={max(0, room - 0.3)}:d=0.3,"
                        f"adelay={int((duration + offset) * 1000)}:all=1[sfx{n}]"
                    )
                    layers.append(f"[sfx{n}]")
                if layers:
                    filt += (
                        f";[padded]{''.join(layers)}amix=inputs={len(layers) + 1}"
                        ":duration=first:normalize=0[withmeme]"
                    )
                    audio_map = "[withmeme]"
            duration += extra
        if mode != "still" and (voice or music):
            # Build a continuous sample clock after tempo changes and loudness resampling.
            filt += ";" + audio_map + "aresample=48000,asetpts=N/SR/TB[finished_audio]"
            audio_map = "[finished_audio]"
        cmd = src + ["-filter_complex", filt, "-map", "[out]"]
        if mode == "still":
            run(cmd + ["-frames:v", "1", str(out)], report, event)
            return
        cmd += [
            "-map",
            audio_map,
            "-t",
            str(duration),
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-progress",
            "pipe:1",
        ]
        crf, rate = {
            "Fast": ("23", "5M"),
            "Balanced": ("20", "8M"),
            "High": ("18", "12M"),
        }[s.get("quality", "Balanced")]

        def encode(sw):
            args = (
                ["-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", crf]
                if sw
                else [
                    "-c:v",
                    HW_ENCODER,
                    *HW_ARGS,
                    "-b:v",
                    rate if W == 1080 else "1300k",
                ]
            )
            run(cmd + args + [str(out)], report, event, duration)

        try:
            encode(software)
        except RuntimeError:
            if software:
                raise
            report("Retrying with CPU", 0)
            encode(True)
        info = probe(out)
        if (
            (info["w"], info["h"], info["codec"]) != (W, H, "h264")
            or abs(info["duration"] - duration) > 0.18
            or ((m["audio"] or music) and info["audio"] != "aac")
            or (
                info["audio_duration"] is not None
                and abs(info["audio_duration"] - duration) > 0.18
            )
        ):
            raise ValueError("Export verification failed")


def export_batch(m, jobs, folder, report, event, first_number=1):
    errors = []
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for n, (a, b, s, post_text) in enumerate(jobs, 1):
        if event.is_set():
            raise Cancelled()

        def progress(stage, value):
            report(f"{n}/{len(jobs)} · {stage}", value)

        try:
            progress("Preparing", 0)
            if shutil.disk_usage(folder).free < (b - a) * 1200000 + 50000000:
                raise ValueError("Free more disk space")
            with tempfile.TemporaryDirectory(dir=folder) as work:
                tmp = Path(work) / "clip"
                tmp.mkdir()
                render(m, a, b, s, tmp / "clip.mp4", progress, event)
                (tmp / "post.txt").write_text(post_text)
                (tmp / "edit.json").write_text(
                    json.dumps(
                        dict(start=a, end=b, style=s, source=m),
                        ensure_ascii=False,
                        indent=2,
                    )
                )
                run(
                    [
                        FFMPEG,
                        "-v",
                        "error",
                        "-ss",
                        str(
                            min(
                                s.get("cover_time", 1),
                                max(0, probe(tmp / "clip.mp4")["duration"] - 0.1),
                            )
                        ),
                        "-i",
                        str(tmp / "clip.mp4"),
                        "-frames:v",
                        "1",
                        str(tmp / "cover.jpg"),
                    ],
                    progress,
                    event,
                )
                name = (
                    re.sub(r"[^\w\u0900-\u097f -]", "", m["title"])[:45].strip()
                    or "Video"
                )
                number = first_number + n - 1
                dest = folder / f"{name} {number:02}"
                i = 1
                while dest.exists():
                    i += 1
                    dest = folder / f"{name} {number:02} ({i})"
                tmp.rename(dest)
        except Cancelled:
            raise
        except Exception as e:
            errors.append(f"Clip {n} — {e}")
    if errors:
        raise RuntimeError("\n".join(errors))
    return folder


def parse_batch(data, default_url=""):
    url = default_url.strip()
    clips = []
    seen = set()
    for number, raw in enumerate(data.splitlines(), 1):
        line = raw.strip().strip("\ufeff")
        if not line or line.startswith("```"):
            continue
        if line.startswith("https://"):
            url = line
            if urlparse(url).hostname not in (
                "youtube.com",
                "www.youtube.com",
                "m.youtube.com",
                "youtu.be",
                "music.youtube.com",
            ):
                raise ValueError(f"Line {number} needs a YouTube URL")
            continue
        if not url:
            raise ValueError(f"Paste a YouTube URL before line {number}")
        span, *fields = [part.strip() for part in line.split("|")]
        if len(fields) > 3:
            raise ValueError(f"Line {number} has extra | separators")
        hook, caption, tags = (fields + ["", "", ""])[:3]
        try:
            a, b, _ = rows(span.replace("–", "-").replace("—", "-"), float("inf"))[0]
        except (ValueError, IndexError):
            raise ValueError(f"Check line {number} — use 03:30 - 04:05 | Hook")
        key = (url, a, b)
        if key not in seen:
            clips.append((url, a, b, hook, caption, tags))
            seen.add(key)
    if not clips:
        raise ValueError("Add a time range below the link")
    return clips


def auto_produce(url, data, quality, style, folder, report, event):
    clips = parse_batch(data, url)
    errors = []
    metadata = {}
    for index, (source, a, b, hook, caption, tags) in enumerate(clips, 1):
        if event.is_set():
            raise Cancelled()

        def progress(label, percent):
            report(f"{index}/{len(clips)} · {label.removeprefix('1/1 · ')}", percent)

        try:
            if source not in metadata:
                metadata[source] = youtube_metadata(source, progress, event)
            media = youtube(
                source, quality, progress, event, (a, b), metadata=metadata[source]
            )
            suggestion, copy = post(media, a, hook, open_loop=style.get("open_loop", False))
            if caption or tags:
                copy = "\n\n".join(
                    part for part in (hook.partition("=>")[0].strip() or suggestion, caption, tags) if part
                )
            options = dict(
                style, hook=(hook or suggestion) if style.get("show_hook", True) else ""
            )
            if options.get("open_loop"):
                options["meme"] = ""
            if options["layout"] == "Auto":
                options["layout"] = "Top / bottom"
            if options["layout"] == "Top / bottom":
                options.update(zoom=0, frame_zoom=0, punch=False, jump=False, y=50)
            export_batch(
                media,
                [(a, b, options, copy)],
                folder,
                progress,
                event,
                first_number=index,
            )
        except Cancelled:
            raise
        except Exception as error:
            errors.append(f"Range {index} — {error}")
    if errors:
        raise RuntimeError("\n".join(errors))
    return Path(folder)
