from main import *
import time

q = app()
w = Window()
w.show()

# Exercise the native math path on a real Qt worker before any video is loaded.
def native_math(report, event):
    import numpy as np
    return np.allclose(np.linalg.inv(np.eye(8)), np.eye(8))

worker = Worker(native_math)
worker.start()
assert worker.wait(10000)
assert worker.error is None and worker.value



def wait():
    end = time.time() + 40
    while w.worker or w.timer.isActive():
        assert time.time() < end
        q.processEvents()
        time.sleep(0.02)
    q.processEvents()


w.warn = lambda err: print("ERROR", err, flush=True)
w.open_file("demo.mp4")
wait()
assert hasattr(w, "pix"), w.status.text()
w.grab().scaledToWidth(840).save("/tmp/cfui.png")
w.preview()
wait()
for _ in range(90):
    q.processEvents()
    time.sleep(0.02)
print(w.player.position(), w.player.errorString(), w.status.text(), flush=True)
if QApplication.platformName() == "cocoa":
    assert w.player.position() > 0, w.player.errorString()
    w.play()
    assert w.player.playbackState() == QMediaPlayer.PlaybackState.PausedState
    w.play()
    assert w.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState
w.add()
w.start.setText("1")
w.add()
assert [j[0] for j, n in w.saved.values()] == [0, 1]
wait()
with tempfile.TemporaryDirectory() as d:
    export_batch(
        w.m, [j for j, n in w.saved.values()], d, lambda *x: None, threading.Event()
    )
    assert len(list(Path(d).glob("*/clip.mp4"))) == 2
print("Queue and batch passed")
