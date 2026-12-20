"""Track the crop center from small sampled frames, retaining only coordinates."""

from functools import lru_cache
from pathlib import Path
import subprocess

from cfplatform import FFMPEG

import cv2
import numpy as np

cv2.setNumThreads(1)
MODEL = Path(__file__).parent / "assets/yunet.onnx"
RATE = 10
_cache = {}


@lru_cache(maxsize=1)
def detector():
    return cv2.FaceDetectorYN.create(str(MODEL), "", (480, 288), 0.62, 0.3, 200)


def track(
    media,
    offset,
    duration,
    report,
    event,
    cancelled,
    mode="Auto Frame",
    collect_motion=False,
):
    source = Path(media["path"])
    identity = (source, source.stat().st_mtime_ns, offset, duration)
    motion_key = (*identity, "Reactions", True)
    measure = mode in ("Speaker", "Reactions") or collect_motion
    key = (*identity, mode, measure)
    if key in _cache:
        return _cache[key]
    report("Finding faces", 0)
    width, height = media["w"], media["h"]
    ratio = min(480 / width, 288 / height)
    w, h = max(2, round(width * ratio)), max(2, round(height * ratio))
    command = [
        FFMPEG,
        "-nostdin",
        "-v",
        "error",
        "-threads",
        "2",
        "-ss",
        str(offset),
        "-t",
        str(duration),
        "-i",
        str(source),
        "-map",
        "0:V:0",
        "-vf",
        f"fps={RATE}:round=up,scale={w}:{h}:flags=fast_bilinear",
        "-threads",
        "1",
        "-pix_fmt",
        "bgr24",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    previous = None
    points = []
    center = None
    mouths = MouthMotion()
    right_points = []
    scores = []
    with subprocess.Popen(command, stdout=subprocess.PIPE) as process:
        try:
            index = 0
            while True:
                if event.is_set():
                    raise cancelled()
                raw = process.stdout.read(w * h * 3)
                if len(raw) != w * h * 3:
                    break
                frame = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
                small = cv2.resize(frame, (48, 27), interpolation=cv2.INTER_AREA)
                cut = previous is not None and cv2.absdiff(previous, small).mean() > 22
                previous = small
                t = index / RATE
                index += 1
                if not cut and (index - 1) % (2 if measure else 5):
                    continue
                report("Finding faces", min(99, int(100 * t / duration)))
                padded = cv2.copyMakeBorder(
                    frame, 0, 288 - h, 0, 480 - w, cv2.BORDER_CONSTANT
                )
                faces = detector().detect(padded)[1]
                if faces is None:
                    if center is not None:
                        points.append((t, *center, False))
                    continue
                candidates = [
                    ((x + fw / 2) / w, (y + fh / 2) / h, fw * fh)
                    for x, y, fw, fh, *_ in faces
                ]
                if measure:
                    speaker, score = mouths.measure(frame, faces, cut)
                    if score > 4:
                        scores.append((t, score))
                    if mode == "Reactions":
                        continue
                if mode == "Split screen":
                    if len(candidates) < 2:
                        continue
                    candidates = sorted(
                        sorted(candidates, key=lambda c: c[2], reverse=True)[:2]
                    )
                    left, right = candidates[0], candidates[-1]
                    if not points:
                        t = 0
                    # Hold the framing through small nods and missed detections.
                    for track_points, face in ((points, left), (right_points, right)):
                        x, y = face[:2]
                        if track_points and not cut:
                            _, px, py, _ = track_points[-1]
                            x = px if abs(px - x) < 0.025 else (px + x) / 2
                            y = py if abs(py - y) < 0.025 else (py + y) / 2
                        track_points.append((t, x, y, cut))
                    center = left[:2]
                    continue
                largest = max(c[2] for c in candidates)
                if center is None:
                    target = max(candidates, key=lambda c: c[2])
                else:
                    target = min(
                        (c for c in candidates if c[2] >= largest * 0.45),
                        key=lambda c: abs(c[0] - center[0]),
                    )
                if mode == "Speaker":
                    if speaker is not None and len(faces) > 1:
                        target = candidates[speaker]
                        if center and abs(target[0] - center[0]) > 0.16:
                            cut = True
                x, y, _ = target
                if center is None:
                    t = 0
                elif not cut:
                    x = (
                        center[0]
                        if abs(x - center[0]) < 0.016
                        else 0.65 * x + 0.35 * center[0]
                    )
                    y = (
                        center[1]
                        if abs(y - center[1]) < 0.025
                        else 0.5 * y + 0.5 * center[1]
                    )
                center = (x, y)
                points.append((t, x, y, cut))
            if process.wait() or not index:
                raise ValueError("Could not read video for Auto Frame")
        finally:
            if process.poll() is None:
                process.kill()
    if mode == "Split screen":
        points = (points, right_points)
    elif mode == "Reactions":
        points = scores
    if measure:
        _cache[motion_key] = scores
    while len(_cache) >= 12:
        _cache.pop(next(iter(_cache)))
    _cache[key] = points
    return points


def crop_filter(media, points, style, path, width, height):
    # Crop in source pixels before upscaling to keep the Intel CPU workload low.
    w, h = media["w"], media["h"]
    zoom = 1 + style.get("frame_zoom", 0) / 100
    unit = min(w / width, h / height) / zoom
    cw, ch = max(2, int(unit * width / 2) * 2), max(2, int(unit * height / 2) * 2)

    def position(x, y):
        return (
            min(w - cw, max(0, round(w * x - cw / 2))),
            min(h - ch, max(0, round(h * y - ch * 0.36))),
        )

    if points:
        initial = position(*points[0][1:3])
    else:
        initial = (round((w - cw) * style["pan"] / 100), (h - ch) // 2)
    last = initial
    commands = []
    for (t, x, y, _), (end, nx, ny, cut) in zip(points, points[1:]):
        steps = max(1, round((end - t) * 30))
        for i in range(steps if cut else 1, steps + 1):
            fraction = i / steps
            pos = position(x + (nx - x) * fraction, y + (ny - y) * fraction)
            if pos != last:
                commands.append(
                    f"{t + (end - t) * fraction:.6f} crop@face x {pos[0]}, crop@face y {pos[1]};"
                )
                last = pos
    prefix = ""
    if commands:
        path.write_text("\n".join(commands))
        prefix = f"sendcmd=f='{path}',"
    return (
        prefix
        + f"crop@face={cw}:{ch}:{initial[0]}:{initial[1]}:exact=1,scale={width}:{height},"
    )


class MouthMotion:
    """Compare normalized mouth patches against neighboring cheek motion."""

    def __init__(self):
        self.previous = []
        self.active = None
        self.pending = 0

    def measure(self, frame, faces, cut):
        if cut:
            self.__init__()
        current = []
        for i, face in enumerate(faces):
            x, y, w, h = face[:4]
            mx, my = (face[10:12] + face[12:14]) / 2
            region = cv2.getRectSubPix(
                frame,
                (max(5, int(w * 0.78)), max(4, int(h * 0.26))),
                (float(mx), float(my)),
            )
            patch = cv2.resize(cv2.cvtColor(region, cv2.COLOR_BGR2GRAY), (32, 14))
            old = min(self.previous, key=lambda p: abs(mx - p[0]), default=None)
            score = 0
            if old and abs(mx - old[0]) < w * 0.6:
                diff = cv2.absdiff(patch, old[1])
                score = 0.5 * old[2] + 0.5 * max(
                    0, diff[:, 7:25].mean() - 0.6 * diff[:, :6].mean()
                )
            current.append((mx, patch, score, i))
        self.previous = current
        winner = max(current, key=lambda p: p[2])
        if self.active is None:
            self.active = current[0][0]
        incumbent = min(current, key=lambda p: abs(p[0] - self.active))
        self.pending = self.pending + 1 if winner[2] > max(5, incumbent[2] * 1.4) else 0
        if self.pending >= 3:
            incumbent = winner
            self.pending = 0
        self.active = incumbent[0]
        return incumbent[3], winner[2]


def split_filter(media, tracks, style, folder, width, height):
    upper, lower = tracks

    def half(points, name, focus):
        crop = crop_filter(
            media,
            points,
            dict(style, pan=focus),
            folder / (name + ".txt"),
            width,
            height // 2,
        )
        return crop.rstrip(",").replace("crop@face", "crop@" + name) + ",setsar=1"

    return (
        "split[top][bottom];[top]"
        + half(upper, "left", 0)
        + "[a];[bottom]"
        + half(lower, "right", 100)
        + "[b];[a][b]vstack,"
    )
