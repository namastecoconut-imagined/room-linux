"""Rooms of named lights from config.json, and what the screen shows for each room.
Commands take a room (or every room), like the iPhone panel's 'one room / all lights' calls.

A lamp in config.json is one of:
  {"type": "wiz",   "name": "Bench lamp", "mac": "…", "ip": "…"}       a WiZ bulb, spoken to on the home network
  {"type": "alexa", "name": "Tripod lamp", "alexa": "Living Room Tripod Lamp"}
                                                                        a bulb or a plug only Alexa reaches, by its name
                                                                        in the Alexa app (room/alexa.py). A plug is on
                                                                        or off: no level, warmth or colour."""
from PySide6.QtCore import QObject, Signal

from .alexalights import AlexaClient, key_of
from .config import CONFIG_DIR, State

SCENES = CONFIG_DIR / "scenes.json"


def read_scenes() -> dict:
    """What the scenes and presets do to each lamp, as written in ~/.config/room/scenes.json (scenes.example.json
    shows the shape; Room never writes it). Without the file, or a room not in it, the built-in ones below."""
    import json
    try:
        d = json.loads(SCENES.read_text())
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception as e:
        print(f"[room] scenes.json couldn't be read ({e}) — using the built-in scenes", flush=True)
        return {}


def _spec(x: dict) -> list:
    """{"on", "level", "kelvin", "rgb"} → [on, level, kelvin, r, g, b] (r < 0: no colour), the presets' shape."""
    if not isinstance(x, dict) or x.get("on") is False:
        return [0, 0, 0, -1, 0, 0]
    rgb = x.get("rgb")
    if rgb and len(rgb) == 3:
        return [1, int(x.get("level", 100)), 0, int(rgb[0]), int(rgb[1]), int(rgb[2])]
    return [1, int(x.get("level", 100)), int(x.get("kelvin", 2700)), -1, 0, 0]
from .wiz import WizClient, norm_mac

# a room's four presets (from the tablet, 26 Nov): each sets every lamp its own way. A room with bedside lamps (the
# bedroom) has its own; any other room the four plain ones. Hold one on the screen to keep the room as it is now
# in its place (kept in presets.json, per room); until then a preset is its default.
PLAIN = [("Relax", "45%, warm", 45, 2200), ("Read", "90%, neutral", 90, 4000), ("Movie", "15%, warm", 15, 2200),
         ("Night", "5%, candle", 5, 2200)]
PLUGS_OFF = ("Movie", "Night")       # a lamp on a plug can't be turned down: in these two it's off
BEDROOM = [("Wind down", "Bedside lamps low, candle"), ("Read", "Left lamp bright, the rest low"),
           ("Movie", "Bench lamp violet, the rest off"), ("Wake up", "Every lamp, daylight")]


def k_name(k: int) -> str:
    return "Candle" if k < 2600 else "Warm" if k < 3300 else "Neutral" if k < 4500 else "Cool" if k < 5600 else "Daylight"


# the screen's colours (the Room screen's swatches) …
COLOURS = {"Coral": (255, 107, 74), "Amber": (255, 165, 58), "Yellow": (255, 216, 74), "Pink": (255, 95, 162),
           "Violet": (164, 107, 255), "Blue": (74, 141, 255), "Mint": (58, 214, 160)}
# … and what a WiZ bulb is sent for each (from the tablet, tuned by eye on the bedroom lamps, 26 Nov). Sent as they
# are, the screen's soft mixes light all three of a bulb's colour LEDs, and its green ones are far brighter than its
# red: the lamp came out paler and yellower than the dot. So each is sent at full strength with green held back.
BULB = {"Coral": (255, 62, 12), "Amber": (255, 111, 0), "Yellow": (255, 137, 0), "Pink": (255, 8, 40),
        "Violet": (110, 0, 255), "Blue": (0, 60, 255), "Mint": (0, 200, 105)}


def _nearest(c, table, within=180):
    best, bd = None, within
    for n, x in table.items():
        d = sum(abs(a - b) for a, b in zip(x, c))
        if d < bd:
            best, bd = n, d
    return best


