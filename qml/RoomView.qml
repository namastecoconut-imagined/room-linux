import QtQuick
import QtQuick.Effects
import QtQuick.Shapes

// One room (the redesign's Room screen, room-motion.html fillRoom): its name and how it's lit up top, its level big
// on the right (all to read — the touch screen doesn't answer between y 118 and 500); below, everything you touch.
// Left: what the controls act on (the whole room, or the lamps picked), brightness, warmth as a line from candle to
// daylight, the colour dots, the room's presets. Right: every lamp, a row each — its name (tap to pick it; pick as
// many as you like, "Pick all"/"None"), a bulb's line to drag, and a switch on every row, bulb or smart plug alike
// (a plug is on or off, nothing else, and its row says so). The background takes the room's own light (Field).
Item {
    id: rv
    width: 1368; height: 912
    property var r: null                          // the room (room.rooms[…])
    readonly property string name: r ? r.name : ""
    // a room with a drawing (RoomMap: tools/rooms): the drawing instead of the big level and the lamp list, and a lamp
    // picked in it takes the controls below (brightness, warmth, colour) for itself alone
    readonly property bool mapped: rmap.has
    property int pick: 0
    property bool cal: startScreen === "roomcal"   // the colour calibrator is up (checks: roomcal)
    property int shownPick: 0                      // (the name stays while it fades out)
    onPickChanged: if (pick > 0) shownPick = pick
    onNameChanged: { pick = startScreen.indexOf("roommap-") === 0 ? Number(startScreen.slice(8))
                          : startScreen.indexOf("roompick-") === 0 ? Number(startScreen.slice(9)) : 0     // (checks: roommap-<n>, roompick-<n>)
                     cal = startScreen === "roomcal"
                     sel = startScreen === "roomsel" ? [0, 1] : [] }                                       // (checks: roomsel — two lamps picked)
    // (checks: roommapdemo — picks lamp 1, then 5, then the whole room again)
    Timer {
        running: startScreen === "roommapdemo"; interval: 2200; repeat: true
        property int i: 0
        onTriggered: { rv.pick = [1, 5, 0][i % 3]; i++ }
    }
    // the lamp picked in a drawing — a bulb, not a plug (a plug has nothing to set but on and off)
    readonly property var lamp: pick <= 0 || !mapped ? null : rmap.bulb(pick)
    // the lamps picked in the list (a room without a drawing): any number of them, by index
    property var sel: []
    readonly property var lampsAll: r && r.lamps ? r.lamps : []
    readonly property var selLamps: { var o = []; for (var i = 0; i < sel.length; i++) if (sel[i] < lampsAll.length) o.push(lampsAll[sel[i]]); return o }
    readonly property var selIds: selLamps.map(function (l) { return l.id })
    readonly property bool selPlugsOnly: selLamps.length > 0 && selLamps.every(function (l) { return l.plug === true })
    readonly property string selText: selLamps.length === 0 ? "Whole room" : selLamps.map(function (l) { return l.name }).join(", ")
    function picked(i) { return sel.indexOf(i) >= 0 }
    function flip(i) { var s = sel.slice(), k = s.indexOf(i); if (k >= 0) s.splice(k, 1); else s.push(i); sel = s }
    readonly property bool on: lamp ? rmap.lit(lamp) : selLamps.length ? selLamps.some(function (l) { return l.on }) : r ? r.on > 0 : false
    readonly property int level: lamp ? (rmap.lit(lamp) ? lamp.level : 0) : selLamps.length ? (selLamps[0].on ? selLamps[0].level : 0) : r && r.on > 0 ? r.level : 0

    readonly property var ks: [["Candle", 2200, "#ffab5e"], ["Warm", 2700, "#ffc98f"], ["Neutral", 4000, "#fff1dc"], ["Daylight", 6500, "#dbe8ff"]]
    readonly property var cs: ["#ff6b4a", "#ffa53a", "#ffd84a", "#ff5fa2", "#a46bff", "#4a8dff", "#3ad6a0"]
    readonly property var src: lamp ? lamp : selLamps.length ? selLamps[0] : r     // what the controls show: what's picked, or the room
    readonly property bool coloured: src && src.rgb && src.rgb.length === 3
    readonly property int kelvin: src && src.kelvin ? src.kelvin : 2700
    readonly property var kn: {
        var k = kelvin, best = ks[0]
        for (var i = 1; i < ks.length; i++) if (Math.abs(ks[i][1] - k) < Math.abs(best[1] - k)) best = ks[i]
        return best
    }
    // the room's light: its colour, or its warmth
    readonly property color light: coloured ? Theme.rgb(src.rgb) : kn[2]
    function same(hex, rgb) {
        var c = Qt.color(hex)
        return rgb && Math.abs(c.r * 255 - rgb[0]) < 3 && Math.abs(c.g * 255 - rgb[1]) < 3 && Math.abs(c.b * 255 - rgb[2]) < 3
    }
    // what a control sets: the lamp picked in a drawing, the lamps picked in the list, or the whole room
    function setLevel(v) {
        if (rv.lamp) room.setLampLevel(rv.lamp.id, v)
        else if (rv.selIds.length) room.setLampsLevel(rv.selIds, v)
        else if (v <= 0) room.roomOff(rv.name); else room.setRoomLevel(rv.name, v)
    }
    function setKelvin(k) {
        if (rv.lamp) room.setLampKelvin(rv.lamp.id, k)
        else if (rv.selIds.length) room.setLampsKelvin(rv.selIds, k)
        else room.setRoomKelvin(rv.name, k)
    }
    function setColour(hex) {
        var c = Qt.color(hex), cr = Math.round(c.r * 255), cg = Math.round(c.g * 255), cb = Math.round(c.b * 255)
        if (rv.lamp) room.setLampColour(rv.lamp.id, cr, cg, cb)
        else if (rv.selIds.length) room.setLampsColour(rv.selIds, cr, cg, cb)
        else room.setRoomColour(rv.name, cr, cg, cb)
    }

    // ---------------------------------------------------------------- to read: the name, how it's lit, the level
    Column {
        x: 44; y: 126; spacing: 18
        Serif { text: rv.name; font.pixelSize: 84 }
        Mono {
            color: Theme.w62
            text: !rv.r ? "" : (rv.coloured ? "Colour" : rv.kn[0] + " · " + (rv.r.kelvin || 2700) + "K")
                  + " · " + rv.r.total + (rv.r.total === 1 ? " lamp, " : " lamps, ") + rv.r.on + " on"
        }
    }
    RoomMap { id: rmap; r: rv.r; sel: rv.pick; onPicked: (n) => rv.pick = rv.pick === n ? 0 : n }
    // what the controls act on (to read: it's in the band the screen doesn't feel) — a lamp picked in the drawing,
    // the lamps picked in the list, or the whole room
    Row {
        x: 44; y: 452; spacing: 14
        Mono {
            anchors.baseline: pn.baseline; color: Theme.w62
            text: rv.lamp ? "Lamp " + rv.shownPick : rv.sel.length ? rv.sel.length + " picked" : ""
        }
        T {
            id: pn; font.pixelSize: 34; color: "white"; width: 560
            text: rv.lamp ? (rv.shownPick > 0 && rmap.has ? rmap.map.lamps[rv.shownPick - 1].name : "") : rv.selText
        }
    }
    Row {
        visible: !rv.mapped
        anchors.right: parent.right; anchors.rightMargin: 44; y: 110
        Serif {
            id: big
            property real shown: bar.dragging ? Math.round(bar.local * 100) : rv.level
            Behavior on shown { enabled: !bar.dragging; NumberAnimation { duration: 700; easing.type: Easing.OutQuart } }
            text: Math.round(shown) > 0 ? Math.round(shown) : "Off"
            font.pixelSize: 250
            color: Math.round(shown) > 0 ? "white" : Qt.rgba(1, 1, 1, 0.4)
        }
        Serif { visible: Math.round(big.shown) > 0; text: "%"; font.pixelSize: 90; anchors.baseline: big.baseline
                css: false; transform: Translate { y: big.shift } }
    }

    // ---------------------------------------------------------------- brightness
    Mono { x: 44; y: 524; text: "Brightness · drag"; color: Theme.w62 }
    Item {
        id: bar
        x: 44; y: 552; width: 600; height: 44
        property real local: 0
        readonly property bool dragging: ma.pressed
        readonly property real f: dragging ? local : rv.level / 100
        Rectangle { y: 20; width: parent.width; height: 4; radius: 2; color: Qt.rgba(1, 1, 1, 0.15) }
        // the light-point style (as every slider): the line lit in the room's own light, brightening towards a soft
        // glow at the level, which grows under your finger while you drag
        RectangularShadow {
            y: 20; width: parent.width * bar.f; height: 4; radius: 2
            color: rv.light; blur: 18; visible: width > 1
        }
        Rectangle {
            y: 20; width: parent.width * bar.f; height: 4; radius: 2
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: Qt.rgba(rv.light.r, rv.light.g, rv.light.b, 0.35) }
                GradientStop { position: 1; color: rv.light }
            }
            Behavior on width { enabled: !bar.dragging; NumberAnimation { duration: 250 } }
        }
        Shape {
            id: pt
            property real d: bar.dragging ? 46 : 28
            Behavior on d { NumberAnimation { duration: 240; easing.type: Easing.OutBack; easing.overshoot: 1.6 } }
            x: parent.width * bar.f - d / 2; y: 22 - d / 2; width: d; height: d
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: "transparent"
                fillGradient: RadialGradient {
                    centerX: pt.d / 2; centerY: pt.d / 2; centerRadius: pt.d / 2
                    focalX: centerX; focalY: centerY
                    GradientStop { position: 0; color: "white" }
                    GradientStop { position: 0.28; color: "white" }
                    GradientStop { position: 0.55; color: Qt.rgba(rv.light.r, rv.light.g, rv.light.b, 0.6) }
                    GradientStop { position: 1; color: Qt.rgba(rv.light.r, rv.light.g, rv.light.b, 0) }
                }
                PathRectangle { x: 0; y: 0; width: pt.d; height: pt.d; radius: pt.d / 2 }
            }
        }
        Timer { id: send; interval: 120; onTriggered: rv.setLevel(Math.round(bar.local * 100)) }
        MouseArea {
            id: ma
            anchors.fill: parent; preventStealing: true
            function at(x) { return Math.max(0, Math.min(1, x / width)) }
            onPressed: (e) => { bar.local = at(e.x) }
            onPositionChanged: (e) => { bar.local = at(e.x); if (!send.running) send.start() }
            onReleased: { send.stop(); rv.setLevel(Math.round(bar.local * 100)) }
        }
    }

    // ---------------------------------------------------------------- warmth: a line from candle (2200 K) to daylight
    // (6500 K); the point is where the light is. Dim while a colour is on (a colour isn't a warmth).
    Mono {
        x: 44; y: 612; color: Theme.w62
        text: "Warmth" + (rv.selPlugsOnly ? " · a plug is on or off only" : rv.coloured ? " · off while a colour is on" : " · " + rv.kn[0] + " · " + rv.kelvin + "K")
    }
    Item {
        id: wbar
        x: 44; y: 640; width: 600; height: 44
        opacity: rv.selPlugsOnly ? 0.3 : 1
        property real local: 0
        readonly property real f: wma.pressed ? local : (rv.kelvin - 2200) / 4300
        Rectangle {
            y: 20; width: parent.width; height: 4; radius: 2; opacity: rv.coloured ? 0.3 : 1
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "#ffab5e" }
                GradientStop { position: 0.12; color: "#ffc98f" }
                GradientStop { position: 0.42; color: "#fff1dc" }
                GradientStop { position: 1; color: "#dbe8ff" }
            }
        }
        Rectangle {
            visible: !rv.coloured
            x: parent.width * wbar.f - 11; y: 11; width: 22; height: 22; radius: 11; color: "white"; border.width: 3; border.color: "#1a0f08"
            Behavior on x { enabled: !wma.pressed; NumberAnimation { duration: 250 } }
        }
        Mono { y: 34; size: 10; color: Theme.w42; text: "Candle" }
        Mono { y: 34; size: 10; color: Theme.w42; text: "Daylight"; anchors.right: parent.right }
        MouseArea {
            id: wma
            anchors.fill: parent; preventStealing: true
            enabled: !rv.selPlugsOnly
            function at(x) { return Math.max(0, Math.min(1, x / width)) }
            onPressed: (e) => { wbar.local = at(e.x) }
            onPositionChanged: (e) => { wbar.local = at(e.x) }
            onReleased: rv.setKelvin(Math.round((2200 + wbar.local * 4300) / 100) * 100)
        }
    }

    // ---------------------------------------------------------------- colour
    Mono { x: 44; y: 702; text: "Colour"; color: Theme.w62 }
    // each lamp's own colours, matched by eye (Calibrate.qml): a bulb's blue isn't another bulb's blue
    Press {
        x: 644 - width; y: 696; width: cl.implicitWidth; height: cl.implicitHeight + 6; pressScale: 0.94
        reachTop: 14; reachBottom: 6; reachLeft: 30; reachRight: 30
        onTapped: rv.cal = true
        Mono { id: cl; text: "Match by eye ›"; color: Theme.w62 }
    }
    Row {
        x: 44; y: 728; spacing: 14
        opacity: rv.selPlugsOnly ? 0.3 : 1
        Repeater {
            model: rv.cs
            Press {
                width: 44; height: 44; pressScale: 0.94
                enabled: !rv.selPlugsOnly
                readonly property bool sel: rv.coloured && rv.same(modelData, rv.src.rgb)
                onTapped: rv.setColour(modelData)
                Rectangle { anchors.centerIn: parent; visible: parent.sel; width: 54; height: 54; radius: 27; color: "white" }
                Rectangle { anchors.centerIn: parent; visible: parent.sel; width: 50; height: 50; radius: 25; color: "black" }
                Rectangle { anchors.fill: parent; radius: 22; color: modelData }
            }
        }
    }

    // ---------------------------------------------------------------- the room's presets (scenes.json): each sets
    // every lamp its own way — tap to use; hold to keep the room as it is now in its place
    Item {
        x: 44; y: 796; width: 600; height: 20
        visible: !rv.lamp
        Mono { text: "Presets"; color: Theme.w62 }
        Mono { anchors.right: parent.right; text: "Tap to use · hold to keep as it is now"; color: Theme.w42 }
    }
    Row {
        x: 44; y: 824; spacing: 12
        visible: !rv.lamp
        Repeater {
            model: rv.r && rv.r.presets ? rv.r.presets : []
            Press {
                width: 141; height: 64; pressScale: 0.96
                onTapped: room.roomPreset(rv.name, modelData.name)
                onHeld: room.savePreset(rv.name, modelData.name)
                Rectangle { anchors.fill: parent; radius: 16; color: Qt.rgba(1, 1, 1, 0.11); border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.08) }
                Icon {
                    x: 14; anchors.verticalCenter: parent.verticalCenter; size: 21; color: Qt.rgba(1, 1, 1, 0.9)
                    name: modelData.name === "Read" ? "read" : modelData.name === "Movie" ? "movie" : modelData.name === "Wake up" ? "wake" : "moon"
                }
                T { x: 43; width: parent.width - 47; anchors.verticalCenter: parent.verticalCenter; text: modelData.name; font.pixelSize: 19; elide: Text.ElideRight }
            }
        }
    }

    // a lamp picked in a drawing: back to the whole room, or that lamp on or off
    Row {
        x: 44; y: 824; spacing: 30
        visible: rv.lamp !== null
        Repeater {
            model: ["‹ Whole room", rv.on ? "Turn off" : "Turn on"]
            Press {
                width: wl.implicitWidth; height: wl.implicitHeight + 5; pressScale: 0.94
                onTapped: index === 0 ? rv.pick = 0 : room.toggleLamp(rv.lamp.id)
                Mono { id: wl; text: modelData }
                Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Qt.rgba(1, 1, 1, 0.45) }
            }
        }
    }

    // ---------------------------------------------------------------- every lamp
    Item {
        visible: !rv.mapped
        x: 744; y: 524; width: 580; height: 20
        Mono { text: "Lamps"; color: Theme.w62 }
        Row {
            anchors.right: parent.right; spacing: 22
            Repeater {
                model: ["Pick all", "None"]
                Press {
                    width: al.implicitWidth; height: al.implicitHeight + 5; reachTop: 12; reachBottom: 12
                    opacity: index === 1 && rv.sel.length === 0 ? 0.4 : 1
                    onTapped: { var s = []; if (index === 0) for (var i = 0; i < rv.lampsAll.length; i++) s.push(i); rv.sel = s }
                    Mono { id: al; text: modelData; color: Theme.w62 }
                    Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Qt.rgba(1, 1, 1, 0.3) }
                }
            }
        }
    }
    // where the cats can be: the big percentage's tops, the brightness line (clear of its label), each bulb's line
    // (lying down only: the rows are close), and the bottom edge under the lamps
    function catSpots(sc, out) {
        if (rv.mapped) {                             // a drawing: the brightness line, and the bottom edge
            var c = bar.mapToItem(sc, 260, 20), d = bar.mapToItem(sc, bar.width - 20, 20)
            out.push({ id: "bright", x0: c.x, x1: d.x, y: c.y })
            out.push({ id: "floor", x0: 110, x1: 640, floor: true })
            return
        }
        if (Math.round(big.shown) > 0) sc.catDigits(big, "big", true, out)
        var a = bar.mapToItem(sc, 260, 20), b = bar.mapToItem(sc, bar.width - 20, 20)
        out.push({ id: "bright", x0: a.x, x1: b.x, y: a.y })
        for (var i = 0; i < lampRep.count; i++) {
            var it = lampRep.itemAt(i); if (!it || rv.r.lamps[i].plug === true) continue      // (a plug's row has no line)
            var p = it.mapToItem(sc, 270 + 30, it.height / 2 - 1), q = it.mapToItem(sc, 270 + 240 - 20, 0)
            out.push({ id: "lamp" + i, x0: p.x, x1: q.x, y: p.y, low: true })
        }
        out.push({ id: "floor", x0: 790, x1: 1270, floor: true })
    }
    Repeater {
        id: lampRep
        model: rv.r && !rv.mapped ? rv.r.lamps : []
        Item {
            id: lamp
            readonly property real gap: Math.min(76, (888 - 560) / Math.max(1, rv.r.lamps.length))
            x: 744; y: 560 + index * gap; width: 580; height: Math.min(60, gap - 4)
            readonly property int lv: modelData.on ? modelData.level : 0
            readonly property bool pk: rv.picked(index)
            // picked ones full; while any is picked the rest step back. Otherwise lit ones full, off ones dim.
            opacity: rv.sel.length ? (pk ? 1 : 0.45) : modelData.on ? 1 : 0.6
            Behavior on opacity { NumberAnimation { duration: 300 } }
            // its name: tap to pick it (and as many more as you like)
            Press {
                width: 250; height: parent.height; pressScale: 0.97; reachLeft: 30
                onTapped: rv.flip(index)
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter; width: 22; height: 22; radius: 11
                    color: lamp.pk ? "white" : "transparent"; border.width: 1.5; border.color: Qt.rgba(1, 1, 1, lamp.pk ? 1 : 0.4)
                    Icon { visible: lamp.pk; anchors.centerIn: parent; name: "check"; size: 14; color: "black" }
                }
                T { x: 38; y: 8; width: parent.width - 42; text: modelData.name; font.pixelSize: 22; color: "white" }
                Mono {
                    x: 38; y: 38; size: 11; color: Theme.w42
                    text: modelData.reachable === false ? "Not reachable" : modelData.plug === true ? "Smart plug · on or off" : (lamp.lv > 0 ? "Bulb · " + lamp.lv + "%" : "Bulb · off")
                }
            }
            // a bulb: its line to drag
            Item {
                id: ln
                visible: modelData.plug !== true
                x: 270; width: 240; height: 44; anchors.verticalCenter: parent.verticalCenter
                property real local: 0
                readonly property real f: lma.pressed ? local : lamp.lv / 100
                Rectangle { y: 21; width: parent.width; height: 2; color: Qt.rgba(1, 1, 1, 0.18) }
                RectangularShadow { y: 21; width: parent.width * ln.f; height: 2; color: rv.light; blur: 10; visible: width > 1 }
                Rectangle {
                    y: 21; width: parent.width * ln.f; height: 2; color: rv.light
                    Behavior on width { enabled: !lma.pressed; NumberAnimation { duration: 250 } }
                }
                Timer { id: lsend; interval: 150; onTriggered: room.setLampLevel(modelData.id, Math.round(ln.local * 100)) }
                MouseArea {
                    id: lma
                    anchors.fill: parent; preventStealing: true
                    enabled: modelData.reachable !== false
                    function at(x) { return Math.max(0, Math.min(1, x / width)) }
                    onPressed: (e) => { ln.local = at(e.x) }
                    onPositionChanged: (e) => { ln.local = at(e.x); if (!lsend.running) lsend.start() }
                    onReleased: { lsend.stop(); room.setLampLevel(modelData.id, Math.round(ln.local * 100)) }
                }
            }
            // its switch: every row has one, a plug's is all it has
            Toggle {
                anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
                on: modelData.on === true && modelData.reachable !== false; enabled: modelData.reachable !== false
                opacity: modelData.reachable === false ? 0.3 : 1
                onTapped: room.toggleLamp(modelData.id)
            }
        }
    }
    Calibrate { id: calv; z: 50; r: rv.r; hexes: rv.cs; open: rv.cal; onDone: rv.cal = false; first: rv.lamp ? rv.lamp.id : rv.selLamps.length ? rv.selLamps[0].id : "" }
}
