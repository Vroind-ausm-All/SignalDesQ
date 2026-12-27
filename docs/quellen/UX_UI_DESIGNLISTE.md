# UX/UI-Designliste: Piktogramme und Gestaltung

Stand 27.12.2026, Version 2.0.0-dev111. Grundlage: alle 31 Ansichten und die Firmenakte mit erfundenen Daten.

Abschnitt 2 nennt, was noch gestaltet werden muss. Abschnitt 3 zeigt den fertigen Symbolsatz.

## 1. Ergebnis in Kürze

- **Fertig:** 90 eigene Piktogramme, 12 Bilder für leere Ansichten und ein einheitliches Logo-Zeichen in der App. 64 Piktogramme und alle 12 Bilder sind eingebaut.
- **Gezeichnet, aber noch ohne Platz:** 26 Piktogramme (Abschnitt 3).
- **Noch zu gestalten:** 16 Punkte (Abschnitt 2). Vier davon sollten vor dem Pilottest fertig sein.
- **Entscheidung des Eigentümers nötig:** Auswahl des Logos (Abschnitt 6).

**Vorher und nachher: Ansicht Heute**

![Vorher: Schriftzeichen als Symbole, leere Liste als Textzeile](bilder/dashboard_vorher.png)

![Nachher: eigene Symbole und ein Bild mit nächstem Schritt](bilder/dashboard_nachher.png)

**Vorher und nachher: Ansicht Vergleich**

![Vorher](bilder/compare_vorher.png)

![Nachher](bilder/compare_nachher.png)

## 2. Was noch gestaltet werden muss

**Vor dem Pilottest**

| Nr. | Element | Heutiger Zustand | Zu liefern |
|---|---|---|---|
| 1 | Logo und Wortmarke | Sechs Vorschläge liegen vor: `docs/quellen/LOGOVORSCHLAEGE_2026-12-27.pdf`, dazu „DesQ“ mit steigendem Kurs in zwei Fassungen: `docs/quellen/LOGO_DESQ_2026-12-27.pdf`, Dateien in `docs/quellen/logos/`. Nicht markenrechtlich geprüft | Auswahl durch den Eigentümer, danach Einbau |
| 2 | Programmsymbol | Browser-Symbol und Windows-Symbol noch in altem Dunkelgrün, die App ist blau | SVG, ICO mit 16, 32, 48 und 256 px, PNG 192 und 512 px |
| 3 | Kartenhintergrund | Punkte auf einem Gradnetz ohne Umriss, die Orte sind kaum zuzuordnen | Umriss Deutschland mit Bundesländern (SVG). Quelle und Lizenz vorher prüfen |
| 4 | Anmeldung und Betreiberseite | Ohne eigene Symbole, ohne neues Logo-Zeichen | Anmeldung, Fehlerfall, Organisationswahl, Betreiberübersicht |

**Zusammen mit geplanten Arbeitspaketen**

| Nr. | Element | Heutiger Zustand | Zu liefern | Paket |
|---|---|---|---|---|
| 5 | Kanal-Ampel mit Telefonempfehlung | Seit dev110 „nicht empfohlen“ mit Grund und Fundstelle; Statuswort mit ✓ oder ! | Eigenes Symbol für „nicht empfohlen“, damit es nicht wie eine Sperre aussieht | AP29 erledigt |
| 6 | Website-Kurzbericht (A4) | Nur Textdatei | Titelbereich, Befundkarte mit Fundstelle, Rahmen für Bildschirmfoto, Fußzeile | AP30 |
| 7 | Symbole der Anlassliste | Nicht vorhanden | Website-Ausfall, abgelaufenes Zertifikat, neuer Firmeneintrag (LEI) | AP31 |
| 8 | Produktseite | Nicht vorhanden | Aufbau für Rechner und Handy, drei Produktbilder, Vorschaubild 1200 × 630 px | AP32 |

**Danach**

