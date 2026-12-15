import QtQuick 2.6
import Sailfish.Silica 1.0

// Persistent, multi-line error message shown on a page (instead of a one-line
// Notice that disappears too quickly for longer explanations). Shows
// app.errorMessage; closed with the button or cleared by the next successful
// command (see wattfish.qml). If the stored password has to be released, this is
// only a hint, not an error; buttons offer to release it or to enter it.
Item {
    id: banner

    width: parent ? parent.width : 0
    readonly property bool releaseNeeded: app.errorCode === "password_release"
    readonly property bool passwordLocked: releaseNeeded || app.errorCode === "password_locked"
    readonly property color accent: releaseNeeded ? Theme.highlightColor : Theme.errorColor

    height: !visible ? 0 : content.height + 2 * Theme.paddingMedium
                           + (passwordLocked ? buttons.height + Theme.paddingMedium : 0)
    visible: app.errorMessage.length > 0

    Rectangle {
        anchors {
            fill: parent
            leftMargin: Theme.horizontalPageMargin
            rightMargin: Theme.horizontalPageMargin
        }
        radius: Theme.paddingLarge
        color: Theme.rgba(banner.accent, 0.15)
        border.color: Theme.rgba(banner.accent, 0.5)
        border.width: 1
    }

    Row {
        id: content
        x: Theme.horizontalPageMargin + Theme.paddingLarge
        y: Theme.paddingMedium
        width: parent.width - 2 * x
        spacing: Theme.paddingMedium

        Label {
            width: parent.width - closeButton.width - parent.spacing
            anchors.verticalCenter: parent.verticalCenter
            wrapMode: Text.Wrap
            font.pixelSize: Theme.fontSizeSmall
            color: banner.accent
            text: app.errorMessage
        }

        IconButton {
            id: closeButton
            anchors.verticalCenter: parent.verticalCenter
            icon.source: "image://theme/icon-m-clear"
            onClicked: app.errorMessage = ""
        }
    }

    ButtonLayout {
        id: buttons
        visible: banner.passwordLocked
        anchors { top: content.bottom; topMargin: Theme.paddingMedium }
        width: parent.width

        Button {
            text: banner.releaseNeeded ? qsTr("Release") : qsTr("Try again")
            enabled: !app.busy
            onClicked: app.releasePassword()
        }
        Button {
            text: qsTr("Enter password")
            onClicked: app.enterPassword()
        }
    }
}
