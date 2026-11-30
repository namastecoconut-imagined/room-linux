"""Room's side of the Alexa lamps (room/alexa.py does the talking): the same shape as the WiZ client — .bulbs, .set,
.changed — so a room can mix both kinds. Alexa is spoken to on a thread of its own (it's slow next to Room's screen)."""
import asyncio
import threading

from PySide6.QtCore import QObject, Signal

from .alexa import AlexaLink
from .config import STATE_DIR


def key_of(name: str) -> str:
    """A lamp's id in Room: from its name in the Alexa app (so presets kept for it still fit after a restart)."""
    return "ax-" + "".join(c for c in (name or "").casefold() if c.isalnum())


class AlexaClient(QObject):
    changed = Signal()

    def __init__(self, names: list[str]):
        super().__init__()
        self.names = [n for n in names if n]
        self.link = AlexaLink(STATE_DIR / "alexa", self.names)
        self.link.on_change = self.changed.emit          # (from the other thread: Qt carries it over)
        self.loop = None
        self._want, self._busy, self._lock = {}, set(), threading.Lock()

    @property
    def bulbs(self) -> dict:
        out = {}
        for n, t in list(self.link.by_name.items()):
            t.key = key_of(n)
            out[t.key] = t
        return out

    @property
    def problem(self) -> str:
        return self.link.problem

    def start(self):
        if self.names:
            threading.Thread(target=self._run, name="alexa", daemon=True).start()

    def _run(self):
        try:
            import alexapy  # noqa: F401
        except Exception:
            self.link.problem = "Alexa support isn't installed"
            self.changed.emit()
            return
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        # Python 3.15 (the Surface's) made concurrent.futures.ThreadPoolExecutor a lazy import, and once PySide6
        # (6.12) is imported, a lazy import reached as module.name is never resolved: it stays a 'lazy_import'
        # object. asyncio calls that name for its helper threads (looking up a host's address), so every request
        # died at once with "'lazy_import' object is not callable". (A bare script resolves it before PySide6 is
        # in, so nothing run from outside Room showed it.) The class taken straight from its own module is real.
        # (asyncio also checks the loop's helper threads against that same name, so the name itself is put right: the
        # real class where the unresolved placeholder was — what resolving it would have done.)
        try:
            import concurrent.futures as cf
            from concurrent.futures.thread import ThreadPoolExecutor
            if not isinstance(vars(cf).get("ThreadPoolExecutor"), type):
                cf.ThreadPoolExecutor = ThreadPoolExecutor
            self.loop.set_default_executor(ThreadPoolExecutor(max_workers=4, thread_name_prefix="alexa"))
        except Exception as e:
            from .alexa import _log
            _log("couldn't make the helper threads:", repr(e))
        self.loop.run_until_complete(self.link.run())

    def set(self, key: str, on=None, dimming=None, kelvin=None, rgb=None, hs=None):
        t = self.bulbs.get(key)
        if not t or not self.loop:
            return
        a = self.link.apply(t.id, on=on, level=dimming, kelvin=kelvin, rgb=rgb, hs=hs)      # shown at once
        if a is None:
            return
        with self._lock:                                 # a slider being dragged: only the latest is sent
            power, kw = a
            if t.id in self._want:
                old = dict(self._want[t.id][1])
                if "color" in kw: old.pop("color_temperature", None)
                if "color_temperature" in kw: old.pop("color", None)
                kw = {**old, **kw}
            self._want[t.id] = (power, kw)
        self.loop.call_soon_threadsafe(lambda: self.loop.create_task(self._flush(t.id)))
        self.changed.emit()

    async def _flush(self, id_):
        if id_ in self._busy:
            return
        self._busy.add(id_)
        try:
            while True:
                with self._lock:
                    a = self._want.pop(id_, None)
                if a is None:
                    break
                try:
                    await self.link.send(id_, *a)
                except Exception:
                    pass
                await asyncio.sleep(0.3)                 # a lamp is asked at most about three times a second
        finally:
            self._busy.discard(id_)
            self.changed.emit()
