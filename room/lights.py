"""Rooms of named lights from config.json, and what the screen shows for each room.
Commands take a room (or every room), like the iPhone panel's 'one room / all lights' calls.

A lamp in config.json is one of:
  {"type": "wiz",   "name": "Bench lamp", "mac": "…", "ip": "…"}       a WiZ bulb, spoken to on the home network
  {"type": "alexa", "name": "Entrance light", "alexa": "Living room sofa side lamp"}
                                                                        a plug (or bulb) only Alexa reaches, by its name
                                                                        in the Alexa app (room/alexa.py). A plug is on
                                                                        or off: no level, warmth or colour."""
from PySide6.QtCore import QObject, Signal

from .alexalights import AlexaClient, key_of
from .config import CONFIG_DIR, State

SCENES = CONFIG_DIR / "scenes.json"


def read_scenes() -> dict:
    """What each room's presets do to each lamp, as written in ~/.config/room/scenes.json (scenes.example.json shows
    the shape; Room never writes it). Without the file, or a room not in it, the built-in ones below."""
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
    """{"on", "level", "kelvin", "rgb"} → [on, level, kelvin, r, g, b] (r < 0: no colour), the presets' shape.
    {"scene": "Cozy"} (one of WiZ's own settings, wiz.SCENES) adds its number as a seventh."""
    if not isinstance(x, dict) or x.get("on") is False:
        return [0, 0, 0, -1, 0, 0]
    sc = WIZ_SCENES.get(str(x.get("scene") or "").lower())
    if sc:
        return [1, int(x.get("level", 100)), 0, -1, 0, 0, sc]
    rgb = x.get("rgb")
    if rgb and len(rgb) == 3:
        return [1, int(x.get("level", 100)), 0, int(rgb[0]), int(rgb[1]), int(rgb[2])]
    return [1, int(x.get("level", 100)), int(x.get("kelvin", 2700)), -1, 0, 0]
from .wiz import SCENES as WIZ_SCENES, WizClient, norm_mac

# a room's presets (four built in, from the tablet, 26 Nov; scenes.json may write up to five): each sets every lamp its own way. A room with bedside lamps (the
# bedroom) has its own; any other room the four plain ones. Hold one on the screen to keep the room as it is now
# in its place (kept in presets.json, per room); until then a preset is its default.
PLAIN = [("Relax", "45%, warm", 45, 2200), ("Read", "90%, neutral", 90, 4000), ("Movie", "15%, warm", 15, 2200),
         ("Night", "5%, candle", 5, 2200)]
