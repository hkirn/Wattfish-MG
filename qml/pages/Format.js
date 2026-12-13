.pragma library

/**
 * Tell whether a status value is known.
 * @param {*} v  value from the vehicle status
 * @returns {bool} false for undefined and null
 */
function known(v) { return v !== undefined && v !== null }

/**
 * Format a number in the user's locale.
 * @param {number} v  value, may be undefined or null
 * @param {int} decimals  number of decimal places
 * @param {string} unit  unit to append, e.g. "km"; empty = none
 * @returns {string} the text, "–" if the value is unknown
 */
function number(v, decimals, unit) {
    if (!known(v)) return "–"
    return Number(v).toLocaleString(Qt.locale(), "f", decimals) + (unit ? " " + unit : "")
}

/**
 * List the open doors or windows.
 * @param {Object} map  position -> is open, e.g. {front_left: true}; may be undefined
 * @returns {string[]} keys of the open ones
 */
function openParts(map) {
    var open = []
    if (!map) return open
    for (var k in map) if (map[k]) open.push(k)
    return open
}

/**
 * Tell whether the vehicle status contains a GPS position.
 * @param {Object} s  vehicle status, see core.models.VehicleStatus
 * @returns {bool} true if both coordinates are known
 */
function hasPosition(s) { return known(s.latitude) && known(s.longitude) }
