import QtQuick 2.6
import Sailfish.Silica 1.0
import "Format.js" as F

/*
 * Car seen from above (front at the top) with the tyre pressure next to each
 * wheel. Drawn from rectangles in the colours of the ambience.
 */
Item {
    id: diagram

    // position -> pressure in bar, e.g. {front_left: 2.7}; missing ones show "–"
    property var pressures: ({})

    readonly property real wheelWidth: Theme.paddingMedium
    readonly property real wheelHeight: Theme.paddingLarge * 2

    width: parent ? parent.width : 0
    height: car.height

    Rectangle {
        id: car
        anchors.horizontalCenter: parent.horizontalCenter
        width: Theme.itemSizeSmall
        height: Theme.itemSizeSmall * 2.6
        radius: width / 3
        color: Theme.rgba(Theme.highlightBackgroundColor, 0.3)
        border.width: Math.max(1, Math.round(Theme.paddingSmall / 4))
        border.color: Theme.secondaryHighlightColor

        // windscreen (large) and rear window (small) show where the front is
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.26
            width: parent.width * 0.74
            height: parent.height * 0.13
            radius: Theme.paddingSmall
            color: Theme.rgba(Theme.highlightColor, 0.4)
        }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height * 0.82
            width: parent.width * 0.66
            height: parent.height * 0.07
            radius: Theme.paddingSmall
            color: Theme.rgba(Theme.highlightColor, 0.4)
        }
    }

    Repeater {
        model: [
            { key: "front_left", left: true, front: true },
            { key: "front_right", left: false, front: true },
            { key: "rear_left", left: true, front: false },
            { key: "rear_right", left: false, front: false }
        ]

        Item {
            // one half of the width beside the car, at the height of the wheel
            x: modelData.left ? 0 : car.x + car.width
            y: car.height * (modelData.front ? 0.2 : 0.78) - height / 2
            width: car.x
            height: Math.max(wheel.height, pressure.height)

            Rectangle {
                id: wheel
                x: modelData.left ? parent.width - width : 0
                anchors.verticalCenter: parent.verticalCenter
                width: diagram.wheelWidth
                height: diagram.wheelHeight
                radius: width / 3
                color: Theme.highlightColor
            }
            Label {
                id: pressure
                x: modelData.left ? 0 : wheel.width + Theme.paddingLarge
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - wheel.width - Theme.paddingLarge
                horizontalAlignment: modelData.left ? Text.AlignRight : Text.AlignLeft
                font.pixelSize: Theme.fontSizeLarge
                color: Theme.highlightColor
                text: F.number((diagram.pressures || {})[modelData.key], 1, "")
            }
        }
    }
}
