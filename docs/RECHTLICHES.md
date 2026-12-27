# Deutschland / DACH: Rechtliche Leitplanken für Akquise-Tools

**Wichtig: keine Rechtsberatung.** Stand 15.10.2026. Für konkrete Marketingkampagnen deutsche Rechtsberatung und Datenschutzprüfung einholen; Österreich und Schweiz haben eigene Regeln.

1. **Unerbetene Werbe-E-Mail in Deutschland**: grundsätzlich ausdrückliche vorherige Einwilligung, **auch B2B** (§ 7 Abs. 2 Nr. 2 UWG). Die Ausnahme bei Bestandskunden greift nur, wenn **alle** Voraussetzungen des § 7 Abs. 3 UWG vorliegen (im Verkaufszusammenhang erhaltene E-Mail, eigene ähnliche Leistungen, kein Widerspruch, entsprechende Hinweise bei Erhebung und jeder Verwendung). Quelle: https://www.gesetze-im-internet.de/uwg_2004/__7.html
2. **Telefonische B2B-Werbung:** Mindestens **mutmaßliche Einwilligung bezogen auf gerade diesen Telefonanruf** erforderlich (§ 7 Abs. 2 Nr. 1 UWG). Ein öffentlicher Ansprechpartner oder ein Website-Signal allein genügt nicht. IHK München warnt vor ungeprüfter Kaltakquise: https://www.ihk-muenchen.de/ratgeber/recht/werbung-fairer-wettbewerb/richtig-werben-a-z/ ; IHK Saarland https://www.saarland.ihk.de/aktuelles/telefonische-kaltakquise-nein
3. **LinkedIn-/Social-Direktnachrichten, WhatsApp, automatisierte DM-Sequenzen:** nicht als pauschal rechtsfrei behandeln. Einzelfall nach Kanal und Werbecharakter prüfen; keine Auto-Versand-Funktion in diesem MVP.
4. **DSGVO**: Personenbezogene berufliche Kontaktdaten bleiben personenbezogen. Vor der Speicherung einen Zweck und eine tragfähige Rechtsgrundlage prüfen (Art. 6), Transparenz und ggf. Informationspflichten (Art. 13/14), Datenminimierung und Aufbewahrungsfrist festlegen, Widerspruch gegen Direktwerbung (Art. 21) respektieren. Offizielle Verordnung: https://eur-lex.europa.eu/eli/reg/2016/679/oj?locale=de
5. **Blockliste statt Umgehung:** Status `nicht_kontaktieren` setzt den Prioritätsscore auf 0 und sperrt die Pipeline. Dies ersetzt keine durchgängige rechtliche/organisatorische Blocklistenlogik außerhalb der App.
6. **Technische Sicherheit:** Aktuelle Version: lokal, nur Loopback, ein Nutzer, SQLite. Kein Passwort/Login, keine TLS-Terminierung, kein AVV, keine Rollen und kein prüfbares Lösch-/Backup-Konzept. **Nicht öffentlich deployen oder sensiblen Daten anderer Mitarbeiter Zugriff gewähren.** Datenbank ist unverschlüsselt auf dem lokalen Dateisystem; OS-Verschlüsselung/Backups nach eigenen Schutzbedarfen.
7. **Datenquellen:** keine Profile scrapen, Website-Nutzungsbedingungen, Urheber- und Datenbankrechte sowie robots.txt beachten. Nur überprüfbare geschäftsbezogene Signale mit URL erfassen; keine besonderen Kategorien persönlicher Daten.
8. **KI-Nutzung:** Wenn später ein LLM angeschlossen wird, keine personenbezogenen Leads ohne geprüfte Rechtsgrundlage, Anbieter-/Datentransferprüfung und geeignete Vereinbarung an Drittanbieter übertragen. Halluzinierte Signale dürfen nicht als überprüfte Fakten verwendet werden.

## Einwilligung in diesem MVP

`opt_in` bedeutet **nur**, dass ein Anwender im CRM eine Einwilligung markiert hat – die Software kann deren Qualität, Zeitpunkt und Umfang nicht prüfen. `bestandskunde_pruefen` und `telefon_einzelfall` markieren ausdrücklich eine **ausstehende Einzelfallprüfung**, keine automatische Freigabe. Das Tool hat absichtlich **keinen Send-Endpunkt**.

## Kanal-Ampel und Art.-14-Hinweis im ersten Brief (2.0.0-dev79; Wortlaut am 17.12.2026 freigegeben)

