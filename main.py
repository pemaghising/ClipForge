import os
import sys, threading

# Initialize OpenBLAS on the main thread, before Qt starts any export workers.
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from engine import *
from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

CFG = ROOT / "preferences.json"


def button(label, fn, primary=False):
    b = QPushButton(label)
    b.clicked.connect(lambda: fn())
    if primary:
        b.setObjectName("primary")
    return b


def row(layout, *items):
    h = QHBoxLayout()
    for w in items:
        h.addWidget(w)
    layout.addLayout(h)


def heading(t):
    l = QLabel(t)
    l.setObjectName("heading")
    return l


def panel(layout, width=0):
    w = QFrame()
    w.setObjectName("panel")
    if width:
        w.setFixedWidth(width)
    layout.addWidget(w)
    box = QVBoxLayout(w)
    box.setContentsMargins(16, 16, 16, 16)
    box.setSpacing(10)
    return box


class Worker(QThread):
    progress = Signal(str, int)

    def __init__(self, fn):
        super().__init__()
        # Native video and math libraries can exceed macOS's default 512 KiB stack.
        self.setStackSize(8 * 1024 * 1024)
        self.cancel_event = threading.Event()
        self.fn = fn
        self.error = None

    def run(self):
        try:
            self.value = self.fn(self.progress.emit, self.cancel_event)
        except Exception as e:
            self.error = e


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ClipForge")
        self.resize(1160, 760)
        self.tmp = tempfile.TemporaryDirectory()
        self.m = self.worker = None
        self.pending = False
        self.saved = {}
        self.active = -1
        self.index = 0
        self.fields = {}
        self.timer = QTimer(self, singleShot=True, interval=410)
        self.timer.timeout.connect(self.still)
        try:
            self.cfg = json.loads(CFG.read_text())
        except Exception:
            self.cfg = {}
        self.folder = self.cfg.get("folder", str(Path.home() / "Movies/ClipForge"))
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 14)
        top = QHBoxLayout()
        root.addLayout(top)
        logo = QLabel()
        logo.setPixmap(QApplication.windowIcon().pixmap(QSize(36, 36), self.devicePixelRatioF()))
        top.addWidget(logo)
        top.addWidget(QLabel('<b style="font-size:21px;color:white">ClipForge</b>'))
        top.addStretch()
        top.addWidget(heading("9 : 16     /     1080 × 1920     /     30 FPS"))
        self.folderBtn = button("Output folder", self.choose)
        self.folderBtn.setToolTip(self.folder)
        self.produce_button = button("Auto Produce", self.produce, True)
        top.addWidget(self.produce_button)
        top.addWidget(button("Open project", self.open_project))
        top.addWidget(button("Save project", self.save_project))
        top.addWidget(button("Cache", self.cache))
        top.addWidget(self.folderBtn)
        self.workspace = QWidget()
        root.addWidget(self.workspace, 1)
        body = QHBoxLayout(self.workspace)
        body.setContentsMargins(0, 6, 0, 6)
        body.setSpacing(12)
        sidebar = panel(body, 320)
        self.source_tabs = QTabWidget()
        sidebar.addWidget(self.source_tabs)
        editor = QWidget()
        self.source_tabs.addTab(editor, "Clips")
        left = QVBoxLayout(editor)
        left.setContentsMargins(0, 8, 0, 0)
        self.build_search()
        left.addWidget(heading("01    SOURCE"))
        self.url = QLineEdit(placeholderText="Paste YouTube link")
        self.quality = QComboBox()
        self.quality.addItems(["1080", "720", "1440", "2160"])
        left.addWidget(self.url)
        self.open_loop = QCheckBox("Open loop · teaser + slow replay")
        self.open_loop.setToolTip("Start with a highlight, play the setup, then replay the highlight and blend back. Minimum 3 seconds.")
        self.fields["open_loop"] = self.open_loop
        left.addWidget(self.open_loop)
        hint = QLabel("Hook format: Question? => Answer")
        hint.setVisible(False)
        self.open_loop.toggled.connect(hint.setVisible)
        left.addWidget(hint)
        row(
            left,
            self.quality,
            button("Full video", self.load),
            button("Local file", self.local),
        )
        self.title = QLabel("Open a video to begin")
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.title.setMaximumHeight(60)
        left.addWidget(self.title)
        left.addSpacing(8)
        left.addWidget(heading("02    TRIM"))
        self.start = QLineEdit("0")
        self.end = QLineEdit("30")
        row(left, QLabel("In"), self.start, QLabel("Out"), self.end)
        left.addWidget(button("Download range", self.load_section, True))
        self.duration = QLabel()
        left.addWidget(self.duration)
        self.note = QLineEdit(placeholderText="Optional topic for this clip")
        left.addWidget(self.note)
        row(left, button("+ Add range", self.add), button("Paste batch", self.bulk))
        left.addSpacing(8)
        left.addWidget(heading("03    CLIP QUEUE"))
        self.queue = QListWidget()
        self.queue.currentRowChanged.connect(self.select)
        left.addWidget(self.queue, 1)
        row(
            left,
            button("Remove", self.remove),
            button("Apply style to all", self.apply_all),
        )
        center = panel(body)
        center.addWidget(heading("PREVIEW    /    360 × 640"), 0, Qt.AlignCenter)
        self.guide = QCheckBox("Show safe area on layout")
        self.guide.toggled.connect(self.draw_frame)
        self.stack = QStackedWidget()
        self.stillLabel = QLabel("Drop a local video here\nor load a YouTube link")
        self.stillLabel.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.stillLabel.installEventFilter(self)
        self.stillLabel.setAlignment(Qt.AlignCenter)
        self.video = QVideoWidget()
        self.stack.addWidget(self.stillLabel)
        self.stack.addWidget(self.video)
        self.stack.setStyleSheet("background:#101014;border-radius:8px")
        center.addWidget(self.stack, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.setLoops(QMediaPlayer.Infinite)
        self.seek = QSlider(Qt.Horizontal)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.player.positionChanged.connect(self.seek.setValue)
        self.player.durationChanged.connect(lambda d: self.seek.setMaximum(d))
        self.player.errorOccurred.connect(
            lambda *args: self.status.setText(self.player.errorString())
        )
        center.addWidget(self.seek)
        center.addWidget(self.guide, 0, Qt.AlignCenter)
        row(
            center,
            button("▶  Render preview", self.preview),
            button("Play / Pause", self.play),
        )
        right = panel(body, 323)
        right.addWidget(heading("INSPECTOR"))
        tabs = QTabWidget()
        right.addWidget(tabs)

        def page(label):
            w = QWidget()
            tabs.addTab(w, label)
            return QVBoxLayout(w)

        style = page("Style")
        text = page("Hook")
        effects = page("Edit")
        postbox = page("Post")

        def field(box, k, label, values, default):
            if isinstance(values, list):
                w = QComboBox()
                w.addItems(values)
                w.setCurrentText(default)
                w.currentTextChanged.connect(self.changed)
            elif isinstance(values, tuple):
                w = QSpinBox()
                w.setRange(*values)
                w.setValue(default)
                w.valueChanged.connect(self.changed)
            elif values == "bool":
                w = QCheckBox()
                w.setChecked(default)
                w.toggled.connect(self.changed)
            else:
                w = QLineEdit(default)
                w.textChanged.connect(self.changed)
            self.fields[k] = w
            row(box, QLabel(label), w)
            return w

        preset = field(style, "preset", "Preset", list(PRESETS), "Viral Hook")
        framing = field(
            style,
            "layout",
            "Framing",
            [
                "Auto",
                "Top / bottom",
                "Auto Frame",
                "Speaker",
                "Split screen",
                "Blur",
                "Crop",
                "Fit",
            ],
            "Auto",
        )
        extra_zoom = field(style, "frame_zoom", "Auto Frame zoom %", (0, 50), 0)
        extra_zoom.setEnabled(False)
        framing.currentTextChanged.connect(
            lambda name: extra_zoom.setEnabled(
                name in ("Auto Frame", "Split screen", "Speaker")
            )
        )
        field(style, "pan", "Crop focus %", (0, 100), 50)
        field(style, "blur", "Blur radius", (0, 35), 12)
        field(style, "zoom", "Push-in %", (0, 10), 0)
        field(style, "contrast", "Contrast %", (80, 125), 100)
        field(style, "normalize", "Normalize audio", "bool", True)
        field(style, "quality", "Export", ["Fast", "Balanced", "High"], "Balanced")
        self.music = field(style, "music", "Music file", None, "")
        self.music.setPlaceholderText("Optional")
        self.music.addAction(
            self.style().standardIcon(QStyle.SP_DialogOpenButton),
            QLineEdit.TrailingPosition,
        ).triggered.connect(self.choose_music)
        field(style, "music_volume", "Music volume %", (0, 100), 10)
        style.addStretch()
        style.addWidget(button("Save named style", self.save_style))
        style.addWidget(button("Load saved style", self.load_style))
        self.hook = QPlainTextEdit()
        self.hook.setPlaceholderText("Leave blank for no hook")
        self.hook.setMaximumHeight(72)
        self.hook.textChanged.connect(self.changed)
        text.addWidget(self.hook)
        text.addWidget(button("Next suggested hook", self.suggest))
        field(
            text,
            "animation",
            "Entrance",
            production.ANIMATIONS,
            "Reveal",
        )
        field(
            text,
            "font",
            "Latin font",
            list(dict.fromkeys(v[1] for v in PRESETS.values())),
            "Impact",
        )
        field(
            text, "nepali_font", "Nepali font", list(NEPALI_FONTS), "Yantramanav Black"
        )
        field(text, "size", "Max size", (24, 180), 104)
        field(text, "hold", "Seconds · 0 = full", (0, 600), 3)
        field(text, "x", "Horizontal %", (0, 100), 50)
        field(text, "y", "Vertical %", (0, 100), 17)
        field(text, "outline", "Outline", (0, 12), 5)
        field(text, "keyword", "Highlight word", None, "")
        for key, label, default in [
            ("color", "Text", "#ffffff"),
            ("accent", "Accent", "#ffdb45"),
        ]:
            w = field(text, key, label, None, default)
            w.addAction(
                self.style().standardIcon(QStyle.SP_DialogOpenButton),
                QLineEdit.TrailingPosition,
            ).triggered.connect(lambda checked=False, w=w: self.pick(w))
        text.addWidget(button("Preview hook", self.preview_hook))
        text.addStretch()
        effects.addWidget(heading("PACE AND SOUND"))
        for key, label in [
            ("silence", "Trim long pauses"),
            ("jump", "Fast jump cuts"),
            ("punch", "Punch in on emphasis"),
            ("replay", "Slow reaction replay"),
            ("loop", "Blend loop"),
            ("cleanup", "Clean up voice"),
        ]:
            field(effects, key, label, "bool", False)
        effects.addWidget(button("Find reaction moments", self.find_reactions))
        effects.addWidget(heading("BRANDING"))
        field(effects, "handle", "Username", None, "")
        self.logo = field(effects, "logo", "Logo", None, "")
        self.logo.setPlaceholderText("Choose image")
        self.logo.addAction(
            self.style().standardIcon(QStyle.SP_DialogOpenButton),
            QLineEdit.TrailingPosition,
        ).triggered.connect(self.choose_logo)
        field(effects, "opacity", "Opacity %", (0, 100), 65)
        field(effects, "brand_y", "Vertical %", (0, 100), 82)
        field(effects, "cover_time", "Cover second", (0, 3600), 1)
        effects.addWidget(button("Save thumbnail", self.thumbnail))
        effects.addStretch()
        postbox.addWidget(QLabel("Title, caption and hashtags"))
        self.post = QPlainTextEdit()
        postbox.addWidget(self.post)
        postbox.addWidget(button("Next suggestion", self.regen))
        postbox.addWidget(
            button(
                "Copy all",
                lambda: QApplication.clipboard().setText(self.post.toPlainText()),
            )
        )
        previous = self.cfg.get("style", {})
        if self.cfg.get("motion_version", 1) < 2:
            if previous.get("zoom") == 5 and previous.get("preset") == "Viral Hook":
                previous["zoom"] = 0
            if previous.get("animation") == "Pop":
                previous["animation"] = "Reveal"
            self.cfg["motion_version"] = 2
        self.open_loop.toggled.connect(self.toggle_story)
        self.restore(previous)
        preset.textActivated.connect(self.preset)
        for w in (self.start, self.end):
            w.textChanged.connect(self.changed)
        self.note.editingFinished.connect(self.topic)
        self.start.editingFinished.connect(self.chapter)
        self.hook.setTabChangesFocus(True)
        self.status = QLabel("Ready")
        self.status.setMinimumWidth(180)
        self.status.setMaximumWidth(390)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(155)
        self.cancel = button("Cancel", self.stop)
        self.cancel.setEnabled(False)
        self.one = button("Export clip", lambda: self.export(False))
        self.all = button("Export all", lambda: self.export(True), True)
        row(root, self.status, self.progress, self.cancel, self.one, self.all)
        self.setAcceptDrops(True)
        self.setMinimumSize(1000, 680)

    def eventFilter(self, obj, e):
        if obj is self.stillLabel and hasattr(self, "pix"):
            if e.type() == QEvent.Resize:
                self.stillLabel.setPixmap(
                    self.pix.scaled(
                        e.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
                )
            if e.type() == QEvent.MouseMove and e.buttons() & Qt.LeftButton:
                frame = self.stillLabel.pixmap().size()
                for key, pos, whole, length in [
                    ("x", e.position().x(), obj.width(), frame.width()),
                    ("y", e.position().y(), obj.height(), frame.height()),
                ]:
                    self.fields[key].setValue(
                        round(100 * (pos - (whole - length) / 2) / max(length, 1))
                    )
        return super().eventFilter(obj, e)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        p = e.mimeData().urls()[0].toLocalFile()
        if p and not self.worker:
            self.open_file(p)

    def choose_music(self):
        p, _ = QFileDialog.getOpenFileName(
            self,
            "Choose authorized music",
            "",
            "Audio (*.mp3 *.wav *.aac *.m4a *.flac)",
        )
        if p:
            self.music.setText(p)

    def pick(self, w):
        c = QColorDialog.getColor(QColor(w.text()), self)
        if c.isValid():
            w.setText(c.name())

    def toggle_story(self, enabled):
        for key in ("loop", "replay"):
            self.fields[key].setEnabled(not enabled)
        if self.m:
            old = post(self.m, self.range_start(), self.note.text(), self.index, not enabled)[0]
            if self.hook.toPlainText() == old:
                self.hook.setPlainText(self.auto()[0])
        self.changed()

    def range_start(self):
        try:
            return self.range()[0]
        except ValueError:
            return source_bounds(self.m)[0]

    def values(self):
        return {
            k: (
                w.currentText()
                if isinstance(w, QComboBox)
                else w.value()
                if isinstance(w, QSpinBox)
                else w.isChecked()
                if isinstance(w, QCheckBox)
                else w.text()
            )
            for k, w in self.fields.items()
        }

    def restore(self, s):
        for k, v in s.items():
            if k not in self.fields:
                continue
            w = self.fields[k]
            if isinstance(w, QComboBox):
                w.setCurrentText(v)
            elif isinstance(w, QSpinBox):
                w.setValue(v)
            elif isinstance(w, QCheckBox):
                w.setChecked(v)
            else:
                w.setText(v)

    def preset(self, name):
        l, f, a, c, y, z = PRESETS[name]
        self.restore(dict(layout=l, font=f, animation=a, accent=c, y=y, zoom=z))

    def save_style(self):
        name, ok = QInputDialog.getText(self, "Save style", "Name")
        if name and ok:
            self.cfg.setdefault("styles", {})[name] = self.values()

    def load_style(self):
        styles = self.cfg.get("styles", {})
        if not styles:
            return self.warn("Save a style first")
        name, ok = QInputDialog.getItem(
            self, "Load style", "Style", list(styles), 0, False
        )
        if ok:
            self.restore({"open_loop": False, **styles[name]})

    def cache(self):
        if self.worker:
            return
        files = list(CACHE.glob("*.mkv")) + list(CACHE.glob("*.mp4"))
        mb = sum(f.stat().st_size for f in files) / 1e6
        if (
            QMessageBox.question(
                self,
                "Source cache",
                f"{mb:.1f} MB stored. Clear downloaded sources except the current video? Saved projects will need those files downloaded again.",
            )
            == QMessageBox.Yes
        ):
            for f in files:
                if not self.m or str(f) != self.m["path"]:
                    f.unlink()

    def save_project(self):
        try:
            self.remember()
            items = list(self.saved.values()) or [(self.job(), self.note.text())]
            path, _ = QFileDialog.getSaveFileName(
                self, "Save project", "Project.json", "JSON (*.json)"
            )
            if path:
                Path(path).write_text(
                    json.dumps(dict(source=self.m, clips=items), indent=2)
                )
        except Exception as e:
            self.warn(e)

    def open_project(self):
        if self.worker:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open project", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text())
            m = data["source"]
            source = Path(m["path"])
            if not source.is_file():
                raise ValueError(
                    "Original video missing. Restore the source or download it again."
                )
            m.update(dict(probe(source), title=m["title"]))
            self.loaded(m)
            for job, note in data["clips"]:
                self.append(job, note)
            self.queue.setCurrentRow(0)
        except Exception as e:
            self.warn(e)

    def choose(self):
        folder = QFileDialog.getExistingDirectory(self, "Output folder", self.folder)
        if folder:
            self.folder = folder
            self.folderBtn.setToolTip(folder)

    def warn(self, msg):
        QMessageBox.warning(self, "ClipForge", str(msg))

    def stop(self):
        if self.worker:
            self.worker.cancel_event.set()

    def work(self, fn, done, quiet=False):
        if self.worker:
            if quiet:
                self.pending = True
            elif self.quiet:
                self.stop()
                self.nextjob = (fn, done)
                self.timer.stop()
            return
        self.quiet = quiet
        self.nextjob = None
        self.pending = False
        self.timer.stop()
        self.player.stop()
        self.player.setSource(QUrl())
        self.stack.setCurrentIndex(0)
        self.worker = Worker(fn)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.finish)
        self.done = done
        self.workspace.setEnabled(quiet)
        self.produce_button.setEnabled(quiet)
        self.one.setEnabled(quiet)
        self.all.setEnabled(quiet)
        self.cancel.setEnabled(not quiet)
        self.update_progress("Updating" if quiet else "Preparing", 0)
        self.worker.start()

    def update_progress(self, label, n):
        self.status.setText(label)
        waiting = n == 0 and label in (
            "Searching YouTube",
            "Reading YouTube metadata",
            "Downloading range",
        )
        self.progress.setRange(0, 0 if waiting else 100)
        self.progress.setValue(n)

    def finish(self):
        w = self.worker
        self.worker = None
        w.deleteLater()
        for x in (self.workspace, self.one, self.all, self.produce_button):
            x.setEnabled(True)
        self.cancel.setEnabled(False)
        if self.nextjob:
            return self.work(*self.nextjob)
        if w.error:
            self.update_progress(str(w.error)[:48] or "Cancelled", 0)
            if not self.quiet and not isinstance(w.error, Cancelled):
                self.warn(w.error)
        else:
            self.update_progress("Ready", 100)
            self.done(w.value)
        if self.pending:
            self.timer.start()

    def save_creator(self):
        video = self.selected_video()
        if not video:
            return
        if not video.get("channel_id"):
            self.work(
                lambda r, e: youtube_metadata(video["url"], r, e), self.store_creator
            )
            return
        self.store_creator(video)

    def store_creator(self, video):
        if not video.get("channel_id"):
            return self.warn("No channel ID was available for this video.")
        self.cfg.setdefault("creators", {})[video["channel_id"]] = (
            video.get("channel") or video["channel_id"]
        )
        self.status.setText("Creator saved")

    def watchlist(self):
        channels = self.cfg.get("creators", {})
        if not channels:
            return self.warn("Select a search result and use Save creator first.")
        names = [name + " · " + key[-5:] for key, name in channels.items()]
        selected, ok = QInputDialog.getItem(
            self, "Watchlist", "Latest uploads", names, 0, False
        )
        if ok:
            channel = list(channels)[names.index(selected)]
            self.work(
                lambda r, e: search_youtube("", False, r, e, channel=channel),
                self.list_videos,
            )

    def comment_times(self):
        video = self.selected_video()
        if video:
            self.work(lambda r, e: moments(video["url"], r, e), self.list_chapters)

    def choose_logo(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose logo", "", "Images (*.png *.jpg *.jpeg *.webp)"
        )
        if path:
            self.logo.setText(path)

    def preview_hook(self):
        if self.open_loop.isChecked():
            return self.preview()
        try:
            a, b, s, _ = self.job()
        except ValueError as error:
            return self.warn(error)
        path = Path(self.tmp.name) / "hook.mp4"
        self.work(
            lambda r, e: render(
                self.m,
                a,
                min(a + 4, b),
                dict(s, replay=False, loop=False),
                path,
                r,
                e,
                "preview",
            ),
            lambda _: self.playfile(path),
        )

    def thumbnail(self):
        try:
            a, b, s, _ = self.job()
        except ValueError as error:
            return self.warn(error)
        dest, _ = QFileDialog.getSaveFileName(
            self, "Save cover", "Cover.jpg", "JPEG (*.jpg)"
        )
        if dest:

            def save(report, event):
                frame = Path(self.tmp.name) / "cover.png"
                render(
                    self.m,
                    min(a + s["cover_time"], max(a, b - 0.12)),
                    b,
                    s,
                    frame,
                    report,
                    event,
                    "cover",
                )
                with Image.open(frame) as img:
                    img.convert("RGB").save(dest, quality=95)

            self.work(save, lambda _: self.status.setText("Saved cover"))

    def find_reactions(self):
        import framing

        try:
            a, b = self.range()
        except ValueError as error:
            return self.warn(error)
        media = self.m

        def scan(report, event):
            offset = a - source_bounds(media)[0]
            scores = framing.track(
                media, offset, b - a, report, event, Cancelled, "Reactions"
            )
            db = production.levels(media, offset, b - a, run, report, event)
            candidates = []
            for moment, strength in scores:
                index = int(moment * 10)
                loud = max(0, db[index] + 45) if index < len(db) else 0
                candidates.append((strength + loud * 0.4, moment))
            picks = []
            for _, moment in sorted(candidates, reverse=True):
                if all(abs(moment - other) > 6 for other in picks):
                    picks.append(moment)
                if len(picks) == 5:
                    break
            return picks

        def show(picks):
            if not picks:
                return self.warn("No clear facial movement found in this range.")
            labels = [self.timestamp(a + t) for t in picks]
            selected, ok = QInputDialog.getItem(
                self,
                "Review moments",
                "Face movement and sound peaks",
                labels,
                0,
                False,
            )
            if ok:
                t = a + picks[labels.index(selected)]
                self.start.setText(self.timestamp(max(a, t - 4)))
                self.end.setText(self.timestamp(min(b, t + 6)))
                self.preview()

        self.work(scan, show)

    def produce(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Auto Produce")
        dialog.resize(620, 390)
        box = QVBoxLayout(dialog)
        data = QPlainTextEdit()
        data.setPlaceholderText(
            "Paste Gemini’s whole reply or enter a YouTube link and ranges here."
        )
        status = QLabel()
        status.setWordWrap(True)

        def copy_prompt():
            QApplication.clipboard().setText(
                Path(__file__).with_name("gemini.txt").read_text()
            )
            prompt.setText("Prompt copied")

        def paste():
            data.setPlainText(QApplication.clipboard().text())
            prompt.setText("Copy Gemini prompt")

        prompt = button("Copy Gemini prompt", copy_prompt)
        row(box, prompt, button("Paste reply", paste))
        box.addWidget(data, 1)
        story = QCheckBox("Open loop · teaser + slow replay (3s minimum)")
        story.setChecked(self.open_loop.isChecked())
        box.addWidget(story)
        story_help = QLabel("Example: 00:10 - 00:22 | What broke? => The dart!\nReplaces the ending meme with a replay and a blended loop.")
        story_help.setVisible(story.isChecked())
        story.toggled.connect(story_help.setVisible)
        box.addWidget(story_help)
        box.addWidget(status)
        import memes

        framings = {
            "Top / bottom": "Top / bottom",
            "Split screen (faces)": "Split screen",
            "Full video · black background": "Fit",
            "Full video · blurred background": "Blur",
            "Use editor settings": "",
        }
        layout = QComboBox()
        layout.addItems(list(framings))
        layout.setCurrentText(self.cfg.get("auto_layout", "Top / bottom"))
        layout.setToolTip(
            "Top / bottom: left half above, right half below.\n"
            "Split screen: two detected faces stacked.\n"
            "Full video: whole frame centred on black or blurred background."
        )
        row(box, QLabel("Framing"), layout)
        meme = QComboBox()

        def load_memes(selected=None):
            meme.clear()
            meme.addItems(memes.choices())
            meme.setCurrentText(selected or self.cfg.get("auto_meme", memes.NONE))

        def add_meme():
            path, _ = QFileDialog.getOpenFileName(
                dialog,
                "Add meme",
                "",
                "Memes (*.gif *.mp4 *.mov *.webm *.m4v *.png *.jpg *.jpeg)",
            )
            if path:
                import shutil

                memes.FOLDER.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, memes.FOLDER / Path(path).name)
                load_memes(Path(path).name)

        load_memes()
        meme.setToolTip("Added after the clip ends on a frozen, dimmed last frame.")
        row(
            box,
            QLabel("Ending meme"),
            meme,
            button("Add GIF/MP4…", add_meme),
            button(
                "Open folder",
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(memes.FOLDER))),
            ),
        )
        sound = QComboBox()
        sound.addItems(memes.sound_choices())
        sound.setCurrentText(self.cfg.get("auto_sound", memes.AUTO))
        sound.setToolTip("Auto picks a sound that suits the meme. GIF/MP4 memes keep their own sound.")
        meme.currentTextChanged.connect(lambda t: sound.setEnabled(t != memes.NONE))
        sound.setEnabled(meme.currentText() != memes.NONE)
        row(box, QLabel("Meme sound"), sound)
        hook_text = QCheckBox("Show hook text on video")
        hook_text.setChecked(self.cfg.get("auto_hook", True))
        box.addWidget(hook_text)
        pacing = QCheckBox("Clean voice and trim pauses")
        pacing.setChecked(self.cfg.get("auto_pacing", True))
        box.addWidget(pacing)
        def story_controls(enabled):
            meme.setEnabled(not enabled)
            sound.setEnabled(not enabled and meme.currentText() != memes.NONE)

        story.toggled.connect(story_controls)
        story_controls(story.isChecked())
        submit = button("Produce MP4s", dialog.accept, True)
        row(box, button("Cancel", dialog.reject), submit)

        def validate():
            text = data.toPlainText().strip()
            submit.setEnabled(False)
            if not text:
                status.setText("One paste for all videos")
                return
            if text == "NO VERIFIED CLIPS":
                status.setText("Gemini found no verified clips. Try another search.")
                return
            try:
                clips = parse_batch(text)
            except ValueError as error:
                status.setText(str(error))
                return
            if story.isChecked() and any(c[2] - c[1] < 3 for c in clips):
                status.setText("Open loop needs at least 3 seconds per clip.")
                return
            videos = len({c[0] for c in clips})
            status.setText(f"Videos  {videos}     ·     Clips  {len(clips)}")
            submit.setEnabled(True)

        story.toggled.connect(validate)
        data.textChanged.connect(validate)
        if self.cfg.get("last_batch"):
            previous = self.cfg["last_batch"]
            if self.cfg.get("last_url"):
                previous = self.cfg["last_url"] + "\n" + previous
            data.setPlainText(previous)
        elif self.url.text().strip():
            data.setPlainText(self.url.text().strip() + "\n")
        validate()
        data.selectAll()
        data.setFocus()
        if not dialog.exec():
            return
        lines = data.toPlainText().strip()
        self.cfg.update(
            last_batch=lines,
            last_url="",
            auto_layout=layout.currentText(),
            auto_meme=meme.currentText(),
            auto_sound=sound.currentText(),
            auto_hook=hook_text.isChecked(),
            auto_pacing=pacing.isChecked(),
        )
        self.save_preferences()
        style = self.values()
        if pacing.isChecked():
            style.update(cleanup=True, silence=True)
        chosen = framings[layout.currentText()]
        if chosen:
            style["layout"] = chosen
        elif style["layout"] == "Auto":
            style["layout"] = "Auto Frame"
        style["open_loop"] = story.isChecked()
        style["meme"] = meme.currentText()
        style["meme_sound"] = sound.currentText()
        style["show_hook"] = hook_text.isChecked()
        folder, quality = self.folder, self.quality.currentText()
        self.work(
            lambda r, e: auto_produce("", lines, quality, style, folder, r, e),
            lambda dest: QDesktopServices.openUrl(QUrl.fromLocalFile(str(dest))),
        )

    def build_search(self):
        page = QWidget()
        self.source_tabs.addTab(page, "Search")
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 8, 0, 0)
        self.query = QComboBox()
        self.query.setEditable(True)
        self.query.addItems(
            [
                "Nepali funny podcast",
                "Nepali livestream funny moments",
                "Nepali gaming live replay",
                "नेपाली रमाइलो अन्तर्वार्ता",
                "Nepali comedy Australia",
                "Nepali life abroad funny vlog",
                "Nepali street interview funny",
                "नेपाली पोडकास्ट",
            ]
        )
        self.query.setInsertPolicy(QComboBox.NoInsert)
        self.query.lineEdit().returnPressed.connect(self.find_videos)
        box.addWidget(self.query)
        self.order = QComboBox()
        self.order.addItems(["Relevance", "Newest", "Trending Nepal", "Hidden gems"])
        self.order.setToolTip(
            "Trending ranks the search sample by views and estimated age. Hidden gems checks views per follower on up to five channels."
        )
        self.freshness = QComboBox()
        self.freshness.addItems(["Any date", "24 hours", "3 days", "7 days"])
        row(box, QLabel("Uploaded within"), self.freshness)
        row(
            box,
            button("Save creator", self.save_creator),
            button("Watchlist", self.watchlist),
        )
        row(box, self.order, button("Search YouTube", self.find_videos, True))
        self.results = QListWidget()
        self.results.setWordWrap(True)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.currentRowChanged.connect(self.reset_chapters)
        self.results.itemDoubleClicked.connect(lambda _: self.read_chapters())
        box.addWidget(self.results, 3)
        row(
            box,
            button("Chapters", self.read_chapters),
            button("Comments", self.comment_times),
            button("Watch", self.watch),
        )
        self.chapter_status = QLabel("Select a result to find chapters")
        self.chapter_status.setWordWrap(True)
        box.addWidget(self.chapter_status)
        self.chapters = QListWidget()
        self.chapters.setWordWrap(True)
        self.chapters.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chapters.currentItemChanged.connect(self.choose_chapter)
        box.addWidget(self.chapters, 2)
        self.search_start = QLineEdit("0")
        self.search_end = QLineEdit("30")
        row(box, QLabel("In"), self.search_start, QLabel("Out"), self.search_end)
        row(
            box,
            button("Copy link", lambda: self.watch(True)),
            button("Download range", self.import_range, True),
        )

    @staticmethod
    def timestamp(value):
        hours, remainder = divmod(int(value), 3600)
        minutes, seconds = divmod(remainder, 60)
        fraction = f"{value % 1:.3f}"[1:].rstrip("0").rstrip(".")
        return f"{hours:02}:{minutes:02}:{seconds:02}{fraction}"

    def find_videos(self):
        query = self.query.currentText().strip()
        ranking = self.order.currentText()
        hours = [0, 24, 72, 168][self.freshness.currentIndex()]
        recent = bool(hours or ranking in ("Newest", "Trending Nepal"))
        if ranking == "Trending Nepal":
            query += " Nepal"
        if query:
            self.work(
                lambda r, e: search_youtube(query, recent, r, e, hours, ranking),
                self.list_videos,
            )

    def list_videos(self, videos):
        self.results.clear()
        for video in videos:
            views = video.get("view_count")
            detail = self.timestamp(video["duration"])
            if views is not None:
                detail += f"   ·   {views:,} views"
            if video.get("age_hours"):
                detail += f" · ~{video['age_hours'] / 24:.1f}d"
            if "score" in video:
                detail += f" · {video['score']}/100"
            if video.get("followers"):
                detail += f" · {video['reach']:.1f}× followers"
            item = QListWidgetItem(
                f"{video['title']}\n{video.get('channel') or ''}\n{detail}"
            )
            item.setData(Qt.UserRole, video)
            self.results.addItem(item)
        if videos:
            self.results.setCurrentRow(0)
        else:
            self.chapter_status.setText("No recordings found. Try another search.")

    def reset_chapters(self, index):
        self.chapters.clear()
        self.chapter_status.setText("Choose Chapters, Comments or enter times")
        if index >= 0:
            video = self.results.item(index).data(Qt.UserRole)
            self.search_start.setText("00:00:00")
            self.search_end.setText(self.timestamp(min(30, video["duration"])))

    def selected_video(self):
        item = self.results.currentItem()
        if item:
            return item.data(Qt.UserRole)
        self.status.setText("Select a video first")

    def read_chapters(self):
        video = self.selected_video()
        if video:
            self.work(
                lambda r, e: youtube_metadata(video["url"], r, e), self.list_chapters
            )

    def list_chapters(self, meta):
        self.chapters.clear()
        for chapter in meta.get("chapters") or []:
            start, end = chapter.get("start_time"), chapter.get("end_time")
            if start is None or end is None or end <= start:
                continue
            item = QListWidgetItem(self.timestamp(start) + "   " + chapter["title"])
            item.setData(Qt.UserRole, (start, end))
            self.chapters.addItem(item)
        if self.chapters.count():
            self.chapter_status.setText("Select a moment to set times")
        else:
            self.chapter_status.setText("No chapters. Use Watch to pick your times.")

    def choose_chapter(self, item):
        if item:
            start, end = item.data(Qt.UserRole)
            self.search_start.setText(self.timestamp(start))
            self.search_end.setText(self.timestamp(end))

    def watch(self, copy=False):
        video = self.selected_video()
        if not video:
            return
        try:
            start = int(seconds(self.search_start.text()))
        except ValueError as error:
            return self.warn(error)
        url = video["url"] + f"&t={start}s"
        if copy:
            QApplication.clipboard().setText(url)
            self.status.setText("Moment link copied")
        else:
            QDesktopServices.openUrl(QUrl(url))

    def import_range(self):
        video = self.selected_video()
        if not video:
            return
        try:
            start = seconds(self.search_start.text())
            end = seconds(self.search_end.text())
            check_range(start, end, 0, video["duration"])
        except ValueError as error:
            return self.warn(error)
        quality = self.quality.currentText()

        def imported(media):
            self.url.setText(video["url"])
            self.source_tabs.setCurrentIndex(0)
            self.loaded(media)

        self.work(
            lambda r, e: youtube(video["url"], quality, r, e, (start, end)), imported
        )

    def local(self):
        p, _ = QFileDialog.getOpenFileName(
            self, "Open footage", "", "Videos (*.mov *.mp4 *.mkv *.webm *.m4v)"
        )
        if p:
            self.open_file(p)

    def open_file(self, p):
        self.work(lambda r, e: probe(p), self.loaded)

    def load(self):
        url, q = self.url.text().strip(), self.quality.currentText()
        self.work(lambda r, e: youtube(url, q, r, e), self.loaded)

    def load_section(self):
        url, quality = self.url.text().strip(), self.quality.currentText()
        try:
            start, end = seconds(self.start.text()), seconds(self.end.text())
            if start >= end:
                raise ValueError("Out must be later than In")
        except ValueError as e:
            return self.warn(e)
        self.work(
            lambda r, e: youtube(url, quality, r, e, section=(start, end)),
            self.loaded,
        )

    def loaded(self, m):
        self.m = m
        self.index = 0
        self.active = -1
        self.saved = {}
        self.queue.clear()
        start, end = source_bounds(m)
        if m.get("section") is not None:
            self.title.setText(f"{m['title']}\nDownloaded {start:g}–{end:g}s")
        else:
            self.title.setText(f"{m['title']}  ·  {m['duration']:.2f}s")
            end = min(30, end)
        self.title.setToolTip(m["title"])
        self.start.setText(f"{start:.3f}".rstrip("0").rstrip("."))
        self.end.setText(f"{end:.3f}".rstrip("0").rstrip("."))
        self.note.clear()
        hook, copy = post(m, start, open_loop=self.open_loop.isChecked())
        self.hook.setPlainText(hook)
        self.post.setPlainText(copy)
        self.changed()

    def range(self):
        if not self.m:
            raise ValueError("Load a video first")
        start, end = source_bounds(self.m)
        a, b, _ = rows(self.start.text() + " - " + self.end.text(), end, start)[0]
        return a, b

    def changed(self, *args):
        if not self.m:
            return
        try:
            a, b = self.range()
            self.duration.setText(f"{b - a:.3f} seconds")
            self.timer.start()
        except ValueError:
            if self.m.get("section") is not None:
                a, b = source_bounds(self.m)
                self.duration.setText(f"Available range {a:g}–{b:g}s")
            else:
                self.duration.setText("Check trim range")

    def auto(self):
        try:
            return post(self.m, self.range()[0], self.note.text(), self.index, self.open_loop.isChecked())
        except ValueError:
            return ("", "")

    def suggest(self):
        self.index += 1
        self.hook.setPlainText(self.auto()[0])

    def regen(self):
        self.index += 1
        self.post.setPlainText(self.auto()[1])

    def chapter(self):
        if not self.m or self.note.text():
            return
        try:
            a = self.range()[0]
        except ValueError:
            return
        choices = [
            post(self.m, t, "", i, self.open_loop.isChecked())
            for t in [0] + [c["start_time"] for c in self.m.get("chapters") or []]
            for i in range(5)
        ]
        if any(self.hook.toPlainText() == h for h, p in choices):
            self.hook.setPlainText(self.auto()[0])
        if any(self.post.toPlainText() == p for h, p in choices):
            self.post.setPlainText(self.auto()[1])

    def topic(self):
        if self.note.isModified():
            self.note.setModified(False)
            self.index = 0
            hook, copy = self.auto()
            self.hook.setPlainText(hook)
            self.post.setPlainText(copy)

    def job(self):
        return (
            *self.range(),
            dict(self.values(), hook=self.hook.toPlainText()),
            self.post.toPlainText(),
        )

    def remember(self):
        if self.active >= 0:
            self.saved[self.active] = (self.job(), self.note.text())
            self.label(self.active)

    def label(self, i):
        (a, b, _, _), note = self.saved[i]
        self.queue.item(i).setText(f"{i + 1:02}    {a:g} → {b:g}s   {note}")

    def append(self, job, note):
        i = self.queue.count()
        self.saved[i] = (job, note)
        self.queue.addItem("")
        self.label(i)

    def add(self):
        try:
            job = self.job()
            self.append(job, self.note.text())
            self.active = -1
            self.queue.setCurrentRow(self.queue.count() - 1)
        except ValueError as e:
            self.warn(e)

    def bulk(self):
        if not self.m:
            return self.warn("Load a video first")
        data, ok = QInputDialog.getMultiLineText(
            self, "Add ranges", "One per line, e.g. 00:05 - 00:20 | Better habits"
        )
        if not ok:
            return
        try:
            first = self.queue.count()
            start, end = source_bounds(self.m)
            for a, b, n in rows(data, end, start):
                h, p = post(self.m, a, n, open_loop=self.open_loop.isChecked())
                if n and self.open_loop.isChecked():
                    h = n
                self.append((a, b, dict(self.values(), hook=h), p), n)
            if first < self.queue.count():
                self.queue.setCurrentRow(first)
        except ValueError as e:
            self.warn(e)

    def select(self, i):
        if i < 0:
            return
        try:
            self.remember()
        except ValueError as e:
            with QSignalBlocker(self.queue):
                self.queue.setCurrentRow(self.active)
            return self.warn(e)
        self.active = i
        (a, b, s, p), note = self.saved[i]
        self.start.setText(str(a))
        self.end.setText(str(b))
        self.restore({"open_loop": False, **s})
        self.note.setText(note)
        self.hook.setPlainText(s["hook"])
        self.post.setPlainText(p)
        self.changed()

    def remove(self):
        i = self.active
        if i < 0:
            return
        self.active = -1
        with QSignalBlocker(self.queue):
            self.queue.takeItem(i)
        del self.saved[i]
        self.saved = dict(enumerate(self.saved.values()))
        for j in self.saved:
            self.label(j)
        if self.saved:
            self.select(max(0, self.queue.currentRow()))

    def apply_all(self):
        for (a, b, s, p), n in self.saved.values():
            s.update(self.values())
        self.status.setText("Style applied to queue")

    def still(self):
        try:
            a, b, s, _ = self.job()
        except ValueError:
            return
        m = self.m
        path = Path(self.tmp.name) / "frame.png"
        self.work(
            lambda r, e: render(m, a, b, s, path, r, e, "still"),
            lambda _: self.show_frame(path),
            True,
        )

    def show_frame(self, path):
        self.original = QPixmap(str(path))
        self.draw_frame()

    def draw_frame(self):
        if not hasattr(self, "original"):
            return
        self.pix = self.original.copy()
        if self.guide.isChecked():
            painter = QPainter(self.pix)
            painter.setPen(QPen(QColor("#ccffffff"), 1, Qt.DashLine))
            painter.drawRect(25, 60, 270, 450)
            painter.end()
        self.stillLabel.setPixmap(
            self.pix.scaled(
                self.stack.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )

    def preview(self):
        try:
            a, b, s, _ = self.job()
        except ValueError as e:
            return self.warn(e)
        path = Path(self.tmp.name) / "preview.mp4"
        self.work(
            lambda r, e: render(self.m, a, b, s, path, r, e, "preview"),
            lambda _: self.playfile(path),
        )

    def playfile(self, path):
        self.stack.setCurrentIndex(1)
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.play()

    def play(self):
        if self.player.source().isEmpty():
            return self.preview()
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def export(self, allclips):
        try:
            self.remember()
            jobs = (
                [j for j, n in self.saved.values()]
                if allclips and self.saved
                else [self.job()]
            )
        except ValueError as e:
            return self.warn(e)
        folder = self.folder
        self.work(
            lambda r, e: export_batch(self.m, jobs, folder, r, e),
            lambda p: QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))),
        )

    def save_preferences(self):
        self.cfg.update(style=self.values(), folder=self.folder)
        with tempfile.NamedTemporaryFile(mode="w", dir=ROOT, delete=False) as file:
            json.dump(self.cfg, file)
        Path(file.name).replace(CFG)

    def closeEvent(self, event):
        if self.worker:
            self.stop()
            event.ignore()
            QTimer.singleShot(220, self.close)
            return
        self.save_preferences()
        self.player.stop()
        self.tmp.cleanup()
        event.accept()


