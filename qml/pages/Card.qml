import QtQuick 2.6
import Sailfish.Silica 1.0

/*
 * Rounded surface that groups related content, for use in a page's Column.
 * Same margins and corners as the map on the position page. Children are
 * placed in a column; the optional header shows a title and a value.
 */
Item {
    id: card

    default property alias content: body.data
    property string title       // left in the header, empty = no header
    property string value       // right in the header
    property bool interactive: false    // the whole card can be tapped
    signal clicked()

    anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
    width: parent ? parent.width - 2 * Theme.horizontalPageMargin : 0
    height: body.height + 2 * Theme.paddingLarge

    Rectangle {
        anchors.fill: parent
        radius: Theme.paddingLarge
        color: Theme.rgba(Theme.highlightBackgroundColor,
                          area.pressed && area.containsMouse ? 0.3 : 0.15)
    }

    // below the content, so that buttons in the card keep working
    MouseArea {
        id: area
        anchors.fill: parent
        enabled: card.interactive
        onClicked: card.clicked()
    }

    Column {
        id: body
        x: Theme.paddingLarge
        y: Theme.paddingLarge
        width: parent.width - 2 * Theme.paddingLarge
        spacing: Theme.paddingMedium

        Item {
            visible: card.title.length > 0
            width: parent.width
            height: titleLabel.height

            Label {
                id: titleLabel
                width: parent.width - valueLabel.width - Theme.paddingMedium
                truncationMode: TruncationMode.Fade
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.secondaryHighlightColor
                text: card.title
            }
            Label {
                id: valueLabel
                anchors {
                    right: parent.right
                    baseline: titleLabel.baseline
                }
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.highlightColor
                text: card.value
            }
        }
    }
}
