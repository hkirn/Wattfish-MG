# Wattfish – Kurzanleitung

*Version 0.7.1 · Fernsteuerung für MG-Fahrzeuge (SAIC iSmart) unter Sailfish OS*

> Wattfish ist eine inoffizielle App und steht in keiner Verbindung zu SAIC
> Motor, MG oder Jolla. Sie nutzt eine inoffizielle Schnittstelle, die sich
> jederzeit ändern kann. Nutzung auf eigene Gefahr.

## 1. Voraussetzungen

- Telefon mit **Sailfish OS 5.x**
- Ein **MG-iSMART-Konto**, mit dem dein Auto **verknüpft** ist. Das geht nur in
  der Hersteller-App (Android oder iPhone), nicht in Wattfish: dort Konto
  anlegen und das Fahrzeug hinzufügen, meist über einen QR-Code auf dem Display
  im Auto.
- Für die Installation: **Entwicklermodus** (Einstellungen → Entwicklerwerkzeuge)
  mit eingeschalteter *Remote-Verbindung* und gesetztem Passwort

## 2. Installation

Passende Datei aus dem Release herunterladen – für aktuelle Telefone
`wattfish-…aarch64.rpm`, für ältere 32-Bit-Geräte `…armv7hl.rpm`.

**Vom PC aus** (IP-Adresse des Telefons steht in den Entwicklerwerkzeugen,
per USB meist `192.168.2.15`):

```
scp wattfish-0.7.1-1.aarch64.rpm defaultuser@192.168.2.15:
ssh defaultuser@192.168.2.15
devel-su pkcon -y install-local wattfish-0.7.1-1.aarch64.rpm
```

Das Telefon braucht dabei Internet: Die Pakete für Karte, Darstellung und
geschützte Passwortspeicherung werden von Jolla nachgeladen.

Wer den Quellcode hat, kann stattdessen `./deploy.sh` verwenden.
Ein Update wird genauso installiert; der Sicherheitscode bleibt erhalten.
**Beim Update von 0.5.1 oder älter** löscht Wattfish die alten Anmeldedaten –
melde dich danach einmal neu an.

## 3. Erste Anmeldung

1. **Wattfish** im App-Raster starten.
2. E-Mail-Adresse und Passwort des **MG-iSMART-Kontos** eingeben und die
   Region wählen (in Deutschland: *MG Europa*).
3. Bei mehreren Autos eines auswählen.

Meldet die App *In diesem Konto wurde kein Fahrzeug gefunden*, ist das Auto
nicht mit diesem Konto verknüpft oder die Region stimmt nicht.

**Nur eine App pro Konto:** Wattfish und die Hersteller-App können nicht
gleichzeitig mit demselben Konto angemeldet sein, die Anmeldung in der einen App
beendet die andere. Wer beide nutzen will, kann in der Hersteller-App ein
Sekundärkonto einrichten und Wattfish damit anmelden. Nutzer berichten, dass das
mit anderen Programmen funktioniert; mit Wattfish ist es nicht getestet.

Das Passwort wird verschlüsselt und nur auf dem Telefon gespeichert. Nach einem
Neustart des Telefons zeigt Wattfish einen Hinweis: Auf **Freigeben** tippen und
die Abfrage des Systems bestätigen. Ihr Text stammt von Sailfish OS.

## 4. Bedienung

**Fahrzeugseite**

- Oben Ladestand und Reichweite, beim Laden auch Ladeleistung und
  Restzeit. Antippen öffnet *Laden*.
- *Zugang*: Verriegeln, Entriegeln, Heckklappe öffnen.
- *Alles geschlossen* steht da, wenn Türen, Fenster, Heckklappe und Motorhaube
  zu sind; Offenes erscheint farbig. Antippen zeigt die Einzelheiten.
- Die Kacheln zeigen Temperaturen, Klimaanlage, Betriebszustand (ein/aus),
  Kilometerstand und 12-V-Batterie. Was das Auto nicht gemeldet hat, fehlt;
  nach dem Aktualisieren sind es meist mehr Werte.
- *Reifendruck* zeigt den Druck in bar an einem Auto von oben (vorne ist oben).
  Eine Warnung bei zu niedrigem Druck gibt die App nicht.
- **Nach unten ziehen → *Aktualisieren*** holt die aktuellen Werte vom Auto.
  Ohne Aktualisieren zeigt die App die letzten Werte vom Server. Kommt die App
  aus dem Hintergrund zurück, übernimmt sie neuere Werte vom Server von selbst.

**Klima & Heizung** – auf der Fahrzeugseite **nach links wischen**

- Temperatur und Gebläsestufe wählen, dann *Starten*. Läuft die Klimaanlage,
  stehen dort *Übernehmen* (für neue Werte) und *Stoppen*.
- *Enteisen* startet die Frontscheiben-Enteisung.
- Sitzheizung (Stufen), Lenkrad- und Heckscheibenheizung (aus/an) über die
  Auswahllisten; was läuft, erscheint orange. Die Sitzheizung erscheint nach
  dem ersten Aktualisieren.

**Laden** – Akkukarte auf der Fahrzeugseite antippen oder über das Menü

