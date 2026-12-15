# Betriebsübung AP15 – Protokoll (2026-12-15)

Erzeugt von `python tools/betrieb_uebung.py`. Erfundene Installation in einem temporären Ordner, keine echten Daten, keine Abrufe nach außen. Webhook-Empfänger auf 127.0.0.1 steht für den Alarmdienst des Betreibers.

- SignalDesk 2.0.0-dev102, Python 3.13.18, Linux x86_64
- Ergebnis: **bestanden** (42 von 42 Schritten)
- Dauer gesamt: 11.2 s

| Fall | Schritt | Ergebnis | Angabe | nach s |
|---|---|---|---|---|
| A Restore auf leerem System | Protokoll-Anker extern ablegen (vor der Sicherung) | ok | protokoll-anker-20261215-221602.json | 0.82 |
| A Restore auf leerem System | Sicherung verschlüsselt anlegen und Wiederherstellungstest | ok | Satz 20261215-221602 | 1.47 |
| A Restore auf leerem System | Satz an zweiten Ort kopieren, Prüfsummen nachgerechnet | ok | 20261215-221602 → zweiter Ort | 1.48 |
| A Restore auf leerem System | Ausfall simuliert: Datenordner, Schlüsselordner und lokale Sicherungen gelöscht | ok |  | 1.49 |
| A Restore auf leerem System | gesamt-wiederherstellen in leeren Ordner (Signatur, Prüfsummen, Zeilenzahlen, Migration) | ok | 0.34 s | 1.83 |
| A Restore auf leerem System | Zeilenzahlen der Firmen gleich dem Manifest | ok | {"nord": 2, "sued": 1} | 1.83 |
| A Restore auf leerem System | Nord: Anmeldung und eigene Firmenliste nach Restore | ok | /readyz 200, 2 Firmen sichtbar | 2.62 |
| A Restore auf leerem System | Nord: Gleiche Suche findet nur eigene Firmen | ok |  | 2.62 |
| A Restore auf leerem System | Nord: Aus Treffern geöffnete Firmenakten zeigen den eigenen Bestand | ok |  | 2.62 |
| A Restore auf leerem System | Nord: Rechercheexport enthält ausschließlich die eigenen Firmen | ok | 2 Firmen im CSV | 2.62 |
| A Restore auf leerem System | Süd: Anmeldung und eigene Firmenliste nach Restore | ok | /readyz 200, 1 Firmen sichtbar | 3.37 |
| A Restore auf leerem System | Süd: Gleiche Suche findet nur eigene Firmen | ok |  | 3.37 |
| A Restore auf leerem System | Süd: Aus Treffern geöffnete Firmenakten zeigen den eigenen Bestand | ok |  | 3.37 |
| A Restore auf leerem System | Süd: Rechercheexport enthält ausschließlich die eigenen Firmen | ok | 1 Firmen im CSV | 3.37 |
| A Restore auf leerem System | Wiederhergestelltes Verwaltungsprotokoll gegen den externen Anker von vor der Sicherung geprüft | ok | 11 Einträge | 3.38 |
| B Alarmkette | Ohne Sicherung und Anker: Alarm, Rückgabewert 1 | ok | anker, sicherung | 4.12 |
| B Alarmkette | Webhook hat den Alarm erhalten | ok |  | 4.12 |
| B Alarmkette | Gleicher Alarm 15 min später: nicht erneut gemeldet (erst nach 24 h) | ok |  | 4.13 |
| B Alarmkette | Nach Sicherung und Anker: Entwarnung gemeldet, Rückgabewert 0 | ok |  | 4.19 |
| B Alarmkette | Gekürztes Protokoll: Alarm „anker“ gemeldet | ok |  | 4.2 |
| B Alarmkette | Neuer Anker über gekürztes Protokoll verweigert | ok |  | 4.21 |
| B Alarmkette | alarm-test: Probemeldung angekommen | ok |  | 4.22 |
| B Alarmkette | Alarmprotokoll ohne Webhook-Token und ohne Kennungen der Organisationen | ok | 4 Zeilen | 4.22 |
| B Alarmkette | Meldungen ohne Kennungen der Organisationen und ohne Personendaten | ok |  | 4.22 |
| C Rollback nach Update | Vor dem Update: Sicherung mit Wiederherstellungstest | ok | 20261215-221607 | 5.6 |
| C Rollback nach Update | Missglücktes Update: Zustand „nicht_bereit“ | ok |  | 5.62 |
| C Rollback nach Update | Alarm „organisationen“ beim Webhook | ok |  | 5.64 |
| C Rollback nach Update | Rollback: Organisation aus dem Satz vor dem Update zurückgespielt (aktueller Stand vorher gesichert) | ok | zurückgespielt | 5.67 |
| C Rollback nach Update | Stand vor dem Update wieder da | ok | Gamma Demo AG | 5.67 |
| C Rollback nach Update | Zustand wieder „bereit“ | ok |  | 5.68 |
| C Rollback nach Update | Entwarnung beim Webhook | ok |  | 5.69 |
| D Release-Rollback auf Vorversion | Code der Vorversion 2.0.0-dev101 aus git bereitgestellt (eigener Ordner, eigener Prozess) | ok | 6059453d1f → aktueller Code 2.0.0-dev102 | 6.27 |
| D Release-Rollback auf Vorversion | Vorversion 2.0.0-dev101: Installation eingerichtet (zwei erfundene Organisationen) | ok | Schema 58 | 7.92 |
| D Release-Rollback auf Vorversion | Vor dem Update: Sicherung mit der Vorversion, Wiederherstellungstest | ok | 20261215-221610 | 8.4 |
| D Release-Rollback auf Vorversion | Update auf 2.0.0-dev102: Dienst gestartet, Organisationen migriert, neue Daten geschrieben | ok | Schema 58 → 59 | 8.43 |
| D Release-Rollback auf Vorversion | 5a: Vorversion VOR dem Start – Zustand „nicht_bereit“, neueres Schema erkannt | ok | Schema 59 statt 58 | 8.75 |
| D Release-Rollback auf Vorversion | Kopie geprüft: Start der Vorversion VOR dem Zurückspielen | ok | Vorversion kennzeichnet die neuere Datenbank still als Schema 58 – darum 5b vor dem Start (seit dev102 verweigert) | 9.11 |
| D Release-Rollback auf Vorversion | 5b: nord mit der Vorversion aus dem Satz vor dem Update zurückgespielt, Stand nach dem Update vorher gesichert | ok | signaldesk-20261215-221611-beschaedigt.sqlite3 | 9.5 |
| D Release-Rollback auf Vorversion | 5b: sued mit der Vorversion aus dem Satz vor dem Update zurückgespielt, Stand nach dem Update vorher gesichert | ok | signaldesk-20261215-221611-beschaedigt.sqlite3 | 9.83 |
| D Release-Rollback auf Vorversion | Vorversion: Zustand „bereit“ | ok |  | 10.12 |
| D Release-Rollback auf Vorversion | Vorversion 2.0.0-dev101 läuft: /readyz 200, Anmeldung und eigene Firmenliste | ok | 2 Firmen sichtbar | 11.16 |
| D Release-Rollback auf Vorversion | Daten nach dem Update fehlen nach dem Rollback (Organisationen informieren); im vorher gesicherten Stand erhalten | ok |  | 11.16 |

Fall D lief mit dem Code von 2.0.0-dev101 aus git (`git archive`, eigener Ordner, eigene Prozesse mit `python -I`).

**Nicht Teil dieser Übung:** echter Server, echter Speicher am zweiten Ort, echter Alarmdienst hinter dem Webhook, echte Rollen und Erreichbarkeit. Die Übung auf dem Staging-Server steht in `docs/INCIDENT_UND_ROLLBACK.md` (Abschnitt Übungen) und ist offen (E6).
