# Wattfish - QML (Silica) UI + Python backend via PyOtherSide.
# Launched by sailfish-qml, so no C++ sources are needed.

TARGET = wattfish

CONFIG += sailfishapp_qml

SAILFISHAPP_ICONS = 86x86 108x108 128x128 172x172

DISTFILES += \
    qml/wattfish.qml \
    qml/cover/CoverPage.qml \
    qml/pages/*.qml \
    qml/pages/Format.js \
    rpm/wattfish.spec \
    rpm/wattfish.changes \
    translations/*.ts \
    wattfish.desktop

# Python backend + vendored libraries (pycryptodome is added by the spec)
python.files = python/wattfish python/vendor
python.path = /usr/share/$${TARGET}/python
INSTALLS += python

# Headless command line entry point (timers, debugging)
cli.files = bin/wattfish-cli
cli.path = /usr/bin
INSTALLS += cli

CONFIG += sailfishapp_i18n
TRANSLATIONS += translations/wattfish-de.ts