def bulb_of(c):
    """What to send a bulb for a colour on the screen: the tuned colour for a swatch; any other colour at full
    strength in its own hue, green held back the same way."""
    if c is None:
        return None
    n = _nearest(c, COLOURS)
    if n:
        return list(BULB[n])
    import colorsys
    h, _, _ = colorsys.rgb_to_hsv(*(max(0, min(255, int(v))) / 255 for v in c))
    r, g, b = colorsys.hsv_to_rgb(h, 1, 1)
    r, g, b = r * 255, g * 255 * 0.6, b * 255
    m = max(r, g, b, 1)
    return [round(r * 255 / m), round(g * 255 / m), round(b * 255 / m)]


def screen_of(c):
    """And back: a bulb's colour as the screen shows it (its swatch when it's one of the tuned ones)."""
    if not c:
        return c
    n = _nearest(c, BULB, within=1)
    return list(COLOURS[n]) if n else list(c)


def swatch_of(c):
    """The screen colour this is (its name), or None for a colour that isn't one of the swatches."""
    return _nearest(c, COLOURS, within=9) if c is not None else None


def hs_rgb(h, s):
    import colorsys
    r, g, b = colorsys.hsv_to_rgb((float(h) % 360) / 360, max(0.0, min(1.0, float(s))), 1)
    return [round(r * 255), round(g * 255), round(b * 255)]


def rgb_hs(c):
    import colorsys
    h, s, _ = colorsys.rgb_to_hsv(*(max(0, min(255, int(v))) / 255 for v in c))
    return [round(h * 360, 1), round(s, 3)]


def colour_name(c) -> str:
    best, bd = "Colour", 10 ** 9
    for n, x in COLOURS.items():
        d = sum(abs(a - b) for a, b in zip(x, c))
        if d < bd:
            best, bd = n, d
    return best if bd < 120 else "Colour"


def glow_of(k: int | None, rgb) -> list[int]:
    if rgb:
        return list(rgb)
    k = k or 2700
    return [255, 190, 122] if k < 3000 else [255, 226, 189] if k < 4500 else [227, 236, 255]


