import QtQuick
// The Pixel screen's own ground (shaders/pixelbg.frag): black, a lattice of dots like the display's unlit LEDs, lit
// warm around the display and slowly moving. Over Room's usual background while the Pixel screen is up (which stops
// drawing underneath it, so the two aren't both running).
ShaderEffect {
    id: pb
    property bool running: false
    property vector2d size: Qt.vector2d(width, height)
    property vector2d centre: Qt.vector2d(1153 + 40, 308 + 40)      // the display preview's middle (this sits 40 px out)
    property real t: 0
    property real pitch: 16
    property color warm: "#ffbe7a"
    readonly property bool covers: opacity > 0.999
    fragmentShader: shaderDir + "pixelbg.frag.qsb"
    Timer { interval: 50; repeat: true; running: pb.running && pb.visible; onTriggered: pb.t = (Date.now() / 1000) % 100000 }
    Component.onCompleted: t = (Date.now() / 1000) % 100000
}
