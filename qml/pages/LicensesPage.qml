import QtQuick 2.6
import Sailfish.Silica 1.0

Page {
    id: page
    allowedOrientations: Orientation.All

    property var items: []
    property bool loading: true

    Component.onCompleted: {
        py.call("wattfish.backend.licenses", [], function(result) {
            items = result
            loading = false
        })
    }

    SilicaListView {
        anchors.fill: parent
        model: page.items
        header: PageHeader { title: qsTr("Licenses") }

        delegate: ListItem {
            contentHeight: Theme.itemSizeMedium
            onClicked: pageStack.push(Qt.resolvedUrl("LicenseTextPage.qml"), { item: modelData })

            Column {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                anchors.verticalCenter: parent.verticalCenter
                Label {
                    width: parent.width
                    truncationMode: TruncationMode.Fade
                    text: modelData.name + "  " + modelData.version
                    color: highlighted ? Theme.highlightColor : Theme.primaryColor
                }
                Label {
                    width: parent.width
                    truncationMode: TruncationMode.Fade
                    text: modelData.license
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: highlighted ? Theme.secondaryHighlightColor : Theme.secondaryColor
                }
            }
        }

        BusyLabel { running: page.loading }
        VerticalScrollDecorator { }
    }
}
