import QtQuick 2.6
import Sailfish.Silica 1.0

/* Rounded bar for the state of charge, used on the vehicle page and the cover. */
Rectangle {
    id: bar

    property var soc    // state of charge in percent, undefined or null = unknown
    readonly property real share: soc !== undefined && soc !== null
                                  ? Math.max(0, Math.min(100, soc)) / 100 : 0

    height: Theme.paddingMedium
    radius: height / 2
    color: Theme.rgba(Theme.highlightColor, 0.2)

    Rectangle {
        visible: bar.share > 0
        width: Math.max(height, parent.width * bar.share)
        height: parent.height
        radius: parent.radius
        color: Theme.highlightColor
        Behavior on width { NumberAnimation { duration: 300 } }
    }
}
