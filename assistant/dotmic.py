"""The Echo Dot (a hassmic Wyoming satellite) as the assistant's ear, in place of the Surface mic.

The Dot does the hard part on its own hardware — the "Alexa" wake word, echo cancelling and beamforming — and
streams the result over Wi-Fi. This presents it to the rest of the assistant exactly like `listen.Mic` does: the
same 80 ms int16 frames on a `.q`, so `Listener.record()` (VAD + Smart Turn) works unchanged. The wake word arrives
as a signal, the way a tap on the panel does, so `Listener`'s own "Alexa" model isn't used while the Dot is the ear.

It keeps the link up by itself (reconnecting with a backoff). `connected` says whether the Dot is reachable right
now; the assistant uses that to fall back to the Surface mic when the Dot is away. Config (config.json):
  "assistant": {"dot": {"host": "192.168.0.14", "port": 16700}}

Nothing is sent back to the Dot to play — Room answers on the Surface's own speakers, as always.
"""
import asyncio
import queue
import threading
import time

import numpy as np

from wyoming.client import AsyncTcpClient
from wyoming.info import Describe
from wyoming.satellite import RunSatellite
from wyoming.audio import AudioStart, AudioStop, AudioChunk
from wyoming.wake import Detection
from wyoming.ping import Ping, Pong
from wyoming.pipeline import RunPipeline

RATE, FRAME = 16000, 1280      # 80 ms frames, to match listen.py


def log(*a):
    print("[assistant]", *a, flush=True)


