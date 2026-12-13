import QtQuick 2.6
import Sailfish.Silica 1.0
import "Format.js" as F

/*
 * Full-screen map that can be moved freely. Swiping back is switched off, it
 * would collide with moving the map; the page is left with the button.
 */
Page {
    id: page
    allowedOrientations: Orientation.All
    backNavigation: false
    showNavigationIndicator: false

    Loader {
        id: mapLoader
        anchors.fill: parent
        active: app.showMap && F.hasPosition(app.status)
        source: "VehicleMap.qml"
        onLoaded: {
            item.interactive = true
            item.latitude = Qt.binding(function() { return app.status.latitude || 0 })
            item.longitude = Qt.binding(function() { return app.status.longitude || 0 })
            item.centerOnVehicle()
        }
    }

    Button {
        anchors {
            left: parent.left
            top: parent.top
            margins: Theme.paddingLarge
        }
        preferredWidth: Theme.buttonWidthExtraSmall
        backgroundColor: Theme.rgba(Theme.highlightDimmerColor, 0.8)
        text: qsTr("Close")
        onClicked: pageStack.pop()
    }

    Button {
        anchors {
            left: parent.left
            bottom: parent.bottom
            margins: Theme.paddingLarge
            bottomMargin: Theme.itemSizeSmall
        }
        visible: mapLoader.status === Loader.Ready
        preferredWidth: Theme.buttonWidthExtraSmall
        backgroundColor: Theme.rgba(Theme.highlightDimmerColor, 0.8)
        text: qsTr("To the vehicle")
        onClicked: mapLoader.item.centerOnVehicle()
    }
}
