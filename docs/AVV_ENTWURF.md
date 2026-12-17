# Entwurf: Vertrag zur Auftragsverarbeitung (Art. 28 DSGVO) für den SignalDesk-Server

Stand 2.0.0-dev103 · **Entwurf zur Rechtsprüfung (E8) – keine Rechtsberatung, so nicht unterschreiben.**
Angelegt auf Entscheidung des Eigentümers im Abschluss-Sheet vom 17.12.2026 („AVV-Entwurf vorbereiten“). Platzhalter stehen in
eckigen Klammern. Die technischen Angaben beschreiben, was SignalDesk heute tatsächlich tut, mit Verweis auf die Stelle im Repository;
alles, was Betrieb oder Vertrag erst festlegen müssen, ist als **offen** markiert.

Gilt nur für den Betrieb als Server für mehrere Organisationen (`sales_tool/multi_server.py`). Die Einzelplatzversion läuft beim
Kunden selbst; dort gibt es keine Auftragsverarbeitung durch den Anbieter.

---

## § 1 Parteien und Gegenstand

1. Auftraggeber (Verantwortlicher): [Kundenfirma, Anschrift] – nutzt SignalDesk für die eigene Recherche und Vertriebsarbeit.
2. Auftragnehmer (Auftragsverarbeiter): [Betreiber des SignalDesk-Servers, Anschrift].
3. Gegenstand: Bereitstellung und Betrieb des SignalDesk-Servers, in dem der Auftraggeber eigene Daten zu Firmen, Ansprechpersonen,
   Gesprächen, Angeboten und Rechnungen speichert und verarbeitet. Der Auftragnehmer verarbeitet diese Daten nur, um den Dienst
   bereitzustellen (Speichern, Sichern, Wiederherstellen, Fehlerbehebung).
4. Dauer: Laufzeit des Hauptvertrags vom [Datum]; § 9 gilt darüber hinaus.

## § 2 Art der Daten und betroffene Personen

| Kategorie | Beispiele in SignalDesk | Betroffene |
|---|---|---|
| Geschäftliche Kontaktdaten | Name, Funktion, geschäftliche Telefonnummer und E-Mail – nur mit Fundstelle (Regel 6) | Ansprechpersonen bei Firmen, Einzelunternehmer |
| Gesprächs- und Vorgangsdaten | Gesprächsnotizen, Termine, Entwürfe, Angebote, Widersprüche | dieselben |
| Rechnungsdaten | Rechnungsempfänger, Positionen, Zahlungsstand | Kunden des Auftraggebers |
| Nutzerkonten | Anmeldename, Rolle, Anmeldezeitpunkte, zweiter Faktor | Beschäftigte des Auftraggebers |

Keine besonderen Kategorien nach Art. 9 DSGVO vorgesehen. SignalDesk legt Personen nie automatisch an und erzeugt keine
Kontaktdaten aus Mustern (Regel 5); Kandidaten bleiben bis zur Prüfung durch einen Menschen außerhalb der Kontakte.

## § 3 Weisungen

1. Der Auftragnehmer verarbeitet die Daten nur auf dokumentierte Weisung des Auftraggebers. Die Weisungen ergeben sich aus diesem
   Vertrag und aus den Einstellungen, die der Auftraggeber in seiner Organisation selbst vornimmt.
2. Der Auftragnehmer versendet keine Nachrichten im Namen des Auftraggebers. SignalDesk hat keinen Versandweg (Regel 4); einzige
   Ausnahme ist das Ablegen eines Entwurfs im Entwürfe-Ordner eines vom Auftraggeber eingerichteten Postfachs.
3. Hält der Auftragnehmer eine Weisung für rechtswidrig, sagt er das unverzüglich.

## § 4 Vertraulichkeit

Personen, die beim Auftragnehmer Zugang zum Server haben, sind schriftlich zur Vertraulichkeit verpflichtet. [Liste der Rollen: offen]

## § 5 Technische und organisatorische Maßnahmen (Art. 32)

Was SignalDesk heute umsetzt (mit Nachweis im Repository):

