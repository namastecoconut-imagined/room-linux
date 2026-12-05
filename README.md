# Room — Surface Pro 6 (Fedora)

The Room panel as a native Qt Quick app. The screens are drawn on the GPU, and the logic is in Python. It's the living-room version of the iPhone panel. It reads the same `config.json`, talks to the same WiZ bulbs over the local network, and uses the same Spotify login and calendar link.

## Set up (once)

1. **Touch.** Install the linux-surface kernel and `iptsd`, which fix jumpy touch and ghost touches. Follow the Fedora steps at https://github.com/linux-surface/linux-surface/wiki/Installation-and-Setup, then reboot.
2. **Battery.** In the Surface UEFI (hold volume-up while powering on), turn on **Battery Limit**. This caps the charge at 50% so the battery doesn't swell while the Surface is always plugged in.
3. **Config.** Copy `config.json` from the Mac (`Downloads/RoomPanel/config.json`) to `~/.config/room/config.json`
   (with `"anthropicKey"` and `"sarvamKey"` for the assistant). Keys live only there, never in this repo.
   Everyday settings are made on the panel instead (Settings → More settings): the cats, the 12/24-hour clock, when
   night is, how long before standby, the microphone, waking on a sound, AirPlay to the speaker, the speaker limit.
   Room keeps those in `~/.config/room/settings.json`; it never writes config.json, and what's set on the panel wins.
   **Display font:** the clock, big numbers and Alexa's words are set in Kasero when `~/.config/room/fonts/Kasero.otf`
   is there. It's a licensed font, so it isn't in this public repo; without it Room uses Instrument Serif, which ships here.
   **Room's voice:** the assistant speaks with Room's own Piper voice, `en_US-room-medium.onnx` and its `.onnx.json`
   in `~/.local/share/room/voices/`. It isn't in this public repo either; without it answers are shown, not spoken.
4. **Room — everything, in one go:**
   ```bash
   git clone https://github.com/namastecoconut-imagined/room-linux ~/room && bash ~/room/scripts/install.sh
   ```
   The panel, AirPlay ("Room"), Spotify Connect ("Room", asks for the Soloist key once), the voice assistant,
   never-suspend, the sound fixes, and the `room-update` / `room-kiosk` commands.
5. **Kiosk** (just the panel, no desktop; signs in by itself): `room-kiosk on`, restart. Back to GNOME: `room-kiosk off`.

What runs (all user services, the same under GNOME and in kiosk mode):

| service | what | log |
|---|---|---|
| `room` | the panel | `journalctl --user -u room -f` |
| `room-assistant` | "Alexa" (`assistant/`) | `journalctl --user -u room-assistant -f` |
| `room-airplay` | AirPlay receiver (shairport-sync) | `journalctl --user -u room-airplay -f` |
| `room-spotify` | Spotify Connect speaker (Soloist) | `journalctl --user -u room-spotify -f` |

Room itself doesn't restart on its own (a crash stays visible); the others do.
Versions are locked: `requirements.lock` (the panel) and `assistant/requirements.lock` (the assistant) — installs
and updates use exactly those. To change one, edit `requirements.txt`, test, and re-lock.

- Stop it: `systemctl --user stop room` · run it in a terminal: `cd ~/room && .venv/bin/python -m room`
- From the Mac: `ssh namastecoconut@room.local`

## Update

```bash
room-update
```

Pulls, installs the locked versions, keeps the fixes in place, restarts Room and the assistant.

Or on the panel: Settings → More settings → Updates → **Check for updates**. If there's something new it updates
straight away (the same room-update, run on its own so it carries on while Room restarts), then checks Room came back;
if it didn't, it goes back to the version before. The page shows what changed and how it went
(`~/.local/state/room/update.log` has the details).

## Work on it

```bash
ROOM_DEMO=1 ROOM_WINDOWED=1 .venv/bin/python -m room                  # sample data, in a window
ROOM_DEMO=1 ROOM_SCREEN=standby ROOM_SHOT=s.png .venv/bin/python -m room  # save a screenshot and quit
journalctl --user -u room -f                                          # live log
```

## What's where