| Nr. | Element | Heutiger Zustand | Zu liefern |
|---|---|---|---|
| 9 | Restliche Piktogramme einbauen | 26 gezeichnet, ohne Platz | Je Symbol eine Stelle, nur wo es das Finden erleichtert |
| 10 | Pfeil ↗ bei Links | Schriftzeichen, seit dev109 nur noch für andere Websites und Druckseiten | Symbole „extern“ und „drucken“ an allen Stellen |
| 11 | Menüpfeil ▾ | Schriftzeichen in Filter- und Spaltenmenüs | Ein kleiner Pfeil im Stil des Symbolsatzes |
| 12 | Kleine leere Bereiche | Nur ein grauer Satz, zum Beispiel „Noch keine Aufträge“ | Einheitliche Kurzform: Symbol, Satz, nächster Schritt |
| 13 | Ladezustand | Hinweiszeile mit Uhr | Platzhalter in Form der späteren Liste, ohne Bewegung bei „Bewegung reduzieren“ |
| 14 | Erste Schritte | Textliste mit fünf Punkten | Symbol je Schritt und sichtbarer Fortschritt |
| 15 | Briefkopf für Angebot, Rechnung und Mahnung | Kein Feld für ein eigenes Firmenlogo | Platz, Größe und Verhalten ohne Logo |
| 16 | Bildvergleich im Test | Fehlt. Gestaltungsfehler fallen nur beim Ansehen auf | Vorlagen der 31 Ansichten bei 1280 und 390 px |

## 3. Der Symbolsatz

„Eingebaut“ heißt: im Programm sichtbar. „Gezeichnet“ heißt: in der Symboldatei vorhanden, die Spalte „Ort“ nennt dann die vorgesehene Stelle.

### Navigation und Rahmen

| Bild | Name | Bedeutung | Ort | Stand |
|---|---|---|---|---|
| `:marke:` | marke | Logo: Signallinie | Seitenleiste oben | eingebaut |
| `:heute:` | heute | Heute | Seitenleiste, Suche | eingebaut |
| `:finden:` | finden | Finden, Suchen | Seitenleiste, Kopfzeile | eingebaut |
| `:firmen:` | firmen | Firmen, Stammdaten | Seitenleiste, Einstellungen | eingebaut |
| `:angebote:` | angebote | Angebote | Seitenleiste, Akte | eingebaut |
| `:abrechnen:` | abrechnen | Abrechnen | Seitenleiste | eingebaut |
| `:einstellungen:` | einstellungen | Einstellungen | Seitenleiste | eingebaut |
| `:hilfe:` | hilfe | Hilfe | Seitenleiste, Einstellungen | eingebaut |
| `:menue:` | menue | Menü öffnen | Kopfzeile auf dem Handy | eingebaut |
| `:einklappen:` | einklappen | Navigation schmal | Seitenleiste unten | eingebaut |
| `:ausklappen:` | ausklappen | Navigation breit | Seitenleiste unten | eingebaut |
| `:glocke:` | glocke | Benachrichtigungen | Kopfzeile | eingebaut |
| `:schliessen:` | schliessen | Schließen, Filter entfernen | Dialoge, Filterchips | eingebaut |
| `:schloss:` | schloss | Fehlende Rechte | Zustandshinweis | eingebaut |
| `:offline:` | offline | Offline | Zustandshinweis, Kopfzeile | eingebaut |
| `:konto:` | konto | Eigenes Konto | Kontobereich | gezeichnet |
| `:abmelden:` | abmelden | Abmelden | Kontobereich | eingebaut |

### Aktionen

