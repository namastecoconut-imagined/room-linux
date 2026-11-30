import QtQuick

// Each lamp's own colours, set by eye (over the Room screen, from "Calibrate" beside its colour dots). Bulbs don't
// agree on what a number means: the same "blue" is one thing on a WiZ bulb, another on the Qubo, something else again
// on the ZunPulse. So for one lamp and one dot at a time: drag Hue and Strength — the lamp follows as you drag —
// until the lamp looks like the dot, then Save. From then on that dot sends that lamp those numbers (room/lights.py:
// cal_get / cal_try / cal_save, kept in ~/.local/state/room/colours.json). A lamp on a plug has no colour: not listed.
// To read: the title, the two big dots (y 118–500 doesn't answer touch). To touch: everything from y 524 down.
Item {
    id: cal
    width: 1368; height: 912
    property var r: null                          // the room
    property bool open: false
    property string first: ""                     // a lamp to start on (the one picked in the room, if any)
    signal done()
    property var hexes: []                        // the screen's colour dots (RoomView.cs)
    readonly property var names: ["Coral", "Amber", "Yellow", "Pink", "Violet", "Blue", "Mint"]
    readonly property var bulbs: {
        var out = [], l = r && r.lamps ? r.lamps : []
        for (var i = 0; i < l.length; i++) if (l[i].plug !== true) out.push(l[i])
        return out
    }
    property int li: 0                            // which lamp
    property int ci: 0                            // which colour
    property real h: 0                            // hue 0–360
    property real s: 1                            // strength 0–1
    property bool kept: false                     // this lamp has its own numbers for this colour
    property bool changed: false                  // dragged since it was loaded or saved
    readonly property var bulb: bulbs.length ? bulbs[Math.min(li, bulbs.length - 1)] : null
    readonly property color sent: Qt.hsva(h / 360, s, 1, 1)

    visible: opacity > 0.001
    opacity: open ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Theme.fadeMs } }
    onOpenChanged: if (open) {
        var k = -1
        for (var i = 0; i < bulbs.length; i++) if (bulbs[i].id === first) k = i
        li = k >= 0 ? k : Math.min(li, Math.max(0, bulbs.length - 1)); load(true)
    }

    function load(show) {
        if (!bulb) return
        var g = room.calGet(bulb.id, names[ci])
        h = g[0]; s = g[1]; kept = g[2] === true; changed = false
        if (show) room.calTry(bulb.id, names[ci], h, s)
    }
    function push() { if (bulb) room.calTry(bulb.id, names[ci], h, s) }

    Rectangle { anchors.fill: parent; color: "#0c0a09"; opacity: 0.985 }
    MouseArea { anchors.fill: parent }             // (nothing underneath answers while this is up)

    // ---------------------------------------------------------------- to read
    Column {
        x: 44; y: 126; spacing: 18
        Serif { text: "Calibrate colours"; font.pixelSize: 84 }
        Mono {
            color: Theme.w62
            text: !cal.bulb ? "This room has no bulb with colours"
                  : cal.bulb.name + " · " + cal.names[cal.ci] + " · " + (cal.changed ? "not saved" : cal.kept ? "your own" : "standard")
        }
        T {
            width: 560; wrapMode: Text.WordWrap; elide: Text.ElideNone; topPadding: 26
            color: Theme.w62; font.pixelSize: 21; lineHeight: 1.3
            text: "Pick a lamp and a colour. Drag Hue and Strength until the lamp looks like the dot on the left, then Save."
        }
    }
    Row {
        x: 760; y: 170; spacing: 70
        Repeater {
            model: [["On the screen", cal.hexes.length > cal.ci ? cal.hexes[cal.ci] : "#000"], ["Sent to the lamp", cal.sent]]
            Column {
                spacing: 22
                Rectangle {
                    width: 210; height: 210; radius: 105; color: modelData[1]
                    border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.14)
                }
                Mono { anchors.horizontalCenter: parent.horizontalCenter; text: modelData[0]; color: Theme.w62 }
            }
        }
    }

    // ---------------------------------------------------------------- which lamp, which colour
    Mono { x: 44; y: 524; text: "Lamp"; color: Theme.w62 }
    Row {
        x: 44; y: 550; spacing: 10
        Repeater {
            model: cal.bulbs
            Press {
                readonly property bool sel: index === cal.li
                width: Math.min(190, lab.implicitWidth + 32); height: lab.implicitHeight + 24; pressScale: 0.95
                onTapped: { cal.li = index; cal.load(true) }
                Rectangle {
                    anchors.fill: parent; radius: 8
                    color: parent.sel ? "white" : "transparent"
                    border.width: parent.sel ? 0 : 1; border.color: Qt.rgba(1, 1, 1, 0.18)
                }
                Mono { id: lab; anchors.centerIn: parent; width: Math.min(implicitWidth, 158); text: modelData.name; color: parent.sel ? "#1a0f08" : Qt.rgba(1, 1, 1, 0.7) }
            }
        }
    }
    Mono { x: 44; y: 640; text: "Colour"; color: Theme.w62 }
    Row {
        x: 44; y: 668; spacing: 14
        Repeater {
            model: cal.hexes
            Press {
                width: 44; height: 44; pressScale: 0.94
                readonly property bool sel: index === cal.ci
                onTapped: { cal.ci = index; cal.load(true) }
                Rectangle { anchors.centerIn: parent; visible: parent.sel; width: 54; height: 54; radius: 27; color: "white" }
                Rectangle { anchors.centerIn: parent; visible: parent.sel; width: 50; height: 50; radius: 25; color: "black" }
                Rectangle { anchors.fill: parent; radius: 22; color: modelData }
            }
        }
    }

    // ---------------------------------------------------------------- hue and strength: the lamp follows the drag
    component Line: Item {
        id: ln
        property real f: 0                         // 0…1
        property Gradient grad                     // the line's colours, left to right
        property color dot: "white"
        signal moved(real f)
        signal dropped()
        width: 580; height: 56
        Rectangle {
            y: 24; width: parent.width; height: 8; radius: 4
            gradient: ln.grad
        }
        Rectangle {
            property real d: lma.pressed ? 44 : 32
            Behavior on d { NumberAnimation { duration: 200; easing.type: Easing.OutBack } }
            x: parent.width * ln.f - d / 2; y: 28 - d / 2; width: d; height: d; radius: d / 2
            color: ln.dot; border.width: 3; border.color: "white"
        }
        MouseArea {
            id: lma
            anchors.fill: parent; anchors.margins: -10; preventStealing: true
            function at(x) { return Math.max(0, Math.min(1, (x - 10) / ln.width)) }
            onPressed: (e) => ln.moved(at(e.x))
            onPositionChanged: (e) => ln.moved(at(e.x))
            onReleased: ln.dropped()
        }
    }
    Timer { id: send; interval: 250; onTriggered: cal.push() }       // (a lamp through Alexa takes about a second a change)

    Item {
        x: 744; y: 524; width: 580; height: 20
        Mono { text: "Hue · drag"; color: Theme.w62 }
        Mono { anchors.right: parent.right; text: Math.round(cal.h) + "°"; color: Theme.w62 }
    }
    Line {
        x: 744; y: 544
        f: cal.h / 360; dot: Qt.hsva(cal.h / 360, 1, 1, 1)
        grad: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#ff0000" }
            GradientStop { position: 0.1667; color: "#ffff00" }
            GradientStop { position: 0.3333; color: "#00ff00" }
            GradientStop { position: 0.5; color: "#00ffff" }
            GradientStop { position: 0.6667; color: "#0000ff" }
            GradientStop { position: 0.8333; color: "#ff00ff" }
            GradientStop { position: 1; color: "#ff0000" }
        }
        onMoved: (v) => { cal.h = Math.min(359.9, v * 360); cal.changed = true; if (!send.running) send.start() }
        onDropped: { send.stop(); cal.push() }
    }
    Item {
        x: 744; y: 640; width: 580; height: 20
        Mono { text: "Strength · drag"; color: Theme.w62 }
        Mono { anchors.right: parent.right; text: Math.round(cal.s * 100) + "%"; color: Theme.w62 }
    }
    Line {
        x: 744; y: 660
        f: cal.s; dot: cal.sent
        grad: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "white" }
            GradientStop { position: 1; color: Qt.hsva(cal.h / 360, 1, 1, 1) }
        }
        onMoved: (v) => { cal.s = v; cal.changed = true; if (!send.running) send.start() }
        onDropped: { send.stop(); cal.push() }
    }

    // ---------------------------------------------------------------- keep it, undo it, leave
    Row {
        x: 44; y: 824; spacing: 12
        Repeater {
            model: ["Save", "Back to standard", "Done"]
            Press {
                readonly property bool main: index === 0
                readonly property bool can: index === 0 ? cal.bulb !== null && cal.changed : index === 1 ? cal.kept || cal.changed : true
                width: bl.implicitWidth + 44; height: 64; pressScale: 0.96
                enabled: can; opacity: can ? 1 : 0.35
                onTapped: {
                    if (index === 0) { room.calSave(cal.bulb.id, cal.names[cal.ci], cal.h, cal.s); cal.kept = true; cal.changed = false }
                    else if (index === 1) { room.calReset(cal.bulb.id, cal.names[cal.ci]); cal.load(true) }
                    else cal.done()          // (RoomView closes it: setting open here would cut it loose from RoomView)
                }
                Rectangle {
                    anchors.fill: parent; radius: 16
                    color: parent.main ? "white" : Qt.rgba(1, 1, 1, 0.11); border.width: parent.main ? 0 : 1; border.color: Qt.rgba(1, 1, 1, 0.08)
                }
                Mono { id: bl; anchors.centerIn: parent; text: modelData; color: parent.main ? "#1a0f08" : "white" }
            }
        }
    }
}
