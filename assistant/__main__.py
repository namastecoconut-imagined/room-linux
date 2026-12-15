"""Room's voice assistant — its own program (the room-assistant service), separate from the panel.

  "Alexa" (or a tap on the panel) → music down → your request, recorded until you've finished → Sarvam's words →
  Claude (with the home's current state) → Room carries out the actions → Room's own voice (Piper, made here) speaks
  the answer → music back up.
  If the answer is a question, it listens again for a few seconds without the wake word.

Everything it does is logged ([assistant] lines: journalctl --user -u room-assistant). Settings in config.json:
"anthropicKey", "sarvamKey" (Sarvam turns speech into words) and, optionally, "assistant": {"wakeThreshold": 0.5,
"micLevel": 0.65, "bargeIn": true, "bargeThreshold": 0.6}. The voice itself is in ~/.local/share/room/voices (tts.py).
"""
import json
import os
import re
import threading
import time

import numpy as np

from .brain import Brain, Computer
from .duck import Duck
from .link import Link
from .listen import TREBLE, VAD, Listener, Mic, NoAnswer, Wake, log, sarvam, warm
from .tts import Voice

WAKE_WORDS = re.compile(r"^\s*(?:(?:hey|ok|okay)\s+)?(?:alexa|alexis|alexia|alex|lexa)\b[\s,.!?]*", re.I)
LOCAL = ("look_up", "remember", "forget", "computer")       # done here; everything else is done by Room


def chime(rate=24000, up=True):
    t = np.arange(int(rate * 0.22)) / rate
    f = (660, 990) if up else (660, 440)
    x = np.where(t < 0.09, np.sin(2 * np.pi * f[0] * t), np.sin(2 * np.pi * f[1] * t))
    return (x * np.exp(-t * 9) * 0.25).astype(np.float32), rate


