# Bekannte Einschränkungen (Stand 2.0.0-dev110)

Angriffsflächen (AP22, dev101): Markdown-Exporte entschärfen fremden Text (eine Zeile; `<`, `[`, `]`, `\` und `|` maskiert). Andere Markdown-Zeichen wie `*`, `_` oder Backticks bleiben wirksam und können die Darstellung eines Werts verändern, aber keinen Link, kein HTML und keine neue Zeile erzeugen. Adressen im Text (etwa die Quelle eines Belegs) können Markdown-Programme weiterhin als Link anzeigen. Beim Zusammenführen zweier Firmen gewinnt jetzt die Sperre: Ist eine der beiden gesperrt, ist es danach auch die behaltene; eine bewusst andere Entscheidung geht nur über die Sperrliste. Speicher auf Modulebene und Thread-Starts sind per Quelltextprüfung eingeordnet; Speicher in Klassen oder Funktionen erfasst diese Prüfung nicht. Die unabhängige Nachprüfung (R6.10, E7) steht aus.

Eigene Lizenzen und HVD-Adapter (AP18, dev100): Es ist noch kein Lizenzanbieter eingetragen. Ein Anbieter braucht die Prüfung seiner Bedingungen und die Freigabe des Eigentümers (E2). Bis dahin ruft der Lizenz-Anschluss nichts ab. Auf einem Server ohne Passwortspeicher gilt ein Schlüssel nur bis zum Neustart. Die HVD-Schnittstelle des Registerportals ist nicht live. Der Adapter ist aus, und seine Feldzuordnung folgt den Attributnamen der Durchführungsverordnung (EU) 2023/138. Sie ist eine Annahme, bis die Spezifikation vorliegt. [Anleitung](LIZENZ_ANSCHLUSS.md)

Der Vergleich der Firmenrecherche verwendet veröffentlichte Firmen- und Branchenwebsites. Eine passende Verzeichnisdomain und Textbelege für Name und Funktion sind technische Prüfkriterien. Die unabhängige Bestätigung des Rechtsträgers und der aktuellen Rolle steht aus. [Messaufbau und Ergebnisse](bench/research/TREFFERQUALITAET_DEV98.md)

Die Impressumsregeln von dev99 wurden an erfundenen Schreibweisen entwickelt. Namen ganz in Großbuchstaben („MAX PROBST“) werden weiterhin nicht erkannt. Die Wirkung auf echte Firmen ist erst nach einer erneuten Wiedergabe oder einem Live-Lauf der 100 Firmen bekannt. Die Wiedergabe misst nur den Rollengewinn, weil neue Abrufwege (www, AIA) keine gespeicherten Antworten haben. [Messung](bench/research/RECHERCHEQUALITAET_DEV99.md)

Bei XRechnungen prüft SignalDesk fehlende Angaben bereits im Entwurf. Historische Rechnungen verwenden die bei der Festschreibung gespeicherten Verkäuferangaben. Die Postaufgabe erfordert eine manuelle Bestätigung. Sie belegt die Aufgabe zur Post. Eine Empfangsbestätigung wird separat erbracht.

**Ergänzung für 2.0.0-dev1:** Eine übereinstimmende Registernummer ohne Vergleich des Registergerichts gilt nur noch als Vorschlag. Die folgenden Aussagen dokumentieren den früheren Stand. Der aktuelle Entwicklungsstand und offene Prüfungen stehen in `V2_ENTWICKLUNGSSTAND.md` und `UEBERGABE_FABLE.md`.

Der Masterplan verlangt für Sprint 6 „dokumentierte offene Einschränkungen“. Diese Liste nennt sie ehrlich, mit Grund und
Ausweg. Sie wird mit jeder Version aktualisiert.

## Installation und Betrieb
- **Python muss vorhanden sein.** Die Startdatei findet Python 3.11 oder neuer (geprüft bis 3.14; 3.10 wird seit 2.0.0-dev75 mit klarer Meldung abgewiesen) und bietet unter Windows die Installation über winget an. Ein eigenständiges Paket mit eingebautem Python (z. B. PyInstaller) gibt es nicht.
  - Grund: Größe, Virenscanner-Fehlalarme bei gepackten Programmen, und Updates wären schwerer.
- **Chromium ist nicht über Prüfsummen gesperrt.** Die Python-Pakete stehen mit festen Versionen und Prüfsummen in `requirements-lock-*.txt`. Chromium für die Browser-Prüfung lädt dagegen `playwright install chromium` beim ersten Start. Playwright prüft diesen Download selbst; er braucht aber Internet, auch beim Offline-Paket.
  - Ausweg: Variante „basis“. Website-Recherche per HTTP funktioniert ohne Browser.
- **Nicht signiert:** Startdateien und ZIP tragen keine Signatur. Windows SmartScreen bzw. macOS Gatekeeper fragen beim ersten Start nach.
  - Ausweg: die Prüfsumme `SignalDesk-<version>.zip.sha256` vergleichen.
- **Nur x64 geprüft:** Windows on ARM und Linux auf ARM sind nicht in der automatischen Prüfung. Die Lockdateien enthalten zwar die Prüfsummen aller Plattformen, aber ungetestet.
- **macOS wird nicht automatisch geprüft.** Die Startdatei `.command` gibt es; Installation und Tests laufen in der CI nur unter Windows und Linux.
- **Einzelplatz:** Eine SQLite-Datei je Nutzer. Team-Betrieb mit Login ist vorbereitet (v1.8), aber nur hinter einem TLS-Proxy und ohne gleichzeitige Bearbeitung derselben Datensätze. Mandantenfähigkeit (PostgreSQL, Worker getrennt) ist laut Plan erst nach diesem Sprint dran.

## Sicherung und Wiederherstellung
- **Sicherungen liegen neben der Datenbank** (`backups/`). Gegen Festplattenausfall hilft nur eine zusätzliche Kopie auf einem anderen Datenträger. Darauf weist SignalDesk nach jeder Sicherung hin.
- **Wiederherstellen verweigert ältere Stände mit fehlenden festgeschriebenen Rechnungen (GoBD).**
  - Das ist Absicht. Ausweg: eine neuere Sicherung wählen.
  - Bei einer beschädigten aktuellen Datenbank greift die Sperre nicht, weil nichts mehr lesbar ist.
- **Verschlüsselte Sicherungen** (`.sdenc`) lassen sich nur mit der Variante „team“ (Paket `cryptography`) und dem Passwort zurückholen. Ohne Passwort ist die Sicherung verloren.

## Daten und Recherche
- **Alle Tests laufen mit fiktiven Websites und Attrappen der Quellen.** Die Live-Schnittstellen wurden zuletzt mit v1.14 geprüft. Formatänderungen der Quellen fallen erst im „Quellen-Check“ oder beim Nutzer auf.
- **Website-Vorschläge ohne Registernummer-Treffer brauchen deine Bestätigung** (Empfehlung A). Erst danach werden Firmendaten automatisch übertragen.
  - Ab v1.19 geht das in der Firmenakte, auch nach der Übernahme.
- **Impressumserkennung:** In 33 kuratierten Testseiten stimmen 100 % der Felder. Bei echten Seiten mit ungewöhnlichem Aufbau (Bild statt Text, nur per JavaScript, mehrere Firmen) bleiben Felder leer und werden als Grund angezeigt; erfunden wird nichts.
- **Wikidata** hat keinen Offline-Ersatz. Für GLEIF gibt es den lokalen Katalog (v1.17), für OpenStreetMap den lokalen Auszug (2.0.0-dev7, siehe `OPENSTREETMAP_LOKAL.md`).
- **Dubletten-Abgleich:** Bei sehr häufigen Namensanfängen (z. B. „Autohaus …“) werden riesige Vergleichsgruppen übersprungen, solange eine genauere passt. Tippfehler im ersten Wort solcher Namen können dann unerkannt bleiben und erscheinen als zwei Einträge.

## Offline-Modus
- Der Offline-Modus verhindert Abrufe durch SignalDesk. Er ist **keine Firewall**: Andere Programme und der Browser des Nutzers gehen weiter ins Netz.
- Die lokale KI (Ollama auf 127.0.0.1) bleibt erlaubt.

## Kundenbewertung und Erreichbarkeit (2.0.0-dev2)
- **Die Bewertung ist ein Raster, keine Vorhersage.** Gewichte und Schwellen (A ab 70, B ab 45 Punkten) sind gesetzt, nicht aus echten Abschlüssen abgeleitet. Erst mit genug gewonnenen und verlorenen Chancen lässt sich prüfen, ob A-Firmen wirklich häufiger Kunden werden.
- **Branche oft nur geschätzt:** Ohne Angabe aus der Firmensuche wird die Branche aus dem Firmennamen abgeleitet. „Müller GmbH“ bleibt „unbekannt“.
- **Entfernung ist Luftlinie** zwischen den Gemeinden laut Ortsverzeichnis, keine Fahrzeit.
- **Geschäftszeiten der Firmen fehlen.** Der nächste Anrufversuch richtet sich nur nach den eigenen bisherigen Versuchen.
- **Zeitfenster eines Versuchs** ist die Uhrzeit des Eintrags, wenn du nichts anderes wählst. Wer abends nachträgt, sollte die Uhrzeit auswählen.
- **Ältere verlorene Leads** haben keinen Verlustgrund und erscheinen in der Übersicht als „ohne Grund“.

## Eigene Erreichbarkeit und Auslastung (2.0.0-dev3)
- **Kein Kalenderabgleich.** Terminvorschläge kennen nur deine eingestellten Zeiten und die in SignalDesk eingetragenen Termine. Private oder externe Termine musst du selbst ausschließen.
- **Keine Telefonanbindung.** Verpasste Anrufe trägst du selbst ein; SignalDesk liest keine Anrufliste.
- **Auslastung** rechnet mit verbleibenden Stunden, sobald du Zeiten erfasst (seit 2.0.0-dev5). Aufträge ohne erfasste Zeiten zählen weiter 8 Wochen lang mit der vollen Kalkulation und fallen danach heraus.
- **Feiertage** kennt SignalDesk nicht. Trag sie als Abwesenheit ein, sonst fallen Fristen und Terminvorschläge darauf.
- **Einträge im Eingang** können Namen und Telefonnummern enthalten. Erledigte Einträge werden nach der eingestellten Frist (Vorgabe 90 Tage) anonymisiert. Offene Einträge bleiben unbegrenzt stehen – bitte erledigen oder löschen.
- **Die Kontaktliste** zeigt nur Firmen in den Phasen Qualifiziert, Kontakt geprüft und Rückmeldung. Firmen in der Recherche erscheinen erst nach der Übergabe.

## Nachkalkulation (2.0.0-dev5)
- **Zeiten trägst du von Hand ein.** Es gibt keine Stoppuhr und keinen Import aus einer Zeiterfassung.
- **Je Auftrag, nicht je Leistung.** Welche Position eines Angebots länger gedauert hat, wird nicht unterschieden.
- **Aufträge ohne kalkulierte Stunden** (z. B. sehr alte Angebote) zeigen nur die erfassten Stunden, kein Soll/Ist.
- **Der Lernwert** („im Mittel X % mehr Zeit“) erscheint erst ab drei abgeschlossenen Aufträgen und bleibt bei wenigen Aufträgen eine grobe Zahl.
- **Zeiteinträge sind keine Buchhaltungsbelege** und nicht festgeschrieben; sie lassen sich ändern, solange der Auftrag offen ist.

## Firmensuche (Praxistest 70191, 2.0.0-dev6)
- **Handwerksbetriebe findet die Suche derzeit kaum** (1 von 56 in PLZ 70191). GLEIF enthält fast nur Kapitalgesellschaften mit LEI; OpenStreetMap ist die einzige Handwerksquelle und war am Testtag nicht verlässlich erreichbar. Einzelheiten: `PRAXISTEST_70191.md`.
- **Betriebe ohne Rechtsform im Namen** sind seit 2.0.0-dev9 standardmäßig dabei und gekennzeichnet (Entscheidung des Eigentümers, um die Zielgruppe zu vergrößern). Der Firmenname kann ein Personenname sein; für solche Leads gelten die Pflichten für personenbezogene Daten (Zweck, Information nach Art. 14 DSGVO, Löschfristen) besonders. SignalDesk kennzeichnet sie und legt seit 2.0.0-dev10 je Lead einen Nachweis mit Löschfrist (2 Jahre) und Art.-14-Hinweistext an. Ob die Rechtsgrundlage im Einzelfall trägt, prüft SignalDesk nicht. Abgelaufene Fristen werden angezeigt, gelöscht wird erst nach deiner Bestätigung.
- **PLZ-genaue Suche** gilt nur für „PLZ + nur dieser Ort“. Einträge ohne PLZ-Angabe aus GLEIF und Wikidata fallen dabei heraus; bei OpenStreetMap zählt das abgefragte PLZ-Gebiet.
- **Bei rund zwei Dritteln der GLEIF-Treffer bleibt die Branche unbekannt**, weil sie aus dem Firmennamen geschätzt wird.

## OpenStreetMap manuell (2.0.0-dev7)
- **Ohne eingelesene Datei liefert OpenStreetMap keine Treffer**, solange „online abfragen“ nicht angekreuzt ist. Das ist Absicht.
- **Der lokale Bestand veraltet.** Er ist so aktuell wie die eingelesene Datei.
- **Nicht an einem echten Geofabrik-Auszug geprüft** – der Download war in der Testumgebung nicht möglich. Geprüft gegen Dateien des offiziellen Werkzeugs `osmium`. PBF-Dateien mit anderer Kompression als zlib werden mit klarer Meldung abgelehnt.
- Weitere Grenzen (geschätzte PLZ, Lage der Gebäudeumrisse, ungeprüfte Öffnungszeiten) stehen in `OPENSTREETMAP_LOKAL.md`.

## Darstellung (2.0.0-dev11)

- Die Darstellung gilt für die ganze Installation, nicht je Nutzer: Im Team-Betrieb sehen alle dasselbe Theme. „Klassisch“ ist nicht pixelgleich mit dem Stand davor; Grautöne und Linien sind leicht vereinheitlicht, graue Nebentexte für bessere Lesbarkeit etwas dunkler. Durchscheinende Schatten sind im Dunkelmodus kaum sichtbar. Ausdrucke bleiben hell. Die Dichte „Kompakt“ blendet die Erklärtexte unter den Seitenüberschriften aus. Ohne Unterstützung für `color-mix()` (Browser vor etwa 2023) ist die Kopfleiste deckend statt leicht durchscheinend.

## Designsystem „Professionell“ (2.0.0-dev72, UX-Programm U2)

- **Nur für neue Installationen Standard.** Eine gespeicherte Wahl (z. B. „Klassisch“) bleibt; „Professionell“ lässt sich unter Einstellungen → Darstellung wählen.
- **Nicht vollständig umgesetzt (U2 „teilweise“):** Im Stylesheet stehen noch 47 Regeln mit 9–10 px Schrift, Radien von 7–12 px und 40 px sowie 22 Schatten als feste Werte. Das Theme setzt Grundschrift (13 px), Radius (6 px) für Bedienelemente, Karten und Pillen sowie Tabellenzeilen über Tokens; Altwerte an anderen Stellen bleiben, bis sie einzeln umgestellt und angesehen sind.
- **„13/16“ ausgelegt als** 13 px Grundschrift und 16 px Zeilenhöhe in Tabellenzellen; Fließtext hat Zeilenhöhe 1,45. Tabellenzeilen 32/40/52 px sind Mindesthöhen – zweizeilige Zellen (Name und Branche) werden höher.
- **Schriften nur Zeichensatz „latin“** (Fontsource 5.3.0; enthält ä, ö, ü, ß). Andere Schriftsysteme fallen auf die Systemschrift zurück.
- **Der im Auftrag genannte Explorer-Designprompt liegt nicht vor.** Visuelle Vorgaben stammen nur aus dem Auftrag selbst; Ansichten werden nicht gegen ein Zielbild geprüft.
- **Keine visuelle Regression mit Bildvergleich** und keine automatische WCAG-Prüfung; Kontraste werden je Theme aus den Tokens berechnet (`tests/test_v2_appearance.py`), Bildschirmfotos werden von Hand angesehen.

## Registerdokumente und Konzernbeziehungen (2.0.0-dev73, R3.3/R3.4)

- Registerdokumente lädst du selbst hoch; SignalDesk ruft keine Registerportale ab. Gespeichert werden nur Prüfsumme, Art, Seitenzahl
  und die belegten Angaben – nicht die Datei. Zum erneuten Nachsehen die Datei selbst aufbewahren.
- Vorgeschlagen werden nur Registergericht, Registernummer, Firmenname (mit Rechtsform, nach „Firma:“ bzw. im XML-Element „firma“/
  „bezeichnung“), USt-IdNr. und LEI (je mit Prüfziffer). Personen, Kapital und Gegenstand werden nicht übernommen.
- Gesellschafter (seit 2.0.0-dev76, AP03): Nur aus einem Dokument, das „Gesellschafterliste“ enthält, und nur eine Gesellschaft mit
  Rechtsform, Registernummer und **mehr als 50 %** laut Liste wird Mutter-Hypothese im Organisationsgraphen (mit Seite, nie
  automatisch bestätigt). Ohne Prozentangabe (z. B. Listen vor 2017) oder mit höchstens 50 % gibt es nur einen Hinweis. Die erste
  Registernummer im Dokument gilt als die Gesellschaft selbst. Persönlich haftende Gesellschafter im Registerauszug und Gesellschafter
  ohne Registernummer (auch ausländische) werden nicht erkannt; natürliche Personen werden weder gespeichert noch genannt.
- PDF-Text (seit 2.0.0-dev76, R3.2): eingebettete Schriften mit ToUnicode-Tabelle (Type0/Identity-H, TrueType- und Type1-Untermengen),
  Hex-Strings und Zeichen-für-Zeichen-Satz werden gelesen; geprüft an PDFs aus Chromium und LibreOffice. **Nicht** gelesen werden:
  Text in Formular-XObjects (Operator „Do“), Type3-Schriften, Schriften ohne ToUnicode mit eigener Kodierung (/Differences oder
  Glyphennummern – dann Hinweis statt geratenem Text), gescannte Seiten (keine Texterkennung) und Formularfelder. Tabellen werden als
  Text gelesen (Zellen einer Grundlinie bilden eine Zeile, umbrochene Zellen mehrere); eine Tabellenerkennung (pdfplumber) brachte in
  der Messung keinen Zusatznutzen und ist bewusst nicht eingebaut.
- Konzernbeziehungen kommen nur aus dem lokalen GLEIF-Katalog: zuerst LEI-CDF (Level 1), dann RR-CDF und Reporting Exceptions laden.
  Gespeichert werden nur Beziehungen von Firmen im Level-1-Katalog; eine Mutter außerhalb des Katalogs erscheint nur mit ihrer LEI.
  Die Spaltennamen sind an der echten Golden Copy vom 09.12.2026 geprüft (2.0.0-dev89, `docs/bench/ap03-gleif-golden-copy.json`).
  Ändert GLEIF das Format erneut, zeigt `python tools/make_gleif_sample.py --check <Dateien>` die fehlenden Spalten. Delta-Dateien
  und die Golden Copy anderer Länder sind nicht an echten Dateien geprüft.
- „Mutter“ heißt gemeldete Konsolidierung im Konzernabschluss, nicht Eigentum oder Weisungsrecht. In den Organisationsgraphen gelangen
  die Meldungen als Hypothesen (2.0.0-dev74, R4).

## Eingabeschutz und Bewertung (2.0.0-dev13)

- Der Schutz ungespeicherter Eingaben gilt im Lead-Dialog (Stammdaten, Aktivitätsprotokoll, Bedarfsanalyse, neue Ansprechperson). Andere Formulare – etwa Angebots- oder Rechnungseditor – haben ihn noch nicht.
- Zurückgehaltene Eingaben liegen nur im Arbeitsspeicher des Browserfensters. Nach einem Neuladen sind sie weg; der Browser warnt vorher.
- Die Passung ersetzt in Liste und Pipeline die alte Punktzahl. Der alte Lead-Fit wird weiter berechnet und ist unter „Stammdaten“ eingeklappt sichtbar; die Recherchepriorität unter „Firmen-Berichte“ ist ein eigener Wert und wird mit der neuen Navigation eingeordnet.
- Bestehende Firmen behalten Branche und Leistung, auch wenn diese früher automatisch vorbelegt wurden (z. B. „Conversion- & Web-Sprint“ bei übernommenen Suchtreffern). Das lässt sich unter „Stammdaten“ auf „noch keine Leistung gewählt“ zurücksetzen.

## Navigation und Adressen (2.0.0-dev14)

- Adressen gelten innerhalb einer SignalDesk-Installation; eine kopierte Adresse öffnet beim Empfänger nur dann dieselbe Firma, wenn er dieselbe Datenbank hat.
- Adressen gibt es für Ansichten, Firmen, Einstellungsabschnitte und die Filter der Firmenliste. Filter anderer Listen (Pipeline, Recherche, Buchhaltung) stehen noch nicht in der Adresse.
- Ein Firmen-Bericht hat noch keine eigene Adresse; nach dem Neuladen erscheint die Übersicht der Berichte.
- Die Firmenakte bleibt ein Dialog über der Liste. Ob sie eine eigene Seite wird, ist noch offen (Review U04).

## Fokusliste, Einstieg und Arbeitsansichten (2.0.0-dev15)

- Die Fokusliste ordnet nach festen Regeln (überfällige Zusagen, Termine, heute Zugesagtes, Nachfassen, dann neue Akquise). Externe Verpflichtungen außerhalb von SignalDesk kennt sie nicht; „nichts fällig“ heißt nur, dass in SignalDesk nichts fällig ist.
- „Letzter Kontakt“ zählt dokumentierte Gespräche, Anfragen, Angebote, Einwände, Abschlüsse, Anrufe und erledigte Termine – keine internen Notizen und keine E-Mails, die nicht in SignalDesk protokolliert wurden.
- Gespeicherte Ansichten gelten für die ganze Installation (wie die Darstellung). Die Wahl zusätzlicher Spalten merkt sich nur der jeweilige Browser.
- Stapelaktionen auf gefilterten Firmen (Review U09) gibt es noch nicht.
- „Erste Schritte“ prüft, ob Preise, Zielkunden (Region und Branche) und Zeiten gespeichert sind – nicht, ob die Werte stimmen.

## Zentraler Leistungskatalog (2.0.0-dev16)

- In den Einstellungen änderbar sind Aufwand, enthaltene Fremdkosten, fester Preis und Korrekturschleifen je Leistung. Titel, Beschreibungen, Ausschlüsse und die Zusammenstellung der Vorlagen stehen im Code; eigene Leistungen anlegen oder Leistungen ausblenden geht noch nicht.
- Die früheren Paketpreise weichen von den Baukastenpreisen ab (siehe `LEISTUNGSKATALOG.md`). Seit dev16 gilt überall der Baukastenpreis – ob er deinen tatsächlichen Preisen entspricht, prüfst du selbst.
- Ein leeres Feld „Korrekturschleifen“ heißt „Startwert“. Wo der Katalog einen Startwert hat (Logo, Texte), lässt sich „nicht festgelegt“ nicht wählen – nur eine Zahl ab 0.
- „Vor dem Versand klären“ ist eine Erinnerung ohne Abhaken; was geklärt wurde, wird nicht gespeichert (folgt mit den Briefings, M14).
- Paketempfehlungen und Website-Bewertung verweisen auf Vorlagen, nicht auf einzelne Leistungen; die Verbindung Befund → Leistung ist M32.
- (bis dev16) Der Hinweis „Dieses Dokument ist ein Angebotsentwurf“ stand in jedem Kundenexport – seit dev17 gibt es die freigegebene Versandfassung.

## Versandfassung, Versand, Zusage, Projektstart (2.0.0-dev17)

- Die Versandfassung ist ein Markdown-Dokument. Ein gestaltetes PDF in deinem Erscheinungsbild erstellst du weiterhin außerhalb von SignalDesk; die Stand-Kennung im Dateinamen hilft, Mail, PDF und gespeicherten Stand zuzuordnen.
- Die vier Prüfpunkte vor der Freigabe sind Selbstauskünfte; SignalDesk prüft automatisch nur Steuerstatus, Bedarf, Kontaktsperre, Bindefrist und interne Werte im Dokument.
- Ein freigegebenes Angebot lässt sich nicht mehr ändern. Für eine geänderte Fassung erstellst du ein neues Angebot; eine Revision mit sichtbarem Vorgänger ist M15.
- Dokumentierter Versand, Zusage oder Absage lassen sich nicht zurücknehmen. Bei einem Irrtum: Notiz in der Firmenakte und ggf. ein neues Angebot.
- Die Wiedervorlage nach dem Versand ist weiterhin fest auf 7 Kalendertage gesetzt (M16).
- Startaufgaben sind gewöhnliche Aufgaben mit Angebotsnummer im Titel; einen Projektstatus („wartet auf …“, „bereit“) und einen Projektkompass gibt es noch nicht (M38).
- Ältere, bereits als versendet oder angenommen markierte Angebote zeigen „vor 2.0.0-dev17, ohne Stand“; sie lassen sich nachträglich freigeben.
- Die Profilnähe der Website-Bewertung (Branche, Größe, Leistungsbezug) ist eine andere Zahl als die Passung A/B/C der Firmenakte. Beide bleiben bewusst getrennt.

## Verkaufschancen je Firma, Teil 1 (2.0.0-dev18)

- (bis dev18) Bedarfsanalyse und Freigabe galten für die ganze Firma – seit dev19 je Chance.
- (bis dev18) Pipeline und Heute zeigten nur Firmen – seit dev19 auch einzelne Chancen; die Firmenliste zeigt weiterhin Firmen.
- Paketempfehlungen, Website-Bewertung und Firmen-Bericht beziehen sich auf die Firma, nicht auf eine Chance.
- Eine automatisch mit dem ersten Angebot entstandene Chance hebt die Firmenphase mindestens auf „Rückmeldung“.
- Firmentermine ohne Chance bleiben möglich, solange keine Chance offen ist. Bei mehreren offenen Chancen muss ein Termin oder Angebot einer Chance zugeordnet werden.
- Aufgaben sind noch keiner Chance zugeordnet; die Startaufgaben nach einer Zusage tragen die Angebotsnummer im Titel.

## Bedarf und Freigabe je Chance, Pipeline und Heute (2.0.0-dev19)

- Die erste Chance einer Firma nutzt weiterhin die Bedarfsanalyse der Firma; ihre Freigabe steht im Überblick der Akte, die Freigabe weiterer Chancen direkt an der Chance.
- Die Freigabe an der Chance nimmt eine Leistung auf; weitere Leistungen ergänzt du im Angebot.
- Paketabgleich („Pakete abgleichen“), Website-Bewertung und Firmen-Bericht beziehen sich weiterhin auf die Firma.
- In der Pipeline lassen sich Chancen-Karten über die Phasenauswahl verschieben, nicht per Ziehen.
- Die Firmenliste und ihre Arbeitsansicht „Heute fällig“ zählen die nächsten Schritte der Firma, nicht die einzelner Chancen; in „Heute“ und der Fokusliste stehen beide.
- Aufgaben sind weiterhin keiner Chance zugeordnet.

## Briefing je Chance (2.0.0-dev20)

- Die Fragen sind feste Vorschläge aus dem Onboarding-Leitfaden und dem Bewertungsmodell; eigene Fragen lassen sich noch nicht ergänzen.
- Unbeantwortete Fragen blockieren die Versandfreigabe nicht, sie erscheinen als Hinweis. Ob ein Angebot ohne vollständiges Briefing verschickt wird, entscheidest du.
- Die Voraussetzungen im Angebot sind auf 1.000 Zeichen begrenzt; lange Briefings werden gekürzt übernommen.
- Antworten sind Arbeitsnotizen. Was davon im Angebot steht, sieht der Kunde – vor dem Übernehmen prüfen, ob eine Angabe dort hingehört.
- Materialien und Zugänge werden nur als Text erfasst (keine Dateiablage, keine Passwortfelder); die Material- und Entscheidungsliste ist M39.

## Angebotsrevisionen (2.0.0-dev21)

- Eine Revision wird immer aus der neuesten Fassung erstellt; Verzweigungen (zwei Revisionen desselben Vorgängers) gibt es bewusst nicht.
- Bei älteren Angeboten (vor dev21) wird der Bauplan aus dem Kundendokument rekonstruiert. Frei geänderte Positionstitel, Anreise-Kilometer und Minuten werden dabei nicht vollständig übernommen – vor dem Speichern prüfen.
- Die Änderungsliste vergleicht Positionen nach Leistung und Titel. Wird eine Position umbenannt, erscheint sie als „entfällt“ und „neu“.

## Optionale Positionen (2.0.0-dev22)

- Eine optionale Position steht mit Preis im Angebot, zählt aber weder zum Festpreis noch zu Laufzeit, Zahlungsplan, Abschlagsrechnung oder Rechnung „voll“. Wählt der Kunde sie, wird das Angebot als Revision mit fest übernommener Position neu gefasst.
- Varianten zur Wahl (Basis/Standard/Erweitert nebeneinander mit eigener Gesamtsumme) gibt es nicht. Abbilden lässt sich das über optionale Positionen oder getrennte Fassungen.
- Mindestens eine Position muss fest im Angebot stehen.
- Interne Stunden, Fremdkosten und der effektive Stundenlohn des Angebots zählen nur feste Positionen; der Hinweis zum Mindestverdienst erscheint weiterhin je Position, auch für optionale.

## Nachfassen von Angeboten (2.0.0-dev23)

- Das Nachfassen mit Frist, Anlass und Ergebnis gilt für versendete Angebote. Nachfassen nach Erstkontakt oder Rückrufen läuft weiter über Anrufprotokoll und Aufgaben.
- Ältere Angebote (vor dev23) haben keine verknüpfte Nachfassaufgabe. Für sie gilt weiterhin die feste Wiedervorlage 7 Tage nach der letzten Änderung.
- Eine Nachfassaufgabe, die in der allgemeinen Aufgabenliste einfach abgehakt wird, hat kein Ergebnis. Das Ergebnis lässt sich nur am Angebot festhalten.
- „Zusage angekündigt“ und „Absage angekündigt“ ändern den Angebotsstatus nicht. Die Entscheidung dokumentierst du weiterhin bewusst am Angebot.
- Längste Frist: 120 Tage. Längere Pausen gehören als Wiedervorlage an die Chance.

## Übergabe und Abnahme (2.0.0-dev24)

- Das Abnahmeprotokoll ist eine Markdown-Datei zum Ausdrucken oder Weiterverarbeiten, kein gestaltetes PDF und keine elektronische Unterschrift.
- Ob eine Abnahme rechtlich wirksam ist (z. B. stillschweigende Abnahme, Fristen nach Werkvertragsrecht), prüft SignalDesk nicht. Die Formulierung im Protokoll ist ein Vorschlag, keine Rechtsberatung.
- Die Schlussrechnung wird nicht automatisch erstellt; SignalDesk weist nur darauf hin, wenn der Zahlungsplan „nach Abnahme“ vorsieht.
- Dokumentierte Übergaben und Abnahmen lassen sich nicht zurücknehmen. Nach der Abnahme bleiben Liefergegenstände und Kriterien unverändert; neue Arbeit ist ein Restpunkt oder ein Zusatzauftrag.
- Liefergegenstände kommen aus den Katalogtexten des Angebots. Bei älteren Angeboten ohne diese Angaben werden die festen Positionen übernommen.

## Zusatzaufträge (2.0.0-dev25)

- Ein Zusatzauftrag ergänzt einen angenommenen Auftrag. Weniger Leistung oder ein Teilstorno nach der Zusage bildet SignalDesk nicht ab; das bitte als Notiz festhalten und bei der Rechnung berücksichtigen.
- Jeder angenommene Zusatzauftrag hat eigene Übergabe, Abnahme, Nachkalkulation und Rechnung. Eine gemeinsame Schlussrechnung über Auftrag und Zusatzaufträge gibt es nicht.
- Zusatzaufträge zu Zusatzaufträgen gibt es nicht: Sie beziehen sich immer auf den ursprünglichen Auftrag.
- Vor der Zusage wird ein Angebot überarbeitet, nicht ergänzt.

## Bestandskunden und Betreuung (2.0.0-dev26)

- Betreuung sind die monatlichen Positionen eines angenommenen Angebots. Beginn ist das Datum der Zusage; du kannst ihn anpassen, solange kein abgerechneter Monat herausfällt.
- Abgerechnet wird je Kalendermonat, immer der volle Monatsbetrag. Anteilige Monate, Quartals- oder Jahresabrechnung und automatische Preisanpassungen gibt es nicht.
- Eine Preisänderung der laufenden Betreuung ist ein neues Angebot (bzw. Zusatzauftrag). Die alte Betreuung bitte zum Stichtag beenden.
- Monatsrechnungen aus der Zeit vor dev26 haben keinen Leistungszeitraum. Für die offenen Monate zählen sie deshalb nicht; bitte die Laufzeit so setzen, dass bereits abgerechnete Monate davor liegen.
- Rechnungen entstehen weiterhin nur als Entwurf auf deinen Klick; „Heute“ erinnert an nicht abgerechnete Monate.

## Zeiten je Leistung (2.0.0-dev27)

- Die Zuordnung zu einer Position ist freiwillig. Zeiten ohne Position zählen zum Auftrag, aber nicht zur Auswertung je Leistung.
- Die Aussage je Leistung beruht nur auf abgeschlossenen Aufträgen mit zugeordneten Zeiten. Unter drei Stichproben gibt es keine Aussage; auch drei Aufträge sind eine kleine Stichprobe – die Spanne steht deshalb immer dabei.
- SignalDesk ändert Zeitansätze im Katalog nie selbst. Der Vorschlag verweist auf „Einstellungen → Leistungen & Preise“.
- Ältere Zeiteinträge (vor dev27) haben keine Position.

## Projektkompass (2.0.0-dev28)

- Die Voraussetzungen werden beim ersten Öffnen aus dem Angebot und den offenen Briefing-Punkten der Chance übernommen. Spätere Briefing-Änderungen kommen nicht automatisch nach; bitte selbst ergänzen.
- Materialien werden nur als Text erfasst, nicht als Datei. Es gibt keine Dateiablage.
- Die Erkennung von Zugangsdaten ist eine Schutzregel für typische Eingaben („Passwort:“, „Login =“, Token-Muster), keine Garantie. Bitte grundsätzlich keine Zugangsdaten eintragen.
- Der Startstatus „gestartet“ lässt sich nicht zurücknehmen; offene Punkte bleiben danach sichtbar.

## Nachrichtenvorlagen (2.0.0-dev29)

- Nur die festen Platzhalter sind erlaubt; Bedingungen, Schleifen oder Serienbriefe an mehrere Firmen gibt es nicht.
- Die Anrede „Frau/Herr“ erscheint nur, wenn sie an der Person hinterlegt ist. Titel (Dr., Prof.) werden nicht abgebildet; bei Bedarf den Text der Vorlage anpassen.
- Die Vorschau prüft Sperren der Firma und die Einschränkungen „keine E-Mails“, „nur Post“ und „Widerspruch“ der gewählten Person. Ob eine Nachricht werblich ist und eine Einwilligung braucht, prüfst du weiterhin selbst.
- SignalDesk versendet nichts. Die Endfassung wird kopiert und außerhalb verschickt; der Versand eines Angebots wird wie bisher am Angebot dokumentiert.

## Kurzbericht für den Kunden (2.0.0-dev30)

- Der Bericht übernimmt Beobachtung, Fundstelle und Frage so, wie sie beim Befund stehen. Formulierungen bitte vor der Weitergabe selbst lesen; SignalDesk glättet keine Texte.
- Screenshots werden nicht eingebunden (nur Markdown, kein gestaltetes PDF).
- Höchstens zwölf Befunde je Bericht. Die Einordnung am Ende ist ein Textvorschlag, keine Rechtsberatung.

## Grundlage je Position (2.0.0-dev33)

- Ein Befund belegt eine Position, wenn sein Paketvorschlag diese Leistung enthält (Zuordnung über die Vorlagen des Katalogs). Befunde ohne Paketvorschlag zählen nicht.
- Positionen ohne Grundlage blockieren den Versand nicht; sie erscheinen als Hinweis. Ob du sie begründest, streichst oder bewusst anbietest, entscheidest du.
- Die Grundlage wird beim Öffnen neu berechnet, nicht beim Erstellen gespeichert. Wird ein Befund später verworfen, ändert sich die Anzeige.

## Globale Suche (2.0.0-dev34)

- Durchsucht werden Firmenname, Firmierung, Website, Titel von Chancen, Angebotsnummer und Projekttitel sowie Rechnungsnummern. Personen, Notizen und Gesprächsprotokolle bewusst nicht.
- Die Suche ist eine einfache Teilwort-Suche ohne Tippfehler-Toleranz; je Gruppe höchstens acht Treffer.
- Ein Rechnungstreffer wechselt in die Rechnungsliste; die Rechnung selbst öffnest du dort.

## Hintergrundaufträge (2.0.0-dev35)

- Website-Bewertung, Karriereseiten-Scan (dev35), KI-Analyse, Schnellprüfung und Suche nach öffentlichen Ansprechpartnern (dev36) setzen nach einem Neustart fort. Läufe, die vor dem Update begonnen wurden, werden einmalig als „durch Neustart unterbrochen“ gekennzeichnet. Die Impressum-Sammelprüfung setzt seit dev39 nach einem Neustart automatisch fort – außer du hattest sie pausiert oder SignalDesk ist offline.
- Ein fortgesetzter Schritt beginnt von vorn (die Seite wird erneut gelesen); halbfertige Zwischenergebnisse werden nicht übernommen.

## Hinweise statt Urteile in der Website-Bewertung (2.0.0-dev37)

- Vier Faustregeln (Überschriftenzählung, Zahl der Schriftfamilien, Jahreszahl im Fußbereich, Zahl der Navigationslinks) liefern nur noch Hinweise. Die übrigen Rubriken beruhen auf Messungen (z. B. Ladezeit, defekte Links, Darstellung auf dem Smartphone) und bleiben „auffällig“, wenn die Schwelle überschritten ist – ihre Schwellen sind weiterhin Vorgaben, keine fachlich geprüften Grenzwerte.
- Bewertungen vor dev37 (Version 2.0) und danach (2.1) werden nicht miteinander verglichen; nach einer neuen Bewertung steht der Vergleich wieder zur Verfügung.

## Firmenakte als eigene Seite (2.0.0-dev40)

- Die Akte ersetzt beim Öffnen die aktuelle Ansicht; zwei Akten nebeneinander gibt es nicht.
- Lesezeichen mit der alten Form `?firma=ID` funktionieren weiter und öffnen die Akte als Seite.
- Escape schließt die Akte weiterhin (mit Rückfrage bei ungespeicherten Änderungen).

## Kalender-Abo (2.0.0-dev41)

- Die Abo-Adresse zeigt auf diesen Rechner (127.0.0.1). Kalenderprogramme auf demselben Rechner können sie abonnieren; Web-Kalender im Internet (z. B. Google im Browser) können sie nicht abrufen – dort die .ics-Datei importieren oder später CalDAV nutzen.
- Das Abo ist nur lesend; Änderungen im Kalender kommen nicht zurück.
- Wer die Abo-Adresse kennt, sieht Titel, Firma, Zeit und Ort deiner Termine. Bei Verdacht einen neuen Schlüssel erzeugen.

## Kalender-Abgleich über CalDAV (2.0.0-dev42)

- Geprüft nur gegen einen nachgebauten CalDAV-Server in den Tests, **noch nicht an einem echten Anbieter** (Google, iCloud, mailbox.org, IONOS, Nextcloud …). Abweichungen einzelner Server sind möglich; die Meldungen nennen dann den Status.
- Gebraucht wird die Adresse **eines einzelnen Kalenders**; eine automatische Suche nach Kalendern des Kontos gibt es nicht.
- Nur Anmeldung mit Benutzername und (App-)Passwort. Anbieter, die nur OAuth erlauben, gehen nicht.
- Der Abgleich läuft nur auf Knopfdruck („Jetzt abgleichen“), nicht automatisch. Ist er älter als 24 Stunden, erscheint ein Hinweis.
- Aus dem Kalender werden nur belegte Zeiten der nächsten 60 Tage gelesen. Wiederkehrende Termine (RRULE) zählen nur mit ihrem Eintrag, den der Server liefert – Server, die Wiederholungen nicht auflösen, melden nur das erste Vorkommen.
- Zeitzonen: Angaben mit Zeitzone werden als Ortszeit dieses Rechners verstanden (passend für Termine in Deutschland), UTC-Angaben werden umgerechnet.
- Termine, die im Kalender verschoben werden, kommen nicht in SignalDesk zurück; beim nächsten Abgleich gilt wieder der Stand aus SignalDesk.
- „Merken“ (seit 2.0.0-dev55, SDQ-004) legt das Passwort nur im Passwortspeicher des Betriebssystems ab: Paket `keyring`, falls installiert; sonst unter Windows DPAPI (verschlüsselt, an dein Windows-Konto gebunden, Datei `zugangsdaten.dpapi.json`), unter Linux `secret-tool`. Auf macOS ohne `keyring` und auf Linux ohne Schlüsselbund gibt es kein „merken“ – das Passwort gilt dann bis zum Neustart. Ein Klartext-Eintrag in `zugangsdaten.json` aus früheren Versionen wird in den sicheren Speicher übernommen; ohne sicheren Speicher wird er weiter gelesen, aber nie neu geschrieben, und verschwindet, sobald du das Passwort neu eingibst oder „vergessen“ wählst. Der Windows- und der Linux-Weg sind automatisch getestet (Windows in der CI), der macOS-Schlüsselbund über `keyring` nicht.

## Entwürfe ins Postfach über IMAP (2.0.0-dev43)

- Geprüft nur gegen einen nachgebauten IMAP-Server in den Tests, **noch nicht an einem echten Anbieter**.
- Nur Anmeldung mit Benutzername und (App-)Passwort über SSL (Port 993). STARTTLS (Port 143) und OAuth-only-Anbieter gehen nicht.
- Der Entwürfe-Ordner wird über die Markierung „Drafts“ oder übliche Namen gefunden. Fehlt beides, muss im Mailprogramm einmal ein Entwurf gespeichert werden.
- Der Entwurf ist reiner Text (keine Signatur mit Bild, kein Anhang); das Angebot als PDF im Mailprogramm anhängen.
- Als Empfänger wird nur die geschäftliche E-Mail-Adresse der Firma vorausgefüllt; eine Person als Empfänger trägst du im Mailprogramm ein.
- Ein Entwurf kann mehrfach abgelegt werden (z. B. nach dem Löschen im Mailprogramm); SignalDesk prüft nicht, ob er im Postfach noch liegt.

## Firmensuche mit OpenStreetMap-Auszug (2.0.0-dev44)

- Betriebe ohne Rechtsform im Namen (z. B. „Elektro Müller“) werden nur übernommen, wenn „auch Betriebe ohne Rechtsform“ angehakt ist. Bei Handwerk ist das der größte Teil. Die Ergebniszeile nennt jetzt, wie viele aus welchem Grund ausgefiltert wurden.
- Die Website-Suche läuft nur für übernommene neue Treffer (höchstens 100 je Suche). Ausgefilterte und schon bekannte Betriebe werden nicht gesucht.
- Die Website-Suche rät Domains aus Name und Ort, nutzt seit dev66 zusätzlich die E-Mail-Domain aus OpenStreetMap und prüft das Impressum. Betriebe mit ganz anderem Domainnamen (Abkürzung, Fantasiename) ohne E-Mail-Angabe in der Quelle findet sie nicht – dort hilft nur „Website eintragen“. E-Mail-Domain und Telefon gibt es nur aus OpenStreetMap, nicht aus GLEIF, Wikidata oder TED.
- Der Abgleich über Anschrift und Telefon (dev66) ist nur an fiktiven Firmen geprüft, nicht an deiner Referenzliste gemessen. Der Telefon-Prüfwert ist eine Pseudonymisierung, keine Anonymisierung.
- Firmen-Bericht ohne Website: Ohne gefundene oder bestätigte Website laufen nur Website-Suche und Paketabgleich; die übrigen Schritte stehen auf „übersprungen“.
- Wie viele Betriebe im Auszug eine Website eingetragen haben, hängt von OpenStreetMap ab; im Handwerk ist das oft nur ein kleiner Teil. Das ist noch nicht an deinem Auszug gemessen (M21).

## Recherchepilot – Stichprobe von Hand prüfen (2.0.0-dev45)

- Die Stichprobe kommt aus den **übernommenen** Treffern. Ausgefilterte Betriebe sind nicht darin – wie viele die Suche verpasst, misst sie nicht. Dafür die Gründe in der Ergebniszeile ansehen (dev44).
- Die Quoten sind so gut wie deine Angaben. „unklar“ zählt nirgends mit; unter 30 Angaben je Quote gibt es einen Hinweis.
- „Abdeckung Websites“ heißt: Unter den Zielbetrieben, die laut deiner Prüfung eine Website haben, zeigte SignalDesk die richtige an.

## Fachreview und Kalibrierung (2.0.0-dev46)

- Die Kalibrierung vergleicht dein Urteil mit der automatischen Bewertung. Ob zwei Prüfer untereinander übereinstimmen, wird noch nicht ausgewertet.
- Markiert werden Rubriken unter 70 % Übereinstimmung erst ab 5 Urteilen; darunter ist es nur ein erster Eindruck.
- Ist die automatische Bewertung „unbekannt“ und du urteilst eindeutig, zählt das als Abweichung – das zeigt Lücken der Messung, nicht unbedingt Fehler.
- Abgeschlossene Reviews lassen sich nicht ändern oder löschen; bei einem Irrtum ein neues Review anlegen.

## Erlebnisstudien und „Was du lernst“ (2.0.0-dev47)

- SignalDesk kann nicht prüfen, ob Angaben wirklich von einer Testperson stammen; die Bestätigung je Sitzung ist deine Zusage. Unbestätigte Sitzungen zählen nirgends.
- Kleine Studien (unter 5 Sitzungen) zeigen Probleme, aber keine belastbaren Quoten – das steht jeweils dabei.
- Vorher/Nachher vergleicht verschiedene Testpersonen und nur Studien derselben Firma; Unterschiede können auch an den Personen liegen.
- Die Projektart ist die Leistung mit den meisten kalkulierten Stunden im Angebot – gemischte Aufträge landen nur in einer Gruppe.
- Aussagen in „Was du lernst“ erst ab 3 Fällen; das sind Richtungen, keine gesicherten Zusammenhänge.

## UI-Baukasten und mobile Navigation (2.0.0-dev49)

- Die Bausteine aus [UI_BAUKASTEN.md](UI_BAUKASTEN.md) stehen in style.css bereit, die vorhandenen Ansichten nutzen sie aber noch nicht. Sie werden schrittweise umgestellt (Etappe E, Schritte 2–6); bis dahin sehen die Ansichten aus wie in dev48 und erreichen die Messwerte des Zielbilds nicht.
- Die Schublade mit den sechs Bereichen gibt es nur bis 520 px Breite. Zwischen 521 und 790 px bleibt die schmale Seitenleiste mit Symbolen wie bisher.
- Bei schmaler Breite zeigt die Kopfzeile nur den Bereich (nicht die Ansicht) und „Neuer Lead“ nur als „＋“; die Ansicht steht in den Reitern darunter.
- Geprüft in Chromium (Playwright) bei 390 × 844 und 1280 × 720; auf echten Smartphones und anderen Browsern nicht getestet.

## Firmen und Heute im neuen Aufbau (2.0.0-dev50)

- Nur Rahmen, Firmenliste und Heute sind auf den Baukasten umgestellt. Finden, Pipeline, Datenpflege, Aufgaben, Kontakt & Termine, Angebote, Abrechnen, Einstellungen und die Firmenakte haben noch den alten Aufbau (Schritte 3–6) und dort steht weiter „Lead“ (z. B. „Neuer Lead“ als Titel des Anlegens in der Akte, „Lead gespeichert“).
- „Erledigt“ in „Als Nächstes“ gibt es nur für Aufgaben und Eingänge/Rückrufe – nur dafür hat SignalDesk ein Abhaken. Nächste Schritte einer Firma, Termine und Angebote erledigst du wie bisher in der Akte bzw. im Angebot; dort steht in der Zeile das Ziel („Angebot öffnen“, „Anruf dokumentieren“) oder nichts, wenn die Zeile ohnehin die Akte öffnet.
- „Letzter Kontakt“ ist in der Firmenliste keine Standardspalte mehr, sondern unter „Spalten ▾“ zuschaltbar (gemerkt in diesem Browser).
- Bis 520 px Breite zeigen beide Listen nur Was · Fällig · ›; nächster Schritt, Phase, Passung und „Erledigt“ stehen dann in der Akte bzw. unter „Heute → Aufgaben“.
- Die Klappzeilen auf „Heute“ sind nach jedem Neuladen zu; welche du offen hattest, merkt sich SignalDesk nicht.
- Hell/Dunkel wechselst du nur noch unter Einstellungen → Darstellung (der Umschalter in der Kopfzeile entfiel).
- Geprüft in Chromium (Playwright) bei 1280 × 720 und 390 × 844; nicht auf echten Geräten und nicht in anderen Browsern.

## Finden im neuen Aufbau (2.0.0-dev51)

- Umgestellt sind „Sichten“ und „Neue Suche“. Die Unteransichten von „Analysen“ (Recherche & Berichte, URL-Recherche, Website-Scoring, Kaufsignale, Bericht) und „Import“ haben noch den alten Aufbau; neu ist dort nur die Reiterzeile bzw. der Abschnitt „Firmenliste importieren“. Auch „Einstellungen → Datenquellen“ steht im alten Aufbau der Einstellungen (Umbau in Schritt 5).
- „Sichten“ hat kein „Spalten ▾“ (das Zielbild zeigt es); Adresse, Kontakt und Quellen-Links stehen in der aufgeklappten Zeile. Welche Zeilen aufgeklappt waren, merkt sich SignalDesk nicht über ein Neuladen hinaus.
- Bis 520 px zeigt „Sichten“ nur Firma · Entfernung · ›; Website-Status, Quelle und „Übernehmen“ stehen dann in der aufgeklappten Zeile.
- Die Voreinstellung unter „Wen suchst du?“ wird nicht eigens gespeichert, sondern aus Quellen, „ohne Rechtsform“, Website-Suche und Budget abgelesen. Seit dev51 merkt sich der Browser bei einer gestarteten Suche auch Quellen, „ohne Rechtsform“ und „nur operative“; nach dem Neuladen gelten also die Quellen der letzten Suche, nicht mehr immer alle vier.
- Ob „Finden“ in der Seitenleiste „Sichten“ oder „Neue Suche“ öffnet, entscheidet die zuletzt geladene Zahl offener Treffer (sie wird bei jedem Laden der Treffer und beim Start aktualisiert); `#/finden` fragt jedes Mal neu.
- Der Zähler am Reiter „Analysen“ zählt wie bisher alle Punkte der Prüfliste aus „Recherche & Berichte“ – dazu gehören auch offene Treffer der Firmensuche, die unter „Sichten“ stehen.
- Einige Meldungen des Servers sagen weiter „Lead“ (z. B. Fehlermeldungen beim Übernehmen, „Lead-Finder-Treffer prüfen“ in der Prüfliste); die Oberfläche von Finden sagt „Firma“.
- Geprüft in Chromium (Playwright) bei 1280 × 720 und 390 × 844; nicht auf echten Geräten und nicht in anderen Browsern.


## Angebote im neuen Aufbau (2.0.0-dev52)

- Umgestellt sind die Angebotsliste, der Seitenkopf und die Reiter des geöffneten Angebots, die Kontextspalte sowie die Seiten „Aufträge & Betreuung“ und „Auswertung“. Die Arbeitsschritte im geöffneten Angebot (Freigabe, Versand, Nachfassen, Entscheidung, Projektstart, Kick-off, Übergabe), das Formular des Editors, die Karten der Nachkalkulation und die Bestandskunden stehen noch in ihren bisherigen Bausteinen – nur geordnet und eingebettet.
- „Nächster Schritt“ und „Fällig“ in der Liste werden aus vorhandenen Daten abgeleitet: Freigabe und Prüfpunkte (je offenem Entwurf eine Abfrage), das früheste offene Nachfassen, Kick-off- und Abnahmestand, Betreuung und „berechnet“. Für angenommene Angebote steht keine Fälligkeit, weil der Kick-off keine eigene Frist hat. „Rechnung erstellen“ erscheint, solange zu einem abgenommenen Auftrag gar keine Rechnung existiert – ob alle Teilrechnungen geschrieben sind, prüft die Liste nicht.
- Die Liste zeigt wie bisher die letzten 100 Angebote. Die Liste hat kein „Spalten ▾“ (das Zielbild zeigt es); Spalten sind fest.
- Die Hauptaktion im Kopf des geöffneten Angebots springt nur zum passenden Arbeitsschritt (und setzt den Fokus dorthin); freigeben, versenden oder dokumentieren musst du dort wie bisher selbst. Nach der Annahme wechselt sie zwischen Projektstart, Kick-off, Übergabe, Abnahme und Rechnung.
- „Ablauf“ zeigt „Freigabe“ als aktuelle Phase, sobald alle Prüfpunkte erfüllt sind, sonst „Entwurf“ (bzw. „Bedarf“, solange der Bedarf nicht bestätigt ist).
- „＋ Neues Angebot“ beginnt mit einem leeren Editor – außer der Editor enthält noch Positionen, die nicht gespeichert sind; dann geht es dort weiter. Ein Neuladen im Editor (`#/angebote?neu=1`) beginnt leer; ungespeicherte Positionen gehen dabei wie bisher verloren.
- Der Verlauf eines Angebots setzt sich aus vorhandenen Zeitpunkten zusammen (erstellt, freigegeben, versendet, Nachfassen, Entscheidung, Projektstart, Übergabe, Abnahme, Nachrichtenentwürfe mit Bezug auf das Angebot). Statuswechsel aus der Zeit vor dev17 haben kein Datum und erscheinen nicht.
- Seit dev52 behalten Erlebnisstudie, Fachreview und Stichprobe Eingaben in anderen Feldern, wenn nach einer Auswahl neu gezeichnet wird. Geprüft mit künstlich verzögerter Antwort; ein Feld, das man nach dem Neuzeichnen ohne weitere Eingabe verlässt, speichert über ein nachgereichtes „change“.
- Geprüft in Chromium (Playwright) bei 1280 × 720 und 390 × 844; nicht auf echten Geräten und nicht in anderen Browsern.

## Einstellungen und Abrechnen im neuen Aufbau (2.0.0-dev53)

- Umgestellt sind Rahmen und Aufbau: Abschnittsliste, Seitenkopf, Suche, Rechnungsliste, Reiter und Klappzeilen. Die Formulare in den Abschnitten (Stammdaten, Kalkulationsgrundlagen, Zielkundenprofil, Kalender, Sicherung …), das KI-Studio, das Playbook, der Rechnungseditor, Ausgaben, Auswertung und Steuer & Export stehen noch in ihren bisherigen Bausteinen (Karten mit Überschrift) – nur geordnet und eingebettet.
- Die Warnung „letzte Sicherung alt“ erscheint ab 7 Tagen; diese Grenze ist eine Festlegung der Oberfläche, keine gesetzliche Frist. Gezählt wird die jüngste Datei im Sicherungsordner (auch eine automatische vor einer Wiederherstellung).
- Den zuletzt benutzten Abschnitt merkt sich nur dieser Browser. Bis 1000 px Breite zeigt `#/einstellungen` die Abschnittsliste; der Abschnitt steht dann allein mit „← Einstellungen“ (das Zielbild nennt nur „schmal“, die Grenze 1000 px ist gewählt, weil Liste und Inhalt darunter nicht mehr nebeneinander passen).
- Der Eingabeschutz beim Abschnittswechsel gilt für die Formulare, die erst mit „Speichern“ gelten (Stammdaten, Kalkulationsgrundlagen, Leistungsprofil, Zielkundenprofil, Gewichte & Fristen, Deine Zeiten, CalDAV, IMAP, Website-Abruf). Werte im Leistungskatalog (je Zeile „Speichern“), Benutzerverwaltung, Passwortwechsel und das Passwort der verschlüsselten Sicherung sind nicht eingeschlossen. Wer die Einstellungen ganz verlässt, verliert nichts – die Eingaben bleiben im Abschnitt stehen, gefragt wird erst beim Wechsel des Abschnitts. Ein Neuladen der Seite fragt wie bisher nur über den Browser-Dialog.
- Die Suche durchsucht die Texte der Abschnitte (Beschriftungen, Überschriften, Platzhalter und einige Stichwörter); Werte, die erst beim Öffnen eines Abschnitts geladen werden (z. B. Themen des Leistungsprofils), findet sie erst nach dem ersten Laden.
- „Nächster Schritt“ in der Rechnungsliste kennt nur Entwurf, offen, überfällig und teilbezahlt. Ob eine erstellte Mahnung schon verschickt wurde, weiß SignalDesk nicht („Mahnstufe n erstellt“). Die Spalte „Rechnung“ zeigt Firma · Art und Datum, nicht den Leistungszweck – die Rechnungsliste des Servers liefert die Positionen nicht mit, und der Server wurde nicht geändert.
- Editor und geöffnete Rechnung haben keine eigene Adresse; Neuladen oder `#/abrechnen` zeigt die Liste. Ein ungespeicherter Rechnungsentwurf geht dabei wie bisher verloren.
- „Vertriebskennzahlen“ stehen unter „Auswertung“, ihr Zeitraum wird aber unter „Steuer & Export“ gewählt (vorgewählt: aktuelles Quartal). Einige Texte des Servers sagten bis dev53 weiter „Lead“ (z. B. „nach letzter Lead-Änderung“ unter den Vertriebskennzahlen) – seit dev54 „Firma“.
- Kein „Spalten ▾“ in der Rechnungsliste (das Zielbild zeigt es); die Spalten sind fest. Die Klappzeile „Steuer & Export“ zeigt die USt-Zahllast des Quartals statt „zuletzt exportiert“ – Exporte werden nicht protokolliert.
- Geprüft in Chromium (Playwright) bei 1280 × 720 und 390 × 844; nicht auf echten Geräten und nicht in anderen Browsern.

## Firmenakte im neuen Aufbau und Abschluss der Etappe E (2.0.0-dev54)

- Umgestellt sind Seitenkopf, Reiter, der Überblick (Vereinbart, Chancenliste, Klappzeilen, Kontextspalte) und der Rahmen der übrigen Reiter. Im **alten Aufbau** (in Karten bzw. Klappzeilen eingebettet) stehen in der Akte: die aufklappbaren Karten einer Chance mit Briefing und Bearbeitungsformular, die Bedarfsanalyse, Paketabgleich und Aufgabenvorschläge, Firmendaten & Belege, Website-Bewertung, Kaufsignale, die KI-Analyse, die Personenrecherche mit Rollen und Beschränkungen sowie das Stammdatenformular (zweispaltig, Felder nicht als `ui-field`). Die sieben Ablaufschritte in der Klappzeile „Empfehlung“ und die Belegabdeckung behalten ihre bisherige Darstellung.
- „Vereinbart“ zeigt den nächsten Schritt und das Datum aus den Stammdaten der Firma; gibt es keinen, die früheste offene Aufgabe mit Datum. Wann und in welchem Gespräch der Schritt vereinbart wurde, speichert SignalDesk nicht – die Herkunft lautet daher „eingetragen unter Stammdaten“ und nennt das letzte dokumentierte Gespräch, nicht „zugesagt im Gespräch am …“ wie im Zielbild.
- Die Hauptaktion ist eine feste Regel aus vorhandenen Aktionen: „Gespräch notieren“ (öffnet das Protokoll, ändert nichts von selbst), bei Sperre oder verlorener Firma „Notiz erfassen“, nach Gewinn ohne Rechnung „Rechnung schreiben“. „Gespräch notieren“ wählt nur die Art vor; das gilt nicht als ungespeicherte Eingabe, solange kein Text getippt ist.
- „← Firmen“ nennt die Ansicht, in die es zurückgeht („← Heute“, „← Pipeline“, „← Einstellungen“ …); das Zielbild zeigt nur „← Firmen“.
- „Wert“ in der Chancenliste ist der Nettobetrag des jüngsten Angebots der Chance; ohne Angebot bei der ersten Chance das geschätzte Projektbudget der Firma („ca. …“), sonst „–“. Die Zahl der „Auffälligkeiten“ der Website-Bewertung aus dem Zielbild gibt es nicht im Überblick (der Kurzstand nennt Bewertung und belegte Kriterien aus der Belegabdeckung).
- Der Kurzstand „Passung“ zählt die Kriterien, deren Stand nicht „unbekannt“ ist. „Telefon“ in der Kontextspalte stammt aus dem Firmenprofil (Impressum) oder einem belegten Kanal der Erreichbarkeit; geratene Nummern gibt es weiterhin nicht.
- Anruf erfassen, Termin eintragen und Mail-Entwurf führen wie bisher nach „Kontakt & Termine“ (die Akte schließt sich dabei); bei einer Sperre lehnt der Server diese Aktionen wie bisher ab, die Knöpfe sind nicht ausgegraut.
- Die Klappzeile „Quellen & Belege“ öffnet sich von selbst, wenn ein Website-Vorschlag auf Bestätigung wartet. Offene Klappzeilen bleiben beim Neuzeichnen offen, beim Öffnen einer anderen Firma sind alle zu.
- Begriffe: sichtbar „Firma“ statt „Lead“ in der Oberfläche und in den Meldungen des Servers. **Bewusst geblieben:** interne Namen (Funktionen, Variablen, Adressen wie `#/firmen/akte/ID`, Kennungen wie `#leadForm`, `data-lead`, Tabellen und API-Felder wie `lead_id`), Dateinamen (`leadfinder.js`, `leadlist.js`, `lead_finder.py` …), Kommentare und Docstrings, ältere Einträge im Änderungsprotokoll und gespeicherte Texte (z. B. „evtl. schon als Lead“ an alten Treffern – die Anzeige erkennt beide Fassungen). „Lead-Garantie“ im Kundenangebot heißt jetzt „Anfragen-Garantie“; das ist ein Text, der in neue Angebote übernommen wird.
- Etappe E ist damit abgeschlossen. Nicht umgebaut wurden Pipeline, Datenpflege, Kontakt & Termine, Kaufsignale, Recherche & Berichte, die Analysen-Unteransichten und Import; sie folgen den Regeln nur über Kopfzeile, Reiter und gemeinsame Klassen. „Spalten ▾“ fehlt in den Listen von Angeboten und Abrechnen.
- Geprüft in Chromium (Playwright) bei 1280 × 720 und 390 × 844; nicht auf echten Geräten und nicht in anderen Browsern.

## Bekannter seltener Testfehler (2.0.0-dev67)

- Der Browser-Test „Firmenakte“ (`tests/e2e/test_ui_akte_browser.py`, Rückweg „← Firmen“ zur gefilterten Liste) schlug in 2 von 4
  Baseline-Läufen und 1 von 6 Einzelläufen fehl, in der CI bisher nie: Nach dem Schließen der Akte blieb die Firmenliste unsichtbar.
  Mit zusätzlicher Beobachtung und unter künstlicher Last ließ er sich nicht nachstellen (26 Läufe grün). Der Test ist nicht gelockert;
  er meldet im Fehlerfall Adresse, Ansicht und Zustand, damit die Ursache beim nächsten Auftreten feststeht (Plan R5.4).

## Passwortregel, zweiter Faktor, Python-Versionen (2.0.0-dev68)

- Die neue Passwortregel (mindestens 12 Zeichen, Groß- und Kleinbuchstaben, ein Sonderzeichen) gilt beim Setzen und Ändern. Bestehende,
  kürzere Passwörter bleiben gültig; einen Zwang zum Wechsel bei der nächsten Anmeldung gibt es nicht.
- Leerzeichen zählen nicht als Sonderzeichen; Umlaute zählen als Buchstaben.
- Den zweiten Faktor (TOTP) gibt es nur in der Mehrmandanten-Installation (zentrale Anmeldung). Dort wird er nach jeder Anmeldung ohne
  zweiten Faktor empfohlen; „Später“ führt weiter. Die Einzelplatz-Team-Anmeldung kennt keinen zweiten Faktor.
- TOTP-Geheimnisse sind verschlüsselt, der Schlüssel liegt aber auf demselben Server (eigener Ordner, eigene Rechte). Wer den
  Server selbst übernimmt, kommt an beides; geschützt sind Kopien der Datenbank und Sicherungssätze. Einen Schlüsselwechsel
  (Rotation) gibt es noch nicht als Befehl.
- Die Signatur der Sicherungssätze braucht das Paket `cryptography` (Variante „team“); ohne es entstehen unsignierte Sätze. Der
  private Signaturschlüssel liegt auf dem Server – er schützt gegen Änderungen am Ablageort der Sätze, nicht gegen jemanden mit
  Zugriff auf den Server. Die Sicherung der Einzelplatz-Installation (`backup_restore`) ist nicht signiert.
- Python 3.10 ist seit 2.0.0-dev75 gestrichen: Starter und Server brechen mit einer klaren Meldung ab. Python 3.11 und 3.14 sind
  in der CI (Windows, Linux) geprüft. Python 3.15 ist nicht zugesagt und nach dem Wegfall von 3.10 nicht erneut gemessen.

## Source Registry (2.0.0-dev69, Plan R1.1)

- Die sechs Quellen, die SignalDesk selbst abruft (Wikidata, OpenStreetMap/Overpass, Nominatim, GLEIF, TED, öffentliche
  Firmen-Websites), hat der Eigentümer am 26.11.2026 freigegeben (E2). Die Lizenz- und Limitangaben im Eintrag sind Stand 2026-11
  und nicht live bei den Anbietern geprüft; ändern sich Nutzungsbedingungen, merkt SignalDesk das nicht von selbst.
- Die Sperre greift an den Abrufwegen (`lead_finder.fetch_source`, `research.fetchers.fetch`, `website_analyzer.public_url`).
  Lokale Dateiimporte (GLEIF-Golden-Copy, OSM-Auszug, eigene Listen) rufen nichts ab und stehen deshalb nicht in der Registry.
- Ausschalten wirkt je Organisation sofort für neue Abrufe; ein Abruf, der schon läuft, wird nicht abgebrochen.
- Die Ausschalt-Einstellung liegt in `app_settings` (`source_policies`) statt in einer eigenen Tabelle; das Schema bleibt bei 49.
  Eine Wiederherstellung bringt den Stand der Sicherung zurück.

## Recherchemodi und Jobbudgets (2.0.0-dev69, Plan R1.4)

- Das Budget gilt je Auftragsschritt (eine Firma, eine Quelle), nicht je Organisation; ein Mandantenbudget fehlt noch (R6.6).
- Gezählt werden Website-Abrufe über `research.fetchers.fetch`; robots.txt-Abrufe und offene Schnittstellen zählen nicht mit
  (für Schnittstellen gelten Abstand, Tageslimit und Cache des Lead-Finders).
- Eine Zeitgrenze bricht keinen laufenden Abruf ab; sie greift vor dem nächsten. ETag/Last-Modified werden noch nicht genutzt.
- Den Modus wählt die Organisation unter „Website-Abruf & Auswertung“ als Vorgabe; je Bericht abweichend nur über die Schnittstelle (`mode`).

## Discovery auf bekannten Websites (2.0.0-dev69, Plan R1.3)

- Gelesen werden nur `/sitemap.xml`, höchstens eine Unter-Sitemap und ein auf der Startseite verlinkter Feed; `Sitemap:`-Zeilen in
  robots.txt werden nicht ausgewertet. XML mit DTD wird abgewiesen, auch harmlose.
- Die Messung (14 statt 5 relevante Seiten) stammt von erfundenen Websites; ein Lauf an echten Firmen folgt mit der Referenzliste (R1.6).
- Die Zuordnung zu Bereichen (Impressum, Team, Presse …) beruht auf Wörtern in Pfad und Linktext, nicht auf dem Seiteninhalt.

## Firmenidentität (2.0.0-dev69, Plan R1.5)

- Die Abnahme „Precision ≥ 95 % auf der Referenzliste“ steht aus, bis die Referenzliste vorliegt (R1.6).
- Das Registergericht wird nur aus Text wie „Amtsgericht Stuttgart“ oder „AG Stuttgart“ erkannt; fehlt es auf einer Seite, gilt die Nummer allein.

## Personen, Rollen und Kandidaten (2.0.0-dev70, Plan R2)

- Präzision und Recall der Rollen sind nur auf erfundenen Seiten gemessen (`docs/bench/r2-persons.json`); die Abnahme
  „Präzision ≥ 95 %, Recall ≥ 70 %“ braucht die Referenzliste (R1.6, Entscheidung E3).
- Strukturierte Personen kommen aus JSON-LD, Microdata, Tabellen und Team-Karten. Eine Karte mit mehreren Namen wird ausgelassen,
  ebenso Personen ohne Funktionsangabe. Text, der nur per JavaScript erscheint, fehlt ohne Browser-Rückfall.
- Die Zeilenregeln kennen weniger Titel als die Rollen-Normalisierung (z. B. „Leitung Vertrieb: …“, „Personalleitung“ als eigene Zeile);
  in der Messung fehlten dadurch drei von zwölf Personen.
- Rollen sind nach Titel normalisiert, nicht nach Zuständigkeit; „Teamleitung“ u. ä. bekommt keine Abteilung. Eine Rolle ist nie
  eine Entscheidungsbefugnis.
- Der Arbeitgeber gilt als belegt, wenn die Seite zur Website der Firma gehört oder JSON-LD ihn nennt. Ein abweichender Name macht
  den Kandidaten „widersprüchlich“; ähnliche Schreibweisen (Marke statt Rechtsträger) können das auslösen.
- Kandidaten aus Recherchen vor 2.0.0-dev70 haben keinen Beleg mit Fundstelle und lassen sich nicht übernehmen – Firma neu recherchieren.
- Kandidaten werden nach 180 Tagen gelöscht (einstellbar 30–730 Tage); die Frist ist nur über die Schnittstelle einstellbar.
- Das optionale NLP-Profil (spaCy) ist seit 2.0.0-dev103 gestrichen (Entscheidung E8 vom 17.12.2026): Personen kommen nur noch aus
  Regeln und strukturierten Daten. Fehlende Personen in Fließtext ohne Funktionsangabe bleiben ungefunden.
- Ein separat erwähnter „person_jsonld“-Prototyp lag nicht vor; die JSON-LD-Auswertung ist eine eigene Implementierung.

## Tagesbudget und bedingte Abrufe (2.0.0-dev71, Plan R1.4)

- Das Tagesbudget zählt Seiten und Bytes je Organisation und Kalendertag (Ortszeit des Rechners). Abrufe außerhalb von Aufträgen
  werden im Speicher gezählt und mit dem nächsten Auftragsschritt oder beim Speichern der Einstellungen festgehalten; ein Absturz
  dazwischen kann diese Seiten vergessen.
- Schnittstellen-Abrufe (z. B. Wikidata, OpenStreetMap über `lead_finder`) zählen nicht zum Tagesbudget; sie haben eigene Bremsen.
- Ein Schritt, der am Tagesbudget scheitert, beginnt am nächsten Tag von vorn (bereits gelesene Seiten werden erneut abgerufen,
  wenn möglich bedingt).
- Die Zwischenablage für bedingte Abrufe liegt nur im Arbeitsspeicher; nach einem Neustart wird jede Seite einmal vollständig geladen.
  Seiten mit Weiterleitung werden nicht zwischengespeichert.

## Dokumente (2.0.0-dev71, Plan R3)

- Der Dokument-Parser nutzt nur die Standardbibliothek: PDF-Text aus Schriften mit eigener Kodierung (CID, Hex-Strings) und
  gescannte PDFs bleiben leer und müssen manuell geprüft werden. Tabellen in PDFs werden als Zeilen gelesen, nicht als Tabellen.
- Unter Windows gibt es keine Speichergrenze für den Parser-Prozess (nur Zeit- und Größengrenzen); unter Linux/macOS 768 MB.
- Der Prüf-Hook im Parser-Prozess ist eine zusätzliche Bremse, keine vollständige Sandbox.
- CSV/ZIP-Kataloge (Leadquellen-Import) laufen noch nicht über den isolierten Parser.
- Ein Upload von Registerdokumenten in die Firmenakte (R3.4) und Konzernbeziehungen aus GLEIF Level 2 (R3.3) fehlen noch.

## Organisationsgraph und Buying Center (2.0.0-dev74, Plan R4)

- Die Graph-Ansicht ist nur automatisch geprüft (Browser-Test 1280/390 px); der UX-Test mit einer Pilotaufgabe steht aus (E3). Die Aufgabe dafür liegt seit 2.0.0-dev107 im Pilotpaket (`docs/PILOTTEST.md`, Aufgabe 5).
- Abteilungen werden aus dem Titel abgeleitet und bleiben Hypothesen, bis du sie bestätigst; Personen ohne Titel-Abteilung erscheinen nur unter „arbeitet für“.
- Berichtslinien entstehen nie automatisch, nur von Hand mit Wortlaut („berichtet an …“). Die Erkennung des Wortlauts kennt deutsche
  und englische Standardformulierungen; ungewöhnliche Formulierungen werden abgewiesen.
- Konzernkanten kommen nur aus GLEIF Level 2 (R3.3) und erst mit „Aus Recherche übernehmen“; Mütter aus hochgeladenen
  Registerdokumenten (R3.4) werden noch nicht erkannt. Meldeausnahmen erscheinen in der Firmenakte, nicht als Kante.
- Die Identität einer Person im Graph ist ihr Name innerhalb der Firmenakte; zwei Personen gleichen Namens in derselben Firma werden zusammengelegt.
- Das Buying Center kennt feste Rollen für Website- und Digitalangebote (Entscheidung, Fachbereich, Technik, Budget); eigene Rollen je Angebot sind nicht einstellbar.
- Die Quellenqualität zählt geprüfte Kernfakten und Beziehungen; Alter und Herkunft der Quelle gehen noch nicht ein.
- Der Graph ist für eine Firma gebaut; bei sehr vielen Personen (über etwa 60) wird die Darstellung unübersichtlich – die Liste bleibt vollständig.

## Referenzmessung (2.0.0-dev77, AP04)

- Das Werkzeug (`research_benchmark.py measure`) ist nur an einer erfundenen Liste und Datenbank geprüft; Kennzahlen an echten
  Firmen gibt es erst, wenn die Referenzliste vorliegt (E3).
- Alle Suchen der Liste werden als ein Bestand gegen die ganze Datenbank gerechnet. Für die Vollständigkeit einzelner
  Gebietssuchen braucht es je Suche eine eigene Datenbank (oder `export-run --since` und `evaluate`).
- Kennzahlen je Schicht (Bereich, Größe) werden nicht ausgerechnet; der Bericht nennt nur die Anzahl je Schicht.
- Personen gelten als gleich, wenn der Name ohne Titel und Satzzeichen übereinstimmt; andere Schreibweisen (Doppelnamen,
  Spitznamen) zählen als Fehler. Belegt ist eine Website nur über ein Impressum auf derselben Domain oder einen belegten
  Discovery-Eintrag – über „Bericht für Website“ angelegte Firmen ohne Impressum zählen als unbelegt.

## Belegte Firmenakte (2.0.0-dev78, AP09)

- Die Schwelle für die Neuprüfung beim Öffnen ist fest (30 Tage, nach einem Fehlschlag frühestens am Folgetag) und nicht
  einstellbar; abschalten lässt sie sich nur über den Offline-Modus. Ohne Öffnen der Akte wird nichts neu geprüft (dafür gibt es
  weiter die wiederkehrenden Aufträge der Datenpflege).
- Eine „tote Website“ meldet die Neuprüfung nur bei HTTP 404/410 auf der Startseite oder fehlendem DNS-Eintrag (bei
  funktionierender Namensauflösung). Zeitüberschreitung, Zertifikats- oder Verbindungsfehler und eine robots.txt-Sperre gelten
  als „nicht geprüft“, nicht als Befund.
- Ein Wechsel der Vertretung wird nur erkannt, wenn vorher Vertretungsberechtigte aus dem Impressum bekannt waren (Feldbeleg
  oder übernommener Kontakt) und das neue Impressum Namen nennt.
- Prüfsummen der Originalbytes gibt es für Impressen ab 2.0.0-dev78 und für Registerdokumente; ältere Impressum-Belege zeigen
  die Prüfsumme des gelesenen Textes oder „nicht gespeichert“, Belege aus der Website-Suche und dem GLEIF-Katalog keine.
- Felder ohne Fundstelle werden als „ohne Beleg“ angezeigt, nicht ausgeblendet (seit 17.12.2026 so entschieden, U7). Eine
  Konfidenz je Feld wird bewusst nicht geschätzt; die Akte nennt Prüfstatus und Zahl der Quellen.

## Kanal-Ampel und Art.-14-Hinweis (2.0.0-dev79, AP10)

- **Wortlaut und Regeln sind vorläufig, bis die Rechtsprüfung vorliegt (Entscheidung E8).** Die Ampel ist eine Einschätzung aus dem
  dokumentierten Kontaktstatus, keine Rechtsberatung und keine Erlaubnis. Sie prüft nicht, ob eine eingetragene Einwilligung oder
  mutmaßliche Einwilligung inhaltlich trägt – sie verlangt nur, dass ein Nachweis eingetragen ist.
- **Telefon ist eine Empfehlung, keine Sperre (dev110).** Die Rechtsform wird aus Rechtsform, Firmenname laut Impressum und Name gelesen.
  Steht dort nichts, gilt sie als ungeklärt und der Anruf als nicht empfohlen. Persönliche Durchwahlen in einer GmbH behandelt die
  Ampel wie die Firma; das ist rechtlich noch nicht geklärt. Bestehende Telefonfreigaben ändern sich nicht.
- Die Ampel kennt drei Wege (Brief, Telefon, E-Mail). Persönliche Ansprache, Messenger und soziale Netzwerke bewertet sie nicht.
- Jeder Briefentwurf an denselben Empfänger enthält den Hinweis, bis eine Postaufgabe mit vollständigem Hinweis
  bestätigt oder die Information im Datenschutzregister dokumentiert wurde. Briefe an verschiedene Personen zählen getrennt.
- Die Kennzahl bezieht sich auf die erste manuell bestätigte Postaufgabe je Firma bzw. Person. E-Mails und Telefonate
  liegen außerhalb dieser Messung. Den Vermerk „nach Art. 14 informiert“ setzt der Nutzer im Datenschutzregister.
- Die Quelle im Hinweis stammt aus den Belegen (Fundstelle und Abrufdatum eines bestätigten Feldbelegs, sonst Impressum-Adresse
  mit Prüfdatum oder der Datenschutz-Nachweis der Person). Fehlt sie oder fehlen die eigenen Firmendaten (Verantwortlicher), steht
  [FEHLT: …] im Text, und der Hinweis gilt als unvollständig. Briefentwürfe lassen sich in SignalDesk nicht bearbeiten; Änderungen
  am Text nach dem Kopieren sieht die Kennzahl nicht.
- Die Speicherdauer im Hinweis ist das Löschdatum aus dem Datenschutz-Nachweis, sonst pauschal zwei Jahre.

## Restore-Quarantäne, Zweiter Faktor für die Verwaltung, Exportformeln (2.0.0-dev80, AP12)

- Nach einer Wiederherstellung stehen nur **Recherche-Aufträge** (auch die Frische beim Öffnen der Akte) und **Sammelprüfungen**
  in Quarantäne. Zeitgesteuerte Aufgaben des Planers (Sicherung, Löschfristen) laufen weiter.
- Die Kennung der Organisation steht in der Datenbank. Sicherungen aus der Zeit vor 2.0.0-dev80 tragen sie noch nicht; sie werden
  über Dateiname, Prüfsumme und Signatur des Satzes geprüft, nicht über den Inhalt.
- Der zweite Faktor ist nur im Server für mehrere Organisationen für Verwaltungskonten Pflicht. Der Einzelplatz und das kleine Team
  (`sales_tool.server` mit Login) kennen die Pflicht für die Verwaltung nicht; dort gilt weiter die Einstellung des Teams.
- Kein WebAuthn/Passkey; der zweite Faktor ist TOTP mit Wiederherstellungscodes. Wer Telefon und Codes verliert, braucht den
  Betreiber (`zwei-faktor-zuruecksetzen`); danach beginnt keine neue Frist.
- Der Formelschutz setzt ein Apostroph vor die Zelle. Excel und LibreOffice zeigen es je nach Einstellung mit an. Eine
  Sichtprüfung in beiden Programmen steht aus. Der DATEV-Probeimport bei der Steuerberatung lief laut Eigentümer am 17.12.2026 ohne
  Fehler (R5.6); das Importprotokoll liegt nicht im Repository.

## OpenStreetMap ganz Deutschland zählen und einlesen (2.0.0-dev81, AP05)

- Der eingelesene Fortschritt lässt sich unter Windows auch am echten Deutschland-Auszug wiederaufnehmen. Das
  [Messprotokoll](bench/d0-osm.json) nennt den Datenstand sowie die beiden Stoppstellen der gesonderten Probe.
  Zeiten und Speicherbedarf der synthetischen Messung gelten nur für den dort beschriebenen Auszug.
- **Ganz Deutschland nur über die Kommandozeile.** Der Upload in der Oberfläche ist auf 4 GB begrenzt und löscht die Datei
  nach dem Einlesen; Fortsetzen braucht die Originaldatei. Die Oberfläche zeigt eine wegen Speichergrenze unterbrochene
  Einlesung nicht gesondert an.
- **Bundesland über die PLZ** (Ortsverzeichnis von GeoNames, Kreisschlüssel). Einträge ohne PLZ bekommen das Land der
  nächsten Ortsmitte in 10 km – an Landesgrenzen eine Näherung, im Ergebnis als „koordinate“ ausgewiesen. Gebäudeumrisse ohne
  PLZ haben beim Zählen keine Lage und zählen als „unbekannt“. Betriebe jenseits der Grenze ohne `addr:country` können über
  ihre Lage oder eine gleichlautende fünfstellige PLZ einem deutschen Land zugeordnet werden.
- **Rechtsform im Namen** nach derselben Regel wie die Firmensuche (`lead_finder.legal_form_of`). Sie achtet nicht auf
  Groß- und Kleinschreibung: Einzelne Wörter wie „Sa“ (Pizzeria Da Sa) oder „Kg“ zählen mit; Schreibfehler werden nicht erkannt.
- Unter Windows und Linux prüft `--max-mb` den aktuellen Arbeitsspeicher des Prozesses, unter macOS dessen bisherigen
  Spitzenwert. Die Prüfung erfolgt nach jedem Block. Ein einzelner Block von bis zu 64 MB entpackter Größe kann die Grenze
  kurz überschreiten.

## Kontingente, Angriffsflächen, Lasttest (2.0.0-dev82, AP13)

- **Kontingente nur im Server für mehrere Organisationen.** Einzelplatz und kleines Team (`sales_tool.server`) haben keine
  Grenzen für Speicher, Import oder Aufträge.
- **Import zählt alle Anfragekörper** (Uploads, Importe, aber auch Formulare) je Kalendertag des Servers. Eine Wiederherstellung
  setzt den Zähler auf den Stand der Sicherung.
- **Speicherstand bis zu 30 Sekunden alt.** Angenommene Uploads zählen sofort mit; was laufende Aufträge schreiben
  (Bildschirmfotos, Katalog), erst beim nächsten Zählen. Laufende Aufträge können die Speichergrenze deshalb überschreiten.
- **Abgewiesene Aufträge:** Bei Firmenberichten und der Frische der Firmenakte bleibt nichts zurück. Andere Wege (Website-Bewertung,
  Karriereseiten, Sammelsuche, Impressum-Sammelprüfung) können vorbereitete Einträge mit „wartet“ hinterlassen, die erst mit dem
  nächsten angenommenen Auftrag abgearbeitet werden.
- **Großer abgewiesener Upload:** Ist der Anfragekörper größer als 1 MB, schließt der Server nach der Abweisung die Verbindung,
  ohne den Rest zu lesen. Je nach Browser erscheint dann statt der deutschen Meldung nur ein Verbindungsfehler. Die Oberfläche
  fragt den Stand (`GET /api/kontingent`) vor dem Upload noch nicht ab.
- **Homoglyphen-Regel:** Werte mit einem Wort aus lateinischen und kyrillischen oder griechischen Buchstaben werden verworfen –
  auch legitime Schreibweisen wie „μTec“. Unsichtbare Formatzeichen (Null-Breite, Bidi-Steuerzeichen, weiches Trennzeichen)
  werden vor dem Abgleich mit der Fundstelle entfernt.
- **Lasttest nur lokal.** `tools/load_test.py` misst Server und Last auf demselben Rechner ohne TLS-Proxy. In der Messumgebung
  (Linux-VM, 4 Kerne, Python 3.13) liegt der Median bei 12 gleichzeitigen Nutzern um 1 s, obwohl eine einzelne Anfrage
  10–17 ms braucht: Gleichzeitige Threads eines Prozesses bremsen sich gegenseitig. Eine Messung im Staging fehlt (R6.4).
- **Angriffsflächen (R6.9):** Je Angriffsfläche gibt es einen Negativtest (`tests/test_intelligence_attacks.py`,
  seit dev101 `tests/test_ap22_angriffsflaechen.py` und `tests/test_r69_attack_surfaces.py`, zusammengeführt in dev104).
  Grenzen der Markdown-Entschärfung siehe oben (AP22). Gleichnamige Personen derselben Akte werden nicht automatisch
  zusammengeführt: Nach einer Firmenzusammenführung meldet die Ableitung „gleichnamige Person – bitte prüfen“, bereinigt
  wird von Hand. Im Server für mehrere Organisationen gibt es kein Sprachmodell (nur Regel-Auswertung).

## Lieferkette und Staging-Bausteine (2.0.0-dev83, AP14)

- **Release-Signatur nur zur Probe, bis der Eigentümer einen Schlüssel einrichtet.** Ohne das Secret
  `SIGNALDESK_RELEASE_SIGNING_KEY` und `deploy/release-signatur.pub` signiert die CI mit einem Einmal-Schlüssel
  („Probesignatur“): Der Weg ist geprüft, die Herkunft nicht. Die Prüfung mit `tools/release_signatur.py` braucht
  `cryptography` (Variante „team“); ohne Python geht sie mit OpenSSL ≥ 3.0. Der Doppelklick-Start prüft die Signatur nicht –
  geprüft wird vor dem Entpacken von Hand oder mit `tools/install_check.py`. Eine GitHub-Attestierung (Sigstore) gibt es nicht.
- **Ausgangsregeln sind Vorlage, nicht Betrieb.** `deploy/egress/egress.nft` ist im Container auf Netzebene geprüft (auch IPv6,
  im CI-Job), aber auf keinem echten Server. Erlaubt sind öffentliche Ziele auf 80/443/993 und DNS
  an einen Resolver; DNS bleibt damit ein schmaler Kanal nach außen. Einen eigenen Abrufprozess (Fetch-Gateway mit eigenem
  Benutzer) gibt es nicht – die Regeln gelten für den ganzen Dienst. Eine lokale KI auf 127.0.0.1 ist für den Dienst gesperrt.
- **Rate-Limit am Proxy nur lokal gemessen.** Die Probe lief mit Proxy, Dienst und Clients auf einem Rechner und einem selbst
  signierten Zertifikat; die Werte (20/s, Puffer 60) sind nicht an echten Nutzern geprüft. Das Caddy-Beispiel braucht ein
  Zusatzmodul, dessen Version und Lizenz in dieser Sitzung nicht prüfbar waren; die Caddy-Konfiguration ist ungetestet.
- **Staging-Vorlage ohne Signatur der Sicherungen:** Der Dienst läuft dort in der Variante „basis“ (ohne `cryptography`); ein
  Abbild mit der Variante „team“ gibt es nicht. Das Gateway-Abbild installiert `nftables` in fester Version – verschwindet
  diese aus dem Ubuntu-Archiv, bricht der Bau ab und Version und Digest müssen bewusst angehoben werden.

## Designsystem, Zustände, Schnellansicht (2.0.0-dev84, AP16)

- **Zustände zentral, nicht je Ansicht programmiert.** `zustand.js` wertet die GET-Abfragen aus, die nach einem Ansichtswechsel
  über `api()` starten. Abfragen, die eine Ansicht erst später stellt (Klick, Nachladen beim Aufklappen), zählen nicht; ihre
  Fehler meldet wie bisher die Ansicht selbst (Hinweis unten rechts). Beim Programmstart laden alle Module zugleich: ein 403
  eines anderen Bereichs wird dort nicht der gezeigten Ansicht zugeschrieben. Abfragen ohne `api()` (Downloads, Exporte) sind
  nicht erfasst. „Offline“ heißt: das Programm antwortet nicht – ob das Netz oder der Server fehlt, unterscheidet es nicht.
- **„Veraltet“ nur nach Zeit.** Nach 10 Minuten ohne Neuladen oder nach einer Unterbrechung erscheint der Stand mit Uhrzeit; ob
  sich auf dem Server wirklich etwas geändert hat, weiß das Programm nicht (keine Push-Nachrichten).
- **Schnellansicht nur in Firmenliste und Pipeline** (seit dev85 auch Pipeline). Weitere Listen (Angebote, Rechnungen, Heute) öffnen weiter direkt die Detailseite.
  Die Schnellansicht zeigt nur, was die Liste schon geladen hat – keine Kontaktpersonen, Belege oder Verlauf.
- **WCAG-Prüfung nur teilweise automatisch.** Der Browser-Test misst Textkontrast (AA), Schriftgröße und seitliches Scrollen in
  allen 24 Ansichten (Standard-Theme bei 1280 und 390 px hell/dunkel, die übrigen Themes bei 1280 px) mit den Beispieldaten
  des Tests. Nicht automatisch geprüft: Kontrast von Grafiken und Bedienelement-Rändern (1.4.11), Beschriftung aller Felder,
  Reihenfolge beim Tabben in jeder Ansicht, Bildschirmleser. Inhalte, die nur mit anderen Daten erscheinen, sind nicht gemessen.
- **Firmenliste ohne Seiten.** Seit dev85 erledigt (AP20, siehe unten).
- **Drucklayouts ausgenommen.** Rechnung und Angebot (`invoice.css`, `offer.css`) behalten Schriften von 9–10 px für Fußzeilen.

## Navigation, Filterleiste, Benachrichtigungen, Seiten (2.0.0-dev85, AP20)

- **Seiten nur in der Oberfläche.** Das Programm lädt weiterhin alle Firmen; gezeichnet wird nur die aktuelle Seite. Mit
  5.000 Firmen ist die Liste bedienbar (Zeichnen unter 400 ms im Test), der erste Start lädt aber alles. Seiten auf dem
  Server oder ein virtuelles Scrollen gibt es nicht; bei deutlich mehr Firmen wächst die Ladezeit mit.
- **Benachrichtigungen ohne Server-Speicher.** „Gelesen“ gilt nur im jeweiligen Browser; ein zweiter Rechner zeigt dieselben
  Meldungen wieder als neu. Quellen sind nur Recherche-Aufträge und fällige Aufgaben; die Liste fragt alle 15 s (bei
  laufenden Aufträgen) bzw. 60 s nach – es gibt keine Push-Nachrichten.
- **Abbrechen hält nur das Laden der Ansicht an.** Was der Server schon begonnen hat, läuft dort zu Ende; nur die Antwort wird
  verworfen. Speichern, Exporte und Recherche-Aufträge haben eigene Wege (Aufträge über die Aufträge-Übersicht).
- **WCAG weiterhin nur teilweise automatisch.** Neu geprüft werden Kontrast der Feldränder (1.4.11), Namen und Rollen der
  Bedienelemente, sichtbarer Fokus, Überschriften und ARIA-Verweise – mit den Beispieldaten des Tests. Nicht geprüft: Kontrast
  von Grafiken und Diagrammen, die Reihenfolge beim Tabben in jeder Ansicht, Bildschirmleser von Hand. Eine Konformität mit
  WCAG 2.2 AA ist damit nicht bescheinigt.
- **Filterleiste nur in der Firmenliste.** Die übrigen Listen behalten ihre bisherigen Filter. Die Filterwerte sind fest
  (Passung, Fälligkeit, Kontakterlaubnis); eigene Filter lassen sich nicht anlegen.

## Kontakte, Vergleich, Ansichten je Konto, Bewertung je Ansicht (2.0.0-dev86, AP17)

- **Contact Explorer nur lesend.** Die Übersicht zeigt CRM-Kontakte und Kandidaten getrennt, aber ohne E-Mail-Adressen und
  Telefonnummern. Übernehmen oder Verwerfen geht weiter nur in der Firmenakte. Je Liste höchstens 2.000 Personen (Hinweis
  erscheint); Filter, Sortierung und Seiten laufen im Browser, nicht auf dem Server.
- **Company Compare höchstens vier Firmen.** Die Auswahl steht nur in der Adresse, nicht im Konto. Verglichen werden die Angaben der
  Akte. Es gibt keine eigene Gewichtung und keinen Export des Vergleichs.
- **Ansichtszustand je Konto nur für Firmenliste und Kontakte.** Gespeichert werden Spalten, Sortierung, Seitengröße und offene
  Filterleiste, dazu Darstellung (Theme, Modus, Dichte) und eigene Ansichten. Nicht umgesetzt aus U5: Spaltenbreiten,
  fixierte Spalten, Gruppierung, eine Standardansicht je Konto und gespeicherte Panel-Breiten. Die übrigen Listen
  (Angebote, Rechnungen, Aufgaben) merken sich ihren Zustand nicht je Konto.
- **Ohne Anmeldung gilt eine gemeinsame Einstellung** für die Installation, wie bisher. Im Team- und Mehrmandantenbetrieb
  hat jedes Konto eigene Werte. Ohne eigene Werte gilt die Einstellung der Installation als Vorgabe. Die Kopie im Browser
  (localStorage) teilen sich Konten, die denselben Browser nutzen; maßgeblich ist nach dem Laden der Server.
- **Geteilte Ansichten (Team) enthalten nur Name, Filter, Spalten und Sortierung**, keine Firmen oder Personen. Sie gelten für die
  ganze Organisation. Freigeben oder Löschen darf jedes Konto mit Schreibrecht. Eine Freigabe für einzelne Personen gibt es nicht.
- **Einstellungen gelöschter Konten bleiben gespeichert** (Schlüssel `…@user:<id>` in `app_settings`), bis sie überschrieben werden.
  Sie enthalten keine Personendaten.
- **Bewertung je Ansicht (U10) misst Testabdeckung, keine Gestaltungsqualität.** Siehe `docs/UX_BEWERTUNG.md`. Durchschnitt 59 von
  100, Höchstwert 90. Es gibt keine visuelle Regression (Bildvergleich). Tastaturbedienung ist nur für 6 von 31 Ansichten einzeln
  belegt. Alle sieben Zustände sind nur in der Firmenliste durchgespielt. 13 Ansichten liegen bei 50 Punkten. Es gibt keine
  Nutzerstudie, und eine Marktreife wird nicht behauptet.
- **U4: Arbeitsansichten (2.0.0-dev102).** Arbeitsplatz, Signalverlauf, Karte, Listen und Kennzahlen sind eigene Reiter. Smart
  Search versteht weiter nur feste Wörter (siehe unten), Outreach- und Call-Workspace bleiben „Kontakt & Termine“, Data & Source
  Intelligence und Administration bleiben Abschnitte der Einstellungen.
- **Karte ohne Kartenbild.** Die Karte zeigt Punkte auf einem Gradnetz, keine Straßen und keine Grenzen – Kartenkacheln wären
  Abrufe nach außen. Lage ist die Ortsmitte der PLZ (oder des Ortsnamens) aus dem mitgelieferten Gemeindeverzeichnis, nicht die
  Adresse. Das Verzeichnis kennt nur deutsche Orte; Firmen im Ausland und Firmen ohne PLZ und Ort erscheinen nicht, sie werden
  gezählt. Ein Ort, der nur über den Namen gefunden wird, hat kein Bundesland.
- **Listen ohne Reihenfolge und ohne Massenaktionen.** Eine Liste hält höchstens 500 Firmen, sortiert nach Aufnahme. Geteilte
  Listen gibt es nur mit Login; ohne Login sind alle Listen gemeinsam. Eine Liste ändert keine Firmendaten und erlaubt keinen
  Kontakt.
- **Arbeitsplatz zeigt 14 Tage.** Laufende Aufträge und die der letzten 14 Tage, höchstens 5.000 Schritte. Ältere Läufe stehen
  weiter unter „Recherche & Berichte“.
- **Kennzahlen ohne Zeitraum.** Recherche- und Vertriebsquoten beziehen sich auf den ganzen Bestand, die Abrechnung auf das
  laufende Jahr. Unter 30 Fällen steht der Hinweis „kleine Basis“; ohne Nenner steht „keine Basis“ statt 0 %.

## Abschluss-Sheet: Zielprofile, Zielwerte, Rechnungsprüfung (2.0.0-dev103)

- **Zielprofile (U6).** Höchstens fünf. Das aktive Profil bewertet alle Firmen in Listen und Übersichten; die Passung zu den
  übrigen Profilen steht nur in der Firmenakte. Ein neuer Name beim Speichern legt ein weiteres Profil an – Umbenennen gibt es nicht.
  Das aktive Profil lässt sich nicht löschen.
- **Zielwerte (E4).** Der Messbericht bewertet den Punktwert gegen das Ziel, nicht die untere Grenze des Vertrauensbereichs. Bei
  kleinen Mengen kann ein „ja“ zufällig sein; der Wilson-Bereich steht deshalb daneben. Die drei Minuten je geprüftem Kontakt misst
  erst der Pilot.
- **XRechnung-Prüfung (R5.6).** Am 17.12.2026 mit dem KoSIT-Validator 1.5.0 und aus den Quellen zusammengesetzter Konfiguration
  XRechnung 3.0.2 geprüft (nur UBL-Szenarien), weil die Release-Pakete aus der Entwicklungsumgebung nicht abrufbar waren.
  Fünf Muster aus Testdaten; echte Rechnungen eines Kunden sind damit nicht geprüft.
- **AVV und Release-Schlüssel sind Vorlagen.** `docs/AVV_ENTWURF.md` ist ein Entwurf ohne Rechtsprüfung; `docs/RELEASE_SCHLUESSEL.md`
  beschreibt die Schritte, ausgeführt sind sie noch nicht (R6.3).

## Suche als Filter, vier Dimensionen, Angaben je Feld (2.0.0-dev87, AP21)

- **Die Suche kennt nur feste Wörter.** Erkannt werden Passung (A/B/C, „A-Firmen“), Fälligkeit (überfällig, heute fällig, diese
  Woche, ohne Termin), Kontakterlaubnis (Opt-in, Bestandskunde, gesperrt …) und Phasennamen. Freie Sprache wie „Firmen, die
  letzte Woche geantwortet haben“ wird nicht verstanden, der Text bleibt dann als Suche stehen. Es gibt kein Sprachmodell. Die
  Filter gelten nur für die Firmenliste. Mehrere Phasen gleichzeitig sind nicht möglich, es gilt die erste.
- **Signalrelevanz ohne eigene Prüfung.** Die Dimension zeigt nur belegte Anlässe und Gegenhinweise. Wie wichtig ein Signal ist,
  bewertet das Programm noch nicht (AP11).
- **Keine Konfidenz je Feld.** Eine Zahl wäre geschätzt. Sichtbar sind Prüfstatus, Beleg, Widerspruch und Datenalter.
- **Nutzungsrechte vereinfacht.** „Klar“ heißt nur: Die Quelle nennt eine offene Lizenz (CC0, CC BY, ODbL). Firmen-Websites,
  Registerdokumente und Angaben ohne Beleg gelten als „unklar“. Eine rechtliche Prüfung je Feld ist das nicht.
- **Handänderungen erst ab dev87.** Ältere Änderungen sind nicht nachträglich erkennbar. Protokolliert werden eine geänderte
  Website und das Bestätigen oder Verwerfen von Belegen. Die übrigen Firmenangaben lassen sich nicht frei bearbeiten.
- **„Ohne Beleg“ bleibt sichtbar** (Entscheidung 17.12.2026, U7). Die Zahl der Quellen zählt Belege mit demselben Wert je
  Quelle und Domain; zwei Seiten derselben Website sind eine Quelle. Sie sagt nichts über die Richtigkeit des Werts.

## Stichprobe und Kosten je geprüftem Kontakt (2.0.0-dev93, AP08)

- **Keine echte Messung.** Kennzahl, Hochrechnung und die Verbesserung sind an erfundenen Domains ohne Netz gemessen. Übertragbar
  sind Abrufe je Domain und CPU je Domain als Untergrenze. Laufzeit im echten Netz, Fundquote und Prüferzeit sind es nicht.
- **Recall nicht messbar.** Die Stichprobe kommt aus den Funden; was fehlt, zeigt sie nicht. Dafür braucht es die Referenzliste
  (E3).
- **Prüferzeit ist eine Schätzung.** Gemessen wird die Zeit zwischen zwei Urteilen in der Stichprobe, nicht die Zeit beim
  Übernehmen eines Kandidaten. Wer zwischendurch etwas anderes tut, verfälscht sie; mehr als eine Stunde je Fund wird gekappt.
- **Nenner eng gefasst.** Als geprüft zählt ein Kontakt, wenn ein Kandidat aus dem Breitenlauf übernommen oder eine Person ohne
  CRM-Firma in der Stichprobe bestätigt wurde. Ein in der Stichprobe bestätigter Kandidat zählt erst mit der Übernahme. Läufe vor
  2.0.0-dev93 haben keinen erfassten Aufwand und zählen nicht mit.
- **Abrufe ohne robots.txt.** Gezählt werden die Seiten im Budget. Die robots.txt je Host kommt dazu und ist zwischengespeichert.
- **Arbeitsspeicher nur als Spitze des Programms.** Je Domain lässt er sich nicht trennen; unter Windows ist er nicht messbar.
- **Annahmen des Strategiepapiers nur aus dem Plan.** Das Papier liegt nicht im Repository. Verglichen wird mit dem, was der
  Arbeitsplan übernommen hat: D2 in vier Wochen (W4–7) und 0 € laufende Datenkosten.

## Impressum in der Breite (2.0.0-dev92, AP07)

- **Nur mit Attrappen gemessen.** Geprüft ist ein Lauf mit 1.000 erfundenen Domains ohne echtes Netz. Wie lange 300.000 echte
  Domains brauchen, wie viele Impressen gefunden werden und wie genau die Rollen sind, ist offen. Das misst AP08 mit der
  Referenzliste (E3).
- **Langsam mit Absicht.** Das Tagesbudget begrenzt den Lauf: Bei 1.000 Seiten pro Tag und 2 Seiten je Domain schafft er etwa
  500 Domains am Tag, bei 5.000 Seiten etwa 2.500. 300.000 Domains brauchen damit Monate. Das Tagesbudget hebt nur die
  Einstellung „Seiten pro Tag“. Seit 2.0.0-dev99 werden beide Seiten einer Domain vorab verbucht; reicht der Rest des Tages
  nicht mehr für eine ganze Domain, bleibt er ungenutzt (höchstens eine Seite je Tag).
- **Drosselung je Host grob.** Als Host gilt die Domain ohne Unterdomain (letzte zwei Teile). Mehrere Firmen bei einem
  gemeinsamen Anbieter mit eigenen Domains werden nicht gemeinsam gedrosselt. Die Pause gilt innerhalb eines laufenden Programms,
  auch über Organisationen hinweg; getrennte Installationen wissen nichts voneinander. Andere Abrufe (Einzelrecherche, Website-
  Bewertung) halten diese Pause nicht ein.
- **Personen ohne CRM-Firma werden nicht Kandidat.** Ihre Namen bleiben am Eintrag, bis sie mit der Firma übernommen werden oder
  die Frist abläuft. Für Domains aus OpenStreetMap entsteht also erst nach „Übernehmen“ ein Kandidat.
- **Rechtsgrundlage offen.** Ob Geschäftsführer-Namen aus Impressen in dieser Breite verarbeitet werden dürfen (lit. f,
  Art. 14 DSGVO), prüft E8.

## Abgleich der Quellen und Abdeckung (2.0.0-dev91, AP06)

- **Nicht an echten Daten gemessen.** Der OpenStreetMap-Auszug für Deutschland fehlt (AP05). Gemessen ist nur ein erfundener
  Bestand mit 500.000 Einträgen. Ob 4 Mio. Einträge in vertretbarer Zeit und mit vertretbarem Speicher durchlaufen, ist offen.
- **Keine echte Statistik geladen.** Die Anzeige „bekannt x von etwa y“ ist nur mit einer selbst geladenen Datei aktiv. Welche
  Statistik passt (Unternehmensregister, Regionalstatistik) und ob sie genutzt werden darf, entscheidet der Eigentümer (E2).
  Statistik und OSM grenzen „Betrieb“ verschieden ab (Filialen, Vereine, Praxen); Anteile über 100 % sind möglich und werden so
  benannt.
- **OSM ↔ GLEIF nur „zu prüfen“.** OpenStreetMap kennt weder LEI noch Registernummer, der GLEIF-Katalog keine Domain. Zwischen
  beiden gibt es deshalb nur Kandidaten über Kernname und Anschrift, nie „gleich“.
- **Registergericht oft unbekannt.** GLEIF nennt meist nur „HRB 12345“ ohne Gericht. Gleiche Nummer gilt dann als gleich, wenn der
  Ort passt; bei anderem Ort steht „zu prüfen“. Ein Konflikt wird nur erkannt, wenn beide Seiten das Gericht nennen.
- **Bundesland über PLZ, sonst Näherung.** Ohne PLZ zählt die nächste Ortsmitte in 10 km (wie beim AP05-Zählen); an
  Landesgrenzen unsicher. Ohne PLZ und ohne Lage steht der Eintrag unter „Ohne Bundesland“.
- **Fehlende Branchen nur für OSM.** Gezählt werden die Branchen mit OSM-Merkmal; eine Lücke heißt „nicht im eingelesenen
  Auszug“, nicht „gibt es dort nicht“.
- **Verknüpfungen werden je Lauf neu berechnet.** Es gibt noch keine Entscheidung „zusammenführen / getrennt lassen“ je
  Verknüpfung; Dubletten im CRM klärt weiter die Datenpflege.
- **Sehr häufige Kernnamen** vergleicht der Abgleich je Schlüssel mit höchstens 50 Einträgen; darüber hinaus fehlen mögliche
  „zu prüfen“-Kandidaten.

## Bedarfssignale aus eigener Prüfung (2.0.0-dev90, AP11)

- **Relevanz ist eine Regel, keine Wahrscheinlichkeit.** Die Punkte (Art des Anlasses, Angebotsbezug, Aktualität) sind gesetzt,
  nicht an Abschlüssen gemessen. Ob „hoch“ wirklich häufiger zu Aufträgen führt, zeigt erst die Pilotliste (E3).
- **Keine neuen Abrufe.** Die Prüfung nutzt nur vorhandene Website-Bewertungen, übernommene TED-Treffer und den lokalen
  GLEIF-Katalog. Ohne geladenen Katalog bzw. ohne LEI der Firma gibt es keine Signale zu Neugründung, LEI oder Konzern.
- **TED-Beleg ist die übernommene Notiz.** Die Fundstelle ist die Veröffentlichungsnummer in der Notiz der Sichtung, nicht der
  Text der Bekanntmachung selbst. Ob die Firma wirklich Auftraggeber ist, hängt an der Zuordnung in der Sichtung.
- **Stellen ohne genaue Fundstelle.** Signale aus Karriereseiten und Stellenanzeigen nennen die Quelle, aber keine Fundstelle
  nach Beleg v2. Ihre Belegqualität bleibt „schwach“, bis jemand sie bestätigt.
- **Konzernwechsel nur, was GLEIF meldet.** „Neue Mutter“ braucht ein Startdatum der Beziehung in der Datei, „nicht mehr gemeldet“
  braucht einen inaktiven Eintrag. Eine Beziehung, die in einer neuen Golden Copy einfach fehlt, ist entfernt und liefert kein Signal.
- **Massenprüfung begrenzt.** Ohne Auswahl prüft „Signale prüfen“ höchstens 500 nicht gesperrte Firmen auf einmal.

## Alarm, Protokoll-Anker, Incident- und Rollbackplan (2.0.0-dev88, AP15)

- **Nur mit erfundenen Daten geübt.** Restore auf leerem System, Alarmkette und Rollback liefen in der Entwicklungsumgebung
  mit einer erfundenen Installation und einem Webhook-Empfänger auf 127.0.0.1 (`docs/uebungen/AP15_BETRIEBSUEBUNG.md`). Auf
  einem echten Server mit echtem zweiten Ort, echtem Alarmdienst und echten Rollen ist nichts davon geübt (E6).
- **Release-Rollback nur aus git geübt (2.0.0-dev102).** Fall D der Übung holt den Code der Vorversion per `git archive`, nicht
  aus einem signierten Release-Paket, und läuft nur, wenn die git-Historie eine Vorversion enthält. Versionen bis einschließlich
  2.0.0-dev101 etikettieren eine neuere Datenbank beim Start still um; bei einem Rollback auf sie schützt nur die Reihenfolge in
  `docs/INCIDENT_UND_ROLLBACK.md` 5a (erst `zustand`, dann 5b, dann starten).
- **Anker-Ablage ist ein Ordner.** Ob er wirklich getrennt und nicht löschbar ist (eigene Platte, Netzlaufwerk, WORM-Speicher),
  entscheidet der Betreiber. Wer Schreibrechte auf Datenordner und Anker-Ordner hat, kann beide anpassen.
- **Überwachung läuft auf demselben Rechner.** Fällt der Rechner aus, kommt kein Alarm. Dagegen hilft nur eine Abfrage von
  `/healthz` und `/readyz` von außen.
- **Webhook-Ziel einmal geprüft.** Die Adresse wird vor dem Senden auf öffentliche Ziele geprüft, aber die Verbindung ist nicht
  auf die geprüfte IP festgelegt. Gegen DNS-Rebinding schützen hier nur die Ausgangsregeln (Abschnitt 7c des Handbuchs).
- **Kein Mailversand, kein SMS.** Wie aus der Meldung eine Benachrichtigung wird (Telefon, Chat, Ticket), regelt der
  Alarmdienst des Betreibers.
- **Rollen und Erreichbarkeit leer.** Der Plan nennt die Rollen. Namen, Telefonnummern und Vertretung trägt der Betreiber in
  seinen eigenen Unterlagen ein.
