"""Thin Chaquopy bridge between the Kotlin UI and the shared ClipForge engine.

Kotlin never touches the engine directly. It calls `configure` once at startup,
then the handful of plain functions below, passing and receiving JSON strings so
no complex objects have to cross the language boundary.
"""

import json
import os
import threading
import traceback

_engine = None
_cancel = threading.Event()


def configure(home, tools, fonts, movies):
    """Point the engine at this app's private directories and bundled binaries."""
    os.environ["CLIPFORGE_PLATFORM"] = "android"
    os.environ["CLIPFORGE_HOME"] = home
    os.environ["CLIPFORGE_TOOLS"] = tools
    os.environ["CLIPFORGE_FONTS"] = fonts
    os.environ["CLIPFORGE_MOVIES"] = movies
    os.environ["PATH"] = tools + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("TMPDIR", os.path.join(home, "tmp"))
    os.makedirs(os.environ["TMPDIR"], exist_ok=True)
    global _engine
    import engine

    _engine = engine
    return "ready"


def presets():
    return json.dumps(
        {name: dict(zip(("layout", "font", "animation", "accent", "y", "zoom"), values))
         for name, values in _engine.PRESETS.items()}
    )


def fonts():
    from cfplatform import FONTS

    return json.dumps(sorted(p.stem for p in FONTS.glob("*.ttf")))


def cancel():
    _cancel.set()


def _reporter(listener):
    def report(stage, value=0):
        if listener is not None:
            listener.onProgress(str(stage), float(value or 0))

    return report


def fetch(url, quality, start, end, listener=None):
    """Download a YouTube section and return its probed media description."""
    _cancel.clear()
    section = None
    if start and end:
        section = (_engine.seconds(start), _engine.seconds(end))
    media = _engine.youtube(url, quality, _reporter(listener), _cancel, section=section)
    return json.dumps(media, default=str)


def suggest(media_json, start, end, index=0):
    """Return a hook, title, caption and tags for the clip."""
    media = json.loads(media_json)
    hook, post_text = _engine.post(media, _engine.seconds(start), "", int(index))
    question, _ = _engine.post(media, _engine.seconds(start), open_loop=True)
    return json.dumps({"hook": hook, "question": question, "post": post_text})


def export(media_json, start, end, style_json, out_path, listener=None):
    """Render one 1080x1920 H.264/AAC clip. Returns the output path."""
    _cancel.clear()
    media = json.loads(media_json)
    style = json.loads(style_json)
    try:
        _engine.render(
            media,
            _engine.seconds(start),
            _engine.seconds(end),
            style,
            out_path,
            _reporter(listener),
            _cancel,
            # FFmpeg's MediaCodec encoder needs a JVM handle that a plain
            # subprocess cannot get, so Android always encodes with libx264.
            software=True,
        )
    except Exception as error:
        raise RuntimeError(f"{error}\n{traceback.format_exc()}")
    return out_path


def export_batch(media_json, rows, folder, style_json, listener=None):
    """Render every `start - end | note` row in `rows` into `folder`."""
    _cancel.clear()
    media = json.loads(media_json)
    style = json.loads(style_json)
    start, end = _engine.source_bounds(media)
    jobs = []
    for a, b, note in _engine.rows(rows, end, start):
        hook, post_text = _engine.post(media, a, note, len(jobs))
        if style.get("open_loop"):
            hook = note or style.get("hook") or _engine.post(media, a, open_loop=True)[0]
        else:
            hook = style.get("hook") or hook
        jobs.append((a, b, dict(style, hook=hook), post_text))
    # export_batch raises if any clip fails and otherwise returns the folder.
    written = _engine.export_batch(media, jobs, folder, _reporter(listener), _cancel)
    return json.dumps({"count": len(jobs), "folder": str(written)})