class DotMic:
    """Drop-in for listen.Mic: `.q` of int16 frames, `.start()`, `.stop()`, `.hold`, `.tee`. Adds `.wait_wake()`
    (blocks until the Dot hears "Alexa") and `.connected` (an Event: set while the link is up)."""

    def __init__(self, host, port=16700, on_wake=None, keep=False):
        self.host, self.port = host, int(port)
        self.keep = bool(keep)                 # fault-finding ("dot": {"keep": true}): see save()
        self._raw = bytearray()                # with keep: everything the Dot sent since the last wake, untouched
        self._full = 0                         # frames lost because nothing was reading the queue
        self._mute_until = 0.0                 # see mute()
        self.on_wake = on_wake                 # called (from the link thread) the moment the Dot hears "Alexa"
        self.q: queue.Queue = queue.Queue(maxsize=200)
        self.hold = None                       # (compat with Mic; the Dot does its own echo cancelling)
        self.tee = None                        # (compat with Mic; tests)
        self.stopping = False
        self.connected = threading.Event()
        self.down_since = time.time()          # when the link went away (None while it's up)
        self.on_connect = None                 # called when the link comes up
        self._wake = threading.Event()         # set on a detection, waited on by wait_wake()
        self._buf = np.zeros(0, dtype=np.int16)
        self._in_rate = RATE                   # the Dot's audio rate, from AudioStart (resampled if not 16 kHz)
        self._thread = None
        self._skip = None                      # after a wake: dropping the Dot's own chime from its stream (see _chime)
        self._loop = None                      # the link thread's event loop (for pipeline_done from another thread)
        self._client = None                    # the live Wyoming client, while connected

    # -- the Mic interface the rest of the assistant uses --------------------
    def start(self):
        self._thread = threading.Thread(target=self._loop_thread, name="dotmic", daemon=True)
        self._thread.start()

    def stop(self):
        self.stopping = True

    def wait_wake(self, timeout=None):
        """Block until the Dot hears the wake word: 1.0, like Listener.wait_wake()'s score. -2.0 if the link went
        down meanwhile; None if `timeout` seconds pass first (the loop looks at its settings and calls again)."""
        end = time.time() + timeout if timeout else None
        while not self.stopping:
            if self._wake.wait(timeout=0.5):
                self._wake.clear()
                return 1.0
            if not self.connected.is_set():
                return -2.0
            if end and time.time() >= end:
                return None
        return -2.0

    def mute(self, seconds: float):
        """Blank what the Dot hears for this long from now: Room is about to play its own chime on the Surface, and
        the Dot can't tell that apart from the room (its own chime, left in, was taken for a request — 13 Dec).
        The sound is replaced with silence rather than dropped, so the timing of what follows is unchanged."""
        self._mute_until = time.time() + seconds

    def pipeline_done(self):
        """Tell the Dot the request is handled, so it stops streaming and its ring goes off and the next "Alexa"
        starts fresh. hassmic ran a wake→asr→tts pipeline; we hand back an empty tts reply (Room speaks the real
        answer on the Surface). Safe to call from the assistant thread — it runs on the link thread's loop."""
        loop, client = self._loop, self._client
        if loop is not None and client is not None and self.connected.is_set():
            try:
                asyncio.run_coroutine_threadsafe(self._end(client), loop)
            except Exception:
                pass

    async def _end(self, client):
        try:
            await client.write_event(AudioStart(rate=RATE, width=2, channels=1, timestamp=0).event())
            await client.write_event(AudioStop(timestamp=0).event())
        except Exception:
            pass

    # -- the Wyoming link ----------------------------------------------------
    def _loop_thread(self):
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._run())
        finally:
            loop.close()

    async def _run(self):
        backoff = 3
        while not self.stopping:
            try:
                async with AsyncTcpClient(self.host, self.port, connect_timeout=5) as client:
                    self._keepalive(client)
                    await client.write_event(Describe().event())
                    await client.write_event(RunSatellite().event())
                    self._client = client
                    self.down_since = None
                    self.connected.set()
                    if self.on_connect:
                        self.on_connect()
                    log(f"dot: connected to {self.host}:{self.port} — the Dot is the ear")
                    backoff = 3
                    await self._pump(client)
                    if not self.stopping:
                        log(f"dot: the Dot closed the link; reconnecting in {backoff}s — Surface mic meanwhile")
            except Exception as e:
                if not self.stopping:
                    log(f"dot: link down ({e!r}); retrying in {backoff}s — Surface mic meanwhile")
            finally:
                self.connected.clear()
                self._client = None
                if self.down_since is None:
                    self.down_since = time.time()
            if self.stopping:
                break
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 10)      # (was up to 60 s: unplugged for a minute, the Dot then sat red for most of another)

    @staticmethod
    def _keepalive(client):
        """Have the system notice a Dot that just vanished (unplugged, off the Wi-Fi): it says nothing as it goes,
        so the link looked up for ever and the Surface's mic never took over (13 Dec). Asked after 5 s of quiet,
        then every 3 s; three unanswered and the link is closed — about 15 s."""
        import socket
        try:
            sock = client._writer.get_extra_info("socket")
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, 5)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, 3)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, 3)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_USER_TIMEOUT, 15000)
        except Exception as e:
            log("dot: couldn't set the link to notice a vanished Dot —", repr(e))

    async def _pump(self, client):
        while not self.stopping:
            ev = await client.read_event()
            if ev is None:
                return
            if Ping.is_type(ev.type):
                await client.write_event(Pong(text=Ping.from_event(ev).text).event())   # keepalive: the Dot drops us without it
                continue
            if RunPipeline.is_type(ev.type) or Detection.is_type(ev.type):
                # hassmic's wake signal: it sends run-pipeline (not a detection event) when it hears "Alexa",
                # then streams the request's audio. Treat either as "the Dot woke".
                self._drain()                     # a new request: drop anything stale
                self._buf = np.zeros(0, dtype=np.int16)
                self._skip = {"n": 0, "onset": None}
                self._raw = bytearray()
                self._full = 0
                if self.on_wake:
                    try:
                        self.on_wake()
                    except Exception:
                        pass
                self._wake.set()
            elif AudioStart.is_type(ev.type):
                a = AudioStart.from_event(ev)
                self._in_rate = a.rate or RATE
            elif AudioChunk.is_type(ev.type):
                self._feed(AudioChunk.from_event(ev).audio)

    # -- audio -> 80 ms int16 frames ----------------------------------------
    def _feed(self, pcm_bytes: bytes):
        if self.keep and len(self._raw) < RATE * 2 * 20:
            self._raw += pcm_bytes
        a = np.frombuffer(pcm_bytes, dtype=np.int16)
        if time.time() < self._mute_until:
            a = np.zeros_like(a)
        if self._in_rate != RATE and a.size:
            # simple linear resample to 16 kHz (the Dot normally already sends 16 kHz, so this rarely runs)
            n = max(1, int(round(a.size * RATE / self._in_rate)))
            a = np.interp(np.linspace(0, a.size, n, endpoint=False), np.arange(a.size), a).astype(np.int16)
        self._buf = np.concatenate([self._buf, a]) if self._buf.size else a
        while self._buf.size >= FRAME:
            frame = self._buf[:FRAME].copy()
            self._buf = self._buf[FRAME:]
            if self._skip is not None and self._chime(frame):
                continue
            try:
                self.q.put_nowait(frame)
            except queue.Full:
                self._full += 1

    def save(self, sent):
        """With keep on: write what the Dot sent since the wake (raw) and what went to Sarvam (sent; None if nothing
        was heard) to ~/.local/state/room/dot/, newest 24 files kept. For comparing a request that went wrong."""
        if not self.keep:
            return
        try:
            import glob, os, wave
            d = os.path.expanduser("~/.local/state/room/dot"); os.makedirs(d, exist_ok=True)
            stamp = time.strftime("%H%M%S")
            for name, pcm in (("raw", bytes(self._raw)), ("sent", sent.astype("<i2").tobytes() if sent is not None else None)):
                if pcm is None:
                    continue
                with wave.open(os.path.join(d, f"{stamp}-{name}.wav"), "wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm)
            for old in sorted(glob.glob(os.path.join(d, "*.wav")))[:-24]:
                os.remove(old)
            log(f"dot: kept {stamp} — {len(self._raw) / 2 / RATE:.1f} s from the Dot, "
                + (f"{len(sent) / RATE:.1f} s sent to Sarvam" if sent is not None else "nothing sent")
                + (f" · {self._full} frames lost (queue full)" if self._full else ""))
        except Exception as e:
            log("dot: couldn't keep the recording:", repr(e))

    CHIME_LOUD, CHIME_BY, CHIME_LEN = -15.0, 1.5, 0.75

    def _chime(self, frame) -> bool:
        """True while this frame is held back or dropped as the Dot's own wake chime, which it sends down its mic
        stream: about 0.8 s of silence, then a ~0.7 s tone peaking around -9 dBFS (measured 13 Dec, nine recordings;
        the loudest speech frame was -20). Left in, the listener took the chime for a 0.6 s request and Sarvam made
        a lamp name out of it. Frames are held from the wake; when the loud burst comes, everything up to 0.75 s
        after it starts is dropped. If no burst comes in the first 1.5 s (the Dot's wake sound is off), the held
        frames are all let through, so nothing said straight after "Alexa" is lost."""
        k = self._skip
        t = k["n"] * FRAME / RATE
        k["n"] += 1
        if k["onset"] is None:
            rms = float(np.sqrt(np.mean(frame.astype(np.float32) ** 2)))
            if 20 * np.log10(max(rms, 1.0) / 32768) > self.CHIME_LOUD:
                k["onset"] = t
                k["held"] = []
                return True
            k.setdefault("held", []).append(frame)
            if t >= self.CHIME_BY:
                self._skip = None
                for f in k["held"][:-1]:            # (the caller queues this last frame itself)
                    try:
                        self.q.put_nowait(f)
                    except queue.Full:
                        self._full += 1
                if self.keep:
                    log(f"dot: no chime in the first {self.CHIME_BY} s — nothing cut")
                return False
            return True
        if t >= k["onset"] + self.CHIME_LEN:
            self._skip = None
            if self.keep:
                log(f"dot: chime at {k['onset']:.2f} s — the first {t:.2f} s cut")
            return False
        return True

    def _drain(self):
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass
