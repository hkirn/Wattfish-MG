#!/usr/bin/env python3
"""Fill translations/wattfish-de.ts with the German texts below.

Workflow: build once (or run lupdate) to collect new strings, add their
German text to DE, run this script, rebuild.
"""
import pathlib
import xml.etree.ElementTree as ET

DE = {
    "Refresh": "Aktualisieren",
    "Climate & heating": "Klima & Heizung",
    "Climate": "Klimaanlage",
    "on": "an",
    "off": "aus",
    "Interior": "Innen",
    "Fan speed": "Gebläse",
    "Apply": "Übernehmen",
    "Start": "Starten",
    "Stop": "Stoppen",
    "Defrost": "Enteisen",
    "Heating": "Heizung",
    "Seat front left": "Sitz vorne links",
    "Seat front right": "Sitz vorne rechts",
    "level %1": "Stufe %1",
    "Seat rear left": "Sitz hinten links",
    "Seat rear right": "Sitz hinten rechts",
    "Steering wheel heating": "Lenkradheizung",
    "Rear window heating": "Heckscheibenheizung",
    "Commands are sent via the manufacturer's server and can take up to 30 seconds while the vehicle wakes up.":
        "Befehle laufen über den Server des Herstellers und können bis zu 30 Sekunden dauern, während das Fahrzeug aufwacht.",
    "Wattfish": "Wattfish",
    "Updating…": "Aktualisiere…",
    "Charging": "Lädt",
    "Charging · %1 kW": "Lädt · %1 kW",
    "%1 h %2 min left": "noch %1 h %2 min",
    "%1 min left": "noch %1 min",
    "Not plugged in": "Nicht angesteckt",
    "Charging control": "Laden",
    "Start charging": "Laden starten",
    "Stop charging": "Laden stoppen",
    "Charging state unknown. Pull down to refresh.": "Ladezustand unbekannt. Zum Aktualisieren nach unten ziehen.",
    "AC current limit": "AC-Ladestrom",
    "Maximum": "Maximum",
    "Set in the vehicle, Wattfish only shows it. Has no effect on DC fast charging.":
        "Wird im Auto eingestellt, Wattfish zeigt den Wert nur an. Gilt nicht für das Schnellladen (DC).",
    "After a command the app checks whether the vehicle follows it. This can take a minute.":
        "Nach einem Befehl prüft die App, ob das Fahrzeug ihn umsetzt. Das kann eine Minute dauern.",
    "Sending charging command…": "Sende Ladebefehl…",
    "The vehicle did not start or stop charging. Check the cable, the charger and a charging schedule set in the vehicle.":
        "Das Fahrzeug hat das Laden nicht gestartet oder gestoppt. Prüfe Kabel, Ladestation und einen im Fahrzeug eingestellten Ladezeitplan.",
    "Locked": "Verriegelt",
    "Unlocked": "Entriegelt",
    "Log in": "Anmelden",
    "Use the account of the vehicle manufacturer's app. The password is stored encrypted on this device only.":
        "Verwende das Konto der Hersteller-App. Das Passwort wird verschlüsselt und nur auf diesem Gerät gespeichert.",
    "Service": "Dienst",
    "E-mail address": "E-Mail-Adresse",
    "Password": "Passwort",
    "Region": "Region",
    "User name": "Benutzername",
    "MG Europe": "MG Europa",
    "MG Australia / NZ": "MG Australien / NZ",
    "MG Turkey": "MG Türkei",
    "MG Brazil": "MG Brasilien",
    "Maxus Europe": "Maxus Europa",
    "Demo vehicle": "Demo-Fahrzeug",
    "Log out": "Abmelden",
    "Logging out": "Abmelden",
    "Login": "Anmeldung",
    "Command line": "Kommandozeile",
    "Allow wattfish-cli": "wattfish-cli erlauben",
    "Your password is also stored weakly encrypted on this device. Switch this off to delete that file.":
        "Dein Passwort ist zusätzlich schwach verschlüsselt auf diesem Gerät gespeichert. Schalte dies aus, um die Datei zu löschen.",
    "For the terminal and scripts. Your password is then also stored weakly encrypted on this device.":
        "Für Terminal und Skripte. Dein Passwort wird dann zusätzlich schwach verschlüsselt auf diesem Gerät gespeichert.",
    "Please release the password on the vehicle page first.":
        "Bitte gib zuerst das Passwort auf der Fahrzeugseite frei.",
    "The setting could not be changed.": "Die Einstellung konnte nicht geändert werden.",
    "Store password less securely?": "Passwort weniger sicher speichern?",
    "Allow": "Erlauben",
    "The command line tool wattfish-cli cannot read the encrypted password. If you allow it, Wattfish additionally stores your password in a file on this device that is only weakly encrypted: the key is in the public source code.":
        "Das Kommandozeilenprogramm wattfish-cli kann das verschlüsselte Passwort nicht lesen. Wenn du es erlaubst, speichert Wattfish dein Passwort zusätzlich in einer Datei auf diesem Gerät, die nur schwach verschlüsselt ist: Der Schlüssel steht im öffentlichen Quellcode.",
    "Other programs outside the app sandbox and anyone with access to the terminal or SSH can then get the password. With it they can log in to your account and control your vehicle, also without the security code of Wattfish.":
        "Andere Programme außerhalb der App-Sandbox und jeder mit Zugriff auf Terminal oder SSH können dann an das Passwort kommen. Damit können sie sich in deinem Konto anmelden und dein Fahrzeug steuern, auch ohne den Sicherheitscode von Wattfish.",
    "Backups of the phone may contain the file.": "Backups des Telefons können die Datei enthalten.",
    "If you switch this off again or log out, Wattfish deletes the file. Copies in backups remain. Only allow it if you need the command line.":
        "Wenn du dies wieder ausschaltest oder dich abmeldest, löscht Wattfish die Datei. Kopien in Backups bleiben bestehen. Erlaube es nur, wenn du die Kommandozeile brauchst.",
    "Logging out deletes the login data and the stored password from this device. The security code and the settings are kept. Log out before you uninstall Wattfish or switch to another account.":
        "Abmelden löscht die Anmeldedaten und das gespeicherte Passwort von diesem Gerät. Sicherheitscode und Einstellungen bleiben erhalten. Melde dich ab, bevor du Wattfish deinstallierst oder das Konto wechselst.",
    "Change vehicle": "Fahrzeug wechseln",
    "Settings": "Einstellungen",
    "Vehicle": "Fahrzeug",
    "VIN": "FIN",
    "About": "Über",
    "Wattfish %1 – unofficial remote control for SAIC vehicles (MG, Maxus). Not affiliated with SAIC Motor or MG.":
        "Wattfish %1 – inoffizielle Fernsteuerung für SAIC-Fahrzeuge (MG, Maxus). Keine Verbindung zu SAIC Motor oder MG.",
    "Uses %1 (MIT license).": "Verwendet %1 (MIT-Lizenz).",
    "Starting…": "Starte…",
    "front left": "vorne links",
    "Tyre pressure in bar": "Reifendruck in bar",
    "front right": "vorne rechts",
    "rear left": "hinten links",
    "rear right": "hinten rechts",
    "all closed": "alle geschlossen",
    "open: %1": "offen: %1",
    "Updated: %1": "Aktualisiert: %1",
    "Plugged in": "Angesteckt",
    "Access": "Zugang",
    "Doors": "Türen",
    "locked": "verriegelt",
    "unlocked": "entriegelt",
    "Lock": "Verriegeln",
    "Unlock": "Entriegeln",
    "Unlocking vehicle": "Fahrzeug wird entriegelt",
    "Open tailgate": "Heckklappe öffnen",
    "Opening tailgate": "Heckklappe wird geöffnet",
    "Windows": "Fenster",
    "Tailgate": "Heckklappe",
    "open": "offen",
    "closed": "geschlossen",
    "Bonnet": "Motorhaube",
    "Outside": "Außen",
    "Odometer": "Kilometerstand",
    "12 V battery": "12-V-Batterie",
    "Showing the last values stored by the server. Pull down and choose Refresh to wake up the vehicle.":
        "Angezeigt werden die zuletzt auf dem Server gespeicherten Werte. Zum Aufwecken des Fahrzeugs nach unten ziehen und „Aktualisieren“ wählen.",
    "Select vehicle": "Fahrzeug wählen",
    "No vehicles": "Keine Fahrzeuge",
    "No connection to the server. Please check the internet connection and try again.":
        "Keine Verbindung zum Server. Bitte die Internetverbindung prüfen und erneut versuchen.",
    "The stored security code is damaged. Log out and log in again to remove it, then set a new one.":
        "Der gespeicherte Sicherheitscode ist beschädigt. Melde dich ab und wieder an, um ihn zu "
        "entfernen, und lege dann einen neuen fest.",
    "Login failed. Please check your credentials.": "Anmeldung fehlgeschlagen. Bitte Zugangsdaten prüfen.",
    "The vehicle could not be reached. Try again later.": "Das Fahrzeug ist nicht erreichbar. Bitte später erneut versuchen.",
    "The vehicle rejected the command.": "Das Fahrzeug hat den Befehl abgelehnt.",
    "The vehicle rejected the command: %1": "Das Fahrzeug hat den Befehl abgelehnt: %1",
    "The vehicle is switched on and refuses the command. Switch it off and try again.":
        "Das Fahrzeug ist eingeschaltet und lehnt den Befehl ab. Bitte ausschalten und erneut versuchen.",
    "Vehicle is switched on – sending anyway": "Fahrzeug ist eingeschaltet – wird trotzdem gesendet",
    "Power state": "Betriebszustand",
    "Too many remote commands in a row. Start the vehicle once with the key, switch it off and lock it – then remote commands work again.":
        "Zu viele Fernbefehle hintereinander. Fahrzeug einmal mit dem Schlüssel starten, ausschalten und verriegeln – danach funktionieren Fernbefehle wieder.",
    "This function is not supported by your vehicle.": "Diese Funktion wird von deinem Fahrzeug nicht unterstützt.",
    "Please log in first.": "Bitte zuerst anmelden.",
    "The password is not stored. Please log in again.":
        "Das Passwort ist nicht gespeichert. Bitte melde dich neu an.",
    "The stored password was not released. Confirm the device lock or enter the password.":
        "Das gespeicherte Passwort wurde nicht freigegeben. Bestätige die Gerätesperre oder gib das Passwort ein.",
    "The password could not be stored securely. You stay logged in until you close the app.":
        "Das Passwort konnte nicht geschützt gespeichert werden. Du bleibst angemeldet, bis du die App schließt.",
    "The stored password could not be deleted. It is no longer used and is replaced at the next login.":
        "Das gespeicherte Passwort konnte nicht gelöscht werden. Es wird nicht mehr verwendet und bei der nächsten Anmeldung ersetzt.",
    "Wattfish now stores your password encrypted. The old login data was deleted, please log in again once.":
        "Wattfish speichert dein Passwort jetzt verschlüsselt. Die alten Anmeldedaten wurden gelöscht, bitte melde dich einmal neu an.",
    "Try again": "Erneut versuchen",
    "Release": "Freigeben",
    "Waiting for the release…": "Warte auf die Freigabe…",
    "Your password is stored encrypted. After a restart of the phone you have to release it once. Sailfish OS then asks whether Wattfish may retrieve the password.":
        "Dein Passwort ist verschlüsselt gespeichert. Nach einem Neustart des Telefons musst du es einmal freigeben. Sailfish OS fragt dann, ob Wattfish das Passwort abrufen darf.",
    "Enter password": "Passwort eingeben",
    "Communication with the server failed.": "Die Verbindung zum Server ist fehlgeschlagen.",
    "Logging in…": "Anmeldung läuft…",
    "Waking up the vehicle…": "Fahrzeug wird aufgeweckt…",
    "Locking…": "Verriegeln…",
    "Unlocking…": "Entriegeln…",
    "Opening tailgate…": "Heckklappe öffnen…",
    "Sending climate command…": "Klimabefehl wird gesendet…",
    "Starting defrost…": "Enteisung wird gestartet…",
    "Sending heating command…": "Heizbefehl wird gesendet…",
    "Please wait…": "Bitte warten…",
    "No vehicle found in this account. Link the car to your account in the manufacturer's app first, then log in here again. If it is already linked, check the account and region.":
        "In diesem Konto wurde kein Fahrzeug gefunden. Verknüpfe das Auto zuerst in der Hersteller-App "
        "mit deinem Konto und melde dich hier dann erneut an. Ist es schon verknüpft, prüfe Konto und "
        "Region.",
    "Internal error. See the system log for details.": "Interner Fehler. Details im Systemprotokoll.",
    # security code
    "Set security code": "Sicherheitscode festlegen",
    "Change security code": "Sicherheitscode ändern",
    "Remove security code": "Sicherheitscode entfernen",
    "Security code": "Sicherheitscode",
    "Enter a new code with %1 to %2 digits": "Neuen Code mit %1 bis %2 Ziffern eingeben",
    "Repeat the new code": "Neuen Code wiederholen",
    "Enter the security code to confirm": "Zum Bestätigen Sicherheitscode eingeben",
    "Enter the current code": "Aktuellen Code eingeben",
    "Confirm": "Bestätigen",
    "Save": "Speichern",
    "Too many wrong attempts. Try again in %1 s.":
        "Zu viele Fehlversuche. Erneut versuchen in %1 s.",
    "The codes do not match.": "Die Codes stimmen nicht überein.",
    "Next": "Weiter",
    "active": "aktiv",
    "not set": "nicht festgelegt",
    "Optional. If set, the code is asked for before unlocking the vehicle or opening the tailgate.":
        "Optional. Wenn festgelegt, wird der Code vor dem Entriegeln und dem Öffnen der Heckklappe abgefragt.",
    "Set code": "Code festlegen",
    "Security code removed.": "Sicherheitscode entfernt.",
    "Security code saved.": "Sicherheitscode gespeichert.",
    "Please enter the security code.": "Bitte Sicherheitscode eingeben.",
    "Wrong security code.": "Falscher Sicherheitscode.",
    "The code must have 4 to 8 digits.": "Der Code muss 4 bis 8 Ziffern haben.",
    # licenses
    "Licenses": "Lizenzen",
    "Open project website": "Projektseite öffnen",
    "License text not available.": "Lizenztext nicht verfügbar.",
    # API log
    "Log": "Protokoll",
    "Record API log": "API-Protokoll aufzeichnen",
    "Writes the communication with the vehicle library to a file in the app's private folder. Password, tokens, account, VIN and position are removed. Only for troubleshooting.":
        "Schreibt die Kommunikation mit der Fahrzeug-Bibliothek in eine Datei im privaten Ordner der App. Passwort, Token, Konto, FIN und Position werden entfernt. Nur zur Fehlersuche.",
    "Delete log": "Protokoll löschen",
    "Deleting log": "Protokoll wird gelöscht",
    "%1 bytes": "%1 Byte",
    "%1 KB": "%1 KB",
    "Wattfish is free software under the MIT license. It uses %1 and further open source libraries.":
        "Wattfish ist freie Software unter der MIT-Lizenz. Verwendet werden %1 und weitere Open-Source-Bibliotheken.",
    # vehicle page
    "Range": "Reichweite",
    "door %1": "Tür %1",
    "window %1": "Fenster %1",
    "tailgate": "Heckklappe",
    "bonnet": "Motorhaube",
    "Open: %1": "Offen: %1",
    "Everything closed": "Alles geschlossen",
    "Nothing reported open": "Nichts offen gemeldet",
    "No data yet. Pull down to refresh.": "Noch keine Daten. Zum Aktualisieren nach unten ziehen.",
    # climate page
    "interior %1": "innen %1",
    # settings
    "Change": "Ändern",
    "Remove": "Entfernen",
    # position and map
    "Position": "Position",
    "Vehicle position": "Fahrzeugposition",
    "Coordinates": "Koordinaten",
    "Recorded": "Stand",
    "today": "heute",
    "GPS reception": "GPS-Empfang",
    "good, %1 satellites": "gut, %1 Satelliten",
    "weak, %1 satellites": "schwach, %1 Satelliten",
    "available": "vorhanden",
    "none, last known position": "keiner, letzte bekannte Position",
    "Open in map app": "In Karten-App öffnen",
    "No map app found.": "Keine Karten-App gefunden.",
    "Copy coordinates": "Koordinaten kopieren",
    "Coordinates copied.": "Koordinaten kopiert.",
    "The map is not available on this device.": "Die Karte ist auf diesem Gerät nicht verfügbar.",
    "The map is switched off in the settings.": "Die Karte ist in den Einstellungen ausgeschaltet.",
    "No position known": "Keine Position bekannt",
    "Pull down and choose Refresh. This wakes up the vehicle.":
        "Nach unten ziehen und Aktualisieren wählen. Das weckt das Fahrzeug auf.",
    "Close": "Schließen",
    "To the vehicle": "Zum Auto",
    "No internet connection – the map cannot be loaded.":
        "Keine Internetverbindung – die Karte kann nicht geladen werden.",
    "Map and privacy": "Karte und Datenschutz",
    "Show map": "Karte anzeigen",
    "The map on the position page is loaded from the OpenStreetMap servers. They receive your IP address and the map section shown, and so learn roughly where your vehicle is. This only happens while the map is open. If switched off, the app shows only the coordinates and their age and does not contact OpenStreetMap.":
        "Die Karte auf der Positionsseite wird von den Servern von OpenStreetMap geladen. Diese erhalten dabei deine IP-Adresse und den angezeigten Kartenausschnitt und erfahren so ungefähr, wo dein Auto steht. Das geschieht nur, solange die Karte geöffnet ist. Ist sie ausgeschaltet, zeigt die App nur Koordinaten und Alter der Position und nimmt keinen Kontakt zu OpenStreetMap auf.",
}

path = pathlib.Path(__file__).resolve().parents[1] / "translations" / "wattfish-de.ts"
tree = ET.parse(path)
missing = []
for msg in tree.getroot().iter("message"):
    if msg.find("translation").get("type") in ("obsolete", "vanished"):
        continue
    src = msg.find("source").text
    tr = msg.find("translation")
    if src in DE:
        tr.text = DE[src]
        tr.attrib.pop("type", None)
    else:
        missing.append(src)
tree.write(path, encoding="utf-8", xml_declaration=True)
print("missing:", missing or "none")