class Assistant:
    def __init__(self, cfg: dict):
        a = cfg.get("assistant") or {}
        self.cfg = cfg
        self.sarvam_key = cfg.get("sarvamKey") or (cfg.get("voiceSettings") or {}).get("sarvamKey")
        self.treble = float(a.get("treble", TREBLE))       # (listen.treble: the enclosure muffles the mics)
        key = (cfg.get("anthropicKey") or "").strip()
        self.brain = Brain(key, cfg.get("anthropicModel"), room="living room") if key else None
        self.computer = Computer(cfg.get("computer"))
        self.link = Link(on_command=self.command)
        self.mic_level, self.mic_echo = float(a.get("micLevel", 0.65)), a.get("echoCancel", True) is not False
        self.surface_mic = None            # started by _surface() when it's needed (run())
        self.ears = Listener(None, Wake(a.get("wakeThreshold")), VAD())
        # the Echo Dot as the ear when it's reachable, the Surface mic otherwise (assistant.dot in config.json)
        self.on_dot = False
        self.dot = None
        self.dot_wake_sent = False
        self.dot_chime = "surface"
        self.dot_voice = None
        self._dot_spoke = False            # this turn's answer went to the Dot's speaker (its request is over then)
        dot = a.get("dot")
        if dot and dot.get("host"):
            try:
                from .dotmic import DotMic
                self.dot = DotMic(dot["host"], dot.get("port", 16700), keep=dot.get("keep"))
                # the Dot's own setting "Wake word in the request" is on ("dot": {"wakeInRequest": false} if it isn't)
                self.dot_wake_sent = dot.get("wakeInRequest", True) is not False
                # Who chimes at "Alexa" ("dot": {"chime": "dot"} or "surface", the default).
                # "surface": Room's chime on the Surface's speakers. The Dot's mics hear it, so where it lands in what
                #   the Dot sends is silenced (after its 0.8 s of silence and, when it sends the wake word too, the
                #   ~0.7 s of that; the chime is 0.22 s, plus the speaker's delay and the room) and nothing in the
                #   first 2 s counts as the request. That is right for someone who waits for the chime. Said in one
                #   breath — "Alexa, turn on the lights" — the first word is in the silenced part: "On the lights at
                #   maximum brightness", "Weather like"; a short one ("pause") is gone whole (15 Dec, from the log).
                # "dot": the Dot plays its own wake sound (its settings: Wake sound on, Wake sound removal on) — it
                #   takes its own speaker out of what its mics hear. Room plays nothing and silences nothing.
                # "pause": Room's chime on the Surface, only for someone who waits for it. Nothing said in the third
                #   of a second after "Alexa" and it plays (Listener.cue; what the mic hears of it is silenced); said
                #   in one breath, no chime, nothing silenced. (15 Dec: the Dot's own wake sound, tried first, came
                #   through its mics at full strength and nothing said after it did.)
                self.dot_chime = str(dot.get("chime", "surface")).lower()
                if self.dot_chime not in ("dot", "pause"):
                    self.dot_chime = "surface"
                    self.dot.blank = (1.3, 2.0) if self.dot_wake_sent else (0.7, 1.4)
                self.dot.on_wake = self._dot_wake
                log("dot: the chime is " + {"dot": "the Dot's own", "pause": "Room's, when you wait for it",
                                            "surface": "Room's, at every \"Alexa\""}[self.dot_chime])
                # Room's answers on the Dot's own speaker ("dot": {"speak": true}): the Dot takes its own speaker out
                # of what its mics hear, and stops it by itself at "Alexa". The Surface's speakers when it can't.
                if dot.get("speak"):
                    from .dotmic import DotVoice
                    self.dot_voice = DotVoice(self.dot)
                    log("dot: Room's answers are spoken on the Dot (the Surface's speakers if it can't)")
                log(f"dot: {dot['host']}:{dot.get('port', 16700)} — the ear when reachable, Surface mic otherwise")
            except Exception as e:
                log("dot: couldn't set up —", repr(e))
        # after a question, how long it waits for your answer before giving up ("assistant": {"followWait": 4}); it
        # was 6 s after every answer, question or not, and the open mic took stray talk as requests (5 Dec)
        self.follow_wait = float(a.get("followWait", 4.0))
        if a.get("endQuiet"):
            self.ears.END_QUIET = float(a["endQuiet"])
        if a.get("smartTurn", True) is not False:          # (turn.py; false: the 1.4 s silence rule, as before)
            try:
                from .turn import Turn
                self.ears.turn = Turn()
                log("end of turn: Smart Turn v3.2")
            except Exception as e:
                log("end of turn: Smart Turn couldn't load — the silence rule instead:", repr(e))
        self.talking = False
        self.voice = Voice()
        self.voice.route = self.voice_out
        # the echo canceller pauses while Room speaks unless "echoWhileSpeaking" (default on): with it working, Room's own
        # voice is taken out of the mic and "Alexa" over an answer stands out. (It was paused because its Python work
        # competed with the voice and made it break up — back when the Dolby filter was eating half a core.)
        self.echo_speaking = a.get("echoWhileSpeaking", True) is not False
        self.floor_set = a.get("voiceFloor")
        self.duck = Duck(self.floor())
        self.ears.on_level = lambda v: self.link.send({"t": "level", "v": round(v, 3)})
        self.cancelled = False
        # talking over Room: "Alexa" while it speaks stops it and listens to you ("bargeIn": false turns it off).
        # Room's own voice doesn't wake the model — the earlier voice (Kokoro) saying ten typical answers scored
        # 0.00–0.01, and "Alexa, turn off the lights" itself only 0.02 — and the echo canceller takes it back out.
        self.barge = a.get("bargeIn", True) is not False
        self.barge_threshold = float(a.get("bargeThreshold", 0.6))
        if not self.sarvam_key:
            log("no sarvamKey in config.json — it can't understand speech")
        if not self.brain:
            log("no anthropicKey in config.json — it can't answer")

    def voice_out(self, text: str):
        """Where this answer is spoken: the Dot's speaker — or None, the Surface's. On the Surface when the Dot isn't
        the ear or its speaker failed, and when the answer asks something: once the Dot plays an answer its request
        is over and its mic is off, and Room is about to listen for yours (this firmware can't be told to listen
        again without "Alexa")."""
        v = self.dot_voice
        if v is None or not self.on_dot or not v.ok or "?" in (text or ""):
            return None
        self._dot_spoke = True
        return v

    def _cue(self):
        """The chime for someone who said "Alexa" and waited (Listener.cue)."""
        if not self.voice.busy:
            self.voice.player.begin(); self.voice.player.feed(*chime()); self.voice.player.end()

    def _dot_wake(self):
        """The instant the Dot hears "Alexa" (from the Dot's link, before the conversation is set up): the music
        starts going down now, not a step later, and in the "surface" way of chiming the chime plays."""
        try:
            if not self.talking:
                self.duck.floor = self.floor()
                self._early = True
            self.duck.down()
        except Exception as e:
            log("music down:", repr(e))
        if self.dot_chime == "surface":
            self._dot_ding()

    def _dot_ding(self):
        """The chime, the instant the Dot hears "Alexa" (called from the Dot's link, before anything else is set up:
        played from turn() it came about a second late). Not over Room's own voice."""
        if not self.talking and not self.voice.busy:
            try:
                self.voice.player.begin(); self.voice.player.feed(*chime()); self.voice.player.end()
                self.dot.chimed()
            except Exception as e:
                log("chime:", repr(e))

    def keyterms(self) -> list:
        """Words Sarvam should expect: "Alexa", each room and lamp by its name in config.json (and its name in the Alexa
        app), and any the config adds ("assistant": {"keyterms": [...]}). Read each time, so a new lamp counts at once."""
        try:
            cfg = json.load(open(os.path.expanduser("~/.config/room/config.json")))
        except Exception:
            cfg = self.cfg
        out = ["Alexa"]
        for r in cfg.get("rooms") or []:
            out.append(r.get("name") or "")
            for d in r.get("devices") or []:
                out += [d.get("name") or "", d.get("alexa") or ""]
        out += list((cfg.get("assistant") or {}).get("keyterms") or [])
        seen, terms = set(), []
        for t in out:
            t = str(t).strip()
            if t and t.casefold() not in seen:
                seen.add(t.casefold()); terms.append(t)
        return terms[:50]

    def floor(self) -> float:
        """How loud the speaker is while Room talks (wpctl's scale, the panel's volume %): Settings → More settings →
        Sound → Assistant's voice ("assistantVolume", 10–100 %), read at every conversation. Before it's set there:
        config.json's "voiceFloor" if any, else as loud as Room lets the chip go — the crackle cap, "speakerHeadroomDb"
        (4 dB unless changed). The chip's own cap (room/output.py) keeps even 100 % from crackling."""
        try:
            s = json.load(open(os.path.expanduser("~/.config/room/settings.json")))
        except (OSError, ValueError):
            s = {}
        try:
            if s.get("assistantVolume") is not None:
                return round(max(0.10, min(1.0, float(s["assistantVolume"]) / 100)), 2)
        except (TypeError, ValueError):
            pass
        if self.floor_set is not None:
            return float(self.floor_set)
        db = abs(float(s.get("speakerHeadroomDb", self.cfg.get("speakerHeadroomDb", 4)) or 0))
        return round((10 ** (-db / 20)) ** (1 / 3), 2)

    # ---------------------------------------------------------------- what Room asks
    def command(self, m: dict):
        if m.get("t") == "listen":
            # "reminder": Room's + Add a reminder — what you say next is the reminder
            self.about = (m.get("about") or "", time.time())
            self.ears.tap.set()
        elif m.get("t") == "cancel":
            self.cancelled = True
            self.ears.abort.set()
            self.voice.stop()

    def state(self, **kw):
        self.link.send(dict({"t": "state"}, **kw))

    # ---------------------------------------------------------------- the loop
    AWAY = 30.0        # the Dot unreachable this long: the Surface's own mic takes over until it's back

    def surface_needed(self, dot_up: bool) -> bool:
        """Should the Surface's own mic (with its echo cancelling and wake word) be running? Always without a Dot.
        With one: only if Settings → More settings → Sound → "Listen on the Surface too" is on, or the Dot has been
        away for AWAY seconds. That mic, its echo canceller and its wake word were all running beside the Dot for
        nothing (13 Dec)."""
        if self.dot is None:
            return True
        now = time.time()
        if now - getattr(self, "_set_at", 0) > 2:
            self._set_at = now
            try:
                s = json.load(open(os.path.expanduser("~/.config/room/settings.json")))
            except (OSError, ValueError):
                s = {}
            self._too = s.get("assistantSurfaceMic") is not False
        if self._too or dot_up:
            return self._too
        return now - (self.dot.down_since or now) >= self.AWAY

    def _surface(self, on: bool, why=""):
        if on and self.surface_mic is None:
            log("the Surface's mic: on" + (f" — {why}" if why else ""))
            self.surface_mic = Mic(self.mic_level, echo=self.mic_echo)
            self.surface_mic.hold = lambda: self.voice.busy and not self.echo_speaking
            self.surface_mic.start()
        elif not on and self.surface_mic is not None:
            log("the Surface's mic: off" + (f" — {why}" if why else ""))
            self.surface_mic.stop()
            self.surface_mic = None

    def run(self):
        self.link.start()
        if self.dot:
            self.dot.on_connect = self.ears.leave.set      # stop waiting on the Surface mic: the Dot is the ear again
            self.dot.start()
            self.dot.connected.wait(timeout=8.0)     # let the Dot's link come up before the first wake
        log("ready — say \"Alexa\"")
        while True:
            dot_up = self.dot is not None and self.dot.connected.is_set()
            need = self.surface_needed(dot_up)
            self._surface(need, "" if self.dot is None else
                          ("the Dot is the ear" if not need else
                           "set to listen on the Surface too" if self._too else f"the Dot has been away {self.AWAY:.0f} s"))
            if dot_up:
                self.ears.mic, self.on_dot = self.dot, True      # record() reads the Dot's frames
                score = self.dot.wait_wake(timeout=3.0)
                if score is None or score == -2.0:               # nothing yet, or the Dot dropped: look again
                    if getattr(self, "_early", False) and not self.dot._wake.is_set():
                        self._early = False                      # lowered for a request that never came: back up
                        self.duck.up()
                    continue
                self._dot_woke = True                            # a request the Dot itself began (turn())
            elif self.surface_mic is not None:
                self.ears.mic, self.on_dot = self.surface_mic, False
                score = self.ears.wait_wake()
                if score == -3.0:                                # the Dot is back
                    continue
            else:
                time.sleep(0.5)                                  # the Dot just dropped: give it AWAY seconds
                continue
            log((f"Alexa ({score:.2f})" if score >= 0 else "tap — listening") + (" · Dot" if self.on_dot else ""))
            try:
                self.conversation()
            except Exception as e:
                log("turn failed:", repr(e))
                self.voice.stop()
                self.state(state="idle", stage="idle")
                self.duck.up()
                self.talking = False

    def conversation(self):
        follow, turns = False, 0
        self.cancelled = False
        self.talking = True
        self._early = False
        self.duck.floor = self.floor()
        self.duck.down()
        while True:
            more = self.turn(follow)
            turns += 1
            if more == "barge" and not self.cancelled and turns < 8:
                follow = False                   # you said "Alexa" over Room: a new request, with the chime
                continue
            if not more or more == "barge" or self.cancelled or turns >= 4:
                break
            follow = True
        self.duck.up()
        self.talking = False
        if self.on_dot and self.dot is not None and not self._dot_spoke:
            # the Dot streamed through the turn (incl. follow-ups); let it idle now. (Not when it spoke the answer:
            # the end of what it played ended its request already.)
            self.dot.pipeline_done()

    def turn(self, follow: bool) -> bool:
        """One request and its answer. True if it should listen again (it asked a question)."""
        about, at = getattr(self, "about", ("", 0.0))
        about = about if not follow and time.time() - at < 10 else ""
        self.about = ("", 0.0)
        warm()
        if self.brain:
            self.brain.warm()
        self.state(state="listening", stage="follow" if follow else "wake", heard="", reply="", line="", card="")
        fresh_dot = self.on_dot and self.dot is not None and not follow and getattr(self, "_dot_woke", False)
        self._dot_woke = False
        self._dot_spoke = False
        self.ears.cue = self.ears.gate = None
        if fresh_dot:
            # A request the Dot began: its sound goes to Sarvam whole and untouched (from 0.5 s: the Dot puts 0.8 s
            # of silence first). Room's chime has already played, at the wake itself (_dot_ding), so it falls in
            # the first moments of the stream: with the Dot's "Wake word in the request" on that is the silence,
            # "Alexa", then the chime, and nothing in the first 2 s starts or ends a request (without it, 1.2 s) —
            # or "Alexa", a breath, then the request ended on the breath, and the chime counted as speech (14 Dec).
            if self.dot_chime != "surface":
                # only the wake word itself is passed over: the Dot's log has it sent from 0.59–0.82 s before its
                # end, after 0.8 s of silence, so it ends 1.4–1.6 s in. What you say straight after it is the request
                self.ears.tail = 1.7 if self.dot_wake_sent else 0.9
                self.ears.cue = self._cue if self.dot_chime == "pause" else None
                # over music: wait for it to be down, chime, and take what is said after the chime (Listener.gate)
                self.ears.gate = self.duck.quiet if self.dot_chime == "pause" else None
            else:
                self.ears.tail = 2.0 if self.dot_wake_sent else 1.2
            self.ears.whole_from = 0.5
        else:
            self.ears.tail, self.ears.whole_from = Listener.TAIL, None
            if not follow:
                self.voice.player.begin(); self.voice.player.feed(*chime()); self.voice.player.end()
                if self.on_dot:
                    self.ears.tail = 0.6          # ("Alexa" over Room's voice: the Dot hears this chime too)
        t0 = time.time()
        onset = self.follow_wait if follow else Listener.ONSET
        audio, info = self.ears.record(onset=onset, fresh=follow)
        if self.on_dot and self.dot is not None and not follow:
            self.dot.save(audio)
        if self.cancelled:
            self.state(state="idle", stage="idle"); return False
        if audio is None:
            if not self.cancelled:
                log(("follow-up: " if follow else "") + f"nothing heard in {onset:.0f} s — back to idle")
            self.state(state="idle", stage="idle" if follow else "miss")
            return False
        self.state(state="thinking", stage="think")
        # the +30 dB treble boost compensates for the Surface's enclosure-muffled mics; the Dot's mics are clean and
        # full-range, so the same boost over-drives the highs and Sarvam mishears ("how's the weather" → "uplighter")
        treble = 0.0 if self.on_dot else self.treble
        # the list of names to expect (rooms, lamps) was for the Surface's muffled mic. On the Dot it turned requests
        # Sarvam couldn't make out into lamp commands: "play Blue by Fred again", said from across the room, came
        # back as "Living room uplighter" with the list and "Play Blue Boy again" without it (13 Dec, replayed)
        terms = None if self.on_dot else self.keyterms()
        try:
            text = sarvam(audio, self.sarvam_key, terms, treble) if self.sarvam_key else ""
        except Exception as e:
            log("words:", repr(e))
            # said as it is: the internet is one thing, Sarvam not answering (or turning the request down) another
            self.answer("Sorry, the speech service didn't answer. Try again." if isinstance(e, (NoAnswer, RuntimeError))
                        else "Sorry, I can't reach the internet right now.")
            return False
        text = WAKE_WORDS.sub("", text).strip()
        if about == "reminder" and text and not re.search(r"\bremind", text, re.I):
            text = "Remind me to " + text[0].lower() + text[1:]      # "water the plants at six" → a reminder
        if about == "shopping" and text and not re.search(r"\b(list|add|need|got)\b", text, re.I):
            text = "Add " + text[0].lower() + text[1:] + " to the shopping list"      # "milk and eggs" → on the list
        heard_at = time.time()
        log(f"heard {text!r} · {info.get('spoke', 0):.1f} s of speech · words {heard_at - t0 - info.get('took', 0):.2f} s after you stopped")
        if not text:
            log(("follow-up: " if follow else "") + "Sarvam found no words in it — back to idle")
            self.state(state="idle", stage="idle" if follow else "miss")
            return False
        self.state(state="thinking", stage="think", heard=text)
        if not self.brain:
            self.answer("I can hear you, but I'm not connected to my brain yet."); return False
        snap = self.link.request({"t": "snapshot"}, 3) or {}

        early = {"said": ""}
        # the words go on the screen when Room starts saying them, not before (you'd read them first, then wait):
        # until the voice starts, the screen stays "thinking"
        show = {"started": False, "final": None, "lock": threading.Lock()}

        def started(first=None):
            with show["lock"]:
                show["started"] = True
                self.state(**(show["final"] or first))

        def on_say(sentence):
            if sentence and not self.cancelled:
                early["said"] = sentence
                self.voice.say(sentence, started=lambda: started(dict(state="speaking", stage="done", heard=text, reply=sentence)))
        got = threading.Event()
        res = {}
        self.brain.interpret(text, snap, follow, self.computer.ok, on_say, lambda out: (res.update(out=out), got.set()))
        got.wait(20)
        out = res.get("out")
        log(f"Claude: {time.time() - heard_at:.2f} s")
        if self.cancelled:
            return False
        if not out:
            self.answer("Sorry, I couldn't reach my brain just now — try again in a moment."); return False
        if follow and out.get("for_me") is False:
            log(f"follow-up: {text!r} — Claude decided it wasn't for Room · back to idle")
            self.voice.stop(); self.state(state="idle", stage="idle"); return False

        actions = out.get("actions") or []
        here = [a for a in actions if a.get("kind") not in LOCAL]
        summary = []
        if here:
            if any(a.get("kind") == "volume" for a in here):
                self.duck.up()          # music back first, so the new volume isn't undone when the duck lifts
                self.duck.settle()      # …and really back, before Room sets the new one (duck.settle)
            s = self.link.request({"t": "run", "actions": here}, 15)
            if any(a.get("kind") in ("play", "music") for a in here):
                for after in (0.4, 1.0, 2.0, 3.5, 6.0):        # the new song's stream appears a moment later
                    threading.Timer(after, lambda: self.talking and self.duck.cover()).start()
            summary.append(s if s is not None else "couldn't reach the panel")
        looked = None
        for a in actions:
            k = a.get("kind")
            if k == "remember" and a.get("label"):
                self.brain.memory.add(a["label"]); summary.append("noted")
            elif k == "forget" and a.get("label"):
                summary.append("forgotten" if self.brain.memory.forget(a["label"]) else "nothing to forget")
            elif k == "look_up" and a.get("question"):
                ev, box = threading.Event(), {}
                self.brain.look_up(a["question"], lambda x: (box.update(a=x), ev.set()))
                ev.wait(25)
                looked = box.get("a") or "Sorry, I couldn't look that up just now."
            elif k == "computer":
                ev, box = threading.Event(), {}
                self.computer.send(a.get("command", ""), lambda why: (box.update(w=why), ev.set()))
                ev.wait(8)
                summary.append(f"couldn't reach the computer — {box.get('w')}" if box.get("w") else f"computer {a.get('command')}")
        did = " · ".join(x for x in summary if x)
        failed = "couldn't" in did
        line = looked or ((out.get("reply") or "") if out.get("reply") and not failed else did)
        spoken = looked or ((out.get("say") or "") if out.get("say") and not failed else did)
        self.brain.remember(text, spoken, did=did)
        card = out.get("card") if out.get("card") not in (None, "none") else ""
        final = dict(state="speaking" if spoken else "idle", stage="done", heard=text, reply=spoken or line,
                     line=line.lower() if line else "", card=card)
        if spoken and spoken.strip() != early["said"].strip():
            if self.speak_wait():                               # let the first line finish (or you cut in)
                return "barge"
            with show["lock"]:
                show["started"], show["final"] = False, final
            self.voice.say(spoken, started=lambda: started())
        else:
            with show["lock"]:
                if show["started"] or not early["said"]:
                    self.state(**final)                         # already speaking (or nothing to say): show it now
                else:
                    show["final"] = final                       # shown the moment the voice starts
        time.sleep(0.2)
        if self.speak_wait():
            return "barge"
        with show["lock"]:                                      # the voice never started (it failed): show the words anyway
            if not show["started"] and show["final"]:
                show["started"] = True
                self.state(**show["final"])
        # Listen again only when Room asked something, or Claude says more is coming (follow_up). It used to listen
        # after every answer: 6 s of open mic after "lights off" or "pause", and whatever was said in the room — to
        # someone else, the TV, a "yes" — came through as a request (5 Dec: a stray "Yes." became a computer shutdown).
        # A question anywhere in the answer counts: the character adds a quip after its question ("What time? I'm not
        # a mind reader."), so it can't need the answer to END in "?" (18 Nov).
        asked = "?" in spoken
        again = bool(spoken) and not self.cancelled and (asked or out.get("follow_up") is True)
        if again and self._dot_spoke:
            again = False            # the Dot spoke (part of) it: its mic is off until the next "Alexa"
            log("follow-up: not possible, the answer was spoken on the Dot")
        log(f"follow-up: {'listening again' if again else 'not listening again'} "
            f"(asked a question: {'yes' if asked else 'no'} · Claude's follow_up: {out.get('follow_up')})")
        if not again:
            self.state(state="idle", stage="done", heard=text, reply=spoken or line, line=line.lower() if line else "", card=card)
        return again

    def speak_wait(self) -> bool:
        """Wait while Room speaks. With barge-in on, "Alexa" stops it: True if you cut in."""
        if not self.barge:
            while self.voice.busy and not self.cancelled:
                time.sleep(0.05)
            return False
        import queue
        # (with the Dot as the ear this listens in the Dot's sound, which keeps coming while Room talks)
        w = self.ears.wake
        w.reset()
        if self.on_dot:
            self.dot._wake.clear()
        while self.voice.busy and not self.cancelled:
            if self.on_dot and self.dot._wake.is_set():
                # the Dot itself heard "Alexa" and began a new request (over an answer it was playing, it has cut
                # that too): what comes now is that request, as after any "Alexa" to the Dot
                self.dot._wake.clear()
                log("Alexa over Room's voice (the Dot heard it) — stopping it, listening")
                self.voice.stop()
                w.reset(); self.ears.last_wake = time.time()
                self._dot_woke = True
                return True
            try:
                f = self.ears.mic.q.get(timeout=0.1)
            except queue.Empty:
                continue
            sc = w.score(f)
            if sc >= self.barge_threshold:
                log(f"Alexa over Room's voice ({sc:.2f}{' · Dot' if self.on_dot else ''}) — stopping it, listening")
                self.voice.stop()
                w.reset(); self.ears.last_wake = time.time()
                return True
        return False

    def answer(self, words: str):
        """Something went wrong (no internet, no brain): said, and shown in the error colours (stage "error")."""
        self.state(state="speaking", stage="error", reply=words)
        self.voice.say(words)
        time.sleep(0.2)
        while self.voice.busy:
            time.sleep(0.05)
        self.state(state="idle", stage="error", reply=words)


def main():
    cfg = json.load(open(os.path.expanduser("~/.config/room/config.json")))
    if (cfg.get("assistant") or {}).get("enabled") is False:
        log("turned off in config.json (assistant.enabled) — not starting"); time.sleep(3600); return
    Assistant(cfg).run()


if __name__ == "__main__":
    main()
