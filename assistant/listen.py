"""The assistant's ears: the raw Surface mic → the wake word → (music down) → your request, recorded until you've
finished → Sarvam's words.

Built on step 3 and 4's measurements on this Surface:
  • the RAW mic, held at 65 % (100 % clipped — 47,000 clipped samples in 3 minutes of music; the noise-suppressed
    "Surface Mic" was no better for the wake word, and worse for every speech-to-text option);
  • Sarvam, sent the whole request once you've finished (7.1 % word errors, all the Hinglish right, 0.4 s) — not
    streamed: its live guesses were the garbage on screen last time;
  • you've finished when you pause and Smart Turn (turn.py) hears a finished sentence — asked after CHECKS of silence;
    an unfinished one ("set a timer for…") gets up to PATIENT. Without the model: END_QUIET of silence (Silero VAD).
    Before you start, it waits up to ONSET for you (a pause after "Alexa" is fine).

Wake word: Room's own "Alexa" (assistant/models/alexa.onnx, LiveKit WakeWord); openWakeWord's stock "alexa" only
if that's missing.
"""
import io
import json
import os
import queue
import subprocess
import threading
import time
import wave

import numpy as np

MODELS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")     # ship with Room (assistant/models)
RATE, FRAME = 16000, 1280                          # 80 ms frames


def log(*a):
    print("[assistant]", *a, flush=True)


# ---------------------------------------------------------------- the mic
EARS = "room-assistant-ears"


