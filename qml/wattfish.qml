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
    property bool showMap: false    // map allowed (settings), set at startup
    property bool cliAllowed: false // password also in a weakly encrypted file for wattfish-cli
    // last error of a command/refresh, shown by pages/ErrorBanner.qml until it is
    // closed, the next action starts or a command succeeds
    property string errorMessage: ""
    property string errorOperation: ""  // operation errorMessage belongs to
    property string errorCode: ""       // code errorMessage belongs to
    property string loginHint: ""       // why the login page is shown, "" = no hint
    property string loginProvider: ""   // provider and values to fill in the login
    property var loginSettings: ({})    // form, without password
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
    signal commandDeferred()    // command waits for a warning that can be cancelled

    initialPage: Component { StartupPage { } }
    cover: Qt.resolvedUrl("cover/CoverPage.qml")
    allowedOrientations: Orientation.All

    // Back in the foreground: take over newer data from the server's cache
    // (does not wake the car; the backend limits how often it asks).
    onApplicationActiveChanged: {
        if (applicationActive && ready)
            py.call("wattfish.backend.sync", [])
    }

    /**
     * Tell whether the vehicle offers a function.
     * @param {string} feature  value of core.models.Feature, e.g. "climate"
     * @returns {bool} true if it is offered
     */
    function has(feature) { return features.indexOf(feature) >= 0 }

    /**
     * "Charging" plus the charging power when the car reported it.
     * @param {Object} s  vehicle status, see core.models.VehicleStatus
     * @returns {string} translated text
     */
    function chargingText(s) {
        if (s.charging_power_kw > 0)
            return qsTr("Charging · %1 kW")
                   .arg(Number(s.charging_power_kw).toLocaleString(Qt.locale(), "f", 1))
        return qsTr("Charging")
    }

    /**
     * Remaining charging time.
     * @param {Object} s  vehicle status, see core.models.VehicleStatus
     * @returns {string} e.g. "1 h 40 min left", empty if not reported
     */
    function chargingTimeText(s) {
        var minutes = s.charging ? s.charging_minutes_left : 0
        if (!(minutes > 0)) return ""
        var hours = Math.floor(minutes / 60)
        return hours > 0 ? qsTr("%1 h %2 min left").arg(hours).arg(minutes % 60)
                         : qsTr("%1 min left").arg(minutes)
    }

    /**
     * State of cable and charging incl. power and remaining time.
     * @param {Object} s  vehicle status, see core.models.VehicleStatus
     * @returns {string} translated text, empty if unknown
     */
    function chargeStateText(s) {
        if (s.charging) {
            var left = chargingTimeText(s)
            return chargingText(s) + (left ? " · " + left : "")
        }
        if (s.plugged_in === true) return qsTr("Plugged in")
        return s.plugged_in === false ? qsTr("Not plugged in") : ""
    }

    // ---- actions ------------------------------------------------------------
    /**
     * Log in; result via loggedIn or the loginFailed signal.
     * @param {string} providerId  id of the provider, e.g. "saic"
     * @param {Object} settings  values of the login form by field key
     */
    function login(providerId, settings) {
        var known = {}
        for (var i = 0; i < providers.length; ++i) {
            if (providers[i].id !== providerId) continue
            providers[i].fields.forEach(function(f) {
                if (f.kind !== "password" && settings[f.key] !== undefined) known[f.key] = settings[f.key]
            })
        }
        loginProvider = providerId
        loginSettings = known
        py.call("wattfish.backend.login", [providerId, settings])
    }

    /**
     * Select the vehicle to show and control.
     * @param {string} id  id from the list of vehicles
     */
    function selectVehicle(id) {
        if (id !== vehicle.id) {    // never show the values of the previous vehicle
            vehicle = ({}); status = ({}); features = []
        }
        py.call("wattfish.backend.select_vehicle", [id])
    }

    /**
     * Read the vehicle status.
     * @param {bool} fresh  true (default) = wake the car for live data,
     *                      false = values stored by the server
     */
    function refresh(fresh) {
        errorMessage = ""
        py.call("wattfish.backend.refresh", [fresh === undefined ? true : fresh])
    }

    /**
     * Send a command; warns first if the car is switched on.
     * @param {Object} cmd  serialised command, e.g. {type: "lock"}, see core/commands.py
     * @param {string} pin  security code, only needed for commands that open the car
     */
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
        onTriggered: {
            commandDeferred()
            Remorse.popupAction(pageStack.currentPage,
                                qsTr("Vehicle is switched on – sending anyway"),
                                function() {
                                    py.call("wattfish.backend.run_command", [cmd, pin])
                                })
        }
    }

    /**
     * Send a command that opens the vehicle: asks for the security code if
     * one is set, otherwise shows a remorse timer.
     * @param {Object} cmd  serialised command, e.g. {type: "unlock"}
     * @param {string} remorseText  text of the remorse timer
     * @param {Page} page  page that shows the remorse timer
     */
    function secureCommand(cmd, remorseText, page) {
        if (pinSet) {
            var dialog = pageStack.push(Qt.resolvedUrl("pages/PinDialog.qml"), { mode: "verify" })
            dialog.accepted.connect(function() { command(cmd, dialog.currentPin) })
        } else {
            Remorse.popupAction(page, remorseText, function() { command(cmd) })
        }
    }

    /**
     * Open the dialog to set, change or remove the security code.
     * @param {string} mode  "set", "change" or "clear"
     */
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

    /**
     * Allow or forbid wattfish-cli; warns before the password is stored with weak protection.
     * @param {bool} allowed  new choice
     */
    function changeCliAllowed(allowed) {
        var change = function() {
            py.call("wattfish.backend.set_cli_allowed", [allowed], function(r) {
                cliAllowed = r.allowed
                if (!r.code) return
                notice.text = r.code === "password_release"
                              ? qsTr("Please release the password on the vehicle page first.")
                              : qsTr("The setting could not be changed.")
                notice.show()
            })
        }
        if (!allowed) {
            change()
            return
        }
        pageStack.push(Qt.resolvedUrl("pages/CliWarningDialog.qml")).accepted.connect(change)
    }

    /**
     * Attach the page that is opened by swiping left (Sailfish attached page).
     * Features arrive asynchronously, so pages call this when they become
     * active and when the features change; does nothing on inactive pages.
     * @param {Page} page  calling page; remembers the url in its "attachedUrl"
     * @param {string} url  page relative to this file, empty = none
     */
    function attachPage(page, url) {
        if (page.status !== PageStatus.Active) return
        var next = pageStack.nextPage(page)
        if (next && page.attachedUrl !== url) {
            pageStack.popAttached()
            next = null
        }
        if (url && !next) pageStack.pushAttached(Qt.resolvedUrl(url))
        page.attachedUrl = url
    }

    /** Log out and delete the login data. */
    function logout() { py.call("wattfish.backend.logout", []) }

    /** Replace all pages by the vehicle page. */
    function showVehiclePage() {
        pageStack.replaceAbove(null, Qt.resolvedUrl("pages/VehiclePage.qml"))
    }

    /** Let the system ask for the device lock to read the stored password. */
    function releasePassword() {
        errorMessage = ""
        py.call("wattfish.backend.release_password", [])
    }

    /** Open the login page on top, so that swiping back is possible. */
    function enterPassword() { pageStack.push(Qt.resolvedUrl("pages/LoginPage.qml")) }

    /** Replace all pages by the login page. */
    function showLoginPage() {
        pageStack.replaceAbove(null, Qt.resolvedUrl("pages/LoginPage.qml"))
    }

    /**
     * Translate an error of the backend.
     * @param {string} code  error code, see core/errors.py and security.py,
     *                       or "no_vehicle" (login worked, but the account has no vehicle)
     * @param {string} operation  operation that failed (currently not used)
     * @param {string|int} detail  server message, or remaining seconds for "pin_locked"
     * @returns {string} translated text
     */
    function errorText(code, operation, detail) {
        switch (code) {
        case "pin_required":  return qsTr("Please enter the security code.")
        case "pin_wrong":     return qsTr("Wrong security code.")
        case "pin_locked":    return qsTr("Too many wrong attempts. Try again in %1 s.").arg(detail)
        case "pin_damaged":   return qsTr("The stored security code is damaged. Log out and log in " +
                                      "again to remove it, then set a new one.")
        case "pin_invalid":   return qsTr("The code must have 4 to 8 digits.")
        case "no_connection": return qsTr("No connection to the server. Please check the internet " +
                                      "connection and try again.")
        case "auth":          return qsTr("Login failed. Please check your credentials.")
        case "no_vehicle":    return qsTr("No vehicle found in this account. Link the car to your " +
                                      "account in the manufacturer's app first, then log in here " +
                                      "again. If it is already linked, check the account and region.")
        case "unreachable":   return qsTr("The vehicle could not be reached. Try again later.")
        case "vehicle_on":    return qsTr("The vehicle is switched on and refuses the command. " +
                                      "Switch it off and try again.")
        case "rate_limited":  return qsTr("Too many remote commands in a row. Start the vehicle once " +
                                      "with the key, switch it off and lock it – then remote " +
                                      "commands work again.")
        case "rejected":      return detail ? qsTr("The vehicle rejected the command: %1").arg(detail)
                                            : qsTr("The vehicle rejected the command.")
        case "not_confirmed":
            return qsTr("The vehicle did not start or stop charging. Check the cable, the " +
                        "charger and a charging schedule set in the vehicle.")
        case "not_supported": return qsTr("This function is not supported by your vehicle.")
        case "config":        return qsTr("Please log in first.")
        case "password_needed": return qsTr("The password is not stored. Please log in again.")
        case "password_release": return qsTr("Your password is stored encrypted. After a restart of " +
                                      "the phone you have to release it once. Sailfish OS then asks " +
                                      "whether Wattfish may retrieve the password.")
        case "password_locked": return qsTr("The stored password was not released. Confirm the " +
                                      "device lock or enter the password.")
        case "password_not_saved": return qsTr("The password could not be stored securely. You " +
                                      "stay logged in until you close the app.")
        default:              return qsTr("Communication with the server failed.")
        }
    }

    /**
     * Describe a running operation.
     * @param {string} op  operation of the busy event, e.g. "refresh"
     * @returns {string} translated text
     */
    function operationText(op) {
        switch (op) {
        case "login":   return qsTr("Logging in…")
        case "releasePassword": return qsTr("Waiting for the release…")
        case "refresh": return qsTr("Waking up the vehicle…")
        case "lock":    return qsTr("Locking…")
        case "unlock":  return qsTr("Unlocking…")
        case "tailgate": return qsTr("Opening tailgate…")
        case "climate": return qsTr("Sending climate command…")
        case "defrost": return qsTr("Starting defrost…")
        case "seat_heating":
        case "steering_wheel_heating":
        case "rear_window_heating": return qsTr("Sending heating command…")
        case "charging": return qsTr("Sending charging command…")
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

            // running: bool, operation: name of the operation
            setHandler("busy", function(running, operation) {
                busyCount = Math.max(0, busyCount + (running ? 1 : -1))
                if (running) busyOperation = operation
            })
            // list: vehicles of the account [{id, name, model, brand}]
            setHandler("loggedIn", function(list) {
                vehicles = list
                errorMessage = ""
                loginHint = ""
                // the login removes a damaged security code
                call("wattfish.backend.security_status", [], function(s) { pinSet = s.pin_set })
                if (list.length === 1) {
                    showVehiclePage()
                } else if (list.length === 0) {
                    // stays on the login page, so that it can be repeated after linking
                    loginFailed("no_vehicle", "")
                } else {
                    pageStack.replaceAbove(null, Qt.resolvedUrl("pages/VehicleSelectPage.qml"))
                }
            })
            // removed: false = the password could not be deleted
            setHandler("loggedOut", function(removed) {
                errorMessage = ""
                loginSettings = ({})
                cliAllowed = false
                loginHint = removed ? "" : qsTr("The stored password could not be deleted. It is no " +
                                                "longer used and is replaced at the next login.")
                vehicle = ({}); status = ({}); features = []; vehicles = []
                showLoginPage()
            })
            // meta: {id, name, model, brand, features[], limits{}}
            setHandler("vehicle", function(meta) {
                // sent again when the feature list changes: keep the user's
                // climate settings unless it is another vehicle
                var otherVehicle = meta.id !== vehicle.id
                vehicle = meta
                features = meta.features
                limits = meta.limits
                if (otherVehicle) climateTemperature = meta.limits.temp_default
                // the app start failed before (e.g. no network) and was repeated
                if (errorOperation === "resume" || errorCode === "password_release") errorMessage = ""
            })
            // s: VehicleStatus as dict, fresh: true = directly from the car
            setHandler("status", function(s, fresh) {
                status = s
                statusFresh = fresh
            })
            // cmd: type of the command, e.g. "lock"
            setHandler("commandDone", function(cmd) {
                errorMessage = ""
                commandFinished(cmd)
            })
            // code: see errorText(), operation: what failed, detail: server message
            setHandler("error", function(code, operation, detail) {
                console.warn("wattfish error", code, operation, detail)
                if (operation === "login") {
                    loginFailed(code, detail)
                    return
                }
                if (code === "password_needed") {
                    errorMessage = ""
                    loginHint = errorText(code, operation, detail)
                    showLoginPage()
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
                errorOperation = operation
                errorCode = code
            })

            importModule("wattfish.backend", function() {
                call("wattfish.backend.startup", [], function(result) {
                    providers = result.providers
                    version = result.version
                    pinSet = result.pin_set
                    showMap = result.show_map
                    cliAllowed = result.cli_allowed
                    loginProvider = result.provider
                    loginSettings = result.settings
                    if (result.outdated)
                        loginHint = qsTr("Wattfish now stores your password encrypted. The old " +
                                         "login data was deleted, please log in again once.")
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
