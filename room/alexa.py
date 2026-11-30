"""Lights and plugs that only Alexa can reach (the living room's: a Qubo bulb, a ZunPulse bulb, two Amazon plugs).

Room talks to Alexa the way the Alexa app does (the AlexaPy library): one question for every lamp's state, one
request to change a lamp. It goes over the internet, so it's a second slower than the bedroom's WiZ bulbs, and it
needs the sign-in kept in Room's own folder on this machine (never in the repo):

  .storage/alexa_media.<account>.cookies   the session, written by the library
  alexa.json                               which account, its id, and the long-lived part of the sign-in

This file has no Qt in it, so it can be tried on its own:   python alexa.py   (see the end)
"""
import asyncio
import colorsys
import json
import logging
import os
import sys
import time
from pathlib import Path

READ_EVERY = 60          # s between reads of every lamp
AFTER_SET = (2, 6)       # s after a change: read again (the lamp's own answer, not just what was asked)
BACK_OFF_MAX = 600       # s: a failed read waits twice as long each time, up to this
START_AFTER = 10         # s after Room starts: the first try (Room's own start-up keeps the machine busy until then)
RETRY = (15, 30, 60, 120, 300, 600)   # s: after a sign-in that didn't go through, the tries after it


def _log(*a):
    """To Room's log (journalctl): what happened with Alexa, in a line. Never a token or an account."""
    print("[alexa]", *a, file=sys.stderr, flush=True)
STALE = 200              # s without a good read: the lamps count as not reachable
K_MIN, K_MAX = 2200, 6500
LEAN = False             # a change to a lamp that's on, sent without 'turn on' in front (_send_lean). Off until it's
                         # been tried on the real lamps (python alexa.py --lean); Room sends the library's way.


class Thing:
    """One lamp or plug, shaped like a WiZ bulb (wiz.Bulb) so the rooms treat both alike."""
    __slots__ = ("id", "name", "kind", "on", "dimming", "temp", "rgb", "seen", "pending_until", "mode", "key", "raw", "echo", "before", "set_at")

    def __init__(self, id_, name, kind):
        self.id, self.name, self.kind = id_, name, kind       # kind: "light" | "plug"
        self.on, self.dimming, self.temp, self.rgb = False, 100, None, None
        self.seen = 0.0
        self.pending_until = 0.0     # a moment after Room changes it, reads don't put the old state back
        self.mode = None             # "white" | "colour": what Room last set (some bulbs report both at once)
        self.raw = None              # its colour exactly as it last reported it (for looking into a bulb's own scale)
        self.key = None              # its id in Room (alexalights.key_of), once Room has given it one
        # a colour Room set stays the screen's own colour (.rgb) for as long as the lamp keeps reporting what it
        # reported once the change had landed (.echo) — whatever numbers and scale that is. A different report later
        # means it was changed elsewhere (voice, the app), and then the lamp's own colour is shown.
        self.echo, self.before, self.set_at = None, None, 0.0

    @property
    def mac(self):                   # (the rooms key lamps by this)
        return self.key or self.id

    @property
    def reachable(self):
        return time.time() - self.seen < STALE


def _login_class():
    from alexapy import AlexaLogin

    class Login(AlexaLogin):
        """An account signed in to by phone number: Amazon's answer about the account has its email and its id but
        no phone number, so the library can never match it and throws a good sign-in away. The first time, the
        account's id is taken as it is (and kept in alexa.json); after that the id has to be the same one."""

        def _matches_customer(self, customer):
            if super()._matches_customer(customer):
                return True
            cid = customer.get("id")
            return ("@" not in self.email and not self.customer_id and isinstance(cid, str) and bool(cid.strip())
                    and not self._customer_phones(customer))

    return Login


