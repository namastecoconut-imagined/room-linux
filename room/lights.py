"""Rooms of named lights from config.json, and what the screen shows for each room.
Commands take a room (or every room), like the iPhone panel's 'one room / all lights' calls."""
from PySide6.QtCore import QObject, Signal

from .config import State
from .wiz import WizClient, norm_mac

# a room's four presets (from the tablet, 26 Nov): each sets every lamp its own way. A room with bedside lamps (the
# bedroom) has its own; any other room the four plain ones. Hold one on the screen to keep the room as it is now
# in its place (kept in presets.json, per room); until then a preset is its default.
PLAIN = [("Relax", "45%, warm", 45, 2200), ("Read", "90%, neutral", 90, 4000), ("Movie", "15%, warm", 15, 2200),
         ("Night", "5%, candle", 5, 2200)]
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
        self._saved = State("presets").read()          # the presets kept over (room → [{name, lamps}])

    def start(self):
        self.wiz.start()

    # ---------------------------------------------------------------- presets
    def presets(self, room: dict) -> list[dict]:
        """→ [{name, about, saved, lamps: {mac: [on, level, kelvin, r, g, b]}}] (r < 0: no colour)."""
        devs = [d for d in room.get("devices", []) if d.get("type") == "wiz" and d.get("mac")]
        macs = [norm_mac(d["mac"]) for d in devs]
        names = [(d.get("name") or "").lower() for d in devs]
        bed = any("bedside" in n for n in names)
        saved = {p.get("name"): p for p in (self._saved.get(room.get("name", "")) or [])}
        out = []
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
                lamps = {mac: [1, lv, k, -1, 0, 0] for mac in macs}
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
                c = screen_of(b.rgb) if b.rgb else None
                lamps[b.mac] = [1 if (b.reachable and b.on) else 0, b.dimming, 0 if c else (b.temp or 2700),
                                c[0] if c else -1, c[1] if c else 0, c[2] if c else 0]
            mine = [p for p in (all_.get(r.get("name", "")) or []) if p.get("name") != name]
            all_[r.get("name", "")] = mine + [{"name": name, "lamps": lamps}]
        State("presets").write(all_)
        self.changed.emit()

    def _bulbs(self, room: dict):
        for d in room.get("devices", []):
            if d.get("type") == "wiz":
                b = self.wiz.bulbs.get(norm_mac(d.get("mac", "")))
                if b:
                    yield b

    def snapshot(self) -> list[dict]:
        out = []
        for r in self.rooms:
            bulbs = list(self._bulbs(r))
            total = len(r.get("devices", []))
            reach = [b for b in bulbs if b.reachable]
            on = [b for b in reach if b.on]
            bri = round(sum(b.dimming for b in on) / len(on)) if on else 0
            ks = [b.temp for b in on if b.temp]
            k = round(sum(ks) / len(ks)) if ks else None
            rgb = next((screen_of(b.rgb) for b in on if b.rgb), None)
            if not reach:
                sub = "Not found"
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
                "presets": [{"name": p["name"], "about": p["about"], "saved": p["saved"]} for p in self.presets(r)],
            })
        return out

    def _lamps(self, room: dict) -> list[dict]:
        out = []
        for i, d in enumerate(room.get("devices", [])):
            b = self.wiz.bulbs.get(norm_mac(d.get("mac", ""))) if d.get("type") == "wiz" else None
            on = bool(b and b.reachable and b.on)
            out.append({"id": norm_mac(d.get("mac", "")) or str(i), "name": d.get("name") or f"Lamp {i + 1}",
                        "reachable": bool(b and b.reachable), "on": on,
                        "level": b.dimming if b else 0,
                        # its own light (the Room screen's drawing lights each lamp in it)
                        "kelvin": (b.temp if b and b.temp else 2700), "rgb": screen_of(list(b.rgb)) if b and b.rgb else [],
                        "glow": glow_of(b.temp if b else None, screen_of(b.rgb) if b and b.rgb else None)})
        return out

    def lamps_now(self) -> list[dict]:
        """Every light (for the voice assistant): id, name, room, on/off and what it's set to."""
        out = []
        for r in self.rooms:
            for i, d in enumerate(r.get("devices", [])):
                b = self.wiz.bulbs.get(norm_mac(d.get("mac", ""))) if d.get("type") == "wiz" else None
                o = {"id": norm_mac(d.get("mac", "")) or f"{r.get('name')}-{i}", "name": d.get("name") or f"lamp {i + 1}",
                     "room": r.get("name", ""), "state": "unavailable" if not (b and b.reachable) else ("on" if b.on else "off")}
                if b and b.on:
                    o["brightness"] = b.dimming
                    if b.temp: o["kelvin"] = b.temp
                    if b.rgb: o["rgb"] = screen_of(list(b.rgb))
                out.append(o)
        return out

    def set_lamps(self, ids, on=None, level=None, kelvin=None, rgb=None) -> int:
        n = 0
        for mac in ids:
            b = self.wiz.bulbs.get(norm_mac(mac))
            if b:
                self.wiz.set(b.mac, on=on, dimming=level, kelvin=kelvin, rgb=bulb_of(rgb)); n += 1
        self.changed.emit()
        return n

    def toggle_lamp(self, mac: str):
        b = self.wiz.bulbs.get(norm_mac(mac))
        if b:
            self.wiz.set(b.mac, on=not b.on)
            self.changed.emit()

    def counts(self):
        s = self.snapshot()
        return sum(r["on"] for r in s), sum(r["total"] for r in s)

    def _targets(self, name: str | None):
        return [r for r in self.rooms if name in (None, "", "*") or r.get("name") == name]

    def set_room(self, name, on=None, level=None, kelvin=None, rgb=None):
        for r in self._targets(name):
            for b in self._bulbs(r):
                self.wiz.set(b.mac, on=on, dimming=level, kelvin=kelvin, rgb=bulb_of(rgb))
        self.changed.emit()

    def toggle_room(self, name):
        rooms = [x for x in self.snapshot() if x["name"] == name]
        self.set_room(name, on=not (rooms and rooms[0]["on"] > 0))

    def dim_all(self):
        for r in self.rooms:
            for b in self._bulbs(r):
                if b.on:
                    self.wiz.set(b.mac, dimming=max(10, b.dimming // 2))
        self.changed.emit()
