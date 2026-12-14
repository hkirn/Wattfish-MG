import QtQuick 2.6
import Sailfish.Silica 1.0

/*
 * Selection list for a heater inside a Card. A heater that is on shows its
 * value in a warm colour, so that running heaters stand out.
 *
 * The selection always returns to what the car reports: choosing an entry only
 * sends a command, which can fail or be cancelled.
 */
ComboBox {
    id: heater

    property bool warm: false       // the car reports the heater as on
    property int reportedIndex: 0   // entry that matches the state of the car

    /** Select the entry that matches the state of the car. */
    function followCar() { currentIndex = reportedIndex }

    currentIndex: reportedIndex
    // choosing an entry breaks the binding above
    onReportedIndexChanged: followCar()
    Connections {
        target: app
        onStatusChanged: heater.followCar()
        onBusyChanged: if (!app.busy) heater.followCar()    // e.g. command failed
        onCommandDeferred: heater.followCar()               // may still be cancelled
    }

    // reach to the edges of the card, keep the text at its margin
    x: -Theme.paddingLarge
    width: parent ? parent.width + 2 * Theme.paddingLarge : 0
    leftMargin: Theme.paddingLarge
    rightMargin: Theme.paddingLarge

    valueColor: !warm ? Theme.secondaryColor
                : Theme.colorScheme === Theme.LightOnDark ? "#ffc36b" : "#a34f00"
}