class AlexaLink:
    def __init__(self, folder, names, site="amazon.in"):
        self.folder = Path(folder)
        self.names = list(names)                     # the names in the Alexa app, in the room's order
        self.site = site
        self.things: dict[str, Thing] = {}           # by id
        self.by_name: dict[str, Thing] = {}
        self.missing: list[str] = []                 # names Alexa doesn't have
        self.login = None
        self.rows = []
        self.problem = ""                            # why it isn't working, in words for the screen
        self.on_change = lambda: None
        self.kept = False
        self._wait = READ_EVERY
        self._soon: list[float] = []
        self._odd: set = set()
        for n in ("alexapy", "aiohttp.server", "authcaptureproxy"):
            logging.getLogger(n).setLevel(logging.CRITICAL)

    # ---------------------------------------------------------------- the sign-in
    def _keep(self, name):
        return str(self.folder / name)

    def _saved(self) -> dict:
        try:
            return json.loads((self.folder / "alexa.json").read_text())
        except Exception:
            return {}

    def _save(self):
        lg = self.login
        if not lg:
            return
        d = {"account": lg.email, "id": lg.customer_id,
             "oauth": {k: getattr(lg, k, None) for k in ("access_token", "refresh_token", "mac_dms", "expires_in")}}
        if d == getattr(self, "_last_saved", None):
            return
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        p = self.folder / "alexa.json"
        tmp = p.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(d, f)
        os.replace(tmp, p)
        self._last_saved = d

    def account(self) -> str:
        """Whose sign-in is kept here ('' if none)."""
        a = self._saved().get("account")
        if a:
            return a
        st = self.folder / ".storage"
        try:
            os.chmod(st, 0o700)                      # (the first connection test locked this folder by mistake)
        except OSError:
            pass
        for f in sorted(st.glob("alexa_media.*.cookies")) if st.is_dir() else []:
            return f.name[len("alexa_media."):-len(".cookies")]
        return ""

    def _new_login(self, account):
        # (the library keeps the session in .storage but doesn't make that folder: without it, nothing is kept)
        (self.folder / ".storage").mkdir(mode=0o700, parents=True, exist_ok=True)
        s = self._saved()
        lg = _login_class()(url=self.site, email=account, password="", outputpath=self._keep,
                            oauth=s.get("oauth") if s.get("account") == account else None)
        if s.get("account") == account and s.get("id"):
            lg.customer_id = s["id"]
        return lg

    async def open(self) -> bool:
        """Use the sign-in kept here. False (and .problem) if there isn't one that works: Room never signs in by
        itself — that takes a person (sign_in)."""
        account = self.account()
        if not account:
            self.problem = "Not signed in to Alexa"
            return False
        lg = self._new_login(account)
        ok, t0, err = False, time.time(), ""
        try:                                         # the kept session, or a new one from its long-lived part
            await lg.load_cookie()
            ok = await lg.test_loggedin()
            if ok:
                await lg.finalize_login()
        except Exception as e:
            err = type(e).__name__
        if not ok:
            # the library only says no. Which step, and how long each took, goes to the log; the screen says it's
            # being tried again (it only says the sign-in has run out when Amazon itself turns the renewal down)
            _log(f"sign-in didn't go through after {time.time() - t0:.1f} s" + (f" ({err})" if err else ""))
            refused = await self._why(lg)
            await lg.close()
            self.problem = "The Alexa sign-in has run out" if refused else "Couldn't sign in to Alexa · trying again"
            return False
        _log(f"signed in ({time.time() - t0:.1f} s)")
        self.login, self.problem = lg, ""
        self._save()
        return True

    async def _why(self, lg) -> bool:
        """After a sign-in that didn't go through: each step by itself, timed, to the log. → True if Amazon itself
        turned the renewal down (the kept sign-in really is no good), False if it's something else (slow, no network)."""
        import aiohttp
        refused = False
        try:
            head = {k: v for k, v in lg._headers.items() if k.lower() not in ("authorization", "cookie", "csrf", "referer")}
            async with aiohttp.ClientSession(headers=head, cookie_jar=aiohttp.CookieJar(),
                                             timeout=aiohttp.ClientTimeout(total=40)) as ses:
                old, lg._session = lg._session, ses
                try:
                    for name, step in (("renew", lg.refresh_access_token), ("exchange", lg.exchange_token_for_cookies),
                                       ("identity", lg._validate_cookie_identity), ("csrf", lg.get_csrf)):
                        t = time.time()
                        try:
                            r = await step()
                            _log(f"  {name}: {'yes' if r else 'NO'} ({time.time() - t:.1f} s)")
                            if not r:
                                refused = name == "renew" and time.time() - t < 8
                                break
                        except Exception as e:
                            _log(f"  {name}: {type(e).__name__} ({time.time() - t:.1f} s)")
                            if not isinstance(e, (OSError, asyncio.TimeoutError)):      # not the network: a fault. Where:
                                import traceback
                                for line in traceback.format_exc(limit=-8).splitlines():
                                    _log("   ", line)
                            break
                finally:
                    lg._session = old
        except Exception as e:
            _log("  couldn't look into it:", type(e).__name__)
        return refused

    async def sign_in(self, account, say=print, listen="127.0.0.1", address="127.0.0.1", port=8765, limit=600) -> bool:
        """A person signs in on Amazon's own page, reached through a small helper on this machine (the password is
        typed there, never here). `address` is how their browser reaches this machine."""
        from alexapy.alexaproxy import AlexaProxy
        lg = self._new_login(account)
        proxy = AlexaProxy(lg, f"http://{address}:{port}/")
        await proxy.start_proxy(host=listen)
        say(str(proxy.access_url()))
        try:
            t0 = time.time()
            while not (lg.authorization_code or lg.access_token):
                if time.time() - t0 > limit:
                    self.problem = "Nobody signed in"
                    return False
                await asyncio.sleep(1)
        finally:
            await proxy.stop_proxy()
        if not await lg.test_loggedin():
            self.problem = "Amazon didn't accept the sign-in"
            await lg.close()
            return False
        await lg.finalize_login()
        self.login, self.problem = lg, ""
        self._save()
        self.kept = any((self.folder / ".storage").glob("alexa_media.*.cookies")) and bool(lg.refresh_token)
        return True

    async def close(self):
        if self.login:
            self._save()
            await self.login.close()
            self.login = None

    # ---------------------------------------------------------------- which lamps
    async def find(self) -> bool:
        """Alexa's list, and the room's lamps in it (by the name in the Alexa app)."""
        from alexapy import AlexaAPI
        rows = await AlexaAPI.get_devices_gql(self.login)
        if rows is None:
            self.problem = "Alexa didn't answer"
            return False
        self.rows = [r for r in rows if isinstance(r, dict)]
        found = {}
        for r in self.rows:
            la = r.get("legacyAppliance") or {}
            eid = la.get("entityId")
            name = (r.get("friendlyName") or la.get("friendlyName") or "").strip()
            types = [str(t).upper() for t in (la.get("applianceTypes") or [])]
            if not eid or not name:
                continue
            kind = "plug" if any(t in ("SMARTPLUG", "SWITCH") for t in types) else "light" if "LIGHT" in types else None
            if not kind:
                continue
            # a bulb linked twice (once by its maker, once through SmartThings): the maker's own, which knows its colour
            second = (la.get("manufacturerName") or "").lower() == "smartthings"
            key = name.casefold()
            if key not in found or (found[key][2] and not second):
                found[key] = (eid, kind, second, name)
        self.missing = []
        for n in self.names:
            hit = found.get(n.strip().casefold())
            if not hit:
                self.missing.append(n)
                continue
            t = self.things.get(hit[0]) or Thing(hit[0], n, hit[1])
            self.things[t.id] = t
            self.by_name[n] = t
        return True

    # ---------------------------------------------------------------- reading
    async def read(self) -> bool:
        from alexapy import AlexaAPI
        if not self.things:
            return True
        st = await AlexaAPI.get_entity_state_gql(self.login, list(self.things), endpoints=self.rows)
        if st is None:
            return False
        now = time.time()
        for eid, props in st.items():
            t = self.things.get(eid)
            if not t or not props:
                continue
            t.seen = now
            if now < t.pending_until:
                continue
            p = {x.get("name"): x for x in props if isinstance(x, dict)}
            v = lambda n: (p.get(n) or {}).get("value")
            if v("powerState") in ("ON", "OFF"):
                t.on = v("powerState") == "ON"
            if t.kind == "plug":
                continue
            if isinstance(v("brightness"), (int, float)):
                t.dimming = int(v("brightness"))
            k, c = v("colorTemperatureInKelvin"), v("color")
            t.raw = c
            hue, sat = self._hs(t, c) if isinstance(c, dict) else (0.0, 0.0)
            col = sat > 0.05
            # white or colour? Whichever the bulb reported later; a bulb that reports both together (the ZunPulse)
            # is taken to be as Room last set it, or coloured if Room hasn't.
            tk = (p.get("colorTemperatureInKelvin") or {}).get("timeOfSample") or ""
            tc = (p.get("color") or {}).get("timeOfSample") or ""
            if col and (tc > tk or (tc == tk and t.mode != "white")):
                cur = (c.get("hue"), c.get("saturation"))
                if t.set_at and t.rgb and t.echo is None and (cur != t.before or now - t.set_at > 30):
                    t.echo = cur                     # (the change has landed: this is how the lamp says that colour)
                if not (t.set_at and t.rgb and (t.echo is None or t.echo == cur)):
                    r, g, b = colorsys.hsv_to_rgb(hue / 360, sat, 1)
                    t.rgb, t.set_at, t.echo = [round(r * 255), round(g * 255), round(b * 255)], 0.0, None
                t.temp = None
            elif isinstance(k, (int, float)) and k > 0:
                t.temp, t.rgb, t.set_at = max(K_MIN, min(K_MAX, int(k))), None, 0.0
        self._save()                                 # (the library renews the sign-in as it goes: keep the new one)
        return True

    def _hs(self, t, c):
        """A lamp's colour as it reports it → hue 0–360, saturation 0–1. Alexa's own scale is that; the ZunPulse bulb
        answered a 'blue' with numbers far outside it (the screen got a colour with a blue of -17850), so anything
        out of range is brought in — and written to the log once, as reported, to see what scale it's really in."""
        try:
            h, s = float(c.get("hue") or 0), float(c.get("saturation") or 0)
        except (TypeError, ValueError):
            return 0.0, 0.0
        if not (0 <= h <= 360 and 0 <= s <= 1):
            if t.id not in self._odd:
                self._odd.add(t.id)
                _log(f"{t.name} reports its colour out of range: hue {c.get('hue')!r}, saturation {c.get('saturation')!r}, brightness {c.get('brightness')!r}")
            if s > 1:
                s = s / 100 if s <= 100 else 1.0
            h, s = h % 360, max(0.0, min(1.0, s))
        return h, s

    # ---------------------------------------------------------------- changing
    def apply(self, id_, on=None, level=None, kelvin=None, rgb=None, hs=None):
        """What a change comes to for this lamp: shown at once (the lamp's own answer follows), and → (power, the
        request's details) to send. None if there's nothing to send. No waiting: safe from any thread.
        hs: the (hue 0–360, saturation 0–1) to send for this colour instead of working it out from rgb — a lamp's
        own calibration (Lights). rgb is still what the screen shows."""
        t = self.things.get(id_)
        if not t:
            return None
        kw, was_on = {}, t.on and t.reachable
        if t.kind == "plug":                          # a plug: on or off, nothing else
            if on is None:
                return None
            power = bool(on)
        else:
            power = True if on is None else bool(on)
            if level is not None:
                kw["brightness"] = max(1, min(100, int(level))); t.dimming = kw["brightness"]; power = True
            if kelvin is not None:
                kw["color_temperature"] = max(K_MIN, min(K_MAX, int(kelvin)))
                t.temp, t.rgb, t.mode, t.set_at, power = kw["color_temperature"], None, "white", 0.0, True
            elif rgb is not None:
                c = [max(0, min(255, int(x))) for x in rgb]
                if hs is not None:
                    kw["color"] = (round(float(hs[0]) % 360, 1), round(max(0.0, min(1.0, float(hs[1]))), 3), 1.0)
                else:
                    h, s = colorsys.rgb_to_hsv(*(x / 255 for x in c))[:2]
                    # the screen's colours are soft mixes; a bulb sent one comes out pale. Sent at full strength in
                    # the same hue (as the WiZ bulbs are)
                    kw["color"] = (round(h * 360, 1), 1.0 if s > 0.35 else round(s, 3), 1.0)
                t.before = (t.raw.get("hue"), t.raw.get("saturation")) if isinstance(t.raw, dict) else None
                t.rgb, t.temp, t.mode, t.echo, t.set_at, power = c, None, "colour", None, time.time(), True
        t.on = power
        t.pending_until = time.time() + 8
        if LEAN and kw and power and was_on:
            kw["lean"] = True                         # (already on: the change alone — see send)
        return power, kw

    async def send(self, id_, power, kw) -> bool:
        from alexapy import AlexaAPI
        t = self.things.get(id_)
        if not t or not self.login:
            return False
        kw = dict(kw)
        ok = False
        if kw.pop("lean", False):
            ok = await self._send_lean(t, kw)
        if not ok:
            ok = bool(await AlexaAPI.set_light_state_gql(self.login, t.id, power, endpoints=self.rows, **kw))
        now = time.time()
        self._soon = sorted(set(self._soon) | {now + s for s in AFTER_SET})
        if not ok:
            t.pending_until = 0                       # it didn't take: the next read says what the lamp is really doing
        return ok

    async def _send_lean(self, t, kw) -> bool:
        """A change to a lamp that's already on, without the library's 'turn on' in front of it. Each step of a
        request is carried out one after another by the lamp's maker (on the ZunPulse bulb a second step added about
        0.4 s), and turning on a lamp that's on is a step for nothing. False if it can't be done this way (the
        library's own way is used then)."""
        try:
            from alexapy import AlexaAPI
            from alexapy.helpers import get_json_value
            from alexapy.smart_home_state import SET_ENDPOINT_FEATURES_MUTATION, endpoint_entity_ids, mutation_acknowledged
            mapping = endpoint_entity_ids(self.rows, {t.id})
            if len(mapping) != 1:
                return False
            eid = next(iter(mapping))
            reqs = []
            for feature, op, key, arg in (("brightness", "setBrightness", "brightness", "brightness"),
                                          ("color", "setColor", "color", "color"),
                                          ("colorTemperature", "setColorTemperature", "colorTemperatureInKelvin", "color_temperature")):
                v = kw.get(arg)
                if v is None:
                    continue
                if arg == "color":
                    v = dict(zip(("hue", "saturation", "brightness"), v))
                reqs.append({"endpointId": eid, "featureName": feature, "featureOperationName": op, "payload": {key: v}})
            if not reqs:
                return False
            async with asyncio.timeout(8):
                r = await AlexaAPI._static_request("post", self.login, "/nexus/v1/graphql", data={
                    "operationName": "setEndpointFeatures", "query": SET_ENDPOINT_FEATURES_MUTATION,
                    "variables": {"setEndpointFeaturesInput": {"featureControlRequests": reqs}}})
                if r is None or isinstance(r, tuple) or not 200 <= r.status < 300:
                    return False
                body, valid = await get_json_value(r, None, dict)
            return bool(valid and mutation_acknowledged(body, reqs))
        except Exception as e:
            if not getattr(self, "_lean_said", False):
                self._lean_said = True
                _log("a change without 'turn on' couldn't be sent that way:", type(e).__name__)
            return False

    async def set(self, id_, on=None, level=None, kelvin=None, rgb=None, hs=None) -> bool:
        a = self.apply(id_, on=on, level=level, kelvin=kelvin, rgb=rgb, hs=hs)
        if a is None:
            return False
        self.on_change()
        return await self.send(id_, *a)

    # ---------------------------------------------------------------- keeping up (Room runs this for as long as it's up)
    async def run(self):
        await asyncio.sleep(START_AFTER)
        last, tries, was = 0.0, 0, None
        while True:
            now = time.time()
            due = [s for s in self._soon if s <= now]
            if due or now - last >= self._wait:
                self._soon = [s for s in self._soon if s > now]
                ok, signed = False, bool(self.login)
                try:
                    if not self.login:
                        ok = await self.open() and await self.find()
                        if self.login:
                            _log(f"{len(self.by_name)} of {len(self.names)} lamps found" + (f" · Alexa has nothing called: {self.missing}" if self.missing else ""))
                    elif not self.rows or self.missing:
                        ok = await self.find()
                    ok = bool(self.login) and (ok or bool(self.rows)) and await self.read()
                except Exception as e:
                    self.problem = "Alexa: " + type(e).__name__
                    _log("stopped by", type(e).__name__, str(e)[:120])
                last = time.time()
                if ok:
                    self._wait, self.problem, tries = READ_EVERY, "", 0
                elif not self.login:                 # not signed in yet: soon again, then less and less often
                    self._wait = RETRY[min(tries, len(RETRY) - 1)]; tries += 1
                else:                                # Amazon is busy, or has had enough of us: ask less often
                    self._wait = min(BACK_OFF_MAX, self._wait * 2)
                    self.problem = self.problem or "Alexa didn't answer"
                if ok != was:
                    _log("reading the lamps" if ok else f"not reading the lamps ({self.problem}) · next try in {self._wait} s")
                    was = ok
                self.on_change()
            await asyncio.sleep(0.5)


