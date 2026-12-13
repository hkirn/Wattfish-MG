import QtQuick 2.6
import Sailfish.Silica 1.0

// Off/on selection for heaters, looking like the seat heating level selection.
// Shows the state reported by the car (`active`); choosing an entry emits
// selected(switchOn) and the caller sends the command.
HeaterComboBox {
    id: box

    property bool active: false
    signal selected(bool switchOn)

    warm: active
    currentIndex: active ? 1 : 0

    // choosing an entry breaks the binding above: follow the car again
    onActiveChanged: currentIndex = active ? 1 : 0
    Connections {
        target: app
        onStatusChanged: box.currentIndex = box.active ? 1 : 0
    }

    menu: ContextMenu {
        MenuItem {
            text: qsTr("off")
            onClicked: box.selected(false)
        }
        MenuItem {
            text: qsTr("on")
            onClicked: box.selected(true)
        }
    }
}