class Lights(QObject):
    changed = Signal()

    def __init__(self, rooms: list[dict], here: str):
        super().__init__()
        self.here = here or ""
        # the room the panel is in comes first — it's the one you reach for
        self.rooms = sorted(rooms, key=lambda r: 0 if r.get("name") == self.here else 1)
        devices = [d for r in self.rooms for d in r.get("devices", [])]
        self.wiz = WizClient([d.get("ip", "") for d in devices if d.get("type") == "wiz"])
        self.wiz.changed.connect(self.changed)
        self.alexa = AlexaClient([d.get("alexa") or d.get("name", "") for d in devices if d.get("type") == "alexa"])
        self.alexa.changed.connect(self.changed)
        self._saved = State("presets").read()          # the presets kept over (room → [{name, lamps}])
        self.scenes = read_scenes()                    # what each scene does, as written in scenes.json
        # each lamp's own colours (the calibrator on the Room screen): lamp id → {swatch name: [hue, strength]} —
        # what that lamp is sent for that dot, set by eye. A lamp without one gets the standard (cal_get).
        self._cal = State("colours").read()
        self._warm_k = {}                              # lamp id → the warmth last asked of a lamp that gets it as a colour

    def start(self):
        self.wiz.start()
        self.alexa.start()

    # ---------------------------------------------------------------- each lamp's own colours
    def cal_get(self, id_: str, name: str) -> list:
        """→ [hue 0–360, strength 0–1, kept?]: what this lamp is sent for this swatch."""
        mine = (self._cal.get(id_) or {}).get(name)
        if mine:
            return [float(mine[0]), float(mine[1]), True]
        if name not in COLOURS:
            return [0.0, 1.0, False]
        if str(id_).startswith("ax-"):                # an Alexa bulb: the swatch's hue, full strength
            h, s = rgb_hs(COLOURS[name])
            return [h, 1.0 if s > 0.35 else s, False]
        return rgb_hs(BULB[name]) + [False]            # a WiZ bulb: the colours tuned on the bedroom lamps

    def cal_try(self, id_: str, h: float, s: float, name: str = "") -> bool:
        """Send this lamp exactly this (while it's being matched by eye). The screen shows the swatch being set."""
        b = self._by_id(id_)
        if not b or self._plug(b):
            return False
        if hasattr(b, "kind"):
            self.alexa.set(id_, rgb=COLOURS.get(name) or hs_rgb(h, s), hs=(h, s))
        else:
            self.wiz.set(b.mac, rgb=hs_rgb(h, s))
        self.changed.emit()
        return True

    def cal_save(self, id_: str, name: str, h: float, s: float):
        if name in COLOURS and id_:
            self._cal.setdefault(id_, {})[name] = [round(float(h) % 360, 1), round(max(0.0, min(1.0, float(s))), 3)]
            State("colours").write(self._cal)
            self.changed.emit()

    def cal_reset(self, id_: str, name: str):
        if (self._cal.get(id_) or {}).pop(name, None) is not None:
            if not self._cal[id_]:
                del self._cal[id_]
            State("colours").write(self._cal)
            self.changed.emit()

    # ---------------------------------------------------------------- warmth as a colour
    # A bulb that can't do colour temperature (the living room's tripod lamp: a kelvin only dims it, and 2200 K goes
    # dark) has a "Warm" entry in colours.json — {"Warm": [hue, strength]}, the colour it's sent for a warm white, set
    # by eye (hue 10, strength 0.7 on that lamp: anything yellower comes out green, its green LED being the bright
    # one). Candle and warm go as that colour; neutral and daylight as kelvin. The screen reads it as warm, not colour.
    WARM_UP_TO = 3300

    def _warm_tuning(self, id_):
        w = (self._cal.get(id_) or {}).get("Warm")
        return (float(w[0]), float(w[1])) if w else None

    def _key(self, b):
        return next((k for k, v in self.alexa.bulbs.items() if v is b), None) if hasattr(b, "kind") else norm_mac(b.mac)

    def _warm_of(self, b):
        """The warmth this bulb stands at while it shows its warm-white colour; None when it isn't."""
        if not getattr(b, "rgb", None) or not hasattr(b, "kind"):
            return None
        k = self._key(b)
        w = self._warm_tuning(k)
        if w and sum(abs(x - y) for x, y in zip(hs_rgb(*w), b.rgb)) <= 6:
            return self._warm_k.get(k, 2700)
        return None

    def _temp(self, b):
        return (b.temp or self._warm_of(b)) if b else None

    # ---------------------------------------------------------------- a lamp, whichever kind
    @staticmethod
    def _id(d: dict) -> str:
        if d.get("type") == "alexa":
            return key_of(d.get("alexa") or d.get("name", ""))
        return norm_mac(d.get("mac", "")) if d.get("type") == "wiz" else ""

    def _of(self, d: dict):
        """The lamp as last heard from (a wiz.Bulb or an alexa.Thing), or None."""
        if d.get("type") == "alexa":
            return self.alexa.bulbs.get(self._id(d))
        return self.wiz.bulbs.get(self._id(d)) if d.get("type") == "wiz" else None

    def _by_id(self, id_: str):
        return self.alexa.bulbs.get(id_) if str(id_).startswith("ax-") else self.wiz.bulbs.get(norm_mac(id_))

    @staticmethod
    def _plug(b) -> bool:
        return getattr(b, "kind", "light") == "plug"

    def _shown(self, b):
        """Its colour as the screen shows it (a WiZ bulb's is the tuned one it was sent)."""
        if not b.rgb or self._warm_of(b):
            return None
        if hasattr(b, "kind"):
            return list(b.rgb)
        for name, hs in (self._cal.get(b.mac) or {}).items():       # one of this lamp's own calibrated colours
            if name in COLOURS and sum(abs(x - y) for x, y in zip(hs_rgb(*hs), b.rgb)) <= 6:
                return list(COLOURS[name])
        return screen_of(list(b.rgb))

    def _put(self, id_: str, on=None, level=None, kelvin=None, rgb=None) -> bool:
        b = self._by_id(id_)
        if not b:
            return False
        name = swatch_of(rgb) if rgb is not None else None
        mine = (self._cal.get(b.mac) or {}).get(name) if name else None       # this lamp's own numbers for that dot
        if hasattr(b, "kind"):
            if self._plug(b):                        # a plug: on or off only (a level or a colour passes it by)
                if on is None:
                    return False
                self.alexa.set(id_, on=on)
            else:
                w = self._warm_tuning(id_)
                if kelvin is not None and w and kelvin < self.WARM_UP_TO:        # a warm white: its tuned colour
                    self._warm_k[id_] = int(kelvin)
                    self.alexa.set(id_, on=on, dimming=level, rgb=hs_rgb(*w), hs=w)
                else:
                    self.alexa.set(id_, on=on, dimming=level, kelvin=kelvin, rgb=rgb, hs=tuple(mine) if mine else None)
        else:
            self.wiz.set(b.mac, on=on, dimming=level, kelvin=kelvin, rgb=hs_rgb(*mine) if mine else bulb_of(rgb))
        return True

    # ---------------------------------------------------------------- presets
    def presets(self, room: dict) -> list[dict]:
        """→ [{name, about, saved, lamps: {mac: [on, level, kelvin, r, g, b]}}] (r < 0: no colour)."""
        devs = [d for d in room.get("devices", []) if self._id(d)]
        macs = [self._id(d) for d in devs]
        names = [(d.get("name") or "").lower() for d in devs]
        plugs = {self._id(d) for d in devs if self._plug(self._of(d))}
        bed = any("bedside" in n for n in names)
        saved = {p.get("name"): p for p in (self._saved.get(room.get("name", "")) or [])}
        out = []
        mine = (self.scenes.get("rooms") or {}).get(room.get("name", ""))
        if isinstance(mine, list) and mine:                # written in scenes.json: each lamp by its name
            for e in mine[:4]:
                each = {str(k).lower(): v for k, v in (e.get("lamps") or {}).items()}
                lamps = {mac: _spec(each.get(n, each.get(mac, each.get("*", {"on": False})))) for mac, n in zip(macs, names)}
                p = {"name": str(e.get("name", "Scene")), "about": str(e.get("about", "")), "saved": False, "lamps": lamps}
                if p["name"] in saved:
                    p.update(about="Saved · as you set it", saved=True, lamps=dict(saved[p["name"]].get("lamps") or {}))
                out.append(p)
            return out
        for i in range(4):
            if bed:
                name, about = BEDROOM[i]
                lamps = {}
                for mac, n in zip(macs, names):
                    if i == 0:
                        lamps[mac] = [1, 30, 2200, -1, 0, 0] if "bedside" in n else [0, 0, 0, -1, 0, 0]
                    elif i == 1:
                        lamps[mac] = [1, 90, 4000, -1, 0, 0] if "bedside" in n and "left" in n else [1, 20, 2700, -1, 0, 0]
                    elif i == 2:
                        lamps[mac] = [1, 10, 0, 164, 107, 255] if "bench" in n else [0, 0, 0, -1, 0, 0]
                    else:
                        lamps[mac] = [1, 100, 6500, -1, 0, 0]
            else:
                name, about, lv, k = PLAIN[i]
                lamps = {mac: ([0 if name in PLUGS_OFF else 1, 0, 0, -1, 0, 0] if mac in plugs else [1, lv, k, -1, 0, 0])
                         for mac in macs}
            p = {"name": name, "about": about, "saved": False, "lamps": lamps}
            if name in saved:
                p.update(about="Saved · as you set it", saved=True, lamps=dict(saved[name].get("lamps") or {}))
            out.append(p)
        return out

    def apply_preset(self, room_name: str, name: str):
        for r in self._targets(room_name):
            p = next((x for x in self.presets(r) if x["name"] == name), None)
            for mac, x in ((p or {}).get("lamps") or {}).items():
                if not x[0]:
                    self.set_lamps([mac], on=False)
                elif self._plug(self._by_id(mac)):
                    self.set_lamps([mac], on=True)
                elif x[3] >= 0:
                    self.set_lamps([mac], on=True, level=x[1], rgb=x[3:6])
                else:
                    self.set_lamps([mac], on=True, level=x[1], kelvin=x[2] or 2700)

    def save_preset(self, room_name: str, name: str):
        """The room as it is now, kept as this preset."""
        all_ = self._saved
        for r in self._targets(room_name):
            lamps = {}
            for b in self._bulbs(r):
                c = self._shown(b)
                lamps[b.mac] = [1 if (b.reachable and b.on) else 0, b.dimming, 0 if c else (b.temp or 2700),
                                c[0] if c else -1, c[1] if c else 0, c[2] if c else 0]
            mine = [p for p in (all_.get(r.get("name", "")) or []) if p.get("name") != name]
            all_[r.get("name", "")] = mine + [{"name": name, "lamps": lamps}]
        State("presets").write(all_)
        self.changed.emit()

    # ---------------------------------------------------------------- scenes for the whole house (scenes.json "house")
    HOUSE = [("Evening", "Warm, 50% everywhere"), ("Movie", "{here} low, rest off"), ("Night", "{here} glowing, rest off"), ("All off", "Every light")]

    def house_scenes(self) -> list[list]:
        """→ [[name, about]] for the Scenes sheet: from scenes.json, else the built-in four."""
        mine = self.scenes.get("house")
        here = self.here or "This room"
        if isinstance(mine, list) and mine:
            return [[str(e.get("name", "Scene")), str(e.get("about", "")).replace("{here}", here)] for e in mine]
        return [[n, a.replace("{here}", here)] for n, a in self.HOUSE]

    def apply_house(self, name: str) -> bool:
        """A house scene from scenes.json: each room as its entry says (a room's own name, "here" for the panel's room,
        "*" for the rest; a room with no entry is left alone). False when the file doesn't define it."""
        e = next((x for x in (self.scenes.get("house") or []) if isinstance(x, dict) and x.get("name") == name), None)
        if not e:
            return False
        rooms = {str(k): v for k, v in (e.get("rooms") or {}).items()}
        for r in self.rooms:
            n = r.get("name", "")
            spec = rooms.get(n, rooms.get("here") if n == self.here and "here" in rooms else rooms.get("*"))
            if spec is None:
                continue
            x = _spec(spec)
            if not x[0]:
                self.set_room(n, on=False)
            elif x[3] >= 0:
                self.set_room(n, on=True, level=x[1], rgb=x[3:6])
            else:
                self.set_room(n, on=True, level=x[1], kelvin=x[2] or 2700)
        return True

    def _bulbs(self, room: dict):
        for d in room.get("devices", []):
            b = self._of(d)
            if b:
                yield b

    def snapshot(self) -> list[dict]:
        out = []
        for r in self.rooms:
            bulbs = list(self._bulbs(r))
            total = len(r.get("devices", []))
            reach = [b for b in bulbs if b.reachable]
            on = [b for b in reach if b.on]
            dim = [b for b in on if not self._plug(b)]            # (a plug has no level: the room's is its bulbs')
            bri = round(sum(b.dimming for b in dim) / len(dim)) if dim else 100 if on else 0
            ks = [self._temp(b) for b in dim if self._temp(b)]
            k = round(sum(ks) / len(ks)) if ks else None
            rgb = next((c for c in (self._shown(b) for b in dim if b.rgb) if c), None)
            mine = any(d.get("type") == "alexa" for d in r.get("devices", []))
            if not reach:
                sub = (self.alexa.problem if mine else "") or "Not found"
            elif not on:
                sub = "Off"
            elif rgb and not k:
                sub = colour_name(rgb)
            else:
                sub = f"{k_name(k or 2700)} · {k or 2700}K"
            out.append({
                "name": r.get("name", ""),
                "here": r.get("name") == self.here,
                "total": total, "reachable": len(reach), "on": len(on),
                "level": bri, "kelvin": k or 2700, "rgb": list(rgb) if rgb else [],
                "glow": glow_of(k, rgb), "sub": sub,
                "lamps": self._lamps(r),
                "note": self.alexa.problem if mine else "",         # (its lamps are Alexa's, and Alexa isn't answering)
                "presets": [{"name": p["name"], "about": p["about"], "saved": p["saved"]} for p in self.presets(r)],
            })
        return out

    def _lamps(self, room: dict) -> list[dict]:
        out = []
        for i, d in enumerate(room.get("devices", [])):
            b = self._of(d)
            on = bool(b and b.reachable and b.on)
            plug = bool(b and self._plug(b)) or d.get("plug") is True
            c = self._shown(b) if b else None
            out.append({"id": self._id(d) or str(i), "name": d.get("name") or f"Lamp {i + 1}",
                        "reachable": bool(b and b.reachable), "on": on, "plug": plug,
                        "level": 100 if plug and on else b.dimming if b and not plug else 0,
                        # its own light (the Room screen's drawing lights each lamp in it)
                        "kelvin": (self._temp(b) or 2700), "rgb": c or [],
                        "glow": glow_of(self._temp(b), c)})
        return out

    def lamps_now(self) -> list[dict]:
        """Every light (for the voice assistant): id, name, room, on/off and what it's set to."""
        out = []
        for r in self.rooms:
            for i, d in enumerate(r.get("devices", [])):
                b = self._of(d)
                o = {"id": self._id(d) or f"{r.get('name')}-{i}", "name": d.get("name") or f"lamp {i + 1}",
                     "room": r.get("name", ""), "state": "unavailable" if not (b and b.reachable) else ("on" if b.on else "off")}
                if b and self._plug(b):
                    o["kind"] = "plug (on or off only)"
                elif b and b.on:
                    o["brightness"] = b.dimming
                    if self._temp(b): o["kelvin"] = self._temp(b)
                    c = self._shown(b) if b.rgb else None
                    if c: o["rgb"] = c
                out.append(o)
        return out

    def set_lamps(self, ids, on=None, level=None, kelvin=None, rgb=None) -> int:
        n = 0
        for mac in ids:
            b = self._by_id(mac)
            if b and self._plug(b) and on is None and (level is not None or kelvin is not None or rgb is not None):
                on = True                            # (a plug asked for a level by itself, or by voice: on)
            n += 1 if self._put(mac, on=on, level=level, kelvin=kelvin, rgb=rgb) else 0
        self.changed.emit()
        return n

    def toggle_lamp(self, mac: str):
        b = self._by_id(mac)
        if b:
            self._put(mac, on=not b.on)
            self.changed.emit()

    def counts(self):
        s = self.snapshot()
        return sum(r["on"] for r in s), sum(r["total"] for r in s)

    def _targets(self, name: str | None):
        return [r for r in self.rooms if name in (None, "", "*") or r.get("name") == name]

    def set_room(self, name, on=None, level=None, kelvin=None, rgb=None):
        for r in self._targets(name):
            for b in self._bulbs(r):
                # the room's level, warmth or colour is its bulbs'; a lamp on a plug only follows on and off
                self._put(b.mac, on=on, level=level, kelvin=kelvin, rgb=rgb)
        self.changed.emit()

    def toggle_room(self, name):
        rooms = [x for x in self.snapshot() if x["name"] == name]
        self.set_room(name, on=not (rooms and rooms[0]["on"] > 0))

    def dim_all(self):
        for r in self.rooms:
            for b in self._bulbs(r):
                if b.on and not self._plug(b):
                    self._put(b.mac, level=max(10, b.dimming // 2))
        self.changed.emit()
