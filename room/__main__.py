"""python -m room  — starts the panel full screen.

  ROOM_DEMO=1        sample data (no bulbs / Spotify / calendar needed)
  ROOM_WINDOWED=1    a 1368×912 window instead of full screen (for working on it)
  ROOM_SHOT=path.png save a screenshot after ROOM_SHOT_MS (default 2500) and quit — used to check builds
  ROOM_SCREEN=home|standby|musicstandby   which screen to open on
"""
import os
import signal
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(line_buffering=True)   # every log line reaches the journal when it happens
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent

# Wayland first (Fedora's default), with the GPU scene graph; fall back to X11 if Wayland isn't there.
os.environ.setdefault("QT_QPA_PLATFORM", "wayland;xcb")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
# a harmless Wayland text-input warning GNOME triggers on every tap — hide it so real errors stand out
os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.wayland.textinput=false")

from PySide6.QtCore import QEvent, QObject, QTimer, QUrl, Qt  # noqa: E402
from PySide6.QtGui import QFontDatabase, QGuiApplication, QCursor, QInputDevice  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402

from .backend import Room  # noqa: E402
from . import config  # noqa: E402


class Pointer(QObject):
    """The mouse pointer shows whenever a real mouse or trackpad moves, and hides 3 s after it stops —
    so it's there when you use one, and never sits on the panel when you only use touch."""

    def __init__(self, app):
        super().__init__()
        self.app, self.hidden = app, False
        self.timer = QTimer(self); self.timer.setSingleShot(True); self.timer.timeout.connect(self.hide)
        app.installEventFilter(self)
        self.hide()

    def hide(self):
        if not self.hidden:
            self.app.setOverrideCursor(QCursor(Qt.CursorShape.BlankCursor)); self.hidden = True

    def show(self):
        if self.hidden:
            self.app.restoreOverrideCursor(); self.hidden = False
        self.timer.start(3000)

    room = None          # set once Room exists: every input is noted on it (standby waits for real idleness)

    # This Surface's touch sensor has two faulty lines (6–7 of 44 from the top) that fire phantom touches right across
    # the screen. A touch that starts there is dropped, whole, before anything sees it — so it can't wake standby,
    # close a sheet or press anything. Nothing on the screens is meant to be touched there anyway.
    GHOST = (6 / 44, 8 / 44)
    eating = False

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd, QEvent.Type.TouchCancel) \
                and hasattr(obj, "height") and callable(obj.height) and obj.isWindowType():
            if t == QEvent.Type.TouchBegin:
                try:
                    h = obj.height() or 1
                    pts = ev.points()
                    self.eating = bool(pts) and all(self.GHOST[0] <= p.scenePosition().y() / h <= self.GHOST[1] for p in pts)
                except Exception:
                    self.eating = False
            if self.eating:
                if t in (QEvent.Type.TouchEnd, QEvent.Type.TouchCancel):
                    self.eating = False
                return True
        # the Surface's buttons (in the panel-only session nothing else hears them): power → screen off / on,
        # volume up / down → the music (or the speaker) ±6 %. Also read from the hardware (room/buttons.py), for while
        # another window is in front; Room.button keeps one of the two.
        if self.room is not None and t == QEvent.Type.KeyPress and not ev.isAutoRepeat():
            k = ev.key()
            if k in (Qt.Key.Key_PowerOff, Qt.Key.Key_PowerDown, Qt.Key.Key_Sleep, Qt.Key.Key_Suspend, Qt.Key.Key_Standby):
                self.room.button("power", "window")
                return True
            if k in (Qt.Key.Key_VolumeUp, Qt.Key.Key_VolumeDown):
                self.room.button("up" if k == Qt.Key.Key_VolumeUp else "down", "window")
                return True
        elif self.room is not None and t == QEvent.Type.KeyPress and ev.key() in (Qt.Key.Key_VolumeUp, Qt.Key.Key_VolumeDown):
            self.room.button("up" if ev.key() == Qt.Key.Key_VolumeUp else "down", "window", True)   # held: keeps going
            return True
        if self.room is not None and t in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel,
                                           QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.KeyPress):
            import time
            self.room.input_at = time.time()
        if t in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel):
            dev = ev.device() if hasattr(ev, "device") else None
            if dev is None or dev.type() in (QInputDevice.DeviceType.Mouse, QInputDevice.DeviceType.TouchPad):
                self.show()
        return False


