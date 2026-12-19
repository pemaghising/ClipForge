"""Regression checks for cut alignment and voice cleanup in the local editor."""

import subprocess
import tempfile
import threading
from pathlib import Path

import engine
import production
from test_render import base


def check():
    event = threading.Event()

    def status(*args):
        pass

    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "pause.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                "demo.mp4",
                "-af",
                "volume=0:enable='between(t,1,3)'",
                "-c:v",
                "copy",
                str(source),
            ],
            check=True,
        )
        media = engine.probe(source)
        db = production.levels(media, 0, 6, engine.run, status, event)
        style = dict(
            base,
            jump=True,
            cleanup=True,
            loop=True,
            replay=True,
            animation="Marker",
            handle="@ClipForge",
        )
        gaps, _ = production.decisions(db, style, 6)
        assert len(gaps) == 1, gaps
        expected = 6 - (gaps[0][1] - gaps[0][0]) + 2 - 10 / 30
        out = Path(tmp) / "test.mp4"
        engine.render(media, 0, 6, style, out, status, event, "preview")
        streams = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=duration",
                "-of",
                "csv=p=0",
                str(out),
            ],
            text=True,
        )
        times = list(map(float, streams.split()))
        assert (
            len(times) == 2
            and max(times) - min(times) < 0.09
            and abs(max(times) - expected) < 0.1
        ), times
        print("Combined cuts, replay, loop and A/V duration passed", times)


if __name__ == "__main__":
    check()
