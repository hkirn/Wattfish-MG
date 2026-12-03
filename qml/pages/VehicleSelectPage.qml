import QtQuick 2.6
import Sailfish.Silica 1.0

Page {
    allowedOrientations: Orientation.All

    SilicaListView {
        anchors.fill: parent
        model: app.vehicles
        header: PageHeader { title: qsTr("Select vehicle") }

        delegate: ListItem {
            contentHeight: Theme.itemSizeMedium
            onClicked: {
                app.selectVehicle(modelData.id)
                app.showVehiclePage()
            }

            Column {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                anchors.verticalCenter: parent.verticalCenter
                Label {
                    width: parent.width
                    truncationMode: TruncationMode.Fade
                    text: modelData.name
                    color: highlighted ? Theme.highlightColor : Theme.primaryColor
                }
                Label {
                    width: parent.width
                    truncationMode: TruncationMode.Fade
                    font.pixelSize: Theme.fontSizeExtraSmall
                    color: highlighted ? Theme.secondaryHighlightColor : Theme.secondaryColor
                    text: [modelData.brand, modelData.model, modelData.id]
                          .filter(function(x) { return !!x }).join(" · ")
                }
            }
        }

        ViewPlaceholder {
            enabled: app.vehicles.length === 0
            text: qsTr("No vehicles")
        }
        VerticalScrollDecorator { }
    }
}
