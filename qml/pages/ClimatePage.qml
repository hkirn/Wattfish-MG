import QtQuick 2.6
import Sailfish.Silica 1.0
import "Format.js" as F

Page {
    id: page
    allowedOrientations: Orientation.All

    readonly property var s: app.status
    readonly property var seats: s.seat_heating || ({})

    // page to the right
    property string attachedUrl: ""
    readonly property string wantedUrl: app.has("position") ? "pages/PositionPage.qml" : ""

    onStatusChanged: app.attachPage(page, wantedUrl)
    onWantedUrlChanged: app.attachPage(page, wantedUrl)

    /**
     * Heating level reported for a seat.
     * @param {string} seat  seat id, e.g. "front_left"
     * @returns {int} the level, 0 (off) if unknown
     */
    function seatLevel(seat) { return seats[seat] !== undefined ? seats[seat] : 0 }

    /** Start the climate control with the values selected on this page. */
    function startClimate() {
        app.command({ type: "climate", on: true,
                      temperature_c: app.climateTemperature, fan_level: app.climateFan })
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
                title: qsTr("Climate & heating")
                description: app.busy ? app.operationText(app.busyOperation) : ""
            }

            ErrorBanner { }

            // ---- climate -----------------------------------------------------------
            SectionHeader {
                text: qsTr("Climate")
                visible: app.has("climate")
            }

            DetailItem {
                visible: app.has("climate")
                label: qsTr("State")
                value: F.known(page.s.climate_on) ? (page.s.climate_on ? qsTr("on") : qsTr("off")) : "–"
            }
            DetailItem {
                visible: app.has("climate")
                label: qsTr("Interior")
                value: F.number(page.s.interior_temp, 0, "°C")
            }

            Slider {
                visible: app.has("climate")
                width: parent.width
                label: qsTr("Temperature")
                minimumValue: app.limits.temp_min
                maximumValue: app.limits.temp_max
                stepSize: 1
                value: app.climateTemperature
                valueText: value + " °C"
                onDownChanged: if (!down) app.climateTemperature = value
            }

            Slider {
                visible: app.has("climate")
                width: parent.width
                label: qsTr("Fan speed")
                minimumValue: 1
                maximumValue: app.limits.fan_levels
                stepSize: 1
                value: app.climateFan
                valueText: value
                onDownChanged: if (!down) app.climateFan = value
            }

            ButtonLayout {
                width: parent.width
                visible: app.has("climate") || app.has("defrost")
                Button {
                    visible: app.has("climate")
                    text: page.s.climate_on ? qsTr("Apply") : qsTr("Start")
                    enabled: !app.busy
                    onClicked: page.startClimate()
                }
                Button {
                    visible: app.has("climate")
                    text: qsTr("Stop")
                    enabled: !app.busy && page.s.climate_on !== false
                    onClicked: app.command({ type: "climate", on: false })
                }
                Button {
                    visible: app.has("defrost")
                    text: qsTr("Defrost")
                    enabled: !app.busy
                    onClicked: app.command({ type: "defrost" })
                }
            }

            // ---- heating ---------------------------------------------------------------
            SectionHeader {
                text: qsTr("Heating")
                visible: app.has("seat_heating_front") || app.has("seat_heating_rear")
                         || app.has("steering_wheel_heating") || app.has("rear_window_heating")
            }

            Repeater {
                model: app.has("seat_heating_front")
                       ? [{ seat: "front_left", name: qsTr("Seat front left") },
                          { seat: "front_right", name: qsTr("Seat front right") }]
                       : []
                delegate: ComboBox {
                    id: seatCombo
                    readonly property int levels: app.limits.seat_heat_levels_front
                    readonly property string seat: modelData.seat
                    label: modelData.name
                    enabled: !app.busy
                    currentIndex: Math.min(page.seatLevel(seat), levels)
                    // selecting an entry breaks the binding; follow the car again
                    Connections {
                        target: app
                        onStatusChanged: seatCombo.currentIndex =
                                         Math.min(page.seatLevel(seatCombo.seat), seatCombo.levels)
                    }
                    menu: ContextMenu {
                        Repeater {
                            model: seatCombo.levels + 1
                            MenuItem {
                                text: index === 0 ? qsTr("off")
                                      : (seatCombo.levels === 1 ? qsTr("on") : qsTr("level %1").arg(index))
                                onClicked: app.command({ type: "seat_heating",
                                                         seat: seatCombo.seat, level: index })
                            }
                        }
                    }
                }
            }

            Repeater {
                model: app.has("seat_heating_rear")
                       ? [{ seat: "rear_left", name: qsTr("Seat rear left") },
                          { seat: "rear_right", name: qsTr("Seat rear right") }]
                       : []
                delegate: OnOffComboBox {
                    label: modelData.name
                    enabled: !app.busy
                    active: page.seatLevel(modelData.seat) > 0
                    onSelected: app.command({ type: "seat_heating", seat: modelData.seat,
                                              level: switchOn ? 1 : 0 })
                }
            }

            OnOffComboBox {
                visible: app.has("steering_wheel_heating")
                label: qsTr("Steering wheel heating")
                enabled: !app.busy
                active: page.s.steering_wheel_heating === true
                onSelected: app.command({ type: "steering_wheel_heating", on: switchOn })
            }

            OnOffComboBox {
                visible: app.has("rear_window_heating")
                label: qsTr("Rear window heating")
                enabled: !app.busy
                active: page.s.rear_window_heating === true
                onSelected: app.command({ type: "rear_window_heating", on: switchOn })
            }

            Item { width: 1; height: Theme.paddingLarge }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.secondaryColor
                text: qsTr("Commands are sent via the manufacturer's server and can take up to " +
                           "30 seconds while the vehicle wakes up.")
            }
        }

        VerticalScrollDecorator { }
    }
}