| Maßnahme | Umsetzung | Stelle |
|---|---|---|
| Trennung der Mandanten | eine Datenbank je Organisation; Sitzung, Auftrag, Export und Wiederherstellung wirken nur in ihr | `sales_tool/tenancy.py`, Regel 8 |
| Zugang | Anmeldung je Konto, zweiter Faktor für Verwaltungskonten mit Übergangsfrist | `docs/BETRIEB_SERVER.md` Abschnitt 3 |
| Sicherung | signierte Sicherungen (Ed25519) je Organisation, Wiederherstellung prüft Prüfsumme, Schema und Organisation | `docs/BETRIEB_SERVER.md` Abschnitt 6 |
| Ausgang | ausgehender Netzverkehr nur für den kontrollierten Abruf öffentlicher Ziele (Egress Default-Deny) | `deploy/egress/egress.nft` |
| Protokolle | Betriebsprotokoll mit Anker gegen nachträgliche Änderung | `docs/BETRIEB_SERVER.md` Abschnitt 4a |
| Löschfristen | Personendaten mit abgelaufener Frist werden angezeigt und auf Freigabe gelöscht | `sales_tool/quality.py` |
| Sperren | Widersprüche gehen weder durch Import noch durch Wiederherstellung verloren | Regeln 1 und 2 |
| Vorfälle | Ablauf für Sicherheitsvorfälle und Rückfall auf die Vorversion | `docs/INCIDENT_UND_ROLLBACK.md` |

**Offen (Betrieb, E6):** Standort und Anbieter des Rechenzentrums (gewünscht: Deutschland), Verschlüsselung der Datenträger,
Zutrittskontrolle beim Anbieter, Aufbewahrungsort der Sicherungskopien, unabhängige Sicherheitsprüfung (E7).

## § 6 Unterauftragsverarbeiter

1. Vorgesehen: [Hosting-Anbieter, Standort Deutschland] für Server und Sicherungen. **Offen bis E6.**
2. Weitere Unterauftragsverarbeiter nur nach vorheriger Information des Auftraggebers mit Widerspruchsmöglichkeit von [vier Wochen].
3. Keine Übermittlung in Drittländer vorgesehen.
4. SignalDesk ruft auf Anweisung des Nutzers öffentliche Quellen ab (Firmen-Websites, GLEIF, Wikidata, OpenStreetMap, TED). Diese
   Stellen erhalten dabei keine Daten des Auftraggebers außer der abgefragten Adresse bzw. dem Suchbegriff. Ob das rechtlich als
   Übermittlung zu werten ist: **in der Rechtsprüfung klären.**

## § 7 Unterstützung des Auftraggebers

1. Betroffenenrechte: Der Auftraggeber kann Auskunft, Berichtigung, Löschung und Widerspruch in SignalDesk selbst bearbeiten
   (Datenschutzansicht, Sperrliste). Der Auftragnehmer hilft auf Anfrage innerhalb von [Frist].
2. Meldung von Verletzungen: Der Auftragnehmer meldet eine Verletzung des Schutzes personenbezogener Daten unverzüglich, spätestens
   innerhalb von [24] Stunden nach Kenntnis, mit den Angaben nach Art. 33 Abs. 3 DSGVO, soweit bekannt.

## § 8 Kontrollen

Der Auftraggeber darf die Einhaltung prüfen oder durch einen Prüfer prüfen lassen, nach Anmeldung mit [Frist]. Der Auftragnehmer
stellt Nachweise bereit, insbesondere den Bericht der unabhängigen Sicherheitsprüfung (E7), sobald er vorliegt.

## § 9 Ende des Auftrags

1. Nach Vertragsende erhält der Auftraggeber auf Wunsch einen vollständigen Export seiner Organisation
   (`sales_tool/tenancy.py::export_organization`).
2. Danach löscht der Auftragnehmer die Datenbank der Organisation und – nach Ablauf der Aufbewahrung der Sicherungen von
   [Zeitraum] – deren Sicherungen und bestätigt die Löschung in Textform.
3. Festgeschriebene Rechnungen unterliegen eigenen Aufbewahrungspflichten des Auftraggebers (GoBD); der Export enthält sie.

## § 10 Schlussbestimmungen

[Haftung, Rangfolge zum Hauptvertrag, Schriftform, Gerichtsstand – von der Rechtsberatung zu ergänzen.]

---

### Fragen für die gebündelte Rechtsprüfung (E8)

1. Genügt dieser Aufbau für Art. 28 Abs. 3 DSGVO, oder fehlen Pflichtangaben?
2. Ist der Abruf öffentlicher Quellen (§ 6 Nr. 4) eine Übermittlung an Dritte?
3. Welche Frist für Unterstützung und Meldung ist für Kleinunternehmen als Kunden angemessen?
4. Wie lange dürfen Sicherungen nach Vertragsende aufbewahrt werden?
