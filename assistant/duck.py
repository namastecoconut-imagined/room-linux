"""Music down the moment "Alexa" is heard, back exactly where it was afterwards — every app playing (AirPlay, the
Surface's Spotify, a browser), never a speaker as a whole and never the assistant's own voice.

Each stream's own level is read first and put back exactly (not "to full"): the Surface's Spotify (Soloist) uses its
stream level as Spotify's volume, so "back to full" blasted it last time.
"""
import json
import os
import subprocess
import threading
import time

LEVEL = 0.15            # music at 15 % of where it was while you talk and Room answers
LAG = 0.15              # a stream turned down is quiet in the room this much later (the speaker's own buffer)…
LAG_BT = 0.45           # …and a Bluetooth speaker has more of the old, loud sound still on its way (quiet())
FLOOR = 0.86            # while Room talks, the speaker is set to this (wpctl's scale) — Settings → More settings → Sound →
                        # Assistant's voice (__main__.floor), up or down from where the music had it: Room's voice shares
                        # the speaker with the music, so a speaker turned down for music left the voice too quiet, and
                        # one turned up for it was too loud at night. Put back exactly after the conversation; the music,
                        # ducked to 15 % of its own level meanwhile, stays quiet under it.


class Duck:
    """down() / up() go to one worker in order (two threads could run up before down and leave music low)."""

    def __init__(self, floor=FLOOR):
        import queue
        self.saved: dict = {}
        self.floor = floor
        self.sink_was = None        # the speaker's level before it was set for the conversation
        self.target = None          # which speaker that is: the Surface's own (speaker.py), set at down()
        self.on = False
        self.ready = threading.Event()      # down() has been carried out (quiet())
        self.music = False                  # …and something was playing when it was
        self.quiet_at = 0.0                 # …which is quiet in the room from this moment
        self.q = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    def down(self):
        self.q.put("down")

    def up(self):
        self.q.put("up")

    def cover(self):
        """Music that started during the conversation goes down too. A song Room was just asked for starts on a new
        stream at its full level while the speaker is still set for Room's voice: it played loud over the answer,
        then dropped when the conversation ended (14 Dec). Only while a conversation has things turned down."""
        self.q.put("cover")

    def quiet(self):
        """For a request said over music (Listener.gate): None until down() has been carried out, "none" if nothing
        was playing, "wait" while the music is still loud in the room, "go" once it is down. "Alexa, turn it down"
        in one breath over music reached Sarvam as music with a voice under it, and came back as nothing (15 Dec):
        the music is only lowered once "Alexa" has been heard, and a Bluetooth speaker plays on a moment longer."""
        if not self.ready.is_set():
            return None
        if not self.music:
            return "none"
        return "go" if time.time() >= self.quiet_at else "wait"

    def settle(self, timeout=3.0):
        """Wait until everything asked for so far has been done. Before Room is asked to set a volume: up() only
        queues the speaker's level going back, and it landed just after Room's new volume — "volume to maximum"
        was set to 100 and put back to where it had been, every time (13 Dec)."""
        done = threading.Event()
        self.q.put(done)
        done.wait(timeout)

    def _worker(self):
        while True:
            want = self.q.get()
            if isinstance(want, threading.Event):
                want.set()
                continue
            try:
                # the music down FIRST, then the speaker up: the other way round, the music blared for a moment
                if want == "down" and not self.saved:
                    t0, nodes = time.time(), self._dump()
                    playing = False
                    for sid, app, v, running in self._streams(nodes, True):
                        self.saved[sid] = (app, v)
                        playing = playing or (running and v > 0.02)
                        subprocess.run(["wpctl", "set-volume", str(sid), f"{v * LEVEL:.3f}"], timeout=2,
                                       stderr=subprocess.DEVNULL)
                    if not self.ready.is_set():
                        bt = playing and self._bluetooth(nodes)
                        self.music, self.quiet_at = playing, time.time() + (LAG_BT if bt else LAG)
                        self.ready.set()
                        if playing:
                            print(f"[assistant] music was playing{' (Bluetooth speaker)' if bt else ''} — down in "
                                  f"{time.time() - t0:.2f} s", flush=True)
                if want == "down":
                    self.on = True
                    self.ready.set()
                if want == "up":
                    self.on = False
                    self.ready.clear()
                    self.music = False
                if want == "cover" and getattr(self, "on", False):
                    # new streams go down; and one that has come back up goes down again — when Spotify starts on
                    # the Surface, Room puts it "to full" a second later, which undid this (14 Dec, in the log:
                    # "Spotify here was at 14 % — to full": the 14 % was this turning it down)
                    by_app = {app: v for app, v in self.saved.values()}
                    for sid, app, v in self._streams():
                        base = self.saved[sid][1] if sid in self.saved else by_app.get(app, v)
                        self.saved.setdefault(sid, (app, base))
                        if v > base * LEVEL + 0.02:
                            subprocess.run(["wpctl", "set-volume", str(sid), f"{base * LEVEL:.3f}"], timeout=2,
                                           stderr=subprocess.DEVNULL)
                if want == "down" and self.sink_was is None:
                    self.target = self._target()
                    if self.target is None:
                        print("[assistant] the Surface's speakers aren't there — no speaker's volume is changed", flush=True)
                    v = self._sink() if self.target else None
                    if v is not None and abs(v - self.floor) > 0.005:
                        self.sink_was = v
                        subprocess.run(["wpctl", "set-volume", self.target, f"{self.floor:.2f}"], timeout=2,
                                       stderr=subprocess.DEVNULL)
                        print(f"[assistant] speaker {v:.2f} → {self.floor:.2f} for the conversation", flush=True)
                if want == "up" and self.sink_was is not None and self.target:
                    v = self._sink()
                    if v is not None and abs(v - self.floor) < 0.015:        # not changed meanwhile ("volume 20")
                        subprocess.run(["wpctl", "set-volume", self.target, f"{self.sink_was:.2f}"], timeout=2,
                                       stderr=subprocess.DEVNULL)
                    self.sink_was = None
                if want == "up" and self.saved:
                    # put back by stream, and by app for streams that weren't there before: an app that started a new
                    # stream meanwhile (the Surface's Spotify does, per song) got the lowered level from PipeWire's
                    # memory of that app — and stayed quiet ("it went back to a lower volume and stayed there")
                    by_app = {app: v for app, v in self.saved.values()}
                    for sid, app, now in self._streams():
                        v = self.saved[sid][1] if sid in self.saved else by_app.get(app)
                        if v is not None:
                            subprocess.run(["wpctl", "set-volume", str(sid), f"{v:.3f}"], timeout=2,
                                           stderr=subprocess.DEVNULL)
                    self.saved = {}
                elif want == "forget":
                    self.saved = {}
            except Exception as e:
                print("[assistant] duck:", repr(e), flush=True)

    @staticmethod
    def _target():
        """The Surface's own speakers (where Room's voice plays, speaker.py) — None if they aren't there: then no
        speaker is touched (18 Nov: with them missing, the default was the Bluetooth speaker, and it was raised to 85 %)."""
        from .speaker import surface
        s = surface()
        return str(s[0]) if s else None

    def _sink(self):
        try:
            out = subprocess.run(["wpctl", "get-volume", self.target], capture_output=True, text=True,
                                 timeout=2).stdout
            return float(out.split()[1])
        except Exception:
            return None

    @staticmethod
    def _dump():
        return json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=3).stdout or "[]")

    @staticmethod
    def _bluetooth(nodes):
        """Is a Bluetooth speaker connected (the music's sound is then later still: LAG_BT)?"""
        for n in nodes:
            p = (n.get("info") or {}).get("props") or {}
            if p.get("media.class") == "Audio/Sink" and str(p.get("node.name", "")).startswith("bluez_output"):
                return True
        return False

    @staticmethod
    def _streams(nodes=None, state=False):
        """(id, app, level) of every app's sound; with state, also whether it is playing right now."""
        if nodes is None:
            nodes = Duck._dump()
        out = []
        for n in nodes:
            p = (n.get("info") or {}).get("props") or {}
            if n.get("type") != "PipeWire:Interface:Node" or p.get("media.class") != "Stream/Output/Audio":
                continue                    # (the apps themselves are listed too, with the same class — not volumes)
            if str(p.get("application.process.id")) == str(os.getpid()):
                continue                    # the assistant's own voice
            name = (p.get("node.name") or "").lower()
            who = " ".join(str(p.get(k, "")) for k in ("application.name", "node.name")).lower()
            if "room assistant" in who or "room sound" in who or name.startswith(("effect_", "output.", "input.")) \
                    or p.get("node.virtual") or p.get("factory.name") == "filter-chain" or "filter" in name \
                    or "loopback" in name:
                continue
            props = (((n.get("info") or {}).get("params") or {}).get("Props") or [{}])[0] or {}
            vols = props.get("channelVolumes") or [1.0]
            app = p.get("application.name") or p.get("application.process.binary") or name
            row = (n["id"], app, max(vols) ** (1 / 3))                # wpctl's scale (cubic)
            # (a stream with no state given counts as playing: better a chime to wait for than a command lost)
            out.append(row + ((n.get("info") or {}).get("state", "running") == "running",) if state else row)
        return out