| Bild | Name | Bedeutung | Ort | Stand |
|---|---|---|---|---|
| `:plus:` | plus | Neu anlegen | Suche | eingebaut |
| `:haken:` | haken | Bestätigen, auswählen | Menüs mit Auswahl | gezeichnet |
| `:bearbeiten:` | bearbeiten | Bearbeiten | Akte, Stammdaten | gezeichnet |
| `:loeschen:` | loeschen | Endgültig löschen | Rechnungen, Zeiten, Aufgaben | eingebaut |
| `:aktualisieren:` | aktualisieren | Neu laden, neu prüfen | Aufträge, Bewertungen | eingebaut |
| `:hochladen:` | hochladen | Datei wählen | Import, Rechnungen | eingebaut |
| `:herunterladen:` | herunterladen | Datei speichern | Exporte, Kalender | gezeichnet |
| `:filter:` | filter | Filter | Suche | eingebaut |
| `:spalten:` | spalten | Spalten wählen | Firmenliste | gezeichnet |
| `:sortieren:` | sortieren | Sortieren | Tabellen auf dem Handy | gezeichnet |
| `:verschieben:` | verschieben | Phase ändern | Pipeline | eingebaut |
| `:start:` | start | Auftrag starten | Suche, Aufträge | eingebaut |
| `:pause:` | pause | Auftrag anhalten | Aufträge | gezeichnet |
| `:stopp:` | stopp | Abgebrochen | Zustandshinweis | eingebaut |
| `:kopieren:` | kopieren | Text kopieren | Entwürfe, Vorlagen | gezeichnet |
| `:drucken:` | drucken | Drucken, PDF | Angebot, Rechnung | gezeichnet |
| `:extern:` | extern | Öffnet eine andere Website | Links auf Fundstellen (heute Zeichen ↗) | gezeichnet |
| `:ansehen:` | ansehen | Vorschau | Rechnung, Bericht | gezeichnet |
| `:merken:` | merken | Eigene Ansicht, merken | Firmenliste | eingebaut |
| `:zuruecknehmen:` | zuruecknehmen | Rückgängig | Hinweis nach einer Aktion | gezeichnet |
| `:mehr:` | mehr | Weitere Aktionen | Zeilenmenü | gezeichnet |

### Kontaktwege

| Bild | Name | Bedeutung | Ort | Stand |
|---|---|---|---|---|
| `:telefon:` | telefon | Telefon | Akte: Verlauf und Kanal-Ampel | eingebaut |
| `:mail:` | mail | E-Mail | Akte: Verlauf und Kanal-Ampel | eingebaut |
| `:brief:` | brief | Brief | Akte: Kanal-Ampel | eingebaut |
| `:website:` | website | Website | Suche | eingebaut |
| `:formular:` | formular | Kontaktformular | Akte: Kontaktwege | gezeichnet |
| `:gespraech:` | gespraech | Persönliches Gespräch | Akte: Kontaktwege | gezeichnet |
| `:termin:` | termin | Termin | Kontakt & Termine, Einstellungen | eingebaut |
| `:empfehlung:` | empfehlung | Empfehlung | Herkunft einer Firma | gezeichnet |

### Verlauf einer Firma

| Bild | Name | Bedeutung | Ort | Stand |
|---|---|---|---|---|
| `:notiz:` | notiz | Notiz | Akte | eingebaut |
| `:aufgabe:` | aufgabe | Aufgabe | Akte, Suche | eingebaut |
| `:bericht:` | bericht | Firmen-Bericht | Akte, Aufgaben | eingebaut |
| `:beleg:` | beleg | Zitat, Fundstelle | Akte | eingebaut |
| `:bewertung:` | bewertung | Website-Bewertung | Akte, Suche | eingebaut |
| `:signal:` | signal | Kaufsignal | Akte, Suche | eingebaut |
| `:rechnung:` | rechnung | Rechnung | Akte, Suche | eingebaut |
| `:fund:` | fund | Fund aus der Suche | Akte, Suche | eingebaut |

### Status (jede Form ist ohne Farbe unterscheidbar)

| Bild | Name | Bedeutung | Ort | Stand |
|---|---|---|---|---|
| `:ok:` | ok | Erledigt, belegt, zulässig | Akte, Passung, Übergabe | eingebaut |
| `:hinweis:` | hinweis | Prüfen, mögliche Dublette | Sichten, Passung | eingebaut |
| `:gesperrt:` | gesperrt | Kontaktsperre | Akte, Passung | eingebaut |
| `:fehler:` | fehler | Fehlgeschlagen | Quellen, Zustandshinweis | eingebaut |
| `:offen:` | offen | Noch offen | Akte, Übergabe | eingebaut |
| `:teilweise:` | teilweise | Teilweise fertig | Akte, Zustandshinweis | eingebaut |
| `:unbekannt:` | unbekannt | Keine Daten | Passung | gezeichnet |
| `:uhr:` | uhr | Lädt, wartet | Zustandshinweis | eingebaut |
| `:veraltet:` | veraltet | Daten zu alt | Zustandshinweis | eingebaut |
| `:info:` | info | Hinweis ohne Handlungsbedarf | Zustandshinweis | eingebaut |

### Fachbegriffe