def app():
    q = QApplication(sys.argv)
    register_nepali_fonts(q)
    q.setApplicationName("ClipForge")
    q.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "ClipForge.png")))
    q.setStyle("Fusion")
    q.setStyleSheet("""
    QWidget {background:#0e0f13;color:#ebebf2;font:13px 'Helvetica Neue'}
    QFrame#panel {background:#18191f;border-radius:14px}
    QLabel,QCheckBox,QTabWidget,QTabBar,QTabWidget QWidget {background:transparent}
    QLabel#heading {font:bold 11px 'Helvetica Neue';color:#aaa7c1;letter-spacing:1px}
    QPushButton,QLineEdit,QSpinBox,QComboBox,QPlainTextEdit,QListWidget,QTabBar::tab {
    background:#252630;border:1px solid #343541;padding:6px;border-radius:6px}
    QPushButton {font-weight:500;padding:8px}
    QPushButton:hover,QTabBar::tab:selected {background:#38364b}
    QPushButton#primary,QListWidget::item:selected {background:#7654e8;color:white}
    QPushButton#primary:hover {background:#8865ff}
    QPushButton:disabled {color:#81818c}
    QLineEdit:focus,QPlainTextEdit:focus {border-color:#a78aff}
    QListWidget::item {padding:9px}
    QTabWidget::pane {border:none}
    QTabBar::tab {padding:8px 12px}
    QProgressBar {background:#272834;text-align:center;border-radius:5px}
    QProgressBar::chunk {background:#7354d1;border-radius:5px}
    QSlider::groove:horizontal {height:4px;background:#444455}
    QSlider::handle:horizontal {width:12px;margin:-4px 0;background:#a891ff;border-radius:6px}
    """)
    return q


if __name__ == "__main__":
    q = app()
    w = Window()
    w.show()
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        w.open_file(sys.argv[1])
    sys.exit(q.exec())
