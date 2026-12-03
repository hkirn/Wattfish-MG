.pragma library

function known(v) { return v !== undefined && v !== null }

function number(v, decimals, unit) {
    if (!known(v)) return "–"
    return Number(v).toLocaleString(Qt.locale(), "f", decimals) + (unit ? " " + unit : "")
}

function openParts(map) {
    var open = []
    if (!map) return open
    for (var k in map) if (map[k]) open.push(k)
    return open
}
