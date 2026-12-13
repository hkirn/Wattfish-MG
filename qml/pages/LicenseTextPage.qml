import QtQuick 2.6
import Sailfish.Silica 1.0

Page {
    allowedOrientations: Orientation.All

    property var item: ({})

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        PullDownMenu {
            visible: !!item.url
            MenuItem {
                text: qsTr("Open project website")
                onClicked: Qt.openUrlExternally(item.url)
            }
        }

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: item.name || ""
                description: [item.version, item.license].filter(function(x) { return !!x }).join(" · ")
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                font.pixelSize: Theme.fontSizeExtraSmall
                color: Theme.highlightColor
                text: item.text || qsTr("License text not available.")
            }
        }

        VerticalScrollDecorator { }
    }
}
