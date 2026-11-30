import QtQuick

// The Reminders screen, kept on this panel only (layout "C", from the tablet): the next one large on a card, with what
// to do about it (Done · In 1 hour · Tomorrow); on the right, how to add one — you ask the assistant ("Alexa, remind me
// to …") — and below it the rest: tap one to tick it off (tap again to bring it back), hold it to delete it (it slides
// away). Three at a time; the arrows go through the rest (swiping isn't reliable on this screen). The card's buttons
// and the list sit below the band that doesn't feel touch. "+ Add a reminder" starts the assistant listening for one.
Item {
    id: rv
    width: 1368; height: 912
    property bool shown: false
    readonly property var list: room.things.reminders || []
    readonly property var open_: list.filter(function (r) { return !r.done })
    readonly property var dueToday: list.filter(function (r) { return !r.done && (r.today || r.dueNow) })
    visible: opacity > 0.002
    opacity: shown ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Theme.fadeMs; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    function add() { room.listenFor("reminder") }
    readonly property bool sheetOpen: false

    component Rise: Item {
        id: rz
        property int order: 0
        opacity: rv.shown ? 1 : 0
        Behavior on opacity { SequentialAnimation { PauseAnimation { duration: rv.shown ? 120 + rz.order * 35 : 0 } NumberAnimation { duration: 600; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } } }
        transform: Translate {
            y: rv.shown ? 0 : 14
            Behavior on y { SequentialAnimation { PauseAnimation { duration: rv.shown ? 120 + rz.order * 35 : 0 } NumberAnimation { duration: 700; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } } }
        }
    }

    readonly property var next_: open_.length ? open_[0] : null              // (the list comes soonest first, done last)
    readonly property var rest: next_ ? list.filter(function (r) { return r.id !== next_.id }) : list

    function catSpots(sc, out) {
        if (next_) out.push({ id: "card", x0: card.mapToItem(sc, 60, 0).x, x1: card.mapToItem(sc, 560, 0).x, y: card.mapToItem(sc, 0, 0).y })
        grid.catSpots(sc, out)
        out.push({ id: "floor", x0: 330, x1: 1040, floor: true })
    }

    // ---------------------------------------------------------------- the next one, on its card
    Rise {
        order: 0
        x: 44; y: 126; width: 620; height: 744
        Rectangle { id: card; anchors.fill: parent; radius: 24; color: Qt.rgba(1, 1, 1, 0.07); border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.12) }
        Mono {
            id: remLbl
            x: 40; y: 42
            readonly property bool late: rv.next_ && rv.next_.dueNow
            color: rv.next_ && (rv.next_.today || rv.next_.dueNow) ? Theme.timer : Theme.w62
            text: !rv.next_ ? "Nothing waiting" : late ? "Overdue · " + rv.next_.when : rv.next_.when ? "Next up · " + rv.next_.when : "Next up · any time"
        }
        Serif {
            x: 40; y: 92; width: 540; visible: !rv.next_
            text: "All clear"; font.pixelSize: 110
        }
        Text {
            x: 40; y: 92 + 110 + 26; width: 540; visible: !rv.next_
            text: "Say “remind me to…” or tap + Add a reminder."; color: Theme.w62; wrapMode: Text.WordWrap
            font.pixelSize: 26; font.family: Theme.face; renderType: Text.QtRendering
        }
        Text {
            id: nt
            x: 40; y: 88; width: 540; visible: !!rv.next_
            text: rv.next_ ? rv.next_.text : ""
            color: "white"; wrapMode: Text.WordWrap; maximumLineCount: 4; elide: Text.ElideRight
            font.family: Theme.serif; font.weight: Theme.serifWeight; font.pixelSize: 72; lineHeight: 1.04
            font.letterSpacing: Theme.serifTrack * 72; renderType: Text.CurveRendering
        }
        Row {
            x: 40; y: 744 - 40 - 52; spacing: 12
            visible: !!rv.next_
            Chip { solid: true; text: "Done"; onTapped: room.toggleReminder(rv.next_.id) }
            Chip { text: "In 1 hour"; onTapped: room.snoozeReminder(rv.next_.id, "hour") }
            Chip { text: "Tomorrow"; onTapped: room.snoozeReminder(rv.next_.id, "tomorrow") }
        }
    }
    // how to add one: ask — the part you'd change is white, the pattern dimmed
    Rise {
        order: 1
        x: 764; y: 126; width: 560; height: 300
        Mono { text: "To add one, ask Alexa"; color: Theme.w62 }
        Column {
            y: 40; width: parent.width; spacing: 14
            Repeater {
                model: ["water the plants at six", "call the bank tomorrow"]
                Text {
                    width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.StyledText
                    color: "white"; font.pixelSize: 30; font.family: Theme.face; renderType: Text.QtRendering
                    text: "<font color=\"#8cffffff\">“Remind me to</font> " + modelData + "<font color=\"#8cffffff\">”</font>"
                }
            }
        }
        Mono {
            y: 40 + 2 * 50 + 22; width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.6; size: 12; color: Theme.w62
            text: "When one's due, Room chimes and keeps it on standby until you tick it off."
        }
    }

    // ---------------------------------------------------------------- the rest: three at a time
    Rise {
        order: 2
        x: 764; y: 524; width: 560; height: 346
        Mono { text: rv.next_ ? "After that" : "All reminders"; color: Theme.w62; visible: rv.rest.length > 0 }
        Mono { anchors.right: parent.right; visible: rv.rest.length > 0; text: "Tap to tick off · hold to delete"; color: Theme.w42 }
        Text { y: 40; visible: rv.rest.length === 0 && rv.list.length > 0; text: "Nothing else waiting."; color: Theme.w42; font.pixelSize: 26; font.family: Theme.face; renderType: Text.QtRendering }
        ListView {
            id: grid
            // where the cats can be: each row's line, on its right (clear of the words) — a reminder about the cats
            // is their favourite
            function catSpots(sc, out) {
                for (var i = 0; i < 3; i++) {
                    var idx = page * 3 + i; if (idx >= count) break
                    var m = rv.rest[idx]
                    var a = grid.mapToItem(sc, 330, i * 80 + 78)
                    var fav = /\b(cats?|kittens?|bebo|evan|litter|vet)\b/i.test(m.text || "")
                    out.push({ id: "row" + i, x0: a.x, x1: a.x + 200, y: a.y, fav: fav })
                }
            }
            y: 30; width: 560; height: 240
            interactive: false; clip: true
            model: rv.rest
            property int page: 0
            readonly property int pages: Math.max(1, Math.ceil(count / 3))
            onCountChanged: if (page >= pages) page = pages - 1
            contentY: page * 240
            Behavior on contentY { NumberAnimation { duration: 520; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            delegate: Item {
                id: row
                width: 560; height: 80
                property bool going: false
                opacity: going ? 0 : 1
                Behavior on opacity { NumberAnimation { duration: 420 } }
                transform: Translate { x: row.going ? -40 : 0; Behavior on x { NumberAnimation { duration: 450; easing.type: Easing.InCubic } } }
                Timer { id: gone; interval: 450; onTriggered: room.deleteReminder(modelData.id) }
                Press {
                    anchors.fill: parent; pressScale: 0.985
                    onTapped: room.toggleReminder(modelData.id)
                    onHeld: { row.going = true; gone.start() }
                    Rectangle {         // the tick
                        x: 0; anchors.verticalCenter: parent.verticalCenter; width: 30; height: 30; radius: 15
                        color: modelData.done ? "#ffbe7a" : "transparent"
                        border.width: modelData.done ? 0 : 2; border.color: Qt.rgba(1, 1, 1, 0.5)
                        Behavior on color { ColorAnimation { duration: 300 } }
                        Icon { anchors.centerIn: parent; visible: modelData.done; name: "check"; size: 16; color: "#1a0f08" }
                    }
                    Column {
                        x: 50; anchors.verticalCenter: parent.verticalCenter; spacing: 4
                        opacity: modelData.done ? 0.45 : 1
                        Behavior on opacity { NumberAnimation { duration: 400 } }
                        Text {
                            width: 500; elide: Text.ElideRight
                            text: modelData.text; color: "white"; font.strikeout: modelData.done
                            font.family: Theme.face; font.pixelSize: 26; renderType: Text.QtRendering
                        }
                        Mono {
                            visible: (modelData.when || "") !== ""
                            size: 12; text: modelData.when || ""
                            color: !modelData.done && (modelData.today || modelData.dueNow) ? Theme.timer : Theme.w62
                        }
                    }
                }
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Qt.rgba(1, 1, 1, 0.1) }
            }
        }
        Chip { y: 290; solid: true; text: "+ Add a reminder"; onTapped: rv.add() }
        Row {           // more than three: the arrows go through them
            anchors.right: parent.right; y: 290; spacing: 10
            visible: grid.pages > 1
            Mono {
                anchors.verticalCenter: parent.verticalCenter; rightPadding: 6; color: Theme.w62
                text: (grid.page * 3 + 1) + "–" + Math.min(grid.count, grid.page * 3 + 3) + " of " + grid.count
            }
            Chip { text: "‹"; padX: 22; opacity: grid.page > 0 ? 1 : 0.35; enabled: grid.page > 0; onTapped: grid.page-- }
            Chip { text: "›"; padX: 22; opacity: grid.page < grid.pages - 1 ? 1 : 0.35; enabled: grid.page < grid.pages - 1; onTapped: grid.page++ }
        }
    }
}
