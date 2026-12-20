"""Local, bounded-memory editing decisions shared by previews and exports."""

from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from cfplatform import ANDROID, FFMPEG

ANIMATIONS = [
    "Reveal",
    "Mask Reveal",
    "Kinetic",
    "Marker",
    "Blur to Focus",
    "Word Cascade",
    "Underline",
    "Cinematic",
    "Breaking News",
    "Slide",
    "Fade",
    "Words",
    "Static",
    "Pop",
]


def levels(media, offset, duration, run, report, event):
    if not media["audio"]:
        return []
    report("Measuring audio", 0)
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "level.raw"
        run(
            [
                FFMPEG,
                "-v",
                "error",
                "-nostdin",
                "-ss",
                str(offset),
                "-t",
                str(duration),
                "-i",
                media["path"],
                "-vn",
                "-ac",
                "1",
                "-ar",
                "8000",
                "-f",
                "s16le",
                str(path),
            ],
            report,
            event,
        )
        if path.stat().st_size < 1600:
            return []
        if ANDROID:
            from array import array
            from math import log10

            # The arm64 APK uses little-endian PCM and ships without NumPy.
            values = []
            with path.open("rb") as pcm:
                while len(block := pcm.read(1600)) == 1600:
                    energy = sum(x * x for x in array("h", block))
                    values.append(10 * log10(1 + energy / 800) - 90.31)
            return values
        import numpy as np

        samples = np.memmap(path, dtype="<i2", mode="r")
        blocks = samples[: len(samples) // 800 * 800].reshape(-1, 800)
        # One RMS measurement per tenth of a second.
        return (
            10
            * np.log10(
                1 + np.einsum("ij,ij->i", blocks, blocks, dtype=np.float64) / 800
            )
            - 90.31
        )


def decisions(db, style, duration):
    gaps, accents = [], []
    if ANDROID or len(db) < 5 or max(db) < -50:
        return gaps, accents
    import numpy as np

    if style.get("silence") or style.get("jump"):
        threshold = min(-32, np.percentile(db, 85) - 24)
        boundaries = np.flatnonzero(np.diff(np.r_[False, db < threshold, False]))
        for first, last in boundaries.reshape(-1, 2):
            if last - first >= (6 if style.get("jump") else 11):
                gaps.append(((first + 2) / 10, (last - 2) / 10))
    for i in np.argsort(-db):
        t = float(i) / 10
        if t < 0.5 or t > duration - 0.5 or any(abs(t - a) < 5 for a in accents):
            continue
        accents.append(t)
        if len(accents) >= max(1, int(duration / 7)):
            break
    return gaps, accents


def story_peak(db, reactions, duration):
    """Prefer a visible reaction after the setup, then sound or the final quarter."""
    candidates = [(t, score) for t, score in reactions if duration * .35 <= t < duration - .2]
    if candidates:
        return max(candidates, key=lambda item: item[1])[0]
    first = round(duration * 3.5)
    later = db[first:-2]
    if len(later) and max(later) > -50 and max(later) - min(later) > 3:
        return (first + max(range(len(later)), key=later.__getitem__)) / 10
    return duration * .75


def prepend_teaser(graph, audio, width, height, length):
    """Use a second seek so the decoder need not buffer the entire clip."""
    graph += (
        f",setsar=1[story];[1:V:0]fps=30,split[teaserWide][teaserBack];"
        f"[teaserBack]scale=180:320:force_original_aspect_ratio=increase,crop=180:320,"
        f"boxblur=12:1,eq=brightness=-0.2,scale={width}:{height}[wash];"
        f"[teaserWide]scale={width}:{height}:force_original_aspect_ratio=decrease:"
        "force_divisible_by=2[teaserFront];[wash][teaserFront]overlay=(W-w)/2:(H-h)/2,setsar=1,"
        f"tpad=stop_mode=clone:stop_duration={length},trim=duration={length},setpts=PTS-STARTPTS[intro];"
        "[intro][story]concat=n=2:v=1:a=0,fps=30"
    )
    if audio:
        graph += (
            f"[joined];[1:a:0]aresample=48000,apad=whole_dur={length},atrim=duration={length},"
            f"asetpts=PTS-STARTPTS,afade=out:st={length-.06}:d=0.06[lead];"
            f"[lead]{audio}concat=n=2:v=0:a=1[storyaudio];[joined]null"
        )
        audio = "[storyaudio]"
    return graph, audio


def edit_graph(graph, media, style, duration, width, height, db, reaction=None):
    """Time-align cuts on 30 fps video and 1,600-sample audio blocks."""
    gaps, accents = decisions(db, style, duration)
    sound = media["audio"]
    audio = "aresample=48000,asetpts=PTS-STARTPTS"
    if style.get("cleanup"):
        audio += ",highpass=f=75,afftdn=nr=9:nf=-42,acompressor=threshold=0.14:ratio=2:attack=10:release=130"
        # The noise filter delays sound by about 20 ms; pull it back into sync.
        audio += ",atrim=start=0.02,asetpts=PTS-STARTPTS,apad=pad_dur=0.02"
    if style.get("punch") or style.get("jump"):
        times = accents if style.get("punch") else []
        if style.get("jump"):
            times = times + [end for _, end in gaps]
        when = "+".join(f"between(t,{t:.3f},{t + 1.35:.3f})" for t in times[:60])
        if when:
            # Switch directly to a stable second composition on emphasis beats.
            graph += f",split[wide][close];[close]crop=trunc(iw*.91/2)*2:trunc(ih*.91/2)*2,scale={width}:{height}[detail];[wide][detail]overlay=enable='{when}'"
    if gaps:
        # Cut picture and sound at identical timestamps, then join the pieces.
        keep, cursor = [], 0.0
        for a, b in gaps:
            if a > cursor:
                keep.append((cursor, a))
            cursor = b
        if cursor < duration:
            keep.append((cursor, duration))
        k = len(keep)
        graph += f",split={k}" + "".join(f"[s{i}]" for i in range(k))
        for i, (a, b) in enumerate(keep):
            graph += f";[s{i}]trim=start={a:.4f}:end={b:.4f},setpts=PTS-STARTPTS[c{i}]"
        if sound:
            graph += f";[0:a:0]{audio},asplit={k}" + "".join(
                f"[t{i}]" for i in range(k)
            )
            for i, (a, b) in enumerate(keep):
                graph += f";[t{i}]atrim=start={a:.4f}:end={b:.4f},asetpts=PTS-STARTPTS[d{i}]"
            pairs = "".join(f"[c{i}][d{i}]" for i in range(k))
            graph += f";{pairs}concat=n={k}:v=1:a=1[picture][voice];[picture]null"
        else:
            pairs = "".join(f"[c{i}]" for i in range(k))
            graph += f";{pairs}concat=n={k}:v=1:a=0[picture];[picture]null"
        duration = sum(b - a for a, b in keep)
    elif sound:
        graph += f"[picture];[0:a:0]{audio}[voice];[picture]null"
    if style.get("replay") and duration > 1:
        peak = (
            reaction
            if reaction is not None
            else (accents[0] if accents else duration - 0.6)
        )
        peak -= sum(max(0, min(peak, b) - a) for a, b in gaps)
        length = min(1.4, duration * 0.5)
        start = min(duration - length, max(0, peak - length * 0.55))
        segment = f"start={start:.5f}:duration={length:.5f}"
        graph += f",split[normal][r];[r]trim={segment},setpts=(PTS-STARTPTS)/0.7,fps=30[slow];[normal][slow]concat=n=2:v=1:a=0,fps=30"
        if sound:
            graph += f"[picture2];[voice]asplit[original][echo];[echo]atrim={segment},asetpts=PTS-STARTPTS,atempo=0.7[slowvoice];[original][slowvoice]concat=n=2:v=0:a=1[replayed];[picture2]null"
        duration += length / 0.7
    return (
        graph,
        duration,
        "[replayed]" if style.get("replay") and duration > 1 else "[voice]",
    )


def loop_graph(graph, audio, duration):
    # Rotate the first ten frames into the end and blend across the original cut.
    overlap = 10 / 30
    length = duration - overlap
    # FFmpeg 7 drops the frame rate in setpts. Restore it on both xfade inputs.
    graph += (
        ",fps=30,split[body][head];"
        "[body]trim=start_frame=10,setpts=PTS-STARTPTS,fps=30[rest];"
        "[head]trim=end_frame=10,setpts=PTS-STARTPTS,fps=30[opening];"
        f"[rest][opening]xfade=transition=fade:duration={overlap}:"
        f"offset={duration - 2 * overlap},format=yuv420p"
    )
    if audio:
        # FFmpeg 7 needs one extra sample on a split input to flush the crossfade.
        graph += (
            f"[cycle];{audio}asplit[abody][ahead];"
            f"[abody]atrim=start={overlap},asetpts=PTS-STARTPTS[arest];"
            f"[ahead]atrim=end={overlap},asetpts=PTS-STARTPTS,apad=pad_len=1[aopening];"
            f"[arest][aopening]acrossfade=d={overlap}[cycleaudio];[cycle]null"
        )
        audio = "[cycleaudio]"
    return graph, audio, length


def brand_layer(style, folder, text_layer):
    mark = Image.new("RGBA", (960, 160))
    if style.get("logo"):
        with Image.open(style["logo"]) as img:
            icon = ImageOps.contain(img.convert("RGBA"), (112, 112))
            mark.alpha_composite(icon, (8, 24))
    if style.get("handle", "").strip():
        label = folder / "handle.png"
        text_layer(
            dict(
                style,
                preserve_case=True,
                hook=style["handle"][:42],
                size=48,
                outline=2,
                accent=style["color"],
                keyword="",
            ),
            label,
        )
        with Image.open(label) as img:
            box = img.getbbox()
            if box:
                text = ImageOps.contain(img.crop(box), (800, 75))
                mark.alpha_composite(
                    text, (136 if style.get("logo") else 8, (160 - text.height) // 2)
                )
    mark.putalpha(
        mark.getchannel("A").point(lambda p: p * style.get("opacity", 65) / 100)
    )
    mark.save(folder / "brand.png")


def animate(style, layer, folder, end, text_layer):
    name = style["animation"]
    with Image.open(layer) as im:
        final = im.convert("RGBA")
    count = max(2, min(25, int(end * 17)))
    if name in ("Word Cascade", "Kinetic"):
        total = len(style["hook"].split())
        for i in range(1, min(total, 12) + 1):
            text_layer(
                dict(style, limit=total if i == 12 else i), folder / f"word{i}.png"
            )
    w, h = final.size
    box = final.getbbox()
    if not box:
        return 0
    x0, y0, x1, y1 = box
    if name == "Marker":
        text_layer(
            dict(style, accent="#141414", color="#141414", outline=0),
            folder / "ink.png",
        )
        ink = Image.open(folder / "ink.png").convert("RGBA")
    for i in range(count):
        t = i / (count - 1)
        p = 1 - (1 - t) ** 3
        canvas = Image.new("RGBA", final.size)
        draw = ImageDraw.Draw(canvas)
        if name == "Mask Reveal":
            canvas.alpha_composite(
                final.crop((0, 0, w, max(1, int(h * (0.12 + 0.88 * p)))))
            )
        elif name in ("Kinetic", "Word Cascade"):
            step = min(total, 12)
            position = min(step - 0.001, t * step * 1.25)
            n = int(position) + 1
            with Image.open(folder / f"word{n}.png") as im:
                part = im.convert("RGBA")
            if name == "Kinetic" and n > 1 and position < step - 0.01:
                with Image.open(folder / f"word{n - 1}.png") as previous:
                    part = Image.blend(
                        previous.convert("RGBA"),
                        part,
                        min(1, 0.45 + position - int(position)),
                    )
            canvas.alpha_composite(
                part, (0, round((1 - p) * (22 if name == "Kinetic" else 8)))
            )
        elif name == "Marker":
            right = int(x0 - 10 + (x1 - x0 + 20) * p)
            canvas.alpha_composite(final)
            draw.rectangle((x0 - 10, y0 - 4, right, y1 + 4), fill=style["accent"])
            canvas.alpha_composite(ink.crop((0, 0, max(1, right), h)))
        elif name == "Blur to Focus":
            canvas = final.filter(ImageFilter.GaussianBlur(10 * (1 - p)))
        elif name == "Underline":
            canvas.alpha_composite(final)
            draw.rounded_rectangle(
                (x0, y1 + 3, x0 + int((x1 - x0) * p), y1 + 12),
                radius=4,
                fill=style["accent"],
            )
        elif name == "Breaking News":
            left = int((1 - p) * -w)
            draw.rectangle((left, 0, left + w, h), fill="#181a20ed")
            draw.rectangle((left, 0, left + 12, h), fill=style["accent"])
            canvas.alpha_composite(final, (left, 0))
        else:
            canvas.alpha_composite(final, (0, int(16 * (1 - p))))
            canvas.putalpha(
                canvas.getchannel("A").point(lambda v: v * (0.25 + 0.75 * p))
            )
        canvas.save(folder / f"rise{i:02}.png", compress_level=1)
    return count