# ---------------------------------------------------------------------------------------------------------------
# On its own (to try the connection before Room uses it):   python alexa.py [--sign-in] [folder]
LIVING = ["Living Room Tripod Lamp", "Living room uplighter", "Living room dining lamp", "Living room sofa side lamp"]
WORDS = {"candle": 2200, "warm": 2700, "neutral": 4000, "cool": 5000, "daylight": 6500,
         "red": (255, 0, 0), "coral": (255, 107, 74), "amber": (255, 165, 58), "yellow": (255, 216, 74),
         "pink": (255, 95, 162), "violet": (164, 107, 255), "blue": (74, 141, 255), "mint": (58, 214, 160),
         "green": (0, 255, 0)}


def _line(i, t):
    if not t.reachable:
        how = "no answer"
    elif not t.on:
        how = "off"
    elif t.kind == "plug":
        how = "on"
    else:
        how = f"on · {t.dimming}% · " + (f"colour {t.rgb}" if t.rgb else f"{t.temp or '?'}K")
        if isinstance(t.raw, dict):
            how += f"   (it reports: hue {t.raw.get('hue')}, saturation {t.raw.get('saturation')}, brightness {t.raw.get('brightness')})"
    return f"  {i}  {t.name:<28} {'plug ' if t.kind == 'plug' else 'bulb '} {how}"


