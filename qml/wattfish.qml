import QtQuick 2.6
import Sailfish.Silica 1.0
import io.thp.pyotherside 1.5
import "pages"

ApplicationWindow {
    id: app

    // ---- state shared by all pages (filled by Python events) -------------
    property bool ready: false
    property string version: ""
    property bool pinSet: false     // optional security code for unlock/tailgate
    // last error of a command/refresh, shown by pages/ErrorBanner.qml until it is
    // closed, the next action starts or a command succeeds
    property string errorMessage: ""
    property var providers: []
    property var vehicles: []
    property var vehicle: ({})          // id, name, model, brand, features[], limits{}
    property var status: ({})           // see wattfish.core.models.VehicleStatus
    property var features: []
    property var limits: ({ temp_min: 16, temp_max: 28, temp_default: 22, fan_levels: 5,
                            seat_heat_levels_front: 3, seat_heat_levels_rear: 1 })
    property int busyCount: 0
    property string busyOperation: ""
    readonly property bool busy: busyCount > 0
    property bool statusFresh: false

    // last climate settings chosen by the user (session only)
    property int climateTemperature: limits.temp_default
    property int climateFan: 3

    signal loginFailed(string code, string detail)
    signal commandFinished(string command)

    initialPage: Component { StartupPage { } }
    cover: Qt.resolvedUrl("cover/CoverPage.qml")
    allowedOrientations: Orientation.All

    function has(feature) { return features.indexOf(feature) >= 0 }

    // "Charging" plus the charging power when the car reported it
    function chargingText(s) {
        if (s.charging_power_kw > 0)
            return qsTr("Charging · %1 kW")
                   .arg(Number(s.charging_power_kw).toLocaleString(Qt.locale(), "f", 1))
        return qsTr("Charging")
    }

    // ---- actions ------------------------------------------------------------
    function login(providerId, settings) { py.call("wattfish.backend.login", [providerId, settings]) }
    function selectVehicle(id) { py.call("wattfish.backend.select_vehicle", [id]) }
    function refresh(fresh) {
        errorMessage = ""
        py.call("wattfish.backend.refresh", [fresh === undefined ? true : fresh])
    }
    function command(cmd, pin) {
        errorMessage = ""
        if (status.powered_on === true) {
            // the car refuses most remote commands while it is switched on:
            // warn with a remorse timer (can be cancelled) instead of blocking,
            // the last known status may be outdated
            poweredOnWarning.cmd = cmd
            poweredOnWarning.pin = pin || ""
            poweredOnWarning.restart()
            return
        }
        py.call("wattfish.backend.run_command", [cmd, pin || ""])
    }

    // Deferred a little so that a closing security code dialog is gone and the
    // remorse timer appears on the page below.
    Timer {
        id: poweredOnWarning
        property var cmd
        property string pin
        interval: 400
        onTriggered: Remorse.popupAction(pageStack.currentPage,
                                         qsTr("Vehicle is switched on – sending anyway"),
                                         function() {
                                             py.call("wattfish.backend.run_command", [cmd, pin])
                                         })
    }

    // Commands that open the vehicle: security code if set, otherwise remorse.
    function secureCommand(cmd, remorseText, page) {
        if (pinSet) {
            var dialog = pageStack.push(Qt.resolvedUrl("pages/PinDialog.qml"), { mode: "verify" })
            dialog.accepted.connect(function() { command(cmd, dialog.currentPin) })
        } else {
            Remorse.popupAction(page, remorseText, function() { command(cmd) })
        }
    }

    // mode: "set" | "change" | "clear"
    function editSecurityCode(mode) {
        var dialog = pageStack.push(Qt.resolvedUrl("pages/PinDialog.qml"), { mode: mode })
        dialog.accepted.connect(function() {
            var done = function(r) {
                pinSet = r.pin_set
                notice.text = r.ok ? (mode === "clear" ? qsTr("Security code removed.")
                                                         : qsTr("Security code saved."))
                                   : errorText(r.code, "", r.seconds)
                notice.show()
            }
            if (mode === "clear")
                py.call("wattfish.backend.clear_pin", [dialog.currentPin], done)
            else
                py.call("wattfish.backend.set_pin", [dialog.newPin, dialog.currentPin], done)
        })
    }
    function logout() { py.call("wattfish.backend.logout", []) }

    function showVehiclePage() {
        pageStack.replaceAbove(null, Qt.resolvedUrl("pages/VehiclePage.qml"))
    }
    function showLoginPage() {
        pageStack.replaceAbove(null, Qt.resolvedUrl("pages/LoginPage.qml"))
    }

    function errorText(code, operation, detail) {
        switch (code) {
        case "pin_required":  return qsTr("Please enter the security code.")
        case "pin_wrong":     return qsTr("Wrong security code.")
        case "pin_locked":    return qsTr("Too many wrong attempts. Try again in %1 s.").arg(detail)
        case "pin_invalid":   return qsTr("The code must have 4 to 8 digits.")
        case "auth":          return qsTr("Login failed. Please check your credentials.")
        case "unreachable":   return qsTr("The vehicle could not be reached. Try again later.")
        case "vehicle_on":    return qsTr("The vehicle is switched on and refuses the command. " +
                                      "Switch it off and try again.")
        case "rate_limited":  return qsTr("Too many remote commands in a row. Start the vehicle once " +
                                      "with the key, switch it off and lock it – then remote " +
                                      "commands work again.")
        case "rejected":      return detail ? qsTr("The vehicle rejected the command: %1").arg(detail)
                                            : qsTr("The vehicle rejected the command.")
        case "not_supported": return qsTr("This function is not supported by your vehicle.")
        case "config":        return qsTr("Please log in first.")
        default:              return qsTr("Communication with the server failed.")
        }
    }

    function operationText(op) {
        switch (op) {
        case "login":   return qsTr("Logging in…")
        case "refresh": return qsTr("Waking up the vehicle…")
        case "lock":    return qsTr("Locking…")
        case "unlock":  return qsTr("Unlocking…")
        case "tailgate": return qsTr("Opening tailgate…")
        case "climate": return qsTr("Sending climate command…")
        case "defrost": return qsTr("Starting defrost…")
        case "seat_heating":
        case "steering_wheel_heating":
        case "rear_window_heating": return qsTr("Sending heating command…")
        default:        return qsTr("Please wait…")
        }
    }

    Notice {
        id: notice
        duration: Notice.Long
    }

    Python {
        id: py

        Component.onCompleted: {
            addImportPath(Qt.resolvedUrl("../python"))
            addImportPath(Qt.resolvedUrl("../python/vendor"))

            setHandler("busy", function(running, operation) {
                busyCount = Math.max(0, busyCount + (running ? 1 : -1))
                if (running) busyOperation = operation
            })
            setHandler("loggedIn", function(list) {
                vehicles = list
                if (list.length === 1) {
                    showVehiclePage()
                } else if (list.length === 0) {
                    notice.text = qsTr("No vehicle found in this account.")
                    notice.show()
                } else {
                    pageStack.replaceAbove(null, Qt.resolvedUrl("pages/VehicleSelectPage.qml"))
                }
            })
            setHandler("loggedOut", function() {
                errorMessage = ""
                vehicle = ({}); status = ({}); features = []; vehicles = []
                showLoginPage()
            })
            setHandler("vehicle", function(meta) {
                // sent again when the feature list changes: keep the user's
                // climate settings unless it is another vehicle
                var otherVehicle = meta.id !== vehicle.id
                vehicle = meta
                features = meta.features
                limits = meta.limits
                if (otherVehicle) climateTemperature = meta.limits.temp_default
            })
            setHandler("status", function(s, fresh) {
                status = s
                statusFresh = fresh
            })
            setHandler("commandDone", function(cmd) {
                errorMessage = ""
                commandFinished(cmd)
            })
            setHandler("error", function(code, operation, detail) {
                console.warn("wattfish error", code, operation, detail)
                if (operation === "login") {
                    loginFailed(code, detail)
                    return
                }
                if (code === "auth" || code === "config") {
                    errorMessage = ""
                    notice.text = errorText(code, operation, detail)
                    notice.show()
                    showLoginPage()
                    return
                }
                // multi-line banner on the page instead of a short one-line Notice
                errorMessage = errorText(code, operation, detail)
            })

            importModule("wattfish.backend", function() {
                call("wattfish.backend.startup", [], function(result) {
                    providers = result.providers
                    version = result.version
                    pinSet = result.pin_set
                    ready = true
                    if (result.configured) {
                        showVehiclePage()
                        call("wattfish.backend.resume", [])
                    } else {
                        showLoginPage()
                    }
                })
            })
        }

        onError: {
            console.error("python error: " + traceback)
            notice.text = qsTr("Internal error. See the system log for details.")
            notice.show()
        }
    }

    Component.onDestruction: py.call_sync("wattfish.backend.shutdown", [])
}
