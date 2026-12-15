"""The Echo Dot (a hassmic Wyoming satellite) as the assistant's ear, in place of the Surface mic.

The Dot does the hard part on its own hardware — the "Alexa" wake word, echo cancelling and beamforming — and
streams the result over Wi-Fi. This presents it to the rest of the assistant exactly like `listen.Mic` does: the
same 80 ms int16 frames on a `.q`, so `Listener.record()` (VAD + Smart Turn) works unchanged. The wake word arrives
as a signal, the way a tap on the panel does, so `Listener`'s own "Alexa" model isn't used while the Dot is the ear.

It keeps the link up by itself (reconnecting with a backoff). `connected` says whether the Dot is reachable right
now; the assistant uses that to fall back to the Surface mic when the Dot is away. Config (config.json):
  "assistant": {"dot": {"host": "192.168.0.14", "port": 16700}}

Room's answers can be played on the Dot's own speaker too (DotVoice, below; "dot": {"speak": true}): the Dot takes
its own speaker out of what its mics hear, which it can't do for the Surface's. Off, Room answers on the Surface.

The Dot's sound goes through untouched. Its own settings are meant to be: "Wake word in the request" on, "Wake
sound" off, "Wake sound removal" off, "Noise reduction" off, "Mic level" -26 dBFS (14 Dec: a night of cutting the
Dot's chime out of its stream, and blanking it for Room's own, ended with both chimes off instead).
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
from wyoming.snd import Played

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
        self.blank = None                      # (from, to) seconds of each request's stream to silence: see chimed()
        self._blank_now = False
        self._n = 0                            # samples of this request's stream so far
        self.on_wake = on_wake                 # called (from the link thread) the moment the Dot hears "Alexa"
        self.q: queue.Queue = queue.Queue(maxsize=200)
        self.hold = None                       # (compat with Mic; the Dot does its own echo cancelling)
        self.tee = None                        # (compat with Mic; tests)
        self.stopping = False
        self.connected = threading.Event()
        self.down_since = time.time()          # when the link went away (None while it's up)
        self.on_connect = None                 # called when the link comes up
        self._wake = threading.Event()         # set on a detection, waited on by wait_wake()
        self.played = threading.Event()        # the Dot has played what say() sent it
        self.voice = None                      # a DotVoice, when Room's answers are played on the Dot
        self._buf = np.zeros(0, dtype=np.int16)
        self._in_rate = RATE                   # the Dot's audio rate, from AudioStart (resampled if not 16 kHz)
        self._thread = None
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

    def chimed(self):
        """Room has just played its chime for this request (at the wake itself). The Dot hears it from the Surface's
        speakers at a known place in what it sends: straight after the wake word. That stretch (`blank`) is
        silenced, by its place in the stream, so the chime is in neither the speech detector nor Sarvam's ears —
        left in, requests were understood worse (14 Dec). Whatever is said during the chime goes with it."""
        self._blank_now = True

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

    def say(self, pcm: np.ndarray, rate: int) -> bool:
        """One stretch of sound for the Dot's speaker, sent whole (int16, mono). The Dot plays it and answers
        "played"; while it plays, "Alexa" makes the Dot drop the rest and start a new request by itself."""
        client, loop = self._client, self._loop
        if client is None or loop is None or not len(pcm):
            return False
        self.played.clear()
        data = np.asarray(pcm, dtype="<i2").tobytes()

        async def go():
            await client.write_event(AudioStart(rate=rate, width=2, channels=1, timestamp=0).event())
            for i in range(0, len(data), 4096):
                await client.write_event(AudioChunk(rate=rate, width=2, channels=1, audio=data[i:i + 4096]).event())
            await client.write_event(AudioStop(timestamp=0).event())
        try:
            asyncio.run_coroutine_threadsafe(go(), loop).result(timeout=5)
            return True
        except Exception as e:
            log("dot: couldn't send its speaker the sound —", repr(e))
            return False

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
                self._raw = bytearray()
                self._full = 0
                self._n = 0
                self._blank_now = False
                if self.on_wake:
                    try:
                        self.on_wake()
                    except Exception:
                        pass
                if self.voice is not None:
                    self.voice.cut()              # "Alexa" over an answer the Dot was playing: the rest isn't sent
                self._wake.set()
            elif Played.is_type(ev.type):
                self.played.set()                 # the Dot has played what it was sent (DotVoice waits on this)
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
        if self._blank_now and self.blank:
            lo, hi = int(self.blank[0] * self._in_rate) - self._n, int(self.blank[1] * self._in_rate) - self._n
            if hi > 0 and lo < a.size:
                a = a.copy()
                a[max(0, lo):min(a.size, hi)] = 0
        self._n += a.size
        if self._in_rate != RATE and a.size:
            # simple linear resample to 16 kHz (the Dot normally already sends 16 kHz, so this rarely runs)
            n = max(1, int(round(a.size * RATE / self._in_rate)))
            a = np.interp(np.linspace(0, a.size, n, endpoint=False), np.arange(a.size), a).astype(np.int16)
        self._buf = np.concatenate([self._buf, a]) if self._buf.size else a
        while self._buf.size >= FRAME:
            frame = self._buf[:FRAME].copy()
            self._buf = self._buf[FRAME:]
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

    def _drain(self):
        try:
            while True:
                self.q.get_nowait()
        except queue.Empty:
            pass


class DotVoice:
    """Room's voice on the Dot's own speaker: what tts.Voice gives its player, sent to the Dot instead.

    One sentence at a time. Each is sent whole and the next waits until the Dot says it has played the one before:
    the Dot cuts what it is playing the moment it hears "Alexa" (and starts the new request by itself), but only up
    to the end of what it was last sent — so nothing is sent ahead. Room then learns of the cut by the new request
    arriving (DotMic, which calls cut()), and sends no more.

    Has the calls of player.Player that tts.Voice and the assistant use: begin, feed, end, stop, busy, speaking,
    wait_done, stats. If the Dot doesn't confirm a sentence, `ok` goes False for RETRY seconds and Room speaks on the
    Surface meanwhile (the assistant's choice: Assistant.voice_out)."""
    LEAD = 0.05         # s of silence before each sentence (the Dot's amplifier wakes on the first samples)
    LATE = 3.0          # s past a sentence's own length to wait for "played" before giving up on it
    RETRY = 300.0       # s the Dot's speaker is left alone after it failed
    BREATH = 0.25       # s between one sentence's end and the next being sent: the pause at a full stop

    def __init__(self, dot: DotMic):
        self.dot = dot
        dot.voice = self
        self._q: queue.Queue = queue.Queue()
        self._gen = 0
        self._active = 0            # sentences queued or playing
        self._lock = threading.Lock()
        self.bad_until = 0.0
        self.spoke = False          # something was sent to the Dot's speaker since begin()
        threading.Thread(target=self._run, name="dotvoice", daemon=True).start()

    @property
    def ok(self) -> bool:
        return self.dot.connected.is_set() and time.time() >= self.bad_until

    def begin(self):
        self.stop()
        self.spoke = False

    def feed(self, samples, rate=None):
        if isinstance(samples, (bytes, bytearray, memoryview)):
            x = np.frombuffer(samples, dtype="<i2")
        else:
            x = (np.clip(np.asarray(samples, dtype=np.float32), -1, 1) * 32767).astype("<i2")
        if not len(x):
            return
        rate = int(rate or 22050)
        x = np.concatenate([np.zeros(int(self.LEAD * rate), dtype="<i2"), x])
        with self._lock:
            self._active += 1
            self._q.put((self._gen, x, rate))

    def end(self):
        pass

    def _run(self):
        while True:
            gen, x, rate = self._q.get()
            try:
                if gen != self._gen:
                    continue                                   # (stopped, or cut by "Alexa", before its turn)
                secs = len(x) / rate
                if not self.dot.say(x, rate):
                    self._failed("the sound couldn't be sent")
                    continue
                self.spoke = True
                sent = time.time()
                end = sent + secs + self.LATE
                while time.time() < end and gen == self._gen and not self.dot.played.wait(0.05):
                    pass
                if gen == self._gen and not self.dot.played.is_set():
                    self._failed(f"it didn't say it had played {secs:.1f} s of sound")
                elif gen == self._gen:
                    # The next sentence goes out only once this one has had its own length to play, whatever the
                    # Dot says: its "played" can come before the sound has left its speaker, and the next sentence
                    # then ran into the end of this one, with no pause at the full stop (15 Dec). Then a breath —
                    # which is also time for a new request to show itself: cut by "Alexa", the Dot says "played"
                    # and starts the request in the same moment, and the next sentence must not go out into it.
                    took = time.time() - sent
                    if took < secs - 0.3:
                        log(f"dot: it said \"played\" {took:.2f} s after being sent {secs:.2f} s of sound — waiting out the rest")
                    while gen == self._gen and time.time() < sent + secs + self.BREATH:
                        time.sleep(0.02)
                    time.sleep(0.05)
            finally:
                with self._lock:
                    self._active = max(0, self._active - 1)

    def _failed(self, why):
        self.bad_until = time.time() + self.RETRY
        log(f"dot: its speaker — {why}; Room speaks on the Surface for the next {self.RETRY / 60:.0f} min")
        self.stop()

    def stop(self):
        """No more of this answer (what the Dot already has, it plays out: a sentence at most)."""
        with self._lock:
            self._gen += 1

    def cut(self):
        """The Dot heard "Alexa" over the answer and dropped the rest itself."""
        if self.speaking:
            log("dot: \"Alexa\" over Room's voice — the Dot stopped it, listening")
        self.stop()

    @property
    def busy(self) -> bool:
        return self.speaking

    @property
    def speaking(self) -> bool:
        return self._active > 0

    def wait_done(self):
        while self.speaking:
            time.sleep(0.05)

    def stats(self) -> dict:
        return {"starved": 0, "xruns": 0, "buffered_s": 0.0}
