import QtQuick 2.6
import Sailfish.Silica 1.0

// Numeric security code entry.
//   mode "verify": ask for the current code  -> currentPin
//   mode "set":    new code + repetition      -> newPin
//   mode "change": current, new, repetition   -> currentPin, newPin
//   mode "clear":  current code                -> currentPin
// The code itself is checked by the Python backend.
Dialog {
    id: dialog
    allowedOrientations: Orientation.All

    property string mode: "verify"
    property string currentPin: ""
    property string newPin: ""

    readonly property int minLength: 4
    readonly property int maxLength: 8
    readonly property var steps: mode === "set" ? ["new", "repeat"]
                               : mode === "change" ? ["current", "new", "repeat"]
                               : ["current"]
    property int stepIndex: 0
    readonly property string step: steps[stepIndex]
    readonly property bool lastStep: stepIndex === steps.length - 1
    property string entry: ""
    property string message: ""
    property int lockedSeconds: 0
    readonly property bool entryValid: entry.length >= minLength && entry.length <= maxLength

    readonly property bool repeatMismatch: step === "repeat" && entry.length >= newPin.length
                                           && entry !== newPin
    canAccept: lastStep && entryValid && lockedSeconds === 0
               && (step !== "repeat" || entry === newPin)

    /**
     * Dialog title for the current mode.
     * @returns {string} translated text
     */
    function title() {
        switch (mode) {
        case "set":    return qsTr("Set security code")
        case "change": return qsTr("Change security code")
        case "clear":  return qsTr("Remove security code")
        }
        return qsTr("Security code")
    }

    /**
     * Instruction for the current step.
     * @returns {string} translated text
     */
    function prompt() {
        switch (step) {
        case "new":    return qsTr("Enter a new code with %1 to %2 digits").arg(minLength).arg(maxLength)
        case "repeat": return qsTr("Repeat the new code")
        }
        return mode === "verify" ? qsTr("Enter the security code to confirm")
                                 : qsTr("Enter the current code")
    }

    /**
     * Add a digit to the entry; ignored while locked or if the entry is full.
     * @param {string} digit  one key of the keypad; anything but 0-9 is ignored
     */
    function append(digit) {
        if (lockedSeconds > 0 || entry.length >= maxLength || "0123456789".indexOf(digit) < 0) return
        message = ""
        entry += digit
    }

    /** Keep the entry as currentPin or newPin, depending on the step. */
    function storeStep() {
        if (step === "current") currentPin = entry
        else if (step === "new") newPin = entry
    }

    /** Store a valid entry and go on to the next step. */
    function next() {
        if (!entryValid) return
        storeStep()
        entry = ""
        stepIndex++
    }

    // store the last entry before the accepted() handlers of the caller run
    onAcceptPendingChanged: if (acceptPending) storeStep()

    /**
     * Placeholder text that hides the entered digits.
     * @param {int} n  number of digits
     * @returns {string} one bullet per digit
     */
    function bullets(n) { return n > 0 ? new Array(n + 1).join("● ") : "" }

    Component.onCompleted: {
        py.call("wattfish.backend.security_status", [], function(s) {
            lockedSeconds = s.locked_seconds
        })
    }

    Timer {
        running: dialog.lockedSeconds > 0
        interval: 1000
        repeat: true
        onTriggered: dialog.lockedSeconds = Math.max(0, dialog.lockedSeconds - 1)
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height

        Column {
            id: column
            width: parent.width

            DialogHeader {
                title: dialog.title()
                acceptText: dialog.mode === "verify" ? qsTr("Confirm") : qsTr("Save")
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                color: Theme.highlightColor
                text: dialog.lockedSeconds > 0
                      ? qsTr("Too many wrong attempts. Try again in %1 s.").arg(dialog.lockedSeconds)
                      : dialog.prompt()
            }

            Item {
                width: parent.width
                height: Theme.itemSizeLarge

                Label {
                    anchors.centerIn: parent
                    text: dialog.bullets(dialog.entry.length)
                    font.pixelSize: Theme.fontSizeExtraLarge
                    color: Theme.primaryColor
                }
                IconButton {
                    anchors {
                        right: parent.right
                        rightMargin: Theme.horizontalPageMargin
                        verticalCenter: parent.verticalCenter
                    }
                    visible: dialog.entry.length > 0
                    icon.source: "image://theme/icon-m-backspace"
                    onClicked: dialog.entry = dialog.entry.slice(0, -1)
                    onPressAndHold: dialog.entry = ""
                }
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                height: Theme.itemSizeExtraSmall
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                font.pixelSize: Theme.fontSizeSmall
                color: Theme.errorColor
                text: dialog.repeatMismatch ? qsTr("The codes do not match.") : dialog.message
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !dialog.lastStep
                enabled: dialog.entryValid
                text: qsTr("Next")
                onClicked: dialog.next()
            }

            Item { width: 1; height: Theme.paddingLarge }

            Keypad {
                width: parent.width
                symbolsVisible: false
                vanityDialNumbersVisible: false
                enabled: dialog.lockedSeconds === 0
                opacity: enabled ? 1.0 : Theme.opacityLow
                onClicked: dialog.append(number)
            }
        }
    }
}
