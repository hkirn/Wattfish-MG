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

    /** Log out after a remorse timer that can be cancelled. */
    function logOut() {
        Remorse.popupAction(page, qsTr("Logging out"), function() { app.logout() })
    }

    Component.onCompleted: py.call("wattfish.backend.api_log_status", [], updateApiLog)

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        PullDownMenu {
            MenuItem {
                text: qsTr("Log out")
                onClicked: page.logOut()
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
            spacing: Theme.paddingMedium

            PageHeader { title: qsTr("Settings") }

            Card {
                title: qsTr("Vehicle")

                Label {
                    width: parent.width
                    truncationMode: TruncationMode.Fade
                    font.pixelSize: Theme.fontSizeLarge
                    color: Theme.highlightColor
                    text: app.vehicle.name || "–"
                }
                Label {
                    width: parent.width
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.secondaryHighlightColor
                    text: [app.vehicle.brand, app.vehicle.model]
                          .filter(function(x) { return !!x }).join(" ") || "–"
                }
                Label {
                    width: parent.width
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.secondaryHighlightColor
                    text: qsTr("VIN") + " " + (app.vehicle.id || "–")
                }
            }

            Card {
                title: qsTr("Login")

                Label {
                    width: parent.width
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryHighlightColor
                    text: qsTr("Logging out deletes the login data and the stored password from " +
                               "this device. The security code and the settings are kept. Log out " +
                               "before you uninstall Wattfish or switch to another account.")
                }
                Button {
                    width: parent.width
                    text: qsTr("Log out")
                    onClicked: page.logOut()
                }
            }

            Card {
                title: qsTr("Security code")
                value: app.pinSet ? qsTr("active") : qsTr("not set")

                Label {
                    width: parent.width
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryHighlightColor
                    text: qsTr("Optional. If set, the code is asked for before unlocking " +
                               "the vehicle or opening the tailgate.")
                }
                Button {
                    visible: !app.pinSet
                    width: parent.width
                    text: qsTr("Set code")
                    onClicked: app.editSecurityCode("set")
                }
                Row {
                    id: codeRow
                    visible: app.pinSet
                    width: parent.width
                    spacing: Theme.paddingMedium
                    Button {
                        width: (codeRow.width - codeRow.spacing) / 2
                        text: qsTr("Change")
                        onClicked: app.editSecurityCode("change")
                    }
                    Button {
                        width: (codeRow.width - codeRow.spacing) / 2
                        text: qsTr("Remove")
                        onClicked: app.editSecurityCode("clear")
                    }
                }
            }

            Card {
                title: qsTr("Map and privacy")

                TextSwitch {
                    leftMargin: Theme.paddingLarge
                    rightMargin: 0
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
            }

            Card {
                title: qsTr("Command line")

                TextSwitch {
                    leftMargin: Theme.paddingLarge
                    rightMargin: 0
                    text: qsTr("Allow wattfish-cli")
                    description: app.cliAllowed
                                 ? qsTr("Your password is also stored weakly encrypted on this device. " +
                                        "Switch this off to delete that file.")
                                 : qsTr("For the terminal and scripts. Your password is then also " +
                                        "stored weakly encrypted on this device.")
                    automaticCheck: false
                    checked: app.cliAllowed
                    onClicked: app.changeCliAllowed(!checked)
                }
            }

            Card {
                title: qsTr("Log")

                TextSwitch {
                    leftMargin: Theme.paddingLarge
                    rightMargin: 0
                    text: qsTr("Record API log")
                    description: qsTr("Writes the communication with the vehicle library to a file in " +
                                      "the app's private folder. Password, tokens, account, VIN and " +
                                      "position are removed. Only for troubleshooting.")
                    automaticCheck: false
                    checked: page.apiLog.enabled
                    onClicked: py.call("wattfish.backend.set_api_log", [!checked], page.updateApiLog)
                }
                Label {
                    visible: page.apiLog.enabled || page.apiLog.size > 0
                    width: parent.width
                    wrapMode: Text.WrapAnywhere
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.highlightColor
                    text: page.apiLog.path + " (" + page.sizeText(page.apiLog.size) + ")"
                }
                Button {
                    width: parent.width
                    text: qsTr("Delete log")
                    visible: page.apiLog.size > 0
                    onClicked: Remorse.popupAction(page, qsTr("Deleting log"), function() {
                        py.call("wattfish.backend.clear_api_log", [], page.updateApiLog)
                    })
                }
            }

            Card {
                title: qsTr("About")

                Label {
                    width: parent.width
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
                Button {
                    width: parent.width
                    text: qsTr("Licenses")
                    onClicked: pageStack.push(Qt.resolvedUrl("LicensesPage.qml"))
                }
            }
        }

        VerticalScrollDecorator { }
    }
}
