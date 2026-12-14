# Eigene Lizenzen und HVD-Adapter (AP18, seit 2.0.0-dev100)

Eine Organisation kann Firmendaten eines Anbieters abrufen, mit dem sie selbst einen Vertrag hat. Dafür braucht sie ihren eigenen Schlüssel.
Außerdem ist ein Adapter für die HVD-Schnittstelle des Registerportals vorbereitet. Beides läuft nur über die Source Registry
(`sales_tool/research/sources.py`): Was dort nicht geprüft und freigegeben ist, ruft SignalDesk nicht ab.

## Stand

- **Lizenzanbieter:** Es ist noch keiner eingetragen (`ANBIETER` in `sales_tool/research/lizenz.py` ist leer). Ein Anbieter kommt erst
  hinzu, wenn der Eigentümer ihn gewählt, seine Bedingungen geprüft und ihn freigegeben hat (Entscheidung E2). Bis dahin steht unter
  Einstellungen → Datenquellen → „Lizenzen“ nur der Hinweis, dass noch kein Anbieter eingetragen ist.
- **HVD-Schnittstelle des Registerportals:** Einen amtlichen Leseendpunkt mit Spezifikation gibt es noch nicht (Probe dev97,
  Recherche dev100). Der Eintrag `registerportal_hvd` ist `ungeprueft`. Sein Host ist ein Platzhalter mit der Endung `.invalid`,
  der nie aufgelöst wird. `ENDPOINT` in `sales_tool/research/hvd.py` ist leer, deshalb ist der Adapter aus.
- **Common Crawl:** nur als Messversuch, Ergebnis in `docs/bench/ap18-archivprobe.json` (dev97).

## Regeln, die im Programm gelten

| Regel | Wo | Test |
|---|---|---|
| Ohne Schlüssel kein Abruf | `sources.assert_allowed` (Quelle mit `key='organisation'`), `lead_finder.fetch_source` (Lizenzquelle nie ohne Schlüssel, Schlüssel nie an eine andere Quelle); mit Schlüssel wird keiner Weiterleitung gefolgt (`lead_finder._NoRedirect` – urllib nähme die Kopfzeile sonst zu jedem Ziel mit) | `tests/test_ap18_anschluesse.py::WithoutKeyTests`, `RedirectTests` |
| Registry sperrt nicht freigegebene Anbieter | `sources.enabled` (Prüfstand, Schalter je Organisation), `lizenz.link`, `hvd.lookup` | `tests/test_ap18_anschluesse.py::RegistryBlocksTests`, `HvdTests::test_registry_blocks_unapproved_endpoint_even_when_live` |
| Schlüssel je Organisation, nie in der Datenbank | `credentials` (Art `lizenz:<quelle>`, je Datenbankpfad; Passwortspeicher des Betriebssystems oder nur bis zum Neustart) | `WithoutKeyTests::test_key_is_per_organisation`, `test_key_never_stored_in_database_url_or_messages` |
| Anbieter-ID statt Kopie | `license_links` speichert die ID; Speicherrecht `store_mode` der Registry: `nur_id` = Werte nur im Arbeitsspeicher (höchstens `ttl_hours`), `felder` = erlaubte Felder mit JSON-Pfad, Abrufzeit und SHA-256 der Antwort | `StorageRightTests` |
| Keine Personen | Feldzuordnung nur mit Feldern der Registry, keine Personenfelder (`lizenz.check_spec`); HVD verwirft Vertretungsberechtigte | `RegistryBlocksTests::test_spec_must_match_registry`, `HvdTests::test_approved_endpoint_returns_company_fields_only` |
| Sperre gilt | Eine gesperrte Firma (Widerspruch, Sperrliste) wird weder verknüpft noch abgerufen – geprüft beim Abruf, nicht nur beim Verknüpfen (`lizenz._lead` mit `workday.contact_lock`, HTTP 409); Entfernen der Verknüpfung bleibt möglich | `LockTests`, `ServerTests::test_locked_company_gets_409_without_connection` |
| Grenzen | Tageslimit je Organisation und Anbieter, 2 s Mindestabstand, Zeit- und Größengrenze von `lead_finder` | `StorageRightTests::test_daily_limit_and_interval` |
| Nur die Verwaltung verwaltet Schlüssel | `auth.ADMIN_WRITE_PATTERNS` (`/api/lizenzen/…`) | `ServerTests::test_only_admin_manages_keys` |