class Mic:
    """The raw Surface mic at a fixed level, 80 ms frames (int16) on a queue — with what Room is playing (music, its
    own voice) taken back out first (assistant/echo.py; "assistant": {"echoCancel": false} in config.json turns it
    off).

    With echo cancelling it records one two-channel stream that nothing links by itself: Room links the mic into the
    left channel and the Surface's own speakers' monitor into the right, so the two arrive in step, sample for sample.
    The monitor link is passive — it never wakes a sleeping speaker or keeps it on. A Bluetooth speaker is never linked:
    with one in the stream PipeWire got killed every 8 s (no sound, the speaker dropped), and on the Xiaomi "Alexa" is
    10/10 without cancelling anyway. If PipeWire still restarts twice in 3 min with this on, echo cancelling turns itself
    off until the assistant restarts. If it ever doesn't deliver sound, it falls back to the plain mic without echo
    cancelling, so the assistant always hears."""

    def __init__(self, level=0.65, echo=True):
        self.level = level
        self.echo = None
        if echo:
            try:
                from .echo import EchoCanceller
                self.echo = EchoCanceller()
            except Exception as e:
                log(f"echo cancelling is off — {e!r}")
        self.q: queue.Queue = queue.Queue(maxsize=200)
        self.proc = None
        self.stopping = False
        self.tee = None                     # tests: called with (mic, playing, cleaned) for every frame
        self.hold = None                    # () -> True while Room is speaking: echo cancelling rests then (below)
        self.linked = set()
        self._pw_pid, self._pw_deaths = None, []

    @staticmethod
    def raw_source():
        nodes = json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=5).stdout or "[]")
        for n in nodes:
            p = (n.get("info") or {}).get("props") or {}
            if p.get("media.class") == "Audio/Source" and p.get("node.name", "").startswith("alsa_input"):
                return p["node.name"], n["id"]
        return None, None

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    @staticmethod
    def _link(out_port, in_port, passive=False):
        cmd = ["pw-link"] + (["--passive"] if passive else []) + [out_port, in_port]   # (--passive is a flag here)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return r.returncode == 0 or "exist" in (r.stderr or "").lower()

    def _wire(self, mic):
        """(Re)link the mic and every output's monitor into the ears. True if the mic is in."""
        ok = self._link(f"{mic}:capture_FL", f"{EARS}:input_FL")
        from .echo import outputs
        for o in outputs():
            if not o.startswith("alsa_output"):
                continue                    # the Surface's own speakers only (see the class note)
            for ch in ("FL", "FR"):
                if self._link(f"{o}:monitor_{ch}", f"{EARS}:input_FR", passive=True) and o not in self.linked:
                    self.linked.add(o)
                    log(f"echo: listening to what's playing on {o}")
        return ok

    def _run(self):
        while not self.stopping:
            name, nid = self.raw_source()
            if not name:
                log("no mic found — trying again in 5 s"); time.sleep(5); continue
            subprocess.run(["wpctl", "set-volume", str(nid), f"{self.level:.2f}"], timeout=3)
            if self.echo and self._sound_system_keeps_dying():
                log("echo: the sound system restarted twice in 3 min with echo cancelling on — turned it off until "
                    "the assistant restarts")
                self.echo = None
            if self.echo and self._ears(name):
                continue
            self._plain(name)

    def _sound_system_keeps_dying(self) -> bool:
        """True once PipeWire has been restarted twice within 3 minutes while echo cancelling was on. Its stream
        (mic + speaker in one) once got PipeWire killed every 8 s, which dropped the Bluetooth speaker and all
        sound each time; this guard makes sure that can never run for more than a couple of restarts."""
        try:
            pid = subprocess.run(["systemctl", "--user", "show", "-p", "MainPID", "--value", "pipewire"],
                                 capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception:
            return False
        if pid == "0":                      # mid-restart: not running yet — wait for its new PID
            pid = ""
        now = time.time()
        if self._pw_pid and pid and pid != self._pw_pid:
            self._pw_deaths = [t for t in self._pw_deaths if now - t < 180] + [now]
        if pid:
            self._pw_pid = pid
        return len(self._pw_deaths) >= 2

    def _ears(self, name) -> bool:
        """The two-channel stream, mic + what's playing. False if it couldn't get going (then: the plain mic)."""
        self.linked = set()
        self.proc = subprocess.Popen(["pw-record", "--raw", "--target", "0", "--rate", str(RATE), "--channels", "2",
                                      "--format", "f32", "--latency", "40ms", "-P",
                                      f'{{ node.name = "{EARS}" application.name = "Room assistant" }}', "-"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        wired = False
        for _ in range(30):                 # its ports appear a moment after it starts
            time.sleep(0.1)
            if self._wire(name):
                wired = True; break
        got = threading.Event()
        self.last = time.time()
        proc = self.proc

        def watchdog():
            # No sound within 3 s at the start: this way doesn't work here (then: the plain mic). And later, any 3 s
            # with no sound at all — the mic or a link went away (after a restart the mic's node can be made again
            # once the session settles, leaving this stream linked to nothing, waiting forever: "no sound from the
            # mic") — start it again, linked afresh.
            if not got.wait(3):
                if proc.poll() is None:
                    proc.terminate()
                return
            while proc.poll() is None and not self.stopping:
                time.sleep(1)
                if time.time() - self.last > 3:
                    log("the mic went quiet (its link went away) — linking it again")
                    proc.terminate(); return
        threading.Thread(target=watchdog, daemon=True).start()
        if not wired:
            log("echo: couldn't link the mic into the echo canceller — using the plain mic")
            self.proc.terminate(); self.echo = None; return False
        log(f"listening on {name} at {round(self.level * 100)} %, with echo cancelling")
        next_wire = time.time() + 10
        while not self.stopping:
            b = self.proc.stdout.read(FRAME * 8)
            if len(b) < FRAME * 8:
                break
            got.set(); self.last = time.time()
            x = np.frombuffer(b, dtype="<f4").reshape(-1, 2)
            mic, ref = x[:, 0].copy(), x[:, 1].copy()
            try:
                # while Room speaks, nothing is listening for you yet, and the canceller's Python work competed with
                # the voice for the interpreter (its sound callback runs in Python too) — the voice broke up
                if self.hold and self.hold():
                    f = (np.clip(mic, -1, 1) * 32767).astype(np.int16)
                else:
                    f = self.echo.process(mic, ref)
            except Exception as e:
                log(f"echo cancelling failed — {e!r}"); f = (np.clip(mic, -1, 1) * 32767).astype(np.int16)
            if self.tee:
                self.tee(mic, ref, f)
            self._put(f)
            if time.time() > next_wire:
                next_wire = time.time() + 10
                threading.Thread(target=self._wire, args=(name,), daemon=True).start()
        if self.proc.poll() is None:
            self.proc.terminate()
        if not got.is_set():
            log("echo: no sound came through the echo canceller — using the plain mic")
            self.echo = None; return False
        if not self.stopping:
            log("the mic stopped — starting it again"); time.sleep(1)
        return True

    def _plain(self, name):
        self.proc = subprocess.Popen(["pw-record", "--raw", "--target", name, "--rate", str(RATE), "--channels", "1",
                                      "--format", "s16", "--latency", "40ms", "-P",
                                      '{ application.name = "Room assistant" }', "-"],
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        log(f"listening on {name} at {round(self.level * 100)} %")
        while not self.stopping:
            b = self.proc.stdout.read(FRAME * 2)
            if len(b) < FRAME * 2:
                break
            self._put(np.frombuffer(b, dtype="<i2"))
        if self.proc.poll() is None:
            self.proc.terminate()
        if not self.stopping:
            log("the mic stopped — starting it again"); time.sleep(1)

    def _put(self, f):
        try:
            self.q.put_nowait(f)
        except queue.Full:                  # fallen behind: drop the oldest, stay live
            try: self.q.get_nowait()
            except queue.Empty: pass

    def stop(self):
        self.stopping = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


# ---------------------------------------------------------------- the wake word
class Wake:
    """Room's own "Alexa" (assistant/models/alexa.onnx, LiveKit WakeWord, trained for Room: 10/10 in a quiet room and
    18/20 over music on this Surface's raw mic, no false alarms — the stock model caught 7/10 and 3/20). It ships with
    the repo, so every install and update has it. If it's missing or won't load, the stock openWakeWord "alexa"
    (also in assistant/models) takes over, so the assistant always has a wake word."""
    OWN = os.path.join(MODELS, "alexa.onnx")

    def __init__(self, threshold=None):
        self.threshold = float(threshold or 0.5)
        self.m = None
        if os.path.exists(self.OWN):
            try:
                from livekit.wakeword import WakeWordModel
                import onnxruntime as ort
                # One thread, no spinning: it runs every 80 ms, and onnxruntime's default (a worker per core, kept
                # spinning between runs) held three cores at ~60 % nonstop and made the Surface hot. Same scores.
                o = ort.SessionOptions(); o.inter_op_num_threads = o.intra_op_num_threads = 1
                o.add_session_config_entry("session.intra_op.allow_spinning", "0")
                self.m = WakeWordModel(models=[self.OWN], sess_options=o)
                self.name = "Room's own alexa.onnx (LiveKit)"
            except Exception as e:
                log(f"couldn't load Room's own wake word ({e!r}) — using the stock one")
        if self.m is None:
            from openwakeword.model import Model
            self.m = Model(wakeword_models=[os.path.join(MODELS, "alexa_v0.1.onnx")], inference_framework="onnx",
                           melspec_model_path=os.path.join(MODELS, "melspectrogram.onnx"),
                           embedding_model_path=os.path.join(MODELS, "embedding_model.onnx"))
            self.name = "openWakeWord alexa (stock — Room's own model is missing)"
        log("wake word:", self.name, "· threshold", self.threshold)

    def score(self, frame) -> float:
        return float(max(self.m.predict(frame).values() or [0.0]))

    def reset(self):
        self.m.reset()


# ---------------------------------------------------------------- speech or not (Silero VAD, ONNX)
class VAD:
    def __init__(self):
        import onnxruntime as ort
        o = ort.SessionOptions(); o.inter_op_num_threads = o.intra_op_num_threads = 1
        self.s = ort.InferenceSession(os.path.join(MODELS, "silero_vad.onnx"), sess_options=o,
                                      providers=["CPUExecutionProvider"])
        self.reset()

    def reset(self):
        self.state = np.zeros((2, 1, 128), np.float32)
        self.ctx = np.zeros(64, np.float32)
        self.pending = np.zeros(0, np.float32)

    def prob(self, frame) -> float:
        """Highest speech probability in this 80 ms frame (Silero runs on 32 ms pieces, with 64 samples of context)."""
        self.pending = np.concatenate([self.pending, frame.astype(np.float32) / 32768])
        best = 0.0
        while len(self.pending) >= 512:
            x = np.concatenate([self.ctx, self.pending[:512]])[None, :]
            out, self.state = self.s.run(None, {"input": x, "state": self.state, "sr": np.array(RATE, np.int64)})
            self.ctx = self.pending[448:512].copy()
            self.pending = self.pending[512:]
            best = max(best, float(out[0][0]))
        return best


# ---------------------------------------------------------------- the words
_HTTP, _HTTP_AT = None, 0.0
STALE = 40.0        # a connection to Sarvam that has sat this long is not used again (_http)


def _http(new=False):
    """The kept connection to Sarvam — unless it has sat idle (or new is asked): then a new one. A connection left
    open for hours is dead without either end saying so; the first request after a quiet night went into it and
    waited out the whole 15 s ("can't reach the internet", 5 times in 2 days: 15 Dec). Claude's connections already
    had this rule (brain._Pool, 50 s)."""
    global _HTTP, _HTTP_AT
    now = time.time()
    if _HTTP is not None and (new or now - _HTTP_AT > STALE):
        try:
            _HTTP.close()
        except Exception:
            pass
        _HTTP = None
    if _HTTP is None:
        import requests
        _HTTP = requests.Session()
    _HTTP_AT = now
    return _HTTP


def warm():
    """Open (or refresh) the connection to Sarvam while you're still talking — a cold one added ~2 s to the words
    (2.4 and 2.5 s instead of 0.45 on the Surface)."""
    def go():
        try:
            _http().head("https://api.sarvam.ai/", timeout=5)
        except Exception:
            pass
    threading.Thread(target=go, daemon=True).start()


MODEL, OLD = "saaras:v4", "saarika:v2.5"     # Sarvam's newest (Dec 2026); the one before, kept to fall back on
TREBLE = 30.0                                 # dB of treble the request is given before it's sent (treble())


def _wav(pcm: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm.astype("<i2").tobytes())
    return buf.getvalue()


def treble(pcm: np.ndarray, db: float = TREBLE) -> np.ndarray:
    """The request with its treble brought back up before Sarvam gets it. The Surface's mics sit behind its enclosure,
    which takes the sound above ~700 Hz down 20–45 dB — where the consonants are ("living room lamps" came back as
    "I mean, sarvam, sarvam"). Nothing changes below 700 Hz; the boost rises to db at 4 kHz and stays there, without
    shifting anything in time; then it's levelled so it can't clip. Measured on the Surface's own recordings, +30 dB
    puts back about the share of sound a voice normally has there. db 0: as recorded.
    ("assistant": {"treble": 0} in config.json turns it off; any other number is the dB.)"""
    if db <= 0 or not len(pcm):
        return pcm
    x = pcm.astype(np.float64)
    n = 1 << int(np.ceil(np.log2(len(x) * 2)))
    f = np.fft.rfftfreq(n, 1 / RATE)
    t = np.clip(np.log2(np.maximum(f, 1) / 700) / np.log2(4000 / 700), 0, 1)
    y = np.fft.irfft(np.fft.rfft(x, n) * 10 ** (db * t / 20), n)[:len(x)]
    peak = np.abs(y).max()
    return (y / peak * 0.9 * 32767).astype(np.int16) if peak > 0 else pcm


class NoAnswer(Exception):
    """Sarvam was reached (or should have been) and didn't answer in time, twice."""


def _ask(data: bytes, key: str, model: str, keyterms) -> str:
    import requests
    form = {"model": model, "language_code": "en-IN"}
    if model.startswith("saaras"):
        form["mode"] = "transcribe"
        if keyterms:                               # words to expect: the rooms and lamps, "Alexa" (v4 only, ≤ 50)
            form["keyterms"] = json.dumps(list(keyterms)[:50])
    # Sarvam answers in about a quarter of a second. No answer in 6 s: once more, on a new connection, before giving
    # up (it used to wait 15 s on the one connection and then give up).
    for n, wait in enumerate(((4, 6), (4, 9))):
        try:
            r = _http(new=n > 0).post("https://api.sarvam.ai/speech-to-text", headers={"api-subscription-key": key},
                                      files={"file": ("request.wav", data, "audio/wav")}, data=form, timeout=wait)
            break
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
            log(f"words: Sarvam didn't answer ({type(e).__name__}) — " + ("once more, on a new connection" if n == 0 else "twice"))
            if n:
                if isinstance(e, requests.exceptions.Timeout):
                    raise NoAnswer(str(e)) from e
                raise
    if r.status_code != 200:
        raise RuntimeError(f"Sarvam {r.status_code}: {r.text[:160]}")
    return (r.json().get("transcript") or "").strip()


def sarvam(pcm: np.ndarray, key: str, keyterms=None, boost: float = TREBLE) -> str:
    """The words. Saaras v4 with the words to expect, the treble brought back first; if v4 turns a request down (not
    the network — that's the same for both), the old model has it, so the assistant never goes deaf over it."""
    data = _wav(treble(pcm, boost))
    try:
        return _ask(data, key, MODEL, keyterms)
    except RuntimeError:                          # Sarvam answered, but not with words
        return _ask(data, key, OLD, None)


# ---------------------------------------------------------------- one request
class Listener:
    """wait_wake() blocks until "Alexa"; record() then returns your request's audio (or None if you said nothing).
    on_wake / on_done are called as it goes (music down / back up, the screen, a chime)."""
    ONSET = 5.0             # after "Alexa": how long it waits for you to start
    CUE_AFTER = 0.35        # the chime for someone waiting: this long after the wake word with nothing said (record)
    CUE_MUTE = 0.64         # …and this much of the mic after it is the chime itself (0.22 s, the speaker's quarter
                            # second, the room): silenced, and not speech
    cue = None              # what plays it (the assistant sets it per request)
    gate = None             # said over music (the assistant sets it per request: duck.quiet): see record()
    GATE_UNSURE = 1.0       # not known this long after the wake word whether music is playing: there is none
    GATE_MAX = 2.5          # the music still not down this long after the wake word: listen anyway
    END_QUIET = 1.4         # once you've started: this much silence and you've finished (1.0 cut people off when they
                            # paused mid-sentence — "set a timer for… ten minutes"; "assistant": {"endQuiet": …})
    STILL_SPEECH = 0.35     # once you've started, a frame this likely to be speech still counts as you talking (Silero's
                            # own advice: start at 0.5, carry on down to ~0.35) — soft or trailing words between
                            # louder ones no longer read as silence
    CHECKS = (0.24, 0.72, 1.36)   # Smart Turn is asked at these points of a pause (one 80 ms frame each, ~40 ms of work)
    DONE = 0.5              # …and this sure that you've finished ends the request
    PATIENT = 2.5           # it heard you trail off: at most this much silence before it ends anyway
    # Smart Turn can't judge a word or two: it called "Right" finished (and the answer after it was lost) and "Yes"
    # unfinished (2.5 s wait) — 18 Nov. So for short replies a plain pause decides:
    FILLER = 0.5            # less speech than this ("um", "right", "so"): a filler — keep listening up to FILLER_WAIT
    FILLER_WAIT = 1.5
    BRIEF = 1.0             # less than this ("yes", "no", "four AM"): ends after BRIEF_WAIT of pause (or sooner if
    BRIEF_WAIT = 0.8        # Smart Turn is BRIEF_SURE)
    BRIEF_SURE = 0.9
    MAX = 15.0
    PRE = 0.15              # audio kept from just before the request starts (not the "Alexa" before it)
    TAIL = 0.25             # the end of "Alexa" itself is still in the first moment: not the start of a request

    def __init__(self, mic: Mic, wake: Wake, vad: VAD):
        self.mic, self.wake, self.vad = mic, wake, vad
        self.turn = None                    # Smart Turn (turn.py), set by the assistant; None: the END_QUIET rule
        self.last_wake = 0.0
        self.tap = threading.Event()        # a tap on the panel: listen now, no wake word needed
        self.abort = threading.Event()      # stop listening to this request (a tap to cancel)
        self.leave = threading.Event()      # stop waiting for the wake word (the Dot is back: it's the ear again)
        # set by the assistant for each request (the Echo Dot sends the wake word with the request, see __main__.turn):
        self.tail = self.TAIL               # sound before this much of the stream is never the start of a request
        self.whole_from = None              # send the stream from this second on, not just from where you started
        self.on_level = None                # called ~12 times a second with your voice's level (0…1) while recording
        self.floor = -50.0                  # the room's own hum (dB), followed as it goes: the level is your voice above it

    verbose = False         # print the mic level and the best "Alexa" score every 2 s (tests)

    def wait_wake(self) -> float:
        best, loud, since = 0.0, 0.0, time.time()
        while True:
            if self.tap.is_set():
                self.tap.clear()
                return -1.0
            if self.leave.is_set():
                self.leave.clear()
                return -3.0
            try:
                f = self.mic.q.get(timeout=0.5)
            except queue.Empty:
                if time.time() - since > 3:
                    log("no sound from the mic"); since = time.time()
                continue
            s = self.wake.score(f)
            if self.verbose:
                best = max(best, s)
                loud = max(loud, float(np.sqrt(np.mean((f.astype(np.float32) / 32768) ** 2))))
                if time.time() - since > 2:
                    print(f"   mic {20 * np.log10(max(loud, 1e-6)):6.1f} dB · best \"Alexa\" score {best:.2f}", flush=True)
                    best, loud, since = 0.0, 0.0, time.time()
            if s >= self.wake.threshold and time.time() - self.last_wake > 2.0:
                self.last_wake = time.time()
                self.wake.reset()
                return s

    def _pool(self):
        if getattr(self, "_turn_pool", None) is None:
            from concurrent.futures import ThreadPoolExecutor
            self._turn_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="turn")
        return self._turn_pool

    def voice_level(self, f, p) -> float:
        """How loud *your voice* is, 0…1, for the screen. Only speech counts (Silero's probability gates it), and only
        what's above the room's own hum: a silent room used to read as a fair level — the raw mic at 65 % hears the
        fan and the room at about −50 dB — so the light on the listening screen kept swelling with nobody talking."""
        rms = float(np.sqrt(np.mean((f.astype(np.float32) / 32768) ** 2)))
        db = 20 * np.log10(max(rms, 1e-5))
        self.floor += (db - self.floor) * (0.3 if db < self.floor else 0.01)
        loud = max(0.0, min(1.0, (db - self.floor - 4) / 22))
        return loud * max(0.0, min(1.0, (p - 0.15) / 0.35))

    def record(self, onset=None, fresh=False):
        """fresh: drop what the mic queued before now (after Room has spoken: that's its own voice). Not after
        "Alexa" — whatever you started saying straight after it is already queued, and is wanted."""
        onset = onset or self.ONSET
        self.abort.clear()
        dropped = 0
        while fresh and not self.mic.q.empty():
            try: self.mic.q.get_nowait(); dropped += 1
            except queue.Empty: break
        if fresh:
            log(f"follow-up: listening (up to {onset:.0f} s to start) · {dropped * FRAME / RATE:.2f} s of sound from before dropped")
        self.vad.reset()
        if self.on_level:
            self.on_level(0.0)
        frames, started, quiet, t0 = [], None, 0.0, time.time()
        tail, whole = (self.TAIL, None) if fresh else (self.tail, self.whole_from)
        onset0 = onset
        onset += max(0.0, tail - self.TAIL)
        # over music (gate): the music is only lowered once "Alexa" is heard, so what is said in the same breath is
        # said over it, and the stream until it is down is music, which can pass for a voice. So then: nothing counts
        # until the music is down; the chime says so; the request is what comes after the chime, and only that is sent
        gstate, tail0, held = ("ask" if (self.gate and not fresh) else "off"), tail, None
        # the chime only for someone who waits for it (cue, set by the assistant for a request the Dot began): said in
        # one breath — "Alexa, turn on the lights" — there is speech straight after the wake word and no chime comes;
        # nothing by CUE_AFTER and it plays, and what the mic hears of it (CUE_MUTE) is silenced and isn't speech
        cue_at = (tail + self.CUE_AFTER) if (self.cue and not fresh) else None
        mute_to = 0.0
        asked, said = set(), []             # this pause's Smart Turn checks; every check this request (for the log)
        job, pause = None, 0                # a Smart Turn check running beside the listening (and for which pause)
        while True:
            if self.abort.is_set():
                return None, {"onset": None, "took": time.time() - t0, "aborted": True}
            try:
                f = self.mic.q.get(timeout=0.5)
            except queue.Empty:
                continue
            frames.append(f)
            t = len(frames) * FRAME / RATE
            if gstate == "ask":
                g = self.gate()
                if g == "none" or (g is None and t > tail0 + self.GATE_UNSURE):
                    gstate = "off"
                elif g is not None:
                    gstate, started, quiet, cue_at, asked, job = "held", None, 0.0, None, set(), None
            if gstate == "held":
                if (t >= tail0 and self.gate() == "go") or t > tail0 + self.GATE_MAX:
                    gstate, held = "off", round(t, 2)
                    if self.cue:
                        try:
                            self.cue()
                        except Exception as e:
                            log("chime:", repr(e))
                    mute_to = t + self.CUE_MUTE
                    tail = whole = mute_to
                    onset = mute_to + onset0
                    self.vad.reset()
                    log(f"over music: it is down {t:.2f} s into the Dot's sound — chime, and the request is what comes now")
                else:
                    continue
            if cue_at is not None and t >= cue_at:
                if started is None:
                    try:
                        self.cue()
                    except Exception as e:
                        log("chime:", repr(e))
                    mute_to = t + self.CUE_MUTE
                    onset += self.CUE_MUTE
                cue_at = None
            elif t <= mute_to:
                f = frames[-1] = np.zeros_like(f)
            p = self.vad.prob(f)
            if self.on_level:
                self.on_level(self.voice_level(f, p))
            if (p >= 0.5 or (started is not None and p >= self.STILL_SPEECH)) and t > tail:
                if started is None:
                    started = max(0.0, t - FRAME / RATE - self.PRE)
                quiet = 0.0
                asked = set()
                pause += 1                          # (a check still running for the pause before: its answer is dropped)
            elif started is not None:
                quiet += FRAME / RATE
            if started is None and t > onset:
                if self.on_level:
                    self.on_level(0.0)
                return None, {"onset": None, "took": time.time() - t0}
            finished = False
            spoke = (t - quiet - started) if started is not None else 0.0
            if started is not None and self.turn is not None and spoke < self.FILLER:
                finished = quiet >= self.FILLER_WAIT               # (a filler: no Smart Turn)
                if finished:
                    said.append(f"{spoke:.1f}s of speech: a filler rule, {self.FILLER_WAIT}s")
            elif started is not None and self.turn is not None:
                # the check runs on its own thread while the mic keeps being read: listening never waits on it, and
                # its answer counts only if you're still in the same pause when it comes
                if job is not None and job[0].done():
                    fut, jp, at = job; job = None
                    try:
                        sure, took = fut.result()
                        if jp == pause:
                            said.append(f"{at:.2f}s→{sure:.2f}")
                            finished = sure >= (self.BRIEF_SURE if spoke < self.BRIEF else self.DONE)
                        if took > 0.6:
                            log(f"end of turn: the model took {took:.2f} s")
                    except Exception as e:
                        log("end of turn: Smart Turn failed — back to the silence rule:", repr(e))
                        self.turn = None
                due = [c for c in self.CHECKS if quiet >= c - 1e-6 and c not in asked]
                if due and job is None and self.turn is not None:
                    asked.update(due)
                    job = (self._pool().submit(self.turn.done, np.concatenate(frames)[int(started * RATE):]), pause, quiet)
                finished = finished or quiet >= (self.BRIEF_WAIT if spoke < self.BRIEF else self.PATIENT)
            if started is not None and self.turn is None and not finished:
                finished = quiet >= self.END_QUIET
            if started is not None and (finished or t > self.MAX):
                if said:
                    log(f"end of turn after {quiet:.2f} s of pause (Smart Turn: {' · '.join(said)})")
                if self.on_level:
                    self.on_level(0.0)
                a = np.concatenate(frames)[int((started if whole is None else min(whole, started)) * RATE):]
                return a, {"onset": round(started, 2), "spoke": round(t - quiet - started, 2), "took": round(time.time() - t0, 2),
                           **({"held": held} if held else {})}
