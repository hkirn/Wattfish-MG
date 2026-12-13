import QtQuick 2.6
import Sailfish.Silica 1.0

/*
 * Selection list for a heater inside a Card. A heater that is on shows its
 * value in a warm colour, so that running heaters stand out.
 */
ComboBox {
    property bool warm: false   // the car reports the heater as on

    // reach to the edges of the card, keep the text at its margin
    x: -Theme.paddingLarge
    width: parent ? parent.width + 2 * Theme.paddingLarge : 0
    leftMargin: Theme.paddingLarge
    rightMargin: Theme.paddingLarge

    valueColor: !warm ? Theme.secondaryColor
                : Theme.colorScheme === Theme.LightOnDark ? "#ffc36b" : "#a34f00"
}