- *Laden starten* (Kabel muss angesteckt sein) und *Laden stoppen*.
- *AC-Ladestrom* zeigt die im Auto eingestellte Grenze. Ändern lässt sie sich nur
  im Auto, während es lädt; auf das Schnellladen (DC) wirkt sie nicht.
- Die App prüft danach, ob das Auto den Befehl umsetzt. Das kann eine Minute
  dauern.

**Position** – auf der Klimaseite nochmals **nach links wischen** oder über das
Menü der Fahrzeugseite

- Karte mit dem Auto, Koordinaten, Alter der Position und GPS-Empfang. Direkt nach
  dem Start der App kennt der Server manchmal schon eine Position, aber ohne
  Zeitpunkt; für die aktuelle *Aktualisieren* wählen.
- Antippen öffnet die Karte im Vollbild; dort lässt sie sich verschieben.
  *Zum Auto* holt das Auto zurück in die Mitte.
- *In Karten-App öffnen* übergibt die Position an eine installierte Karten-App,
  *Koordinaten kopieren* legt sie in die Zwischenablage.
- **Datenschutz:** Die Karte kommt von OpenStreetMap. Deren Server erhalten
  deine IP-Adresse und den Kartenausschnitt, also ungefähr den Standort des
  Autos. Abschalten unter **Einstellungen → Karte und Datenschutz**; dann zeigt
  die App nur Koordinaten und Alter.

**Cover** (App im Hintergrund): Ladestand mit Balken, Reichweite und Zustand;
die Cover-Aktion aktualisiert.

**Gut zu wissen**

- Befehle laufen über den Server des Herstellers und wecken das Auto auf –
  das dauert **bis zu 30 Sekunden**. Meist liefert die Antwort den neuen
  Zustand gleich mit; sonst fragt die App den Status danach ab.
- **Fehlermeldungen** stehen in einem Kasten oben auf der Seite und bleiben,
  bis du sie schließt oder die nächste Aktion startest.
  *Keine Verbindung zum Server* heißt meist, dass das Telefon offline ist:
  Internet einschalten und **Aktualisieren** wählen.
- **Zu viele Fernbefehle hintereinander** (beim MG4 z. B. drei Klimastarts in
  etwa 30 Minuten) sperrt das Auto weitere Fernbefehle. Abhilfe: einmal mit
  dem Schlüssel starten, ausschalten und verriegeln.
- Meldet der Server einen Fehler, das Auto hat den Befehl aber trotzdem
  ausgeführt, zeigt die App keine Fehlermeldung an (kommt z. B. beim
  Ausschalten der Klimaanlage vor).
- **Ist das Auto eingeschaltet** (fahrbereit, Schlüssel erkannt), lehnt es
  Verriegeln und Klima ab. Die App warnt vorher; die Ablehnung kommt erst nach
  etwa 30 Sekunden. Aus der Ferne ausschalten geht nicht – im Auto ausschalten
  oder mit dem Knopf am Türgriff verriegeln.

## 5. Sicherheitscode (optional)

Unter **Einstellungen → Sicherheitscode** lässt sich ein Zahlencode (4–8 Ziffern)
festlegen. Dann fragen *Entriegeln* und *Heckklappe öffnen* diesen Code ab.
Nach drei Fehlversuchen wird die Eingabe kurz gesperrt (30 Sekunden,
danach länger). Ändern und Entfernen erfordern den aktuellen Code.
Meldet die App einen beschädigten Sicherheitscode, melde dich ab und wieder an
und lege ihn neu fest.

## 6. Bei Problemen: API-Protokoll

Unter **Einstellungen → Protokoll → API-Protokoll aufzeichnen** schreibt die
App die Kommunikation mit dem Hersteller-Server in eine Datei – ohne
Passwort, Token, Konto, FIN und Position. Lesen mit Entwicklermodus:

```
ssh defaultuser@192.168.2.15 'tail -n 100 ~/.local/share/org.wattfish/wattfish/wattfish.log'
```

Das Protokoll danach wieder ausschalten oder unter *Protokoll löschen*
entfernen.

## 7. Kommandozeile (nur für Fortgeschrittene)

`wattfish-cli` steuert das Auto aus Terminal und Skripten. Dafür
**Einstellungen → Kommandozeile → wattfish-cli erlauben** einschalten. Vorsicht:
Das Passwort liegt dann zusätzlich **nur schwach verschlüsselt** auf dem Telefon
(der Schlüssel steht im öffentlichen Quellcode).
Ausschalten oder Abmelden löscht es dort wieder.

## 8. Abmelden und Deinstallieren

- **Abmelden:** Auf der Fahrzeugseite nach unten ziehen, *Einstellungen* öffnen
  und unter *Anmeldung* auf *Abmelden* tippen. Das löscht die Anmeldedaten und
  das gespeicherte Passwort; Sicherheitscode und Einstellungen bleiben.
- **Deinstallieren:** Vorher abmelden, sonst bleibt das gespeicherte Passwort
  auf dem Telefon. Dann App-Symbol lange drücken → *Deinstallieren*, oder per
  Terminal `devel-su pkcon remove wattfish`.

## 9. Mehr Informationen

Ausführliche Anleitung, Quellcode und Lizenzen:
<https://github.com/hkirn/Wattfish-MG> · Website: <https://hkirn.github.io>
