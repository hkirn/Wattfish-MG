import QtQuick 2.6
import Sailfish.Silica 1.0
import "Format.js" as F

Page {
    id: page
    allowedOrientations: Orientation.All

    readonly property var s: app.status
    readonly property bool hasStatus: F.known(s.timestamp)
    readonly property bool climateAvailable: app.has("climate") || app.has("seat_heating_front")
                                             || app.has("seat_heating_rear")
                                             || app.has("steering_wheel_heating")
                                             || app.has("rear_window_heating")

    readonly property bool chargingAvailable: app.has("charging_control")

    // page to the right: climate & heating, which attaches the position page
    property string attachedUrl: ""
    readonly property string wantedUrl: climateAvailable ? "pages/ClimatePage.qml"
                                        : app.has("position") ? "pages/PositionPage.qml" : ""

    onStatusChanged: app.attachPage(page, wantedUrl)
    onWantedUrlChanged: app.attachPage(page, wantedUrl)

    /**
     * Translate a door or window position.
     * @param {string} key  position, e.g. "front_left"
     * @returns {string} translated text, the key itself if it is unknown
     */
    function sideName(key) {
        switch (key) {
        case "front_left":  return qsTr("front left")
        case "front_right": return qsTr("front right")
        case "rear_left":   return qsTr("rear left")
        case "rear_right":  return qsTr("rear right")
        }
        return key
    }

    /**
     * Describe the state of the doors or windows.
     * @param {Object} map  position -> is open; empty or undefined = unknown
     * @returns {string} "all closed", the open ones, or "–"
     */
    function openText(map) {
        if (!map || Object.keys(map).length === 0) return "–"
        var open = F.openParts(map)
        if (open.length === 0) return qsTr("all closed")
        return qsTr("open: %1").arg(open.map(sideName).join(", "))
    }

    /**
     * Choose a text for a yes/no value.
     * @param {bool} v  value from the vehicle status, may be undefined or null
     * @param {string} yes  text for true
     * @param {string} no  text for false
     * @returns {string} the matching text, "–" if the value is unknown
     */
    function boolText(v, yes, no) { return F.known(v) ? (v ? yes : no) : "–" }

    property bool openingsExpanded: false   // details of doors, windows ... shown

    /**
     * List everything that is reported open.
     * @returns {string[]} translated names, e.g. ["door front left", "tailgate"]
     */
    function openItems() {
        var items = F.openParts(s.doors_open).map(function(k) { return qsTr("door %1").arg(sideName(k)) })
        items = items.concat(F.openParts(s.windows_open).map(function(k) {
            return qsTr("window %1").arg(sideName(k))
        }))
        if (s.tailgate_open) items.push(qsTr("tailgate"))
        if (s.bonnet_open) items.push(qsTr("bonnet"))
        return items
    }

    /**
     * Summarise doors, windows, tailgate and bonnet in one line. Only claims
     * that everything is closed if the vehicle reported all of them.
     * @returns {string} translated text
     */
    function openingsText() {
        var open = openItems()
        if (open.length > 0) return qsTr("Open: %1").arg(open.join(", "))
        var complete = openText(s.doors_open) !== "–" && openText(s.windows_open) !== "–"
                       && F.known(s.tailgate_open) && F.known(s.bonnet_open)
        return complete ? qsTr("Everything closed") : qsTr("Nothing reported open")
    }

    /**
     * Values for the tiles; unknown ones are left out.
     * @returns {Object[]} list of {label, value}
     */
    function tiles() {
        return [
            { known: F.known(s.interior_temp), label: qsTr("Interior"), value: F.number(s.interior_temp, 0, "°C") },
            { known: F.known(s.exterior_temp), label: qsTr("Outside"), value: F.number(s.exterior_temp, 0, "°C") },
            { known: F.known(s.climate_on), label: qsTr("Climate"), value: boolText(s.climate_on, qsTr("on"), qsTr("off")) },
            { known: F.known(s.powered_on), label: qsTr("Power state"), value: boolText(s.powered_on, qsTr("on"), qsTr("off")) },
            { known: F.known(s.odometer_km), label: qsTr("Odometer"), value: F.number(s.odometer_km, 0, "km") },
            { known: F.known(s.battery_voltage), label: qsTr("12 V battery"), value: F.number(s.battery_voltage, 1, "V") }
        ].filter(function(t) { return t.known })
    }

    /**
     * Age of the shown data for the page header.
     * @returns {string} e.g. "Updated: 5 minutes ago" (the system may start the time with a capital), empty without data
     */
    function updatedText() {
        if (!hasStatus) return ""
        var d = new Date(s.timestamp * 1000)
        return qsTr("Updated: %1").arg(Format.formatDate(d, Formatter.DurationElapsed))
    }

    // refresh the relative time label once a minute and immediately when the
    // page or the app becomes active again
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
                text: qsTr("Settings")
                onClicked: pageStack.push(Qt.resolvedUrl("SettingsPage.qml"))
            }
            MenuItem {
                text: qsTr("Position")
                visible: app.has("position")
                onClicked: pageStack.push(Qt.resolvedUrl("PositionPage.qml"))
            }
            MenuItem {
                text: qsTr("Charging control")
                visible: page.chargingAvailable
                onClicked: pageStack.push(Qt.resolvedUrl("ChargingPage.qml"))
            }
            MenuItem {
                text: qsTr("Climate & heating")
                visible: page.climateAvailable
                onClicked: pageStack.nextPage(page) ? pageStack.navigateForward()
                                                    : pageStack.push(Qt.resolvedUrl("ClimatePage.qml"))
            }
            MenuItem {
                text: qsTr("Refresh")
                enabled: !app.busy
                onClicked: app.refresh(true)
            }
        }

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: app.vehicle.name || qsTr("Vehicle")
                description: app.busy ? app.operationText(app.busyOperation)
                                      : (clock.tick >= 0 ? page.updatedText() : "")
            }

            ErrorBanner { }

            // ---- battery -------------------------------------------------------
            Card {
                interactive: page.chargingAvailable
                onClicked: pageStack.push(Qt.resolvedUrl("ChargingPage.qml"))

                Item {
                    width: parent.width
                    height: socLabel.height

                    Label {
                        id: socLabel
                        text: F.known(page.s.soc) ? Math.round(page.s.soc) + " %" : "–"
                        font.pixelSize: Theme.fontSizeHuge * 1.5
                        font.family: Theme.fontFamilyHeading
                        color: Theme.highlightColor
                    }
                    Column {
                        anchors {
                            right: parent.right
                            verticalCenter: socLabel.verticalCenter
                        }
                        Label {
                            anchors.right: parent.right
                            text: F.number(page.s.range_km, 0, "km")
                            font.pixelSize: Theme.fontSizeExtraLarge
                            color: Theme.highlightColor
                        }
                        Label {
                            anchors.right: parent.right
                            text: qsTr("Range")
                            font.pixelSize: Theme.fontSizeExtraSmall
                            color: Theme.secondaryHighlightColor
                        }
                    }
                }

                BatteryBar {
                    width: parent.width
                    soc: page.s.soc
                }

                Item {
                    visible: page.chargingAvailable || chargeState.text.length > 0
                    width: parent.width
                    height: Math.max(chargeState.height, chargeArrow.height)

                    Label {
                        id: chargeState
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - chargeArrow.width - Theme.paddingMedium
                        truncationMode: TruncationMode.Fade
                        font.pixelSize: Theme.fontSizeSmall
                        color: Theme.secondaryHighlightColor
                        text: app.chargeStateText(page.s) || (page.chargingAvailable ? qsTr("Charging control") : "")
                    }
                    Icon {
                        id: chargeArrow
                        visible: page.chargingAvailable
                        anchors {
                            right: parent.right
                            verticalCenter: parent.verticalCenter
                        }
                        width: Theme.iconSizeSmall
                        height: width
                        source: "image://theme/icon-m-right"
                        color: Theme.secondaryHighlightColor
                    }
                }
            }

            // ---- access ----------------------------------------------------------
            Card {
                id: access
                title: qsTr("Access")
                value: page.boolText(page.s.locked, qsTr("locked"), qsTr("unlocked"))

                Row {
                    id: lockRow
                    readonly property bool both: app.has("lock") && app.has("unlock")
                    readonly property real buttonWidth: both ? (width - spacing) / 2 : width
                    visible: app.has("lock") || app.has("unlock")
                    width: parent.width
                    spacing: Theme.paddingMedium

                    Button {
                        width: lockRow.buttonWidth
                        text: qsTr("Lock")
                        visible: app.has("lock")
                        enabled: !app.busy
                        onClicked: app.command({ type: "lock" })
                    }
                    Button {
                        width: lockRow.buttonWidth
                        text: qsTr("Unlock")
                        visible: app.has("unlock")
                        enabled: !app.busy
                        onClicked: app.secureCommand({ type: "unlock" }, qsTr("Unlocking vehicle"), page)
                    }
                }
                Button {
                    width: parent.width
                    text: qsTr("Open tailgate")
                    visible: app.has("tailgate")
                    enabled: !app.busy
                    onClicked: app.secureCommand({ type: "tailgate" }, qsTr("Opening tailgate"), page)
                }
            }

            // ---- doors, windows, tailgate, bonnet ----------------------------------
            Card {
                visible: page.hasStatus

                MouseArea {
                    width: parent.width
                    height: Math.max(summary.height, arrow.height)
                    onClicked: page.openingsExpanded = !page.openingsExpanded

                    Label {
                        id: summary
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - arrow.width - Theme.paddingMedium
                        wrapMode: Text.Wrap
                        color: page.openItems().length > 0 ? Theme.errorColor : Theme.highlightColor
                        text: page.openingsText()
                    }
                    Icon {
                        id: arrow
                        anchors {
                            right: parent.right
                            verticalCenter: parent.verticalCenter
                        }
                        source: "image://theme/icon-m-down"
                        color: Theme.secondaryHighlightColor
                        rotation: page.openingsExpanded ? 180 : 0
                        Behavior on rotation { NumberAnimation { duration: 150 } }
                    }
                }

                Column {
                    visible: page.openingsExpanded
                    width: parent.width
                    DetailItem { label: qsTr("Doors"); value: page.openText(page.s.doors_open) }
                    DetailItem { label: qsTr("Windows"); value: page.openText(page.s.windows_open) }
                    DetailItem {
                        label: qsTr("Tailgate")
                        value: page.boolText(page.s.tailgate_open, qsTr("open"), qsTr("closed"))
                    }
                    DetailItem {
                        label: qsTr("Bonnet")
                        value: page.boolText(page.s.bonnet_open, qsTr("open"), qsTr("closed"))
                    }
                }
            }

            // ---- other values ------------------------------------------------------
            Grid {
                id: grid
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * x
                columns: page.isLandscape ? 3 : 2
                spacing: Theme.paddingMedium
                visible: page.hasStatus

                Repeater {
                    model: page.tiles()
                    ValueTile {
                        width: (grid.width - (grid.columns - 1) * grid.spacing) / grid.columns
                        label: modelData.label
                        value: modelData.value
                    }
                }
            }

            // ---- tyre pressure -----------------------------------------------------
            Card {
                visible: Object.keys(page.s.tyre_pressures || {}).length > 0
                title: qsTr("Tyre pressure in bar")

                TyreDiagram { pressures: page.s.tyre_pressures }
            }

            Label {
                visible: !app.statusFresh && !app.busy
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
                text: page.hasStatus
                      ? qsTr("Showing the last values stored by the server. " +
                             "Pull down and choose Refresh to wake up the vehicle.")
                      : qsTr("No data yet. Pull down to refresh.")
            }
        }

        VerticalScrollDecorator { }
    }
}