def main():
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Room")
    app.setOrganizationName("Imagined")
    # told to stop (systemd, room-update, Ctrl-C): stop the mic reader and end right here. Letting Qt wind down first
    # crashed on every stop on the Surface (a segfault and a core dump each time): the screen's render thread and
    # Room's worker threads were still running as things were torn down. Room writes everything (alarms, reminders,
    # settings) the moment it changes, so there's nothing left to save.
    held = {}

    def stop_now(*_):
        try:
            if held.get("pixel"):
                held["pixel"].farewell()                 # the display left on its own clock (it keeps time)
        except Exception as e:
            print(f"[room] pixel farewell: {e!r}", flush=True)
        try:
            if held.get("room") and held["room"].mic:
                held["room"].mic.stop()
        finally:
            sys.stdout.flush(); sys.stderr.flush()
            os._exit(0)
    # if the screen ever stops answering: `systemctl --user kill -s USR1 room` writes where every thread is to the log
    import faulthandler
    faulthandler.register(signal.SIGUSR1, all_threads=True)
    signal.signal(signal.SIGINT, stop_now)
    signal.signal(signal.SIGTERM, stop_now)
    # let Python see Ctrl-C while Qt is running
    t = QTimer(); t.start(2000); t.timeout.connect(lambda: None)

    # Room's own fonts, then any licensed ones kept beside config.json, outside the repo (it's public, so a paid
    # font can't ship in it): ~/.config/room/fonts/ — Helvetica Now Display there becomes the display face (see Theme.serif)
    for d in (ROOT / "assets" / "fonts", config.CONFIG_DIR / "fonts"):
        for f in sorted([*d.glob("*.ttf"), *d.glob("*.otf")]) if d.is_dir() else []:
            if QFontDatabase.addApplicationFont(str(f)) < 0:
                print(f"[room] font: couldn't load {f.name}", flush=True)
    fams = QFontDatabase.families()
    print("[room] display face: " + ("Helvetica Now Display" if any(f.startswith("Helvetica Now Display") for f in fams)
                                     else "Instrument Serif (Helvetica Now Display isn't in ~/.config/room/fonts)"), flush=True)

    cfg = config.load()
    room = Room(cfg)

    # the pixel display (room/pixel): its link is kept up all the time, whatever screen is showing
    from .pixel import Pixel
    pixel = Pixel(cfg, demo=room.demo)

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("room", room)
    engine.rootContext().setContextProperty("pixel", pixel)
    engine.rootContext().setContextProperty("shaderDir", QUrl.fromLocalFile(str(ROOT / "shaders") + "/").toString())
    engine.rootContext().setContextProperty("startScreen", os.environ.get("ROOM_SCREEN", "home"))
    engine.rootContext().setContextProperty("showDead", os.environ.get("ROOM_SHOW_DEAD") == "1")   # (checks) the dead strips, in red
    engine.rootContext().setContextProperty("shotPath", os.environ.get("ROOM_SHOT", ""))
    engine.rootContext().setContextProperty("shotMs", int(os.environ.get("ROOM_SHOT_MS", "2500")))
    engine.rootContext().setContextProperty("windowed", os.environ.get("ROOM_WINDOWED") == "1")
    engine.load(QUrl.fromLocalFile(str(ROOT / "qml" / "Main.qml")))
    if not engine.rootObjects():
        sys.exit(1)
    win = engine.rootObjects()[0]
    pixel.start()
    held["pixel"] = pixel
    pointer = Pointer(app)  # noqa: F841
    held["room"] = room
    pointer.room = room

    room.start()
    code = app.exec()
    try:
        pixel.farewell()
    except Exception as e:
        print(f"[room] pixel farewell: {e!r}", flush=True)
    if room.mic:
        room.mic.stop()   # the sound-level reader goes with Room
    # and then just end. Tearing the screens and Python down piece by piece crashed (a segfault on every restart —
    # room-update, a stop — with a core dump and some 300 lines in the journal each time): Room's worker threads
    # (Wi-Fi, Bluetooth, Spotify…) were still reporting into objects already gone. Nothing is left to save — Room
    # writes everything (alarms, reminders, settings) the moment it changes.
    sys.stdout.flush(); sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
