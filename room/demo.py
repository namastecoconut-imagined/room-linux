"""Sample data for ROOM_DEMO=1 — lets the screens be checked anywhere, without bulbs, Spotify or a calendar."""
WEATHER = {"ok": True, "t": 20, "feels": 20, "hum": 78, "d": "Overcast", "hi": 29, "lo": 20, "aqi": 62,
           "days": [{"name": "Today", "d": "Overcast", "hi": 29, "lo": 20, "p": 60}, {"name": "Mon", "d": "Rain", "hi": 27, "lo": 19, "p": 70}, {"name": "Tue", "d": "Partly cloudy", "hi": 28, "lo": 19, "p": 10}],
           "sunrise": "6:12", "sunset": "5:48", "updated": "11:10",
           "hours": [{"h": 11, "t": 20, "p": 0, "d": "Overcast"},
                     {"h": 12, "t": 21, "p": 0, "d": "Overcast"},
                     {"h": 13, "t": 23, "p": 10, "d": "Overcast"},
                     {"h": 14, "t": 25, "p": 10, "d": "Overcast"},
                     {"h": 15, "t": 27, "p": 20, "d": "Overcast"},
                     {"h": 16, "t": 28, "p": 60, "d": "Overcast"},
                     {"h": 17, "t": 29, "p": 40, "d": "Overcast"},
                     {"h": 18, "t": 28, "p": 20, "d": "Overcast"},
                     {"h": 19, "t": 26, "p": 10, "d": "Overcast"},
                     {"h": 20, "t": 24, "p": 0, "d": "Overcast"},
                     {"h": 21, "t": 22, "p": 0, "d": "Overcast"},
                     {"h": 22, "t": 21, "p": 0, "d": "Overcast"}]}
EVENTS = [] if __import__("os").environ.get("ROOM_DEMO_EMPTY") == "1" else [{"when": "10 pm", "title": "Dinner", "extra": "", "today": True},
          {"when": "Tue", "title": "Team standup", "extra": "10:30 am", "today": False},
          {"when": "Wed", "title": "Dentist", "extra": "5 pm", "today": False}]
ROOMS = [
    {"name": "Living Room", "lamps": [{"id": "ax-0", "name": "Tripod lamp", "reachable": True, "on": True, "level": 80, "plug": False, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122]},
                              {"id": "ax-1", "name": "Uplighter", "reachable": True, "on": True, "level": 60, "plug": False, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122]},
                              {"id": "ax-2", "name": "Dining lamp", "reachable": True, "on": True, "level": 100, "plug": True, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122]},
                              {"id": "ax-3", "name": "Entrance light", "reachable": True, "on": False, "level": 0, "plug": True, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122]}],
     "here": True, "total": 4, "reachable": 4, "on": 3, "level": 70, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122], "sub": "Warm · 2700K", "note": ""},
    {"name": "Kitchen", "lamps": [{"id": "ki0", "name": "Ceiling", "reachable": True, "on": False, "level": 0}, {"id": "ki1", "name": "Counter", "reachable": True, "on": False, "level": 0}], "here": False, "total": 2, "reachable": 2, "on": 0, "level": 0, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122], "sub": "Off"},
    {"name": "Aviral's bedroom", "lamps": [{"id": "aa0", "name": "bedside lamp left", "reachable": True, "on": True, "level": 70, "kelvin": 2200, "rgb": [], "glow": [255, 190, 122]},
                                {"id": "aa1", "name": "bedside lamp right", "reachable": True, "on": True, "level": 70, "kelvin": 2200, "rgb": [], "glow": [255, 190, 122]},
                                {"id": "aa2", "name": "desk lamp", "reachable": True, "on": False, "level": 0, "kelvin": 4000, "rgb": [], "glow": [255, 226, 189]},
                                {"id": "aa3", "name": "lounge chair light", "reachable": True, "on": True, "level": 60, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122]},
                                {"id": "aa4", "name": "bench lamp", "reachable": True, "on": True, "level": 40, "kelvin": 2700, "rgb": [255, 110, 160], "glow": [255, 110, 160]}],
     "here": False, "total": 5, "reachable": 5, "on": 4, "level": 60, "kelvin": 2200, "rgb": [], "glow": [255, 190, 122], "sub": "Candle · 2200K"},
    {"name": "Arpit's bedroom", "lamps": [{"id": "ar0", "name": "Ceiling", "reachable": True, "on": False, "level": 0}, {"id": "ar1", "name": "Bedside", "reachable": True, "on": False, "level": 0}], "here": False, "total": 2, "reachable": 2, "on": 0, "level": 0, "kelvin": 2700, "rgb": [], "glow": [255, 190, 122], "sub": "Off"},
]
MUSIC = {"enabled": True, "exists": True, "playing": True, "title": "Fidelio", "artist": "ansh", "album": "Fidelio",
         "duration": 201, "position": 84, "at": 0, "device": "Living room speaker", "volume": 62,
         "art": "", "rgb": [201, 185, 163], "rgb2": [44, 40, 34], "error": "", "source": "spotify",
         "context": "Late night", "canVolume": True, "liked": False,
         "nextUp": [{"title": "Lowlight", "artist": "Sundays", "art": "", "uri": ""}, {"title": "Weightless", "artist": "Marconi Union", "art": "", "uri": ""}],
         "recent": [{"title": "Night Owl", "artist": "Galimatias", "art": "", "uri": ""}, {"title": "Nightcall", "artist": "Kavinsky", "art": "", "uri": ""}],
         "playlists": [{"name": "Late night", "uri": "", "art": ""}, {"name": "Focus", "uri": "", "art": ""}, {"name": "Sunday", "uri": "", "art": ""},
                       {"name": "Drive", "uri": "", "art": ""}, {"name": "In Rainbows", "uri": "", "art": ""}, {"name": "Dinner", "uri": "", "art": ""},
                       {"name": "Blonde", "uri": "", "art": ""}, {"name": "Morning", "uri": "", "art": ""}, {"name": "Rain", "uri": "", "art": ""}],
         "devices": [{"id": "a", "name": "Living room speaker", "type": "Speaker", "active": True},
                     {"id": "b", "name": "Aviral's MacBook Air", "type": "Computer", "active": False},
                     {"id": "c", "name": "Aviral's iPhone", "type": "Smartphone", "active": False}]}


