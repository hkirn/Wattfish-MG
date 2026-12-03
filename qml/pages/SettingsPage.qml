import QtQuick 2.6
import Sailfish.Silica 1.0

Page {
    id: page
    allowedOrientations: Orientation.All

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
