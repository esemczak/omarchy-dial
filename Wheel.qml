import QtQuick
import QtQuick.Shapes
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// Draws the radial menu or the "selecting" pill. Never takes focus or clicks.
OverlayWindow {
  id: root

  property bool open: false
  property int index: 0
  property string currentTool: ""
  property bool selecting: false
  property var tools: []
  property var labelFor: function(tool) { return tool }
  property string selectingText: ""

  readonly property var icons: ({
    scroll: "\u{F1552}", select: "\u{F05E7}", zoom: "\u{F06ED}", volume: "\u{F057E}",
    brightness: "\u{F00DF}", undo: "\u{F054D}", windows: "\u{F056C}", media: "\u{F040E}"
  })
  readonly property real slice: tools.length > 0 ? 360 / tools.length : 360
  readonly property int diameter: Style.space(380)
  readonly property int thickness: Style.space(104)
  readonly property real middle: (diameter - thickness) / 2

  shown: open || selecting
  shownKeyboardFocus: WlrKeyboardFocus.None
  WlrLayershell.namespace: "omarchy-dial"
  mask: Region {}

  // Keeps counting past a full turn so the highlight takes the short way round.
  property real pointer: 0
  onIndexChanged: {
    var delta = (index * slice - pointer) % 360
    if (delta > 180) delta -= 360
    if (delta < -180) delta += 360
    pointer += delta
  }

  Item {
    id: wheel
    visible: root.open
    anchors.centerIn: parent
    width: root.diameter
    height: root.diameter
    opacity: root.open ? 1 : 0
    scale: root.open ? 1 : 0.96
    Behavior on opacity { NumberAnimation { duration: Style.duration(140); easing.type: Easing.OutCubic } }
    Behavior on scale { NumberAnimation { duration: Style.duration(140); easing.type: Easing.OutCubic } }

    Rectangle {
      anchors.fill: parent
      radius: width / 2
      color: Util.alpha(Commons.Color.background, 0.96)
      border.width: Math.max(1, Style.space(2))
      border.color: Commons.Color.popups.border
    }

    Shape {
      anchors.fill: parent
      preferredRendererType: Shape.CurveRenderer
      ShapePath {
        strokeColor: Util.alpha(Commons.Color.accent, 0.28)
        strokeWidth: root.thickness - Style.space(14)
        fillColor: "transparent"
        capStyle: ShapePath.FlatCap
        PathAngleArc {
          centerX: root.diameter / 2
          centerY: root.diameter / 2
          radiusX: root.middle
          radiusY: root.middle
          startAngle: arc.angle - 90 - root.slice / 2 + 1.5
          sweepAngle: root.slice - 3
        }
      }
    }

    QtObject {
      id: arc
      property real angle: root.pointer
      Behavior on angle { NumberAnimation { duration: Style.duration(110); easing.type: Easing.OutCubic } }
    }

    Rectangle {
      anchors.centerIn: parent
      width: root.diameter - 2 * root.thickness
      height: width
      radius: width / 2
      color: Commons.Color.background
      border.width: 1
      border.color: Util.alpha(Commons.Color.popups.border, 0.4)

      Text {
        anchors.centerIn: parent
        width: parent.width - Style.space(20)
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: root.tools.length > root.index ? root.labelFor(root.tools[root.index]) : ""
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.title
        font.bold: true
      }
    }

    Repeater {
      model: root.tools
      Column {
        id: entry
        required property string modelData
        required property int index
        readonly property real angle: (index * root.slice - 90) * Math.PI / 180
        readonly property bool current: index === root.index
        width: Style.space(96)
        spacing: Style.space(3)
        x: root.diameter / 2 + Math.cos(angle) * root.middle - width / 2
        y: root.diameter / 2 + Math.sin(angle) * root.middle - height / 2

        Text {
          width: parent.width
          horizontalAlignment: Text.AlignHCenter
          textFormat: Text.PlainText
          text: root.icons[entry.modelData] || ""
          color: entry.current ? Commons.Color.accent : Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.displayLarge
        }
        Text {
          width: parent.width
          horizontalAlignment: Text.AlignHCenter
          textFormat: Text.PlainText
          text: root.labelFor(entry.modelData)
          color: entry.current ? Commons.Color.accent : Util.alpha(Commons.Color.popups.text, 0.75)
          font.family: Style.font.family
          font.pixelSize: Style.font.caption
        }
        // Marks the tool in use, since the wheel opens on the previous one.
        Rectangle {
          anchors.horizontalCenter: parent.horizontalCenter
          width: Style.space(5)
          height: width
          radius: width / 2
          color: Commons.Color.accent
          opacity: entry.modelData === root.currentTool ? 1 : 0
        }
      }
    }
  }

  Rectangle {
    visible: root.selecting && !root.open
    anchors.horizontalCenter: parent.horizontalCenter
    anchors.bottom: parent.bottom
    anchors.bottomMargin: Style.space(67)
    width: pill.implicitWidth + Style.space(32)
    height: pill.implicitHeight + Style.space(20)
    radius: Style.cornerRadius
    color: Util.alpha(Commons.Color.background, 0.97)
    border.width: Math.max(1, Style.space(2))
    border.color: Commons.Color.popups.border

    Text {
      id: pill
      anchors.centerIn: parent
      textFormat: Text.PlainText
      text: root.selectingText
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      font.bold: true
    }
  }
}
