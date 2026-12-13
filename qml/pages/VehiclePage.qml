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

    /**
     * Attach or detach the climate page.
     * Climate & heating is attached to the right of this page: swipe left to
     * open it (Sailfish attached page). Features arrive asynchronously, so
     * this runs when the page becomes active and when the features change.
     */
    function updateAttachedPage() {
        if (status !== PageStatus.Active) return
        var attached = pageStack.nextPage(page)
        if (climateAvailable && !attached)
            pageStack.pushAttached(Qt.resolvedUrl("ClimatePage.qml"))
        else if (!climateAvailable && attached)
            pageStack.popAttached()
    }

    onStatusChanged: updateAttachedPage()
    onClimateAvailableChanged: updateAttachedPage()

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

    /**
     * Age of the shown data for the page header.
     * @returns {string} e.g. "Updated 5 minutes ago", empty without data
     */
    function updatedText() {
        if (!hasStatus) return ""
        var d = new Date(s.timestamp * 1000)
        return qsTr("Updated %1").arg(Format.formatDate(d, Formatter.DurationElapsed))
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

            PageHeader {
                title: app.vehicle.name || qsTr("Vehicle")
                description: clock.tick >= 0 ? page.updatedText() : ""
            }

            ErrorBanner { }

            // ---- battery -------------------------------------------------------
            Item {
                width: parent.width
                height: socLabel.height + rangeLabel.height + Theme.paddingLarge

                Label {
                    id: socLabel
                    x: Theme.horizontalPageMargin
                    text: F.known(page.s.soc) ? Math.round(page.s.soc) + " %" : "–"
                    font.pixelSize: Theme.fontSizeHuge * 1.5
                    font.family: Theme.fontFamilyHeading
                    color: Theme.highlightColor
                }
                Label {
                    id: rangeLabel
                    anchors {
                        top: socLabel.bottom
                        left: socLabel.left
                    }
                    text: qsTr("Range %1").arg(F.number(page.s.range_km, 0, "km"))
                    color: Theme.secondaryHighlightColor
                    font.pixelSize: Theme.fontSizeMedium
                }
            }

            ProgressBar {
                width: parent.width
                minimumValue: 0
                maximumValue: 100
                value: F.known(page.s.soc) ? page.s.soc : 0
                label: page.s.charging ? app.chargingText(page.s) : (page.s.plugged_in ? qsTr("Plugged in") : "")
            }

            Item {
                width: parent.width
                height: busyRow.visible ? busyRow.height + Theme.paddingMedium : 0
                Behavior on height { NumberAnimation { duration: 150 } }

                Row {
                    id: busyRow
                    visible: app.busy
                    x: Theme.horizontalPageMargin
                    spacing: Theme.paddingMedium
                    BusyIndicator {
                        size: BusyIndicatorSize.ExtraSmall
                        running: app.busy
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Label {
                        text: app.operationText(app.busyOperation)
                        color: Theme.highlightColor
                        font.pixelSize: Theme.fontSizeSmall
                    }
                }
            }

            // ---- access ----------------------------------------------------------
            SectionHeader { text: qsTr("Access") }

            DetailItem {
                label: qsTr("Central locking")
                value: page.boolText(page.s.locked, qsTr("locked"), qsTr("unlocked"))
            }

            ButtonLayout {
                width: parent.width
                Button {
                    text: qsTr("Lock")
                    visible: app.has("lock")
                    enabled: !app.busy
                    onClicked: app.command({ type: "lock" })
                }
                Button {
                    text: qsTr("Unlock")
                    visible: app.has("unlock")
                    enabled: !app.busy
                    onClicked: app.secureCommand({ type: "unlock" }, qsTr("Unlocking vehicle"), page)
                }
                Button {
                    text: qsTr("Open tailgate")
                    visible: app.has("tailgate")
                    enabled: !app.busy
                    onClicked: app.secureCommand({ type: "tailgate" }, qsTr("Opening tailgate"), page)
                }
            }

            // ---- status ----------------------------------------------------------
            SectionHeader { text: qsTr("Status") }

            DetailItem {
                label: qsTr("Power state")
                visible: F.known(page.s.powered_on)
                value: page.boolText(page.s.powered_on, qsTr("switched on"), qsTr("switched off"))
            }

            DetailItem { label: qsTr("Doors"); value: page.openText(page.s.doors_open) }
            DetailItem { label: qsTr("Windows"); value: page.openText(page.s.windows_open) }
            DetailItem {
                label: qsTr("Tailgate")
                value: page.boolText(page.s.tailgate_open, qsTr("open"), qsTr("closed"))
            }
            DetailItem {
                label: qsTr("Bonnet")
                visible: F.known(page.s.bonnet_open)
                value: page.boolText(page.s.bonnet_open, qsTr("open"), qsTr("closed"))
            }
            DetailItem {
                label: qsTr("Climate")
                value: page.boolText(page.s.climate_on, qsTr("on"), qsTr("off"))
            }
            DetailItem { label: qsTr("Interior"); value: F.number(page.s.interior_temp, 0, "°C") }
            DetailItem { label: qsTr("Outside"); value: F.number(page.s.exterior_temp, 0, "°C") }
            DetailItem { label: qsTr("Odometer"); value: F.number(page.s.odometer_km, 0, "km") }
            DetailItem {
                label: qsTr("12 V battery")
                visible: F.known(page.s.battery_voltage)
                value: F.number(page.s.battery_voltage, 1, "V")
            }

            Item { width: 1; height: Theme.paddingLarge }

            Label {
                visible: page.hasStatus && !app.statusFresh
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
                text: qsTr("Showing the last values stored by the server. " +
                           "Pull down and choose Refresh to wake up the vehicle.")
            }
        }

        ViewPlaceholder {
            enabled: !page.hasStatus && !app.busy
            text: qsTr("No data yet")
            hintText: qsTr("Pull down to refresh")
        }

        VerticalScrollDecorator { }
    }
}
