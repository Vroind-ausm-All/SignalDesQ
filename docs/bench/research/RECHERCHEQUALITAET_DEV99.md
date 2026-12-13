# Recherchequalität dev99: Impressum, Abruf und Rollen

Ausgangspunkt war die Messung an 100 Firmen auf dem Stand dev98 ([Trefferqualität](TREFFERQUALITAET_DEV98.md)). Über die vorgegebenen Verzeichnislinks lieferten 56 Firmen kein belegtes Ergebnis. Die Ursachen verteilten sich so: robots.txt 11, TLS 5, kein auswertbares Impressum 5, DNS 2, 401/403 2, Umleitung 2, Verbindung 1. Der Rest waren lesbare Impressen, in denen die Regeln keine Funktion erkannten. dev99 setzt an drei Stellen an.

## 1. Rollen im Impressum (Regeln `regel:impressum-v2`, Rollen `rollen-v2`)

Gemessen mit `python tools/bench_impressum_rollen.py` an 55 erfundenen Schreibweisen und 17 Gegenproben (`tests/fixtures/impressum_rollen/varianten.json`). Umgebung: Linux-Container, Python 3.13, kein Netz. Rohdaten: [`rq-impressum-rollen.json`](../rq-impressum-rollen.json).

| Messgröße | dev98 | dev99 |
|---|---:|---:|
| Schreibweisen vollständig erkannt | 29 / 55 | 54 / 55 |
| Fehlfunde in Gegenproben (Stellenanzeige, Abteilung, Firmenname) | 1 / 17 | 0 / 17 |
| Gefundene Personen mit Beleg für Name und Funktion | 38 / 38 | 63 / 63 |

Offen bleibt eine Schreibweise: Namen ganz in Großbuchstaben. Die Regeln wurden an dieser Menge entwickelt. Die Zahlen zeigen, welche Schreibweisen abgedeckt sind. Präzision und Recall auf echten Firmen messen sie nicht. `tools/bench_persons.py` ist unverändert (Präzision 9/9, Recall 9/12).

## 2. Abrufwege

- **www-Ausweichversuch:** Scheitert die Startseite ohne „www“ an Verbindung, TLS, Zeitlimit, fehlender Domain oder HTTP 404/410/5xx, liest die Recherche `www.<domain>` und vermerkt das im Protokoll. Bei robots.txt-Sperren, 401/403 oder Quellsperren gibt es keinen zweiten Versuch (Regel 7).
- **Fehlendes Zwischenzertifikat (AIA):** Bei der Meldung „Aussteller nicht gefunden“ lädt der Abruf das Zwischenzertifikat einmal über die HTTP-Adresse im Zertifikat (`sales_tool/research/fetchers/aia.py`, höchstens 16 KB, öffentliche Ziele mit IP-Pinning). Danach prüft er die Kette vollständig gegen die Systemzertifikate. Fremde, selbst ausgestellte oder unpassende Zertifikate werden nicht verwendet. Eine ungültige Kette bleibt ein TLS-Fehler.
- **Mehrere Adressen:** Antwortet die erste öffentliche Adresse eines Hosts nicht, versucht der Abruf bis zu vier geprüfte Adressen.
- **robots.txt nach RFC 9309:** Byte-Order-Mark wird ignoriert. Der Produktname muss genau passen. Mehr als fünf Umleitungen gelten als „nicht verfügbar“ und damit als erlaubt.

Tests: `tests/test_rq_recherchequalitaet.py`. Die TLS-Fälle laufen gegen einen lokalen Server mit erfundener Zertifikatskette.

## Was noch nicht gemessen ist

Die Wirkung auf die 100 echten Firmen ist offen. Die eingefrorenen Seiten liegen nur beim Eigentümer. Die Wiedergabe misst nur den Rollengewinn (Abschnitt 1): Für die neuen Abrufwege gibt es keine gespeicherten Antworten, sie enden dort als Quellfehler. Wiedergabe auf dem eigenen Rechner:

```bash
python docs/bench/research/replay_firmen.py --code . --faelle <faelle.json> --aufnahmen <ordner> --einzelfaelle dev99.json
```

Die Wirkung von www-Versuch und AIA zeigt erst ein neuer Live-Lauf derselben Liste.
