import QtQuick 2.6
import Sailfish.Silica 1.0
import "../pages"

CoverBackground {
    readonly property var s: app.status
    readonly property bool hasSoc: s.soc !== undefined && s.soc !== null

    CoverPlaceholder {
        visible: !app.vehicle.id
        text: qsTr("Wattfish")
        icon.source: "/usr/share/icons/hicolor/86x86/apps/wattfish.png"
    }

    Column {
        visible: !!app.vehicle.id
        x: Theme.paddingLarge
        y: Theme.paddingLarge
        width: parent.width - 2 * Theme.paddingLarge
        spacing: Theme.paddingSmall

        Label {
            width: parent.width
            truncationMode: TruncationMode.Fade
            text: app.vehicle.name || ""
            font.pixelSize: Theme.fontSizeSmall
            color: Theme.secondaryColor
        }
        Label {
            text: hasSoc ? Math.round(s.soc) + " %" : "–"
            font.pixelSize: Theme.fontSizeHuge
            font.family: Theme.fontFamilyHeading
            color: Theme.highlightColor
        }
        BatteryBar {
            visible: hasSoc
            width: parent.width
            height: Theme.paddingSmall
            soc: s.soc
        }
        Label {
            text: (s.range_km !== undefined && s.range_km !== null) ? Math.round(s.range_km) + " km" : ""
            font.pixelSize: Theme.fontSizeMedium
        }
        Label {
            width: parent.width
            truncationMode: TruncationMode.Fade
            font.pixelSize: Theme.fontSizeExtraSmall
            color: Theme.secondaryColor
            text: app.busy ? qsTr("Updating…")
                  : s.charging ? app.chargingText(s)
                  : s.locked === true ? qsTr("Locked")
                  : s.locked === false ? qsTr("Unlocked") : ""
        }
    }

    CoverActionList {
        enabled: !!app.vehicle.id && !app.busy
        CoverAction {
            iconSource: "image://theme/icon-cover-refresh"
            onTriggered: app.refresh(true)
        }
    }
}
