import QtQuick 2.6
import Sailfish.Silica 1.0
import "Format.js" as F

// Charging: state, start/stop and the AC current limit set in the vehicle (display only).
Page {
    id: page
    allowedOrientations: Orientation.All

    readonly property var s: app.status

    /**
     * Name of a current limit.
     * @param {int} amps  limit in A, 0 = no limit
     * @returns {string} translated text
     */
    function currentText(amps) { return amps > 0 ? amps + " A" : qsTr("Maximum") }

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
            spacing: Theme.paddingMedium

            PageHeader {
                title: qsTr("Charging control")
                description: app.busy ? app.operationText(app.busyOperation) : ""
            }

            ErrorBanner { }

            // ---- state, start and stop ---------------------------------------------
            Card {
                id: stateCard

                readonly property color accent: Theme.rgba(Theme.highlightBackgroundColor, 0.6)

                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    font.pixelSize: Theme.fontSizeHuge * 1.5
                    font.family: Theme.fontFamilyHeading
                    color: Theme.highlightColor
                    text: F.known(page.s.soc) ? Math.round(page.s.soc) + " %" : "–"
                }
                BatteryBar {
                    width: parent.width
                    soc: page.s.soc
                }
                Label {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeSmall
                    color: Theme.secondaryHighlightColor
                    text: app.chargeStateText(page.s)
                          || qsTr("Charging state unknown. Pull down to refresh.")
                }

                // both buttons while the state is unknown
                Row {
                    id: chargeRow
                    readonly property bool canStart: page.s.charging !== true
                    readonly property bool canStop: page.s.charging !== false
                    readonly property real buttonWidth: canStart && canStop ? (width - spacing) / 2 : width
                    visible: app.has("charging_control")
                    width: parent.width
                    spacing: Theme.paddingMedium

                    Button {
                        id: startButton
                        visible: chargeRow.canStart
                        width: chargeRow.buttonWidth
                        text: qsTr("Start charging")
                        enabled: !app.busy && page.s.plugged_in !== false
                        onClicked: app.command({ type: "charging", on: true })
                        Binding {
                            target: startButton
                            property: "backgroundColor"
                            value: stateCard.accent
                            when: startButton.enabled && !chargeRow.canStop
                        }
                    }
                    Button {
                        visible: chargeRow.canStop
                        width: chargeRow.buttonWidth
                        text: qsTr("Stop charging")
                        enabled: !app.busy
                        onClicked: app.command({ type: "charging", on: false })
                    }
                }
            }

            // ---- current limit (display only) --------------------------------------
            Card {
                visible: F.known(page.s.charge_current_limit)
                title: qsTr("AC current limit")
                value: page.currentText(page.s.charge_current_limit)

                Label {
                    width: parent.width
                    wrapMode: Text.Wrap
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: Theme.secondaryHighlightColor
                    text: qsTr("Set in the vehicle, Wattfish only shows it. " +
                               "Has no effect on DC fast charging.")
                }
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
                text: qsTr("After a command the app checks whether the vehicle follows it. " +
                           "This can take a minute.")
            }
        }

        VerticalScrollDecorator { }
    }
}
