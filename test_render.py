from engine import *
import threading

base = dict(
    hook="Build better habits",
    layout="Blur",
    zoom=5,
    contrast=102,
    blur=12,
    pan=50,
    animation="Pop",
    x=50,
    y=17,
    hold=3,
    color="#ffffff",
    accent="#ffdb45",
    normalize=True,
    size=104,
    font="Impact",
    outline=5,
)
if __name__ == "__main__":
    m = probe("demo.mp4")
    assert rows("00:01 - 3.5 | topic", 6) == [(1, 3.5, "topic")]
    with tempfile.TemporaryDirectory() as d:
        for i, (name, (layout, font, anim, color, y, z)) in enumerate(PRESETS.items()):
            print(name, flush=True)
            s = dict(
                base,
                layout=layout,
                font=font,
                animation=anim,
                accent=color,
                y=y,
                zoom=z,
            )
            render(
                m,
                0.5,
                3.5,
                s,
                "sample.mp4" if not i else d + "/test.mp4",
                lambda *x: None,
                threading.Event(),
                "preview" if i else "export",
                i == 2,
            )
