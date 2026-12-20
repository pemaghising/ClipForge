"""Build assets/sfx: original synthesized effects plus public-domain laughter.

Laughter source: "Laughter.ogg" by ezwa, Wikimedia Commons, public domain.
https://commons.wikimedia.org/wiki/File:Laughter.ogg
Run with the laughter file path:  python make_sfx.py /path/to/Laughter.ogg
"""

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from cfplatform import FFMPEG

SR = 48000
OUT = Path(__file__).with_name("assets") / "sfx"
rng = np.random.default_rng(7)


def t(seconds):
    return np.arange(int(SR * seconds)) / SR


def tone(freqs, env):
    """Sine whose frequency follows `freqs` (array, Hz)."""
    return np.sin(2 * np.pi * np.cumsum(freqs) / SR) * env


def bandpass(x, centre, q=6.0):
    """Resonant band-pass with a per-sample centre frequency (RBJ biquad)."""
    centre = np.broadcast_to(centre, x.shape)
    y = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for i in range(len(x)):
        w = 2 * np.pi * centre[i] / SR
        alpha = np.sin(w) / (2 * q)
        a0 = 1 + alpha
        b0, b2 = alpha / a0, -alpha / a0
        a1, a2 = -2 * np.cos(w) / a0, (1 - alpha) / a0
        out = b0 * x[i] + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, x[i], y1, out
        y[i] = out
    return y


def room(x, seconds=0.6, mix=0.25):
    """Hiss-free echo: a few decaying delayed copies."""
    wet = np.zeros(len(x) + int(SR * seconds))
    for ms, gain in ((31, 0.7), (47, 0.6), (71, 0.5), (113, 0.35), (173, 0.25)):
        i = int(SR * ms / 1000)
        wet[i : i + len(x)] += x * gain
    wet = wet[: len(x)]
    return x * (1 - mix) + wet / (np.abs(wet).max() + 1e-9) * mix * np.abs(x).max()


def place(total, *events):
    out = np.zeros(int(SR * total))
    for start, sound in events:
        i = int(SR * start)
        n = min(len(sound), len(out) - i)
        out[i : i + n] += sound[:n]
    return out


def rimshot():
    def tom(f, d=0.22):
        x = t(d)
        return tone(f * (1 + 0.6 * np.exp(-x * 40)), np.exp(-x * 14)) + 0.3 * rng.standard_normal(len(x)) * np.exp(-x * 90)

    c = t(1.1)
    cymbal = rng.standard_normal(len(c))
    cymbal = np.diff(np.r_[0, np.diff(np.r_[0, cymbal])]) * np.exp(-c * 4.5) * 0.08
    return place(1.6, (0, tom(190)), (0.17, tom(140)), (0.42, tom(110, 0.15) * 0.6), (0.42, cymbal))


def boom():
    x = t(1.8)
    body = tone(68 * (0.7 + 0.6 * np.exp(-x * 6)), np.exp(-x * 2.4))
    sub = tone(34 * (0.8 + 0.4 * np.exp(-x * 6)), np.exp(-x * 1.8)) * 0.7
    click = rng.standard_normal(len(x)) * np.exp(-x * 160) * 0.6
    return room(np.tanh((body + sub + click) * 2.2), 0.9, 0.3)


def scratch():
    d = 0.75
    x = t(d)
    # Two fast forward/back strokes like a record being dragged.
    phase = np.where(x < 0.32, x / 0.32, (x - 0.32) / 0.43)
    centre = np.where(x < 0.32, 400 + 3200 * np.sin(np.pi * phase) ** 2, 300 + 2400 * np.sin(np.pi * phase) ** 1.5)
    noise = rng.standard_normal(len(x))
    gate = np.clip(np.sin(np.pi * phase) * 1.4, 0, 1)
    return np.tanh(bandpass(noise, centre, 4.0) * 3) * gate


def trombone():
    notes = [(293.7, 0.38), (277.2, 0.38), (261.6, 0.38), (246.9, 1.25)]
    parts = []
    for i, (f, d) in enumerate(notes):
        x = t(d)
        vib = 1 + (0.018 * np.sin(2 * np.pi * 5.5 * x) * np.clip(x / 0.3, 0, 1) if i == 3 else 0)
        env = np.clip(x / 0.03, 0, 1) * np.clip((d - x) / 0.08, 0, 1)
        wah = 0.5 + 0.5 * np.clip(x / (d * 0.6), 0, 1)
        sig = sum(
            tone(f * n * vib, env) * (1 / n) * (wah if n > 2 else 1)
            for n in range(1, 9)
        )
        parts.append(sig * (0.7 if i == 3 else 1))
    return room(np.concatenate(parts), 0.5, 0.2)


def pop():
    x = t(0.25)
    return tone(900 * np.exp(-x * 18) + 180, np.exp(-x * 30))


def write(name, x, peak=0.9):
    x = x / (np.abs(x).max() + 1e-9) * peak
    fade = min(len(x), int(SR * 0.03))
    x[-fade:] *= np.linspace(1, 0, fade)
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


def laugh(source, name, start, length):
    subprocess.run(
        [
            FFMPEG, "-v", "error", "-y", "-ss", str(start), "-t", str(length), "-i", source,
            "-ac", "1", "-ar", str(SR),
            "-af", f"afade=in:d=0.05,afade=out:st={length - 0.4}:d=0.4,loudnorm=I=-16:TP=-1.5",
            "-ar", str(SR), str(OUT / f"{name}.wav"),
        ],
        check=True,
    )


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write("rimshot", rimshot())
    write("boom", boom())
    write("scratch", scratch(), 0.8)
    write("sad-trombone", trombone(), 0.8)
    write("pop", pop(), 0.7)
    if len(sys.argv) > 1:
        laugh(sys.argv[1], "laugh", 0.3, 4.4)
        laugh(sys.argv[1], "laugh-short", 6.4, 2.2)
    print(sorted(p.name for p in OUT.iterdir()))