Die Firmenakte zeigt je Firma und Person eine Ampel: **Brief grün** (Werbung per Post an Firmen ohne Widerspruch), **Telefon gelb**
(bei Kapitalgesellschaften, Genossenschaften und Vereinen; nur mit dokumentierter mutmaßlicher Einwilligung, § 7 Abs. 2 Nr. 1 UWG; grün erst mit dokumentiertem Opt-in), **E-Mail rot** ohne
dokumentierte Einwilligung (gelb bei dokumentierter Bestandskunden-Ausnahme, grün bei dokumentiertem Opt-in). Einschränkungen der
Person („keine Anrufe“, „keine E-Mails“, „nur Post“) färben den Weg rot. Jede Sperre – Widerspruch, Phase „gesperrt“, Sperrliste der
Firma, Widerspruch der Person oder ihre E-Mail bzw. ihr Name auf der Sperrliste – macht jeden Weg rot und gesperrt, auch bei
Einwilligung. Die Ampel setzt keine Erlaubnis und versendet nichts.

Der erste Briefentwurf an eine Firma bzw. Person enthält diesen Textbaustein (Platzhalter in geschweiften Klammern; Konstante
`sales_tool/kanal_ampel.py::ART14_TEXT`). **Der Eigentümer hat den Wortlaut im Abschluss-Sheet vom 17.12.2026 freigegeben (E8).**
Die schriftliche Gesamtfreigabe (R7.3) steht noch aus; sie folgt in einem gebündelten Termin.

> Hinweis nach Art. 14 DSGVO: {Name und Anschrift Ihres Unternehmens | Ihren Namen und Ihre berufliche Funktion} haben wir {Quelle,
> z. B. dem Impressum Ihrer Website (URL, abgerufen am TT.MM.JJJJ)} entnommen. Zweck: Anbahnung einer möglichen Geschäftsbeziehung
> mit Ihrem Unternehmen; wir verwenden die Angaben für dieses Schreiben und um unseren Kontakt zu dokumentieren. Rechtsgrundlage:
> Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an der Geschäftsanbahnung). Verantwortlich: {eigene Firma, Anschrift, E-Mail
> aus den Einstellungen}. Wir speichern die Angaben höchstens bis {Löschdatum | zwei Jahre}, sofern daraus keine Geschäftsbeziehung
> entsteht. Sie können Auskunft, Berichtigung, Löschung und Einschränkung der Verarbeitung verlangen und sich bei einer Datenschutzaufsichtsbehörde beschweren.
>
> Widerspruch gegen Direktwerbung
>
> Sie können der Verarbeitung Ihrer Daten für Direktwerbung jederzeit widersprechen (Art. 21 DSGVO). Eine Nachricht an die genannte Anschrift genügt. Danach verwenden wir Ihre Daten nicht mehr für Direktwerbung.

Die Datenschutzansicht stellt die frühesten noch offenen Monatsfristen an den Anfang. Die Monatsfrist läuft ab
Erhebung, auch wenn noch kein Brief erstellt wurde. Beim ersten Kontakt oder bei früherer Offenlegung kann die
Information früher erforderlich sein. Eine ausdrücklich bestätigte Postaufgabe mit vollständigem Hinweis wird beim
passenden Datenschutzdatensatz mit derselben Quelle dokumentiert. Empfänger, ggf. Datenschutzbeauftragte,
Drittlandbezüge, konkrete Aufbewahrungsregeln und den Einsatz im Einzelfall vor echter Ansprache fachlich prüfen.

**Telefon ist eine Empfehlung (E8, Entscheidung des Eigentümers vom 27.12.2026, seit dev110).** Sie folgt dem geltenden deutschen Recht:
§ 7 Abs. 2 Nr. 1 UWG verlangt bei Unternehmen mindestens eine mutmaßliche Einwilligung. Nach dem Urteil des EuGH vom 19.11.2026
(C-528/25, https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:62025CJ0528) genügt sie bei natürlichen Personen nicht, auch wenn sie
gewerblich handeln. SignalDesk zeigt deshalb ohne ausdrückliche Einwilligung „nicht empfohlen“ bei Einzelunternehmen, e. K. und Freiberuflern.
Dasselbe gilt vorsichtshalber bei GbR, OHG, KG, PartG und ungeklärter Rechtsform, weil das Urteil dazu nichts sagt. Die Empfehlung sperrt
nichts: Du entscheidest selbst. Ein dokumentierter Grund bleibt für jede Telefonfreigabe Pflicht, und eine Kontaktsperre gilt immer.

Entscheidungen vom 17.12.2026 (E8, Abschluss-Sheet): Das optionale NLP-Profil (R2.5) ist gestrichen; die Frage nach den Rechten an seinen Trainingsdaten entfällt. Ein
Entwurf für die Auftragsverarbeitung liegt in `docs/AVV_ENTWURF.md` und muss noch rechtlich geprüft werden. Die übrigen Fragen
werden in einem Termin gebündelt geklärt.