def fill_things(t):
    """Sample alarms, a running timer and reminders, so the clock and reminders screens can be checked."""
    import os, time, datetime as dt
    if os.environ.get("ROOM_DEMO_EMPTY") == "1":
        return
    t.alarms = [{"id": "a1", "h": 7, "m": 0, "days": [0, 1, 2, 3, 4], "on": True},
                {"id": "a2", "h": 8, "m": 30, "days": [5, 6], "on": True},
                {"id": "a3", "h": 6, "m": 15, "days": [], "on": False}]
    t.timers = [{"id": "t1", "label": "Pasta", "total": 720.0, "ends": time.time() + 522}]
    today = dt.datetime.now().replace(second=0, microsecond=0)
    at = lambda days, h, m=0: (today + dt.timedelta(days=days)).replace(hour=h, minute=m).timestamp()
    t.reminders = [{"id": "r1", "text": "Water the plants", "due": at(0, 18), "done": False, "fired": True},
                   {"id": "r2", "text": "Call Mom", "due": at(0, 20), "done": False, "fired": True},
                   {"id": "r3", "text": "Order cat food", "due": at(1, 10), "done": False},
                   {"id": "r4", "text": "Pay electricity bill", "due": at(4, 11), "done": False},
                   {"id": "r5", "text": "Renew car insurance", "due": 0, "done": True}]
    t.shopping = [{"id": "s1", "text": "Milk", "done": False, "at": 1}, {"id": "s2", "text": "Eggs", "done": False, "at": 2},
                  {"id": "s3", "text": "Cat litter", "done": False, "at": 3}, {"id": "s4", "text": "Coffee beans", "done": False, "at": 4},
                  {"id": "s5", "text": "Dish soap", "done": False, "at": 5}, {"id": "s6", "text": "Bread", "done": True, "at": 6}]
    t._save = lambda: t.changed.emit()     # sample data isn't written to disk
    if os.environ.get("ROOM_DEMO_ALERT"):
        k = os.environ["ROOM_DEMO_ALERT"]
        t.alert = {"kind": k, "id": "r1" if k == "reminder" else "t1",
                   "title": "Time's up" if k == "timer" else "Water the plants" if k == "reminder" else "7:00 am",
                   "sub": "Pasta" if k == "timer" else "Reminder" if k == "reminder" else "Alarm", "at": time.time()}


WIFI = [
    {"ssid": "Jain Home 5G", "signal": 84, "secure": True, "active": True, "saved": True, "uuid": "u1"},
    {"ssid": "Jain Home", "signal": 71, "secure": True, "active": False, "saved": True, "uuid": "u2"},
    {"ssid": "Airtel_Xstream_4410", "signal": 52, "secure": True, "active": False, "saved": False, "uuid": ""},
    {"ssid": "Third Wave Coffee", "signal": 31, "secure": False, "active": False, "saved": False, "uuid": ""},
    {"ssid": "ACT-Fibernet-2207", "signal": 22, "secure": True, "active": False, "saved": False, "uuid": ""},
]
BLUETOOTH = [
    {"mac": "00:11:22:33:44:55", "name": "Marshall Emberton", "kind": "Speaker", "paired": True, "connected": True},
    {"mac": "00:11:22:33:44:56", "name": "JBL Flip 5", "kind": "Speaker", "paired": True, "connected": False},
    {"mac": "00:11:22:33:44:57", "name": "Sony WH-1000XM4", "kind": "Headphones", "paired": False, "connected": False},
]


# (checks) a made-up song's words, timed to the demo song's place (it starts at 84 s)
LYRICS = ["I left the porch light on for you", "the moths keep time the way you used to",
          "and every car that slows outside", "sounds like you're finally coming home", "so I stay up, I stay up",
          "I stay up for you", "the kettle's cold, the radio's low", "it plays the song we didn't know",
          "and every word of it is true", "I stay up for you"]


def lyrics() -> list:
    from .lyrics import hook
    t0, gap = 80.0, 4.8
    return [{"t": t0 + i * gap, "end": t0 + (i + 1) * gap, "text": l, "hook": hook(l)} for i, l in enumerate(LYRICS)]

# (checks) each room's presets, as room/lights.py makes them
for _r in ROOMS:
    _bed = any("bedside" in (l.get("name") or "").lower() for l in _r.get("lamps", []))
    _r["presets"] = [{"name": n, "about": a, "saved": False} for i, (n, a) in enumerate(
        [("Wind down", ""), ("Read", ""), ("Movie", ""), ("Wake up", "")] if _bed else [("Relax", ""), ("Read", ""), ("Movie", ""), ("Night", ""), ("Bright", "")])]