| Bild | Name | Bedeutung | Ort | Stand |
|---|---|---|---|---|
| `:person-geprueft:` | person-geprueft | Person geprüft | Kontakte | eingebaut |
| `:person-kandidat:` | person-kandidat | Person nur gefunden | Kontakte | eingebaut |
| `:personen:` | personen | Kontakte, Team | Suche, Ansichten des Teams | eingebaut |
| `:ort:` | ort | Standort | Akte, Karte | gezeichnet |
| `:karte:` | karte | Karte | Suche | eingebaut |
| `:liste:` | liste | Liste, Arbeitsplatz | Suche | eingebaut |
| `:vergleich:` | vergleich | Vergleich | Suche | eingebaut |
| `:pipeline:` | pipeline | Pipeline, Chance | Suche | eingebaut |
| `:datenpflege:` | datenpflege | Datenpflege | Suche | eingebaut |
| `:quelle:` | quelle | Datenquelle | Einstellungen | eingebaut |
| `:register:` | register | Handelsregister | Kaufsignale | gezeichnet |
| `:siegel:` | siegel | Prüfsiegel | Akte | gezeichnet |
| `:stelle:` | stelle | Stellenanzeige | Kaufsignale | gezeichnet |
| `:ausschreibung:` | ausschreibung | Ausschreibung | Kaufsignale | gezeichnet |
| `:auftrag:` | auftrag | Auftrag | Suche | eingebaut |
| `:zeit:` | zeit | Zeiterfassung | Aufträge | gezeichnet |
| `:kennzahl:` | kennzahl | Kennzahlen, Auswertung | Suche | eingebaut |
| `:steuer:` | steuer | Steuer & Export | Suche | eingebaut |
| `:ausgabe:` | ausgabe | Ausgaben | Suche | eingebaut |
| `:konzern:` | konzern | Konzernverbund | Akte | gezeichnet |
| `:sicherung:` | sicherung | Sicherung & Zugang | Einstellungen | eingebaut |
| `:schluessel:` | schluessel | Zugangsdaten | Einstellungen | gezeichnet |
| `:darstellung:` | darstellung | Farben und Dichte | Einstellungen | eingebaut |
| `:preise:` | preise | Leistungen & Preise | Einstellungen | eingebaut |
| `:ziel:` | ziel | Zielkunden | Einstellungen | eingebaut |
| `:ki:` | ki | KI-Werkzeuge | Einstellungen | eingebaut |
| `:frage:` | frage | Gesprächsfrage | Gesprächsleitfaden | gezeichnet |

### Bilder für leere Ansichten

| Bild | Name | Bedeutung | Ort | Stand |
|---|---|---|---|---|
| `:bild-heute:` | bild-heute | Nichts fällig | Heute | eingebaut |
| `:bild-finden:` | bild-finden | Nichts mehr zu sichten | Sichten | eingebaut |
| `:bild-firmen:` | bild-firmen | Noch keine Firma | Firmenliste, Karte, Kennzahlen | eingebaut |
| `:bild-kontakte:` | bild-kontakte | Noch keine Person | Kontakte | eingebaut |
| `:bild-angebote:` | bild-angebote | Noch kein Angebot | Angebote | eingebaut |
| `:bild-auftraege:` | bild-auftraege | Noch kein Auftrag | Aufträge & Betreuung | eingebaut |
| `:bild-rechnungen:` | bild-rechnungen | Noch keine Rechnung | Rechnungen | eingebaut |
| `:bild-vergleich:` | bild-vergleich | Keine Firma gewählt | Vergleich | eingebaut |
| `:bild-listen:` | bild-listen | Noch keine Liste | Listen | eingebaut |
| `:bild-signale:` | bild-signale | Kein Signal | Signalverlauf | eingebaut |
| `:bild-recherche:` | bild-recherche | Keine Recherche | Arbeitsplatz | eingebaut |
| `:bild-suche-leer:` | bild-suche-leer | Filter ohne Treffer | Firmenliste, Kontakte, Sichten, Angebote, Rechnungen | eingebaut |

## 4. Stand je Ansicht

