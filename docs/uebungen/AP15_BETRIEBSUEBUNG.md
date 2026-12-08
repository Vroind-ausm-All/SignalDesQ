# Betriebsübung AP15 – Protokoll (2026-12-08)

Erzeugt von `python tools/betrieb_uebung.py`. Erfundene Installation in einem temporären Ordner, keine echten Daten, keine Abrufe nach außen. Webhook-Empfänger auf 127.0.0.1 steht für den Alarmdienst des Betreibers.

- SignalDesk 2.0.0-dev88, Python 3.13.18, Linux x86_64
- Ergebnis: **bestanden** (24 von 24 Schritten)
- Dauer gesamt: 4.6 s

| Fall | Schritt | Ergebnis | Angabe | nach s |
|---|---|---|---|---|
| A Restore auf leerem System | Protokoll-Anker extern ablegen (vor der Sicherung) | ok | protokoll-anker-20261208-214307.json | 0.57 |
| A Restore auf leerem System | Sicherung verschlüsselt anlegen und Wiederherstellungstest | ok | Satz 20261208-214307 | 1.11 |
| A Restore auf leerem System | Satz an zweiten Ort kopieren, Prüfsummen nachgerechnet | ok | 20261208-214307 → zweiter Ort | 1.11 |
| A Restore auf leerem System | Ausfall simuliert: Datenordner, Schlüsselordner und lokale Sicherungen gelöscht | ok |  | 1.12 |
| A Restore auf leerem System | gesamt-wiederherstellen in leeren Ordner (Signatur, Prüfsummen, Zeilenzahlen, Migration) | ok | 0.23 s | 1.35 |
| A Restore auf leerem System | Zeilenzahlen der Firmen gleich dem Manifest | ok | {"nord": 2, "sued": 1} | 1.35 |
| A Restore auf leerem System | Dienst auf neuem Ordner: /readyz, Anmeldung, Firmenliste | ok | /readyz 200, 2 Firmen sichtbar | 2.07 |
| A Restore auf leerem System | Wiederhergestelltes Verwaltungsprotokoll gegen den externen Anker von vor der Sicherung geprüft | ok | 7 Einträge | 2.08 |
| B Alarmkette | Ohne Sicherung und Anker: Alarm, Rückgabewert 1 | ok | anker, sicherung | 2.64 |
| B Alarmkette | Webhook hat den Alarm erhalten | ok |  | 2.64 |
| B Alarmkette | Gleicher Alarm 15 min später: nicht erneut gemeldet (erst nach 24 h) | ok |  | 2.65 |
| B Alarmkette | Nach Sicherung und Anker: Entwarnung gemeldet, Rückgabewert 0 | ok |  | 2.75 |
| B Alarmkette | Gekürztes Protokoll: Alarm „anker“ gemeldet | ok |  | 2.77 |
| B Alarmkette | Neuer Anker über gekürztes Protokoll verweigert | ok |  | 2.78 |
| B Alarmkette | alarm-test: Probemeldung angekommen | ok |  | 2.79 |
| B Alarmkette | Alarmprotokoll ohne Webhook-Token und ohne Kennungen der Organisationen | ok | 4 Zeilen | 2.79 |
| B Alarmkette | Meldungen ohne Kennungen der Organisationen und ohne Personendaten | ok |  | 2.79 |
| C Rollback nach Update | Vor dem Update: Sicherung mit Wiederherstellungstest | ok | 20261208-214310 | 3.96 |
| C Rollback nach Update | Missglücktes Update: Zustand „nicht_bereit“ | ok |  | 3.98 |
| C Rollback nach Update | Alarm „organisationen“ beim Webhook | ok |  | 3.99 |
| C Rollback nach Update | Rollback: Organisation aus dem Satz vor dem Update zurückgespielt (aktueller Stand vorher gesichert) | ok | zurückgespielt | 4.02 |
| C Rollback nach Update | Stand vor dem Update wieder da | ok | Gamma Demo AG | 4.03 |
| C Rollback nach Update | Zustand wieder „bereit“ | ok |  | 4.03 |
| C Rollback nach Update | Entwarnung beim Webhook | ok |  | 4.04 |

**Nicht Teil dieser Übung:** echter Server, echter Speicher am zweiten Ort, echter Alarmdienst hinter dem Webhook, Rollback eines Releases auf den Code der Vorversion. Die Übung auf dem Staging-Server steht in `docs/INCIDENT_UND_ROLLBACK.md` (Abschnitt Übungen) und ist offen (E6).
