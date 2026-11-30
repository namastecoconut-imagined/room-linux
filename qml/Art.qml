import QtQuick
import QtQuick.Effects
// A cover for the redesign: rounded corners cut sharp at any size (shaders/roundimg), a new cover fading in over the
// old one once it's loaded — never a blank. Before any cover (or with none), a soft gradient in the song's colours.
Item {
    id: a
    property string source: ""
    property real radius: 14
    property var rgb: [201, 185, 163]
    property var rgb2: [44, 40, 34]
    property int fade: 700
    property bool liked: false            // "Liked songs": Spotify's own tile, a heart on purple-blue

    property int front: 0
    readonly property bool anyShown: sa.opacity > 0.01 || sb.opacity > 0.01
    // a thumbnail (the Mac's browser hands AirPlay a 120-pixel one) on a big cover, shown honestly (the tablet's "D"):
    // the picture small and sharp in the middle at its own shape, on a soft wash of its own colours — not stretched
    readonly property Image shownImg: front === 0 ? ia : ib
    readonly property bool thumb: !liked && source !== "" && width >= 300 && shownImg.status === Image.Ready
                                  && Math.max(shownImg.implicitWidth, shownImg.implicitHeight) < 500
    onSourceChanged: load()
    Component.onCompleted: load()
    function load() {
        var top = front === 0 ? ia : ib
        if (source === "") { sa.opacity = 0; sb.opacity = 0; return }
        if (top.source == source && shownImg.status === Image.Ready) return
        var next = front === 0 ? ib : ia
        if (next.source == source && next.status === Image.Ready) { show(next); return }
        next.source = source
    }
    function show(img) {
        if (img.source != a.source) return
        var s = img === ia ? sa : sb, o = img === ia ? sb : sa
        front = img === ia ? 0 : 1
        s.z = 1; o.z = 0; s.opacity = 1; o.opacity = 0
    }
    Rectangle {
        anchors.fill: parent; radius: a.radius
        visible: !a.liked
        opacity: a.anyShown ? 0 : 1
        Behavior on opacity { NumberAnimation { duration: a.fade } }
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.rgb(a.rgb) }
            GradientStop { position: 1; color: Theme.rgb(a.rgb2) }
        }
    }
    Rectangle {
        anchors.fill: parent; radius: a.radius
        visible: a.liked
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "#4a2fc4" }
            GradientStop { position: 1; color: "#8fb7ff" }
        }
        Icon { anchors.centerIn: parent; name: "heartOn"; size: parent.width * 0.32; color: "white" }
    }
    Image { id: ia; visible: false; asynchronous: true; cache: true; sourceSize: Qt.size(640, 640); onStatusChanged: if (status === Image.Ready) a.show(ia) }
    Image { id: ib; visible: false; asynchronous: true; cache: true; sourceSize: Qt.size(640, 640); onStatusChanged: if (status === Image.Ready) a.show(ib) }
    component Pic: ShaderEffect {
        property variant source
        property real radius: a.radius
        property real aa: 1 / Math.max(1, Theme.px * a.scale)
        property real aspect: 1
        property size size: Qt.size(width, height)
        anchors.fill: parent
        opacity: 0
        visible: opacity > 0.001 && !a.liked
        Behavior on opacity { NumberAnimation { duration: a.fade; easing.type: Easing.InOutQuad } }
        fragmentShader: shaderDir + "roundimg.frag.qsb"
    }
    Item {
        anchors.fill: parent
        layer.enabled: a.thumb
        layer.effect: MultiEffect { blurEnabled: true; blur: 1; blurMax: 64; brightness: -0.08; autoPaddingEnabled: false }
        Pic { id: sa; source: ia; aspect: ia.implicitHeight > 0 ? ia.implicitWidth / ia.implicitHeight : 1 }
        Pic { id: sb; source: ib; aspect: ib.implicitHeight > 0 ? ib.implicitWidth / ib.implicitHeight : 1 }
    }
    Item {
        anchors.fill: parent
        visible: a.thumb
        Rectangle {
            anchors.fill: parent; radius: a.radius
            gradient: Gradient {
                GradientStop { position: 0; color: Qt.rgba(14 / 255, 6 / 255, 22 / 255, 0.12) }
                GradientStop { position: 1; color: Qt.rgba(14 / 255, 6 / 255, 22 / 255, 0.62) }
            }
        }
        Item {
            readonly property real iw: Math.max(1, a.shownImg.implicitWidth)
            readonly property real ih: Math.max(1, a.shownImg.implicitHeight)
            readonly property real k: Math.min(a.width * 0.714 / iw, a.height * 0.714 / ih)
            anchors.centerIn: parent
            width: iw * k; height: ih * k
            RectangularShadow { anchors.fill: parent; offset.y: 6; blur: 24; radius: small.radius; color: Qt.rgba(0, 0, 0, 0.35) }
            ShaderEffect {
                id: small
                anchors.fill: parent
                property variant source: a.shownImg
                property real radius: Math.max(4, 10 * a.width / 560)
                property real aa: 1 / Math.max(1, Theme.px * a.scale)
                property real aspect: parent.iw / parent.ih
                property size size: Qt.size(width, height)
                fragmentShader: shaderDir + "roundimg.frag.qsb"
            }
            Rectangle { anchors.fill: parent; radius: small.radius; color: "transparent"; border.width: 1; border.color: Qt.rgba(1, 1, 1, 0.18) }
        }
    }
}