LOW = 30                             # a whole room under this, or in a colour: its lamps on plugs are off (set_room)
COZY_K = 2200                        # how the screen reads a bulb on WiZ's own "Cozy": the candle end of warmth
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
        self._rested = {}                              # room → the plugs a whole-room change switched off (_plugs_follow)

    def start(self):
        self.wiz.start()
        self.alexa.start()

    @staticmethod
    def _temp(b):
        return (b.temp or (COZY_K if getattr(b, "scene", 0) else None)) if b else None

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
        if not b.rgb:
            return None
        return list(b.rgb) if hasattr(b, "kind") else screen_of(list(b.rgb))

    def _put(self, id_: str, on=None, level=None, kelvin=None, rgb=None, scene=None) -> bool:
        b = self._by_id(id_)
        if not b:
            return False
        if hasattr(b, "kind"):
            if self._plug(b):                        # a plug: on or off only (a level or a colour passes it by)
                if on is None:
                    return False
                self.alexa.set(id_, on=on)
            else:
                self.alexa.set(id_, on=on, dimming=level, kelvin=kelvin, rgb=rgb)
        else:
            self.wiz.set(b.mac, on=on, dimming=level, kelvin=kelvin, rgb=bulb_of(rgb), scene=scene)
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
            for e in mine[:5]:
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
            self._rested.pop(r.get("name", ""), None)          # (a preset says what each plug does: nothing to bring back)
            p = next((x for x in self.presets(r) if x["name"] == name), None)
            for mac, x in ((p or {}).get("lamps") or {}).items():
                if not x[0]:
                    self._put(mac, on=False)
                elif self._plug(self._by_id(mac)):
                    self._put(mac, on=True)
                elif len(x) > 6 and x[6]:
                    self._put(mac, on=True, level=x[1], scene=x[6])
                elif x[3] >= 0:
                    self._put(mac, on=True, level=x[1], rgb=x[3:6])
                else:
                    self._put(mac, on=True, level=x[1], kelvin=x[2] or 2700)
        self.changed.emit()

    def save_preset(self, room_name: str, name: str):
        """The room as it is now, kept as this preset."""
        all_ = self._saved
        for r in self._targets(room_name):
            lamps = {}
            for b in self._bulbs(r):
                c = self._shown(b)
                lamps[b.mac] = [1 if (b.reachable and b.on) else 0, b.dimming, 0 if c else (b.temp or 2700),
                                c[0] if c else -1, c[1] if c else 0, c[2] if c else 0]
                if getattr(b, "scene", 0):
                    lamps[b.mac] = [lamps[b.mac][0], b.dimming, 0, -1, 0, 0, b.scene]
            mine = [p for p in (all_.get(r.get("name", "")) or []) if p.get("name") != name]
            all_[r.get("name", "")] = mine + [{"name": name, "lamps": lamps}]
        State("presets").write(all_)
        self.changed.emit()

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
            elif dim and all(getattr(b, "scene", 0) for b in dim):
                sub = "Cozy"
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
        """These lamps (picked on the Room screen, or named by the assistant). When they take in every bulb of a room
        and it's a level, a warmth or a colour, that is the whole room: its plugs follow the room's rule (set_room)."""
        ids, n = [str(i) for i in ids], 0
        whole = set()
        if level is not None or kelvin is not None or rgb is not None:
            have = {norm_mac(i) for i in ids} | set(ids)
            for r in self.rooms:
                mine = [(self._id(d), self._of(d)) for d in r.get("devices", []) if self._id(d)]
                bulbs = [i for i, b in mine if b and not self._plug(b)]
                if bulbs and all(i in have for i in bulbs):
                    for i in bulbs:
                        n += 1 if self._put(i, on=on, level=level, kelvin=kelvin, rgb=rgb) else 0
                    n += self._plugs_follow(r, level=level, kelvin=kelvin, rgb=rgb, asked=have)
                    whole |= {i for i, _ in mine}
        for mac in ids:
            b = self._by_id(mac)
            if not b or (b.mac if not hasattr(b, "kind") else mac) in whole or mac in whole:
                continue
            if self._plug(b):
                self._forget(mac)                    # (switched by hand or by name: no longer the room's to bring back)
                if on is None and (level is not None or kelvin is not None):
                    on = True                        # (a plug asked for a level by itself, or by voice: on)
            n += 1 if self._put(mac, on=on, level=level, kelvin=kelvin, rgb=rgb) else 0
        self.changed.emit()
        return n

    def toggle_lamp(self, mac: str):
        b = self._by_id(mac)
        if b:
            if self._plug(b):
                self._forget(mac)
            self._put(mac, on=not b.on)
            self.changed.emit()

    def _forget(self, id_: str):
        for s in self._rested.values():
            s.discard(id_)

    def _plugs_follow(self, room: dict, on=None, level=None, kelvin=None, rgb=None, asked=()) -> int:
        """A whole room's lamps on plugs, after its bulbs were given a level, a warmth or a colour. A plug can't be
        dim and can't be blue, so: under LOW %, or while the room is in a colour, the plugs that are on go off (and
        are remembered); back at LOW or over in a white, those come on again. A plug that was off before stays off.
        → how many plugs were switched."""
        name = room.get("name", "")
        every = [(self._id(d), self._of(d)) for d in room.get("devices", []) if self._id(d)]
        plugs = [(i, b) for i, b in every if b and self._plug(b)]
        bulbs = [b for i, b in every if b and not self._plug(b)]
        if not plugs or not bulbs:
            return 0
        lit = [b for b in bulbs if b.on]
        lv = level if level is not None else (round(sum(b.dimming for b in lit) / len(lit)) if lit else 100)
        colour = rgb is not None or (kelvin is None and bool(lit) and all(b.rgb for b in lit))
        rested, n = self._rested.setdefault(name, set()), 0
        if colour or lv < LOW:
            for i, b in plugs:
                if b.on and b.reachable:
                    rested.add(i); n += 1 if self._put(i, on=False) else 0
        else:
            for i, b in plugs:
                if i in rested or on is True:        # (on: the room asked on outright — a wake-up fade, "lights on")
                    n += 1 if self._put(i, on=True) else 0
            rested.clear()
        return n

    def counts(self):
        s = self.snapshot()
        return sum(r["on"] for r in s), sum(r["total"] for r in s)

    def _targets(self, name: str | None):
        return [r for r in self.rooms if name in (None, "", "*") or r.get("name") == name]

    def set_room(self, name, on=None, level=None, kelvin=None, rgb=None):
        for r in self._targets(name):
            plain = level is None and kelvin is None and rgb is None
            for b in self._bulbs(r):
                # the room's level, warmth or colour is its bulbs'; a lamp on a plug only follows on and off
                if plain or not self._plug(b):
                    self._put(b.mac, on=on, level=level, kelvin=kelvin, rgb=rgb)
            if plain:
                self._rested.pop(r.get("name", ""), None)      # (all on, or all off: said outright)
            else:
                self._plugs_follow(r, on=on, level=level, kelvin=kelvin, rgb=rgb)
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
