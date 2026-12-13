import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import "scenesdata.js" as SceneData

// Room in the redesign (room-motion.html, HANDOFF.md): Home, the player, standby and the Room screen are one scene,
// so things travel between them rather than cutting — the song card grows into the player, the clock shrinks into
// the top bar, everything settles into standby. Each piece sits where its view puts it and glides there
// (cubic-bezier .22 1 .36 1: 0.85 s for moves, 0.7 s for fades, each piece 16 ms after the one before).
// Behind it all, the Field (the song's colours); over it, the vignette (Main). The Clock, Weather, Reminders and
// Settings screens (view "other") still have their own screens, over the Field.
//
// The touch screen doesn't answer between y 118 and 500 (Theme.deadA0 – deadB1): nothing tappable or draggable sits
// there — only the clock, the glance list, up next, the song's words. Laid out on the 1368 × 912 stage.
Item {
    id: sc
    width: 1368; height: 912
    property string view: "home"              // home · player · standby · room · other
    property string roomName: ""
    property real now: Date.now() / 1000
    property bool night: false
    property bool dayTime: true
    property bool musicFace: false            // standby with the music (Main: only while it's actually playing)
    property string sheet: ""                 // an open sheet: speakers · library
    property bool hush: false                 // the assistant is up: what's in the top band fades right back (to 8 %)
    readonly property real hk: hush ? 0.08 : 1
    signal openPlayer()
    signal openRoom(string name)
    signal openClock()
    signal openWeather()
    signal openReminders()
    signal openShopping()
    signal openSettings()
    signal goHome()

    // what's on screen: the view, a step behind it — so that coming off standby (waking) is known before anything
    // starts to move. Waking is choreographed: the clock glides to its place, standby's bits sink away, the
    // background warms up slowly and Home's pieces rise into place one after another, instead of all at once.
    property string cur: view
    property bool waking: false
    onViewChanged: {
        if (cur === "standby" && view !== "standby") { waking = true; wakeEnd.restart() }
        cur = view
    }
    Timer { id: wakeEnd; interval: 1900; onTriggered: sc.waking = false }
    readonly property bool hV: cur === "home"
    readonly property bool pV: cur === "player"
    readonly property bool sV: cur === "standby"
    readonly property bool rV: cur === "room"
    readonly property bool oV: cur === "other"
    readonly property bool cV: cur === "clock"
    readonly property bool wV: cur === "weather"
    readonly property bool remV: cur === "reminders"
    readonly property bool shopV: cur === "shopping"
    readonly property bool setV: cur === "settings"
    readonly property bool scV: cV || wV || remV || shopV || setV      // the redesigned screens (pass 2)
    readonly property bool menu: rV || oV

    // ---------------------------------------------------------------- what's playing
    readonly property var music: room.music
    readonly property bool exists: music.exists === true
    readonly property bool live: exists && !music.idle                    // Home's card shows the song
    readonly property bool m: sV ? musicFace : live                      // "music" for this view
    readonly property bool spotify: music.source !== "airplay"
    readonly property var field: music.field || ({})
    readonly property Item backdrop: bg              // the background (the cats step on its frames)
    // the song's place: after a seek, hold the new place until the player reports it (Spotify takes a second or two)
    property real seekTo: -1
    property real seekAt: 0
    // the song's place moves smoothly: while it's on screen and playing, its clock moves on with each step of the
    // background (which redraws the screen anyway) — not once a second in jumps, and not on a clock of its own: two
    // clocks out of step had the screen redrawn twice as often
    property real fineNow: 0
    readonly property bool fine: sc.visible && sc.music.playing === true && prog.opacity > 0
    Connections { target: bg; enabled: sc.fine; function onTicked() { sc.fineNow = Date.now() / 1000 } }
    readonly property real tNow: fine && fineNow > 0 && now - fineNow < 2 ? fineNow : now      // (the background paused: the plain clock)
    readonly property real livePos: exists ? Math.min(music.duration || 0, (music.position || 0) + (music.playing ? tNow - music.at : 0)) : 0
    readonly property real pos: seekTo >= 0 && tNow - seekAt < 4 && Math.abs(livePos - (seekTo + (music.playing ? tNow - seekAt : 0))) > 2
                                ? Math.min(music.duration || 0, seekTo + (music.playing ? tNow - seekAt : 0)) : livePos
    function seek(f) { var s = f * (music.duration || 0); seekTo = s; seekAt = tNow; room.seek(s) }
    function mmss(s) { s = Math.max(0, Math.round(s)); return Math.floor(s / 60) + ":" + Theme.two(s % 60) }

    // a new song: the old cover and words blur away (0.42 s), the new ones resolve in, one after another (90 ms)
    readonly property string songKey: exists ? (music.title || "") + "|" + (music.artist || "") : ""
    property string sTitle: ""
    property string sArtist: ""
    // with lyrics up, their label names the song (plain title · main artist — no "(feat. …)", "(from …)" or every
    // artist), so the card beside them on Home and music standby shows the album instead of saying it again
    readonly property string sTitleShort: (sTitle.replace(/\s*[\(\[][^\)\]]*[\)\]]/g, "").split(/\s+-\s+/)[0].trim()) || sTitle
    readonly property string sArtistMain: (sArtist.split(/\s*(?:,|&|\band\b|\bx\b|\bfeat\.?|\bft\.?|\bwith\b)\s*/i)[0].trim()) || sArtist
    readonly property string lyrLabel: (sTitleShort + " \u00b7 " + sArtistMain).toUpperCase()
    readonly property bool albumCard: lyrShown && (sV || hV)
    property string sAlbum: ""
    property string sArt: ""
    property real kCover: 1
    property real kSb: 1
    property real kTitle: 1
    property real kWords: 1
    function commitSong() {
        sTitle = music.title || ""; sArtist = music.artist || ""; sAlbum = music.album || ""; sArt = music.art || ""
        if (swipeWait) { swipeWait = false; swipeBack.stop(); slideIn(-swipeDir) }     // the new cover comes in from the other side
    }

    // the player's cover, swiped: it follows your finger; let go past 36 px and it flies off that way (the song
    // skips), and the next cover slides in from the other side once the player has moved on (or the same one comes
    // back after 3 s if it didn't)
    property real swipeX: 0
    property real swipeO: 1
    property int swipeDir: 0
    property bool swipeWait: false
    readonly property bool swiping: swipeWait || flyOut.running || slideInA.running || swipeX !== 0
    function flyAway(dir) {
        swipeDir = dir; slideInA.stop()
        flyOut.to = dir * (cover.width + 160); flyOut.start(); fadeOut.start()
        if (dir < 0) room.next(); else room.previous()
        swipeWait = true; swipeBack.restart()
    }
    function slideIn(from) {
        flyOut.stop(); fadeOut.stop()
        swipeX = from * cover.width * 0.45; swipeO = 0
        slideInA.restart()
    }
    function swipeReset() { swipeWait = false; swipeBack.stop(); flyOut.stop(); fadeOut.stop(); slideInA.stop(); swipeX = 0; swipeO = 1 }
    onPVChanged: if (!pV) swipeReset()
    NumberAnimation { id: flyOut; target: sc; property: "swipeX"; duration: 260; easing.type: Easing.InCubic }
    NumberAnimation { id: fadeOut; target: sc; property: "swipeO"; to: 0; duration: 260; easing.type: Easing.InQuad }
    ParallelAnimation {
        id: slideInA
        NumberAnimation { target: sc; property: "swipeX"; to: 0; duration: 560; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease }
        NumberAnimation { target: sc; property: "swipeO"; to: 1; duration: 420; easing.type: Easing.OutQuad }
    }
    NumberAnimation { id: springBack; target: sc; property: "swipeX"; to: 0; duration: 380; easing.type: Easing.OutBack }
    Timer { id: swipeBack; interval: 3000; onTriggered: { sc.swipeWait = false; sc.slideIn(sc.swipeDir) } }
    onSongKeyChanged: if (sTitle === "" && sArtist === "") commitSong(); else if (songKey !== "") swap.restart()
    Connections { target: sc; function onMusicChanged() { if (!swap.running && sc.songKey !== "" && (sc.music.art || "") !== sc.sArt) sc.sArt = sc.music.art || "" } }
    Component.onCompleted: { commitSong(); if (scn && scnId === "") scnStart() }
    component In: NumberAnimation { to: 1; duration: Theme.fadeMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease }
    SequentialAnimation {
        id: swap
        NumberAnimation { target: sc; properties: "kCover,kSb,kTitle,kWords"; to: 0; duration: 420; easing.type: Easing.InQuad }
        ScriptAction { script: sc.commitSong() }
        ParallelAnimation {
            In { target: sc; property: "kCover" }
            SequentialAnimation { PauseAnimation { duration: 90 } In { target: sc; property: "kSb" } }
            SequentialAnimation { PauseAnimation { duration: 180 } In { target: sc; property: "kTitle" } }
            SequentialAnimation { PauseAnimation { duration: 270 } In { target: sc; property: "kWords" } }
        }
    }

    // ---------------------------------------------------------------- the song's words (Lyrics.qml, room/lyrics.py)
    // Shown while they're on (the Lyrics switch, kept in settings) and the song has timed lyrics: on music standby in
    // place of the drifting words, in the player and on Home over the cover. Off, or a song without them: the screens
    // exactly as they were.
    readonly property var lyr: room.lyrics || ({})
    readonly property bool lyrOn: room.panel.lyrics !== false
    readonly property bool hasLyr: lyr.state === "ok" && lyr.key === songKey && songKey !== "" && (lyr.lines || []).length > 0
    readonly property bool lyrShown: lyrOn && hasLyr
    // the hook's colour: the cover's own (its most colourful), lifted to a soft tint that reads on the dark field
    readonly property color lyrInk: {
        var a = music.rgb
        if (!a || a.length !== 3) return "#f4eee6"
        var c = Qt.rgba(a[0] / 255, a[1] / 255, a[2] / 255, 1)
        if (c.hslHue < 0 || c.hslSaturation < 0.12) return "#f4eee6"
        return Qt.hsla(c.hslHue, Math.min(1, c.hslSaturation * 1.1 + 0.2), 0.8, 1)
    }
    // the script behind the lyrics (LyricsBackdrop): of the cover's own colours, the one that stands out most from
    // the background it's drawn on (a hue far from the field's base, and colourful), made strong — as the reference's red
    // on its pale page. (The cover's single most colourful one was often the background's own: purple on purple.)
    readonly property color lyrInkStrong: {
        var cols = (field.cols || []).slice(), b = field.base
        if (music.rgb && music.rgb.length === 3) cols.push(music.rgb)
        var base = b && b.length === 3 ? Qt.rgba(b[0] / 255, b[1] / 255, b[2] / 255, 1) : Qt.rgba(0.3, 0.15, 0.4, 1)
        var bh = base.hslHue < 0 ? 0 : base.hslHue, best = null, score = -1
        cols.forEach(function (a) {
            var c = Qt.rgba(a[0] / 255, a[1] / 255, a[2] / 255, 1)
            if (c.hslHue < 0 || c.hslSaturation < 0.15) return
            var dh = Math.abs(c.hslHue - bh); dh = Math.min(dh, 1 - dh)          // 0 … 0.5 round the colour wheel
            var sc_ = dh * 2 * (0.4 + c.hslSaturation)
            if (sc_ > score) { score = sc_; best = c }
        })
        if (best && score >= 0.12) return Qt.hsla(best.hslHue, Math.min(1, best.hslSaturation * 1.1 + 0.3), 0.62, 1)
        // nothing far from the background's colour: the cover's most colourful one, made light (it stands out by
        // being bright, not by its colour); a grey cover: the reference's red
        var vivid = null
        cols.forEach(function (a) { var c = Qt.rgba(a[0] / 255, a[1] / 255, a[2] / 255, 1)
                                    if (c.hslHue >= 0 && c.hslSaturation >= 0.15 && (!vivid || c.hslSaturation > vivid.hslSaturation)) vivid = c })
        return vivid ? Qt.hsla(vivid.hslHue, Math.min(1, vivid.hslSaturation + 0.25), 0.8, 1) : "#ff6a5c"
    }
    function lyrToggle() { room.setPanel("lyrics", !lyrOn) }
    // Lyrics on or off: the word, white and underlined by hand in the hook's colour while on, grey while off
    component LyrSwitch: Tap {
        id: lsw
        property real size: 15
        width: lsl.implicitWidth + 20; height: 44
        onTapped: sc.lyrToggle()
        property real drawn: sc.lyrOn ? 1 : 0
        Behavior on drawn { NumberAnimation { duration: 450; easing.type: Easing.OutCubic } }
        Mono { id: lsl; anchors.centerIn: parent; size: lsw.size; text: "Lyrics"; color: sc.lyrOn ? "white" : Theme.w42
               Behavior on color { ColorAnimation { duration: 300 } } }
        Item {
            x: lsl.x - 4; y: lsl.y + lsl.height - 2; width: lsl.width + 10; height: 12
            visible: lsw.drawn > 0.01
            layer.enabled: lsw.drawn < 1
            layer.effect: ShaderEffect { property real u: lsw.drawn; property real soft: 0.12; property real lean: 0; property real flip: 0; fragmentShader: shaderDir + "wipe.frag.qsb" }
            Shape {
                id: lus
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: sc.lyrInk; strokeWidth: 1.6; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                    startX: 2; startY: 8
                    PathCubic { x: lus.width - 2; y: 4; control1X: lus.width * 0.3; control1Y: 2; control2X: lus.width * 0.7; control2Y: 9 }
                }
            }
        }
    }

    // ---------------------------------------------------------------- what's going on (only what's real)
    readonly property var wx: room.weather
    readonly property var things: room.things
    readonly property var timers: (things.timers || []).filter(function (t) { return !t.done })
    readonly property var due: (things.reminders || []).filter(function (r) { return !r.done && (r.today || r.dueNow) })
    // none due today: the rest still to do (soonest first, then those with no time)
    readonly property var openRem: (things.reminders || []).filter(function (r) { return !r.done })
    readonly property var toGet: (things.shopping || []).filter(function (i) { return !i.done })
    readonly property var nextAlarm: things.nextAlarm || ({})
    readonly property var ev: room.events || []
    readonly property var rooms: room.rooms || []
    readonly property var lit: rooms.filter(function (r) { return r.on > 0 })
    readonly property var date: new Date(now * 1000)
    readonly property string wxLine: {
        if (!wx || wx.ok !== true) return ""
        var r = Theme.rainAt(wx.hours)
        return (wx.t !== undefined ? wx.t + "° " : "") + (wx.d || "").toLowerCase()
               + (r >= 0 ? " · rain at " + Theme.hourText(wx.hours[r].h, room.clock24) : "")
    }
    readonly property string alarmText: nextAlarm.h !== undefined
        ? Theme.hm(nextAlarm.h, nextAlarm.m, room.clock24) + (room.clock24 ? "" : " " + Theme.ampm(nextAlarm.h, false)) : ""
    function dueTime(r) { var w = r.when || ""; var i = w.indexOf(" · "); return i >= 0 ? w.slice(i + 3) : w }
    // everything worth showing, in this order (room-motion.html facts())
    readonly property var facts: {
        var f = []
        if (timers.length) { var t = timers[0]; f.push({ k: "timer", label: "Timer" + (t.label ? " · " + t.label : ""), val: Theme.countdown(t.left), bar: t.total > 0 ? 1 - t.left / t.total : 0 }) }
        if (wxLine) f.push({ k: "wx", label: "Weather", val: wxLine })
        if (ev.length) f.push({ k: "next", label: "Next · " + ev[0].when, val: ev[0].title, sub: ev.length > 1 ? "Then " + ev[1].title + ", " + ev[1].when : (ev[0].extra || "") })
        if (alarmText) f.push({ k: "alarm", label: "Alarm", val: alarmText, sub: nextAlarm.in ? "In " + nextAlarm.in : "" })
        if (due.length) f.push({ k: "rem", label: "Reminders", val: due.length + " today", sub: due[0].text + (dueTime(due[0]) ? " · " + dueTime(due[0]) : "") })
        else if (openRem.length) f.push({ k: "rem", label: "Reminders", val: openRem.length + " to do", sub: openRem[0].text + (openRem[0].when ? " · " + openRem[0].when : "") })
        if (toGet.length) f.push({ k: "shop", label: "Shopping", val: toGet.length + " to get", sub: toGet.slice(0, 3).map(function (i) { return i.text }).join(" · ") + (toGet.length > 3 ? " …" : "") })
        if (rooms.length) f.push({ k: "lights", label: "Lights", val: lit.length ? lit.length + (lit.length === 1 ? " room on" : " rooms on") : "All off",
                                   sub: lit.map(function (r) { return Theme.shortName(r.name) + " " + r.level }).join(" · ") })
        return f
    }
    readonly property var glance: {
        var g = [{ k: "date", kind: "date", text: Qt.formatDate(date, "dddd, d MMM") }]
        facts.forEach(function (f) {
            if (f.k === "lights") return
            if (f.k === "timer") g.push({ k: "timer", kind: "timer", text: f.label + " · " + f.val, bar: f.bar })
            else if (f.k === "wx") return                 // (the weather has its own picture below)
            else if (f.k === "next") g.push({ k: "next", text: "Next · " + f.val + " " + ev[0].when })
            else if (f.k === "alarm") g.push({ k: "alarm", text: "Alarm · " + f.val })
            else if (f.k === "rem") g.push({ k: "rem", text: due.length ? due.length + (due.length === 1 ? " reminder today" : " reminders today")
                                                                        : "Reminder · " + openRem[0].text + (openRem[0].when ? " · " + openRem[0].when : "") })
            else if (f.k === "shop") g.push({ k: "shop", text: "Shopping · " + f.val })
        })
        return g
    }

    // ---------------------------------------------------------------- the background
    readonly property real lift: m && !menu && field.lum !== undefined ? Math.max(0, Math.min(0.4, (field.lum - 0.22) * 1.2)) : 0
    readonly property var curRoom: {
        for (var i = 0; i < rooms.length; i++) if (rooms[i].name === roomName) return rooms[i]
        return null
    }
    Field {
        id: bg
        soft: sc.waking
        cover: sc.field
        mode: sc.rV ? "room" : sc.wV ? "weather" : sc.m ? "music" : "idle"
        playing: sc.m && !sc.rV && sc.music.playing === true
        roomColour: roomV.light
        roomOn: sc.curRoom && sc.curRoom.on > 0 ? sc.curRoom.level / 100 : 0
        k: sc.sV ? 0.75 : 1
        lightA: sc.rV ? (sc.curRoom && sc.curRoom.on > 0 ? 0.8 : 0.2) : sc.sV ? 0.9 : 0.95
        // standby: darker overall, so its lights must differ more from the base to keep their movement visible;
        // a bright cover dims standby further (the words are light)
        pop: sc.sV ? 1.8 : sc.wV ? 1.0 : 1.45          // (the sky is a set palette: as designed)
        // night hours (config nightStart–nightEnd): standby goes black, as the tablet's did — the lights out, the
        // scenes still drawn (their night skies) over black
        dim: sc.sV ? (sc.night ? 1 : 0.35 + 0.5 * sc.lift) : sc.wV ? 0.1 : sc.pV || sc.scV ? Math.max(0.1, sc.lift) : sc.oV ? 0.3 : sc.lift
        fps: sc.sV ? (sc.night ? 8 : sc.dayTime ? 12 : 10) : 20
        external: sc.sV && sc.musicFace && words.opacity > 0.002      // music standby: in step with the words (30 a second)
        glassRect: card.opacity > 0.01 ? Qt.rect(card.x, card.y, card.width, card.height) : Qt.rect(0, 0, 0, 0)
        glassA: card.opacity
    }

    // ================================================================= standby scenes (HANDOFF.md, tools/scenes)
    // Standby without music: a pen-line scene draws itself on, the time and the statuses sit in the place it leaves
    // for them, and the cats live in it. Four scenes, shuffled, each shown once before any repeats (never the same
    // twice running); the sky follows the hour. A change every 5 minutes — every 30 at night in a quiet room: the
    // cats go (1.5 s), the scene rubs out (0.6 s), the time and statuses travel (1 s), the next draws on (6 s, 10 at
    // night), the cats come back. It waits while an alert or the assistant is up, or a timer's in its last minute.
    // A fresh one as standby starts and when the screen comes back on. Off (Settings · Cats), or the cats off:
    // standby exactly as it was. The drawing itself: SceneArt.qml (two of them: the one showing, the next one loading).
    readonly property var scnL: SceneData.layout
    readonly property bool scenesOn: room.cats && room.panel.standbyScenes !== false
    readonly property bool scn: sV && !m && scenesOn                  // (at night too: the scenes' night skies over black)
    property string scnId: ""                 // the scene the time and statuses are placed for
    property int scnSlot: 0                   // which SceneArt is showing
    property string scnKeyA: ""
    property string scnKeyB: ""
    readonly property string scnKey: scnSlot === 0 ? scnKeyA : scnKeyB     // the scene and sky showing
    readonly property Item scnArt: scnSlot === 0 ? artA : artB
    property real scnNow: 0                   // how much of it is drawn (build units)
    property real scnFade: 0.5                // a fill's fade, in build units at this pace
    property real scnClock: 0                 // the scenery's movements' clock (seconds), stepped with the background
    property bool scnReady: false             // drawn: the cats come (Cats.qml)
    property bool scnAway: false              // the cats go (a change)
    property bool scnSnap: false              // …at once (the screen was off: nothing to see them go)
    property bool scnBack: false              // they come back from a change (up from below) rather than just appear
    property real scnDue: 0
    property var scnBag: []
    property string scnStage: ""              // leave · rub · travel · draw · out ("" resting)
    property real scnAt: 0                    // when the stage began
    property string scnNext: ""
    property real scnFrom: 0
    property real scnEnd: 1                   // the build's end (units), and how long its draw takes (s)
    property real scnDraw: 6
    readonly property var scnInfo: { for (var i = 0; i < scnL.scenes.length; i++) if (scnL.scenes[i].id === scnId) return scnL.scenes[i]; return null }
    readonly property bool scnBlock: scn && scnInfo !== null
    readonly property var scnTime: scnInfo ? scnInfo.time : ({ x: 52, y: 150, size: 320, cols: 5 })
    readonly property real scnK: scnTime.size / 250                                  // the clock's scale (a 250 px serif)
    readonly property real scnTop: scnTime.base !== undefined ? scnTime.base - (clockT.shift + clockT.baselineOffset) * scnK : scnTime.y
    readonly property real scnFacts: scnTop + scnTime.size + 14 + 56 + 20             // the statuses' top
    // (checks) ROOM_SCREEN=sb-<scene>-<sky>[-<% drawn>][-toys]: that scene, drawn that far, and held there (-toys: the
    // cats playing with its things nearly every time they think); sbdemo: changing
    // every 12 s; sbtour (scripts/scene-tour.sh): the four in order, 20 s each once drawn
    readonly property var scnFixed: startScreen.indexOf("sb-") === 0 ? startScreen.split("-") : null
    function scnSky() {
        if (scnFixed) return scnFixed[2]
        var h = date.getHours()
        return night ? "night" : h >= 6 && h < 18 ? "day" : "eve"
    }
    property int scnTour: 0
    function scnPick() {
        if (scnFixed) return scnFixed[1]
        if (startScreen === "sbtour") return scnL.scenes[scnTour++ % scnL.scenes.length].id     // (scene-tour.sh: in order)
        var b = scnBag.slice()
        if (!b.length) {
            b = scnL.scenes.map(function (e) { return e.id })
            for (var i = b.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)), t = b[i]; b[i] = b[j]; b[j] = t }
            if (b[b.length - 1] === scnId) b.unshift(b.pop())          // (never the same one twice running)
        }
        var n = b.pop(); scnBag = b
        return n
    }
    // how long until the next: 5 minutes, or 30 at night with nothing heard in the room for 5 minutes
    function scnPace() {
        if (startScreen === "sbdemo") return 12                       // (checks: every 12 s)
        if (startScreen === "sbtour") return 20                       // (scene-tour.sh)
        var e = scnL.changeEverySeconds
        return night && room.soundAgo() > 300 ? e.night : e.day
    }
    readonly property bool scnHold: hush || (room.alert && room.alert.kind !== undefined)
                                    || (timers.length > 0 && timers[0].left > 0 && timers[0].left <= 60)
    function scnGo(stage) { scnStage = stage; scnAt = Date.now() / 1000; if (stage !== "") scnStep() }
    // a scene to come: into the slot that isn't showing (its pictures start loading)
    function scnLoad(id) {
        scnNext = id
        var key = id + "-" + scnSky()
        if (scnSlot === 0) scnKeyB = key; else scnKeyA = key
    }
    function scnSwap() {                       // the loaded one shows; the other is let go (its memory freed)
        scnSlot = 1 - scnSlot
        if (scnSlot === 0) scnKeyB = ""; else scnKeyA = ""
        scnId = scnNext
        if (!windowed) console.log("[room] standby scene: " + scnKey)        // (the journal; scene-tour.sh follows it)
        var man = SceneData.baked[scnKey], sky = scnKey.split("-")[1]
        var k = scnL.drawSeconds[sky] / man.total                                       // seconds per build unit
        scnEnd = Math.max(man.lineEnd, man.fillLast + 0.9 / k)
        scnDraw = scnEnd * k
        scnFade = 0.9 / k
    }
    function scnStart() {                 // standby starting, the screen back on: a fresh one, drawn at once
        scnStage = ""; scnAway = true; scnSnap = true; scnReady = false; scnBack = false
        scnNow = 0
        scnLoad(scnPick()); scnSwap()
        scnGo("travel")
    }
    function scnChange() {                     // the next one: the cats go first
        scnAway = true; scnSnap = false; scnReady = false; scnBack = true
        scnLoad(scnPick())
        scnGo("leave")
    }
    function scnStep() {
        var e = Date.now() / 1000 - scnAt, c = scnL.change
        if (scnStage === "leave") { if (e >= c.catsLeave) { scnFrom = scnNow; scnGo("rub") } }
        else if (scnStage === "rub" || scnStage === "out") {
            var f = Math.min(1, e / c.rubOut)
            scnNow = scnFrom * (1 - f * f)
            if (f >= 1) {
                if (scnStage === "out") { scnKeyA = ""; scnKeyB = ""; scnId = ""; scnGo("") }
                else { scnSwap(); scnGo("travel") }
            }
        } else if (scnStage === "travel") {
            // the time and statuses on their way (1 s); the new pictures in (or, at worst, 4 s on without them)
            if (scnFixed || (e >= c.timeTravels && (scnArt.ready || e > 4))) scnGo("draw")
        } else if (scnStage === "draw") {
            var g = scnFixed ? (scnFixed.length > 3 && !isNaN(Number(scnFixed[3])) ? Number(scnFixed[3]) / 100 : 1) : Math.min(1, e / scnDraw)
            scnNow = g * scnEnd
            if (g >= 1 || scnFixed) {
                scnGo("")
                scnDue = Date.now() / 1000 + scnPace()
                scnAway = false; scnReady = true
            }
        }
    }
    Timer { interval: 33; repeat: true; running: sc.scnStage !== ""; onTriggered: sc.scnStep() }     // 30 a second, only while it moves
    onScnChanged: {
        if (scn) scnStart()
        else if (scnId !== "") { scnAway = false; scnReady = false; scnFrom = scnNow; scnGo("out") }   // waking: it rubs out as the clock goes
    }
    Connections {
        target: room
        // the screen off: nothing drawn; back on: a fresh scene straight away
        function onAsleepChanged() { if (!sc.scn) return; if (room.asleep) { sc.scnStage = ""; sc.scnNow = 0; sc.scnReady = false; sc.scnAway = true; sc.scnSnap = true } else sc.scnStart() }
    }
    onNowChanged: if (scn && scnStage === "" && scnReady && !scnFixed && Date.now() / 1000 >= scnDue && !scnHold && !room.asleep) scnChange()
    Connections { target: bg; enabled: sc.scnNow > 0; function onTicked() { sc.scnClock = Date.now() / 1000 % 100000 } }
    SceneArt { id: artA; weather: (room.weather || {}).d || ""; key: sc.scnKeyA; now: sc.scnSlot === 0 ? sc.scnNow : 0; fadeU: sc.scnFade; t: sc.scnClock }
    SceneArt { id: artB; weather: (room.weather || {}).d || ""; key: sc.scnKeyB; now: sc.scnSlot === 1 ? sc.scnNow : 0; fadeU: sc.scnFade; t: sc.scnClock }

    // ---------------------------------------------------------------- the pieces
    component Mover: Item {
        id: mv
        property int order: 0
        property int wake: 3            // waking: when it arrives (0 first), each step 60 ms after the last
        transformOrigin: Item.TopLeft
        visible: opacity > 0.002
        // waking, what arrives rises as it fades in (and what leaves sinks as it fades out)
        transform: Translate { y: sc.waking ? (1 - mv.opacity) * 22 : 0 }
        readonly property int mDur: sc.waking ? 1000 : Theme.moveMs
        readonly property var mEase: sc.waking ? Theme.easeSoft : Theme.ease
        readonly property int mWait: sc.waking ? 0 : mv.order * 16
        Behavior on x { SequentialAnimation { PauseAnimation { duration: mv.mWait } NumberAnimation { duration: mv.mDur; easing.type: Easing.BezierSpline; easing.bezierCurve: mv.mEase } } }
        Behavior on y { SequentialAnimation { PauseAnimation { duration: mv.mWait } NumberAnimation { duration: mv.mDur; easing.type: Easing.BezierSpline; easing.bezierCurve: mv.mEase } } }
        Behavior on width { SequentialAnimation { PauseAnimation { duration: mv.mWait } NumberAnimation { duration: mv.mDur; easing.type: Easing.BezierSpline; easing.bezierCurve: mv.mEase } } }
        Behavior on height { SequentialAnimation { PauseAnimation { duration: mv.mWait } NumberAnimation { duration: mv.mDur; easing.type: Easing.BezierSpline; easing.bezierCurve: mv.mEase } } }
        Behavior on scale { SequentialAnimation { PauseAnimation { duration: mv.mWait } NumberAnimation { duration: mv.mDur; easing.type: Easing.BezierSpline; easing.bezierCurve: mv.mEase } } }
        // waking: what arrives waits its turn and fades in over 0.8 s; what leaves goes quickly (0.32 s)
        Behavior on opacity {
            id: fade
            SequentialAnimation {
                PauseAnimation { duration: !sc.waking ? mv.order * 16 : fade.targetValue > mv.opacity ? 140 + mv.wake * 60 : 0 }
                NumberAnimation {
                    duration: !sc.waking ? Theme.fadeMs : fade.targetValue > mv.opacity ? 800 : 320
                    easing.type: Easing.BezierSpline; easing.bezierCurve: sc.waking ? [0.33, 0, 0.2, 1, 1, 1] : Theme.ease
                }
            }
        }
    }
    // something you press: shrinks a touch (0.94) while pressed
    component Tap: Press { pressScale: 0.94 }
    component Btn: Tap {
        id: b
        property alias text: lb.text
        property color ink: Theme.w62
        width: lb.implicitWidth + 16; height: 44
        Mono { id: lb; anchors.centerIn: parent; color: b.ink }
    }
    // Settings, top right: the icon and the word in an outlined pill, and a touch area well past it — up to the
    // screen's top edge, out to its right edge and down to just above the band that doesn't feel touch (the corner
    // was easy to miss with a 40 px icon alone)
    component SetBtn: Press {
        pressScale: 0.95
        width: setR.implicitWidth + 32; height: 44
        reachLeft: 6; reachRight: 44; reachTop: 40; reachBottom: 40          // (a little past the edges: the picture drifts ±6 px)
        onTapped: sc.openSettings()
        Rectangle { anchors.fill: parent; radius: 9; color: "transparent"; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.24) }
        Row {
            id: setR
            anchors.centerIn: parent; spacing: 9
            Icon { anchors.verticalCenter: parent.verticalCenter; name: "set"; size: 18; color: "white" }
            Mono { anchors.verticalCenter: parent.verticalCenter; text: "Settings"; color: "white" }
        }
    }

    // ================================================================= Home's song card (it grows into the player)
    Mover {
        id: card
        order: 1
        wake: 1
        x: sc.pV ? 44 : 690; y: sc.pV ? 140 : 128
        width: sc.pV ? 1280 : 420; height: sc.pV ? 730 : 740
        opacity: sc.hV || sc.pV ? 1 : 0
        Pane { anchors.fill: parent }
        MouseArea { anchors.fill: parent; enabled: sc.hV && sc.live; onClicked: sc.openPlayer() }
    }
    Mover {
        id: cover
        order: 2
        wake: 1
        x: sc.pV ? 72 : 706; y: sc.pV ? 168 : 144
        width: sc.pV ? 674 : 388; height: sc.pV ? 674 : 388     // (not "height: width": that would chase the moving width and lag)
        opacity: ((sc.hV && sc.m) || sc.pV ? sc.kCover : 0) * sc.hk
        // a new song's blur (not while a swipe carries the cover past its edges: the blur would clip it)
        layer.enabled: sc.kCover < 0.999 && !sc.swiping
        layer.effect: MultiEffect { blurEnabled: true; blur: 1 - sc.kCover; blurMax: 32 }
        Item {
            anchors.fill: parent
            opacity: sc.swipeO
            scale: coverTap.dip
            transform: Translate { x: sc.swipeX }
            RectangularShadow { anchors.fill: parent; offset.y: 24; blur: 50; spread: -14; radius: 14; color: Qt.rgba(0, 0, 0, 0.6) }
            Art {
                anchors.fill: parent; radius: 14
                source: sc.sArt; rgb: sc.music.rgb || [201, 185, 163]; rgb2: sc.music.rgb2 || [44, 40, 34]
                // under the lyrics: the cover blurred right down and a little darker, so the words read on any cover
                layer.enabled: coverLyr.opacity > 0.01
                layer.effect: MultiEffect { blurEnabled: true; blur: coverLyr.opacity; blurMax: 64; brightness: -0.1 * coverLyr.opacity }
            }
            // the lyric sheet over the whole cover (laid out for the player's 674 px cover; Home's is the same,
            // smaller), the cover darkened a little more toward the bottom so the words read on any cover
            Item {
                id: coverLyr
                anchors.fill: parent
                readonly property bool on: (sc.hV || sc.pV) && sc.lyrShown
                opacity: on ? 1 : 0
                visible: opacity > 0.01
                Behavior on opacity { NumberAnimation { duration: Theme.fadeMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                Rectangle {
                    anchors.fill: parent; radius: 14
                    gradient: Gradient {
                        GradientStop { position: 0.0; color: Qt.rgba(14 / 255, 6 / 255, 22 / 255, 0.12) }
                        GradientStop { position: 1.0; color: Qt.rgba(14 / 255, 6 / 255, 22 / 255, 0.62) }
                    }
                }
                Item {
                    anchors.fill: parent; clip: true
                    LyricsBackdrop {
                        width: 674; height: 674
                        transformOrigin: Item.TopLeft; scale: parent.width / 674
                        lines: coverLyr.visible ? sc.lyr.lines : []
                        pos: sc.pos - (room.lyricsLag || 0); ink: sc.lyrInkStrong; big: false
                        label: sc.lyrLabel
                    }
                }
            }
        }
        // the player's cover: tap to play / pause; swipe sideways to skip — it follows your finger (its lower part:
        // the screen answers there)
        MouseArea {
            anchors.fill: parent; enabled: sc.pV && sc.exists
            preventStealing: true
            property real x0: 0
            onPressed: (e) => { x0 = e.x; coverTap.press(); if (!sc.swipeWait) { sc.swipeReset(); springBack.stop() } }
            onPositionChanged: (e) => { if (!sc.swipeWait) sc.swipeX = (e.x - x0) * 0.9 }
            onReleased: (e) => {
                var dx = e.x - x0
                coverTap.release()
                if (sc.swipeWait) return
                if (Math.abs(dx) > 36) sc.flyAway(dx < 0 ? -1 : 1)
                else { springBack.start(); if (Math.abs(dx) < 20) room.playPause() }
            }
            onCanceled: { coverTap.release(); if (!sc.swipeWait) springBack.start() }
        }
        // a tap on the cover shows like any button's: it dips and springs back
        QtObject {
            id: coverTap
            property real dip: 1
            property real t0: 0
            function press() { t0 = Date.now(); cUp.stop(); cDown.restart() }
            function release() { cDown.stop(); cUp.restart() }
        }
        NumberAnimation { id: cDown; target: coverTap; property: "dip"; to: 0.97; duration: 90; easing.type: Easing.OutQuad }
        NumberAnimation { id: cUp; target: coverTap; property: "dip"; to: 1; duration: 380; easing.type: Easing.OutBack; easing.overshoot: 2 }
    }
    Mover {
        id: title
        order: 3
        wake: 2
        x: sc.pV ? 790 : sc.sV ? 236 : 722; y: sc.pV ? 170 : sc.sV ? 722 : 556
        scale: sc.pV ? 2.2 : 1
        // (Home: room for the arrow beside it; music standby with lyrics: for the Lyrics switch at the line's end —
        // a long title or artist ran under it)
        width: sc.pV ? 232 : sc.sV ? (sc.hasLyr ? 756 - sbLsw.width - 16 - 236 : 560) : 312; height: tc.height
        opacity: (sc.hV || sc.pV || (sc.sV && sc.m) ? sc.kTitle : 0) * sc.hk
        layer.enabled: sc.kTitle < 0.999
        layer.effect: MultiEffect { blurEnabled: true; blur: 1 - sc.kTitle; blurMax: 32 }
        Column {
            id: tc
            width: parent.width
            // 30 px on 36 px lines (line-height 1.2), the type centred in each line as the design has it
            T { width: parent.width; height: 36; verticalAlignment: Text.AlignVCenter; text: sc.albumCard ? (sc.sAlbum || sc.sTitle) : sc.live || sc.sV ? sc.sTitle : "Nothing playing"; font.pixelSize: 30; color: "white" }
            T { width: parent.width; height: 36; verticalAlignment: Text.AlignVCenter; text: sc.albumCard ? "" : sc.live || sc.sV ? sc.sArtist : "Pick up where you left off"; font.pixelSize: 30; color: Theme.w62 }
        }
    }
    // Home: an arrow beside the title that opens the player. The cover above sits where the screen doesn't answer
    // touch (y 118–500), so tapping it did nothing; this says where to tap instead (the title opens it too)
    Mover {
        id: openArrow
        order: 3
        wake: 2
        x: 1110 - 18 - 52; y: 556 + 36 - 26; width: 52; height: 52
        opacity: (sc.hV && sc.live ? 1 : 0) * sc.hk
        Tap {
            anchors.fill: parent
            onTapped: sc.openPlayer()
            Rectangle {
                anchors.fill: parent; radius: width / 2
                color: Qt.rgba(1, 1, 1, 0.14)
                border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.3)
            }
            Icon { anchors.centerIn: parent; name: "open"; size: 24; color: "white" }
        }
    }
    // where it's playing: on Home just the words (a target that small isn't worth aiming at); in the player a proper
    // button beside the volume (where it plays, how loud), for choosing the speaker (Spotify only)
    Mover {
        id: meta
        order: 4
        wake: 3
        x: sc.pV ? 792 : 722; y: sc.pV ? 660 : 632
        width: 360; height: sc.pV ? 44 : 30
        opacity: (sc.hV || sc.pV) && sc.live ? 1 : 0
        // what the volume leaves it, beside it in the player: the speaker button (Spotify), or just "AirPlay" (the two
        // overlapped when AirPlay was playing)
        readonly property real room_: sc.pV && sc.live ? spk.width + 28 : 0
        Tap {
            id: spk
            enabled: sc.pV && sc.spotify
            width: Math.min(260, spkL.implicitWidth + (sc.pV && sc.spotify ? 36 : 0)); height: parent.height
            onTapped: { room.refreshDevices(); sc.sheet = "speakers" }
            Rectangle {
                anchors.fill: parent; radius: 8; color: "transparent"
                border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.3)
                opacity: sc.pV && sc.spotify ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: Theme.fadeMs } }
            }
            Mono {
                id: spkL; anchors.centerIn: parent; size: 13; width: Math.min(implicitWidth, 260 - 36); elide: Text.ElideRight
                color: sc.pV ? "white" : Theme.w62
                text: (sc.music.device || (sc.spotify ? "Choose a speaker" : "AirPlay")) + (sc.pV && sc.spotify ? "  ▾" : "")
            }
        }
    }
    Mover {
        id: prog
        order: 5
        wake: 3
        x: sc.pV ? 792 : sc.sV ? 236 : 722; y: sc.pV ? 516 : sc.sV ? 800 : 672
        width: sc.pV ? 500 : sc.sV ? 520 : 356; height: 48
        opacity: ((sc.hV && sc.live) || sc.pV || (sc.sV && sc.m)) && (sc.music.duration || 0) > 0 ? 1 : 0
        Seek {
            id: seek
            y: -14; width: parent.width                 // the line on the box's top edge (the design's margin-top: -14px)
            label: sc.mmss(shown * (sc.music.duration || 0))
            value: sc.music.duration > 0 ? sc.pos / sc.music.duration : 0
            enabled: sc.music.canSeek !== false && !sc.sV
            live: false
            onReleased: (v) => sc.seek(v)
        }
        Item {
            y: 18; width: parent.width; height: 16
            Mono { size: 12; color: Theme.w62; text: sc.mmss(seek.shown * (sc.music.duration || 0)) }
            Mono { anchors.right: parent.right; size: 12; color: Theme.w62; text: "-" + sc.mmss((1 - seek.shown) * (sc.music.duration || 0)) }
        }
    }
    Mover {
        id: vol
        order: 6
        wake: 3
        x: sc.pV ? 792 : 722; y: sc.pV ? 667 : 724
        width: sc.pV ? 500 : 356; height: 30
        opacity: (sc.hV || sc.pV) && sc.music.canVolume !== false && sc.exists ? 1 : 0
        property real dragV: -1
        property real inset: meta.room_
        Behavior on inset { NumberAnimation { duration: Theme.moveMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        Mono { x: vol.inset; anchors.verticalCenter: parent.verticalCenter; size: 13; color: Theme.w62; text: "Vol" }
        Seek {
            id: volSeek
            x: vol.inset + 41; width: parent.width - vol.inset - 41 - 42
            value: (sc.music.volume || 0) / 100
            every: 80
            label: Math.round(shown * 100)
            onMoved: (v) => room.setVolumeLive(Math.round(v * 100))
            onReleased: (v) => room.setVolume(Math.round(v * 100))
        }
        Mono {          // (while you drag, the number rides above the light instead)
            anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; size: 13; text: Math.round(volSeek.shown * 100)
            opacity: volSeek.dragging ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 160 } }
        }
    }
    Mover {
        id: btns
        order: 7
        wake: 3
        x: sc.pV ? 792 : 722; y: sc.pV ? 578 : 790
        scale: sc.pV ? 1.25 : 1
        width: 300; height: 44
        opacity: sc.hV || sc.pV ? 1 : 0
        Mono { id: pauseRef; visible: false; text: "Pause" }          // the pill keeps Pause's width when it says Play
        Row {
            spacing: 12; height: parent.height
            Tap {
                width: (sc.live ? Math.max(ppL.implicitWidth, pauseRef.implicitWidth) : ppL.implicitWidth) + 40 + 26; height: 44
                onTapped: sc.live ? room.playPause() : room.playLiked()
                Rectangle { anchors.fill: parent; radius: 8; color: "white" }
                Row {
                    anchors.centerIn: parent; spacing: 10
                    Icon { anchors.verticalCenter: parent.verticalCenter; size: 16; color: "#2b1810"; name: sc.live && sc.music.playing ? "pause" : "play" }
                    Mono { id: ppL; anchors.verticalCenter: parent.verticalCenter; color: "#2b1810"; text: !sc.live ? "Liked songs" : sc.music.playing ? "Pause" : "Play" }
                }
            }
            Tap {
                visible: sc.live; width: 40; height: 44
                onTapped: room.previous()
                Icon { anchors.centerIn: parent; name: "prev"; size: 20; color: "white" }
            }
            Tap {
                visible: sc.live; width: 30; height: 44
                onTapped: room.next()
                Icon { anchors.centerIn: parent; name: "next"; size: 20; color: "white" }
            }
            LyrSwitch { visible: sc.live && sc.hasLyr; size: 15 }
            Tap {             // nothing playing: your playlists (outlined, so it reads as a button)
                visible: !sc.live; width: plL.implicitWidth + 36; height: 44
                onTapped: sc.sheet = "library"
                Rectangle { anchors.fill: parent; radius: 8; color: "transparent"; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.35) }
                Mono { id: plL; anchors.centerIn: parent; color: "white"; text: "Playlists" }
            }
        }
    }
    Mover {
        id: upn
        order: 8
        x: 792; y: 358; scale: 0.9
        opacity: sc.pV && (sc.music.nextUp || []).length > 0 ? 1 : 0
        width: 460; height: upc.height
        Column {
            id: upc
            Mono { color: Theme.w62; text: "Up next"; height: 34; verticalAlignment: Text.AlignVCenter }
            Repeater { model: (sc.music.nextUp || []).slice(0, 2); Mono { width: 520; height: 34; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; text: modelData.title } }
        }
    }
    Mover {
        id: lib
        order: 9
        wake: 4
        // the names end level with the big cover's bottom edge, the card's own margin below them (no heading: the
        // covers and their names say what they are, and it left the row crowding the card's edge)
        x: 792; y: 842 - 104
        opacity: sc.pV ? 1 : 0
        width: 500; height: 104
        readonly property var lists: [{ name: "Liked songs", uri: "liked", art: "" }].concat(sc.music.playlists || [])
        Row {
            spacing: 16
            Repeater {
                model: lib.lists.slice(0, 4)
                Tap {
                    width: 80; height: 104
                    onTapped: modelData.uri === "liked" ? room.playLiked() : room.playUri(modelData.uri)
                    Art { width: 80; height: 80; radius: 8; source: modelData.art || ""; liked: modelData.uri === "liked"
                          rgb: [[140, 94, 78], [78, 110, 140], [110, 140, 94], [140, 122, 78]][index % 4]; rgb2: [21, 21, 21] }
                    Mono { y: 88; width: 80; size: 11; text: modelData.name }
                }
            }
            Tap {
                width: 80; height: 104
                onTapped: sc.sheet = "library"
                Rectangle { width: 80; height: 80; radius: 8; color: "transparent"; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.2)
                            Mono { anchors.centerIn: parent; size: 12; text: "All ›" } }
                Mono { y: 88; size: 11; text: Math.max(0, lib.lists.length - 4) + " more" }
            }
        }
    }

    // ================================================================= the clock (it travels: Home, top bar, standby)
    Mover {
        id: clock
        order: 10
        x: sc.hV ? 40 : (sc.pV || sc.rV || sc.scV) ? 652 : sc.sV ? (sc.m ? 56 : sc.scnBlock ? sc.scnTime.x : 52) : 652
        y: sc.hV ? 120 : (sc.pV || sc.rV || sc.scV) ? 38 : sc.sV ? (sc.m ? 52 : sc.scnBlock ? sc.scnTop : 150) : 38
        scale: sc.hV ? 1 : (sc.pV || sc.rV || sc.scV) ? 0.2 : sc.sV ? (sc.m ? 0.38 : sc.scnBlock ? sc.scnK : 1.28) : 0.2
        opacity: (sc.oV ? 0 : 1) * sc.hk
        width: clockT.implicitWidth; height: clockT.implicitHeight
        Serif {
            id: clockT
            text: Theme.clock(sc.date, room.clock24)
            font.pixelSize: 250; tracking: Theme.helv ? Theme.serifTrack : -0.03
        }
    }

    // ---------------------------------------------------------------- where the cats can be (Cats.qml)
    // Real edges only, read from the layout as it is: the tops of the clock's numbers, the line the clock stands on,
    // the top of the music card, and the stretch of the bottom edge with nothing above it to cover. Each:
    // { id, x0, x1, y } in the scene's coordinates (the stage's) — the bottom edge's y is the screen's (Cats knows it).
    TextMetrics { id: catTm; font: clockT.font }
    TextMetrics { id: catTmX }
    // the level part of the top of each digit of a big serif number t (see catTops), as spots "<idp><i>"; low: the cats
    // only lie down there (something's just above)
    function catDigits(t, idp, low, out, label) {
        if (!t || !t.visible || t.opacity < 0.5) return
        // a label just above: no cat on the digits under it (it would cover the words)
        var la = label ? label.mapToItem(sc, 0, 0).x : 0, lb = label ? la + label.width : 0
        var str = String(t.text); catTmX.font = t.font
        catTmX.text = str; var total = catTmX.advanceWidth
        var off = t.horizontalAlignment === Text.AlignRight ? t.width - total : t.horizontalAlignment === Text.AlignHCenter ? (t.width - total) / 2 : 0
        for (var i = 0; i < str.length; i++) {
            var top = catTops[str[i]]; if (!top) continue
            catTmX.text = str.substring(0, i); var adv = catTmX.advanceWidth
            catTmX.text = str[i]; var r = catTmX.tightBoundingRect
            var a = t.mapToItem(sc, off + adv + r.x, t.baselineOffset + r.y), b = t.mapToItem(sc, off + adv + r.x + r.width, t.baselineOffset + r.y)
            var w = b.x - a.x, x0 = a.x + w * top[0], x1 = a.x + w * top[1]
            if (label && x1 + 50 > la && x0 - 50 < lb) continue
            out.push({ id: idp + i, x0: x0, x1: x1, y: a.y, low: low })
        }
    }
    // a sheet's up over the screen (the cats go up onto its top edge)
    readonly property bool catSheet: sheet !== "" || clockV.sheetUp || setV_.sheetUp
    readonly property real catSheetTop: sheet !== "" ? 540 : clockV.sheetUp ? clockV.sheetTop : setV_.sheetTop
    // the part of each number's top that's level enough to stand on (of its width): round tops only near the middle,
    // the 4 only at its peak, the 5 and 7 along their bars
    readonly property var catTops: ({ "0": [0.3, 0.7], "1": [0.35, 0.75], "2": [0.3, 0.65], "3": [0.3, 0.65], "4": [0.64, 0.84],
                                      "5": [0.4, 0.95], "6": [0.4, 0.75], "7": [0.08, 0.92], "8": [0.3, 0.7], "9": [0.3, 0.7] })
    function catSpots() {
        var out = []
        if (sV && !m && scnBlock) scnSpots(out)
        else if (sV && !m) {                 // standby: the top of each number
            var t = clockT.text
            for (var i = 0; i < t.length; i++) {
                if (t[i] === ":") continue
                catTm.text = t.substring(0, i); var adv = catTm.advanceWidth
                catTm.text = t[i]; var r = catTm.tightBoundingRect
                var a = clockT.mapToItem(sc, adv + r.x, clockT.baselineOffset + r.y)
                var b = clockT.mapToItem(sc, adv + r.x + r.width, clockT.baselineOffset + r.y)
                var top = catTops[t[i]] || [0.3, 0.7], w = b.x - a.x
                out.push({ id: "digit" + i, x0: a.x + w * top[0], x1: a.x + w * top[1], y: a.y })
            }
            out.push({ id: "floor", x0: 110, x1: 1258, floor: true })     // the bottom edge (nothing there to cover)
        }
        if (hV) {                            // Home: the tops of the clock's numbers (lying down: the top bar's just
            catDigits(clockT, "digit", true, out)    // above), the music card's top
            // the card's top, only where nothing's above it (a cat sitting there would reach the top bar's words)
            var words = ctl.x + ctl.width - ctlR.width
            if (card.opacity > 0.5) out.push({ id: "cardtop", x0: card.x + 40, x1: Math.min(card.x + card.width - 40, words - 75), y: card.y })
            // the bottom edge, only where there's nothing to cover: between the footer's words and the card
            out.push({ id: "floor", x0: 420, x1: Math.min(card.x, 690) - 80, floor: true })
        }
        if (catSheet) {                      // a sheet: its top edge, and nothing else
            return [{ id: "sheettop", x0: 44 + 70, x1: 44 + 1280 - 70, y: catSheetTop }]
        }
        if (sV && m) {                       // music standby: the cover's top, the bottom edge under the song's line
            out.push({ id: "covertop", x0: sbCover.x + 30, x1: sbCover.x + sbCover.width - 30, y: sbCover.y })
            out.push({ id: "floor", x0: 300, x1: 640, floor: true })
        }
        if (pV) {                            // the player: the card's top over the cover (lying down: the top bar's near)
            out.push({ id: "cardtop", x0: card.x + 110, x1: card.x + 560, y: card.y, low: true })
        }
        if (wV) weatherV_.catSpots(sc, out)
        if (rV) rview.catSpots(sc, out)
        if (remV) remV_.catSpots(sc, out)
        if (shopV) shopV_.catSpots(sc, out)
        if (cV) clockV.catSpots(sc, out)
        if (setV) setV_.catSpots(sc, out)
        // the seek bar's line, while a song's showing: only for pushing the playhead along (use: "push")
        if (prog.opacity > 0.5 && (hV || pV || (sV && m)))
            out.push({ id: "seek", x0: prog.x, x1: prog.x + prog.width, y: prog.y, use: "push" })
        return out
    }
    // a scene's platforms (scenes.json): as given, the shelf wall's time shelf starting past the clock's numbers (read
    // from the layout, like the numbers' tops — which stay spots there, where the time is big), the garden's branch
    // a curve (its height worked out along it, like the forecast's)
    function scnSpots(out) {
        scnInfo.spots.forEach(function (p) {
            if (p.id === "digits") { if (scnTime.size >= 250) catDigits(clockT, "digit", false, out); return }
            if (p.curve) { var cv = scnCurve(p.curve); out.push({ id: "curve", x0: p.x0, x1: p.x1, y: cv(p.x0), yAt: cv }); return }
            var x0 = typeof p.x0 === "string" ? clock.x + clock.width * clock.scale + 40 : p.x0
            out.push({ id: p.id, x0: x0, x1: p.x1, y: p.y, low: p.low === true, inside: p.inside === true, cut: p.cut, use: p.use })
        })
    }
    function scnCurve(d) {                   // "M x,y C x1,y1 x2,y2 x3,y3" → y at x
        var n = d.match(/-?[0-9.]+/g).map(Number)
        function at(u, a, b, c, e) { var v = 1 - u; return v * v * v * a + 3 * v * v * u * b + 3 * v * u * u * c + u * u * u * e }
        return function (x) {
            var lo = 0, hi = 1, up = n[6] > n[0]
            for (var i = 0; i < 24; i++) { var mid = (lo + hi) / 2; if ((at(mid, n[0], n[2], n[4], n[6]) < x) === up) lo = mid; else hi = mid }
            return at((lo + hi) / 2, n[1], n[3], n[5], n[7])
        }
    }
    function catKnob() { return prog.x + seek.shown * prog.width }

    // ================================================================= Home: the glance list, the footer, the lights
    Mover {
        id: info
        order: 11
        wake: 0
        x: 48; y: 392; width: 560; height: 360
        opacity: (sc.hV ? 1 : 0) * sc.hk
        GlanceList { items: sc.glance }
    }
    // Home's weather as a picture (from the tablet): the sky drawn beside the temperature, what it's like, when it rains
    Mover {
        id: homeWx
        order: 11
        wake: 0
        x: 48; y: 664; width: 560; height: 90
        opacity: (sc.hV && sc.wx && sc.wx.ok === true ? 1 : 0) * sc.hk
        readonly property int hr: sc.date.getHours()
        readonly property int rain: sc.wx ? Theme.rainAt(sc.wx.hours) : -1
        Icon { y: 6; size: 64; color: "white"; name: Theme.wxIcon(sc.wx ? sc.wx.d : "", homeWx.hr >= 19 || homeWx.hr < 6) }
        Serif { id: wxT; x: 90; y: 4; font.pixelSize: 72; text: sc.wx && sc.wx.t !== undefined ? sc.wx.t + "°" : "" }
        T { x: wxT.x + wxT.implicitWidth + 20; y: 10; font.pixelSize: 26; text: sc.wx ? sc.wx.d || "" : "" }
        Mono {
            x: wxT.x + wxT.implicitWidth + 20; y: 50
            color: homeWx.rain >= 0 ? "#9cc4ff" : Theme.w62
            text: homeWx.rain >= 0 ? "Rain at " + Theme.hourText(sc.wx.hours[homeWx.rain].h, room.clock24) + " · " + sc.wx.hours[homeWx.rain].p + "%" : "No rain expected"
        }
    }
    Mover {
        id: foot
        order: 12
        wake: 5
        x: 48; y: 824
        opacity: sc.hV ? 1 : 0
        width: 400; height: 50
        Column {
            spacing: 4
            Mono { color: Theme.w62; text: "Room · " + (room.here ? room.here.toLowerCase() + " panel" : "panel") }
            Mono {
                color: Theme.w62
                // and how warm it is (the old standby's "⚡ Cool": Cool / Normal / Warm / Hot from the CPU sensor)
                readonly property string warm: (room.status || "").replace("⚡", "").trim()
                text: "Surface · " + (room.battery.pct === undefined ? "plugged in" : room.battery.charging ? "plugged in" : room.battery.pct + "%")
                      + (warm ? " · " + warm : "")
            }
        }
    }
    // top bar, left: Home · Clock · Weather · Reminders · Shopping (the lights' scenes are the room's four presets, on the right)
    Mover {
        id: nav
        order: 13
        wake: 4
        x: 44; y: 34
        opacity: (sc.hV ? 1 : 0) * sc.hk
        width: navR.width; height: 44
        Row {
            id: navR
            spacing: 20; height: 44
            Mono { anchors.verticalCenter: parent.verticalCenter; text: "Home"; rightPadding: 8 }
            Btn { text: "Clock"; onTapped: sc.openClock() }
            Btn { text: "Weather"; onTapped: sc.openWeather() }
            Btn { text: "Reminders"; onTapped: sc.openReminders() }
            Btn { text: "Shopping"; onTapped: sc.openShopping() }
        }
    }
    // top bar, right: the mic · settings (the lights' All off is with the lights now, as on the tablet)
    Mover {
        id: ctl
        order: 14
        wake: 4
        x: 1332 - 640; y: 34        // a fixed box, its row kept to the right edge (a width that follows the row would
        opacity: (sc.hV || sc.pV ? 1 : 0) * sc.hk     // drag x behind it, easing, every time a label changed)
        width: 640; height: 44
        Row {
            id: ctlR
            anchors.right: parent.right
            spacing: 12; height: 44
            // (boxes a little wider than what's drawn, so the gaps read as the design's 28 px)
            Orb {
                anchors.verticalCenter: parent.verticalCenter; width: 40; height: 44
                ready: room.voice.state !== undefined && room.voice.state !== "off"
                listening: room.voice.state === "listening"
                voice: listening ? room.voiceLevel : 0
                onTapped: room.listen()
            }
            SetBtn {}
        }
    }
    // the player and the Room screen: ‹ Home
    Mover {
        id: back
        order: 15
        x: 36; y: 34
        opacity: (sc.pV || sc.rV || sc.scV ? 1 : 0) * sc.hk
        width: 120; height: 44
        Tap {
            anchors.fill: parent
            onTapped: sc.goHome()
            Row {
                anchors.verticalCenter: parent.verticalCenter; x: 8; spacing: 10
                Icon { anchors.verticalCenter: parent.verticalCenter; name: "back"; size: 20; color: "white" }
                Mono { anchors.verticalCenter: parent.verticalCenter; text: "Home" }
            }
        }
    }
    // the screens' top bar: "/ Clock" beside ‹ Home, and the screen's own action on the right
    Mover {
        id: crumb
        order: 15
        x: 150; y: 34; width: 300; height: 44
        opacity: (sc.scV ? 1 : 0) * sc.hk
        Mono { anchors.verticalCenter: parent.verticalCenter; color: Theme.w62; text: "/ " + (sc.cV ? "Clock" : sc.wV ? "Weather" : sc.remV ? "Reminders" : sc.shopV ? "Shopping" : sc.setV ? "Settings" : "") }
    }
    Mover {
        id: scrTop
        order: 16
        x: 1332 - 640; y: 34; width: 640; height: 44
        opacity: (sc.scV ? 1 : 0) * sc.hk
        Row {
            anchors.right: parent.right; spacing: 12; height: 44
            Btn { visible: sc.cV; text: "+ New alarm"; ink: "white"; onTapped: clockV.newAlarm() }
            Btn { visible: sc.remV; text: "+ Add a reminder"; ink: "white"; onTapped: remV_.add() }
            Mono { visible: sc.setV && room.battery.pct !== undefined; anchors.verticalCenter: parent.verticalCenter; rightPadding: 8; color: Theme.w62
                   text: "Battery " + room.battery.pct + "%" + (room.battery.charging ? " · plugged in" : "") }
            Mono { visible: sc.wV && !!(room.weather || {}).updated; anchors.verticalCenter: parent.verticalCenter; rightPadding: 8
                   color: Theme.w62; text: "Updated " + ((room.weather || {}).updated || "") }
        }
    }
    // the Room screen's top bar: Turn off / on · settings
    Mover {
        id: roomTop
        order: 16
        x: 1332 - 640; y: 34
        opacity: (sc.rV ? 1 : 0) * sc.hk
        width: 640; height: 44
        Row {
            id: rtR
            anchors.right: parent.right
            spacing: 12; height: 44
            Btn { text: sc.curRoom && sc.curRoom.on > 0 ? "Turn off" : "Turn on"; ink: "white"; onTapped: room.toggleRoom(sc.roomName) }
            SetBtn {}
        }
    }
    Mover {
        id: roomV
        order: 17
        x: 0; y: sc.rV ? 0 : 24
        width: 1368; height: 912
        opacity: (sc.rV ? 1 : 0) * sc.hk
        property alias light: rview.light
        RoomView { id: rview; r: sc.curRoom }
    }

    // Home's lights: each room's name ›, its level, a thin line (tap the name for the room, drag the line, tap the number)
    Mover {
        id: lightsCap
        order: 21
        wake: 3
        x: 1150; y: 528
        opacity: sc.hV ? 1 : 0
        width: 180; height: 44
        Mono { visible: !sc.oneRoom; anchors.verticalCenter: parent.verticalCenter; color: Theme.w62; text: "Lights" }
        // one room: its name opens the Room screen (a 44 px button, not the 26 px line of the list below)
        Btn { visible: sc.oneRoom; x: -8; anchors.verticalCenter: parent.verticalCenter; ink: "white"; text: "Open ›"; onTapped: if (sc.theRoom) sc.openRoom(sc.theRoom.name) }
        Btn { anchors.right: parent.right; anchors.rightMargin: -8; anchors.verticalCenter: parent.verticalCenter; text: "All off"; onTapped: room.allOff() }
    }
    // ---------------------------------------------------------------- one room in the house: Home's right column is
    // that room's own panel instead of a list of rooms — its level to read up top (the touch screen doesn't answer
    // between y 118 and 500), then, to touch: the brightness line and its four presets, a row each. Each lamp is on
    // the Room screen ("Open ›"): the panel stays quiet
    readonly property bool oneRoom: sc.rooms.length === 1
    readonly property var theRoom: oneRoom ? sc.rooms[0] : null
    Mover {
        id: roomRead
        order: 21
        wake: 3
        x: 1150; y: 330; width: 180; height: 170
        opacity: (sc.hV && sc.oneRoom ? 1 : 0) * sc.hk
        readonly property int lv: sc.theRoom && sc.theRoom.on > 0 ? sc.theRoom.level : 0
        Mono { width: 180; color: Theme.w62; text: sc.theRoom ? Theme.shortName(sc.theRoom.name) : "" }
        Serif { y: 30; font.pixelSize: 96; text: roomRead.lv > 0 ? roomRead.lv : "Off"; opacity: roomRead.lv > 0 ? 1 : 0.5 }
        Mono { y: 138; width: 180; color: Theme.w62; text: !sc.theRoom ? "" : roomRead.lv > 0 ? sc.theRoom.on + " of " + sc.theRoom.total + " on" : sc.theRoom.total + " lamps" }
        Mono { y: 162; width: 180; color: Theme.w62; text: sc.theRoom ? sc.theRoom.sub : "" }
    }
    Mover {
        id: one
        order: 22
        wake: 4
        x: 1150; y: 576; width: 180; height: 290
        opacity: (sc.hV && sc.oneRoom ? 1 : 0) * sc.hk
        readonly property var r: sc.theRoom
        readonly property bool reach: r && r.reachable !== 0 && r.reachable !== false
        readonly property int lv: r && r.on > 0 ? r.level : 0
        property real local: 0
        readonly property real f: oneDrag.pressed ? local : lv / 100
        property real shownLv: oneDrag.pressed ? Math.round(local * 100) : lv
        Behavior on shownLv { enabled: !oneDrag.pressed; NumberAnimation { duration: 700; easing.type: Easing.OutQuart } }
        // the brightness line: drag anywhere across its 52 px; the number on the right switches the room
        Item {
            width: parent.width; height: 52
            Mono { anchors.verticalCenter: parent.verticalCenter; color: Theme.w62; text: "Brightness" }
            Tap {
                anchors.right: parent.right; width: 56; height: 52; reachRight: 12
                enabled: one.reach
                onTapped: room.toggleRoom(one.r.name)
                Mono { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; text: !one.reach ? "—" : Math.round(one.shownLv) > 0 ? Math.round(one.shownLv) : "Off" }
            }
            Item {
                y: 44; width: parent.width; height: 2
                Rectangle { anchors.fill: parent; color: Qt.rgba(1, 1, 1, 0.2) }
                Rectangle {
                    width: parent.width * one.f; height: 2; color: "white"
                    Behavior on width { enabled: !oneDrag.pressed; NumberAnimation { duration: 900; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                }
                Glow {
                    x: parent.width * one.f - 15; y: -6; width: 30; height: 14
                    color: Qt.rgba(1, 220 / 255, 180 / 255, 1); strength: 0.95
                    opacity: one.f > 0 ? 1 : 0
                    Behavior on x { enabled: !oneDrag.pressed; NumberAnimation { duration: 900; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                    Behavior on opacity { NumberAnimation { duration: 600 } }
                }
            }
            Timer { id: oneSend; interval: 120; onTriggered: one.apply(Math.round(one.local * 100)) }
            MouseArea {
                id: oneDrag
                x: 0; y: 30; width: parent.width - 60; height: 40
                enabled: one.reach && sc.hV
                preventStealing: true
                function at(x) { return Math.max(0, Math.min(1, x / width)) }
                onPressed: (e) => { one.local = at(e.x) }
                onPositionChanged: (e) => { one.local = at(e.x); if (!oneSend.running) oneSend.start() }
                onReleased: { oneSend.stop(); one.apply(Math.round(one.local * 100)) }
            }
        }
        function apply(v) { if (v <= 0) room.roomOff(one.r.name); else room.setRoomLevel(one.r.name, v) }
        // the room's presets (scenes.json): a row each, as the Room screen draws them
        Repeater {
            model: one.r && one.r.presets ? one.r.presets : []
            Press {
                // four rows as before; a fifth (scenes.json) sits them closer, the last one's foot level with the music card's (y 862)
                readonly property bool five: one.r.presets.length > 4
                x: 0; y: (five ? 78 : 80) + index * (five ? 43.5 : 52); width: 180; height: five ? 40 : 44; pressScale: 0.95
                onTapped: room.roomPreset(one.r.name, modelData.name)
                Rectangle { anchors.fill: parent; radius: 10; color: Qt.rgba(1, 1, 1, 0.11); border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.08) }
                Icon { x: 14; anchors.verticalCenter: parent.verticalCenter; size: 18; color: Qt.rgba(1, 1, 1, 0.9)
                       name: modelData.name === "Read" ? "read" : modelData.name === "Movie" ? "movie" : modelData.name === "Wake up" ? "wake" : modelData.name === "Bright" ? "bulb" : "moon" }
                T { x: 42; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.pixelSize: 19; color: "white" }
            }
        }
    }
    Repeater {
        model: sc.oneRoom ? [] : sc.rooms
        Mover {
            id: rw
            order: 22 + index
            wake: 4 + index
            readonly property real gap: Math.min(68, (880 - 582) / Math.max(1, sc.rooms.length))
            readonly property bool reach: modelData.reachable !== 0 && modelData.reachable !== false
            readonly property int lv: modelData.on > 0 ? modelData.level : 0
            x: 1150; y: 582 + index * gap; width: 180; height: 66
            opacity: sc.hV ? (rw.lv > 0 ? 1 : 0.5) : 0
            property real local: 0
            readonly property real f: drag.pressed ? local : lv / 100
            property real shownLv: drag.pressed ? Math.round(local * 100) : lv
            Behavior on shownLv { enabled: !drag.pressed; NumberAnimation { duration: 700; easing.type: Easing.OutQuart } }
            Tap {
                width: nm.implicitWidth + 8; height: 26
                onTapped: sc.openRoom(modelData.name)
                Mono { id: nm; text: Theme.shortName(modelData.name) + " ›"; width: Math.min(implicitWidth, 140) }
            }
            Tap {
                anchors.right: parent.right; width: 40; height: 26
                enabled: rw.reach
                onTapped: room.toggleRoom(modelData.name)
                Mono { anchors.right: parent.right; text: !rw.reach ? "—" : Math.round(rw.shownLv) > 0 ? Math.round(rw.shownLv) : "—" }
            }
            Item {
                y: 32; width: parent.width; height: 2
                Rectangle { anchors.fill: parent; color: Qt.rgba(1, 1, 1, 0.2) }
                Rectangle {
                    width: parent.width * rw.f; height: 2; color: "white"
                    Behavior on width { enabled: !drag.pressed; NumberAnimation { duration: 900; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                }
                Glow {
                    x: parent.width * rw.f - 15; y: -6; width: 30; height: 14
                    color: Qt.rgba(1, 220 / 255, 180 / 255, 1); strength: 0.95
                    opacity: rw.f > 0 ? 1 : 0
                    Behavior on x { enabled: !drag.pressed; NumberAnimation { duration: 900; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                    Behavior on opacity { NumberAnimation { duration: 600 } }
                }
            }
            Timer { id: send; interval: 120; onTriggered: rw.apply(Math.round(rw.local * 100)) }
            function apply(v) { if (v <= 0) room.roomOff(modelData.name); else room.setRoomLevel(modelData.name, v) }
            MouseArea {
                id: drag
                x: 0; y: 22; width: parent.width; height: 44
                enabled: rw.reach && sc.hV
                preventStealing: true
                function at(x) { return Math.max(0, Math.min(1, x / width)) }
                onPressed: (e) => { rw.local = at(e.x) }
                onPositionChanged: (e) => { rw.local = at(e.x); if (!send.running) send.start() }
                onReleased: { send.stop(); rw.apply(Math.round(rw.local * 100)) }
            }
        }
    }

    // ================================================================= standby
    // night hours: black behind everything, and what's written a shade dimmer (the backlight is already low)
    Rectangle {
        z: 30; anchors.fill: parent; color: "black"
        opacity: sc.sV && sc.night ? 0.22 : 0
        visible: opacity > 0.002
        Behavior on opacity { NumberAnimation { duration: 1200 } }
    }
    Mover {
        id: words
        order: 22 + sc.rooms.length
        x: 0; y: 0; width: 1368; height: 912
        opacity: (sc.sV && sc.m && !sc.lyrShown ? sc.kWords : 0) * sc.hk
        StandbyWords { onTicked: bg.advance(); artist: sc.sArtist.toLowerCase(); title: sc.sTitle.toLowerCase(); album: sc.sAlbum.toLowerCase(); running: words.visible }
    }
    Mover {
        id: sbLyr
        order: 22 + sc.rooms.length
        x: 0; y: 0; width: 1368; height: 912
        opacity: (sc.sV && sc.m && sc.lyrShown ? sc.kWords : 0) * sc.hk
        LyricsBackdrop {
            anchors.fill: parent
            lines: sbLyr.visible ? sc.lyr.lines : []
            pos: sc.pos - (room.lyricsLag || 0); ink: sc.lyrInkStrong; big: true
            label: sc.lyrLabel
        }
    }
    // the Lyrics switch on music standby, at the end of the song's title (a tap there turns them on or off without
    // waking the screen: Main.qml)
    Mover {
        id: sbLyrSw
        order: 23 + sc.rooms.length
        x: 756 - width; y: 718; width: sbLsw.width; height: 44
        opacity: (sc.sV && sc.m && sc.hasLyr ? sc.kTitle : 0) * sc.hk
        LyrSwitch { id: sbLsw; size: 13 }
    }
    readonly property rect lyrSwitchRect: sbLyrSw.opacity > 0.5 ? Qt.rect(sbLyrSw.x, sbLyrSw.y, sbLyrSw.width, sbLyrSw.height) : Qt.rect(0, 0, 0, 0)
    Mover {
        id: sbTop
        order: 23 + sc.rooms.length
        x: sc.m ? 1324 - 600 : sc.scnBlock ? sc.scnTime.x + 6 : 56; y: sc.m ? 54 : sc.scnBlock ? sc.scnTop + sc.scnTime.size + 14 : 520
        width: 600; height: 60
        opacity: (sc.sV ? 1 : 0) * sc.hk
        Column {
            width: parent.width
            Mono { width: parent.width; height: 28; verticalAlignment: Text.AlignVCenter; horizontalAlignment: sc.m ? Text.AlignRight : Text.AlignLeft; text: Qt.formatDate(sc.date, "dddd, d MMMM") }
            Mono { width: parent.width; height: 28; verticalAlignment: Text.AlignVCenter; horizontalAlignment: sc.m ? Text.AlignRight : Text.AlignLeft; text: sc.wxLine; color: Theme.w62 }
        }
    }
    Mover {
        id: sbMods
        order: 24 + sc.rooms.length
        readonly property var mods: sc.facts.filter(function (f) { return f.k !== "wx" }).slice(0, sc.m ? 4 : 5)
        readonly property int cols: sc.m ? 2 : sc.scnBlock ? sc.scnTime.cols : Math.max(1, mods.length)
        readonly property real mw: sc.m ? 240 : sc.scnBlock ? 250 : Math.min(300, 1256 / Math.max(1, mods.length) - 24)
        // on a scene: rows as tall as what's in them (the timer's row is taller), 18 apart (HANDOFF)
        function rowY(r) {
            if (!sc.scnBlock || sc.m) return r * 84
            var y = 0
            for (var i = 0; i < r; i++) y += (mods.slice(i * cols, i * cols + cols).some(function (f) { return f.k === "timer" }) ? 90 : 72) + 18
            return y
        }
        x: sc.sV ? (sc.m ? 820 : sc.scnBlock ? sc.scnTime.x + 6 : 56) : 56; y: sc.sV ? (sc.m ? 700 : sc.scnBlock ? sc.scnFacts : 640) : 760
        width: sc.m ? 504 : 1256; height: 170
        opacity: sc.sV ? 1 : 0
        Repeater {
            model: sbMods.mods
            Item {
                x: (index % sbMods.cols) * (sbMods.mw + 24); y: sbMods.rowY(Math.floor(index / sbMods.cols))
                width: sbMods.mw; height: 80
                Mono { size: 12; color: Theme.w42; text: modelData.label; width: parent.width }
                Text {
                    id: val
                    // a one-line box exactly the type's size, the glyphs centred in it (CSS line-height: 1)
                    y: 21; width: parent.width; height: font.pixelSize
                    text: modelData.val
                    font.family: modelData.k === "timer" ? Theme.serif : Theme.face
                    font.weight: modelData.k === "timer" ? Theme.serifWeight : Font.Normal
                    font.letterSpacing: modelData.k === "timer" ? Theme.serifTrack * (sc.m ? 40 : 54) : 0
                    font.pixelSize: modelData.k === "timer" ? (sc.m ? 40 : 54) : (sc.m ? 22 : 26)
                    color: modelData.k === "timer" ? Theme.timer2 : "white"
                    renderType: Text.QtRendering; elide: Text.ElideRight
                    FontMetrics { id: vfm; font: val.font }
                    transform: Translate { y: (val.font.pixelSize - vfm.height) / 2 }
                }
                Item {
                    visible: modelData.bar !== undefined
                    y: val.y + val.height + 12; width: parent.width; height: 2
                    Rectangle { anchors.fill: parent; color: Qt.rgba(1, 1, 1, 0.2) }
                    RectangularShadow { width: parent.width * (modelData.bar || 0); height: 2; blur: 10; color: Qt.rgba(1, 190 / 255, 122 / 255, 0.7); visible: width > 1 }
                    Rectangle { width: parent.width * (modelData.bar || 0); height: 2; color: Theme.timer }
                }
                Mono {
                    visible: modelData.bar === undefined
                    y: val.y + val.height + 8; width: parent.width
                    size: 12; color: Theme.w62; text: modelData.sub || ""
                }
            }
        }
    }
    Mover {
        id: sbCover
        order: 25 + sc.rooms.length
        x: 56; y: 716; width: 150; height: 150
        opacity: sc.sV && sc.m ? sc.kSb : 0
        RectangularShadow { anchors.fill: parent; offset.y: 18; blur: 40; spread: -12; radius: 12; color: Qt.rgba(0, 0, 0, 0.6) }
        Art { anchors.fill: parent; radius: 12; source: sc.sArt; rgb: sc.music.rgb || [201, 185, 163]; rgb2: sc.music.rgb2 || [44, 40, 34] }
    }
    readonly property rect coverRect: Qt.rect(sbCover.x, sbCover.y, sbCover.width, sbCover.height)


    // ================================================================= the screens (pass 2)
    Item {
        anchors.fill: parent
        opacity: sc.hk
        Behavior on opacity { NumberAnimation { duration: Theme.fadeMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        ClockView { id: clockV; shown: sc.cV; now: sc.now }
        WeatherView { id: weatherV_; shown: sc.wV }
        RemindersView { id: remV_; shown: sc.remV }
        ShoppingView { id: shopV_; shown: sc.shopV }
        SettingsView { id: setV_; shown: sc.setV }
    }

    // ================================================================= the sheets
    Sheet {
        id: sheetV
        kind: sc.sheet
        onClose: sc.sheet = ""
    }
}
