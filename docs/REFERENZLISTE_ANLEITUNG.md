# Referenzliste füllen und auswerten (AP04, R1.6)

Für den Eigentümer. Die Referenzliste ist die Messlatte für SignalDesk: Menschen prüfen Firmen aus unabhängigen Quellen, und
SignalDesk wird daran gemessen. Ohne diese Liste gibt es keine echten Kennzahlen (E3). Format und Messgrößen im Detail:
[`RECHERCHE_BENCHMARK.md`](RECHERCHE_BENCHMARK.md).

## 1. Wo die Liste liegt

**Außerhalb des Repositorys**, z. B. `~/SignalDesk-Referenz/liste.xlsx`. Die Liste enthält echte Firmen und Namen von
Ansprechpartnern. Das Werkzeug lehnt eine Liste im Repository ab und schreibt die Fehlerliste mit Namen nie dorthin.
Ins Repository kommt nur der Bericht mit Zahlen (Schritt 4).

## 2. Spalten

Excel oder LibreOffice, erstes Tabellenblatt, eine Zeile je Firma. Speichern als `.xlsx` oder als CSV mit `;`.
Andere Spalten als diese lehnt das Werkzeug ab, damit keine E-Mail-Adressen oder Telefonnummern hineingeraten.

| Spalte | Inhalt |
|---|---|
| Suche | Kürzel der Suche, z. B. `q1`. Bei einer Liste ohne Gebiets-Suche überall `q1` |
| Ref-Nr | eindeutig je Suche, z. B. `r1` |
| Firmenname, Rechtsform, PLZ, Ort | wie im Handelsregister oder Impressum. PLZ als Text formatieren, sonst fehlt die führende Null |
| Website | eigene Website der Firma; `keine`, wenn es geprüft keine gibt; leer = nicht geprüft. Facebook- oder Branchenbuch-Seiten zählen nicht |
| Registernummer | z. B. `HRB 12345`; `keine` bei Einzelunternehmen ohne Eintrag; leer = nicht geprüft |
| Status | `aktiv`, `geschlossen` oder `ausser_bereich` (falsche Branche oder falscher Ort) |
| Bereich | `Handwerk`, `Dienstleistung` oder `Industrie` |
| Größe | `klein` (unter 10 Beschäftigte), `mittel` (10–249), `groß` (ab 250) |
| Person 1, Funktion 1, Person 2, Funktion 2 … | Ansprechpartner aus öffentlichen geschäftlichen Quellen (Impressum, Team-Seite, Register): nur Name und Funktion, z. B. `Erika Muster` / `Geschäftsführerin`. Weitere Paare (`Person 3`, `Funktion 3`) dürfen angehängt werden. Alle Personen-Spalten leer = Personen nicht geprüft |
| Beleg 1, Beleg 2 | woher die Angaben stammen (Quelle, Seite, Registerauszug) |
| Prüfer 1, Prüfer 2 | Kürzel; Ziel sind zwei unabhängige Prüfende je Zeile |
| Prüfdatum | JJJJ-MM-TT |
| Notiz | frei, z. B. warum `ausser_bereich` |

Eine erfundene Beispielliste mit allen Spalten liegt unter
[`tests/fixtures/research_benchmark/referenzliste-erfunden.csv`](../tests/fixtures/research_benchmark/referenzliste-erfunden.csv).

## 3. Zusammensetzung

- **Mindestens 100 Firmen**, etwa je ein Drittel Handwerk, Dienstleistung, Industrie, in jedem Bereich klein, mittel und groß.
  Das Werkzeug teilt die Liste je Schicht fest in eine Abstimm- und eine Testmenge (Seed 2026). Mit weniger als etwa zehn
  Firmen je Schicht werden die Vertrauensbereiche sehr breit.
- **Unabhängig von SignalDesk prüfen:** Kammer- und Verbandsverzeichnisse, Handelsregister, Website der Firma. Eine Liste aus
  SignalDesk-Ergebnissen misst nur, ob SignalDesk sich selbst wiederfindet.