Ein Abruf liefert nur Firmendaten. Er setzt nie eine Kontakterlaubnis (Regel 3).

## Einen Lizenzanbieter eintragen (nach Freigabe E2)

1. Bedingungen des Anbieters prüfen: automatischer Abruf erlaubt? Welche Felder darf die Organisation speichern, welche exportieren?
   Personenbezug? Die Antworten gehören in den Registry-Eintrag.
2. Eintrag in `REGISTRY` (`sales_tool/research/sources.py`), zunächst als `ungeprueft`:

   ```python
   Source('anbieter_kennung', 'Anbieter (Produkt)', 'Betreiber GmbH', 'Firmendaten aus eigener Lizenz der Organisation', 'api',
          ('api.anbieter.example',), ('name', 'rechtsform', 'anschrift'), 'Vertrag der Organisation mit dem Anbieter',
          'https://anbieter.example/agb', 'JJJJ-MM', 'ungeprueft', '', 'laut Vertrag: … Abrufe je Tag', 24,
          'nur die ID beim Anbieter', 'nicht exportiert', 'Vertrag der Organisation; nur Unternehmensdaten', 'Eigentümer (E2)',
          key='organisation', store_mode='nur_id')
   ```

3. Feldzuordnung in `ANBIETER` (`sales_tool/research/lizenz.py`):

   ```python
   'anbieter_kennung': Anbieter('anbieter_kennung', 'https://api.anbieter.example', '/v1/companies/{id}',
                                felder={'name': 'company.name', 'rechtsform': 'company.legalForm', 'anschrift': 'company.address.0'},
                                auth_header='Authorization', auth_prefix='Bearer ', id_label='ID beim Anbieter', tageslimit=200)
   ```

   `lizenz.check_spec` prüft beim Laden: Die Adresse muss mit `https` beginnen und ihr Host zur Quelle gehören. Es dürfen nur Felder der Registry vorkommen und keine Personenfelder.
   Der Abfragepfad muss `{id}` enthalten. Ein Eintrag, der das nicht erfüllt, erscheint nicht als Anbieter.
4. Einen Attrappen-Test nach dem Muster von `tests/test_ap18_anschluesse.py` schreiben, mit der echten Antwortform und erfundenen Werten.
5. Nach der Freigabe in der Registry `review='freigegeben'` und `approved_by` mit Datum setzen. Danach hinterlegt jede Organisation unter
   Einstellungen → Datenquellen → „Lizenzen“ ihren eigenen Schlüssel. In der Firmenakte („Lizenzdaten“) trägt sie die ID beim
   Anbieter ein und ruft ab.

## HVD-Adapter einschalten (sobald der Endpunkt live ist)

1. Endpunkt und Spezifikation prüfen (Betreiber, Lizenz nach Durchführungsverordnung (EU) 2023/138, Grenzen).
2. In `sales_tool/research/hvd.py` `ENDPOINT` und `SPEC_URL` setzen. `LOOKUP_PATH` und `FELDER` an der Spezifikation prüfen; heute folgen
   sie den Attributnamen der Verordnung und sind eine Annahme.
3. Im Registry-Eintrag `registerportal_hvd` den Platzhalter-Host durch den echten ersetzen und Grenzen sowie Prüfdatum ergänzen. Den Attrappen-Test
   `HvdTests::test_approved_endpoint_returns_company_fields_only` an die echte Antwortform anpassen.
4. Erst nach der Freigabe durch den Eigentümer `review='freigegeben'` setzen.

## Schlüssel aufbewahren

- **Einzelplatz:** „merken“ legt den Schlüssel im Passwortspeicher des Betriebssystems ab (Schlüsselbund, Anmeldeinformationsverwaltung,
  Secret Service oder DPAPI). Ohne „merken“ gilt er bis zum Neustart.
- **Server für mehrere Organisationen:** Der Schlüssel liegt je Organisationsdatenbank getrennt. Ohne Passwortspeicher auf dem Server gilt
  er nur bis zum Neustart; die Verwaltung der Organisation hinterlegt ihn dann neu. Er steht nie in Datenbank, Sicherung, Export oder
  Protokoll.
- Wechsel und Widerruf: einen neuen Schlüssel eingeben ersetzt den alten. „Schlüssel entfernen“ löscht ihn und verwirft die Werte im
  Arbeitsspeicher.
