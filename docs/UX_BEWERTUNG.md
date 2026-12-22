# UX-Bewertung je Ansicht (U10, Stand 2.0.0-dev105)

Diese Datei bewertet jede der 31 Ansichten aus `sales_tool/public/nav.js` mit 0–100 Punkten. Bewertet wird nur, was ein Test in
diesem Repository belegt. Ein Eindruck oder eine Absicht zählt nicht. `tests/test_ap17_ux_score.py` rechnet die Tabelle nach:
Die Testdateien werden gezählt, die genannten Testmethoden müssen existieren und die Ansicht wirklich prüfen. Wird ein Test entfernt
oder fehlt ein Nachweis, schlägt dieser Test fehl.

Die Zahl ist **keine Aussage über Marktreife**. Sie zeigt, wie gut die Ansicht durch Tests abgesichert ist, nicht wie gut sie
gestaltet ist. Eine Nutzerstudie gibt es nicht.

## Kriterien

| Kürzel | Punkte | Kriterium | Nachweis |
|---|---|---|---|
| A | 30 | Gemeinsame Prüfungen in jeder Ansicht: 1280 und 390 px ohne seitliches Scrollen, keine Schrift unter 11 px, Kontrast nach WCAG AA in fünf Themes hell und dunkel, kein Fehler-, Teil-, Offline- oder Rechte-Zustand beim normalen Laden, Bedienelemente mit Namen (4.1.2), sichtbarer Fokus (2.4.7), Feldränder (1.4.11), eindeutige IDs, Überschrift, erreichbar über Strg+K | `test_ap16_ux_browser::test_every_view_width_font_contrast_and_states`, `test_ap20_shell_browser::test_wcag_checks_in_every_view`, `::test_ctrl_k_commands_reach_every_view` (Stichproben; vollständig über `VIEW_NAMES`, geprüft in `tests/test_ap17_ux_score.py`); die Zustandsanzeige (`zustand.js`) selbst mit `test_ap16_ux_browser::test_states_loading_error_partial_offline_stale` |
| B | 20 | Mindestens eine eigene Browser-Testdatei ruft die Ansicht auf (außer den gemeinsamen aus A) | automatisch gezählt, Spalte „Dateien“ |
| C | 10 | Drei oder mehr eigene Browser-Testdateien | automatisch gezählt |
| D | 20 | Eine Testmethode öffnet die Ansicht, bedient sie mit der Tastatur und prüft danach den Fokus | Spalte „Tastatur“ |
| E | 10 | Mit Massendaten gemessen (5.000 Firmen, Seiten, Zeichenzeit) | `test_ap20_shell_browser::test_5000_companies_in_pages_with_filter_sidebar` |
| F | 10 | Visuelle Regression (Bildvergleich gegen eine Vorlage) | noch keine – für keine Ansicht vergeben |

Die Kriterien gelten ganz oder gar nicht. Teilpunkte gibt es nicht. Die Zählung bei B und C ist grob: Eine Datei zählt, sobald sie die
Ansicht über `switchView`, ihre Adresse oder ihren Namen aufruft. Wie tief sie dort prüft, misst B nicht. Dafür gibt es D.

## Bewertung

Durchschnitt: **59** von 100. Höchstwert heute: 90, weil F noch für keine Ansicht erfüllt ist.

