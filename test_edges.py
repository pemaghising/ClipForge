from engine import *
from test_render import base
import threading


def status(*args):
    pass


with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    for width, height in [(180, 320), (320, 320)]:
        file = d / f"{width}x{height}.mp4"
        sp.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                "demo.mp4",
                "-vf",
                f"scale={width}:{height},fps=24",
                "-t",
                "1",
                "-an",
                str(file),
            ],
            check=True,
        )
        m = probe(file)
        render(
            m,
            0,
            0.9,
            dict(base, layout="Auto", hook=""),
            d / "silent.mp4",
            status,
            threading.Event(),
        )
        assert not probe(d / "silent.mp4")["audio"]
    cancel = threading.Event()
    threading.Timer(0.3, cancel.set).start()
    try:
        export_batch(
            probe("demo.mp4"), [(0, 6, base, "")], d / "cancel", status, cancel
        )
    except Cancelled:
        pass
    else:
        raise AssertionError("Expected cancellation")
    assert not list((d / "cancel").iterdir())
    for bad in ["0 - 0", "5 - 4", "-1 - 1", "0 - 8", "00:62 - 3"]:
        try:
            rows(bad, 6)
        except ValueError:
            continue
        raise AssertionError(bad)
    section = dict(probe("demo.mp4"), section=(75, 81))
    assert rows("01:16 - 01:18", 81, 75) == [(76, 78, "")]
    try:
        rows("01:14 - 01:16", 81, 75)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted timestamps from outside the downloaded section")
    preview = d / "section.mp4"
    render(section, 76, 78, base, preview, status, threading.Event(), "preview")
    assert abs(probe(preview)["duration"] - 2) < 0.08
    print("Section timestamps and preview passed")
    print("Silent portrait, square, invalid ranges and cancellation passed")
