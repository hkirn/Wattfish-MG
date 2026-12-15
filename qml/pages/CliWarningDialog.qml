import QtQuick 2.6
import Sailfish.Silica 1.0

// Warning before the command line is allowed: the password is then stored in
// a weakly encrypted file. Accepting the dialog means that the user agrees.
Dialog {
    id: dialog
    allowedOrientations: Orientation.All

    readonly property var paragraphs: [
        qsTr("The command line tool wattfish-cli cannot read the encrypted password. If you allow it, " +
             "Wattfish additionally stores your password in a file on this device that is only weakly " +
             "encrypted: the key is in the public source code."),
        qsTr("Other programs outside the app sandbox and anyone with access to the terminal or SSH " +
             "can then get the password. With it they can log in to your account and control your " +
             "vehicle, also without the security code of Wattfish."),
        qsTr("Backups of the phone may contain the file."),
        qsTr("If you switch this off again or log out, Wattfish deletes the file. Copies in backups " +
             "remain. Only allow it if you need the command line.")
    ]

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingLarge

            DialogHeader {
                title: qsTr("Store password less securely?")
                acceptText: qsTr("Allow")
            }

            Repeater {
                model: dialog.paragraphs
                Label {
                    x: Theme.horizontalPageMargin
                    width: column.width - 2 * x
                    wrapMode: Text.Wrap
                    color: index === 1 ? Theme.errorColor : Theme.highlightColor
                    text: modelData
                }
            }
        }
        VerticalScrollDecorator { }
    }
}
