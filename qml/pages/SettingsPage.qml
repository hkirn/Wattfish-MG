import QtQuick 2.6
import Sailfish.Silica 1.0

Page {
    id: page
    allowedOrientations: Orientation.All

    // API log (see python/wattfish/apilog.py)
    property var apiLog: ({ enabled: false, path: "", size: 0 })

    /**
     * Show the state of the API log; callback of the backend calls.
     * @param {Object} result  {enabled, path, size} from Backend.api_log_status()
     */
    function updateApiLog(result) { apiLog = result }

    /**
     * Format a file size.
     * @param {int} bytes  size in bytes
     * @returns {string} translated text in bytes or KB
     */
    function sizeText(bytes) {
        return bytes < 1024 ? qsTr("%1 bytes").arg(bytes)
                            : qsTr("%1 KB").arg(Math.round(bytes / 1024))
    }

    Component.onCompleted: py.call("wattfish.backend.api_log_status", [], updateApiLog)

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        PullDownMenu {
            MenuItem {
                text: qsTr("Log out")
                onClicked: Remorse.popupAction(page, qsTr("Logging out"), function() { app.logout() })
            }
            MenuItem {
                text: qsTr("Change vehicle")
                visible: app.vehicles.length > 1
                onClicked: pageStack.push(Qt.resolvedUrl("VehicleSelectPage.qml"))
            }
        }

        Column {
            id: column
            width: parent.width

            PageHeader { title: qsTr("Settings") }

            SectionHeader { text: qsTr("Vehicle") }
            DetailItem { label: qsTr("Name"); value: app.vehicle.name || "–" }
            DetailItem { label: qsTr("Model"); value: [app.vehicle.brand, app.vehicle.model]
                                                       .filter(function(x) { return !!x }).join(" ") || "–" }
            DetailItem { label: qsTr("VIN"); value: app.vehicle.id || "–" }

            SectionHeader { text: qsTr("Security") }

            DetailItem {
                label: qsTr("Security code")
                value: app.pinSet ? qsTr("active") : qsTr("not set")
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryHighlightColor
                text: qsTr("Optional. If set, the code is asked for before unlocking " +
                           "the vehicle or opening the tailgate.")
            }

            Item { width: 1; height: Theme.paddingMedium }

            ButtonLayout {
                width: parent.width
                Button {
                    visible: !app.pinSet
                    text: qsTr("Set code")
                    onClicked: app.editSecurityCode("set")
                }
                Button {
                    visible: app.pinSet
                    text: qsTr("Change code")
                    onClicked: app.editSecurityCode("change")
                }
                Button {
                    visible: app.pinSet
                    text: qsTr("Remove code")
                    onClicked: app.editSecurityCode("clear")
                }
            }

            SectionHeader { text: qsTr("Map and privacy") }

            TextSwitch {
                text: qsTr("Show map")
                description: qsTr("The map on the position page is loaded from the OpenStreetMap " +
                                  "servers. They receive your IP address and the map section " +
                                  "shown, and so learn roughly where your vehicle is. This only " +
                                  "happens while the map is open. If switched off, the app shows " +
                                  "only the coordinates and their age and does not contact " +
                                  "OpenStreetMap.")
                automaticCheck: false
                checked: app.showMap
                onClicked: py.call("wattfish.backend.set_show_map", [!checked],
                                   function(enabled) { app.showMap = enabled })
            }

            SectionHeader { text: qsTr("Log") }

            TextSwitch {
                text: qsTr("Record API log")
                description: qsTr("Writes the communication with the vehicle library to a file in " +
                                  "the app's private folder. Password, tokens, account, VIN and " +
                                  "position are removed. Only for troubleshooting.")
                automaticCheck: false
                checked: page.apiLog.enabled
                onClicked: py.call("wattfish.backend.set_api_log", [!checked], page.updateApiLog)
            }

            DetailItem {
                label: qsTr("File")
                value: page.apiLog.path
                visible: page.apiLog.enabled || page.apiLog.size > 0
            }
            DetailItem {
                label: qsTr("Size")
                value: page.sizeText(page.apiLog.size)
                visible: page.apiLog.enabled || page.apiLog.size > 0
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Delete log")
                visible: page.apiLog.size > 0
                onClicked: Remorse.popupAction(page, qsTr("Deleting log"), function() {
                    py.call("wattfish.backend.clear_api_log", [], page.updateApiLog)
                })
            }

            Item { width: 1; height: Theme.paddingMedium }

            SectionHeader { text: qsTr("About") }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.highlightColor
                textFormat: Text.StyledText
                linkColor: Theme.primaryColor
                onLinkActivated: Qt.openUrlExternally(link)
                text: qsTr("Wattfish %1 – unofficial remote control for SAIC vehicles (MG, Maxus). " +
                           "Not affiliated with SAIC Motor or MG.").arg(app.version) +
                      "<br><br>" +
                      qsTr("Wattfish is free software under the MIT license. It uses %1 and further " +
                           "open source libraries.")
                        .arg("<a href=\"https://github.com/SAIC-iSmart-API/saic-python-client-ng\">saic-python-client-ng</a>")
            }

            Item { width: 1; height: Theme.paddingMedium }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Licenses")
                onClicked: pageStack.push(Qt.resolvedUrl("LicensesPage.qml"))
            }
        }

        VerticalScrollDecorator { }
    }
}
