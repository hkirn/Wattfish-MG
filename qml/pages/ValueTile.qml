import QtQuick 2.6
import Sailfish.Silica 1.0

/* Small rounded tile with a label and a value, e.g. "Outside" / "2 °C". */
Rectangle {
    property alias label: labelText.text
    property alias value: valueText.text

    height: labelText.height + valueText.height + 2 * Theme.paddingMedium
    radius: Theme.paddingLarge
    color: Theme.rgba(Theme.highlightBackgroundColor, 0.15)

    Label {
        id: labelText
        x: Theme.paddingLarge
        y: Theme.paddingMedium
        width: parent.width - 2 * x
        truncationMode: TruncationMode.Fade
        font.pixelSize: Theme.fontSizeExtraSmall
        color: Theme.secondaryHighlightColor
    }
    Label {
        id: valueText
        anchors.top: labelText.bottom
        x: Theme.paddingLarge
        width: parent.width - 2 * x
        truncationMode: TruncationMode.Fade
        font.pixelSize: Theme.fontSizeLarge
        color: Theme.highlightColor
    }
}