| Ansicht | Bezeichnung | A | B | C | D | E | F | Summe | Dateien | Tastatur |
|---|---|---|---|---|---|---|---|---|---|---|
| `dashboard` | Heute | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 18 | – |
| `tasks` | Heute · Aufgaben | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 3 | – |
| `workspace` | Heute · Kontakt & Termine | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 5 | – |
| `sichten` | Finden · Sichten | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 2 | – |
| `finder` | Finden · Neue Suche | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 5 | – |
| `datacheck` | Finden · Import | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 5 | – |
| `center` | Finden · Recherche | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 2 | – |
| `research` | Finden · URL-Recherche | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 2 | – |
| `scoring` | Finden · Website-Scoring | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 5 | – |
| `signals` | Finden · Kaufsignale | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 3 | – |
| `report` | Finden · Bericht | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 1 | – |
| `workbench` | Finden · Arbeitsplatz | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 1 | – |
| `signalmonitor` | Finden · Signalverlauf | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 1 | – |
| `geo` | Finden · Karte | 30 | 20 | 0 | 20 | 0 | 0 | **70** | 1 | `test_u4_ansichten_browser::test_workbench_signals_map_kpis` |
| `leads` | Firmen · Liste | 30 | 20 | 10 | 20 | 10 | 0 | **90** | 30 | `test_ap16_ux_browser::test_quick_view_beside_list_and_keyboard_only_to_file` |
| `contacts` | Firmen · Kontakte | 30 | 20 | 0 | 20 | 0 | 0 | **70** | 1 | `test_ap17_explorer_browser::test_contact_explorer` |
| `pipeline` | Firmen · Pipeline | 30 | 20 | 10 | 20 | 0 | 0 | **80** | 4 | `test_ap20_shell_browser::test_quick_view_beside_pipeline` |
| `compare` | Firmen · Vergleich | 30 | 20 | 0 | 20 | 0 | 0 | **70** | 1 | `test_ap17_explorer_browser::test_company_compare` |
| `watchlists` | Firmen · Listen | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 1 | – |
| `quality` | Firmen · Datenpflege | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 5 | – |
| `quotes` | Angebote | 30 | 20 | 10 | 20 | 0 | 0 | **80** | 27 | `test_ui_angebote_browser::test_list_editor_workplace_and_tabs` |
| `orders` | Angebote · Aufträge | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 3 | – |
| `insights` | Angebote · Auswertung | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 3 | – |
| `kpis` | Angebote · Kennzahlen | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 1 | – |
| `accounting` | Abrechnen · Rechnungen | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 7 | – |
| `expenses` | Abrechnen · Ausgaben | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 2 | – |
| `revenue` | Abrechnen · Auswertung | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 1 | – |
| `tax` | Abrechnen · Steuer & Export | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 2 | – |
| `settings` | Einstellungen | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 17 | – |
| `studio` | Einstellungen · KI-Studio | 30 | 20 | 0 | 0 | 0 | 0 | **50** | 2 | – |
| `playbook` | Einstellungen · Hilfe | 30 | 20 | 10 | 0 | 0 | 0 | **60** | 3 | – |

## Restschwächen

- **Keine visuelle Regression (F).** Es gibt keine Bildvergleiche. Verschobene Abstände oder Farben fallen nur auf, wenn sie Kontrast,
  Schriftgröße oder Breite verletzen.
- **Tastaturbedienung ist nur für 6 von 31 Ansichten einzeln belegt** (Firmenliste, Kontakte, Pipeline, Vergleich, Angebote, Karte).
  In Finden, Abrechnen, Einstellungen und den Unteransichten von Heute und Angebote prüft ein Test nur die gemeinsamen Punkte aus A,
  aber keinen Tastaturweg durch die Fachfunktion.
- **Alle sieben Zustände sind nur in der Firmenliste vollständig durchgespielt** (Laden, Leer, Teil, Fehler, Offline, Rechte,
  Veraltet). Kontakte zeigen zusätzlich Fehler und Rechte im Browser-Test. Die übrigen Ansichten nutzen dieselbe Anzeige
  (`zustand.js`), doch für sie ist nur belegt, dass beim normalen Laden kein Fehlerzustand erscheint.
- **Massendaten nur in der Firmenliste.** Kontakte, Pipeline, Vergleich und Rechnungen sind nicht mit großen Beständen gemessen.
  Der Contact Explorer liefert höchstens 2.000 Personen je Liste und weist darauf hin.
- **Dünn abgesichert** (50 Punkte, ein bis zwei eigene Testdateien, kein Tastaturnachweis): Heute · Aufgaben, Sichten,
  Recherche, URL-Recherche, Kaufsignale, Bericht, Ausgaben, Abrechnen · Auswertung, Steuer & Export, KI-Studio, Arbeitsplatz,
  Signalverlauf, Listen, Kennzahlen.
- **Neue Ansichten haben je nur eine eigene Testdatei.** Kontakte, Vergleich und die fünf Arbeitsansichten aus 2.0.0-dev102
  (Arbeitsplatz, Signalverlauf, Karte, Listen, Kennzahlen) haben deshalb C nicht erfüllt. Den Tastaturweg (D) belegt von den fünf
  nur die Karte (Ort per Tab und Enter wählen, Fokus bleibt am Punkt). Der Listenablauf prüft Escape und Fokus im Auswahlfeld
  „Zur Liste“, das aber in der Firmenliste geöffnet wird – darum ohne D für „Listen“.

## Aktualisieren

Kommt eine Ansicht hinzu oder ändert sich ein Test, schlägt `tests/test_ap17_ux_score.py` fehl. Dann die Zeile hier anpassen.
Die Zahl der Dateien und B/C liefert `own_files()` aus diesem Test. Einen Punkt erst vergeben, wenn der Nachweis im Repository steht.
