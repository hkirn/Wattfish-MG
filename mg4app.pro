# MG4App - QML (Silica) UI + Python backend via PyOtherSide.
# Launched by sailfish-qml, so no C++ sources are needed.

TARGET = mg4app

CONFIG += sailfishapp_qml

SAILFISHAPP_ICONS = 86x86 108x108 128x128 172x172

DISTFILES += \
    qml/mg4app.qml \
    qml/cover/CoverPage.qml \
    qml/pages/*.qml \
    qml/pages/Format.js \
    rpm/mg4app.spec \
    rpm/mg4app.changes \
    translations/*.ts \
    mg4app.desktop

# Python backend + vendored libraries (pycryptodome is added by the spec)
python.files = python/mg4app python/vendor
python.path = /usr/share/$${TARGET}/python
INSTALLS += python

# Headless command line entry point (timers, debugging)
cli.files = bin/mg4app-cli
cli.path = /usr/bin
INSTALLS += cli

CONFIG += sailfishapp_i18n
TRANSLATIONS += translations/mg4app-de.ts