Für den gebündelten Termin bleiben offen: ob der Hinweis für juristische Personen ohne Personenbezug entfallen darf; ob Kategorien, Empfänger und
Speicherdauer so genügen; ob ein Hinweis im ersten Brief „spätestens zum Zeitpunkt der ersten Mitteilung“ (Art. 14 Abs. 3 lit. b)
erfüllt; ob die Empfehlung für Telefon (Personengesellschaften, persönliche Durchwahl in einer GmbH) und die Ampel-Regel für E-Mail (Bestandskunden-Ausnahme) so stehen bleiben.

## Praktisch risikoärmere Akquisepfade

Fachlicher Inbound-Content, gezielte Suchmaschinen-/ggf. Ads-Landingpages mit freiwilligem Kontaktformular, persönliche Empfehlungen mit Einverständnis, Netzwerkgespräche auf Veranstaltungen, Angebote auf konkret angefragte Leistungen und seriöses Bestandskundenmanagement nach Prüfung der Voraussetzungen.

## Entscheider-Recherche / Lusha-Erweiterung (v0.5)

Geschäftliche Kontaktdaten natürlicher Personen sind personenbezogene Daten. Eine API-Lizenz oder öffentlich zugängliche Durchwahl stellt keine Werbeeinwilligung dar. Für jede Verarbeitung sind DSGVO-Rechtsgrundlage, Zweckbindung, Datenminimierung, Informationspflichten (insbesondere bei indirekter Datenerhebung, Art. 14 DSGVO), Lösch- und Widerspruchsmöglichkeiten sowie gegebenenfalls internationale Datentransfers zu prüfen. Relevante Quellen und rechtmäßige Gründe für die Kontaktaufnahme dokumentieren.

Telefonakquise im B2B-Bereich erfordert nach § 7 UWG mindestens eine anhand konkreter Umstände tragfähige mutmaßliche Einwilligung; allgemeine Relevanz der angebotenen Leistung genügt nicht. Werbliche E-Mails benötigen grundsätzlich ein vorheriges Opt-in bzw. müssen die eng gefasste Bestandskunden-Ausnahme erfüllen. Eine Do-Not-Call-Sperre und persönliche Widersprüche sind zu beachten. SignalDesk versendet keine Nachrichten und tätigt keine Anrufe.


## v0.6 Eigene Recherche statt kommerzieller Kontaktdatenanbieter

Personenbezogene Kontaktdaten sind auch dann nicht automatisch frei verwendbar, wenn sie auf der Unternehmenswebsite stehen. Recherche nur aus Quellen mit zulässigem Abruf, keine social-network Scraper oder Nummern-Enumeration; nach Datenschutzrecht Rechtsgrundlage, Art.-14-Informationspflichten, Zweckbindung und Widerspruchs-/Löschprozesse prüfen. § 7 UWG bleibt unabhängig davon für Werbung maßgeblich. Das Programm sieht keine automatische Kontaktaufnahme vor. Siehe `docs/EIGENE_ENTSCHEIDER_RECHERCHE_V06.md`.

## v1.14 Mitgeliefertes Ortsverzeichnis und Quellen-Check

- **Ortsverzeichnis** (`sales_tool/data/gemeinden_de.json`): Es stammt aus dem GeoNames-Postleitzahlen-Export für Deutschland, Lizenz **CC BY 4.0**.
  - Pflicht ist die Namensnennung „Ortsdaten: GeoNames (www.geonames.org)“. Sie steht in der Datei, im Suchfortschritt und in der README.
  - Erzeugt wird die Datei mit `tools/build_gemeinden.py`.
  - Enthalten sind nur Orte, Kreisschlüssel, Koordinaten und Postleitzahlen. Es gibt keine Personendaten.
  - Großkunden-Postleitzahlen mit Firmen- und Behördennamen werden beim Bau ausgelassen.
- **Quellen-Check:** Er stellt je Quelle eine winzige Testanfrage, nur auf ausdrücklichen Knopfdruck und höchstens einmal pro Minute. Gespeichert wird nur das Ergebnis im Arbeitsspeicher.
- **Fair Use der offenen Quellen:**
  - Wikidata wird automatisch getaktet: normal 2 s Abstand, bei einer Störung („1 Anfrage pro Minute“) 65 s.
  - Nach einer HTTP-429 mit Wartezeit fragt SignalDesk bis zum Ablauf der Wartezeit nicht erneut an.
  - Nicht erreichbare OpenStreetMap-Server werden 10 Minuten übersprungen.
