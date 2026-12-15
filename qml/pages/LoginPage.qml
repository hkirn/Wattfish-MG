import QtQuick 2.6
import Sailfish.Silica 1.0

Page {
    id: page
    allowedOrientations: Orientation.All

    property int providerIndex: knownProvider()
    readonly property var provider: app.providers.length > 0 ? app.providers[providerIndex] : null
    property var values: knownValues()
    property string errorMessage: ""
    readonly property bool working: app.busy && app.busyOperation === "login"

    // Labels of the provider login fields come from Python. They are listed
    // here so that lupdate picks them up for translation.
    readonly property var _fieldLabels: [
        QT_TRANSLATE_NOOP("Provider", "E-mail address"),
        QT_TRANSLATE_NOOP("Provider", "Password"),
        QT_TRANSLATE_NOOP("Provider", "Region"),
        QT_TRANSLATE_NOOP("Provider", "User name"),
        QT_TRANSLATE_NOOP("Provider", "MG Europe"),
        QT_TRANSLATE_NOOP("Provider", "MG Australia / NZ"),
        QT_TRANSLATE_NOOP("Provider", "MG Turkey"),
        QT_TRANSLATE_NOOP("Provider", "MG Brazil"),
        QT_TRANSLATE_NOOP("Provider", "Maxus Europe"),
        QT_TRANSLATE_NOOP("Provider", "Demo vehicle")
    ]

    /**
     * Find the provider of the last login.
     * @returns {int} its index in app.providers, 0 if there is none
     */
    function knownProvider() {
        for (var i = 0; i < app.providers.length; ++i)
            if (app.providers[i].id === app.loginProvider) return i
        return 0
    }

    /**
     * Copy the known login data (a copy, because the password is added to it).
     * @returns {Object} values by field key, without password
     */
    function knownValues() {
        var copy = {}
        for (var key in app.loginSettings) copy[key] = app.loginSettings[key]
        return copy
    }

    /**
     * Store the value of a form field (reassigned so that bindings update).
     * @param {string} key  key of the field, see the provider's settings_schema()
     * @param {string} value  new value
     */
    function setValue(key, value) {
        var v = values
        v[key] = value
        values = v
    }

    /**
     * Check whether a login can be started.
     * @returns {bool} true if all required fields are filled and no login is running
     */
    function canLogin() {
        if (!provider || working) return false
        for (var i = 0; i < provider.fields.length; ++i) {
            var f = provider.fields[i]
            if (f.required && !(values[f.key] && values[f.key].length > 0)) return false
        }
        return true
    }

    /** Start the login with the entered values if the form is complete. */
    function doLogin() {
        if (!canLogin()) return
        errorMessage = ""
        Qt.inputMethod.hide()
        app.login(provider.id, values)
    }

    Connections {
        target: app
        onLoginFailed: page.errorMessage = app.errorText(code, "login")
    }

    SilicaFlickable {
        anchors.fill: parent
        contentHeight: column.height + Theme.paddingLarge

        Column {
            id: column
            width: parent.width
            spacing: Theme.paddingMedium

            PageHeader {
                title: qsTr("Log in")
                description: provider ? qsTranslate("Provider", provider.name) : ""
            }

            Label {
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                color: Theme.highlightColor
                font.pixelSize: Theme.fontSizeSmall
                text: qsTr("Use the account of the vehicle manufacturer's app. " +
                           "The password is stored encrypted on this device only.")
            }

            Label {
                visible: text.length > 0
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                text: app.loginHint
            }

            ComboBox {
                visible: app.providers.length > 1
                label: qsTr("Service")
                currentIndex: page.providerIndex
                menu: ContextMenu {
                    Repeater {
                        model: app.providers
                        MenuItem {
                            text: qsTranslate("Provider", modelData.name)
                            onClicked: { page.providerIndex = index; page.values = ({}) }
                        }
                    }
                }
            }

            Repeater {
                model: provider ? provider.fields : []

                delegate: Loader {
                    width: column.width
                    property var field: modelData
                    sourceComponent: field.kind === "choice" ? choiceField
                                   : field.kind === "password" ? passwordField
                                   : textField
                }
            }

            Label {
                visible: page.errorMessage.length > 0
                x: Theme.horizontalPageMargin
                width: parent.width - 2 * Theme.horizontalPageMargin
                wrapMode: Text.Wrap
                color: Theme.errorColor
                text: page.errorMessage
            }

            Button {
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Log in")
                enabled: page.canLogin()
                onClicked: page.doLogin()
            }

            BusyLabel {
                running: page.working
                text: app.operationText("login")
                height: running ? implicitHeight : 0
            }
        }
        VerticalScrollDecorator { }
    }

    Component {
        id: textField
        TextField {
            label: qsTranslate("Provider", field.label)
            placeholderText: label
            inputMethodHints: field.kind === "email"
                              ? Qt.ImhEmailCharactersOnly | Qt.ImhNoAutoUppercase
                              : Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
            text: page.values[field.key] || field["default"] || ""
            onTextChanged: page.setValue(field.key, text)
            EnterKey.iconSource: "image://theme/icon-m-enter-next"
            EnterKey.onClicked: focus = false
        }
    }

    Component {
        id: passwordField
        PasswordField {
            label: qsTranslate("Provider", field.label)
            text: page.values[field.key] || ""
            onTextChanged: page.setValue(field.key, text)
            EnterKey.enabled: page.canLogin()
            EnterKey.iconSource: "image://theme/icon-m-enter-accept"
            EnterKey.onClicked: page.doLogin()
        }
    }

    Component {
        id: choiceField
        ComboBox {
            id: combo
            label: qsTranslate("Provider", field.label)
            Component.onCompleted: {
                var current = page.values[field.key] || field["default"]
                for (var i = 0; i < field.choices.length; ++i)
                    if (field.choices[i].value === current) currentIndex = i
                page.setValue(field.key, field.choices[currentIndex].value)
            }
            menu: ContextMenu {
                Repeater {
                    model: field.choices
                    MenuItem {
                        text: qsTranslate("Provider", modelData.label)
                        onClicked: page.setValue(field.key, modelData.value)
                    }
                }
            }
        }
    }
}
