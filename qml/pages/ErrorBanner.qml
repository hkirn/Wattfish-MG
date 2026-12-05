import QtQuick 2.6
import Sailfish.Silica 1.0

// Persistent, multi-line error message shown on a page (instead of a one-line
// Notice that disappears too quickly for longer explanations). Shows
// app.errorMessage; closed with the button or cleared by the next successful
// command (see wattfish.qml).
Item {
    id: banner

    width: parent ? parent.width : 0
    height: visible ? content.height + 2 * Theme.paddingMedium : 0
    visible: app.errorMessage.length > 0

    Rectangle {
        anchors {
            fill: parent
            leftMargin: Theme.horizontalPageMargin - Theme.paddingMedium
            rightMargin: Theme.horizontalPageMargin - Theme.paddingMedium
        }
        radius: Theme.paddingSmall
        color: Theme.rgba(Theme.errorColor, 0.15)
        border.color: Theme.rgba(Theme.errorColor, 0.5)
        border.width: 1
    }

    Row {
        id: content
        x: Theme.horizontalPageMargin
        y: Theme.paddingMedium
        width: parent.width - 2 * Theme.horizontalPageMargin
        spacing: Theme.paddingMedium

        Label {
            width: parent.width - closeButton.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.errorColor
            text: app.errorMessage
        }

        IconButton {
            id: closeButton
            anchors.verticalCenter: parent.verticalCenter
            icon.source: "image://theme/icon-m-clear"
            onClicked: app.errorMessage = ""
        }
    }
}
