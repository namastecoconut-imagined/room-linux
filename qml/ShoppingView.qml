import QtQuick
import QtQuick.Controls.Basic

// The Shopping list screen: what's still to get, large on a card, with how to add — type it (the on-screen keyboard
// comes up) or ask the assistant ("Alexa, add milk to the list"); on the right the list itself: tap one to tick it
// off (it drops to the bottom, struck through; tap again to bring it back), hold it to delete it (it slides away).
// Four at a time; the arrows go through the rest. "Clear got" takes the ticked ones away. Everything you touch sits
// below the band that doesn't feel touch (y 118–500); the text box sits just above where the keyboard rises.
Item {
    id: sv
    width: 1368; height: 912
    property bool shown: false
    readonly property var list: room.things.shopping || []
    readonly property var toGet: list.filter(function (i) { return !i.done })
    readonly property var got: list.filter(function (i) { return i.done })
    visible: opacity > 0.002
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Theme.fadeMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    onShownChanged: if (!shown) { box.text = ""; box.focus = false }
    function add() { var t = box.text.trim(); if (t.length) { room.addItem(t); box.text = "" } }
    function ask() { room.listenFor("shopping") }

    component Rise: Item {
        id: rz
        property int order: 0
        opacity: sv.shown ? 1 : 0
        Behavior on opacity { SequentialAnimation { PauseAnimation { duration: sv.shown ? 120 + rz.order * 35 : 0 } NumberAnimation { duration: 600; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } } }
        transform: Translate {
            y: sv.shown ? 0 : 14
            Behavior on y { SequentialAnimation { PauseAnimation { duration: sv.shown ? 120 + rz.order * 35 : 0 } NumberAnimation { duration: 700; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } } }
        }
    }

    function catSpots(sc, out) {
        out.push({ id: "card", x0: card.mapToItem(sc, 60, 0).x, x1: card.mapToItem(sc, 560, 0).x, y: card.mapToItem(sc, 0, 0).y })
        grid.catSpots(sc, out)
        out.push({ id: "floor", x0: 330, x1: 1040, floor: true })
    }

    // ---------------------------------------------------------------- the card: how many, the first few, and the box to add one
    Rise {
        order: 0
        x: 44; y: 126; width: 620; height: 744
        Rectangle { id: card; anchors.fill: parent; radius: 24; color: Qt.rgba(1, 1, 1, 0.07); border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.12) }
        Mono { x: 40; y: 42; color: Theme.w62; text: sv.toGet.length ? "Shopping · " + sv.toGet.length + " to get" + (sv.got.length ? " · " + sv.got.length + " got" : "") : sv.got.length ? "Shopping · all got" : "Shopping" }
        Serif {
            id: empty
            x: 40; y: 92; width: 540; visible: sv.toGet.length === 0
            text: sv.got.length ? "All got" : "Nothing to get"; font.pixelSize: 96
            fontSizeMode: Text.HorizontalFit; minimumPixelSize: 40      // (never wider than the card)
        }
        Text {
            x: 40; y: empty.y + empty.contentHeight + 26; width: 540; visible: sv.toGet.length === 0
            text: "Type something below, or say “add milk to the list”."; color: Theme.w62; wrapMode: Text.WordWrap
            font.pixelSize: 26; font.family: Theme.face; renderType: Text.QtRendering
        }
        // the first few to get, large
        Column {
            x: 40; y: 88; width: 540; spacing: 2
            visible: sv.toGet.length > 0
            Repeater {
                model: sv.toGet.slice(0, 4)
                Text {
                    width: 540; elide: Text.ElideRight
                    text: modelData.text; color: "white"
                    font.family: Theme.serif; font.weight: Theme.serifWeight; font.pixelSize: 56; lineHeight: 1.1
                    font.letterSpacing: Theme.serifTrack * 56; renderType: Text.CurveRendering
                }
            }
        }
        // to add one: the box (the keyboard rises to just under it), Enter adds and leaves the box for the next
        Mono { x: 40; y: 352; color: Theme.w62; text: "Add something" }
        TextField {
            id: box
            property string enterLabel: "Add"
            property bool enterAccepts: true
            x: 40; y: 380; width: 540 - 120; height: 50
            placeholderText: "milk, eggs, coffee…"; placeholderTextColor: Theme.w42
            font.family: Theme.face; font.pixelSize: 28
            color: "white"
            leftPadding: 0; topPadding: 0; bottomPadding: 0
            background: Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Qt.rgba(1, 1, 1, box.activeFocus ? 0.6 : 0.2) }
            inputMethodHints: Qt.ImhNoPredictiveText
            onAccepted: sv.add()
        }
        Chip { x: 40 + 540 - 100; y: 383; solid: true; text: "Add"; padX: 24; onTapped: sv.add() }
        Row {
            x: 40; y: 744 - 40 - 44; spacing: 12
            Chip { text: "Ask Alexa"; onTapped: sv.ask() }
            Chip { visible: sv.got.length > 0; text: "Clear got"; onTapped: room.clearGot() }
        }
    }
    // how to ask: the part you'd change is white, the pattern dimmed
    Rise {
        order: 1
        x: 764; y: 126; width: 560; height: 300
        Mono { text: "Or ask Alexa"; color: Theme.w62 }
        Column {
            y: 40; width: parent.width; spacing: 14
            Repeater {
                model: [["Add", "eggs and butter", "to the list"], ["We need", "cat litter", ""], ["Got the", "milk", ""]]
                Text {
                    width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.StyledText
                    color: "white"; font.pixelSize: 30; font.family: Theme.face; renderType: Text.QtRendering
                    text: "<font color=\"#8cffffff\">“" + modelData[0] + "</font> " + modelData[1] + (modelData[2] ? " <font color=\"#8cffffff\">" + modelData[2] + "”</font>" : "<font color=\"#8cffffff\">”</font>")
                }
            }
        }
        Mono {
            y: 40 + 3 * 50 + 22; width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.6; size: 12; color: Theme.w62
            text: "“What's on the list?” reads it out. The list stays on this panel."
        }
    }

    // ---------------------------------------------------------------- the list: four at a time, to get first, got last
    Rise {
        order: 2
        x: 764; y: 524; width: 560; height: 346
        Mono { text: "The list"; color: Theme.w62; visible: sv.list.length > 0 }
        Mono { anchors.right: parent.right; visible: sv.list.length > 0; text: "Tap to tick off · hold to delete"; color: Theme.w42 }
        Text { y: 40; visible: sv.list.length === 0; text: "Nothing on it."; color: Theme.w42; font.pixelSize: 26; font.family: Theme.face; renderType: Text.QtRendering }
        ListView {
            id: grid
            // where the cats can be: each row's line, on its right (clear of the words) — anything for the cats is
            // their favourite
            function catSpots(sc, out) {
                for (var i = 0; i < 4; i++) {
                    var idx = page * 4 + i; if (idx >= count) break
                    var m = sv.list[idx]
                    var a = grid.mapToItem(sc, 330, i * 70 + 68)
                    var fav = /\b(cats?|kittens?|bebo|evan|litter|treats?|tuna|fish)\b/i.test(m.text || "")
                    out.push({ id: "row" + i, x0: a.x, x1: a.x + 200, y: a.y, fav: fav })
                }
            }
            y: 30; width: 560; height: 280
            interactive: false; clip: true
            model: sv.list
            property int page: 0
            readonly property int pages: Math.max(1, Math.ceil(count / 4))
            onCountChanged: if (page >= pages) page = pages - 1
            contentY: page * 280
            Behavior on contentY { NumberAnimation { duration: 520; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            delegate: Item {
                id: row
                width: 560; height: 70
                property bool going: false
                opacity: going ? 0 : 1
                Behavior on opacity { NumberAnimation { duration: 420 } }
                transform: Translate { x: row.going ? -40 : 0; Behavior on x { NumberAnimation { duration: 450; easing.type: Easing.InCubic } } }
                Timer { id: gone; interval: 450; onTriggered: room.deleteItem(modelData.id) }
                Press {
                    anchors.fill: parent; pressScale: 0.985
                    onTapped: room.toggleItem(modelData.id)
                    onHeld: { row.going = true; gone.start() }
                    Rectangle {         // the tick
                        x: 0; anchors.verticalCenter: parent.verticalCenter; width: 30; height: 30; radius: 15
                        color: modelData.done ? "#ffbe7a" : "transparent"
                        border.width: modelData.done ? 0 : 2; border.color: Qt.rgba(1, 1, 1, 0.5)
                        Behavior on color { ColorAnimation { duration: 300 } }
                        Icon { anchors.centerIn: parent; visible: modelData.done; name: "check"; size: 16; color: "#1a0f08" }
                    }
                    Text {
                        x: 50; width: 500; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight
                        text: modelData.text; color: "white"; font.strikeout: modelData.done
                        opacity: modelData.done ? 0.45 : 1
                        Behavior on opacity { NumberAnimation { duration: 400 } }
                        font.family: Theme.face; font.pixelSize: 26; renderType: Text.QtRendering
                    }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Qt.rgba(1, 1, 1, 0.1) }
            }
        }
        Row {           // more than four: the arrows go through them
            anchors.right: parent.right; y: 318; spacing: 10
            visible: grid.pages > 1
            Mono {
                anchors.verticalCenter: parent.verticalCenter; rightPadding: 6; color: Theme.w62
                text: (grid.page * 4 + 1) + "–" + Math.min(grid.count, grid.page * 4 + 4) + " of " + grid.count
            }
            Chip { text: "‹"; padX: 22; opacity: grid.page > 0 ? 1 : 0.35; enabled: grid.page > 0; onTapped: grid.page-- }
            Chip { text: "›"; padX: 22; opacity: grid.page < grid.pages - 1 ? 1 : 0.35; enabled: grid.page < grid.pages - 1; onTapped: grid.page++ }
        }
    }
}
