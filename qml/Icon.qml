import QtQuick
import QtQuick.Shapes
// Line icons on a 24-unit grid.
Item {
    id: i
    property string name
    property real size: 24
    property color color: Theme.tx
    property bool filled: name === "play" || name === "pause" || name === "next" || name === "prev" || name === "heartOn" || name === "shiftOn"
    width: size; height: size
    readonly property var paths: ({
        "bulb": "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z",
        "mic": "M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3",
        "play": "M7 4.5v15l12-7.5z",
        "pause": "M6 5h4v14H6zM14 5h4v14h-4z",
        "next": "M6 6v12l9-6zM16 6h2v12h-2z",
        "prev": "M18 6v12l-9-6zM6 6h2v12H6z",
        "speaker": "M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM12 11a3 3 0 1 0 0 6 3 3 0 1 0 0-6zM12 7v.1",
        "timer": "M12 5a8 8 0 1 0 0 16 8 8 0 1 0 0-16zM12 9v4l2.5 2M9 2h6",
        "back": "M15 5l-7 7 7 7",
        "power": "M12 3v8M6.3 6.3a8 8 0 1 0 11.4 0",
        "moon": "M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z",
        "read": "M12 5L1 3v17l11 2 11-2V3zM12 5v17",
        "movie": "M5.5 5h13A2.5 2.5 0 0 1 21 7.5v9a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 16.5v-9A2.5 2.5 0 0 1 5.5 5zM9.5 8.5l6 3.5-6 3.5z",
        "wake": "M5 15a7 7 0 0 1 14 0M2 15h20M12 2v3M4 6l1.8 1.8M20 6l-1.8 1.8",
        "heart": "M12 20s-7-4.4-7-9.6A3.9 3.9 0 0 1 12 8a3.9 3.9 0 0 1 7 2.4C19 15.6 12 20 12 20z",
        "heartOn": "M12 20s-7-4.4-7-9.6A3.9 3.9 0 0 1 12 8a3.9 3.9 0 0 1 7 2.4C19 15.6 12 20 12 20z",
        "lib": "M7.5 5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 1 0 0-5zM16.5 5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 1 0 0-5zM7.5 14a2.5 2.5 0 1 0 0 5 2.5 2.5 0 1 0 0-5zM16.5 14a2.5 2.5 0 1 0 0 5 2.5 2.5 0 1 0 0-5z",
        "cloud": "M7 18h10a4 4 0 0 0 .6-7.96A6 6 0 0 0 6.2 9.6 4.2 4.2 0 0 0 7 18z",
        "check": "M5 12.5l4.5 4.5L19 7.5",
        "scenes": "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18zM12 3v18",
        "plus": "M12 5v14M5 12h14",
        "close": "M6 6l12 12M18 6L6 18",
        "alarm": "M12 6a7 7 0 1 0 0 14 7 7 0 1 0 0-14zM12 9.5V13l2 1.5M4 5.5l3-2.5M20 5.5l-3-2.5",
        "umbrella": "M12 3a9 9 0 0 1 9 9H3a9 9 0 0 1 9-9zM12 12v6a2 2 0 0 0 4 0",
        "trash": "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13",
        "settings": "M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4",
        "globe": "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18zM3.5 9h17M3.5 15h17M12 3c-2.4 2.6-3.6 5.6-3.6 9s1.2 6.4 3.6 9M12 3c2.4 2.6 3.6 5.6 3.6 9s-1.2 6.4-3.6 9",
        "set": "M4 7h10M18 7h2M4 17h4M12 17h8M18 7a2 2 0 1 1-4 0a2 2 0 1 1 4 0M12 17a2 2 0 1 1-4 0a2 2 0 1 1 4 0",
        "chev": "M9 5l7 7-7 7",
        "shift": "M12 4l8 8h-4.5v7h-7v-7H4z",
        "shiftOn": "M12 4l8 8h-4.5v7h-7v-7H4z",
        "bksp": "M9 5h11a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H9l-6-7zM12 9.5l5 5M17 9.5l-5 5",
        "kbdown": "M6 9l6 6 6-6",
        "open": "M7 17L17 7M8.5 7H17v8.5",
        "dim": "M12 8a4 4 0 1 0 0 8 4 4 0 1 0 0-8zM12 3v1.5M12 19.5V21M3 12h1.5M19.5 12H21M5.6 5.6l1 1M17.4 17.4l1 1M5.6 18.4l1-1M17.4 6.6l1-1",
        // the sky, drawn (Home's weather; from the tablet): sun or moon, cloud, rain, snow, storm, fog — lines only
        "wxSun": "M12 7.4a4.6 4.6 0 1 0 0 9.2 4.6 4.6 0 1 0 0-9.2zM12 2v2.5M12 19.5V22M2 12h2.5M19.5 12H22M4.9 4.9l1.8 1.8M17.3 17.3l1.8 1.8M4.9 19.1l1.8-1.8M17.3 6.7l1.8-1.8",
        "wxMoon": "M19 14.5A7.5 7.5 0 1 1 9.5 5a6 6 0 0 0 9.5 9.5z",
        "wxCloud": "M7 18h10.5a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 18z",
        "wxPartSun": "M8 3v1.5M3 8h1.5M4.5 4.5l1 1M11.5 4.5l-1 1M10.8 9.5A3.3 3.3 0 1 0 5.2 11.6M9.5 20h8.5a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6 1.2A2.9 2.9 0 0 0 9.5 20z",
        "wxPartMoon": "M11 9.2A4 4 0 1 1 6.3 4.5a3.2 3.2 0 0 0 4.7 4.7zM9.5 20h8.5a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6 1.2A2.9 2.9 0 0 0 9.5 20z",
        "wxRain": "M7 14h10.5a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 14zM8.5 17l-1 3M12.5 17l-1 3M16.5 17l-1 3",
        "wxSnow": "M7 14h10.5a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 14zM8 18.5v.1M12 19v.1M16 18.5v.1",
        "wxStorm": "M7 14h10.5a4 4 0 0 0 .5-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 14zM12.5 15.5l-2 3h3l-2 3",
        "wxFog": "M4 8h16M6 12h12M4 16h16"
    })
    Shape {
        anchors.fill: parent
        scale: i.size / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: i.filled ? "transparent" : i.color
            fillColor: i.filled ? i.color : "transparent"
            strokeWidth: 1.6
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: i.paths[i.name] || "" }
        }
    }
}
