import QtQuick 2.6
import Sailfish.Silica 1.0

Page {
    allowedOrientations: Orientation.All

    BusyLabel {
        text: qsTr("Starting…")
        running: true
    }
}