- **Personen** nur eintragen, wenn sie die Firma öffentlich nennt; alle genannten Leitungspersonen eintragen, nicht nur eine.
  Sonst zählt ein richtiger Fund von SignalDesk als falsch.

## 4. Messen

1. **Neue, leere Organisation** in SignalDesk anlegen (oder frische Datenbank), damit nichts Altes mitgezählt wird.
2. **Firmen hineinbringen**, wie es eine Nutzerin täte: entweder über „Finden → Neue Suche“ (dann misst die Liste auch die
   Vollständigkeit der Suche) oder per CSV-Import nur mit Firmenname und Ort (`company;location`, ohne Website, sonst wird die
   Antwort vorgegeben).
3. **Recherche laufen lassen:** je Firma „Bericht erstellen“ (Website, Impressum, Personen-Kandidaten). Personen bleiben Kandidaten;
   für die Messung müssen sie nicht übernommen werden.
4. **Auswerten** (Datenbank: Einzelplatz `~/.akquise-tool/akquise.sqlite3` bzw. die Angabe bei `--db`; mit mehreren
   Organisationen `<Verzeichnis>/<kürzel>/signaldesk.sqlite3`):

   ```
   python tools/research_benchmark.py measure ~/SignalDesk-Referenz/liste.xlsx \
       --db PFAD/signaldesk.sqlite3 --menge abstimmung --lokal ~/SignalDesk-Referenz/messung \
       --md docs/bench/research/messung-JJJJ-MM-TT-abstimmung.md --out docs/bench/research/messung-JJJJ-MM-TT-abstimmung.json
   ```

   - `--menge abstimmung` für die laufende Arbeit an Regeln, `--menge test` nur für die Endmessung, `--menge alle` für einen Überblick.
   - Ist eine Suche abschließend erfasst (jede Firma im Gebiet steht in der Liste), `--vollstaendig q1` anhängen.
   - Die Fehlklassifikationen (mit Namen) landen in `~/SignalDesk-Referenz/messung/fehlklassifikationen-<menge>.csv` – nur lokal.
5. **Ablegen:** nur die beiden Berichtsdateien committen. Sie enthalten Zähler, Nenner und 95-%-Bereich, keine Namen.

## 5. Was gemessen wird

| Kennzahl | Zähler / Nenner |
|---|---|
| Company Match Precision | Treffer, bei denen jede von SignalDesk genannte geprüfte Website und Registernummer stimmt / Treffer mit mindestens einem solchen Wert |
| Recall Firmen | gefundene aktive Referenzfirmen / aktive Referenzfirmen |
| Rollenpräzision | Personen mit Name in der Liste und gleicher normalisierter Funktion / von SignalDesk genannte Personen (bei Firmen mit geprüften Personen) |
| Rollen-Recall | richtig gefundene Personen / Personen in der Liste |
| Evidenzabdeckung | Werte mit Fundstelle / von SignalDesk genannte Werte (Website, Registernummer, Personen) bei Treffern |

Zielwerte (Vorschlag, E4): Company Match Precision ≥ 95 %, Rollenpräzision ≥ 95 %, Rollen-Recall ≥ 70 %.

Für die Pilotabnahme bei `import-table` und `measure` zusätzlich `--pilotpruefung` angeben.
Das Werkzeug prüft mindestens 100 unterschiedliche reale Firmeneinträge, zwei verschiedene Prüfkürzel pro Eintrag
und die Besetzung aller neun Kombinationen aus Bereich und Größe. Ob die Bestätigungen unabhängig und die Belege
inhaltlich richtig sind, prüfen die Fachverantwortlichen. Bekannte Entwicklungsfälle außerhalb der abschließenden
Testmenge halten. Die Datenbank der Endmessung nur mit Firmenname und Ort befüllen.