| Ansicht | Bild bei leerer Ansicht | Was dort noch fehlt |
|---|---|---|
| Heute: Übersicht | ja | Symbole für Erste Schritte (14) |
| Heute: Aufgaben | nein | Kurzform für leere Gruppen (12) |
| Heute: Kontakt & Termine | nein | Kurzform (12) |
| Finden: Sichten | ja | – |
| Finden: Neue Suche | nicht nötig | Menüpfeil (11) |
| Finden: Import | nein | Kurzform (12) |
| Finden: Recherche & Berichte | nein | Kurzform (12), Pause-Symbol (9) |
| Finden: Recherche-Arbeitsplatz | ja | – |
| Finden: URL-Recherche | nur Symbol | Externe Links (10) |
| Finden: Website-Scoring | nein | Kurzform (12) |
| Finden: Kaufsignale | nein | Symbole für Register, Stelle, Ausschreibung (9) |
| Finden: Signalverlauf | ja | – |
| Finden: Firmen-Bericht | nein | Externe Links (10) |
| Finden: Karte | ja | Kartenhintergrund (3) |
| Firmen: Firmenliste | ja | Menüpfeil (11), Symbol für Spalten (9) |
| Firmen: Kontakte | ja | – |
| Firmen: Pipeline | nein | Kurzform für leere Spalten (12) |
| Firmen: Vergleich | ja | – |
| Firmen: Listen | ja | – |
| Firmen: Datenpflege | nein | Kurzform (12) |
| Firmenakte | nein | Kanal-Ampel (5), Symbole für Prüfsiegel und Konzern (9) |
| Angebote: Angebote | ja | Briefkopf (15) |
| Angebote: Aufträge & Betreuung | ja | Symbol für Zeiterfassung (9) |
| Angebote: Auswertung | nein | Kurzform (12) |
| Angebote: Kennzahlen | ja | – |
| Abrechnen: Rechnungen | ja | Briefkopf (15), Drucksymbol (10) |
| Abrechnen: Ausgaben | nein | Kurzform (12) |
| Abrechnen: Auswertung | nein | Kurzform (12) |
| Abrechnen: Steuer & Export | nein | Symbol zum Herunterladen (9) |
| Einstellungen | nicht nötig | – |
| Einstellungen: KI-Werkzeuge | nur Symbol | – |
| Einstellungen: Hilfe & Leitfaden | nicht nötig | Symbol für Gesprächsfragen (9) |

## 5. Regeln für neue Symbole

1. **Zeichenfläche** 24 × 24, Linie 1,75, runde Enden. Bilder 128 × 88 mit derselben Linie.
2. **Farbe** kommt immer vom umgebenden Text. In der Symboldatei steht keine feste Farbe, dadurch passen alle Themen hell und dunkel.
3. **Bedeutung steht im Text.** Das Symbol ist Zusatz und wird Vorleseprogrammen nicht angesagt. Ein Knopf nur mit Symbol braucht eine Beschriftung (`aria-label`).
4. **Schriftzeichen** bleiben nur, wo sie auf jedem Rechner gleich aussehen: ← → › ✓ ＋ ×. Emoji und Zeichen wie ☎ oder ⚙ sind nicht erlaubt.
5. **Ein Symbol, eine Bedeutung.** Der Papierkorb löscht, das × schließt oder entfernt einen Filter, ↗ führt aus dem Programm heraus.
6. **Status** braucht eine eigene Form, nicht nur eine eigene Farbe.
7. **Neues Symbol:** in `sales_tool/public/icons.svg` zeichnen, hier eintragen, mit `uiIcon('name')` einsetzen. `tests/test_symbole.py` prüft alle drei Schritte.

## 6. Entscheidungen des Eigentümers

| Frage | Empfehlung |
|---|---|
| Welches Logo? | „DesQ“ mit steigendem Kurs: Fassung A mit Pfeil als Logo, Fassung B ohne Pfeil für Symbole unter 32 px. Vor dem Verkauf Namen und Zeichen markenrechtlich prüfen lassen |
| Schreibweise im Programm | „DesQ“, „SignalDesQ“ oder weiter „SignalDesk“ wie bisher in der App. Zusammen mit dem Logo festlegen |
| Farbe des Programmsymbols | Blau wie das Standardthema. Das alte Dunkelgrün kommt im Standardthema nicht vor |
| Telefonregel (E8) | Entschieden am 27.12.2026: Empfehlung nach geltendem Recht, keine Sperre |