async def _try(folder, sign_in):
    import sys
    link = AlexaLink(folder, LIVING)
    t0 = time.time()
    if not await link.open():
        print("Kept sign-in:", link.problem)
        if not sign_in:
            print("Nothing was changed, and no sign-in was started. (Tomorrow: run this with  --sign-in)")
            return
        account = link.account() or input("The email (or phone number, with +91) of your Amazon account: ").strip()
        print("\nSign in on this page (it's Amazon's own, through a helper on this Mac):")
        import webbrowser
        if not await link.sign_in(account, say=lambda u: (print(" ", u), webbrowser.open(u))):
            print(link.problem); return
        print("Signed in. It's kept for next time." if link.kept else "Signed in — but it could NOT be kept for next time. Tell Claude.")
    else:
        print(f"Signed in with the kept sign-in ({time.time() - t0:.1f} s). Nobody had to type anything.")
    try:
        t0 = time.time()
        if not await link.find():
            print(link.problem); return
        if link.missing:
            print("Alexa has nothing called:", ", ".join(link.missing))
        ok = await link.read()
        print(f"Found and read in {time.time() - t0:.1f} s" + ("" if ok else " — but the read failed") + ".\n")
        things = [link.by_name[n] for n in LIVING if n in link.by_name]
        print("The living room now:")
        for i, t in enumerate(things, 1):
            print(_line(i, t))
        print("\nTo try a lamp, type its number, then Enter:\n"
              "   2          switch lamp 2 on/off\n   2 40       lamp 2 to 40%\n   2 warm     candle · warm · neutral · cool · daylight\n"
              "   2 blue     coral · amber · yellow · pink · violet · blue · mint · red · green\n"
              "   2 hsv 240 1 1   a colour sent exactly: hue (0-360), saturation (0-1), brightness (0-1)\n   Enter alone to read again · q to finish\n")
        loop = asyncio.get_running_loop()
        while True:
            s = (await loop.run_in_executor(None, sys.stdin.readline))
            if not s or s.strip().lower() in ("q", "quit", "exit"):
                break
            a = s.split()
            if a:
                if not a[0].isdigit() or not 1 <= int(a[0]) <= len(things):
                    print("  (a number from 1 to", len(things), "first)"); continue
                t = things[int(a[0]) - 1]
                w = a[1].lower() if len(a) > 1 else ""
                if w == "hsv" and len(a) == 5:          # exactly these numbers, nothing adjusted
                    from alexapy import AlexaAPI
                    try:
                        hsv = (float(a[2]), float(a[3]), float(a[4]))
                    except ValueError:
                        print("  (three numbers after hsv)"); continue
                    t0 = time.time()
                    ok = await AlexaAPI.set_light_state_gql(link.login, t.id, True, endpoints=link.rows, color=hsv)
                    t.set_at = 0.0
                    print(f"  sent hue {hsv[0]}, saturation {hsv[1]}, brightness {hsv[2]}: Alexa {'took it' if ok else 'did NOT take it'} in {time.time() - t0:.1f} s")
                    for wait in (2, 4):
                        await asyncio.sleep(wait); t.pending_until = 0; await link.read()
                    print("   after 6 s:", _line(int(a[0]), t).strip()); continue
                kw = {"on": not t.on} if not w else {"level": int(w)} if w.isdigit() else \
                     {"kelvin": WORDS[w]} if isinstance(WORDS.get(w), int) else {"rgb": WORDS[w]} if w in WORDS else None
                if kw is None:
                    print("  (don't know", repr(w) + ")"); continue
                t0 = time.time()
                was = t.on
                ok = await link.set(t.id, **kw)
                print(f"  Alexa {'took it' if ok else 'did NOT take it'} in {time.time() - t0:.1f} s"
                      + (" (the change alone, no 'turn on' first)" if LEAN and was and w else "") + ". Reading the lamp back…")
                for wait in (2, 4):
                    await asyncio.sleep(wait)
                    t.pending_until = 0
                    await link.read()
                    print(f"   after {2 if wait == 2 else 6} s:", _line(int(a[0]), t).strip())
            else:
                await link.read()
                for i, t in enumerate(things, 1):
                    print(_line(i, t))
    finally:
        await link.close()


if __name__ == "__main__":
    import sys
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    LEAN = "--lean" in sys.argv
    try:
        asyncio.run(_try(args[0] if args else str(Path.home() / "room-alexa"), "--sign-in" in sys.argv))
    except KeyboardInterrupt:
        pass
