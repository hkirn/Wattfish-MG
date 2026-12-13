import QtQuick 2.6
import Sailfish.Silica 1.0
import QtPositioning 5.0
import QtLocation 5.0
import Connman 0.2

/*
 * OpenStreetMap map with a marker at the vehicle.
 *
 * Creating this item contacts the OpenStreetMap tile server, which then sees
 * the IP address and the map section. Only load it through a Loader, while
 * the user looks at the page and app.showMap is set. The Loader also keeps
 * the rest of the page usable if QtLocation is missing.
 */
Item {
    id: root

    property real latitude
    property real longitude
    property bool interactive: false    // pan and pinch by the user
    property real attributionMargin: 0  // keeps the text clear of rounded corners

    // Tiles have 256 px and tiny labels on high-density displays: draw the map
    // smaller and scale it up.
    readonly property real mapScale: Math.max(1, Theme.pixelRatio)

    signal clicked()

    /** Move the map so that the vehicle is in the middle. */
    function centerOnVehicle() { map.center = QtPositioning.coordinate(latitude, longitude) }

    /**
     * Change the zoom level within the limits of the map.
     * @param {int} step  levels to add, negative = show a larger area
     */
    function zoomBy(step) {
        map.zoomLevel = Math.max(map.minimumZoomLevel,
                                 Math.min(map.maximumZoomLevel, Math.round(map.zoomLevel) + step))
    }

    // a new position moves the preview; in the full-screen map the user decides
    onLatitudeChanged: if (!interactive) centerOnVehicle()
    onLongitudeChanged: if (!interactive) centerOnVehicle()
    Component.onCompleted: centerOnVehicle()

    clip: true

    NetworkManager { id: network }

    Map {
        id: map
        width: root.width / root.mapScale
        height: root.height / root.mapScale
        scale: root.mapScale
        transformOrigin: Item.TopLeft
        zoomLevel: 18    // closest level of the osm plugin
        gesture.enabled: root.interactive

        plugin: Plugin {
            name: "osm"
            // The tile usage policy demands a User-Agent that names the app and
            // recommends a contact: the public project page, no personal data.
            // Must be a plain string: the plugin reads it before bindings are
            // evaluated, an empty User-Agent gets "Access blocked" tiles.
            PluginParameter {
                name: "useragent"
                value: "Wattfish (Sailfish OS; +https://github.com/hkirn/Wattfish-MG)"
            }
        }

        MapQuickItem {
            coordinate: QtPositioning.coordinate(root.latitude, root.longitude)
            anchorPoint: Qt.point(pin.width / 2, pin.height)

            // pin: a circle with a square corner as tip, white with blue inside
            sourceItem: Item {
                id: pin
                readonly property real radius: Theme.iconSizeSmall / 2 / root.mapScale
                width: 2 * radius
                height: radius * (1 + Math.SQRT2)

                Repeater {
                    model: [{ size: 1, color: "white" }, { size: 0.82, color: "#185fa5" },
                            { size: 0.35, color: "white" }]
                    Item {
                        x: pin.radius
                        y: pin.radius
                        rotation: 45
                        transformOrigin: Item.TopLeft
                        Rectangle {
                            readonly property real r: pin.radius * modelData.size
                            x: -r; y: -r
                            width: 2 * r; height: 2 * r
                            radius: r
                            color: modelData.color
                        }
                        Rectangle {
                            visible: index < 2
                            width: pin.radius * modelData.size
                            height: width
                            color: modelData.color
                        }
                    }
                }
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        enabled: !root.interactive
        onClicked: root.clicked()
    }

    Label {
        anchors.centerIn: parent
        width: parent.width - 2 * Theme.horizontalPageMargin
        visible: !network.connected
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        font.pixelSize: Theme.fontSizeSmall
        color: "#2c2c2a"
        text: qsTr("No internet connection – the map cannot be loaded.")
        Rectangle {
            z: -1
            anchors.centerIn: parent
            width: parent.width + 2 * Theme.paddingMedium
            height: parent.height + 2 * Theme.paddingMedium
            radius: Theme.paddingSmall
            color: "white"
        }
    }

    Column {
        anchors {
            right: parent.right
            rightMargin: Theme.paddingMedium
            top: root.interactive ? undefined : parent.top
            topMargin: Theme.paddingMedium
            bottom: root.interactive ? attribution.top : undefined
            bottomMargin: Theme.paddingLarge
        }
        spacing: Theme.paddingSmall

        Repeater {
            model: [{ icon: "icon-m-add", step: 1 }, { icon: "icon-m-remove", step: -1 }]
            IconButton {
                width: Theme.itemSizeSmall
                height: width
                icon.source: "image://theme/" + modelData.icon
                onClicked: root.zoomBy(modelData.step)
                Rectangle {
                    z: -1
                    anchors.fill: parent
                    radius: Theme.paddingSmall
                    color: Theme.rgba(Theme.highlightDimmerColor, 0.8)
                }
            }
        }
    }

    // required by the OpenStreetMap license, must stay visible
    Rectangle {
        id: attribution
        anchors {
            right: parent.right
            bottom: parent.bottom
            margins: root.attributionMargin
        }
        radius: root.attributionMargin > 0 ? Theme.paddingSmall : 0
        width: attributionLabel.width + 2 * Theme.paddingSmall
        height: attributionLabel.height
        color: "#d0ffffff"

        Label {
            id: attributionLabel
            x: Theme.paddingSmall
            font.pixelSize: Theme.fontSizeTiny
            color: "#2c2c2a"
            text: "© OpenStreetMap contributors"
        }
        MouseArea {
            anchors.fill: parent
            enabled: root.interactive
            onClicked: Qt.openUrlExternally("https://www.openstreetmap.org/copyright")
        }
    }
}
