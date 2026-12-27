# Status, offene Aufgaben und Arbeitspakete

> **Erzeugt aus [`plan/open_intelligence.json`](plan/open_intelligence.json) mit `python tools/plan_status.py --write` – nicht von Hand ändern.** Diese Datei ist der Einstieg für jede Arbeitssitzung. Status wird nur in der Planquelle gepflegt (CLAUDE.md Regel 11); Pakete, Abnahmen und Nachweise im Detail stehen im [Masterplan](MASTERPLAN_OPEN_INTELLIGENCE.md).

Code-Stand: **2.0.0-dev111**, Schema **59** (aus `sales_tool/__init__.py` und `sales_tool/server.py`). Arbeitsplan Stand 27.12.2026.

## Inhalt

1. [So arbeitet eine Sitzung](#so-arbeitet-eine-sitzung)
2. [Status quo](#status-quo)
3. [Offene Aufgaben](#offene-aufgaben)
4. [Restliche Roadmap](#restliche-roadmap)
5. [Arbeitspakete](#arbeitspakete)
6. [Was nur der Eigentümer liefern kann](#was-nur-der-eigentümer-liefern-kann)

## So arbeitet eine Sitzung

Ein Fenster ist eine Arbeitssitzung von etwa fünf Stunden Nutzungszeit mit Claude Code. Die Zahl je Paket ist eine Schätzung aus der Größe vergleichbarer Pakete (R1.3, R2.1, R3.3/R3.4, R4), keine Zusage.

1. Diese Datei lesen und das erste **startbereite** Arbeitspaket nehmen (Tabelle unten). Startbereit heißt: alle Arbeitspakete, von denen es abhängt, sind erledigt und nötige Entscheidungen getroffen.
2. Die genannten Skills laden, auf dem eigenen Branch arbeiten, die Abnahme erfüllen; vor dem Commit `qa-release-gate`.
3. In `docs/plan/open_intelligence.json` den Status des Arbeitspakets und der berührten R-/U-Pakete mit Nachweis (Version, Test) setzen, dann `python tools/plan_status.py --write`.
4. Reicht ein Fenster nicht: Status „teilweise“ und im Nachweis festhalten, was fertig ist und was die nächste Sitzung tut. Nichts gilt als fertig, was nicht in der Sitzung gelaufen ist.

**Jetzt startbereit:** AP30 Website-Kurzbericht zum Drucken im eigenen Auftritt; AP33 Restgestaltung vor dem Verkauf.

## Status quo

- R0 ist abgeschlossen; R1, R2 und R3 sind gemergt (zuletzt R3.3 GLEIF Level 2 und R3.4 Registerdokumente per Upload in PR #56). Offen bleiben dort vor allem die Messungen an der Referenzliste (R1.5, R1.6, R2.1, R2.2, R2.5). R3.2 ist seit 2.0.0-dev76 erledigt (PDF-Text aus eingebetteten Schriften, AP03).
- R4 (Organisationsgraph, Buying Center, Kontaktstrategie) ist mit PR #57 gemergt: 2.0.0-dev74, Schema 52. R4.1, R4.2 und R4.4–R4.7 sind erledigt; R4.3 (Graph-Ansicht) ist gebaut, wartet aber auf den UX-Test mit Pilotnutzern (E3).
- Seit 2.0.0-dev76 (AP03) erscheinen Mütter aus hochgeladenen Gesellschafterlisten als Hypothesen im Graphen; seit 2.0.0-dev89 sind die GLEIF-Spaltennamen an der echten Golden Copy vom 09.12.2026 geprüft (docs/bench/ap03-gleif-golden-copy.json). Der seltene Fehler in test_company_file_page ist seit 2.0.0-dev75 behoben (AP02, R5.4 erledigt).
- Seit 2.0.0-dev77 (AP04) liefert tools/research_benchmark.py measure aus Referenzliste und SignalDesk-Datenbank alle Kennzahlen mit Zähler, Nenner und Wilson-Bereich (Abstimm-/Testmenge fest getrennt, Bericht ohne Namen); Anleitung docs/REFERENZLISTE_ANLEITUNG.md. Gemessen werden kann erst mit der echten Liste (E3).
- Der Deutschland-Auszug mit Datenstand 11.12.2026 wurde unter Windows mit dev96 gezählt und vollständig importiert. 1.174.905 benannte OSM-Betriebseinträge, davon 519.743 mit Website und 56.034 mit erkannter Rechtsform im Namen. Zahlen je Bundesland und Leistungsmessung in docs/bench/d0-osm.json.
- Seit 2.0.0-dev78 (AP09) zeigt die Firmenakte zwei Prüfsiegel (Identität über Register, LEI oder Domain; Ansprechpartner nur aus dem CRM mit Fundstelle), je Firmenangabe Quelle, Datum, Prüfsumme und Fundstelle oder „ohne Beleg“, und prüft beim Öffnen Impressum und Website neu, wenn die letzte Prüfung älter als 30 Tage ist – über die Warteschlange, nur als Hinweis.
- Seit 2.0.0-dev79 (AP10) zeigt die Firmenakte je Firma und Person eine Kanal-Ampel (Brief grün, Telefon gelb mit Begründung, E-Mail rot ohne dokumentierte Einwilligung; jede Sperre macht jeden Weg rot), und der erste Briefentwurf je Empfänger enthält den Art.-14-Hinweis mit Quelle – Wortlaut vorläufig bis zur Rechtsprüfung (E8). Seit dev94 misst Import & Prüfung je Empfänger die erste manuell bestätigte Postaufgabe und den dafür dokumentierten Hinweis.
- Seit 2.0.0-dev90 (AP11) prüft SignalDesk lokale Daten auf Bedarfssignale – Website-Mängel, Ausschreibungen (TED), Neugründung/neue LEI und Konzernwechsel (GLEIF) – jeweils mit Beleg, Datum und Bezug zum Angebot; Relevanz und Belegqualität sind getrennt, die Stärke folgt dem schwächeren Wert. Ein Signal setzt nie die Kontakterlaubnis.
- Seit 2.0.0-dev91 (AP06) gleicht SignalDesk CRM, OpenStreetMap-Bestand und GLEIF-Katalog nach LEI, Registergericht + Nummer und Domain + Adresse ab, ohne etwas zusammenzuführen; Konflikte bleiben getrennt. Je Bundesland stehen bekannte Betriebe je Quelle; „bekannt x von etwa y“ erscheint nur mit einer geladenen Statistik mit Quelle, Lizenz und Stand. Der OSM-Bestand ist national eingelesen (AP05). Dev97: Der lokale Vergleich des nationalen OSM-Bestands mit GLEIF liefert 8.240 Prüfhinweise. Eine freigegebene Vergleichsstatistik steht aus.
- Seit 2.0.0-dev92 (AP07) prüft SignalDesk Impressen in der Breite: Warteschlange in der Datenbank für bis zu 500.000 Domains aus CRM, OSM-Bestand oder CSV, höchstens 2 Seiten je Domain, 10 s Abstand je Host, Tagesbudget je Organisation mit Fortsetzen am nächsten Tag und nach Neustart; Sperre vor und nach jedem Abruf; Personen nur als Kandidaten mit Löschfrist. Gemessen nur mit Attrappen (1.000 Domains); echte Leistung und Rollenpräzision misst AP08.
- Seit 2.0.0-dev93 (AP08) ist der Kernindikator „Zeit und Kosten je geprüftem Ansprechpartner“ messbar: Stichprobe der Impressum-Funde mit Präzision, Kennzahl mit Zähler und Nenner in der Oberfläche und im Leistungsbericht, Hochrechnung für 300.000 Domains (mit 5.000 Seiten am Tag 120 Tage statt der geplanten 4 Wochen). Der Breitenlauf braucht bei gleichem Ergebnis etwa ein Fünftel der CPU (R5.5). Gemessen nur an erfundenen Domains; echte Werte brauchen die Referenzliste (E3).
- Seit 2.0.0-dev99 (Recherchequalität) erkennt die Impressumsprüfung deutlich mehr Rollenschreibweisen (erfundene Entwicklungsmenge 29/55 → 54/55, keine Fehlfunde) und scheitert seltener am Abruf: nächste geprüfte Adresse bei nicht erreichbarer erster (z. B. IPv6), Name mit „www.“ bei fehlendem DNS-Eintrag, Verbindungs- oder Zertifikatsfehler, fehlende Zwischenzertifikate wie im Browser über AIA (volle Kettenprüfung), robots.txt genauer nach RFC 9309, weitere Impressumspfade. Die Wirkung auf echte Firmen misst die Wiedergabe der 100 Firmen beim Eigentümer (Rollen) bzw. ein neuer Live-Lauf (Abruf).
- Seit 2.0.0-dev100 (AP18) kann jede Organisation eigene Datenlizenzen mit ihrem eigenen Schlüssel anbinden: Abruf nur mit Schlüssel und nur bei geprüftem, freigegebenem Anbieter; gespeichert wird je Firma die ID beim Anbieter, Werte nur nach dem Speicherrecht der Registry. Noch ist kein Anbieter eingetragen (Freigabe E2). Der Adapter für die HVD-Schnittstelle des Registerportals ist vorbereitet und aus, solange kein amtlicher Endpunkt live ist.
- Seit 2.0.0-dev101 (AP22) hat jede Angriffsfläche aus R6.9 einen eigenen Negativtest; R6.9 ist erledigt. Geschlossen wurden vier Lücken: fremder Text in Markdown-Exporten, die verlorene Sperre beim Zusammenführen von Firmen sowie Ergebnis und Schalter des Quellen-Checks über Organisationen hinweg. Die unabhängige Nachprüfung (R6.10, E7) steht aus.
- Python 3.10 ist seit 2.0.0-dev75 gestrichen (E5, AP02): Mindestversion 3.11, CI-Matrix 3.11/3.13/3.14, Lockdateien neu aufgelöst. Die Installationsprüfung prüft Ed25519-Signatur und Prüfsumme vor dem Entpacken. Seit dev95 verwenden Testläufe ausschließlich Einmalschlüssel. Die Produktionssignatur aus dem Betreibertresor und die Gegenprüfung stehen aus.
- Seit 2.0.0-dev83 (AP14) liegen Ausgangsregeln mit Default-Deny (nftables, im Container auf Netzebene geprüft), eine Staging-Vorlage mit Docker und Rate-Limit je Client am Proxy (lokal gemessen) bereit. Der Nachweis im echten Staging bleibt beim Betrieb (E6).
- Sicherheitsprüfung vom 24.11.2026 (docs/SICHERHEITSPRUEFUNG_2026-11-24.md): F01–F04 im Code behoben, die unabhängige Nachprüfung (R6.10, E7) steht aus; F05–F12 sind teilweise umgesetzt, offen sind vor allem Netz-, Staging- und Betriebsnachweise.
- Die Nutzbarkeitspakete AP23–AP28 sind seit 2.0.0-dev106 erledigt. Grundlage war ein Rundgang durch alle 31 Ansichten mit 0, 40 und 300 erfundenen Firmen. Einen Test mit echten Nutzern ersetzt der Rundgang nicht (E3).
- Das Strategiepapier „Datenbasis und USP“ vom 26.11.2026 (Projektdatei, nicht im Repository) schlägt fünf Phasen D0–D4 vor: lokaler Bestand aus OpenStreetMap und GLEIF, Impressum-Abgleich in der Breite und vier USP-Funktionen, rund zwölf Wochen und 230–366 Entwicklungsstunden (Schätzung des Papiers). D0–D4 sind noch keine R-Pakete der Planquelle; sie stehen hier als Arbeitspakete AP04–AP11 und AP18.
- Der kritische Pfad R4 → R5 → R7 hängt an Eingaben des Eigentümers: Referenz- und Pilotliste (E3), Zielwerte (E4), Rechtsprüfung (E8). Ohne E3 ist keine Kennzahl messbar.
- Die Wettbewerbsanalyse vom 25.12.2026 (docs/quellen/WETTBEWERBSANALYSE_2026-12-25.md, dort auch als PDF; nicht im ausgelieferten Paket) führt zu den Paketen AP29–AP32. Wichtigster Befund: Nach dem EuGH-Urteil C-528/25 vom 19.11.2026 darf bei gewerblich handelnden natürlichen Personen keine Einwilligung in Werbeanrufe vermutet werden; seit dev110 rät die Kontaktampel dort vom Anruf ab (Empfehlung, keine Sperre). Bis zum Pilot (E3) nur noch AP30 bauen.

| Phase | Name | Pakete | Gate |
|---|---|---|---|
| **R0** | Baseline & Governance | 8 erledigt | Reproduzierbare Baseline (Unit, Browser, Python 3.10/3.13, CI-Matrix) mit Commit dokumentiert |
| **R1** | Quellen, Discovery & Identität | 1 teilweise · 5 erledigt · 1 blockiert | Source Registry sperrt ungeprüfte Quellen |
| **R2** | Extraktion & Kandidaten-Sichtung | 2 teilweise · 4 erledigt | Präzision und Recall der Rollen auf der Referenzliste gemessen |
| **R3** | Dokumente & Konzernbeziehungen | 5 erledigt | Dokumentgrenzen (Größe, Zeit, Seiten) erzwungen |
| **R4** | Organisationsgraph, Buying Center & Dossier | 6 erledigt · 1 blockiert | Null unbelegte bestätigte Kanten |
| **R5** | Lokaler Pilot (M21) | 1 offen · 3 erledigt · 2 blockiert | Referenzmessung an ≥ 100 Firmen gegen die Zielwerte |
| **R6** | Staging & Sicherheit | 3 teilweise · 7 erledigt · 2 blockiert | Unabhängige Security-Nachprüfung je Commit/Artefaktdigest bestanden |
| **R7** | Öffentlicher Start | 3 teilweise · 2 blockiert | Alle Gates erfüllt |

Alle 56 R-Pakete: 1 offen · 9 teilweise · 38 erledigt · 8 blockiert. UX-Programm: 10 erledigt. Arbeitspakete: 5 offen · 28 erledigt.

**Sicherheitsbefunde F01–F12** (Prüfbericht vom 24.11.2026, [`SICHERHEITSPRUEFUNG_2026-11-24.md`](SICHERHEITSPRUEFUNG_2026-11-24.md)):

| Befund | Offen | Pakete | Arbeitspaket |
|---|---|---|---|
| **F01** | unabhängige Regression (R6.10) | R0.6, R6.10 | – |
| **F02** | unabhängige Regression (R6.10) | R0.6, R6.10 | – |
| **F03** | kryptografische Zielbindung prüfen lassen (R6.10) | R0.6, R6.10 | – |
| **F04** | unabhängige Prüfung der Mandantenisolation (R6.10) | R0.6, R0.7, R6.10 | – |
| **F05** | Netzregeln als Deploy-Konfiguration mit Containertest seit 2.0.0-dev83 (AP14); offen: Test im echten Staging, IPv6 im Container, eigener Abrufprozess (R6.1) | R6.1 | AP14 |
| **F06** | Code-Teil erledigt seit 2.0.0-dev80 (AP12): Quarantäne nach Restore, Manifest-Prüfung; Manifest-Signatur Ed25519 seit dev68. Offen: unabhängige Nachprüfung (R6.10) | R6.2 | AP12 |
| **F07** | Release-Signatur seit 2.0.0-dev83 im Code und in der CI (AP14), bis zum Release-Schlüssel des Eigentümers nur Probesignatur (R6.3); Python 3.10 seit dev75 gestrichen (E5); Advisory-Prüfung in CI (R0.5) | R0.5, R6.3 | AP02, AP14 |
| **F08** | Rate-Limit je Client in den Proxy-Beispielen und lokale Probe seit 2.0.0-dev83 (AP14); offen: Messung im echten Staging hinter TLS-Proxy (R6.4, E6) | R6.4 | AP14 |
| **F09** | Code-Teil erledigt seit 2.0.0-dev80 (AP12): MFA-Pflicht für die Verwaltung mit Übergangsfrist (Standard 14 Tage); seit dev68 Passwortregel und verschlüsselte TOTP-Seeds. Offen: unabhängige Nachprüfung (R6.10) | R6.5 | AP12 |
| **F10** | Kontingente und Lasttest vorhanden (2.0.0-dev82); offen: Messung im Staging (R6.4) und Antwortzeiten bei vielen gleichzeitigen Anfragen in einem Prozess (Messumgebung: Median um 1 s bei 12 gleichzeitigen Nutzern) | R6.6 | AP13 |
| **F11** | Formeltests aller Exporte erledigt seit 2.0.0-dev80 (R6.7, docs/EXPORTE.md). Offen (organisatorisch): DATEV-Probeimport bei der Steuerberatung und Sichtprüfung in Excel/LibreOffice (R5.6) | R5.6, R6.7 | AP12 |
| **F12** | Übung auf echtem Staging-Server mit echtem zweiten Ort und Alarmdienst (E6); Ablage, Alarm und Restore auf leerem System seit 2.0.0-dev88 umgesetzt und mit erfundenen Daten geübt | R6.8 | AP15 |

## Offene Aufgaben

Alle R- und U-Pakete, die nicht erledigt sind, mit dem, was fehlt, und dem Arbeitspaket, das sie abarbeitet.

| ID | Paket | Status | Verantwortlich | Was fehlt | Arbeitspaket |
|---|---|---|---|---|---|
| **R1.5** | Firmenidentität: Rechtsträger, Marke, Domain | teilweise | Engineering | Company Match Precision ≥ 95 % auf der Referenzliste | AP04, AP06, AP19 |
| **R1.6** | Referenzliste und Recherche-Benchmark (≥ 100 Firmen) | blockiert | Eigentümer | Zähler/Nenner, Fehlklassifikationen und Stichprobenunsicherheit dokumentiert | AP04 |
| **R2.1** | Strukturierte Personendaten (JSON-LD, Microdata, Karten, Tabellen) | teilweise | Engineering | Referenz-Fälle (R1.6, E3); person_jsonld-Prototyp liegt nicht vor – eigene Implementierung | AP19 |
| **R2.2** | Rollen normalisieren, Arbeitgeber belegen | teilweise | Engineering | Präzision ≥ 95 %/Recall ≥ 70 % auf der Referenzliste (R1.6) – auf erfundenen Seiten gemessen, siehe docs/bench/r2-persons.json | AP04, AP08 |
| **R4.3** | Graph-Ansicht in der Firmenakte | blockiert | Engineering | UX-Test mit Pilotaufgabe – braucht Pilotnutzer (E3) | AP19 |
| **R5.1** | Referenzmessung an 100 Firmen | blockiert | Eigentümer | Alle Kennzahlen mit Zähler/Nenner | AP04, AP19 |
| **R5.2** | Pilot mit echten Aufgaben | blockiert | Eigentümer | ≥ 80 % der Pilotaufgaben ohne Hilfe, keine Datenverluste | AP19 |
| **R5.3** | Fehlerbehebung aus Messung und Pilot | offen | Engineering | Jede Korrektur mit Test, der vorher rot war | AP19 |
| **R6.1** | Egress Default-Deny und Fetch-Gateway (F05) | teilweise | Betrieb | Test auf dem echten Staging-Server (E6), kein eigener Abrufprozess (Fetch-Gateway als Prozess), DNS-Rebinding für CalDAV/IMAP nur über die Netzregeln abgedeckt Abschluss-Sheet 17.12.2026: Fetch-Gateway als eigener Prozess wird zusammen mit dem Staging-Server gebaut (E6) | AP14 |
| **R6.3** | Release-Signatur und Python-Support (F07) | teilweise | Engineering | unabhängig bestätigter öffentlicher Schlüssel, Signatur aus dem Betreibertresor und Prüfung auf einem zweiten Rechner 2.0.0-dev103: Schritt-für-Schritt-Anleitung für Schlüssel, Tresor, Kontrolle auf einem zweiten Rechner und Prüfung mit OpenSSL in docs/RELEASE_SCHLUESSEL.md (Abschluss-Sheet 17.12.2026) | AP02, AP14 |
| **R6.4** | Staging hinter TLS-Proxy (F08) | teilweise | Betrieb | Lastprobe im echten Staging hinter echtem TLS-Proxy (E6) | AP14 |
| **R6.10** | Unabhängige Security-Nachprüfung | blockiert | Extern | Keine offenen hohen/kritischen Befunde | – |
| **R6.12** | Geschlossene Beta | blockiert | Eigentümer | Freigabe dokumentiert | – |
| **R7.1** | Support, Incident- und Rollbackplan | teilweise | Betrieb | Übung mit echten Rollen, echtem Alarmdienst und signiertem Paket der Vorversion auf Staging (E6) | AP15 |
| **R7.2** | Tarif, Onboarding, Betreiberworkflow | blockiert | Eigentümer | Entscheidung dokumentiert und umgesetzt | AP30, AP32, AP33 |
| **R7.3** | Rechtliche Freigabe | teilweise | Recht | schriftliche Freigabe, Quellen- und Exportrechte, Prüfung des AVV-Entwurfs | AP29 |
| **R7.4** | Beobachtbarkeit | teilweise | Betrieb | echter Alarmdienst, Kapazitätsmessung auf Staging (E6) | AP15 |
| **R7.5** | Öffentlicher Start | blockiert | Eigentümer | Alle Gates erfüllt | – |

## Restliche Roadmap

Kritischer Pfad R4 → R5 → R7; R6 parallel und vor R7 abgeschlossen. Kein öffentlicher Start vor bestandener unabhängiger Nachprüfung (R6.10).

| Phase | Name | Noch offen | Startbereit |
|---|---|---|---|
| **R1** | Quellen, Discovery & Identität | R1.5, R1.6 | R1.5 |
| **R2** | Extraktion & Kandidaten-Sichtung | R2.1, R2.2 | R2.1 |
| **R4** | Organisationsgraph, Buying Center & Dossier | R4.3 | – |
| **R5** | Lokaler Pilot (M21) | R5.1, R5.2, R5.3 | – |
| **R6** | Staging & Sicherheit | R6.1, R6.3, R6.4, R6.10, R6.12 | R6.1, R6.4 |
| **R7** | Öffentlicher Start | R7.1, R7.2, R7.3, R7.4, R7.5 | R7.1, R7.3 |

**Datenbasis und USP (D0–D4).** Quelle: Strategiepapier „Mehr Firmen, belegte Ansprechpartner, ein echtes Alleinstellungsmerkmal“ vom 26.11.2026 (Projektdateien, Ordner datenbasis). Nicht um die größte Firmenzahl konkurrieren, sondern um die meisten belegten und rechtssicher ansprechbaren Firmen: lokaler Grundbestand aus OpenStreetMap und GLEIF, gedrosselter Impressum-Abgleich mit Fundstelle, vier USP-Funktionen. Laufende Datenkosten 0 €; einmalig Rechtsprüfung (E8).

| Phase | Name | Wochen | Inhalt | Gate | Arbeitspakete |
|---|---|---|---|---|---|
| **D0** | Messbar machen | W1 | Referenzliste (E3, ≥ 100 Firmen) füllen; OSM-Auszug Deutschland zählen; Rechtsprüfung E8 beauftragen; Bedingungen optionaler Lizenzanbieter anfragen | Referenzliste da, Ausgangswerte gemessen | AP04, AP05 |
| **D1** | Offener Bestand | W2–3 | OSM ganz Deutschland einlesen (Leistungstest 4,6 GB); GLEIF DE als Bestand; Abgleich über LEI, Register, Domain; Zähler je Quelle und Region | Company Match Precision ≥ 95 % | AP05, AP06 |
| **D2** | Impressum in der Breite | W4–7 | Warteschlange mit Drosselung je Host; Rechtsform, Register, Geschäftsführung mit Beleg; Kandidaten mit Löschfrist | Rollenpräzision ≥ 95 %, Recall ≥ 70 % | AP07, AP08 |
| **D3** | USP-Funktionen | W6–10 | Belegte Firmenakte mit Prüfsiegel, Kanal-Ampel und Art.-14-Hinweis, Abdeckungsanzeige, Frische beim Öffnen, Bedarfssignale | Pilot: ≥ 80 % der Aufgaben ohne Hilfe | AP06, AP09, AP10, AP11 |
| **D4** | Anschlüsse | W9–12 | Adapter für die HVD-Schnittstelle des Registerportals (sobald live), eigene Lizenz je Organisation, Versuch mit Common Crawl | Freigabe E2 je neuer Quelle | AP18 |

## Arbeitspakete

Reihenfolge = empfohlene Reihenfolge. Pakete ohne gegenseitige Abhängigkeit können auch parallel in getrennten Sitzungen laufen.

| AP | Titel | Status | Fenster | Bezug | Hängt ab von | Startbereit |
|---|---|---|---|---|---|---|
| **AP01** | R4 zusammenführen und Plan nachziehen | erledigt | 1 | R4.1, R4.2, R4.4, R4.5, R4.6, R4.7 | – | – |
| **AP02** | Stabile Basis: Regression, Python 3.10 streichen, neue Baseline | erledigt | 1 | R5.4, R6.3, F07 | AP01, E5 | – |
| **AP03** | Dokumente vervollständigen: PDF-Text und Mütter aus Registerdokumenten | erledigt | 1 | R3.2, R3.4, R4.2 | AP01 | – |
| **AP04** | D0 Messbar machen: Referenzliste einlesen und auswerten | erledigt | 1 | D0, R1.6, R1.5, R2.2, R5.1 | – | – |
| **AP05** | D0/D1 OpenStreetMap-Bestand Deutschland zählen und lokal einlesen | erledigt | 1 | D0, D1 | – | – |
| **AP06** | D1 Abgleich der Quellen und ehrliche Abdeckungsanzeige | erledigt | 1 | D1, D3, R1.5, U8 | AP05 | – |
| **AP07** | D2 Impressum in der Breite: Warteschlange mit Drosselung | erledigt | 2 | D2, R1.4, R6.6 | AP06 | – |
| **AP08** | D2 Stichprobe, Leistung und Kosten je geprüftem Kontakt | erledigt | 1 | D2, R5.5, R2.2 | AP07, AP04 | – |
| **AP09** | D3 Belegte Firmenakte: Prüfsiegel, Quelle je Feld, Frische beim Öffnen | erledigt | 1 | D3, U7, R4.5 | AP01 | – |
| **AP10** | D3 Kanal-Ampel und Datenschutzhinweis nach Art. 14 | erledigt | 1 | D3, U6, R4.4 | AP01 | – |
| **AP11** | D3 Bedarfssignale aus eigener Prüfung | erledigt | 1 | D3, U6, R4.4 | AP03 | – |
| **AP12** | Sicherheit I: Restore-Quarantäne, MFA-Pflicht, Exportformeln | erledigt | 1 | R6.2, R6.5, R6.7, F06, F09, F11 | – | – |
| **AP13** | Sicherheit II: Kontingente, Angriffsflächen, Skill saas-operations | erledigt | 1 | R6.6, R6.9, R6.11, F10 | – | – |
| **AP14** | Lieferkette und Staging-Bausteine | erledigt | 1 | R6.3, R6.1, R6.4, F05, F07, F08 | AP02 | – |
| **AP15** | Betrieb: Recovery, Alarm, Incident- und Rollbackplan | erledigt | 1 | R6.8, R7.1, R7.4, F12 | AP14 | – |
| **AP16** | UX I: Designsystem bereinigen, Zustände, Barrierefreiheit | erledigt | 1 | U2, U3, U9 | AP01 | – |
| **AP17** | UX II: Contact Explorer, Company Compare, Ansichten je Nutzer | erledigt | 1 | U4, U5, U10 | AP16 | – |
| **AP18** | D4 Anschlüsse: eigene Lizenz, HVD-Adapter, Common Crawl | erledigt | 1 | D4, R1.1 | AP06, E2 | – |
| **AP19** | R5 Pilot: Referenzmessung, UX-Test und Fehlerbehebung | offen | 2 | R5.1, R5.2, R5.3, R1.5, R2.1, R2.5, R4.3 | AP04, AP08, E3, E4 | – |
| **AP20** | UX III: Application Shell und Zustände vervollständigen | erledigt | 2 | U3, U9 | AP16 | – |
| **AP21** | UX IV: übrige UX-Standards abgleichen (Suche als Filter, vier Dimensionen, Angaben je Feld) | erledigt | 2 | U6, U7, U8 | AP17 | – |
| **AP22** | Sicherheit III: restliche Angriffsflächen (Markdown-XSS, Personen-Merges, Modelle, Caches) | erledigt | 1 | R6.9 | AP13 | – |
| **AP23** | Nutzbarkeit I: Die Arbeit steht vorn | erledigt | 1 | U3, U8 | – | – |
| **AP24** | Nutzbarkeit II: Lange Listen in Schritten | erledigt | 1 | U3, U9 | – | – |
| **AP25** | Nutzbarkeit III: Darstellungsfehler finden und dauerhaft prüfen | erledigt | 1 | U2, U9 | – | – |
| **AP26** | Nutzbarkeit IV: Sprache, Mehrzahl und Knöpfe ohne Wirkung | erledigt | 1 | U8, U10 | – | – |
| **AP27** | Nutzbarkeit V: Ältere Ansichten auf den Baukasten | erledigt | 2 | U2, U3 | AP25 | – |
| **AP28** | Nutzbarkeit VI: Recherche ohne doppelte Listen, kürzerer Weg zum Gespräch | erledigt | 2 | U3, U8 | AP27 | – |
| **AP29** | Telefonempfehlung nach EuGH C-528/25: natürliche Personen und Gesellschaften unterscheiden | erledigt | 2 | R7.3 | AP10, E8 | – |
| **AP30** | Website-Kurzbericht zum Drucken im eigenen Auftritt | offen | 2 | R7.2 | AP28 | ja |
| **AP31** | Tägliche Anlassliste aus dem eigenen Bestand | offen | 3 | D3 | AP11, AP19 | – |
| **AP32** | Produktseite mit Beispielakte | offen | 1 | R7.2 | AP30, E1 | – |
| **AP33** | Restgestaltung vor dem Verkauf | offen | 3 | U2, R7.2 | AP29 | ja |

### AP01 – R4 zusammenführen und Plan nachziehen

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R4.1, R4.2, R4.4, R4.5, R4.6, R4.7 · **Hängt ab von:** – · **Skills:** qa-release-gate, organization-graph

**Ziel.** Der Organisationsgraph aus PR #57 ist auf main, die Planquelle zeigt R4 mit Nachweis.

**Aufgaben**

- PR #57 mit main abgleichen (Planquelle und erzeugte Dokumente mit plan_status --write neu erzeugen), CI auf allen Plattformen grün
- Nach Freigabe durch den Eigentümer mergen
- Planquelle: R4.1, R4.2, R4.6, R4.7 mit Nachweis 2.0.0-dev74; R4.3, R4.4, R4.5 je nach Abnahme teilweise oder erledigt; Skill organization-graph als vorhanden
- Lage in diesem Arbeitsplan aktualisieren

**Abnahme**

- main steht auf 2.0.0-dev74 mit Schema 52
- python tools/plan_status.py --check grün
- Unit- und Browser-Tests nach dem Merge grün

**Stand:** 2.0.0-dev74: PR #57 am 01.12.2026 in main gemergt (Schema 52); R4.1, R4.2, R4.4–R4.7 erledigt mit Nachweis, R4.3 blockiert bis UX-Test (E3, AP19); Skill organization-graph vorhanden; Planquelle und erzeugte Dokumente mit plan_status --write nachgezogen

### AP02 – Stabile Basis: Regression, Python 3.10 streichen, neue Baseline

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R5.4, R6.3, F07 · **Hängt ab von:** AP01, E5 · **Skills:** qa-release-gate, dependency-security

**Ziel.** Nach den R4-Migrationen ist der Kern regressionsgeprüft, die Testsuite stabil und Python 3.10 gestrichen.

**Aufgaben**

- Seltenen Fehler in tests/e2e test_company_file_page reproduzieren (Wiederholungslauf) und die Ursache beheben, nicht den Test lockern
- Abnahmefälle T01–T15 (Export, Angebot, Rechnung, Restore) nach Schema 52 laufen lassen
- Python 3.10 streichen (E5): MIN_PYTHON 3.11 in sales_tool/python_support.py, CI-Matrix, Lockdateien mit tools/make_lock.py, README und EINSCHRAENKUNGEN
- Neue Baseline mit tools/baseline.py als docs/BASELINE_<version>.md

**Abnahme**

- 20 Wiederholungen von test_company_file_page ohne Fehler
- T01–T15 grün nach der letzten Migration (R5.4 erledigt)
- CI-Matrix 3.11–3.14, Installation unter 3.10 mit klarer Meldung abgewiesen
- Baseline-Bericht ohne übersprungene Browser-Tests

**Stand:** 2.0.0-dev75: Ursache des seltenen Fehlers in test_company_file_page in nav.js behoben (verschlucktes Verlaufsereignis nach „← Firmen“), neuer Browser-Test vorher rot/jetzt grün, 30 Wiederholungen ohne Fehler; T01–T15 nach Schema 52 grün (R5.4 erledigt); Python 3.10 gestrichen (MIN_PYTHON 3.11, CI-Matrix 3.11/3.13/3.14, Lockdateien neu, unter 3.10 klare Meldung); zweiter seltener Fehler (test_sdq021_two_factor_browser, net::ERR_ABORTED nach Abmeldung) im Test behoben, 40 Wiederholungen grün; Baseline docs/BASELINE_2.0.0-dev75.md: Unit 1223 unter 3.13 und 3.11, Browser 67, nichts nicht bestanden, kein Browser-Test übersprungen. CI-Lauf auf Windows steht mit dem PR aus

### AP03 – Dokumente vervollständigen: PDF-Text und Mütter aus Registerdokumenten

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R3.2, R3.4, R4.2 · **Hängt ab von:** AP01 · **Skills:** document-intelligence, dependency-security, organization-graph

**Ziel.** Registerdokumente liefern auch bei eingebetteten Schriften Text mit Seitenbeleg, und gemeldete Mütter aus Uploads erscheinen als Hypothesen im Graphen.

**Aufgaben**

- PDF-Text mit eingebetteten Schriften, ToUnicode und Hex-Kodierung im isolierten Parser-Prozess (z. B. pypdf, nur nach Prüfung von Lizenz, Advisories und Hashes)
- Tabellen (pdfplumber) nur einbauen, wenn eine Messung auf Testdokumenten Nutzen zeigt; sonst als bewusst offen dokumentieren
- Gesellschafterliste bzw. Registerauszug: Gesellschafter mit Firma und Registernummer als Mutter-Hypothese über den Graphen, mit Seitenbeleg, nie automatisch bestätigt
- GLEIF-Level-2-Spaltennamen an einer echten Relationship-Datei (Golden Copy, CC0) prüfen und tools/make_gleif_sample.py angleichen; Dateistand dokumentieren

**Abnahme**

- Testdokumente mit eingebetteten Schriften ergeben korrekte Seitenbelege
- Angriffsbeispiele (XXE, Bombe, Pfad) weiter abgewiesen
- Mutter aus Upload erscheint als Hypothese mit Seite; gesperrte Firma ohne Upload
- Spaltenabgleich mit Datum der geprüften Datei im Nachweis von R3.3
- R3.2 erledigt

**Stand:** 2.0.0-dev76: PDF-Text aus eingebetteten Schriften (ToUnicode, Hex, Type0) im isolierten Parser mit eigenem Code, ohne neue Abhängigkeit; Messung 0/32 → 32/32 Werte mit Seite an Chromium- und LibreOffice-PDFs; Tabellen (pdfplumber) gemessen, kein Zusatznutzen (2/4 gegenüber 4/4), bewusst nicht eingebaut; Mutter-Hypothese aus Gesellschafterliste mit Seite, nie bestätigt, gesperrte Firma ohne Auswertung, keine Personen; Angriffsbeispiele (XXE, Bomben, Pfad, neu: ToUnicode-Bombe, riesige CMap) abgewiesen; R3.2 erledigt. 2.0.0-dev89: GLEIF-Spaltenabgleich an der echten Golden Copy vom 2026-12-09 (LEI2, RR, REPEX): Fehler in den REPEX-Spaltennamen gefunden und behoben (Schreibweise mit Punkt), make_gleif_sample.py angeglichen, echter Import für Deutschland gelaufen; Dateistand, Prüfsummen und Zahlen in docs/bench/ap03-gleif-golden-copy.json und im Nachweis von R3.3

### AP04 – D0 Messbar machen: Referenzliste einlesen und auswerten

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D0, R1.6, R1.5, R2.2, R5.1 · **Hängt ab von:** – · **Skills:** research-benchmark, contact-entity-evidence

**Ziel.** Sobald die Referenzliste da ist, liefert ein Befehl alle Kennzahlen mit Zähler, Nenner und Vertrauensbereich.

**Aufgaben**

- tools/research_benchmark.py liest die ausgefüllte Vorlage (XLSX oder CSV) von einem Pfad außerhalb des Repositorys
- Feste Trennung in Abstimm- und Testmenge (fester Seed), Schichtung nach Handwerk, Dienstleistung, Industrie und Größe
- Company Match Precision, Rollenpräzision, Recall und Evidenzabdeckung mit Wilson-Intervall; Fehlklassifikationen als Liste nur lokal
- Bericht für das Repository enthält nur Zahlen, keine Namen; Probelauf mit erfundener Liste als Test
- Kurze Anleitung für den Eigentümer, wie die Liste zu füllen ist

**Abnahme**

- Lauf mit erfundener Liste reproduzierbar (gleicher Seed, gleiche Zahlen)
- Kein Personenname im erzeugten Repository-Bericht (Test)
- Anleitung verlinkt aus docs/RECHERCHE_BENCHMARK.md

**Stand:** 2.0.0-dev77: tools/research_benchmark.py measure liest die Vorlage (XLSX ohne Zusatzpaket über zipfile+xml mit den Schutzregeln des Dokumentlesers, CSV, JSON), lehnt echte Listen im Repository ab, trennt fest und geschichtet (Bereich × Größe, Seed 2026) in Abstimm- und Testmenge und rechnet Company Match Precision, Rollenpräzision, Rollen-Recall und Evidenzabdeckung mit Zähler, Nenner und Wilson-Bereich aus einer SignalDesk-Datenbank (Leads, Personen-Kandidaten, Impressum, Belege); Fehlklassifikationen mit Namen nur in --lokal außerhalb des Repositorys, Bericht nur mit Zahlen; Anleitung docs/REFERENZLISTE_ANLEITUNG.md, verlinkt aus docs/RECHERCHE_BENCHMARK.md; tests/test_ap04_reference_measurement.py (8 Tests, vorher rot) mit erfundener Liste: gleicher Seed, gleiche Zahlen; kein Name im Bericht. Offen außerhalb von AP04: Endmessung nach unabhängiger Prüfung der privaten 100er-Liste (E3, R1.6, R5.1).

### AP05 – D0/D1 OpenStreetMap-Bestand Deutschland zählen und lokal einlesen

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D0, D1 · **Hängt ab von:** – · **Skills:** research-source-policy, research-benchmark

**Ziel.** Die wichtigste fehlende Zahl des Strategiepapiers ist gemessen, und ganz Deutschland lässt sich offline durchsuchen.

**Aufgaben**

- Zählwerkzeug über einen .osm.pbf-Auszug: Betriebe mit Name, mit Website, mit Rechtsform im Namen, je Bundesland
- Einlesen des Deutschland-Auszugs (rund 4,6 GB) im Streaming mit Speichergrenze, Fortschritt, Abbruch und Fortsetzen
- Leistungsprofil (Dauer, Spitzen-RAM, DB-Größe) dokumentieren; Zahlen als docs/bench/d0-osm.json ohne Personendaten
- Synthetischer PBF-Test immer; Lauf auf dem echten Auszug nur, wenn die Sitzung ihn laden darf, sonst Anleitung für den Eigentümer

**Abnahme**

- Test mit synthetischem Auszug grün
- Einlesen bricht bei Speichergrenze sauber ab und setzt fort
- Zahl je Bundesland dokumentiert oder als „nicht gemessen“ gekennzeichnet

**Stand:** 2.0.0-dev81: Zählwerkzeug sales_tool/research/osm_local.py::count_pbf (python -m sales_tool.research.osm_local zaehlen): Betriebe, mit Website, mit Rechtsform im Namen (lead_finder.legal_form_of), je Bundesland über PLZ → Kreisschlüssel des Ortsverzeichnisses (gemeinden.land_of_postcode), sonst nächste Ortsmitte in 10 km (Näherung), sonst „unbekannt“, addr:country ≠ DE als „Ausland“; nur Zahlen. Einlesen blockweise mit Speichergrenze (rss_mb, --max-mb), Abbruch und Fortsetzen ab dem letzten gespeicherten Block (osm_imports.resume_offset, auch in der Lagephase); erster Umrisspunkt in osm_places.first_node statt im Arbeitsspeicher, PLZ-Schätzung in Breitenstreifen; Schema 52 → 53 mit Migrationstest. Synthetischer PBF-Schreiber tools/osm_d0.py; Leistungsprofil am erfundenen Auszug (1 Mio. Betriebe, 31 MB) in docs/bench/d0-osm.json: Zählen 41 s/44 MB, Einlesen 66 s/90 MB Spitzen-RAM, DB 194 MB; Speichergrenze bricht ab und setzt gleichwertig fort. 2.0.0-dev96, nationaler Geofabrik-Auszug mit OSM-Stand 11.12.2026 um 21:21 UTC und abgeglichener MD5-Prüfsumme. 1.174.905 benannte OSM-Betriebseinträge, davon 519.743 mit Website und 56.034 mit erkannter Rechtsform im Namen. Zählung 1.339 Sekunden bei 63 MiB Spitzen-RAM. Import 2.163 Sekunden bei 140,5 MiB, Datenbank 309,1 MB. Zählung und SQLite-Bestand stimmen bei Gesamtzahl und Einträgen mit Website überein. Die getrennte Fortsetzprobe hält an der 1-MiB-Grenze an und verwendet beim Neustart dieselbe Importkennung. Zahlen aller 16 Länder, Ausland, unbekannt, Herkunft und Kontrollen in docs/bench/d0-osm.json. Tests: tests/test_ap05_osm_germany.py.

### AP06 – D1 Abgleich der Quellen und ehrliche Abdeckungsanzeige

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D1, D3, R1.5, U8 · **Hängt ab von:** AP05 · **Skills:** research-source-policy, research-benchmark

**Ziel.** OSM, GLEIF-Katalog und CRM werden belegt zusammengeführt, und je Region steht offen, wie viel bekannt ist.

**Aufgaben**

- Abgleich über LEI, Registergericht+Nummer und Domain+Adresse mit den Identitätsstufen aus research/identity.py; Konflikte bleiben getrennt
- Zähler je Quelle und Region in Einstellungen → Datenquellen
- Abdeckungsanzeige „bekannt x von etwa y Betrieben laut Statistik“ mit Regionalzahlen des Unternehmensregisters (Datei mit Quelle, Lizenz und Stand; Freigabe E2)
- Fehlende Branchen sichtbar; Suche und Startseite zeigen den lokalen Bestand statt einer leeren Liste

**Abnahme**

- Regressionstests für Konfliktfälle (gleiche Domain, anderer Rechtsträger; gleiche Nummer, anderes Gericht)
- Anzeige nennt Quelle und Stand der Statistik
- Browser-Test 1280/390 px

**Stand:** 2.0.0-dev91: sales_tool/bestand.py – Abgleich CRM, OpenStreetMap-Bestand und GLEIF-Katalog als Hintergrundauftrag „bestand_abgleich“ nach den Identitätsstufen LEI, Registergericht + Nummer, Domain + Adresse (research/identity.py); Name + Anschrift nur „zu prüfen“; Konflikte (gleiche Domain, anderer Rechtsträger; gleiche Nummer, anderes Gericht) bleiben getrennt; nichts wird zusammengeführt, angelegt oder abgerufen; jede Verknüpfung mit Stufe, Grund und Werten beider Seiten. Zähler je Quelle und Bundesland (Einstellungen → Datenquellen → Abdeckung und Abgleich), eindeutig Bekannte über „gleich“-Verknüpfungen, fehlende Branchen je Land; Abdeckung „bekannt x von etwa y Betrieben laut Statistik“ nur mit selbst geladener Statistikdatei mit Quelle, Lizenz und Stand, sonst „nicht berechenbar“; Startseite und leere Firmenliste zeigen den lokalen Bestand, eine Suche ohne Treffer Treffer aus OSM/GLEIF (ohne gesperrte). Schema 53 → 54. Tests: tests/test_ap06_bestand.py::CompareTests::test_same_domain_other_legal_entity_is_conflict, tests/test_ap06_bestand.py::CompareTests::test_same_number_other_court_is_conflict, tests/test_ap06_bestand.py::RunTests::test_statistics_need_source_license_and_date, tests/e2e/test_ap06_bestand_browser.py (1280/390 px). Messung an erfundenen Daten: tools/bench_bestand.py, docs/bench/ap06-abgleich.json. Dev97: 1.174.905 OSM-Betriebseinträge mit 244.705 aktiven deutschen GLEIF-Einträgen lokal verglichen, CRM im Testbestand leer. 8.240 zu prüfende Verknüpfungen, keine automatisch bestätigte Zuordnung. Ein abgebrochener Lauf nach 1.000 GLEIF-Datensätzen erhält den letzten vollständigen Stand, ein neuer Lauf liefert erneut 8.240 Vorschläge. Tests decken Abbruch, Überlappung, Schreibfehler und vorhandene Teilstände älterer Versionen ab. Nachweis in docs/bench/ap06-deutschland.json. Eine fachlich passende amtliche Vergleichsstatistik mit Freigabe E2 steht aus.

### AP07 – D2 Impressum in der Breite: Warteschlange mit Drosselung

**Status:** erledigt · **Fenster:** 2 · **Bezug:** D2, R1.4, R6.6 · **Hängt ab von:** AP06 · **Skills:** research-source-policy, contact-entity-evidence, privacy-and-contact-guardrails

**Ziel.** Für jede Firma mit Website werden Rechtsform, Registernummer und Geschäftsführung mit Fundstelle gezogen, gedrosselt und fortsetzbar.

**Aufgaben**

- sales_tool/imprint_batch.py von 100 Domains auf große Bestände erweitern: Warteschlange in der Datenbank, Drosselung je Host, 1–2 Seiten je Domain, robots.txt, Tagesbudget je Organisation
- Fortsetzen nach Neustart; Fehler als Teilergebnis
- Werte als Feldbelege, Personen nur als Kandidaten mit Löschfrist; Sperre vor und nach jedem Abruf

**Abnahme**

- Attrappen-Test mit 1.000 Domains: Budget, Drosselung und Fortsetzen
- Gesperrte Firma wird nie abgerufen (Test)
- Kein Kandidat gelangt ohne Freigabe ins CRM (Test)

**Stand:** 2.0.0-dev92: sales_tool/imprint_batch.py – Breitenlauf (Art „breite“) für bis zu 500.000 Domains aus CRM und OSM-Bestand (bestand_domains, ohne Plattform-Domains, geprüfte der letzten 180 Tage übersprungen) oder CSV; Warteschlange in batch_items mit Indizes, Anzeige seitenweise; höchstens 2 Seiten je Domain (Budget quick), robots.txt über den bestehenden Abruf, mindestens 10 s je Host (HostGate); Tagesbudget je Organisation (research/budget.py) – erschöpft → „wartet auf das Tagesbudget“, Fortsetzen über scheduler_tick/resume_waiting und nach Neustart (resume_after_restart); Fehler als Teilergebnis. Sperre beim Einreihen, vor und nach jedem Abruf; Personen nur als Kandidaten mit Beleg v2 (imprint._person_refs, candidates.store_all) bzw. an Domains ohne CRM-Firma mit Löschfrist (persons_until, purge_persons, purge_locked_persons). Behoben: parallele Abrufe liefen ohne Mandant und zählten nicht im Tagesbudget der Organisation. Schema 54 → 55. Tests: tests/test_ap07_impressum_breite.py::WideRunTests::test_thousand_domains_two_pages_and_host_throttle, tests/test_ap07_impressum_breite.py::WideRunTests::test_daily_budget_pauses_and_continues_next_day, tests/test_ap07_impressum_breite.py::WideRunTests::test_resume_after_restart, tests/test_ap07_impressum_breite.py::LockAndCandidateTests::test_locked_firms_are_never_fetched, tests/test_ap07_impressum_breite.py::LockAndCandidateTests::test_no_candidate_reaches_crm_without_review, tests/e2e/test_ap07_impressum_breite_browser.py (1280/390 px). Offen: Messung an echten Domains und Rollenpräzision/Recall (AP08, E3), Rechtsprüfung (E8)

### AP08 – D2 Stichprobe, Leistung und Kosten je geprüftem Kontakt

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D2, R5.5, R2.2 · **Hängt ab von:** AP07, AP04 · **Skills:** research-benchmark

**Ziel.** Der Kernindikator „Zeit und Kosten je geprüftem Ansprechpartner“ ist messbar und im Leistungsbericht sichtbar.

**Aufgaben**

- Stichprobenansicht: n zufällige Funde zur Prüfung durch den Eigentümer, Ergebnis fließt in den Benchmark
- Leistungsbericht: p50/p95 Zeit, Abrufe, Bytes, CPU/RAM je geprüftem Kontakt
- Hochrechnung für 300.000 Domains gegen die Annahmen des Strategiepapiers

**Abnahme**

- Kennzahl im Leistungsbericht mit Zähler und Nenner
- R5.5 mit Nachweis „Baseline → Verbesserung“

**Stand:** 2.0.0-dev93: sales_tool/impressum_stichprobe.py – Stichprobe (20/50/100) aus den Funden des Breitenlaufs, Personen mit Funktion oder Firmenwerte, Urteil richtig/falsch/unklar mit Prüfzeit, Präzision mit Wilson-Bereich; gesperrte Firmen nie gezogen, nur Verweise und Urteile gespeichert (Frist und Sperre erreichen die Stichprobe); fließt in tools/research_benchmark.py (stichprobe, measure). Kennzahl „Kosten je geprüftem Kontakt“ (kennzahl) mit Zähler (Domains, Abrufe, Bytes, Laufzeit, CPU aus batch_items) und Nenner (übernommene Kandidaten über candidate_run_id/contacts_confirmed, in der Stichprobe bestätigte Personen), p50/p95 je Domain, Spitzen-RAM; in Finden → Import und im Leistungsbericht (tools/perf_report.py, Abschnitt kontaktkosten). Hochrechnung 300.000 Domains gegen die Planannahme D2 (4 Wochen): 120 Tage mit 5.000 Seiten/Tag, nötig wären etwa 21.400 (tools/bench_kontaktkosten.py). Schema 55 → 56. Tests: tests/test_ap08_stichprobe_kosten.py::KennzahlTests::test_cost_per_checked_contact_has_numerator_and_denominator, tests/test_ap08_stichprobe_kosten.py::SampleTests::test_sample_draws_findings_but_never_locked_firms_and_stores_no_names, tests/test_ap08_stichprobe_kosten.py::ImprovementTests::test_baseline_and_improvement_documented, tests/e2e/test_ap08_stichprobe_browser.py (1280/390 px). Offen: Messung an echten Domains mit echter Prüferzeit und Recall gegen die Referenzliste (E3)

### AP09 – D3 Belegte Firmenakte: Prüfsiegel, Quelle je Feld, Frische beim Öffnen

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D3, U7, R4.5 · **Hängt ab von:** AP01 · **Skills:** contact-entity-evidence, research-source-policy

**Ziel.** Jede Angabe in der Firmenakte führt mit einem Klick zur Fundstelle, ein Siegel zeigt belegte Identität und Ansprechpartner, und veraltete Daten fallen beim Öffnen auf.

**Aufgaben**

- Prüfsiegel je Firma: Identität belegt (Register, LEI oder Domain) und Ansprechpartner belegt
- Je Feld Quelle, Datum, Prüfsumme und Fundstelle (U7)
- Beim Öffnen Impressum und Website im Budget neu prüfen; Umfirmierung, Geschäftsführerwechsel und tote Website als Hinweis; Datenalter sichtbar

**Abnahme**

- Siegel nur bei vollständigem Beleg (Test)
- Neuabruf respektiert Sperre, robots.txt und Budget (Test)
- Browser-Test 1280/390 px

**Stand:** 2.0.0-dev78: sales_tool/akte_belege.py – Prüfsiegel „Identität belegt“ nur über Register (Gericht und Nummer), LEI (Prüfziffer ISO 17442) oder Domain (Impressum dieser Domain nennt die Firma), jeweils mit bestätigtem Feldbeleg, Quelle und wörtlichem Auszug, der den Wert enthält, und Wert gleich Firmenprofil; „Ansprechpartner belegt“ nur über CRM-Kontakte mit Fundstelle (Beleg v2 oder Quelle mit Auszug), Kandidaten zählen nie; die Akte nennt, was fehlt, und „belegt heißt nicht erlaubt“. Je Firmenangabe (U7) Quelle, Fundstelle (URL bzw. Dokument und Seite), Abruf- und Prüfdatum, Verfahren und Prüfsumme (Impressum: Abrufbytes, neu in imprint.research_domain als raw_sha256; Registerdokument: Dateibytes) mit einem Klick, sonst sichtbar „ohne Beleg“. Frische beim Öffnen: POST /api/leads/{id}/frische reiht Auftrag „akte_frische“ (Budget Quick, Priorität 8) nur ein, wenn Impressum/Website länger als 30 Tage nicht geprüft sind (nach Fehlschlag frühestens am Folgetag); Sperre (jobs.blocked_reason, auch während der Auftrag wartet), robots.txt, Tages- und Schrittbudget, Offline-Modus und Mandant gelten; Umfirmierung und andere Impressumsänderungen, Wechsel der Vertretung und nicht erreichbare Website (HTTP 404/410, fehlender DNS-Eintrag) nur als Hinweis (change_events), Datenalter sichtbar; Stammdaten, Feldbelege und Personen bleiben unverändert. Tests: tests/test_ap09_belegte_akte.py (14 Tests; 10 Regel-Mutationen je einzeln rot), Browser tests/e2e/test_ap09_akte_belege_browser.py (1280/390 px, keine Konsolenfehler, nur 127.0.0.1). Kein Schemawechsel (Schema 52). Offen außerhalb von AP09: Lizenz je Feld und Widersprüche (U7), Pilot-Abnahme D3 (E3).

### AP10 – D3 Kanal-Ampel und Datenschutzhinweis nach Art. 14

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D3, U6, R4.4 · **Hängt ab von:** AP01 · **Skills:** privacy-and-contact-guardrails

**Ziel.** Je Kontakt zeigt SignalDesQ den zulässigen Weg, und der erste Brief enthält den Hinweis mit Quelle.

**Aufgaben**

- Ampel aus vorhandenem Rechtsstatus und Einwilligung: Brief grün, Telefon gelb mit Begründung, E-Mail rot ohne Einwilligung
- Art.-14-Hinweis mit Quelle als Textbaustein im ersten Briefentwurf; Wortlaut vorläufig bis E8
- Ampel hebt nie eine Sperre auf; kein Versand

**Abnahme**

- Sperre schlägt jede Ampel (Test über alle Kontaktwege)
- Anteil Erstkontakte mit Hinweis messbar
- Kein neuer Versandweg (tests/test_claude_rules.py)

**Stand:** 2.0.0-dev79: sales_tool/kanal_ampel.py – Kanal-Ampel je Firma und Person (nur CRM-Kontakte) in der Firmenakte aus Kontaktstatus mit Nachweis und Personeneinschränkungen, Regeln wie sales_integration.review_permission: Brief grün, Telefon gelb mit Begründung (mutmaßliche Einwilligung dokumentieren; grün nur bei dokumentiertem Opt-in), E-Mail rot ohne dokumentierte Einwilligung (gelb bei dokumentierter Bestandskunden-Ausnahme); Einwilligung zählt nur mit Nachweis. Jede Sperre (Widerspruch, Phase gesperrt, Sperrliste Domain/Name/Register/E-Mail, Widerspruch oder Sperrliste der Person) macht jeden Weg rot und gesperrt, auch bei Einwilligung; die Ampel setzt keine Erlaubnis. Briefentwurf POST /api/leads/{id}/briefentwurf (assert_contact_allowed, Personensperre): erster Brief je Firma/Person mit Art.-14-Hinweis (Quelle mit Fundstelle und Abrufdatum aus den Belegen, Zweck, Rechtsgrundlage, Speicherdauer, Widerspruchsrecht, Verantwortlicher aus den eigenen Firmendaten), seit dev94 erst nach bestätigter Postaufgabe mit vollständigem Hinweis oder dokumentierter Information entbehrlich; Fehlendes als [FEHLT: …]; Wortlaut vorläufig bis E8 (ART14_VORLAEUFIG, docs/RECHTLICHES.md); Briefentwürfe nie per IMAP ins Postfach. Kennzahl GET /api/datenschutz/erstkontakte (Zähler/Nenner, Anzeige unter Import & Prüfung → Datenschutz). Tests: tests/test_ap10_kanal_ampel.py (12 Tests; 13 Regel-Mutationen je einzeln rot), LockTests um den Briefentwurf ergänzt, Browser tests/e2e/test_ap10_kanal_ampel_browser.py (1280/390 px, keine Konsolenfehler, nur 127.0.0.1). Kein neuer Versandweg (test_claude_rules, test_no_sending_anywhere grün). Kein Schemawechsel (Schema 52). Offen: Rechtsprüfung von Wortlaut und Ampel-Regeln (E8), Pilot-Abnahme D3 (E3).

### AP11 – D3 Bedarfssignale aus eigener Prüfung

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D3, U6, R4.4 · **Hängt ab von:** AP03 · **Skills:** research-source-policy, privacy-and-contact-guardrails

**Ziel.** Konkrete Anlässe für den Brief werden belegt gesammelt und getrennt von der Passung bewertet.

**Aufgaben**

- Signale: Website-Mängel, offene Stellen auf der eigenen Karriereseite, Ausschreibungen (TED), neue LEIs, Konzernwechsel aus GLEIF Level 2
- Je Signal Beleg, Datum und Bezug zum Angebot; Signalrelevanz als eigene Bewertung
- Filter und Liste in Finden bzw. Firmenakte

**Abnahme**

- Jedes Signal mit Beleg (Test)
- Hohe Signalrelevanz gleicht schlechte Belegqualität nicht aus (Test)
- Signal setzt nie die Kontakterlaubnis

**Stand:** 2.0.0-dev90: sales_tool/signal_pruefung.py – Bedarfssignale aus lokalen Daten ohne neuen Abruf: Website-Mängel (auffällige, nicht verworfene Befunde der letzten Website-Bewertung, Textstelle), Ausschreibungen (übernommene TED-Bekanntmachungen der letzten 365 Tage, Veröffentlichungsnummer in der Notiz), Neugründung bzw. neue LEI (GLEIF-Katalog, JSON-Feld) und Konzernwechsel (neu gemeldete bzw. nicht mehr gemeldete Mutter aus GLEIF Level 2, CSV-Zeile); offene Stellen weiter über die Karriereseiten-Prüfung (buying_signals.scan_career). Je Signal Beleg v2, Datum und Bezug zu einer Angebotsvorlage; buying_signals.upsert_signal lehnt jedes Signal ohne Quelle ab. Bewertung getrennt: Relevanz (Art, Angebotsbezug, Aktualität), Belegqualität (Fundstelle, Prüfung) und Stärke = die schwächere der beiden. Gesperrte Firmen werden nicht geprüft; keine Firmenfelder werden geändert. Oberfläche: „Signale prüfen“ und Filter (Website, Ausschreibung, GLEIF, Relevanz, Stärke) unter Finden → Kaufsignale, „Signale prüfen“ in der Firmenakte, je Karte Relevanz, Beleg, Stärke und Fundstelle; Dimension Signalrelevanz in der Einordnung nutzt die Bewertung. Tests: tests/test_ap11_signale.py::AcceptanceTests::test_every_signal_has_evidence, tests/test_ap11_signale.py::AcceptanceTests::test_high_relevance_does_not_make_up_for_weak_evidence, tests/test_ap11_signale.py::AcceptanceTests::test_signal_never_sets_contact_permission, tests/e2e/test_ap11_signale_browser.py. Kein Schemawechsel. Offen: Relevanzpunkte sind eine Regel, keine gemessene Trefferquote (braucht Pilotdaten, E3)

### AP12 – Sicherheit I: Restore-Quarantäne, MFA-Pflicht, Exportformeln

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R6.2, R6.5, R6.7, F06, F09, F11 · **Hängt ab von:** – · **Skills:** privacy-and-contact-guardrails, qa-release-gate

**Ziel.** Die im Code lösbaren Reste von F06, F09 und F11 sind geschlossen.

**Aufgaben**

- Nach einer Wiederherstellung: Sitzungen ungültig, wartende Aufträge in Quarantäne bis zur Freigabe
- MFA-Pflicht für Verwaltungskonten im Server für mehrere Organisationen, mit Übergangsfrist
- Inventar aller CSV- und Tabellen-Exporte, Formelschutz und Test je Export

**Abnahme**

- Manipuliertes Manifest abgelehnt, Quarantäne greift (Test)
- Verwaltung ohne zweiten Faktor nach Frist gesperrt (Test)
- Formeltest für jeden Export

**Stand:** 2.0.0-dev80: Wiederherstellung beendet alle Sitzungen der Organisation und stellt wartende Recherche-Aufträge und Sammelprüfungen in Quarantäne; Freigeben (prüft Sperren erneut, gesperrte Firmen werden übersprungen) oder Verwerfen nur durch die Verwaltung (GET /api/research/quarantaene, POST …/freigeben\|verwerfen, Einstellungen → Sicherung); manipuliertes Manifest (Prüfsumme, Format, Version, Schema, fremde Organisation nach Dateiname oder Inhalt) abgelehnt. MFA-Pflicht für Verwaltungskonten im Server für mehrere Organisationen mit Übergangsfrist (mfa_frist_tage, Standard 14 Tage ab Stichtag bzw. Ernennung); nach Ablauf nur Einrichtung möglich. Exportinventar docs/EXPORTE.md (8 Exporte), einheitlicher Formelschutz sales_tool/exports.py, Formeltest je Export, Inventartest. Tests: tests/test_ap12_sicherheit.py (14), tests/test_ap12_exports.py (12), 16 davon gegen den alten Code rot; Browser tests/e2e/test_ap12_sicherheit_browser.py (1280/390 px, keine Konsolenfehler, nur 127.0.0.1). Kein Schemawechsel (Schema 52). Offen: DATEV-Probeimport und Sichtprüfung in Excel/LibreOffice (R5.6), unabhängige Nachprüfung (R6.10)

### AP13 – Sicherheit II: Kontingente, Angriffsflächen, Skill saas-operations

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R6.6, R6.9, R6.11, F10 · **Hängt ab von:** – · **Skills:** research-source-policy, document-intelligence

**Ziel.** Mandanten können sich gegenseitig nicht ausbremsen, und jede Angriffsfläche der Recherche hat einen Negativtest.

**Aufgaben**

- Kontingente je Mandant für Import, Speicher und Aufträge; Lasttest-Skript mit dokumentiertem Profil
- Negativtest je Angriffsfläche: Anweisungen in Webseiten und Dokumenten, übergroße Sitemaps und Feeds, Weiterleitungsketten, Unicode-Tricks in Belegen
- Skill saas-operations (Deployment, SBOM, Restore, Mandantentests)

**Abnahme**

- Überschreitung je Mandant abgewiesen (Test)
- Ein Negativtest je Angriffsfläche
- Skill im Register und in der Planquelle

**Stand:** 2.0.0-dev82: Kontingente je Organisation (Speicher, Import je Tag, Aufträge) mit deutscher Meldung, einstellbar über betreiber … einstellung kontingent_*; tests/test_ap13_kontingente.py (7, davon 6 gegen den alten Code rot). Negativtest je Angriffsfläche in tests/test_intelligence_attacks.py (12; 5 gegen den alten Code rot: DTD in UTF-16, unsichtbare Zeichen und Homoglyphen in Belegen; 7 belegen bestehende Abwehr). Lasttest tools/load_test.py mit Profil und Messwerten (docs/BETRIEB_SERVER.md, docs/bench/). Skill saas-operations im Register und in der Planquelle. Kein Schemawechsel (Schema 53). Offen: Staging-Messung (R6.4/AP14), restliche R6.9-Flächen (erledigt in AP22, 2.0.0-dev101)

### AP14 – Lieferkette und Staging-Bausteine

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R6.3, R6.1, R6.4, F05, F07, F08 · **Hängt ab von:** AP02 · **Skills:** dependency-security, qa-release-gate

**Ziel.** Releases sind signiert, und Egress-Sperre sowie TLS-Proxy sind als prüfbare Konfiguration vorbereitet.

**Aufgaben**

- Release-Signatur bzw. Attestierung in der CI, Prüfung bei der Installation
- Egress Default-Deny als Deploy-Konfiguration: nur das Fetch-Gateway darf nach außen; Containertest, dass interne Ziele scheitern
- Staging-Vorlage hinter TLS-Proxy mit Rate-Limit je Client und Lastprobe

**Abnahme**

- Signatur in der CI erzeugt und bei der Installation geprüft
- Containertest: Abruf interner Ziele scheitert auf Netzebene
- Nachweis im echten Staging bleibt beim Betrieb (E6)

**Stand:** 2.0.0-dev83: Release-Signatur Ed25519 (tools/release_signatur.py) in den CI-Jobs install und release, Prüfung von Prüfsumme und Signatur vor dem Entpacken in tools/install_check.py mit Gegenprobe (verändertes Byte abgelehnt) – lokal mit dem gebauten Paket gelaufen; Egress Default-Deny (deploy/egress/, signaldesk-egress.service, IPAddressDeny), Containertest tools/egress_container_test.py in der Entwicklungsumgebung bestanden (docs/bench/ap14-egress-container.json); Staging-Vorlage deploy/docker-compose.staging.yml mit nginx und Rate-Limit je Client, lokale Proxy-Probe (docs/bench/ap14-proxy-lastprobe.json). tests/test_ap14_lieferkette.py (21). Kein Schemawechsel. Offen: Release-Schlüssel des Eigentümers (bis dahin Probesignatur), CI-Lauf nach dem Push, Nachweis im echten Staging (E6), IPv6 im Container, Caddy-Modul ungeprüft

### AP15 – Betrieb: Recovery, Alarm, Incident- und Rollbackplan

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R6.8, R7.1, R7.4, F12 · **Hängt ab von:** AP14 · **Skills:** qa-release-gate, saas-operations

**Ziel.** Ein Restore auf leerem System ist geübt, Alarme kommen an, und es gibt einen geübten Incident- und Rollbackplan.

**Aufgaben**

- Externer Ablageort für Protokoll-Anker (konfigurierbar), Alarm bei ausbleibender Sicherung
- Restore auf leerem System als Skript mit Protokoll
- Alarmkette über Health-Endpunkte und Webhook bzw. Protokoll; kein Mailversand aus dem Programm
- Incident- und Rollbackplan als Dokument, Übung mit Protokoll

**Abnahme**

- Geübter Restore mit Protokoll
- Alarmkette getestet
- Übungsprotokoll im Repository

**Stand:** 2.0.0-dev88: sales_tool/ueberwachung.py (Anker-Ablage außerhalb des Datenordners, Prüfungen aus /readyz plus Anker, Meldung bei Wechsel/24 h/Fehlzustellung an alarme.jsonl und HTTPS-Webhook ohne Weiterleitungen, kein Mailversand), Betreiber-Befehle anker-ablegen, ueberwachen, alarm-test, deploy/signaldesk-ueberwachung.service + .timer, Anker vor jeder Sicherung; tools/betrieb_uebung.py mit Restore auf leerem System, Alarmkette und Rollback nach missglücktem Update: 24/24 bestanden (docs/uebungen/AP15_BETRIEBSUEBUNG.md, docs/bench/ap15-uebung.json); docs/INCIDENT_UND_ROLLBACK.md; tests/test_ap15_betrieb.py. Kein Schemawechsel. Offen: Übung auf echtem Staging mit echtem Alarmdienst und Release-Rollback auf Vorversionscode (E6)

### AP16 – UX I: Designsystem bereinigen, Zustände, Barrierefreiheit

**Status:** erledigt · **Fenster:** 1 · **Bezug:** U2, U3, U9 · **Hängt ab von:** AP01 · **Skills:** qa-release-gate

**Ziel.** Das Designsystem gilt überall, und jede Ansicht hat alle Zustände und ist per Tastatur bedienbar.

**Aufgaben**

- Altwerte im CSS auf Tokens: Schriften unter 11 px, 9 Radien, 22 Schatten, 3 Animationen
- Detailpanel (472 px) als Schnellansicht neben Listen; Firmenakte bleibt Vollansicht
- Je Ansicht Lade-, Leer-, Teil-, Fehler-, Offline-, Rechte- und Veraltet-Zustand; Fokus, Kontrast AA, 390 px ohne seitliches Scrollen

**Abnahme**

- Keine Schrift unter 11 px, Radien und Schatten nur über Tokens (Test)
- Browser-Tests 1280/390 px, Tastaturbedienung

**Stand:** 2.0.0-dev84: Altwerte im Bildschirm-CSS auf Tokens – keine Schrift unter 11 px (auch relative Größen und <small>), Ecken, Schatten und Laufzeiten nur über Tokens, bewegungsarme Darstellung (tests/test_ap16_ux.py); Schnellansicht 472 px neben der Firmenliste (leadlist.js, Leertaste/Knopf, Pfeiltasten, Escape mit Fokus-Rückgabe, Firmenakte bleibt Vollansicht); Zustände je Ansicht zentral in sales_tool/public/zustand.js (laden, teil, fehler mit Wiederholen, rechte bei 403, offline, veraltet; leer zeichnet die Ansicht); Textfarben nur aus Textrollen, Kontrastpaare auf getönten Flächen. Browser-Test tests/e2e/test_ap16_ux_browser.py: Schnellansicht und Weg in die Akte nur per Tastatur bei 1280/390 px, alle Zustände, Rechte mit Rolle Vertrieb, alle 24 Ansichten ohne seitliches Scrollen, ohne Schrift unter 11 px, mit Textkontrast AA (Standard-Theme 1280/390 hell und dunkel, übrige Themes 1280). Offen (U3/U9): Schnellansicht in weiteren Listen, Firmenliste in Seiten, WCAG-Prüfung über Kontrast/Schrift/Breite/Tastatur hinaus

### AP17 – UX II: Contact Explorer, Company Compare, Ansichten je Nutzer

**Status:** erledigt · **Fenster:** 1 · **Bezug:** U4, U5, U10 · **Hängt ab von:** AP16 · **Skills:** contact-entity-evidence, qa-release-gate

**Ziel.** Die zwei fehlenden Arbeitsansichten sind da, und Ansichten gelten je Konto statt je Installation.

**Aufgaben**

- Contact Explorer (bestätigte Kontakte und Kandidaten getrennt) und Company Compare
- Ansichtszustand je Konto: Spalten, Sortierung, Filter, Dichte, Theme; geteilte Ansicht nur mit Filtern und Spalten
- Tests und Bewertung je Ansicht (U10)

**Abnahme**

- Einstellungen eines Kontos wirken nicht bei einem anderen (Test)
- Geteilte Ansicht enthält keine Daten (Test)
- Browser-Tests für beide neuen Ansichten

**Stand:** 2.0.0-dev86: Contact Explorer (explorer.py nur lesend, kontakte.js; CRM-Kontakte und Kandidaten in getrennten Reitern, Sperre je Zeile, keine E-Mail-Adressen oder Telefonnummern, Übernahme nur in der Akte), Company Compare (vergleich.js, 2–4 Firmen, Auswahl in der Adresse, „Nur Unterschiede“), Ansichtszustand je Konto (prefs.py /api/ui/prefs: Spalten, Sortierung, Seitengröße, Filterleiste; appearance.py Theme/Modus/Dichte je Konto; focus.py eigene und geteilte Ansichten, geteilte nur mit Name, Filtern, Spalten, Sortierung). Tests: tests/test_ap17_explorer.py (AccountTests: Einstellungen eines Kontos wirken nicht bei einem anderen; PrefsUnitTests: geteilte Ansicht ohne Daten), tests/e2e/test_ap17_explorer_browser.py (beide Ansichten, 390 px, Fehler/Rechte, Tastatur, Neuladen), Bewertung je Ansicht docs/UX_BEWERTUNG.md mit tests/test_ap17_ux_score.py. Grenzen: keine Spaltenbreiten, fixierten Spalten oder Gruppierung; Zustand je Konto nur für Firmenliste und Kontakte; Vergleich höchstens 4 Firmen, Auswahl nicht im Konto

### AP18 – D4 Anschlüsse: eigene Lizenz, HVD-Adapter, Common Crawl

**Status:** erledigt · **Fenster:** 1 · **Bezug:** D4, R1.1 · **Hängt ab von:** AP06, E2 · **Skills:** research-source-policy, dependency-security

**Ziel.** Organisationen können eigene Datenlizenzen anbinden, und das Registerportal ist vorbereitet, sobald seine Schnittstelle live ist.

**Aufgaben**

- Lizenz-Anschluss je Organisation mit eigenem Schlüssel; Anbieter-ID statt Kopie, Speicherrecht je Anbieter in der Source Registry
- Adapter für die HVD-Schnittstelle des Registerportals hinter der Registry-Sperre, aus, solange nicht live
- Common Crawl nur als Messversuch

**Abnahme**

- Ohne Schlüssel keine Abrufe (Test)
- Registry sperrt nicht freigegebene Anbieter (Test)
- Messergebnis Common Crawl dokumentiert

**Stand:** 2.0.0-dev100: sales_tool/research/lizenz.py – Lizenz-Anschluss je Organisation: Anbieter nur als Quelle der Source Registry mit key=organisation und passender Feldzuordnung (lizenz.check_spec: https, Host der Quelle, nur Felder der Registry, keine Personenfelder); Schlüssel je Organisation über credentials (Art lizenz:<quelle>, nie in Datenbank, Sicherung, Export, Adresse, Protokoll oder Meldung), ohne Schlüssel kein Abruf in sources.assert_allowed und lead_finder.fetch_source, mit Schlüssel keine Weiterleitung (lead_finder._NoRedirect); Anbieter-ID je Firma in license_links (Schema 57 → 58), Speicherrecht store_mode der Registry (nur_id: Werte nur im Arbeitsspeicher; felder: erlaubte Felder mit JSON-Pfad, Abrufzeit, SHA-256); Tageslimit und Mindestabstand; gesperrte Firma wird weder verknüpft noch abgerufen (workday.contact_lock, HTTP 409); Oberfläche Einstellungen → Datenquellen → Lizenzen und Firmenakte → Lizenzdaten. sales_tool/research/hvd.py – Adapter für die HVD-Schnittstelle des Registerportals nach DVO (EU) 2023/138, aus (ENDPOINT leer), Registry-Eintrag registerportal_hvd ungeprueft mit Platzhalter-Host .invalid. Tests: tests/test_ap18_anschluesse.py::WithoutKeyTests::test_without_key_no_fetch, tests/test_ap18_anschluesse.py::RegistryBlocksTests::test_unchecked_provider_is_blocked_even_with_key, tests/test_ap18_anschluesse.py::HvdTests::test_registry_blocks_unapproved_endpoint_even_when_live, tests/e2e/test_ap18_lizenzen_browser.py. Common Crawl (dev97): technische Probe im Index CC-MAIN-2026-47 an drei öffentlichen Institutions-Startadressen, zwei mit Archivnachweis, eine ohne Treffer; nur Indexmetadaten, kein Rückschluss auf Firmenabdeckung (docs/bench/ap18-archivprobe.json). Offen und außerhalb der Entwicklung: noch kein Lizenzanbieter eingetragen (Bedingungen und Freigabe E2), kein amtlicher HVD-Endpunkt live; Anleitung docs/LIZENZ_ANSCHLUSS.md.

### AP19 – R5 Pilot: Referenzmessung, UX-Test und Fehlerbehebung

**Status:** offen · **Fenster:** 2 · **Bezug:** R5.1, R5.2, R5.3, R1.5, R2.1, R2.5, R4.3 · **Hängt ab von:** AP04, AP08, E3, E4 · **Skills:** research-benchmark, contact-entity-evidence

**Ziel.** Die Kennzahlen sind an echten Firmen gemessen, Pilotaufgaben ausgewertet und die gefundenen Fehler behoben.

**Aufgaben**

- Referenzmessung an ≥ 100 Firmen mit AP04; Company Match Precision, Rollenpräzision und Recall gegen die Zielwerte (E4)
- UX-Test der Graph-Ansicht und der Kernabläufe mit Pilotaufgaben (R4.3, R5.2)
- Entscheidung zum NLP-Profil (R2.5) nach Messung
- Jede Korrektur mit einem Test, der vorher rot war

**Abnahme**

- Alle Kennzahlen mit Zähler und Nenner
- R5.3: jede Korrektur mit vorher rotem Test
- R1.5, R2.1, R2.2 mit Messwert im Nachweis

**Stand:** Dev96: Zwei verschieden sortierte Arbeitslisten für die unabhängige Prüfung derselben 100 öffentlich ausgewählten Firmen wurden lokal bereitgestellt. Sieben vorher für die Entwicklung betrachtete Fälle sind für die spätere Testmengenauswahl gekennzeichnet. Die unabhängigen Gegenzeichnungen, der Schichtenabgleich und die Endmessung stehen aus. Dev97: Das lokale Pilotpaket enthält fünf getrennte Übungsdatenbanken, dieselben fünf Aufgaben je Person und einen Beobachtungsbogen. Der technische Probelauf aus der ZIP prüfte den Quellenbeleg in der Firmenakte, den Briefentwurf, eine Wiedervorlage und den Rechnungsentwurf über 1.047,20 EUR. Eine unbenutzte Sitzungsdatenbank blieb bytegleich. Die Auswertung mit fünf Pilotnutzern steht aus. 2.0.0-dev107: Pilotpaket aus dem Projekt erzeugbar (tools/pilotpaket.py, docs/PILOTTEST.md): sechs Aufgaben, Leitfaden, Beobachtungsbogen mit Auswertung, getrennte Übungsdatenbanken; jede Aufgabe im Browser-Test gelöst. Die Durchführung mit fünf Pilotnutzern steht aus (E3).

### AP20 – UX III: Application Shell und Zustände vervollständigen

**Status:** erledigt · **Fenster:** 2 · **Bezug:** U3, U9 · **Hängt ab von:** AP16 · **Skills:** qa-release-gate

**Ziel.** Der Rahmen der Oberfläche ist vollständig (Navigation, Filter, Benachrichtigungen, Befehle), und die Firmenliste bleibt mit 5.000 Firmen bedienbar, abbrechbar, barrierearm und sicher.

**Aufgaben**

- Einklappbare Navigation auf dem Desktop, Filter-Seitenleiste der Firmenliste, Schnellansicht auch in der Pipeline
- Benachrichtigungen neben der Aufträge-Übersicht (beendete Aufträge, fällige Aufgaben); Befehle in Strg+K
- Firmenliste in Seiten (50/100/250), abbrechbares Laden; Wiedervorlage und Branchenerkennung für 5.000 Firmen beschleunigt
- WCAG-Prüfung im Browser (1.4.11 Kontrast der Bedienelemente, Namen und Rollen, Fokus sichtbar, Überschriften); gespeicherte Ansichten, Mandantentrennung, Rollen und XSS geprüft

**Abnahme**

- Firmenliste mit 5.000 Firmen in Seiten (Browser-Test)
- Automatische WCAG-Prüfung aller Ansichten in der CI; Panel, Navigation und Befehle per Tastatur, Fokus kehrt zurück

**Stand:** 2.0.0-dev85: shell.js (Navigation einklappen, Benachrichtigungen, Befehle für Strg+K), Filterleiste, Seiten und Schnellansicht in leadlist.js/pipeline.js, abbrechbares Laden (app.js reload/cancelLoad, zustand.js „abgebrochen“), Randfarbe --control-line (≥3:1) in allen Themes, gespeicherte Ansichten mit geprüften Filtern (focus.py), Wiedervorlage ohne quadratischen Vergleich (today.py), vorbereitete Branchenmuster (industries.py). Tests: tests/test_ap20_shell.py, tests/e2e/test_ap20_shell_browser.py (5.000 Firmen, WCAG in allen 24 Ansichten bei 1280/390 px hell und dunkel, XSS in allen Ansichten). Grenzen: „gelesen“ bei Benachrichtigungen gilt je Browser; die Seiten der Firmenliste sind clientseitig (alle Firmen werden geladen, gezeichnet wird nur die Seite); WCAG wird automatisch nur in Teilen geprüft (Kontrast Text und Bedienelemente, Namen, Rollen, Fokus, Überschriften, Breite) – kein Test mit Bildschirmleser von Hand; Exporte wurden in AP12 geprüft

### AP21 – UX IV: übrige UX-Standards abgleichen (Suche als Filter, vier Dimensionen, Angaben je Feld)

**Status:** erledigt · **Fenster:** 2 · **Bezug:** U6, U7, U8 · **Hängt ab von:** AP17 · **Skills:** privacy-and-contact-guardrails, qa-release-gate

**Ziel.** Was von U6, U7 und U8 ohne neue Quellen oder Bewertungsverfahren möglich ist, ist umgesetzt; der Rest ist mit seiner Abhängigkeit benannt.

**Aufgaben**

- Suchtext → sichtbare, einzeln entfernbare Filter der Firmenliste (Strg+K, Chips)
- Vier Dimensionen je Firma mit Begründung und Lücken in der Akte; fehlende Daten neutral, Sperre schlägt Kontaktierbarkeit
- Je Feld: Nutzungsrechte („unklar“ markiert), Widersprüche zwischen Belegen, Handänderungen (protokolliert), Ereignisdatum

**Abnahme**

- Jeder erkannte Filter ist sichtbar und entfernbar (Browser-Test)
- Jede Dimension mit Begründung und Lücken (Test)
- Lizenz „unklar“ ist sichtbar markiert (Test)

**Stand:** 2.0.0-dev87: suchfilter.py (/api/suche/filter, nur feste Wörter, Werte nur aus focus.FACETS und model.STAGES), Chips mit Entfernen in leadlist.js, Eintrag „Firmenliste filtern“ in search.js; dimensionen.py (Fit, Signalrelevanz, Datenqualität, Kontaktierbarkeit) in der Akte; akte_belege.field_evidence mit license, conflicts, manual, published_at; Handänderungen als change_events „manuell“ (PATCH Website, Bestätigen/Verwerfen von Belegen). Tests: tests/test_ap21_ux_standards.py, tests/e2e/test_ap21_ux_browser.py. Grenzen: Signalrelevanz aus eigener Prüfung fehlt (AP11); keine Konfidenz je Feld (wäre geschätzt); Felder ohne Fundstelle werden weiter als „ohne Beleg“ gezeigt (Entscheidung offen); Handänderungen erst ab dev87 protokolliert; der Übersetzer kennt nur feste Wörter, keine freie Sprache

### AP22 – Sicherheit III: restliche Angriffsflächen (Markdown-XSS, Personen-Merges, Modelle, Caches)

**Status:** erledigt · **Fenster:** 1 · **Bezug:** R6.9 · **Hängt ab von:** AP13 · **Skills:** privacy-and-contact-guardrails, contact-entity-evidence, saas-operations, qa-release-gate

**Ziel.** Jede Angriffsfläche aus R6.9 hat einen eigenen Negativtest, und jede dabei gefundene Lücke ist geschlossen.

**Aufgaben**

- HTML-/Markdown-XSS: fremder Text in allen Markdown-Exporten (Server und Browser) und in der Druckseite des Angebots
- Falsche Personen-Merges: gleiche Namen bei verschiedenen Firmen, Zusammenführen von Firmen mit Sperre oder Widerspruch
- Datenabfluss über Modelle: Ziel des Modells und Inhalt der Anfrage
- Mandantenübergreifende Caches: jeder Speicher auf Modulebene und jeder Thread-Start eingeordnet, Zwischenstände je Organisation

**Abnahme**

- Ein Negativtest je restlicher Angriffsfläche (HTML-/Markdown-XSS, Personen-Merges, Datenabfluss über Modelle, mandantenübergreifende Caches)
- Jede Korrektur einzeln zurückgenommen macht ihren Test rot (Gegenprobe)

**Stand:** 2.0.0-dev101: tests/test_ap22_angriffsflaechen.py (17; 11 gegen den alten Code rot, 6 belegen bestehende Abwehr) und tests/e2e/test_ap22_markdown_browser.py (1280/390 px). HTML-/Markdown-XSS: Dossier, Briefing, Kurzbericht, Kundenangebot und Abnahmeprotokoll setzten fremden Text roh ein – jetzt sales_tool/mdsafe.text (eine Zeile, Klammern und Backslash maskiert, Tags als &lt;, „\|“ maskiert, damit eine Notiz in der Preistabelle des Angebots keine eigene Spalte bildet), im Browser gleichwertig mdText für den Recherchebericht (Browser-Test vergleicht beide); Druckseite des Angebots maskiert und hat CSP (bestand). Falsche Personen-Merges: gleicher Name bei zwei Firmen bleibt zwei Personen (bestand); duplicates.merge_leads verlor die Sperre der entfernten Firma (Widerspruch oder Sperrliste) – jetzt gewinnt die Sperre (Phase gesperrt, Eintrag in der Sperrliste, Protokoll). Datenabfluss über Modelle: Modell nur auf 127.0.0.1, es sieht nur öffentlichen Seitentext (bestand). Mandantenübergreifende Caches: jeder Speicher auf Modulebene eingeordnet (35, AST-Prüfung); source_check._LAST war global (Ergebnis einer Organisation erschien bei der anderen) – jetzt je Datenbank; die Prüf-Threads liefen ohne Mandant und lasen globale Schalter – jetzt mit kopiertem Kontext; jeder Thread-Start ist mandantengebunden oder als technisch begründet (AST-Prüfung). Gegenprobe: jede der sieben Korrekturen einzeln zurückgenommen macht ihren Test rot. Kein Schemawechsel (Schema 58). Offen: unabhängige Nachprüfung (R6.10, E7)

### AP23 – Nutzbarkeit I: Die Arbeit steht vorn

**Status:** erledigt · **Fenster:** 1 · **Bezug:** U3, U8 · **Hängt ab von:** – · **Skills:** privacy-and-contact-guardrails, qa-release-gate, ponytail

**Ziel.** Wer eine Ansicht öffnet, sieht zuerst das, womit gearbeitet wird – nicht eine Liste abgeleiteter Vorschläge.

**Aufgaben**

- Kontakt & Termine: Freigabe, Gespräch, E-Mail-Entwurf und Termin vor den Vorschlägen
- Vorschläge und Freigaben höchstens fünf auf einmal, offene Freigaben zuerst
- Erster Start: „Erste Schritte“ offen, solange keine Firma erfasst ist
- Zähler „bis heute fällig“ ohne Obergrenze

**Abnahme**

- Das Gesprächsformular beginnt auf dem ersten Bildschirm (1280 × 800), auch mit 120 Firmen
- Kontaktsperre und Freigabe je Kontaktaktion unverändert

**Stand:** 2.0.0-dev105: tests/test_ap23_nutzbarkeit.py und tests/e2e/test_ap23_nutzbarkeit_browser.py. Gesprächsformular bei 40 Firmen vorher 5.346 px unter dem Seitenanfang, jetzt 590 px (300 Firmen). Der Zähler blieb bei 100 Schritten und 80 Aufgaben stehen – jetzt eigene Zählung. Gegenprobe gegen dev104 rot.

### AP24 – Nutzbarkeit II: Lange Listen in Schritten

**Status:** erledigt · **Fenster:** 1 · **Bezug:** U3, U9 · **Hängt ab von:** – · **Skills:** ponytail, qa-release-gate

**Ziel.** Keine Ansicht wächst mit der Zahl der Firmen ins Unbegrenzte.

**Aufgaben**

- Baustein uiMore: erste Einträge, Knopf „Weitere … anzeigen“, Gesamtzahl immer sichtbar
- Einsatz in Recherche, Datenpflege (Dubletten), Aufgaben, Vorschlägen und Freigaben
- Suche und Filter gehen weiter über alle Firmen

**Abnahme**

- Seitenhöhe mit 300 Firmen gemessen, vorher und nachher
- Nachladen ändert die Auswahl nicht, Fokus bleibt am Knopf

**Stand:** 2.0.0-dev105: tests/test_ap23_nutzbarkeit.py und tests/e2e/test_ap23_nutzbarkeit_browser.py. Mit 300 erfundenen Firmen bei 1280 px: Recherche & Berichte 43.002 → 6.485 px, Datenpflege 46.245 → 3.518 px, Kontakt & Termine 7.202 → 3.115 px, Aufgaben 4.904 → 2.287 px. Gegenprobe gegen dev104 rot.

### AP25 – Nutzbarkeit III: Darstellungsfehler finden und dauerhaft prüfen

**Status:** erledigt · **Fenster:** 1 · **Bezug:** U2, U9 · **Hängt ab von:** – · **Skills:** ponytail, qa-release-gate

**Ziel.** Kein Bedienelement in roher Browser-Gestaltung, kein Text über der Nachbarspalte – in jeder Ansicht automatisch geprüft.

**Aufgaben**

- Grundform für jedes Eingabefeld mit Gewicht 0, damit eigene Regeln weiter gewinnen
- Fehlende Regeln für die Reiter in Kaufsignale und Recherche-Details ergänzen (seit dev53)
- Firmenliste: Spalte „Passung“ überlappte „Quelle“

**Abnahme**

- Browser-Test über alle 31 Ansichten: keine rohen Bedienelemente, kein Überlauf

**Stand:** 2.0.0-dev105: tests/test_ap23_nutzbarkeit.py und tests/e2e/test_ap23_nutzbarkeit_browser.py (alle 31 Ansichten, 1280 px). Vorher sechs Ansichten mit rohen Feldern oder Knöpfen und 76 überlappende Zellen in der Firmenliste. Gegenprobe gegen dev104 rot.

### AP26 – Nutzbarkeit IV: Sprache, Mehrzahl und Knöpfe ohne Wirkung

**Status:** erledigt · **Fenster:** 1 · **Bezug:** U8, U10 · **Hängt ab von:** – · **Skills:** ponytail, qa-release-gate

**Ziel.** Die Oberfläche spricht durchgehend Deutsch in ganzen Wörtern und bietet nur an, was etwas bewirkt.

**Aufgaben**

- Oberfläche: uiCount statt „Angebot(e)“ oder „Firma/Firmen“ – erledigt
- Englische Überschriften ersetzt – erledigt
- Aufgaben: kein Hauptknopf für null Berichte – erledigt
- Texte des Servers (Hinweise, Auftragsnamen, Prüfsiegel) mit richtiger Mehrzahl – erledigt

**Abnahme**

- Quelltextprüfung ohne Klammer-Mehrzahl in Oberfläche und Server
- Kein aktiver Hauptknopf ohne Gegenstand

**Stand:** 2.0.0-dev106: Oberfläche (dev105) und Server umgestellt; Hilfsfunktion sales_tool/texte.py. Quelltextprüfung für beide in tests/test_ap23_nutzbarkeit.py. Deaktivierte Knöpfe hatten keine eigene Gestaltung und sahen aktiv aus – behoben, geprüft in tests/e2e/test_ap27_ansichten_browser.py.

### AP27 – Nutzbarkeit V: Ältere Ansichten auf den Baukasten

**Status:** erledigt · **Fenster:** 2 · **Bezug:** U2, U3 · **Hängt ab von:** AP25 · **Skills:** ponytail, qa-release-gate

**Ziel.** Alle Ansichten sehen gleich aus und zeigen ihren Inhalt ohne Vorspann.

**Aufgaben**

- Recherche & Berichte, URL-Recherche, Website-Scoring, Kaufsignale, Import, Datenpflege, Pipeline, KI-Werkzeuge und Hilfe: Kopfzeile des Baukastens statt großer Überschrift mit Einleitung
- Kennzahl-Kacheln, die nur Nullen zeigen, durch eine Zeile ersetzen
- Leere Kästen („Noch keine Aufträge“) auf eine Zeile verkleinern

**Abnahme**

- Jede Ansicht hat genau eine Überschrift im Kopf des Baukastens
- Arbeitsinhalt beginnt oberhalb von 300 px (1280 × 800)

**Stand:** 2.0.0-dev106: tests/e2e/test_ap27_ansichten_browser.py prüft alle 31 Ansichten auf genau eine Überschrift im Kopf des Baukastens und die umgebauten auf Arbeitsinhalt oberhalb von 300 px. KI-Werkzeuge und Hilfe hatten den Kopf seit dev53, dort entfielen nur Zierzeilen; die Berichtsseite kam dazu.

### AP28 – Nutzbarkeit VI: Recherche ohne doppelte Listen, kürzerer Weg zum Gespräch

**Status:** erledigt · **Fenster:** 2 · **Bezug:** U3, U8 · **Hängt ab von:** AP27 · **Skills:** privacy-and-contact-guardrails, qa-release-gate, ponytail

**Ziel.** Ein Ort je Aufgabe: Aufträge stehen einmal da, und von der Firma zum vorbereiteten Gespräch sind es wenige Klicks.

**Aufgaben**

- Recherche & Berichte: „Recherche-Aufträge“ und „Laufende Aufträge“ zusammenlegen
- Aufträge nach Zeitplan mit Kurzstand nach oben, Formular zugeklappt
- Weg Firma finden → Bericht → Gespräch notieren mit Klickzahl messen und kürzen
- Erste Schritte: Weg zur ersten Suche ergänzen

**Abnahme**

- Klickzahl des Wegs vorher und nachher im Browser-Test
- Hauptnavigation bleibt unverändert bis zum Pilot-Test (R5.2)

**Stand:** 2.0.0-dev106: tests/e2e/test_ap27_ansichten_browser.py. Ein Bericht steht genau einmal unter „Aufträge“; der Zeitplan steht mit Kurzstand vor der Firmenliste, das Formular ist zugeklappt. Vom Eintrag in der Recherche zum Gesprächsformular zwei statt drei Klicks; bei gesperrten Firmen gibt es den Knopf nicht. „Erste Schritte“ führt auch zur Suche.

### AP29 – Telefonempfehlung nach EuGH C-528/25: natürliche Personen und Gesellschaften unterscheiden

**Status:** erledigt · **Fenster:** 2 · **Bezug:** R7.3 · **Hängt ab von:** AP10, E8 · **Skills:** privacy-and-contact-guardrails, qa-release-gate, ponytail

**Ziel.** SignalDesk empfiehlt nach geltendem deutschem Recht, wann ein Werbeanruf vertretbar ist. Die Entscheidung trifft der Nutzer.

**Aufgaben**

- Rechtsträger aus Rechtsform, Impressum und Name bestimmen: natürliche Person, Gesellschaft, Personengesellschaft, ungeklärt
- Ampel zeigt „nicht empfohlen“ mit Grund und Fundstelle
- Freigabe je Kontaktaktion und Gesprächsformular nennen dieselbe Empfehlung, ohne neue Sperre
- Texte in docs/RECHTLICHES.md und in der Oberfläche anpassen, Urteil als Quelle nennen

**Abnahme**

- Einzelunternehmen, Personengesellschaft und ungeklärte Rechtsform: „nicht empfohlen“ ohne ausdrückliche Einwilligung, Freigabe mit dokumentiertem Grund bleibt möglich
- GmbH, UG, AG: unverändert gelb mit dokumentiertem Einzelfall
- Kontaktsperre und Dokumentationspflicht unverändert

**Stand:** 2.0.0-dev110: tests/test_ap10_kanal_ampel.py::AmpelTests::test_phone_advice_follows_legal_form_and_never_blocks. Entscheidung des Eigentümers vom 27.12.2026: Empfehlung statt Sperre.

### AP30 – Website-Kurzbericht zum Drucken im eigenen Auftritt

**Status:** offen · **Fenster:** 2 · **Bezug:** R7.2 · **Hängt ab von:** AP28 · **Skills:** privacy-and-contact-guardrails, qa-release-gate, ponytail

**Ziel.** Aus geprüften Befunden entsteht ein Bericht, den man im Gespräch zeigen oder als PDF speichern kann.

**Aufgaben**

- Druckansicht für den vorhandenen Kundenbericht (customer_report.py) nach dem Muster der Angebotsansicht (offer_print.py)
- Absender aus den Stammdaten; höchstens fünf Befunde in Kundensprache mit Fundstelle und Prüfdatum
- Weg von der Firmenakte zum Bericht mit Klickzahl messen

**Abnahme**

- Höchstens drei Klicks von der geprüften Firma zum Bericht, ein bis zwei A4-Seiten
- Nur bestätigte Befunde, keine internen Angaben, kein Bericht für gesperrte Firmen
- Kein Versand

### AP31 – Tägliche Anlassliste aus dem eigenen Bestand

**Status:** offen · **Fenster:** 3 · **Bezug:** D3 · **Hängt ab von:** AP11, AP19 · **Skills:** research-source-policy, privacy-and-contact-guardrails, qa-release-gate

**Ziel.** Jeden Tag steht eine kurze Liste konkreter, belegter Gesprächsanlässe bereit.

**Aufgaben**

- Website-Ausfälle und abgelaufene Zertifikate bei Firmen im eigenen Bestand über die vorhandene Warteschlange prüfen; ein Ausfall zählt erst nach zweiter Bestätigung
- Neue LEI und passende Ausschreibungen aus signal_pruefung.py in dieselbe Liste aufnehmen
- Je Eintrag Beleg, Datum und Kontaktampel zeigen

**Abnahme**

- Gesperrte Firmen erscheinen nie
- robots.txt, Abstand je Host und Tagesbudget gelten unverändert
- Jeder Eintrag hat Quelle und Datum; Fehlerrate an einer Stichprobe gemessen

### AP32 – Produktseite mit Beispielakte

**Status:** offen · **Fenster:** 1 · **Bezug:** R7.2 · **Hängt ab von:** AP30, E1 · **Skills:** qa-release-gate

**Ziel.** Eine fremde Person versteht in einer Minute, für wen SignalDesk ist, was es kostet und was es nicht kann.

**Aufgaben**

- Statische Seite mit Nutzen, Beispielakte einer erfundenen Firma, Preis und Testbedingungen
- Grenzen aus docs/EINSCHRAENKUNGEN.md verständlich nennen
- Aussagen zu erlaubten Kontaktwegen vor der Veröffentlichung rechtlich prüfen lassen

**Abnahme**

- Keine Kundenstimmen und keine Umsatzversprechen ohne Beleg
- Drei fremde Personen geben Zielgruppe und Preis nach einer Minute richtig wieder

### AP33 – Restgestaltung vor dem Verkauf

**Status:** offen · **Fenster:** 3 · **Bezug:** U2, R7.2 · **Hängt ab von:** AP29 · **Skills:** qa-release-gate, privacy-and-contact-guardrails

**Ziel.** Alle Gestaltungspunkte der Designliste sind umgesetzt oder begründet gestrichen.

**Aufgaben**

- Programmsymbol, Anmeldung, Betreiberseite und Kartenhintergrund gestalten (Kartendaten erst nach Prüfung von Quelle und Lizenz)
- 26 gezeichnete Piktogramme einbauen, wo sie das Finden erleichtern; Kurzform für kleine leere Bereiche, Ladeplatzhalter, Briefkopf
- Bildvergleich der 31 Ansichten bei 1280 und 390 px als Test

**Abnahme**

- Jeder der 16 Punkte in docs/quellen/UX_UI_DESIGNLISTE.md ist erledigt oder begründet gestrichen
- Logo vom Eigentümer freigegeben, Name und Zeichen markenrechtlich geprüft

## Was nur der Eigentümer liefern kann

- Logo freigeben – „DesQ“ mit steigendem Kurs im Q (Wunsch vom 27.12.2026), docs/quellen/LOGO_DESQ_2026-12-27.pdf. Empfehlung: Fassung A mit Pfeil als Logo, Fassung B ohne Pfeil für Symbole unter 32 px. Dazu die Schreibweise im Programm festlegen: „DesQ“, „SignalDesQ“ oder weiter „SignalDesk“. Vor dem Verkauf Namen und Zeichen markenrechtlich prüfen lassen.
- E1 vorbereiten: Im Pilotgespräch drei Preisvarianten vorlegen (39, 69 und 99 € je Monat) und zuerst Web- und Designdienstleister ansprechen? Empfehlung: ja, Entscheidung nach dem Pilot.
- E3: Zwei unabhängig Prüfende für die vorbereiteten Firmenlisten und fünf Pilotnutzer benennen. Endmenge nach belegter Größenklasse festlegen. Danach AP19 und Zielwertmessungen durchführen.
- E8: Rechtsprüfung beauftragen – lit. f für Geschäftsführer-Namen aus dem Impressum, Wortlaut des Art.-14-Hinweises, LinkedIn-Nachrichten unter § 7 UWG, Trainingsdaten des NLP-Modells.
- E2 erweitern: Statistik-Regionalzahlen (Unternehmensregister) und optionale Lizenzanbieter als Quellen freigeben, bevor AP06 bzw. AP18 sie nutzen.
- D0–D4 als verbindliche Pakete in die Planquelle übernehmen (dann als eigene Phase oder als Pakete in R1/R2/R4) – bis dahin führt nur dieser Arbeitsplan sie.
- E4 Zielwerte bestätigen, E6 Hosting und Betrieb festlegen, E7 Termin der unabhängigen Nachprüfung, E9 DATEV-Probeimport mit der Steuerberatung.

Offene Entscheidungen: E3 Referenz- und Pilotliste (≥ 100 Firmen, ≥ 5 Pilotnutzer) (Eigentümer); E7 Unabhängige Security-Nachprüfung F01–F12 je Artefaktdigest (Extern); E8 Datenschutz und Wettbewerbsrecht (Art. 14/21 DSGVO, § 7 UWG, AVV, Quellen-/Exportrechte) – dazu Rechte an den Trainingsdaten des NLP-Modells de_core_news_sm (TIGER, WikiNER) vor gewerblichem Einsatz (R2.5) (Recht).
