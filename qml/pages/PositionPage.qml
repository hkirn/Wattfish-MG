import QtQuick 2.6
import QtGraphicalEffects 1.0
import Sailfish.Silica 1.0
import "Format.js" as F

Page {
    id: page
    allowedOrientations: Orientation.All

    readonly property var s: app.status
    readonly property bool hasPosition: F.hasPosition(s)
    // The page is already created while the page to its left is shown. The map
    // must not contact its server before the user really opened this page.
    property bool opened: false

    onStatusChanged: {
        if (status === PageStatus.Active) opened = true
        else if (status === PageStatus.Inactive) opened = false
    }

    /**
     * Coordinates in the form that map apps and search fields accept.
     * @returns {string} e.g. "52.51627, 13.37770"
     */
    function coordinates() { return s.latitude.toFixed(5) + ", " + s.longitude.toFixed(5) }

    /**
     * Age of the position for the page header.
     * @returns {string} e.g. "12 minutes ago", empty if it is unknown
     */
    function ageText() {
        if (!hasPosition || !F.known(s.position_timestamp)) return ""
        return Format.formatDate(new Date(s.position_timestamp * 1000), Formatter.DurationElapsed)
    }

    /**
     * Date and time of the position.
     * @returns {string} e.g. "today, 14:32" or "12 Dec 2026, 14:32", "–" if unknown
     */
    function timeText() {
        if (!F.known(s.position_timestamp)) return "–"
        var d = new Date(s.position_timestamp * 1000)
        var day = d.toDateString() === new Date().toDateString()
                  ? qsTr("today") : Format.formatDate(d, Formatter.DateMedium)
        return day + ", " + Format.formatDate(d, Formatter.TimeValue)
    }

    /**
     * Describe the GPS reception at the time of the position.
     * From 6 satellites on it is called good (4 are needed for a 3D position).
     * @returns {string} e.g. "good, 8 satellites", "–" if unknown
     */
    function receptionText() {
        if (!F.known(s.gps_fix)) return "–"
        if (!s.gps_fix) return qsTr("none, last known position")
        if (!F.known(s.gps_satellites)) return qsTr("available")
        return s.gps_satellites >= 6 ? qsTr("good, %1 satellites").arg(s.gps_satellites)
                                     : qsTr("weak, %1 satellites").arg(s.gps_satellites)
    }

    // refresh the relative time once a minute and when the page is shown again
    Timer {
        id: clock
        property int tick: 0
        interval: 60000; repeat: true; triggeredOnStart: true
        running: page.status === PageStatus.Active && Qt.application.active
        onTriggered: tick++
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        PullDownMenu {
            busy: app.busy
            MenuItem {
                text: qsTr("Refresh")
                enabled: !app.busy
                onClicked: app.refresh(true)
            }
        }

        Column {
            id: column
            width: parent.width

            PageHeader {
                title: qsTr("Position")
                description: app.busy ? app.operationText(app.busyOperation)
                                      : (clock.tick >= 0 ? page.ageText() : "")
            }

            ErrorBanner { }

            // The space is reserved as soon as there is something to show, so
            // the content below does not move when the map is loaded.
            Item {
                id: mapArea
                readonly property real cornerRadius: Theme.paddingLarge
                // own property: "visible" is false while the page is hidden
                readonly property bool reserved: app.showMap && page.hasPosition
                                                 && mapLoader.status !== Loader.Error
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width - 2 * Theme.horizontalPageMargin
                height: reserved ? Math.round(Math.min(width * 0.85, page.height * 0.5)) : 0
                visible: reserved

                Rectangle {
                    anchors.fill: parent
                    radius: mapArea.cornerRadius
                    color: Theme.rgba(Theme.highlightBackgroundColor, 0.15)
                }

                Rectangle {
                    id: mapMask
                    anchors.fill: parent
                    radius: mapArea.cornerRadius
                    visible: false
                }

                Loader {
                    id: mapLoader
                    anchors.fill: parent
                    active: app.showMap && page.hasPosition && page.opened
                    source: "VehicleMap.qml"
                    // Round corners: "clip" only cuts rectangles, and painted
                    // corners would hide the wallpaper behind the page.
                    layer.enabled: true
                    layer.effect: OpacityMask { maskSource: mapMask }
                    onLoaded: {
                        item.attributionMargin = Theme.paddingMedium
                        item.latitude = Qt.binding(function() { return page.s.latitude || 0 })
                        item.longitude = Qt.binding(function() { return page.s.longitude || 0 })
                        item.centerOnVehicle()
                    }
                    Connections {
                        target: mapLoader.item
                        onClicked: pageStack.push(Qt.resolvedUrl("MapPage.qml"))
                    }
                }
            }

            Column {
                width: parent.width
                visible: page.hasPosition

                SectionHeader { text: qsTr("Vehicle position") }

                DetailItem {
                    label: qsTr("Coordinates")
                    value: page.hasPosition ? page.coordinates() : "–"
                }
                DetailItem {
                    label: qsTr("Recorded")
                    value: clock.tick >= 0 ? page.timeText() : ""
                }
                DetailItem { label: qsTr("GPS reception"); value: page.receptionText() }

                Item { width: 1; height: Theme.paddingLarge }

                ButtonLayout {
                    width: parent.width
                    Button {
                        text: qsTr("Open in map app")
                        onClicked: {
                            if (!Qt.openUrlExternally("geo:" + page.s.latitude + "," + page.s.longitude)) {
                                notice.text = qsTr("No map app found.")
                                notice.show()
                            }
                        }
                    }
                    Button {
                        text: qsTr("Copy coordinates")
                        onClicked: {
                            Clipboard.text = page.coordinates()
                            notice.text = qsTr("Coordinates copied.")
                            notice.show()
                        }
                    }
                }

                Item { width: 1; height: Theme.paddingLarge }

                Label {
                    visible: !app.showMap || mapLoader.status === Loader.Error
                    x: Theme.horizontalPageMargin
                    width: parent.width - 2 * Theme.horizontalPageMargin
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryColor
                    text: app.showMap ? qsTr("The map is not available on this device.")
                                      : qsTr("The map is switched off in the settings.")
                }
            }
        }

        ViewPlaceholder {
            enabled: !page.hasPosition && !app.busy
            text: qsTr("No position known")
            hintText: qsTr("Pull down and choose Refresh. This wakes up the vehicle.")
        }

        VerticalScrollDecorator { }
    }
}