| | |
|---|---|
| `qml/Scene.qml` | Home, the player, standby and a room as one scene: each piece glides to where the view puts it |
| `qml/Field.qml` + `shaders/field.frag` | the background: four soft lights in the cover's colours, drifting, swelling with sound (GPU shader) |
| `qml/StandbyWords.qml` | music standby's giant drifting words, blurred sideways |
| `room/alexa.py` · `room/alexalights.py` | lamps only Alexa reaches (the living room's bulbs and smart plugs): a lamp of `"type": "alexa"` in config.json, by its name in the Alexa app. One request reads them all (every minute, and after a change); a plug is on or off. The sign-in is kept in `~/.local/state/room/alexa/` (never in the repo); its library is `requirements-alexa.lock`. Try it alone: `python room/alexa.py` is not the way (the folder's own `calendar.py` gets in) — copy the file out, or use it through Room |
| `qml/RoomView.qml` · `qml/Sheet.qml` | one room's controls, with its four presets (from `~/.config/room/scenes.json`; tap to use, hold to keep the room as it is now: `~/.local/state/room/presets.json`) · the speakers and library sheets |
| `qml/ClockView.qml` | the Clock screen: next alarm, timers, alarms, the alarm editor sheet |
| `qml/WeatherView.qml` | the Weather screen: now, the rain to expect, the next 12 hours as one line, three days |
| `qml/ShoppingView.qml` | the Shopping list screen: what's to get large on a card, a box to type one in (the on-screen keyboard), the list beside it (tap to tick, hold to delete, "Clear got"); the assistant adds, ticks and reads it ("add milk to the list", "got the eggs", "what's on the list?"); kept in `~/.local/state/room/things.json` |
| `qml/RemindersView.qml` | the Reminders screen: the next one large on a card (Done · In 1 hour · Tomorrow), the rest beside it (tap to tick, hold to delete); new ones are asked for (the assistant) |
| `qml/SettingsView.qml` | the Settings screen: brightness, Wi-Fi (join with a password), Bluetooth, web browser / desktop / shut down (asks first); More settings (a sheet): the cats, clock & night, standby, sound, updates |
| `qml/Keyboard.qml` | the on-screen keyboard (the Wi-Fi password): rises when a text box is typed in, lifts the sheet above it |
| `qml/VolumeHud.qml` | the volume buttons' capsule |
| `qml/VoiceOverlay.qml` + `shaders/horizon.frag` | the assistant over the top band: the light line, your words, the answer, buttons under the line |
| `qml/VoiceCard.qml` · `qml/Words.qml` | the card beside an answer (weather, forecast, air, timer, music, schedule, alarm, lights) · words that come in one by one |
| `qml/Cats.qml` · `qml/Cat.qml` | the cats: where they can be on each screen and what they do next · one cat, drawn frame by frame |
| `assets/cats/` · `qml/catsdata.js` · `tools/cats/` | the cats' drawings (sprite sheets), where each drawing is, and the scripts that draw them |
| `room/update.py` · `scripts/ota.sh` | Settings → Updates: check GitHub, update, and go back if the new version doesn't start |
| `room/sleep.py` | screen off in a quiet room (or the power button), back on at a sound or a touch |
| `room/output.py` | music (AirPlay, the Surface's Spotify) to the Bluetooth speaker when one's connected; speaker levels |
| `room/mic.py` | how loud the room is (screen wake; while music plays, the background's swell) |
| `room/wiz.py` | WiZ bulbs (UDP 38899) |
| `room/wifi.py` · `room/bluetooth.py` | Wi-Fi through NetworkManager (`nmcli`) · Bluetooth through `bluetoothctl` |
| `room/spotify.py` | Spotify Web API (shares the iPhone panel's login) |
| `room/weather.py` · `room/calendar.py` | Open-Meteo, Google Calendar iCal (several, merged; add one with `room-calendar add`) |

Shaders are precompiled (`*.qsb`). After editing a `.frag`, recompile it:
`pyside6-qsb --glsl "100es,120,150" --hlsl 50 --msl 12 -o shaders/field.frag.qsb shaders/field.frag`

## The voice assistant

Its own program in `assistant/` (its own service, `room-assistant`; see `assistant/README.md`). Room shows it
(`qml/VoiceOverlay.qml`) and carries out what it decides (`room/voice.py`); if it isn't running, Room is unchanged.

## Room's sound

`room/mic.py` measures how loud the room is (the default mic, through pw-record) — loudness only, nothing is recognised
or kept. It brings the screen back at a sound, and while music plays the background's lights swell with it.
Settings → More settings → Sound turns it off. `room/output.py` keeps the Surface's own speakers at full underneath
the volume slider and puts music streams that were left turned down back to full when Room starts.

## Presets: what they do to the lights

A room has four presets — Relax, Read, Movie, Night — the buttons on Home's panel and at the bottom of the Room
screen, and the one set of scenes there is (the house-wide Scenes sheet went with the other rooms, 5 Dec 2026). They
are written down in `~/.config/room/scenes.json` (copy `scenes.example.json` there to start; Room reads it at start and
never writes it; without it, or for a room not in it, the built-in four apply): every lamp its own way, by the lamp's
name in config.json (`*` for any lamp not named; a lamp left out is off). Hold a preset on the screen to keep the room
as it is now in its place (`~/.local/state/room/presets.json`) — that wins over the file until the file's name changes.

A lamp is set with `on` (false = off), `level` 1–100, and `kelvin` 2200–6500 (2200 candle, 2700 warm, 4000 neutral,
6500 daylight) or `rgb`. A lamp on an Alexa plug only follows on and off. The assistant's "make it cosy" and the like
set the lights by mood (see `assistant/brain.py`), not through these presets.

### The Room screen

Every lamp is a row on the right: its name, what it is (a bulb and its level, or a smart plug — on or off, nothing
else), a bulb's line to drag, and a switch on every row. Tap names to pick lamps — one, several, "Pick all" — and the
controls on the left act on those; with none picked, on the whole room. Brightness is a line; warmth is a line from
candle to daylight (dim while a colour is on); the colour dots are the seven the bulbs are tuned for ("Match by eye"
tunes a lamp whose colour looks off). Presets at the bottom are the room's four from scenes.json.

A bulb that can't do colour temperature (the tripod lamp: a kelvin only dims it, 2200 K goes dark) gets its warm
whites as a colour instead: a `"Warm": [hue, strength]` entry for that lamp in `~/.local/state/room/colours.json`,
set by eye (hue 10, strength 0.7 there). Candle and warm go as that colour, neutral and daylight as kelvin; the screen
still reads the lamp as warm.

## Burn-in care

The Surface's LCD is old, so: everything drifts very slowly round a small loop (±6 px in use, ±28 px on standby), and
once a night (`"refreshAt": "04:00"`, `""` to turn it off) while on standby a minute of slow full-screen colour washes
exercises every pixel. A tap stops it.

## The cats

Bebo and Evan live on Room's screens, always on something real: the tops of the clock's numbers, the music card's
top, the forecast's curve, a list's lines, a sheet's top edge, the bottom edge of the screen (or just below it, about
to peek up). They breathe and blink, wash, yawn, knead, roll over, nap, walk and leap between edges, now and then
chase each other off the side of the screen, push the song's playhead along, nod to music, sit on the assistant's
line of light when it's up (ears up while it listens), swat the clock when the minute changes, race about when an
alarm goes off, and sleep at night, often curled up together. They play together: one stalks the other's tail and
pounces (then it's a chase), they rear up and box, they touch noses and one grooms the other. Every 20–30 minutes in
the daytime, on standby and Home, one comes right up to the glass, big, flops out across the bottom of the screen,
rolls belly up, and wanders off again. They never take a touch. Settings → More settings → Cats turns them off (not loaded at all) or keeps them awake
at night. To check them:
`ROOM_SCREEN=catsdayhome` / `catsdaystandby` (everything happens sooner).

## The pixel display

The 32 × 32 Bluetooth dot display is no longer run from the Surface (5 Dec 2026). Everything it did — the protocol,
the clock faces, art, timers, text, the assistant's faces, the link — lives on as its own package, `pixel`
(github.com/namastecoconut-imagined/pixel), ready for any device; its state file and library are the same shape as Room's were.

## Buttons and screen

- Power button: screen off; a sound or a touch brings it back. Hold it to power off.
- Volume buttons: the music's volume while something plays, else the speaker's.
- Both work whatever is in front (the web browser too): Room reads them from the hardware, once
  `scripts/buttons.sh` has run (`undo` takes it back).
- On standby, after 5 quiet minutes the backlight goes fully off — never while music plays on the Surface or through
  it (its speakers, or a speaker it sends to; not Spotify on the phone), and music starting there brings it back. While it's off, a small sound brings it back: anything slightly over the room's background, like a
  snap of the fingers. Settings → More settings → Sound sets how far over, in dB (10 unless set; lower wakes on smaller
  sounds); the log says once a minute how loud the loudest sound was, to set it by.
- In night hours (`nightStart`–`nightEnd`) standby is black, as on the tablet: the background's lights are out, the
  scenes still draw (their night skies) over black, the clock and the day's facts a shade dimmer. (`ROOM_SCREEN=sbnight`.)
- Settings → This panel: switch to the desktop, or shut down.
