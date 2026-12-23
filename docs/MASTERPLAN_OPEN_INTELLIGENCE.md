# Masterplan: Vom Vertriebsarbeitsplatz zur Open Intelligence Plattform

> **Erzeugt aus [`plan/open_intelligence.json`](plan/open_intelligence.json) mit `python tools/plan_status.py --write` – nicht von Hand ändern.**
> Quelle: [Architektur- und Masterplan vom 25.11.2026](quellen/SignalDesQ_Architektur_Masterplan_2026-11-25.pdf) · Referenzstand main 56632442 (2.0.0-dev65), Planstand 25.11.2026 · eingearbeitet in 2.0.0-dev66 (R0 abgeschlossen in 2.0.0-dev67). Status je Paket: **offen** = noch nicht begonnen, **teilweise** = Grundlage im Code vorhanden, Abnahme noch nicht erfüllt, **erledigt** = umgesetzt und automatisch geprüft (mit Version und Nachweis) – nicht praxisvalidiert, **blockiert** = wartet auf eine Entscheidung oder einen Nachweis außerhalb des Engineerings.

**Empfohlener Kurs.** Den lokalen Kern bewahren. Öffentliche Unternehmensdaten über kontrollierte Recherche, nachvollziehbare Belege und eine Organisationsansicht verwertbar machen. SaaS erst nach messbarem Produktnutzen und geschlossenen Sicherheits-Gates.

**Produktversprechen.** Recherchiere nachvollziehbar, wer für dein Angebot relevant ist und welche Bedarfshinweise es gibt – mit belegten Fakten, transparenten Lücken und ohne verpflichtende Datenanbietergebühren.

**Wirtschaftlicher Kernindikator.** Kosten und Zeit je korrekt identifiziertem, relevantem und überprüftem Ansprechpartner. **Priorisierung:** Zuerst richtig finden, dann richtig zuordnen, erst danach visualisieren.

**Stand aller 56 Arbeitspakete:** 1 offen · 9 teilweise · 38 erledigt · 8 blockiert.

## Inhalt

1. [Unverhandelbare Regeln](#unverhandelbare-regeln)
2. [Phasen und kritischer Pfad](#phasen-und-kritischer-pfad)
3. [Arbeitspakete je Phase](#arbeitspakete-je-phase)
4. [Sicherheitsbefunde F01–F12](#sicherheitsbefunde-f01f12)
5. [Kennzahlen und Gates](#kennzahlen-und-gates)
6. [Reifeprofil](#reifeprofil)
7. [Technologieregister](#technologieregister)
8. [Skills](#skills)
9. [Entscheidungen außerhalb des Engineerings](#entscheidungen-außerhalb-des-engineerings)
10. [Bezug zur bisherigen Roadmap](#bezug-zur-bisherigen-roadmap)
11. [UX-Programm U1–U10](#ux-programm-u1u10)
12. [So wird der Plan gepflegt](#so-wird-der-plan-gepflegt)

## Unverhandelbare Regeln

1. Lokale Installation, Offline-Modus, Buchhaltung, Angebote, CRM, Kontakt- und Sperrregeln bleiben funktionsfähig; der Kern braucht keine kostenpflichtigen Daten-APIs, API-Keys oder externe KI.
2. Keine automatisierte Werbeansprache. Eine Rolle, ein Bedarfssignal oder eine Adresse ist keine Werbeerlaubnis.
3. Keine erfundenen Namen, Kontaktwege, Quellen, Hierarchien, Scores oder Testergebnisse; kein Claim ohne prüfbaren Beleg.
4. Öffentliche Zugänglichkeit ist keine Nutzungserlaubnis: keine Umgehung von Zugriffssperren, CAPTCHAs, robots-Regeln oder Plattformbedingungen; kein LinkedIn-/XING-/Suchmaschinen-Scraping, keine Massenabrufe.
5. Nur zweckgebundene berufliche Angaben; keine privaten oder sensiblen Daten. Personenbezogene Kandidaten bleiben bis zur menschlichen Prüfung außerhalb der CRM-Kontakte.
6. Externe Texte und Dokumente sind Daten, keine Befehle. Parser und Modelle arbeiten ohne Netz-, Schreib- oder Shell-Rechte.
7. Namensgleichheit ist kein Identitätsbeweis; zwei bestätigte Rollen beweisen keine Hierarchie.
8. Keine öffentliche Registrierung oder Produktivfreigabe bei offenen hohen/kritischen Befunden, fehlender Gegenprüfung oder ungetesteter Wiederherstellung.
9. Rote Release-Gates werden behoben, nicht deaktiviert. Ein Fehler ist ein Teilergebnis, kein negativer Befund.
10. Diese Planquelle und docs/ROADMAP.md sind die einzigen Statusquellen; Berichte trennen Ist, getestet, geplant, blockiert und nicht gemessen.

## Phasen und kritischer Pfad

Durchgezogene Pfeile: kritischer Pfad R0 → R1 → R2 → R4 → R5 → R7. Gestrichelt: parallel (R3 nach R1; R6 beginnt nach R0 und muss vor R7 abgeschlossen sein).

```mermaid
flowchart LR
  R0["R0 · Baseline & Governance<br>1–2 Wochen"]
  R1["R1 · Quellen, Discovery & Identität<br>2–3 Wochen"]
  R2["R2 · Extraktion & Kandidaten-Sichtung<br>2–3 Wochen"]
  R3["R3 · Dokumente & Konzernbeziehungen<br>2–3 Wochen"]
  R4["R4 · Organisationsgraph, Buying Center & Dossier<br>2–3 Wochen"]
  R5["R5 · Lokaler Pilot (M21)<br>2–3 Wochen"]
  R6["R6 · Staging & Sicherheit<br>2–4 Wochen"]
  R7["R7 · Öffentlicher Start<br>nach Freigabe"]
  R0 --> R1
  R1 --> R2
  R1 -.-> R3
  R2 --> R4
  R4 --> R5
  R0 -.-> R6
  R5 --> R7
  R6 -.-> R7
```

| Phase | Name | Aufwand* | Beginnt nach | Ziel | Abnahme (Gate) | Pakete |
|---|---|---|---|---|---|---|
| **R0** | Baseline & Governance | 1–2 Wochen | – | Reproduzierbare Ausgangslage, eine Versionswahrheit, verbindliche Regeln, Skills und Sicherheits-Gates, bevor neue Recherchefunktionen entstehen. | Reproduzierbare Baseline (Unit, Browser, Python 3.10/3.13, CI-Matrix) mit Commit dokumentiert<br>Je Befund F01–F12 ein Verantwortlicher und ein Nachweisweg<br>README/ROADMAP/Einschränkungen nennen die aktuelle Version | 8 erledigt |
| **R1** | Quellen, Discovery & Identität | 2–3 Wochen | R0 | Nur erlaubte Quellen, gezielte Seitensuche auf bekannten Websites, verlässliche Firmenidentität und eine unabhängige Referenzliste. | Source Registry sperrt ungeprüfte Quellen<br>Domain-Referenztest auf der Referenzliste gemessen (Company Match Precision)<br>Keine Regression im Abruf (Benchmark tools/bench_fetch.py) | 1 teilweise · 5 erledigt · 1 blockiert |
| **R2** | Extraktion & Kandidaten-Sichtung | 2–3 Wochen | R1 | Personen und Rollen aus strukturierten und unstrukturierten Seiten mit vollständigem Beleg; Sichtung ohne automatische CRM-Übernahme. | Präzision und Recall der Rollen auf der Referenzliste gemessen<br>Sperren erreichen Kandidaten<br>Kein Kandidat gelangt ohne menschliche Freigabe ins CRM | 2 teilweise · 4 erledigt |
| **R3** | Dokumente & Konzernbeziehungen | 2–3 Wochen | R1 | PDF/XML/CSV sicher und isoliert auswerten; GLEIF-Level-2-Beziehungen als belegte Konzernkanten. Läuft parallel nach R1; nicht auf dem kritischen Pfad. | Dokumentgrenzen (Größe, Zeit, Seiten) erzwungen<br>Jeder Wert mit Seiten- bzw. Feldbeleg<br>Parser ohne Netz- und Dateisystemzugriff außerhalb seines Arbeitsordners | 5 erledigt |
| **R4** | Organisationsgraph, Buying Center & Dossier | 2–3 Wochen | R2 | Belegte Rollen-, Abteilungs- und Konzernbeziehungen in der Firmenakte; Buying Center und Sales-Dossier mit getrennten Bewertungen. | Null unbelegte bestätigte Kanten<br>UX-Test der Graph-Ansicht<br>Fit, Quellenqualität, Rollenrelevanz und bestätigter Bedarf getrennt | 6 erledigt · 1 blockiert |
| **R5** | Lokaler Pilot (M21) | 2–3 Wochen | R4 | Messung an mindestens 100 Firmen und mit echten Pilotaufgaben; Fehler beheben; Kernabläufe regressionsgeprüft. | Referenzmessung an ≥ 100 Firmen gegen die Zielwerte<br>≥ 80 % der Pilotaufgaben ohne Hilfe, keine Datenverluste<br>Restore und fachliche Exporte (Angebot, Rechnung) regressionsgeprüft | 1 offen · 3 erledigt · 2 blockiert |
| **R6** | Staging & Sicherheit | 2–4 Wochen | R0 | Isoliertes Staging, Betriebs- und Sicherheitsmaßnahmen F05–F12, unabhängige Nachprüfung, geschlossene Beta. Betriebsmaßnahmen beginnen früh parallel; die Freigabe (Gate) liegt vor R7. | Unabhängige Security-Nachprüfung je Commit/Artefaktdigest bestanden<br>Restore auf leerem System geübt<br>Geschlossene Beta nur nach Freigabe | 3 teilweise · 7 erledigt · 2 blockiert |
| **R7** | Öffentlicher Start | nach Freigabe | R5, R6 | Support, Betrieb, Tarif und Onboarding; öffentlicher Start nur bei erfüllten Gates. | Alle Gates erfüllt<br>Incident- und Rollbackplan geübt | 3 teilweise · 2 blockiert |

\* Grobe Schätzung des Plans für einen Entwickler mit Claude-Unterstützung, ohne Garantie; R0–R6 seriell etwa 13–21 Wochen. Abhängigkeiten und Freigaben gehen vor Kalenderdaten.

## Arbeitspakete je Phase

### R0 – Baseline & Governance

*Reproduzierbare Ausgangslage, eine Versionswahrheit, verbindliche Regeln, Skills und Sicherheits-Gates, bevor neue Recherchefunktionen entstehen.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R0.1** | Baseline messen und dokumentieren | P0 | erledigt | Engineering | – | Baseline-Bericht mit Commit, Zählern und Laufzeiten<br>Kein übersprungener Browser-Test |
| **R0.2** | Versionswahrheit | P0 | erledigt | Engineering | – | Test schlägt fehl, wenn eine Statusquelle eine andere Version nennt |
| **R0.3** | CLAUDE.md mit unverhandelbaren Regeln | P0 | erledigt | Engineering | – | Jede Regel verweist auf die Stelle im Code oder Test, die sie durchsetzt |
| **R0.4** | Skills-Register und Skill dependency-security | P0 | erledigt | Engineering | – | Jeder Skill mit Auslöser, Ein-/Ausgabe, Abnahmetest und Grenzen<br>Externe Originale mit Commit gepinnt |
| **R0.5** | Dependency- und Code-Gates in CI | P0 | erledigt | Engineering | R0.4 | CI rot bei bekannter Schwachstelle oder Geheimnis (Code und Historie)<br>Keine ungeprüften Downloads: Werkzeuge nur mit Hash bzw. SHA-256 |
| **R0.6** | Security-Gate-Matrix F01–F12 | P0 | erledigt | Engineering | – | Jeder Befund mit Verantwortlichem, Gate-Tests (existieren, automatisch geprüft) und offenem Nachweis<br>Weg der externen Nachprüfung beschrieben (docs/SICHERHEITS_NACHPRUEFUNG.md); Termin ist Entscheidung E7 |
| **R0.7** | Gate-Tests Sperre und Mandant über alle Wege | P0 | erledigt | Engineering | – | Ein Test je Weg, der ohne die Regel rot wird |
| **R0.8** | Planstruktur und Phasenzuordnung | P0 | erledigt | Engineering | – | Strukturtest grün; generierte Dokumente aktuell |

- **R0.1 Baseline messen und dokumentieren.** HEAD, Version, Unit- und Browser-Suite, Python 3.10/3.13, CI-Matrix, übersprungene Tests mit Grund, Laufzeiten; Ergebnis als docs/BASELINE_<version>.md.
  Baut auf: `tools/run_e2e.py`, `tools/perf_report.py`, `.github/workflows/tests.yml`, `.claude/skills/qa-release-gate`.
  Neu: `tools/baseline.py`, `docs/BASELINE_<version>.md`.
  Stand: 2.0.0-dev67: tools/baseline.py (Unit Python 3.13 und 3.10, Browser) → docs/BASELINE_2.0.0-dev67.md mit Commit, Zählern, Überspringungen samt Grund, Fehlermeldungen und Laufzeiten. Vier Läufe deckten zwei Wettläufe in Tests auf (behoben) und einen seltenen Fehler im Browser-Test test_company_file_page (offen, siehe R5.4).
- **R0.2 Versionswahrheit.** README, ROADMAP und EINSCHRAENKUNGEN nennen die Version aus sales_tool/__init__.py; ein Test verhindert neue Abweichungen.
  Baut auf: `sales_tool/__init__.py`, `CHANGELOG.md`.
  Neu: `tests/test_plan_structure.py`.
  Stand: 2.0.0-dev66, tests/test_plan_structure.py (test_status_sources_name_current_version).
- **R0.3 CLAUDE.md mit unverhandelbaren Regeln.** Regeln aus Abschnitt A des Masterauftrags und dieser Planquelle als CLAUDE.md; Verweis auf serverseitige Kontrollen (Sperren, Belege, Mandanten).
  Baut auf: `.claude/skills/privacy-and-contact-guardrails`.
  Neu: `CLAUDE.md`, `tests/test_claude_rules.py`.
  Stand: 2.0.0-dev67: CLAUDE.md mit 11 Regeln, jede mit Durchsetzungsstelle und Test; tests/test_claude_rules.py prüft, dass alle Verweise existieren und kein Versand-Code vorhanden ist.
- **R0.4 Skills-Register und Skill dependency-security.** docs/SKILLS_REGISTRY.md: Auswahl externer Skills (Original-Repo, gepinnter Commit, Lizenz, Ausführungsrechte, Zweck); keine blind installierten Marketplaces, Hooks oder MCP-Server. Projekt-Skill dependency-security.
  Baut auf: `.claude/skills/`.
  Neu: `docs/SKILLS_REGISTRY.md`, `.claude/skills/dependency-security/SKILL.md`, `tests/test_skills_registry.py`.
  Stand: 2.0.0-dev67: docs/SKILLS_REGISTRY.md (Projekt-Skills, Werkzeuge mit Pin und Lizenz, Kandidaten nicht installiert), Skill dependency-security; tests/test_skills_registry.py prüft Format und Registrierung. 2.0.0-dev70: externes Original Ponytail (MIT, Commit und SHA-256 gepinnt, nur Text, ohne Hooks) als Skill ponytail; Entwicklungswerkzeug Graphify 0.9.106 mit Hashes (tools/requirements-lock-graphify.txt) nur über tools/code_graph.py; Prüfung tests/test_code_graph_tool.py.
- **R0.5 Dependency- und Code-Gates in CI.** pip-audit bzw. OSV-Scanner gegen die Lockfiles, Gitleaks, Ruff (nur Fehlerklassen), Ergebnisse in CI; BESTANDTEILE.md um Advisory-Status ergänzen.
  Baut auf: `tools/make_lock.py`, `tools/make_sbom.py`, `docs/BESTANDTEILE.md`.
  Neu: `.github/workflows/tests.yml` (Job audit), `tools/requirements-lock-dev.txt`, .gitleaks.toml, `tests/test_ci_gates.py`.
  Stand: 2.0.0-dev67: CI-Job „audit“ (pip-audit über alle Lockdateien, Ruff E9/F63/F7/F82, Gitleaks über Code und Historie mit Versions- und SHA-256-Pin); Werkzeuge aus tools/requirements-lock-dev.txt mit Hashes; tests/test_ci_gates.py. Erster Lauf fand filelock 4.1.0 mit 17 Schwachstellen in der Werkzeug-Lock → behoben (Python 3.12–3.13, filelock 4.2.10). CI-Lauf 220 fand im Audit-Job ein fehlendes typing-extensions (Auflösung unter falscher Python-Version); dieselbe Ursache machte die Variante „team“ unter Python 3.10 uninstallierbar → make_lock löst je Version mit passendem Interpreter auf; Probe-Installation aller Lockdateien in jedem Unit-Job.
- **R0.6 Security-Gate-Matrix F01–F12.** Je Befund des Prüfberichts vom 24.11.: Stand, Verantwortlicher, Gate-Test, offener Nachweis, Paket in R6. Planung der unabhängigen Nachprüfung.
  Baut auf: `docs/SICHERHEITSPRUEFUNG_2026-11-24.md`, `docs/PRODUCT_MATURITY_AUDIT.md` (SDQ-033 bis SDQ-043), `tests/test_sdq033_pruefbericht.py`.
  Neu: `docs/SICHERHEITS_NACHPRUEFUNG.md`, Felder verantwortlich/gate_tests/offen je Befund.
  Stand: Matrix mit Verantwortlichen, Gate-Tests und offenem Nachweis je Befund in dieser Planquelle (Planprüfung prüft, dass jeder Test existiert); Ablauf in docs/SICHERHEITS_NACHPRUEFUNG.md (2.0.0-dev67, tests/test_plan_structure.py).
- **R0.7 Gate-Tests Sperre und Mandant über alle Wege.** Negativtests: gesperrte Firma und fremde Organisation über Import, Hintergrundjob, Export, Restore und Recherche; Kennzahl „0 Tenant-/Sperrverletzungen“.
  Baut auf: `tests/test_sdq014_multi_tenant.py`, `tests/test_sprintS5_workday.py`, `sales_tool/company_data.py` (check_suppressed), `sales_tool/workday.py` (contact_lock).
  Neu: `tests/test_gate_isolation.py`, research/jobs.blocked_reason, backup_restore.keep_suppressions.
  Stand: 2.0.0-dev67, tests/test_gate_isolation.py (13 Fälle: Import, Auftrag, Export, Wiederherstellung, Mandant; 7 davon ohne die dev67-Korrekturen rot).
- **R0.8 Planstruktur und Phasenzuordnung.** Diese Planquelle, generierter Masterplan und Roadmap-Abschnitt, Strukturtest.
  Baut auf: `docs/ROADMAP.md`.
  Neu: `docs/plan/open_intelligence.json`, `tools/plan_status.py`, `docs/MASTERPLAN_OPEN_INTELLIGENCE.md`, `tests/test_plan_structure.py`.
  Stand: 2.0.0-dev66, tests/test_plan_structure.py.

### R1 – Quellen, Discovery & Identität

*Nur erlaubte Quellen, gezielte Seitensuche auf bekannten Websites, verlässliche Firmenidentität und eine unabhängige Referenzliste.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R1.1** | Source Registry als zwingende Sperre | P0 | erledigt | Engineering | R0.3 | Abruf einer nicht freigegebenen Quelle wird serverseitig abgewiesen (Test)<br>Quellenstatus in Einstellungen → Datenquellen |
| **R1.2** | Skill research-source-policy | P0 | erledigt | Engineering | R0.4 | Auslöser, Prüfpunkte und Beispiel wie bei den bestehenden Skills |
| **R1.3** | Discovery auf bekannten Websites | P0 | erledigt | Engineering | R1.1, R1.4 | Benchmark: mehr relevante Seiten bei gleichem Seitenbudget<br>XML ohne externe Entitäten (Test mit XXE-Beispiel) |
| **R1.4** | Recherchemodi und Jobbudgets | P0 | erledigt | Engineering | – | Budgetüberschreitung bricht sauber ab und zeigt Teilergebnis (Test)<br>Keine unendlichen Wiederholungen |
| **R1.5** | Firmenidentität: Rechtsträger, Marke, Domain | P0 | teilweise | Engineering | – | Company Match Precision ≥ 95 % auf der Referenzliste<br>Konfliktfälle bleiben getrennt (Regressionstests) |
| **R1.6** | Referenzliste und Recherche-Benchmark (≥ 100 Firmen) | P0 | blockiert | Eigentümer | – | Zähler/Nenner, Fehlklassifikationen und Stichprobenunsicherheit dokumentiert |
| **R1.7** | Skill research-benchmark | P1 | erledigt | Engineering | R0.4 | Skill verlangt Messung vor Freigabe einer neuen Extraktionsregel |

- **R1.1 Source Registry als zwingende Sperre.** Je Quelle: ID, Betreiber, Zweck, Zugriffsart, erlaubte Felder, Lizenz/Nutzungsbedingungen, Prüfdatum, Freigabe, Rate/TTL, Speicher- und Exportrechte, Rechtsgrundlage, Verantwortlicher. Ungeprüfte Quellen standardmäßig aus; Abrufstatus, Datenalter und Nichtverfügbarkeit sichtbar.
  Baut auf: `sales_tool/lead_finder.py` (SOURCES, SDQ-008), `sales_tool/research/settings.py`, `sales_tool/netpolicy.py`, `sales_tool/research/policy.py`.
  Neu: `sales_tool/research/sources.py` (SourceRegistry), Tabelle source_policies.
  Stand: 2.0.0-dev69: sales_tool/research/sources.py (Registry mit allen Pflichtfeldern, Sperre an lead_finder.fetch_source, research.fetchers.fetch und website_analyzer.public_url; nicht eingetragene und gesperrte Hosts nie abgerufen; je Organisation ausschaltbar, Einstellung source_policies statt eigener Tabelle), Einstellungen → Datenquellen → Freigaben, tests/test_r1_source_registry.py; E2 am 26.11.2026 entschieden: alle sechs abgerufenen Quellen freigegeben.
- **R1.2 Skill research-source-policy.** Prüfliste für neue Quellen und Abruflogik: Rechte, Limits, SSRF, Offline, Registry-Eintrag.
  Neu: `.claude/skills/research-source-policy/SKILL.md`.
  Stand: 2.0.0-dev69: .claude/skills/research-source-policy/SKILL.md, tests/test_skills_registry.py.
- **R1.3 Discovery auf bekannten Websites.** robots.txt, Sitemap und RSS/Atom aus bereits abgerufenen Bytes (defusedxml, feedparser); interne Links priorisieren: Impressum, Management, Team, Presse, Kontakt, Karriere, Berichte vor Produktseiten. Keine Voll-Scans.
  Baut auf: `sales_tool/imprint.py` (find_imprint_links), `sales_tool/website_analyzer.py` (crawl_site), `sales_tool/research/fetchers/http.py`.
  Neu: `sales_tool/research/discovery.py`.
  Stand: 2.0.0-dev69: sales_tool/research/discovery.py – Kandidaten aus Startseiten-Links, /sitemap.xml (höchstens eine Unter-Sitemap) und einem verlinkten RSS/Atom-Feed, jeder Abruf über research.fetchers.fetch (Registry, robots.txt, Budget); Reihenfolge Impressum, Management, Team, Presse, Kontakt, Karriere, Berichte vor Produktseiten. XML mit der Standardbibliothek, jede DTD wird abgewiesen (XXE- und Entitäten-Bomben-Test in tests/test_r1_discovery.py) – defusedxml/feedparser dadurch nicht nötig. Messung tools/bench_discovery.py → docs/bench/r1.3-discovery.json: sechs erfundene Websites, gleiches Seitenbudget, relevante Seiten 5 → 14, keine Website schlechter. Synthetisch; Lauf auf echten Websites mit der Referenzliste (R1.6). Sitemap-Zeilen aus robots.txt werden nicht ausgewertet..
- **R1.4 Recherchemodi und Jobbudgets.** Quick/Deep/Org mit 10/30/50 Seiten als Obergrenze; zusätzlich Zeit-, Byte-, Host- und Mandantenbudget; Drosselung, Retry-After, ETag/Last-Modified, Abbruch und Fortschritt; Fehler als Teilergebnis.
  Baut auf: `sales_tool/research/jobs.py`, `sales_tool/research/policy.py`, `sales_tool/bg_jobs.py`.
  Neu: Budget-Objekt je research_run.
  Stand: 2.0.0-dev69: sales_tool/research/budget.py (Quick/Deep/Org = 10/30/50 Seiten, dazu Zeit-, Byte- und Hostgrenze je Auftragsschritt, gezählt in research.fetchers.fetch), research.jobs: aufgebrauchtes Budget endet mit Teilergebnis und wird nie wiederholt, Modus im Firmen-Bericht (mode); Modusauswahl unter „Website-Abruf & Auswertung“ als Vorgabe je Organisation; tests/test_r1_budget.py. 2.0.0-dev71: Tagesbudget je Organisation (Mandantenbudget, Einstellung daily_pages, im Server für mehrere Organisationen Pflicht mit Vorgabe 1000 Seiten; Stand in app_settings research_usage, übersteht Neustart); aufgebraucht → Website-Aufträge warten bis morgen, ein unterbrochener Schritt wird ohne Versuchszählung verschoben; bedingte Abrufe mit ETag/Last-Modified (sales_tool/research/pagecache.py, nur im Speicher je Organisation, 304 → letzte Fassung, keine übertragenen Bytes); tests/test_r1_conditional_daily.py. Kontingente für Import, Speicher und Jobs bleiben bei R6.6.
- **R1.5 Firmenidentität: Rechtsträger, Marke, Domain.** Identität über LEI, Registergericht+Nummer, Domain+Adresse; Marke und Rechtsträger getrennt; kein Merge bei Konflikt; unbekannte Domain manuell klären.
  Baut auf: `sales_tool/research/identity.py`, `sales_tool/research/homepage.py`, `sales_tool/sweep.py` (counter_evidence), `sales_tool/duplicates.py`.
  Neu: organization_ref (siehe R4.1).
  Stand: dev59 Identitätsstufen (SDQ-007); dev66 Mehr-Merkmal-Abgleich und Marke ↔ Firmenname (tests/test_v2_website_matching.py); 2.0.0-dev69 Konflikt-Regressionstests tests/test_r1_identity_conflicts.py: gleiche Registernummer an verschiedenen Registergerichten bleibt getrennt, gleiche Domain mit anderem Namen wird nur „möglich“, „AG“ (Amtsgericht) ist kein Nummernzusatz – drei Fehler gefunden und behoben; offen: Precision ≥ 95 % braucht die Referenzliste (R1.6); 2.0.0-dev77 (AP04): Company Match Precision wird von research_benchmark.py measure gerechnet – Messung an der echten Liste steht aus (E3). Dev96: Ursachen bei unvollständiger Website-Prüfung in Firmenbericht und Sichtung, Vergleich in docs/bench/research/WEBSUCHE_DEV96.md. Dev98: Bei identischen öffentlichen Aufnahmen zu denselben 100 Firmen steigt die Zahl der Vorschläge auf dem Verzeichnishost von 16 auf 19. Sechs zusätzliche Fälle führen von der Namenssuche zu einer Rolle mit Textbelegen. Messung: docs/bench/research/TREFFERQUALITAET_DEV98.md. Die unabhängige Endmessung bleibt offen..
- **R1.6 Referenzliste und Recherche-Benchmark (≥ 100 Firmen).** Stratifiziert: Handwerk, Dienstleistung, Industrie; klein/mittel/groß; bekannte und unbekannte Domains. Manuell erstellte Referenz, getrennte Abstimm- und Testmenge; keine echten Personendaten im öffentlichen Repo.
  Baut auf: `tools/research_benchmark.py` (SDQ-006, SDQ-029), `sales_tool/pilot.py` (M21-Stichprobe), `docs/RECHERCHE_BENCHMARK.md`.
  Neu: private Referenzliste außerhalb des Repos.
  Stand: Werkzeug vorhanden (dev57/dev65); Liste muss vom Eigentümer erstellt werden; 2.0.0-dev77 (AP04): Auswertung mit einem Befehl (measure), feste geschichtete Abstimm-/Testmenge, Zähler/Nenner/Wilson-Bereich, Fehlklassifikationen lokal, Anleitung docs/REFERENZLISTE_ANLEITUNG.md – an einer erfundenen Liste geprüft; dev95: private Arbeitsliste mit 100 Firmeneinträgen liegt vor. Sieben Anbieterangaben separat gegengelesen, 0/100 mit menschlicher Zweitprüfung. Vergleich in docs/bench/research/P0_DEV95.md. Endmessung E3 offen. --pilotpruefung prüft Umfang, Größenklassen und unterschiedliche Prüfkürzel.
- **R1.7 Skill research-benchmark.** Neue Extraktion oder Zuordnung → reproduzierbarer Vergleich vor/nach auf derselben Testmenge.
  Baut auf: `tools/research_benchmark.py`.
  Neu: `.claude/skills/research-benchmark/SKILL.md`.
  Stand: 2.0.0-dev69: .claude/skills/research-benchmark/SKILL.md, tests/test_skills_registry.py.

### R2 – Extraktion & Kandidaten-Sichtung

*Personen und Rollen aus strukturierten und unstrukturierten Seiten mit vollständigem Beleg; Sichtung ohne automatische CRM-Übernahme.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R2.1** | Strukturierte Personendaten (JSON-LD, Microdata, Karten, Tabellen) | P0 | teilweise | Engineering | R1.3, R2.3 | Synthetische und Referenz-Fälle; jede Person mit Beleg (JSON-Pfad bzw. Textspanne) |
| **R2.2** | Rollen normalisieren, Arbeitgeber belegen | P0 | teilweise | Engineering | R2.1 | Kontakt-/Rollenpräzision ≥ 95 %, Recall ≥ 70 % auf der Testmenge |
| **R2.3** | Evidence-Vertrag v2 | P0 | erledigt | Engineering | – | Evidenzabdeckung 100 % für übernommene Claims<br>Beleg ohne Fundstelle wird verworfen (Test) |
| **R2.4** | Kandidaten-Sichtung getrennt vom CRM | P0 | erledigt | Engineering | R2.2 | Kein Kandidat im CRM ohne Freigabe (Test mit gesperrter Firma) |
| **R2.5** | Optionale lokale NLP (spaCy/GLiNER) im Vergleich | P1 | erledigt | Engineering | R2.1, R1.6 | Messbarer Gewinn gegenüber Regeln auf der Testmenge, sonst nicht einbauen |
| **R2.6** | Skill contact-entity-evidence | P0 | erledigt | Engineering | R0.4 | Prüfpunkte mit Testpflicht für gesperrte Firma |

- **R2.1 Strukturierte Personendaten (JSON-LD, Microdata, Karten, Tabellen).** JSON-LD Person/Organization (schemaorg als Referenz), Microdata, HTML-Karten und Tabellen; Regeln als Rückfall. Separat gelieferten person_jsonld-Prototyp prüfen (liegt nicht im Repo) und nur mit Belegvertrag und Regressionen übernehmen.
  Baut auf: `sales_tool/research/extractors/structured.py`, `sales_tool/public_contacts.py` (höchstens 5 Seiten).
  Neu: `sales_tool/research/extractors/persons.py`.
  Stand: 2.0.0-dev70: sales_tool/research/extractors/persons.py – Personen aus JSON-LD (Person, auch employee/founder/member einer Organization, worksFor), Microdata (itemtype Person), Tabellen (Kopfzeile Name/Funktion oder genau ein Name und ein Titel je Zeile) und Team-Karten (genau ein Name je Karte); Zeilenregeln in public_contacts als Rückfall. Name UND Funktion je mit Beleg v2 aus demselben Objekt bzw. derselben Karte/Zeile (JSON-Pfad oder Textspanne im sichtbaren Text), Gegenprüfung persons.verify; keine Mobilnummern, keine E-Mail fremder Domains, keine Muster. Abruf hängt Personen und SHA-256 der Abrufbytes an jede Seite (light_crawl, Browser). tests/test_r2_persons.py; Messung tools/bench_persons.py → docs/bench/r2-persons.json (erfundene Testmenge: Präzision 9/9, Recall 9/12 gegenüber 2/4 und 2/12 der Zeilenregeln). Offen: Referenz-Fälle (R1.6, E3); person_jsonld-Prototyp liegt nicht vor – eigene Implementierung..
- **R2.2 Rollen normalisieren, Arbeitgeber belegen.** Titel → normalisierte Rolle und Abteilung; Name und Rolle müssen zusammen belegt und dem richtigen Rechtsträger zugeordnet sein; keine abgeleiteten E-Mail-Muster, keine privaten Nummern.
  Baut auf: `sales_tool/contacts.py` (ROLE_SUGGESTIONS), `sales_tool/public_contacts.py`, `sales_tool/decision_finder.py`.
  Neu: role_claim (siehe R4.1).
  Stand: 2.0.0-dev70: sales_tool/research/roles.py – Titel → normalisierte Rolle, Abteilung und Ebene (19 Regeln, unbekannte Titel bleiben „unklar“), gespeichert je Kandidat (role_key, department); Arbeitgeber: worksFor bzw. umgebende Organization aus JSON-LD, sonst Website der Firma; anderer genannter Arbeitgeber → Status „widersprüchlich“ (Übernahme nur mit ausdrücklicher Bestätigung); Zitate/Kundenstimmen erzeugen keine Kandidaten; keine E-Mail-Muster, keine Mobil- oder Freemail-Angaben. tests/test_r2_persons.py (RoleTests), tests/test_r2_candidates.py. Offen: Präzision ≥ 95 %/Recall ≥ 70 % auf der Referenzliste (R1.6) – auf erfundenen Seiten gemessen, siehe docs/bench/r2-persons.json. 2.0.0-dev77 (AP04): Rollenpräzision und -Recall gegen die Referenzliste (Spalten Person/Funktion) rechnet research_benchmark.py measure; Messung an der echten Liste steht aus (E3). 2.0.0-dev99 (Recherchequalität): Impressumsregeln v2 (regel:impressum-v2) – weitere Schreibweisen (Inh., Firmen-/Betriebsinhaber, Geschäftsführende Gesellschafter, GF:, Geschäftsführer*in/:in, nachgestellte Funktion, Gesellschafter/Partner/Prokurist am Zeilenanfang, Geschäftsführer der Komplementärin, Einzelkaufmann e.K.), Anrede und Berufsbezeichnung nicht mehr im Namen; Rollen v2 (Gesellschafter/in, Partner/in). Erfundene Entwicklungsmenge tools/bench_impressum_rollen.py: 29/55 → 54/55 Schreibweisen, Fehlfunde 1/17 → 0/17, alle Personen mit Beleg für Name und Funktion (docs/bench/rq-impressum-rollen.json; tests/test_rq_recherchequalitaet.py). Keine Aussage über Präzision/Recall echter Firmen: Wiedergabe der 100 Firmen beim Eigentümer und Referenzliste (E3) stehen aus..
- **R2.3 Evidence-Vertrag v2.** Originalwert, Textspanne bzw. JSON-Pfad bzw. PDF-Seite, URL, SHA-256 der Abrufbytes, Abruf- und Publikationsdatum, Extraktorversion, Rechtsträger, Prüfstatus. Normalisierte Werte getrennt; wörtliche Belege deterministisch gegen den Quellinhalt geprüft.
  Baut auf: `sales_tool/research/evidence.py`, `sales_tool/company_data.py` (company_facts).
  Neu: evidence_ref (siehe R4.1).
  Stand: 2.0.0-dev70: sales_tool/research/evidence.py – Beleg v2 mit Originalwert, normalisiertem Wert, Fundstelle (Textspanne mit Prüfsumme des Textes, JSON-Pfad oder PDF-Seite), URL, SHA-256 der Abrufbytes, Abruf- und Publikationsdatum, Extraktor mit Version, Rechtsträger und Prüfstatus; check_ref verwirft Belege ohne Fundstelle, verify_ref prüft wörtlich am Quellinhalt. Jeder Kandidat braucht Belege v2 für Name und Funktion (candidates.store), jede Übernahme ins CRM ebenso (candidates.review) – Evidenzabdeckung übernommener Personen-Claims 100 % durch Code erzwungen; Beleg wird beim CRM-Kontakt gespeichert (decision_contacts.evidence_json). tests/test_r2_evidence.py, tests/test_r2_candidates.py. Impressumsfelder nutzen weiter den Beleg v1 (validate_fields)..
- **R2.4 Kandidaten-Sichtung getrennt vom CRM.** Status Kandidat, bestätigt, widersprüchlich, historisch, verworfen; TTL; Sperren, Löschung und Export erreichen Kandidaten; menschliche Freigabe vor CRM.
  Baut auf: `sales_tool/public_contacts.py` (contact_candidates, review_candidate), `sales_tool/quality.py` (Löschfristen).
  Neu: person_candidate (siehe R4.1).
  Stand: 2.0.0-dev70: sales_tool/candidates.py – einziger Weg für Kandidaten (store) und ins CRM (review); Status kandidat, bestätigt, widersprüchlich, historisch, verworfen; Frist 180 Tage (Einstellung 30–730), danach gelöscht (Planer und Programmstart); Sperre (Phase, Widerspruch, Sperrliste, gesperrte E-Mail) verhindert Kandidat und Übernahme, neue Sperre, Sperre der Firma und Wiederherstellung löschen bestehende Kandidaten; Löschung eines CRM-Kontakts erreicht seine Kandidaten; Kandidaten im Organisations-Export (data_map). Migration Schema 50 (alte Status ungeprueft/freigegeben/abgelehnt abgebildet). tests/test_r2_candidates.py, tests/test_gate_isolation.py::RestoreGateTests::test_restore_does_not_bring_back_candidates_of_suppressed_company, tests/test_sprintS5_workday.py::LockTests::test_suppression_blocks_every_contact_path.
- **R2.5 Optionale lokale NLP (spaCy/GLiNER) im Vergleich.** Nur nach Benchmark gegen die Regeln; Modelllizenz getrennt prüfen; Ausgabe nie automatisch als Person oder Arbeitgeber bestätigt.
  Baut auf: `sales_tool/ai_provider.py` (Ollama).
  Neu: optionales Profil „nlp“.
  Stand: 2.0.0-dev70: Entscheidung des Eigentümers 26.11.2026: jetzt mit synthetischer Messung. sales_tool/research/extractors/nlp.py – optionales Profil „nlp“ (spaCy 3.8, de_core_news_sm 3.8.0), Schalter „nlp“ Standard aus, im Server für mehrere Organisationen gesperrt; schlägt nur PER-Namen neben einer bekannten Funktion vor, mit Beleg v2, nie bestätigt. requirements-nlp.txt, requirements-lock-nlp.txt (Python 3.10–3.13, spaCy ohne 3.14-Pakete), requirements-nlp-model.txt (Modell mit SHA-256). Messung docs/bench/r2-persons.json (erfundene Testmenge): Recall 12/12 statt 9/12, Präzision 12/12 wie 9/9, rund 200-fache Laufzeit; Vertrauensbereiche überlappen – Gewinn nicht belegt. GLiNER nicht geprüft (braucht PyTorch). tests/test_r2_nlp.py. Offen: Messung auf der Referenzliste (R1.6); Rechte an den Trainingsdaten des Modells (TIGER, WikiNER) für gewerblichen Einsatz (E8). 2.0.0-dev103 (Abschluss-Sheet 17.12.2026, E8): gestrichen. Die Messung auf erfundenen Seiten zeigte keinen belegten Gewinn (Abnahme: „sonst nicht einbauen“), die Rechte an den Trainingsdaten wären zu prüfen gewesen. Entfernt: sales_tool/research/extractors/nlp.py, Schalter „nlp“, requirements-nlp*.txt, requirements-lock-nlp.txt, tests/test_r2_nlp.py, Eintrag in SBOM und CI. Ein gespeicherter Schalter „nlp“ in alten Datenbanken wird ignoriert (research/settings.get_setting_safe)..
- **R2.6 Skill contact-entity-evidence.** Person/Rolle → Identität, Beleg, Kandidatenstatus, Sperren.
  Neu: `.claude/skills/contact-entity-evidence/SKILL.md`.
  Stand: 2.0.0-dev70: .claude/skills/contact-entity-evidence/SKILL.md (neun Prüfpunkte mit Testpflicht für gesperrte Firma), docs/SKILLS_REGISTRY.md, tests/test_skills_registry.py.

### R3 – Dokumente & Konzernbeziehungen

*PDF/XML/CSV sicher und isoliert auswerten; GLEIF-Level-2-Beziehungen als belegte Konzernkanten.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R3.1** | Isolierter Dokument-Parser | P0 | erledigt | Engineering | R1.1 | Angriffsbeispiele (XXE, Bombe, Pfad) werden abgewiesen (Test) |
| **R3.2** | PDF, XML und CSV mit Fundstellen | P0 | erledigt | Engineering | R3.1, R2.3 | Korrekte Seiten-/Feldbelege auf Testdokumenten |
| **R3.3** | GLEIF Level 2 (direkte und oberste Mutter) | P1 | erledigt | Engineering | R3.1 | Beziehungen mit Quelle und Stand; Ausnahmen sichtbar |
| **R3.4** | Registerdokumente per Upload | P1 | erledigt | Engineering | R3.2 | Upload landet nur im Parser-Prozess; Belege mit Seite |
| **R3.5** | Skill document-intelligence | P1 | erledigt | Engineering | R0.4 | Prüfpunkte mit Angriffsbeispielen |

- **R3.1 Isolierter Dokument-Parser.** Eigener Prozess mit Zeit-, Größen-, Seiten- und Speicherlimits; keine externen Entitäten, kein Netz, keine aktiven Inhalte; Schutz vor PDF-/ZIP-Bomben und Pfadmanipulation.
  Baut auf: `sales_tool/imprint.py` (impressum_pdf), `sales_tool/sweep.py` (CSV/ZIP-Import).
  Neu: `sales_tool/research/documents.py`.
  Stand: 2.0.0-dev71: sales_tool/research/documents.py startet je Dokument einen eigenen Prozess (python -I -S sales_tool/docparse.py, leere Umgebung, leeres Arbeitsverzeichnis, Bytes nur über stdin, Zeitgrenze 30 s); im Kindprozess sperrt ein Prüf-Hook Netz, Prozesse und Schreibzugriffe, Speicher- und CPU-Grenze über resource unter Linux/macOS (Windows: nur Zeit- und Größengrenzen); Grenzen für Eingabe, entpackte Bytes, Seiten, Abschnitte, Elemente, Zeilen, ZIP-Einträge und Packrate; Angriffsbeispiele XXE, Entitäten-Bombe, Flate-Bombe, ZIP-Bombe, ZIP-Pfadmanipulation, verschlüsseltes PDF, aktive Inhalte, Zeitüberschreitung in tests/test_r3_documents.py. PDF-Impressum (imprint.pdf_to_text) liest jetzt über den Parser – vorher Flate ohne Größengrenze. Offen: CSV/ZIP-Katalogimport (sweep, research.catalog) noch nicht über den Parser.
- **R3.2 PDF, XML und CSV mit Fundstellen.** pypdf für Text, pdfplumber nur bei Tabellen-Mehrwert, defusedxml für XML; jeder Wert mit Seite bzw. Feldpfad.
  Baut auf: `sales_tool/imprint.py`, `sales_tool/research/catalog.py`.
  Stand: PDF-Impressum und große CSV/ZIP-Kataloge vorhanden (v1.14, v1.17). 2.0.0-dev71: Abschnitte mit Fundstelle (PDF-Seite über den Seitenbaum inkl. Objektströme, XML-Pfad mit Position und Attribut, CSV-Zeile und Spalte, ZIP-Eintrag); Beleg v2 über documents.document_ref, Gegenprüfung documents.verify_document_ref, neue Fundstellenarten xml/csv/doc_text in research.evidence.check_ref; tests/test_r3_documents.py::LocatorTests. 2.0.0-dev73: Belege aus Dokumenten erreichen die Firmenakte (R3.4). 2.0.0-dev76 (AP03): eigener Parser (docparse.py, nur Standardbibliothek) liest eingebettete Schriften über ToUnicode (bfchar/bfrange, Codespace 1–4 Byte), Hex-Strings, Type0/Identity-H, Breiten (/W, /Widths) und Textmatrix – Wörter und Tabellenzeilen bleiben zusammen; ohne ToUnicode Hinweis statt geratenem Text. Messung an 6 erfundenen Registerdokumenten aus Chromium und LibreOffice (CID-TrueType, TrueType, Type1, eingebettet): vorher 0/32, jetzt 32/32 Werte mit richtiger Seite, Wortübereinstimmung mit pdftotext 1,0. pypdf nicht nötig (keine neue Abhängigkeit); pdfplumber ohne Zusatznutzen (Tabellen: 2/4 Mütter gegenüber 4/4 über den Text) und bewusst nicht eingebaut. Neue Angriffsbeispiele: Bombe im ToUnicode-Strom, riesige CMap, Schriftgrenze. tests/test_r3_pdf_fonts.py (14 von 16 vorher rot), Browser-Test mit echtem Chromium-PDF in tests/e2e/test_r3_register_docs_browser.py. Grenzen: Formular-XObjects, Type3, Schriften ohne ToUnicode mit eigener Kodierung, Scans (docs/EINSCHRAENKUNGEN.md).
- **R3.3 GLEIF Level 2 (direkte und oberste Mutter).** RR-CDF aus dem Golden-Copy-Download samt Meldeausnahmen; nur tatsächlich gemeldete Konsolidierung, kein vollständiges Eigentum unterstellen.
  Baut auf: `sales_tool/research/catalog.py` (GLEIF Level 1).
  Neu: relation_claim direct_parent/ultimate_parent.
  Stand: 2.0.0-dev73: research/catalog.py liest RR-CDF (Beziehungen) und Reporting Exceptions als Golden Copy/Delta über denselben Streaming-Import wie Level 1 (Art an den Spalten erkannt, nur Firmen aus dem Level-1-Katalog); IS_DIRECTLY/IS_ULTIMATELY_CONSOLIDATED_BY → direct_parent/ultimate_parent, andere Arten (Zweigniederlassung, Fonds) nicht; group_relations liefert je Mutter Quelle, Stand (LastUpdateDate), Prüfstufe, Status aktuell/nicht mehr aktuell und Beleg v2 (CSV-Datensatz und Spalte); Meldeausnahmen mit Grund sichtbar, solange keine Mutter gemeldet ist; Hinweis „nur gemeldete Konsolidierung, kein Rückschluss auf vollständiges Eigentum“; Firmenakte → Registerdokumente & Konzern (LEI aus Feldbeleg, Sichtung oder von Hand mit Prüfziffer); register_docs.parent_reports im Format von R4 (add_parent_from_report). tests/test_r3_register_group.py::GroupRelationTests. Kanten im Organisationsgraphen seit 2.0.0-dev74 (R4.2). 2.0.0-dev76: tools/make_gleif_sample.py erzeugt RR-CDF und Reporting Exceptions mit den gelesenen Spalten (--rr, --repex) und gleicht echte Dateien ab (--check: Art, Stand aus dem Dateinamen, fehlende Spalten); tests/test_r3_register_group.py::GleifSampleToolTests; 2.0.0-dev89 (AP03): Spaltenabgleich an der echten Golden Copy, Dateistand 2026-12-09 00:00 UTC (LEI2 338, RR 54, REPEX 12 Spalten, SHA-256 in docs/bench/ap03-gleif-golden-copy.json): LEI2 und RR vollständig; REPEX schreibt „Exception.Category“, „Exception.Reason.1…5“, „Exception.Reference.1…5“ mit Punkt und wäre als „keine GLEIF-Datei“ abgelehnt worden – Import liest jetzt beide Schreibweisen, Beispieldateien folgen der echten Kopfzeile (tests/test_r3_register_group.py::GroupRelationTests::test_exceptions_in_golden_copy_spelling_2026). Echter Import Deutschland: 261.791 LEIs (244.705 aktiv), 14.768 Konzernbeziehungen, 483.212 Meldeausnahmen, 35 MB Spitzen-RAM, rund 3 min; alle vorkommenden Kategorien, Gründe und Prüfstufen bekannt. Offen: Delta-Dateien an echten Daten.
- **R3.4 Registerdokumente per Upload.** Zulässig bezogene XML/PDF manuell hochladen; kein automatisches Portal-Scraping.
  Neu: Upload in Firmenakte → Dokumente.
  Stand: 2.0.0-dev73: sales_tool/register_docs.py – Upload in der Firmenakte (Recherche → Registerdokumente & Konzern), Bytes nur an research.documents.parse (eigener Prozess), Datei wird nicht gespeichert (Tabelle source_documents: Prüfsumme, Art, Seiten, Belege); Vorschläge Registergericht, Registernummer, Firmenname, Rechtsform, USt-IdNr. (Prüfziffer), LEI (Prüfziffer) als ungeprüfte Feldbelege mit Beleg v2 und Fundstelle (PDF-Seite, XML-Pfad, CSV-Zeile/Spalte, ZIP-Eintrag), gegengeprüft am selben Dokument; keine Personen; gesperrte Firma ohne Upload, Sperrlisten-Treffer als Warnung; kein Portalabruf; Schema 51. tests/test_r3_register_group.py::RegisterUploadTests, ApiTests. 2.0.0-dev76 (AP03): Gesellschafterliste → Mutter-Hypothese (direct_parent, Herkunft registerdokument) mit Beleg v2 und Seite, nur Gesellschaft mit Rechtsform, Registernummer und > 50 %, nie automatisch bestätigt; natürliche Personen weder gespeichert noch genannt; gesperrte Firma: Dokument wird nicht gelesen; PDFs mit eingebetteten Schriften lesbar (R3.2). tests/test_r3_pdf_fonts.py::ParentHypothesisTests.
- **R3.5 Skill document-intelligence.** PDF/XML/CSV → Isolation, Limits, Fundstellen.
  Neu: `.claude/skills/document-intelligence/SKILL.md`.
  Stand: 2.0.0-dev71: .claude/skills/document-intelligence/SKILL.md (Prüfliste mit Angriffsbeispielen), tests/test_skills_registry.py.

### R4 – Organisationsgraph, Buying Center & Dossier

*Belegte Rollen-, Abteilungs- und Konzernbeziehungen in der Firmenakte; Buying Center und Sales-Dossier mit getrennten Bewertungen.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R4.1** | Datenmodell Claims und Beziehungen | P0 | erledigt | Engineering | R2.3, R2.4 | Migration und Rücksicherung an Kopie geprüft<br>Keine zweite CRM- oder Evidence-Datenbank |
| **R4.2** | Beziehungstypen und Invarianten | P0 | erledigt | Engineering | R4.1, (R3.3, weich) | Property-Tests (Hypothesis) für Zyklen und Belegpflicht<br>0 unbelegte bestätigte Kanten |
| **R4.3** | Graph-Ansicht in der Firmenakte | P1 | blockiert | Engineering | R4.2 | Browser-Test 1280/390 px, keine Abrufe nach außen<br>UX-Test mit Pilotaufgabe |
| **R4.4** | Buying Center und vier getrennte Bewertungen | P1 | erledigt | Engineering | R4.2 | Test: hoher Fit gleicht schlechte Belegqualität nicht aus |
| **R4.5** | Sales-Dossier aus Bericht und Graph | P1 | erledigt | Engineering | R4.4 | Dossier zeigt je Aussage Beleg oder „Hypothese“ |
| **R4.6** | Löschung, Sperre und Export im Graph | P0 | erledigt | Engineering | R4.1 | Negativtests je Weg (siehe R0.7) |
| **R4.7** | Skill organization-graph | P1 | erledigt | Engineering | R0.4 | Prüfpunkte mit Invarianten aus R4.2 |

- **R4.1 Datenmodell Claims und Beziehungen.** organization_ref, person_candidate, role_claim, relation_claim, source_document, evidence_ref, review_event, research_run – tatsächliche Tabellennamen erst nach Abgleich mit company_facts, decision_contacts, contact_candidates, research_tasks; FKs, Indizes, eindeutige Claim-Schlüssel, atomare Migration mit Rollback.
  Baut auf: `sales_tool/company_data.py`, `sales_tool/public_contacts.py`, `sales_tool/research/jobs.py`, `sales_tool/server.py` (SCHEMA_VERSION).
  Neu: Schema-Migration, Migrationstest gegen tests/fixtures/migration.
  Stand: 2.0.0-dev74: Abgleich mit dem Bestand statt neuer Personentabellen – organization_ref = leads + org_refs (LEI), person_candidate = contact_candidates, role_claim = works_for mit Rolle, relation_claim = relation_claims, evidence_ref = Beleg v2 in evidence_json, review_event = claim_reviews, research_run = research_jobs/contact_research_runs; source_document = source_documents (R3.4). Fremdschlüssel mit ON DELETE CASCADE, CHECK genau ein Endpunkt je Seite, eindeutiger claim_key, Indizes; Migration Schema 52 atomar (SAVEPOINT, Rollback-Test), Migration von v1.6 und Rücksicherung der automatischen Sicherung an einer Kopie geprüft (tests/test_r4_org_graph.py::ModelTests).
- **R4.2 Beziehungstypen und Invarianten.** works_for, member_of, reports_to (nur mit Berichtslinienbeleg), direct_parent/ultimate_parent (nur aus Meldung); historisch und aktuell getrennt; Zyklen nur bei Hierarchien verboten; keine Berichtslinie aus Titeln.
  Neu: `sales_tool/org_graph.py`.
  Stand: 2.0.0-dev74: sales_tool/org_graph.py – works_for, member_of, reports_to (nur mit Wortlaut der Berichtslinie, der beide Personen nennt), direct_parent/ultimate_parent (nur Herkunft gleif_rr/registerdokument mit Fundstelle, Meldeausnahme als Ausnahme); neue Kanten sind Hypothesen, bestätigt nur durch review mit vollständigem Beleg, zusätzlich DB-Trigger; aktuell/historisch getrennt; Zyklen nur in Hierarchien verboten; derive legt nie Berichtslinien an. Property-Tests tests/test_r4_graph_properties.py (Hypothesis im CI-Job „audit“, Standardbibliothek-Fassung in jeder Variante); audit(): 0 unbelegte bestätigte Kanten. Konzernkanten aus R3.3 (register_docs.parent_reports) über org_graph.sync_parents als Hypothesen, nicht mehr gemeldete Mütter werden historisch (tests/test_r4_org_graph.py::GleifLevel2BridgeTests). 2.0.0-dev76: Konzernkanten auch aus hochgeladenen Gesellschafterlisten (register_docs.parent_hypotheses → add_parent_from_report, Herkunft registerdokument, Hypothese mit Seitenbeleg; review bestätigt; audit 0 unbelegte bestätigte Kanten); fremde Organisation ohne LEI über Name und Herkunft entdoppelt (tests/test_r3_pdf_fonts.py::ParentHypothesisTests).
- **R4.3 Graph-Ansicht in der Firmenakte.** cytoscape.js lokal gebündelt; solide = bestätigt, gestrichelt = Hypothese, offen = unbekannt; Knoten und Kanten einzeln prüfbar; keine neue Hauptnavigation.
  Baut auf: `sales_tool/public/akte.js`, `sales_tool/public/uikit.js`.
  Neu: `sales_tool/public/orggraph.js`, vendor cytoscape.js mit Prüfsumme.
  Stand: 2.0.0-dev74: Graph-Ansicht im Reiter „Recherche“ der Firmenakte (sales_tool/public/orggraph.js, cytoscape.js 3.35.0 lokal unter public/vendor mit SHA-256 in VENDOR.json, erst beim Öffnen geladen), durchgezogen/gestrichelt/hohl/grau, Knoten und Kanten einzeln prüfbar, Liste als Zugang ohne Grafik; Browser-Test 1280/390 px ohne Abrufe nach außen und ohne CSP-Verstoß (tests/e2e/test_r4_org_graph_browser.py). Offen: UX-Test mit Pilotaufgabe – braucht Pilotnutzer (E3).
- **R4.4 Buying Center und vier getrennte Bewertungen.** Unternehmenspassung, Quellenqualität, Rollenrelevanz, bestätigter Bedarf – getrennt; kein Score erteilt Kontaktberechtigung.
  Baut auf: `sales_tool/qualification.py`, `sales_tool/chances.py`, `sales_tool/focus.py`.
  Stand: 2.0.0-dev74: sales_tool/buying_center.py – Buying Center (Entscheidung, Fachbereich, Technik, Budget; belegt/Hypothese/offen) und vier getrennte Bewertungen Unternehmenspassung, Quellenqualität, Rollenrelevanz, bestätigter Bedarf; kein Gesamtwert (combined=None), keine Kontakterlaubnis; nächster Schritt in der Reihenfolge Sperre → Rechtsstatus → Belege → Bedarf → Rollen. Test: hoher Fit gleicht schlechte Belegqualität nicht aus (tests/test_r4_org_graph.py::BuyingCenterTests); 2.0.0-dev79 (AP10): Kanal-Ampel je Firma und Person als erklärte Kontaktierbarkeit – keine Bewertung erteilt eine Kontakterlaubnis, jede Sperre schlägt jede Ampel (sales_tool/kanal_ampel.py, tests/test_ap10_kanal_ampel.py); 2.0.0-dev90 (AP11): Signalrelevanz als eigene Bewertung neben der Belegqualität – hohe Relevanz gleicht schlechte Belegqualität nicht aus, kein Signal setzt die Kontakterlaubnis (tests/test_ap11_signale.py::AcceptanceTests).
- **R4.5 Sales-Dossier aus Bericht und Graph.** Firmen-Bericht und Dossier → geprüfte Kontaktstrategie: Fakten, Gegenindizien, Hypothese, neutrale Frage, nächster Schritt; Lücken sichtbar.
  Baut auf: `sales_tool/report.py` (Auf einen Blick, dev66), `sales_tool/research_center.py` (dossier), `sales_tool/briefing.py`.
  Stand: 2.0.0-dev74: buying_center.contact_strategy – Fakten (mit Beleg), Gegenindizien, Hypothesen, neutrale Frage, nächster Schritt, Lücken; jede Aussage trägt Beleg oder das Etikett Hypothese/Vorschlag/Lücke, ein Fakt nie ohne Beleg. Im Dossier (research_center.dossier, Markdown/JSON) und in der Firmenakte; Test tests/test_r4_org_graph.py::BuyingCenterTests::test_every_strategy_statement_has_evidence_or_is_marked; 2.0.0-dev78 (AP09): in der Firmenakte zusätzlich Prüfsiegel (Identität, Ansprechpartner) und je Firmenangabe die Fundstelle oder „ohne Beleg“ (sales_tool/akte_belege.py, tests/test_ap09_belegte_akte.py).
- **R4.6 Löschung, Sperre und Export im Graph.** Löschfristen, Sperrliste und Exportrechte erreichen Kandidaten, Claims, Kanten und Hintergrundjobs.
  Baut auf: `sales_tool/quality.py`, `sales_tool/company_data.py` (check_suppressed).
  Stand: 2.0.0-dev74: Sperre (Phase, Widerspruch, Sperrliste, gesperrte E-Mail, Wiederherstellung) löscht Personenkanten und verhindert neue (candidates.purge_locked/purge_lead → org_graph.purge_locked/purge_lead_people); Hintergrundjobs: Personen-Recherche einer gesperrten Firma legt keine Kanten an (Sperrprüfung beim Ausführen); Löschfrist eines Kontakts und Ablauf eines Kandidaten löschen Kanten (Fremdschlüssel); Export nur bestätigte Kanten ohne Kandidaten, Recht nur Verwaltung/Vertrieb (auth.EXPORT_PATTERNS). Negativtests tests/test_r4_org_graph.py::LockAndDeletionTests.
- **R4.7 Skill organization-graph.** Beziehung → Typ, Beleg, Status, Zyklen, Export.
  Neu: `.claude/skills/organization-graph/SKILL.md`.
  Stand: 2.0.0-dev74: .claude/skills/organization-graph/SKILL.md mit elf Prüfpunkten aus den Invarianten von R4.2, eingetragen in docs/SKILLS_REGISTRY.md.

### R5 – Lokaler Pilot (M21)

*Messung an mindestens 100 Firmen und mit echten Pilotaufgaben; Fehler beheben; Kernabläufe regressionsgeprüft.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R5.1** | Referenzmessung an 100 Firmen | P0 | blockiert | Eigentümer | R1.6, R2.2, R4.2 | Alle Kennzahlen mit Zähler/Nenner |
| **R5.2** | Pilot mit echten Aufgaben | P0 | blockiert | Eigentümer | R4.5 | ≥ 80 % der Pilotaufgaben ohne Hilfe, keine Datenverluste |
| **R5.3** | Fehlerbehebung aus Messung und Pilot | P0 | offen | Engineering | R5.1, R5.2 | Jede Korrektur mit Test, der vorher rot war |
| **R5.4** | Regression Export, Angebot, Rechnung, Restore | P0 | erledigt | Engineering | R4.1 | T01–T15 grün nach der letzten Migration |
| **R5.5** | Effizienz und Kosten je geprüftem Kontakt | P1 | erledigt | Engineering | R5.1 | Baseline → Verbesserung dokumentiert |
| **R5.6** | Fachprüfung Abrechnung | P1 | erledigt | Steuerberatung | – | Validator- und Importprotokoll abgelegt |

- **R5.1 Referenzmessung an 100 Firmen.** Messung gegen die Zielwerte (Kennzahlen); Ergebnis offenlegen, auch wenn Ziele verfehlt werden, mit Ursachen und Korrekturpaket.
  Baut auf: `tools/research_benchmark.py`, `sales_tool/pilot.py`.
  Neu: `docs/MESSUNG_<datum>.md` (ohne Personendaten).
  Stand: wartet auf Referenzliste (R1.6) – entspricht M21; Auswertungswerkzeug seit 2.0.0-dev77 bereit (AP04: measure, Bericht nur mit Zahlen, docs/REFERENZLISTE_ANLEITUNG.md).
- **R5.2 Pilot mit echten Aufgaben.** Mindestens 5 Pilotnutzer (Ziel): Firma finden, belegten Ansprechpartner prüfen, Bedarf notieren, Chance anlegen – ohne Anleitung; Zeit und Abbrüche messen; kein Kontakt ohne gesonderte Zulässigkeitsprüfung.
  Baut auf: `sales_tool/pilot.py`, `sales_tool/studies.py`.
  Stand: 2.0.0-dev107: Pilotpaket aus dem Projekt erzeugbar (tools/pilotpaket.py, docs/PILOTTEST.md): sechs Aufgaben, Leitfaden, Beobachtungsbogen mit Auswertung, getrennte Übungsdatenbanken; jede Aufgabe im Browser-Test gelöst. Die Durchführung mit fünf Pilotnutzern steht aus (E3)..
- **R5.3 Fehlerbehebung aus Messung und Pilot.** Korrekturpaket je Fehlerklasse mit Regressionstest.
- **R5.4 Regression Export, Angebot, Rechnung, Restore.** Abnahmefälle T01–T15 und Restore-Szenario nach allen Schemaänderungen aus R1–R4.
  Baut auf: `tests/test_scenario_t15_restore.py`, `tests/e2e/`.
  Stand: 2.0.0-dev75 (AP02): T01–T15 nach Schema 52 grün (Unit-Suite unter 3.13 und 3.11, alle 67 Browser-Tests ohne Überspringen, docs/BASELINE_2.0.0-dev75.md). Seltener Fehler in test_company_file_page behoben: nav.js verschluckte bei „← Firmen“ das Verlaufsereignis einer zwischenzeitlich aufgerufenen Adresse und öffnete die frühere Akte wieder (vorher 1 von 30 bzw. 3 von 25 Wiederholungen); Verlaufseinträge tragen jetzt eine Kennung. tests/e2e/test_ap02_back_race_browser.py vorher rot, jetzt grün; 30 Wiederholungen von test_company_file_page ohne Fehler.
- **R5.5 Effizienz und Kosten je geprüftem Kontakt.** p50/p95 Zeit, Requests, CPU/RAM, Prüferzeit; Kosten je geprüftem Kontakt aus Messwerten, keine Euro-Prognose ohne Lastprofil.
  Baut auf: `tools/perf_report.py`, `tools/bench_fetch.py`, `docs/bench/`.
  Stand: Leistungsbericht seit v1.19 (Abruf, große Bestände). 2.0.0-dev93 (AP08): Kosten je geprüftem Kontakt mit Zähler und Nenner (sales_tool/impressum_stichprobe.py::kennzahl, Leistungsbericht tools/perf_report.py, Abschnitt kontaktkosten), Prüferzeit aus der Stichprobe; Baseline → Verbesserung an 1.000 erfundenen Domains: Prozess-CPU 7,9 s → 1,5 s (2 parallel: 13,9 s → 1,8 s), gleiche Abrufe und Kontakte (docs/bench/ap08-kontaktkosten.json, docs/bench/ap08-kontaktkosten-parallel2.json, tools/bench_kontaktkosten.py). Keine Euro-Prognose: ohne Lastprofil echter Websites; Messung an echten Domains mit der Referenzliste (E3) offen.
- **R5.6 Fachprüfung Abrechnung.** Offizieller XRechnung-Validator (KoSIT) und DATEV-Probeimport mit der Steuerberatung; keine GoBD-Zertifizierung behaupten.
  Baut auf: `sales_tool/einvoice_check.py` (SDQ-024), `sales_tool/datev.py` (SDQ-025, SDQ-042).
  Stand: Am 12.12.2026 mit dev97 erneut geprüft. Der KoSIT-Validator 1.6.3 mit der Konfiguration XRechnung 3.0.2 vom 02.09.2026 akzeptierte fünf Muster aus einer leeren Testdatenbank (Registerkennung, gemischte Steuersätze, Storno, Reverse Charge, Kleinunternehmer). Die Negativkontrolle ohne Anbieterkennung wurde mit BR-CO-26 abgelehnt. Das DATEV-Prüfpaket enthält fünf Buchungen und drei Musterbelege. Die fünf Exportzeilen stimmen mit dem Kontrollsatz überein. Der Import im DATEV-Testbestand und der dokumentierte Belegabgleich durch die Steuerberatung sind offen. 2.0.0-dev103 (17.12.2026): KoSIT validationtool 1.5.0 mit XRechnung 3.0.2 (Regeln EN 16931 1.3.16, XRechnung-Schematron 2.6.0) erneut: 5 von 5 Mustern aus einer leeren Testdatenbank akzeptiert, Negativkontrollen BR-CO-26 und BR-DE-15 abgelehnt; Protokoll docs/bench/r56-kosit-2026-12-17.json. DATEV-Probeimport laut Eigentümer (Abschluss-Sheet 17.12.2026) ohne Fehler; das Importprotokoll der Steuerberatung liegt beim Eigentümer. Keine GoBD-Zertifizierung behauptet..

### R6 – Staging & Sicherheit

*Isoliertes Staging, Betriebs- und Sicherheitsmaßnahmen F05–F12, unabhängige Nachprüfung, geschlossene Beta.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R6.1** | Egress Default-Deny und Fetch-Gateway (F05) | P0 | teilweise | Betrieb | – | Staging-Test: Abruf interner Ziele scheitert auf Netzebene |
| **R6.2** | Signierte Restore-Manifeste und Quarantäne (F06) | P0 | erledigt | Engineering | – | Manipuliertes Manifest wird abgelehnt (Test) |
| **R6.3** | Release-Signatur und Python-Support (F07) | P0 | teilweise | Engineering | E5 | Signatur in CI erzeugt und bei der Installation geprüft |
| **R6.4** | Staging hinter TLS-Proxy (F08) | P0 | teilweise | Betrieb | – | Lastprobe hinter dem Proxy zeigt Limits je Client |
| **R6.5** | Auth härten (F09) | P0 | erledigt | Engineering | – | Tests für Pflicht, Regeln und verschlüsselte Seeds |
| **R6.6** | Kontingente und Lasttests (F10) | P1 | erledigt | Engineering | R1.4 | Überschreitung wird je Mandant abgewiesen (Test)<br>Lastprofil dokumentiert |
| **R6.7** | Exportsicherheit (F11) | P1 | erledigt | Engineering | – | Formeltest für jeden CSV-/Tabellen-Export |
| **R6.8** | Audit und Recovery (F12) | P1 | erledigt | Betrieb | – | Geübter Restore mit Protokoll |
| **R6.9** | Angriffsflächen der Intelligence Engine | P0 | erledigt | Engineering | R3.1, R2.4 | Ein Negativtest je Angriffsfläche |
| **R6.10** | Unabhängige Security-Nachprüfung | P0 | blockiert | Extern | R6.1, R6.2, R6.3, R6.4, R6.5, R6.9 | Keine offenen hohen/kritischen Befunde |
| **R6.11** | Skill saas-operations | P1 | erledigt | Engineering | R0.4 | Prüfpunkte mit Restore- und Mandantentest |
| **R6.12** | Geschlossene Beta | P1 | blockiert | Eigentümer | R6.10, R5.2 | Freigabe dokumentiert |

- **R6.1 Egress Default-Deny und Fetch-Gateway (F05).** Nur der kontrollierte Fetcher hat ausgehenden Webzugriff; Firewall/Netztrennung; DNS-Rebinding-Schutz auch für CalDAV/IMAP; keine privaten/Metadaten-Ziele.
  Baut auf: `sales_tool/research/safe_urls.py`, `sales_tool/hosting.py`, `sales_tool/multi_server.py`.
  Neu: `deploy/egress/egress.nft`, `deploy/signaldesk-egress.service`, `deploy/egress/Dockerfile`, `deploy/docker-compose.staging.yml`, `tools/egress_container_test.py`.
  Stand: SDQ-037: Legacy-Abruf, Browser und lokale Ziele im Mehrmandanten-Server gesperrt. 2.0.0-dev83 (AP14): Egress Default-Deny als Deploy-Konfiguration – deploy/egress/egress.nft (nftables: für den Dienst nur öffentliche Ziele auf TCP 80/443/993 und DNS an einen Resolver; 10/8, 172.16/12, 192.168/16, 127/8, 169.254/16, 100.64/10, ::1, fc00::/7, fe80::/10 u. a. abgewiesen), deploy/signaldesk-egress.service (Dienst startet nur mit Regeln), IPAddressDeny im Dienst, Egress-Gateway deploy/egress/Dockerfile und deploy/docker-compose.staging.yml. Containertest tools/egress_container_test.py (CI-Job egress) in der Entwicklungsumgebung gelaufen: ohne Regeln alle Ziele erreichbar, mit Regeln jedes interne Ziel und jeder Sonderport auf Netzebene abgewiesen (EHOSTUNREACH), öffentlich:443 und DNS erreichbar (docs/bench/ap14-egress-container.json); im CI-Job egress mit IPv6 bestanden, fc00::/7 und ::1 abgewiesen (EACCES, Zähler der IPv6-Regel; docs/bench/ap14-egress-container-ci.json); statische Prüfung tests/test_ap14_lieferkette.py::EgressConfigTests. Offen: Test auf dem echten Staging-Server (E6), kein eigener Abrufprozess (Fetch-Gateway als Prozess), DNS-Rebinding für CalDAV/IMAP nur über die Netzregeln abgedeckt Abschluss-Sheet 17.12.2026: Fetch-Gateway als eigener Prozess wird zusammen mit dem Staging-Server gebaut (E6)..
- **R6.2 Signierte Restore-Manifeste und Quarantäne (F06).** Signierte Manifeste, Schlüsselverwaltung; nach Restore Sitzungen und Jobs in Quarantäne bis zur Bestätigung.
  Baut auf: `sales_tool/backup_restore.py`, `sales_tool/betreiber.py`, `sales_tool/backup_crypto.py`.
  Stand: Prüfsummen und Wiederherstellungstest (SDQ-018, SDQ-031); Ed25519-Manifestsignatur und Schlüsselverwaltung seit 2.0.0-dev68. 2.0.0-dev80 (AP12): Manifest mit falschem Format, falscher Version, fremdem Dateinamen, Schema außerhalb 0…SCHEMA_VERSION oder abweichender Schema-Version der Datei wird abgelehnt (ops._check_manifest, ops._entry_problem); jede Organisationsdatenbank trägt ihre Kennung (backup_restore.mark_organization), Inhalt einer fremden Organisation wird abgelehnt; nach jeder Wiederherstellung (Einzelplatz, restore_org, restore_installation) sind alle Sitzungen beendet, wartende Recherche-Aufträge und Sammelprüfungen stehen in Quarantäne (backup_restore.quarantine) und laufen erst nach Freigabe durch die Verwaltung weiter (research.jobs.release, imprint_batch.release_quarantined, Oberfläche Einstellungen → Sicherung); die Freigabe prüft jede Firma erneut gegen die Sperren. Tests: tests/test_ap12_sicherheit.py (QuarantineTests, ManifestTests), Browser tests/e2e/test_ap12_sicherheit_browser.py.
- **R6.3 Release-Signatur und Python-Support (F07).** Signatur/Attestierung des Release-ZIPs; Entscheidung zu Python 3.10; Hash-Locks beibehalten.
  Baut auf: `tools/build_release.py`, `requirements-lock-*.txt`.
  Neu: `tools/release_signatur.py`.
  Stand: SDQ-038: Lock-Pflicht und gepinnte Actions. 2.0.0-dev75 (AP02, E5): Python 3.10 gestrichen – Mindestversion 3.11 (python_support.require, Starter, start.sh/.bat), Abbruch mit klarer Meldung unter echtem 3.10.20 geprüft (tests/test_dev68_schluessel.py::PythonNoticeTests), CI-Matrix 3.11/3.13/3.14, Lockdateien für 3.11–3.14 neu aufgelöst, pip-audit ohne Fund. 2.0.0-dev83 (AP14): Release-Signatur Ed25519 über die Bytes des ZIPs (tools/release_signatur.py, Hilfen in sales_tool/schluessel.py geteilt mit den Sicherungen); seit dev95 verwenden install und release ausschließlich ausdrücklich angeforderte Probesignaturen; tools/install_check.py prüft Prüfsumme und Signatur vor dem Entpacken und lehnt eine Kopie mit verändertem Byte ab; offline auch mit openssl pkeyutl -verify -rawin. tests/test_ap14_lieferkette.py (Signatur, Manipulation, falscher Schlüssel, Prüfsumme, Probesignatur, Schlüssel nie im Repository). Offen: unabhängig bestätigter öffentlicher Schlüssel, Signatur aus dem Betreibertresor und Prüfung auf einem zweiten Rechner 2.0.0-dev103: Schritt-für-Schritt-Anleitung für Schlüssel, Tresor, Kontrolle auf einem zweiten Rechner und Prüfung mit OpenSSL in docs/RELEASE_SCHLUESSEL.md (Abschluss-Sheet 17.12.2026)..
- **R6.4 Staging hinter TLS-Proxy (F08).** Isoliertes Staging hinter realem TLS-Proxy; Rate-Limit je Client nachgewiesen.
  Baut auf: `deploy/`, `docs/BETRIEB_SERVER.md`.
  Neu: `deploy/docker-compose.staging.yml`.
  Stand: SDQ-039 im Code. 2.0.0-dev83 (AP14): Rate-Limit je Client-IP in deploy/nginx.beispiel.conf (20/s, Puffer 60, Anmeldung 1/s, 429) und deploy/Caddyfile.beispiel (Modul caddy-ratelimit nötig, ungeprüft); Staging-Vorlage deploy/docker-compose.staging.yml; Proxy-Probe tools/load_test.py --ziel (nur eigener Server). Lokale Probe der Vorlage (nginx 1.28.3, Dienst im Egress-Netz, alles auf einem Rechner): zwei Client-IPs je 360 Anfragen in 15 s durchgelassen, Rest 429 (docs/bench/ap14-proxy-lastprobe.json). Offen: Lastprobe im echten Staging hinter echtem TLS-Proxy (E6).
- **R6.5 Auth härten (F09).** MFA-Pflicht für Admins, Passwortregeln, TOTP-Seeds verschlüsselt gespeichert.
  Baut auf: `sales_tool/auth.py`, `sales_tool/totp.py`, `sales_tool/accounts.py`.
  Stand: SDQ-041 scrypt-Profil; seit 2.0.0-dev68 Passwortregel (12 Zeichen, Groß/Klein, Sonderzeichen) und TOTP-Seeds mit getrenntem Server-Schlüssel verschlüsselt. 2.0.0-dev80 (AP12): zweiter Faktor Pflicht für Verwaltungskonten im Server für mehrere Organisationen (accounts._admin_mfa, accounts._mfa_required) mit Übergangsfrist ab Stichtag bzw. Ernennung (Einstellung mfa_frist_tage, Standard 14 Tage, 0 = sofort); nach Ablauf führt die Anmeldung nur zur Einrichtung, keine Organisation ist erreichbar, bestehende Sitzungen werden herabgestuft; Verwaltung kann den zweiten Faktor nicht abschalten; TOTP nach RFC 6238 mit der Standardbibliothek, Schlüssel nur bei der Einrichtung sichtbar, Wiederherstellungscodes gehasht. Tests: tests/test_ap12_sicherheit.py (AdminMfaTests), Browser tests/e2e/test_ap12_sicherheit_browser.py.
- **R6.6 Kontingente und Lasttests (F10).** Mandantenkontingente für Import, Jobs und Speicher; Lasttest mit Profil.
  Baut auf: `sales_tool/multi_server.py`, `sales_tool/research/jobs.py`.
  Neu: `tools/load_test.py`.
  Stand: 2.0.0-dev82: Kontingente je Organisation im Server für mehrere Organisationen (sales_tool/kontingent.py): Speicher (kontingent_speicher_mb, Vorgabe 5120, HTTP 507, lesen/exportieren/löschen bleibt), Import je Kalendertag (kontingent_import_mb, Vorgabe 2048, HTTP 429) und offene Arbeitsschritte (kontingent_auftraege, Vorgabe 5000, HTTP 429, in research.jobs.submit für Anfrage, Planer und Firmenakte); einstellbar mit betreiber … einstellung, Stand mit betreiber … kontingent bzw. GET /api/kontingent. Tests: tests/test_ap13_kontingente.py (7, Abweisung je Mandant, andere Organisation unbeeinflusst). Lasttest tools/load_test.py (nur 127.0.0.1, Profil in docs/BETRIEB_SERVER.md, Messwerte docs/bench/ap13-lastprofil*.json, keine 5xx). Offen: Messung im Staging (R6.4); Antwortzeiten bei vielen gleichzeitigen Anfragen in einem Prozess brechen in der Messumgebung ein.
- **R6.7 Exportsicherheit (F11).** Formelanfänge in allen Tabellen-Exporten neutralisieren; Testfälle je Export.
  Baut auf: `sales_tool/datev.py`, `sales_tool/pilot.py` (CSV-Export).
  Stand: SDQ-042 für DATEV. 2.0.0-dev80 (AP12): Inventar aller acht CSV-/Tabellen-Exporte in sales_tool/exports.py::INVENTORY und docs/EXPORTE.md; einheitlicher Formelschutz exports.safe_cell/csv_text (Apostroph vor =, +, -, @, Tabulator, Wagenrücklauf; reine Zahlen bleiben), DATEV entfernt die Zeichen am Feldanfang; tests/test_ap12_exports.py: ein Formeltest je Export und ein Test, der bei einem neuen, nicht inventarisierten Export rot wird. DATEV-Probeimport bleibt bei R5.6.
- **R6.8 Audit und Recovery (F12).** Externer Log-Anker, Backup-Alarm, Restore auf leerem System geübt.
  Baut auf: `sales_tool/audit_trail.py`, `sales_tool/betreiber.py`, `sales_tool/ueberwachung.py`, `tools/betrieb_uebung.py`.
  Stand: 2.0.0-dev88 (AP15): Protokoll-Anker extern (betreiber anker-ablegen, vor jeder Sicherung, nie überschrieben, verweigert bei gekürzter Kette), Alarm bei ausbleibender Sicherung und fehlendem/altem/unpassendem Anker (betreiber ueberwachen), Restore auf leerem System mit Ankerprüfung geübt: docs/uebungen/AP15_BETRIEBSUEBUNG.md, tests/test_ap15_betrieb.py. Übung auf echtem Staging-Server offen (E6).
- **R6.9 Angriffsflächen der Intelligence Engine.** Tests für SSRF/DNS-Rebinding, HTML-/Markdown-XSS, Prompt Injection, XML-XXE, PDF-/ZIP-Bomben, Pfadmanipulation, falsche Personen-Merges, Datenabfluss über Modelle, mandantenübergreifende Caches.
  Baut auf: `tests/test_sdq033_pruefbericht.py`.
  Neu: `tests/test_intelligence_attacks.py`, `tests/test_ap22_angriffsflaechen.py`, `tests/test_r69_attack_surfaces.py`.
  Stand: 2.0.0-dev82: tests/test_intelligence_attacks.py (12) – Anweisungen in Webseiten und Dokumenten (Regel 6 bleibt, keine Kontaktdaten aus der Modellantwort), übergroße Sitemaps und Feeds sowie DTD in UTF-16 (neu abgewiesen), Weiterleitungsketten und SSRF über Weiterleitung, Unicode-Tricks in Belegen und Domains (unsichtbare Zeichen entfernt, Homoglyphen verworfen). Schon vorher: SSRF/DNS-Rebinding (tests/test_sprintS1_fetch.py), XXE, Bomben, ZIP-Pfade (tests/test_r1_discovery.py, tests/test_r3_documents.py). 2.0.0-dev101 (AP22): HTML-/Markdown-XSS, falsche Personen-Merges, Datenabfluss über Modelle und mandantenübergreifende Caches mit eigenem Negativtest in tests/test_ap22_angriffsflaechen.py (17) und tests/e2e/test_ap22_markdown_browser.py; vier Lücken geschlossen (Markdown-Exporte, Sperre beim Zusammenführen, Ergebnis und Schalter des Quellen-Checks je Organisation) 2.0.0-dev101 (Parallelzweig): tests/test_r69_attack_surfaces.py – gleichnamige Personen werden nach dem Zusammenführen zweier Firmen nicht still auf einen anderen CRM-Kontakt umgehängt (org_graph.add_claim, derive überspringt mit Hinweis); im Server für mehrere Organisationen kein Sprachmodell (ai_provider.analyze, ai_lab); Seiten-Zwischenablage je Organisation, im Mehrmandanten-Prozess ohne Organisation kein gemeinsamer Bereich (research/pagecache._key). 2.0.0-dev104: beide Fassungen zusammengeführt, für Markdown gilt mdsafe aus AP22..
- **R6.10 Unabhängige Security-Nachprüfung.** F01–F12 und neue Angriffsflächen je Commit/Artefaktdigest gegenprüfen lassen.
  Baut auf: `docs/SICHERHEITSPRUEFUNG_2026-11-24.md`.
  Neu: Prüfbericht der Nachprüfung.
- **R6.11 Skill saas-operations.** Deployment/Betrieb → SBOM, Security, Restore, Mandantentests.
  Neu: `.claude/skills/saas-operations/SKILL.md`.
  Stand: 2.0.0-dev82: .claude/skills/saas-operations/SKILL.md (Mandantentrennung, Kontingente, Deployment, Sicherung und Wiederherstellung, Paket und SBOM) mit Restore- und Mandantentests als Prüfpunkten; im Skills-Register (tests/test_skills_registry.py).
- **R6.12 Geschlossene Beta.** Kleine, bezahlte Beta erst nach bestandener Nachprüfung und Freigabe.
  Baut auf: `sales_tool/einladungen.py`, `sales_tool/abrechnung.py`.

### R7 – Öffentlicher Start

*Support, Betrieb, Tarif und Onboarding; öffentlicher Start nur bei erfüllten Gates.*

| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |
|---|---|---|---|---|---|---|
| **R7.1** | Support, Incident- und Rollbackplan | P0 | teilweise | Betrieb | R6.8 | Übung mit Protokoll |
| **R7.2** | Tarif, Onboarding, Betreiberworkflow | P1 | blockiert | Eigentümer | E1 | Entscheidung dokumentiert und umgesetzt |
| **R7.3** | Rechtliche Freigabe | P0 | teilweise | Recht | R1.1 | Schriftliche Freigabe |
| **R7.4** | Beobachtbarkeit | P1 | teilweise | Betrieb | R6.4 | Alarmkette getestet |
| **R7.5** | Öffentlicher Start | P0 | blockiert | Eigentümer | R5.1, R5.2, R6.10, R6.12, R7.1, R7.2, R7.3, R7.4 | Alle Gates erfüllt |

- **R7.1 Support, Incident- und Rollbackplan.** Erreichbarkeit, Eskalation, Rollback eines Releases und einer Migration geübt.
  Baut auf: `docs/BETRIEB_SERVER.md`.
  Neu: `docs/INCIDENT_UND_ROLLBACK.md`.
  Stand: 2.0.0-dev88 (AP15): docs/INCIDENT_UND_ROLLBACK.md (Rollen, Einstufung, Ablauf, Rollback von Release und Migration); Rollback einer Migration per zurueckspielen geübt (docs/uebungen/AP15_BETRIEBSUEBUNG.md, Fall C); 2.0.0-dev102: Release-Rollback auf den Code der Vorversion geübt (tools/betrieb_uebung.py --vorversion auto, Fall D: Sicherung mit alter Version, Update, 5a-Prüfung vor dem Start, 5b mit alter Version, alte Version bereit; docs/uebungen/AP15_BETRIEBSUEBUNG.md, tests/test_r71_rollback.py). Dabei gefunden und behoben: die Vorversion etikettierte eine neuere Datenbank beim Start still um; ab dev102 verweigert jede Version den Start auf einer neueren Datenbank (Einzelplatz bricht ab, Server sperrt nur die betroffene Organisation mit 503). Offen: Übung mit echten Rollen, echtem Alarmdienst und signiertem Paket der Vorversion auf Staging (E6).
- **R7.2 Tarif, Onboarding, Betreiberworkflow.** Tarif und Zahlungsweg entscheiden; vor öffentlichem Verkauf Betreiberworkflow oder freigegebene Integration; Transaktionsmails nur nach Freigabe.
  Baut auf: `sales_tool/abrechnung.py` (Tarifstatus, SDQ-028), `sales_tool/einladungen.py`.
  Stand: Abschluss-Sheet 17.12.2026: Tarif nach dem Pilot (E1); vorläufige Arbeitsannahme im Entscheidungsfeld E1..
- **R7.3 Rechtliche Freigabe.** Zweck, Rechtsgrundlage, Art. 14/21 DSGVO, § 7 UWG, Quellen- und Exportrechte, AVV.
  Baut auf: `docs/RECHTLICHES.md`.
  Stand: 2.0.0-dev103 (Abschluss-Sheet 17.12.2026, E8): Art.-14-Wortlaut vom Eigentümer freigegeben, Hinweis im Briefentwurf nennt jetzt „schriftliche Rechtsfreigabe steht aus (R7.3)“ (sales_tool/kanal_ampel.py, tests/test_ap10_kanal_ampel.py::LetterTests::test_first_letter_has_hint_with_source_followups_do_not); Telefonregel wie umgesetzt; AVV-Entwurf docs/AVV_ENTWURF.md. Offen: schriftliche Freigabe, Quellen- und Exportrechte, Prüfung des AVV-Entwurfs..
- **R7.4 Beobachtbarkeit.** Monitoring, Alarme, Kapazität; Grundlage für PostgreSQL-/Queue-Entscheidung erst nach Messwerten.
  Baut auf: /healthz, /readyz (SDQ-017), Betriebsprotokoll (SDQ-019).
  Stand: Health-Endpunkte und JSON-Betriebsprotokoll seit dev63; 2.0.0-dev88 (AP15): Alarmkette betreiber ueberwachen → alarme.jsonl und Webhook, Timer alle 15 min, getestet mit Empfänger auf 127.0.0.1 (tests/test_ap15_betrieb.py, Übung Fall B). Offen: echter Alarmdienst, Kapazitätsmessung auf Staging (E6).
- **R7.5 Öffentlicher Start.** Nur bei erfüllten Gates (siehe Kennzahlen und Sicherheitsbefunde).

## Sicherheitsbefunde F01–F12

Prüfbericht vom 24.11.2026 (geprüft auf dev64). Stand laut dev65-Dokumentation, nicht unabhängig nachgeprüft – das ist Paket R6.10.

Gate-Tests laufen in jeder CI; die Planprüfung stellt sicher, dass jeder genannte Test existiert. Weg der Nachprüfung: [SICHERHEITS_NACHPRUEFUNG.md](SICHERHEITS_NACHPRUEFUNG.md).

| Befund | Thema | Stand dev65 | Verantwortlich | Gate-Tests | Offener Nachweis | Pakete |
|---|---|---|---|---|---|---|
| F01 | Einladungsbindung | behoben laut Doku (SDQ-033) | Engineering | `test_sdq033_pruefbericht.py` test_other_account_cannot_take_invitation<br>`test_sdq033_pruefbericht.py` test_concurrent_use_creates_no_membership | unabhängige Regression (R6.10) | R0.6, R6.10 |
| F02 | Sofortiger Session-Widerruf | behoben laut Doku (SDQ-034) | Engineering | `test_sdq033_pruefbericht.py` test_password_change_ends_org_session_on_second_device<br>`test_sdq033_pruefbericht.py` test_operator_reset_and_lock_end_sessions_in_all_orgs | unabhängige Regression (R6.10) | R0.6, R6.10 |
| F03 | Zielbindung von Zugangsdaten | behoben laut Doku (SDQ-035) | Engineering | `test_sdq033_pruefbericht.py` test_sales_role_cannot_change_connectors<br>`test_sdq033_pruefbericht.py` test_target_change_forgets_password | kryptografische Zielbindung prüfen lassen (R6.10) | R0.6, R6.10 |
| F04 | Mandantenisolation der Recherche-Einstellungen | behoben laut Doku (SDQ-036) | Engineering | `test_sdq033_pruefbericht.py` test_settings_are_per_organisation<br>`test_gate_isolation.py` test_job_of_one_org_never_runs_in_the_other | unabhängige Prüfung der Mandantenisolation (R6.10) | R0.6, R0.7, R6.10 |
| F05 | Egress, DNS-Rebinding auch CalDAV/IMAP | teilweise (SDQ-037) | Betrieb | `test_sdq033_pruefbericht.py` test_hosted_org_cannot_choose_legacy_or_browser<br>`test_sdq033_pruefbericht.py` test_hosted_connector_targets_must_be_public<br>`test_sprintS1_fetch.py` test_dns_rebinding_blocked_by_pinning<br>`test_ap14_lieferkette.py` test_internal_ranges_are_blocked | Netzregeln als Deploy-Konfiguration mit Containertest seit 2.0.0-dev83 (AP14); offen: Test im echten Staging, IPv6 im Container, eigener Abrufprozess (R6.1) | R6.1 |
| F06 | Restore: Signaturen, Schlüssel, Quarantäne | teilweise | Engineering | `test_sdq033_pruefbericht.py` test_web_restore_blocked_in_server<br>`test_gate_isolation.py` test_restore_keeps_later_suppressions<br>`test_dev68_schluessel.py` test_manifest_rewritten_with_matching_checksums_is_refused<br>`test_ap12_sicherheit.py` test_restore_ends_sessions_and_holds_jobs<br>`test_ap12_sicherheit.py` test_release_checks_suppressions_again<br>`test_ap12_sicherheit.py` test_content_of_other_organization_refused | Code-Teil erledigt seit 2.0.0-dev80 (AP12): Quarantäne nach Restore, Manifest-Prüfung; Manifest-Signatur Ed25519 seit dev68. Offen: unabhängige Nachprüfung (R6.10) | R6.2 |
| F07 | Lieferkette: Signatur, Python 3.10, Hash-Locks | teilweise (SDQ-038) | Engineering | `test_sdq033_pruefbericht.py` test_team_lock_has_fixed_cryptography<br>`test_sdq033_pruefbericht.py` test_missing_lock_refuses_install<br>`test_ap14_lieferkette.py` test_tampered_package_is_rejected | Release-Signatur seit 2.0.0-dev83 im Code und in der CI (AP14), bis zum Release-Schlüssel des Eigentümers nur Probesignatur (R6.3); Python 3.10 seit dev75 gestrichen (E5); Advisory-Prüfung in CI (R0.5) | R0.5, R6.3 |
| F08 | Proxy-Staging, Rate-Limit je Client | Code behoben (SDQ-039) | Betrieb | `test_sdq033_pruefbericht.py` test_forwarded_for_only_from_trusted_proxy<br>`test_sdq033_pruefbericht.py` test_untrusted_forwarded_for_is_ignored<br>`test_ap14_lieferkette.py` test_nginx_limits_per_client_ip | Rate-Limit je Client in den Proxy-Beispielen und lokale Probe seit 2.0.0-dev83 (AP14); offen: Messung im echten Staging hinter TLS-Proxy (R6.4, E6) | R6.4 |
| F09 | Auth: MFA Admins, Passwortregeln, Seeds | teilweise (SDQ-041) | Engineering | `test_sdq033_pruefbericht.py` test_old_hash_upgraded_on_login_only<br>`test_dev68_schluessel.py` test_secret_never_in_plain_text_and_key_outside_data<br>`test_dev68_passwort_zweitfaktor.py` test_every_way_to_set_a_password_checks_the_rule<br>`test_ap12_sicherheit.py` test_after_deadline_administration_locked_setup_still_possible | Code-Teil erledigt seit 2.0.0-dev80 (AP12): MFA-Pflicht für die Verwaltung mit Übergangsfrist (Standard 14 Tage); seit dev68 Passwortregel und verschlüsselte TOTP-Seeds. Offen: unabhängige Nachprüfung (R6.10) | R6.5 |
| F10 | Ressourcen: Kontingente, Lasttests | teilweise (SDQ-040) | Engineering | `test_sdq033_pruefbericht.py` test_public_readiness_is_cached<br>`test_ap13_kontingente.py` test_job_quota_per_organization | Kontingente und Lasttest vorhanden (2.0.0-dev82); offen: Messung im Staging (R6.4) und Antwortzeiten bei vielen gleichzeitigen Anfragen in einem Prozess (Messumgebung: Median um 1 s bei 12 gleichzeitigen Nutzern) | R6.6 |
| F11 | Export: DATEV-Probeimport, Formeltests | DATEV-Fix laut Doku (SDQ-042) | Engineering | `test_sdq033_pruefbericht.py` test_formula_starts_removed<br>`test_phase4_center.py` test_export_csv<br>`test_ap12_exports.py` test_no_new_export_without_inventory<br>`test_ap12_exports.py` test_export_recherche_uebersicht | Formeltests aller Exporte erledigt seit 2.0.0-dev80 (R6.7, docs/EXPORTE.md). Offen (organisatorisch): DATEV-Probeimport bei der Steuerberatung und Sichtprüfung in Excel/LibreOffice (R5.6) | R5.6, R6.7 |
| F12 | Audit/Recovery: Log-Anker, Alarm, Restore leer | teilweise (SDQ-043) | Betrieb | `test_sdq033_pruefbericht.py` test_truncation_detected_with_anchor<br>`test_ap15_betrieb.py` test_anchor_stored_outside_never_overwritten<br>`test_ap15_betrieb.py` test_protocol_and_plan_in_repository | Übung auf echtem Staging-Server mit echtem zweiten Ort und Alarmdienst (E6); Ablage, Alarm und Restore auf leerem System seit 2.0.0-dev88 umgesetzt und mit erfundenen Daten geübt | R6.8 |

**Release-Regel:** Keine öffentliche Registrierung oder Produktivfreigabe bei offenen hohen/kritischen Befunden, fehlender Gegenprüfung oder ungetesteter Wiederherstellung. SHA-256 allein authentifiziert keine Updates.

## Kennzahlen und Gates

Vorgeschlagene Abnahmegrenzen, keine Ergebnisse; vom Eigentümer zu bestätigen (Entscheidung E4).

| Kennzahl | Ziel für Pilot/Beta | Messmethode | Gate in Phase |
|---|---|---|---|
| Company Match Precision | ≥ 95 % | korrekte Identitäten / überprüfte Zuordnungen | R1 |
| Kontakt-/Rollenpräzision | ≥ 95 % | korrekte aktuelle Name-Firma-Rolle / geprüfte Funde | R2 |
| Recall der Referenzrollen | ≥ 70 % | gefundene / unabhängig belegte auffindbare Zielrollen | R2 |
| Evidenzabdeckung | 100 % | übernommene Claims mit validierbarer Fundstelle | R2 |
| Hierarchiefehler | 0 unbelegte bestätigte Kanten | manuelle Graph-Gegenprüfung | R4 |
| Tenant-/Sperrverletzungen | 0 in definierten Tests | Negativtests Import, Job, Export, Restore | R0 |
| Pilotaufgaben ohne Hilfe | ≥ 80 % | mind. 5 Pilotnutzer; Zeit und Abbrüche | R5 |
| Effizienz | Baseline → Verbesserung; höchstens 3 Minuten je geprüftem Kontakt (E4, 17.12.2026) | p50/p95 Zeit, Requests, CPU/RAM, Kosten je geprüftem Kontakt | R5 |

## Reifeprofil

Arbeitsbewertung des Plans (0 = fehlt … 100 = produktiv unabhängig nachgewiesen), keine Gesamtnote.

| Dimension | Ist (Schätzung) | Ziel Beta | Phasen |
|---|---|---|---|
| Firmensuche | 55 | 80 | R1, R5 |
| Kontakte / Namen | 35 | 80 | R2 |
| Quellen / Evidenz | 65 | 90 | R1, R2, R3 |
| Organigramm / Beziehungen | 10 | 75 | R3, R4 |
| Sales-Workflow | 75 | 85 | R4, R5 |
| UX / Onboarding | 65 | 85 | R4, R5 |
| Abrechnung | 65 | 85 | R5 |
| SaaS-Betrieb | 45 | 85 | R6, R7 |
| Sicherheit | Gate statt Score | – | R0, R6 |

## Technologieregister

Kandidaten, keine Installationsliste. Jede neue Abhängigkeit braucht Lizenz-, Sicherheits-, Performance- und Plattformprüfung (Softwarelizenz, Modellgewicht-Lizenz und Datenrechte getrennt) und einen Eintrag in `docs/BESTANDTEILE.md`.

| Repository (GitHub) | Verwendung | Prio | Paket |
|---|---|---|---|
| bestehend: HTTP-Fetcher, SQLite, RapidFuzz | beibehalten; keine zweite Crawler-/DB-Architektur | P0 | R1.4 |
| schemaorg/schemaorg | Schema-Referenz für Person/Organization, kein Laufzeitzwang | P0 | R2.1 |
| tiran/defusedxml | sichere XML-, Sitemap- und Registerverarbeitung | P0 | R1.3 |
| kurtmckee/feedparser | RSS/Atom aus bereits abgerufenen Bytes | P0 | R1.3 |
| py-pdf/pypdf | PDF-Text im isolierten Parserprozess | P0 | R3.2 |
| jsvine/pdfplumber | Tabellenextraktion, nur bei Zusatznutzen | P1 | R3.2 |
| explosion/spaCy | DE/EN-NLP, optionales Profil | P1 | R2.5 |
| urchade/GLiNER | lokale Entitätserkennung; Modelllizenz prüfen | P1 | R2.5 |
| cytoscape/cytoscape.js | Graph-UI ohne React-Migration, lokal gebündelt | P1 | R4.3 |
| kieler/elkjs | optionales Layout für größere Organigramme | P2 | R4.3 |
| networkx/networkx, dedupeio/dedupe | nur bei messbarem Zusatznutzen gegenüber SQL/RapidFuzz | P2 | R4.2 |
| ollama/ollama, ggml-org/llama.cpp | Ollama beibehalten; llama.cpp nur als Alternative | P1/P2 | R2.5 |
| tesseract-ocr/tesseract, ocrmypdf/OCRmyPDF | OCR nur bei tatsächlich gescannten Dokumenten | P2 | R3.2 |
| commoncrawl/cc-index-server | historische Recherche, kein aktueller Vollindex | P2 | R1.3 |
| scrapy/scrapy, searxng/searxng | nur Architekturvergleich bzw. optionale Metasuche; keine Umgehung | P2 | R1.3 |
| HypothesisWorks/hypothesis | Property-Tests für Parser, Identität, Graph (Dev) | P0 | R4.2 |
| pypa/pip-audit, google/osv-scanner | Abhängigkeits- und Advisory-Checks (Dev/CI) | P0 | R0.5 |
| gitleaks/gitleaks, astral-sh/ruff | Secret-Scan und Codequalität (Dev/CI) | P0 | R0.5 |
| Graphify-Labs/graphify | Code-Graph für Reviews und Auswirkungsanalyse (Dev, lokal, nur Quelltext, ohne KI-Backend und Hooks; tools/code_graph.py) | P1 | R0.4 |
| microsoft/playwright, zaproxy/zaproxy | E2E vorhanden; ZAP nur gegen eigene Staging-Systeme | P1 | R6.9 |

Bereits geprüft und verworfen bzw. optional: Scrapling und Trafilatura (optional, im Benchmark langsamer), Extruct (Installationsproblem unter Python 3.13), DuckDB (schnellerer Import, deutlich mehr Speicher). Änderung nur mit neuer Messung.

## Skills

Skills steuern die Arbeit von Claude Code; sie sind keine Laufzeitfunktion und keine Sicherheitsgrenze.

| Skill (`.claude/skills/`) | Status | Auslöser / Prüfung | Paket |
|---|---|---|---|
| privacy-and-contact-guardrails | vorhanden | Kontaktwege, Personen, Sperren, Importe, Entwürfe | R0.4 |
| qa-release-gate | vorhanden | vor jedem Commit oder Release | R0.4 |
| dependency-security | vorhanden | neue Pakete oder Lockfile-Änderungen → SBOM, Advisory, Lizenz | R0.4 |
| research-source-policy | vorhanden | neue Quelle oder Abruflogik → Rechte, Limits, SSRF, Offline | R1.2 |
| research-benchmark | vorhanden | neue Extraktion → reproduzierbarer Vergleich | R1.7 |
| contact-entity-evidence | vorhanden | Person/Rolle → Identität, Beleg, Kandidatenstatus, Sperren | R2.6 |
| ponytail | vorhanden | Code-Änderung, Fehlerbehebung, Paketwahl → kleinste vollständige Änderung (externes Original, gepinnt, ohne Hooks) | R0.4 |
| document-intelligence | vorhanden | PDF/XML/CSV → Isolation, Limits, Fundstellen | R3.5 |
| organization-graph | vorhanden | Beziehung → Typ, Beleg, Status, Zyklen, Export | R4.7 |
| saas-operations | vorhanden | Deployment → SBOM, Security, Restore, Mandantentests | R6.11 |

## Entscheidungen außerhalb des Engineerings

| ID | Verantwortlich | Entscheidung / Nachweis | Benötigt für |
|---|---|---|---|
| E1 | Eigentümer | Zielgruppen, Tarif und Zahlungsweg | R7.2 |
| E2 | Eigentümer | Zulässige Quellen (Freigaben in der Source Registry) – entschieden 26.11.2026: Wikidata, OpenStreetMap/Overpass, Nominatim, GLEIF, TED und öffentliche Firmen-Websites freigegeben | R1.1 |
| E3 | Eigentümer | Referenz- und Pilotliste (≥ 100 Firmen, ≥ 5 Pilotnutzer) | R1.6 |
| E4 | Eigentümer | Nutzen-Gates: Zielwerte der Kennzahlen bestätigen | R5.1 |
| E5 | Eigentümer | Python-Support (3.10 behalten oder streichen) | R6.3 |
| E6 | Betrieb | Hosting, Egress, TLS-Proxy, Quotas, Schlüsselverwahrung, Backup, Log-Anker | R6.1 |
| E7 | Extern | Unabhängige Security-Nachprüfung F01–F12 je Artefaktdigest | R6.10 |
| E8 | Recht | Datenschutz und Wettbewerbsrecht (Art. 14/21 DSGVO, § 7 UWG, AVV, Quellen-/Exportrechte) – dazu Rechte an den Trainingsdaten des NLP-Modells de_core_news_sm (TIGER, WikiNER) vor gewerblichem Einsatz (R2.5) | R7.3 |
| E9 | Steuerberatung | DATEV-Probeimport, offizieller XRechnung-Validator | R5.6 |

## Bezug zur bisherigen Roadmap

| Bisher | Jetzt |
|---|---|
| M21 Lokaler Recherchepilot | R1.6, R5.1, R5.2 |
| M22 Quellenstatus und Datenqualität | R1.1, R1.5 |
| SDQ-006 / SDQ-029 Recherche-Benchmark | R1.6, R5.1 |
| SDQ-007 Identitätsstufen | R1.5 |
| SDQ-008 Provider-Beschreibung | R1.1 |
| SDQ-033 bis SDQ-043 (Prüfbericht 24.11.) | R0.6, R6.1, R6.2, R6.3, R6.4, R6.5, R6.6, R6.7, R6.8 |
| „Später – SaaS“ | R6, R7 |

## UX-Programm U1–U10

Quelle: Auftrag „Product Design & UX Architecture 2.0“ (26.11.2026), Bestandsaufnahme docs/UX_BESTANDSAUFNAHME.md. Läuft neben R1–R7 und ändert deren Abnahmen nicht. Der im Auftrag genannte separate Explorer-Designprompt liegt nicht vor; visuelle Vorgaben stammen nur aus U2. Neue Hauptnavigation erst nach Pilot-Test (R5.2) – die 13 Arbeitsansichten kommen als Reiter in die sechs Bereiche.

Stand aller 10 UX-Pakete: 10 erledigt.

| ID | Paket | Status | Bezug zu R | Abnahme |
|---|---|---|---|---|
| **U1** | Bestandsaufnahme und Funktionsmatrix | erledigt | R0.8 | Jede Zielansicht mit Stand, Datei und Lücke<br>Konflikte mit ROADMAP und M07 benannt |
| **U2** | Designsystem Professional Light / Research Dark | erledigt | – | Tokens der Vorgabe in hell und dunkel, Kontrast AA je Theme<br>Keine Schrift unter 11 px, Radien und Schatten nur über Tokens<br>Keine Abrufe nach außen für Schriften |
| **U3** | Application Shell | erledigt | – | Panel und Navigation per Tastatur bedienbar, Fokus kehrt zurück<br>Bei 390 px kein seitliches Scrollen |
| **U4** | Arbeitsansichten (13) als Reiter in den sechs Bereichen | erledigt | R2.4, R4.3, R5.5, R1.1 | Contact Explorer und Company Compare vorhanden<br>Jede Ansicht hat Lade-, Leer-, Teil-, Fehler-, Offline-, Rechte- und Veraltet-Zustand |
| **U5** | Persönliche Ansichten je Nutzer und Workspace | erledigt | R6.7 | Einstellungen eines Kontos wirken nicht bei einem anderen<br>Geteilte Ansicht enthält keine Daten, nur Filter und Spalten |
| **U6** | Sales Intelligence: vier erklärte Dimensionen | erledigt | R4.4 | Jede Dimension mit Begründung und Lücken<br>Kontaktierbarkeit hebt nie die Kontaktsperre auf |
| **U7** | Source Intelligence: Metadaten je Feld | erledigt | R1.1, R2.3 | Feld ohne Fundstelle ist sichtbar als „ohne Beleg“ markiert (Entscheidung 17.12.2026, statt ausgeblendet)<br>Lizenz „unklar“ ist sichtbar markiert<br>Keine geschätzte Konfidenz; je Feld Prüfstatus und Zahl der Quellen |
| **U8** | Suche und Akquise-Ablauf | erledigt | – | Jeder erkannte Filter ist sichtbar und entfernbar<br>Kontaktaufnahme nur nach Sperrprüfung (Regel 1) |
| **U9** | Zustände, Barrierefreiheit, Leistung und Sicherheit | erledigt | R5.4, R6.7 | Firmenliste mit 5.000 Firmen in Seiten<br>Automatische WCAG-Prüfung in der CI |
| **U10** | Tests und Bewertung je Ansicht | erledigt | R5.2 | Jede Ansicht mit Bewertung und Nachweis<br>Restschwächen in EINSCHRAENKUNGEN |

- **U1 Bestandsaufnahme und Funktionsmatrix.** Architektur, Designsystem, Navigation, Schnittstellen und Tests gezählt; Funktionsmatrix der 13 Zielansichten (vorhanden/teilweise/fehlt); Konflikte mit bestehenden Entscheidungen und Vorschlag zur Auflösung.
  Baut auf: `docs/UX_BESTANDSAUFNAHME.md`.
  Stand: 2.0.0-dev72: docs/UX_BESTANDSAUFNAHME.md; tests/test_plan_structure.py prüft, dass das Dokument existiert.
- **U2 Designsystem Professional Light / Research Dark.** Theme „Professionell“ (Primär #2447A8, Navigation #14161A, Hintergrund #FAFAF8, Linien #E3E2DC, Positiv #1D7A4C, Kritisch #A32B2B, Warnung #B4610E, Neutral #6B7280), Radius 6 px, Geist und JetBrains Mono lokal mit Prüfsumme, Dichten Kompakt 32 / Standard 40 / Komfort 52 px, hell/dunkel/System, Kontrast je Theme geprüft.
  Baut auf: `sales_tool/public/style.css`, `sales_tool/appearance.py`, `sales_tool/public/fonts/fonts.json`.
  Stand: 2.0.0-dev72: Theme, Schriften, Dichten und Rolle „positiv“; tests/test_ux_design_system.py, tests/test_v2_appearance.py, tests/e2e/test_appearance_browser.py; 2.0.0-dev84 (AP16): Altwerte auf Tokens (Ecken, Schatten, Laufzeiten), keine Schrift unter 11 px, Textfarben nur aus Textrollen, Kontrast AA im Browser in allen 24 Ansichten und fünf Themes gemessen – tests/test_ap16_ux.py, tests/e2e/test_ap16_ux_browser.py.
- **U3 Application Shell.** Einklappbare Navigation auf dem Desktop, optionale Filter-Seitenleiste, rechtes Detailpanel (472 px) als Schnellansicht neben Listen – die Firmenakte bleibt die Vollansicht (M07 Variante B) –, Benachrichtigungen neben der Aufträge-Übersicht, Befehle in Strg+K.
  Baut auf: `sales_tool/public/nav.js`, `sales_tool/public/search.js`, `sales_tool/public/jobs.js`.
  Stand: vorhanden: sechs Bereiche mit Reitern, Strg+K-Suche, Aufträge-Übersicht, mobile Schublade (Bestandsaufnahme Abschnitt 2); 2.0.0-dev84 (AP16): Schnellansicht 472 px neben der Firmenliste, per Tastatur bedienbar, Fokus kehrt zur Zeile zurück; alle 24 Ansichten bei 390 px ohne seitliches Scrollen (tests/e2e/test_ap16_ux_browser.py). Offen: einklappbare Navigation auf dem Desktop, Filter-Seitenleiste, Schnellansicht in weiteren Listen, Benachrichtigungen; 2.0.0-dev85 (AP20): Navigation auf dem Desktop einklappbar (gespeichert), Filter-Seitenleiste der Firmenliste (Passung, Fälligkeit, Kontakterlaubnis; in gespeicherten Ansichten und Adressen), Schnellansicht auch in der Pipeline, Benachrichtigungen neben der Aufträge-Übersicht, Befehle in Strg+K (Gehe zu …, Navigation, Filterleiste, Benachrichtigungen); per Tastatur mit Fokus-Rückgabe und bei 390 px ohne seitliches Scrollen geprüft (tests/e2e/test_ap20_shell_browser.py).
- **U4 Arbeitsansichten (13) als Reiter in den sechs Bereichen.** Company und Contact Explorer, Research Workspace, Signal Intelligence, Smart Search, Watchlists, Outreach- und Call Workspace, Geo Explorer, Company Compare, Data & Source Intelligence, Analytics, Administration. Tabelle als zentrale Fläche; Kanban nur für Vertriebsphasen, Karte nur für Geo (Kacheln erst nach Quellen-Freigabe), Diagramme nur für echte Auswertungen.
  Baut auf: `sales_tool/public/leadlist.js`, `sales_tool/candidates.py`.
  Stand: 11 von 13 Ansichten teilweise vorhanden, Contact Explorer und Company Compare fehlen (Bestandsaufnahme Abschnitt 2); 2.0.0-dev86 (AP17): Contact Explorer (Firmen · Kontakte) und Company Compare (Firmen · Vergleich) vorhanden, mit Browser-Tests (tests/e2e/test_ap17_explorer_browser.py); Zustände über zustand.js in allen 26 Ansichten, vollständig durchgespielt in der Firmenliste, Fehler und Rechte zusätzlich im Contact Explorer. Offen: Research Workspace, Signal Intelligence, Watchlists, Geo Explorer und Analytics als eigene Arbeitsansichten (heute Teilansichten bestehender Reiter); 2.0.0-dev102: die fünf offenen Arbeitsansichten als eigene Reiter mit Adresse – Arbeitsplatz (Finden · Analysen, Recherche-Schritte je Firma, Teilfehler, Fortsetzen/Abbrechen/erneut an einer Stelle), Signalverlauf (Finden · Analysen, 12 Monate, Trend, Relevanz und Beleg getrennt), Karte (Finden, Ortsmitte der PLZ aus dem mitgelieferten Gemeindeverzeichnis, eigenes SVG ohne Kartenkacheln, per Tastatur bedienbar), Listen (Firmen, persönlich und geteilt, „Zur Liste“ aus jeder Ansicht, Schema 58 → 59) und Kennzahlen (Angebote, Recherche/Vertrieb/Abrechnung mit Zähler und Nenner); Zustände über zustand.js, Leer-Zustand je Ansicht; Tests: tests/test_u4_arbeitsansichten.py, tests/e2e/test_u4_ansichten_browser.py (1280 und 390 px), a11y- und XSS-Prüfung aller 31 Ansichten (tests/e2e/test_ap16_ux_browser.py, test_ap20_shell_browser.py). Smart Search, Outreach-, Call-Workspace, Data & Source Intelligence und Administration bleiben funktional wie in der Bestandsaufnahme beschrieben.
- **U5 Persönliche Ansichten je Nutzer und Workspace.** Ein Ansichtszustand für Spalten, Breiten, fixierte Spalten, Zeilenhöhe, Sortierung, Gruppierung, Filter, Standardansicht, geteilte Listen, Theme und Panel; im Team- und Mehrmandantenbetrieb je Konto. Ansichtswechsel verliert keine Arbeit.
  Baut auf: `sales_tool/focus.py`, `sales_tool/appearance.py`, `sales_tool/public/formguard.js`.
  Stand: vorhanden: gespeicherte Arbeitsansichten und Darstellung je Installation (nicht je Nutzer); 2.0.0-dev86 (AP17): je Konto im Team- und Mehrmandantenbetrieb: Spalten, Sortierung, Seitengröße, Filterleiste (/api/ui/prefs), Theme, Modus, Dichte (/api/ui/appearance), eigene Ansichten; geteilte Team-Ansichten nur mit Name, Filtern, Spalten, Sortierung (tests/test_ap17_explorer.py::AccountTests, ::PrefsUnitTests). Grenzen: keine Spaltenbreiten, fixierten Spalten, Gruppierung, Standardansicht je Konto; andere Listen ohne Zustand je Konto.
- **U6 Sales Intelligence: vier erklärte Dimensionen.** Zielkunden-Fit, Signalrelevanz, Datenqualität und Kontaktierbarkeit getrennt und erklärt; Fakt, beobachtete Änderung, technische Analyse, Schätzung, KI-Hypothese, Empfehlung und im Gespräch bestätigter Bedarf getrennt; fehlende Daten nie negativ; Zielprofile konfigurierbar.
  Baut auf: `sales_tool/qualification.py`, `sales_tool/report.py`.
  Stand: vorhanden: Passung A/B/C mit Begründung, Trennung Fakt/Hypothese/bestätigter Bedarf im Bericht und in der Akte; seit 2.0.0-dev79 (AP10) Kontaktierbarkeit als Kanal-Ampel je Firma und Person mit Begründung je Weg; Sperre schlägt jede Ampel (Abnahme „Kontaktierbarkeit hebt nie die Kontaktsperre auf“ mit tests/test_ap10_kanal_ampel.py::AmpelTests::test_lock_beats_every_light belegt). Offen: Signalrelevanz aus eigener Prüfung (AP11) und je Dimension Begründung und Lücken in einer Ansicht; 2.0.0-dev87 (AP21): vier Dimensionen je Firma mit Begründung und Lücken in einer Ansicht (Akte, Klappzeile „Einordnung“, dimensionen.py; tests/test_ap21_ux_standards.py::DimensionTests); fehlende Daten „unbekannt“, nie „schwach“. Seit 2.0.0-dev90 (AP11) Signalrelevanz aus eigener Prüfung: Relevanz und Belegqualität je Signal getrennt, Stärke nie über dem Beleg (tests/test_ap11_signale.py::AcceptanceTests::test_high_relevance_does_not_make_up_for_weak_evidence). Offen: konfigurierbare Zielprofile über das eine Profil hinaus; 2.0.0-dev103 (Abschluss-Sheet 17.12.2026): bis zu fünf Zielprofile in den Einstellungen (Auswahl „Aktives Zielprofil“, „Neues Profil“, „Profil löschen“), das aktive bewertet alle Firmen, die Firmenakte zeigt die Passung zu jedem Profil; die Sperre schlägt die Passung in jedem Profil (tests/test_u6_zielprofile.py::FitPerProfileTests::test_lock_beats_fit_in_every_profile, Browser tests/e2e/test_u6_zielprofile_browser.py).
- **U7 Source Intelligence: Metadaten je Feld.** Je Feld Quelle, Abrufdatum, Ereignisdatum, Lizenz, Prüfstatus, Aktualität, Methode, Widersprüche, manuelle Änderungen und Konfidenz sichtbar; unklare Nutzungsrechte gekennzeichnet; nichts erfunden.
  Baut auf: `sales_tool/research/evidence.py`, `sales_tool/research/sources.py`.
  Stand: vorhanden: Evidence-Vertrag v2 und Source Registry; seit 2.0.0-dev78 (AP09) in der Firmenakte je Firmenangabe Quelle, Fundstelle, Abruf-/Prüfdatum, Prüfstatus, Verfahren und Prüfsumme (Klappzeile „Firmendaten mit Fundstelle“). Abweichung: Felder ohne Fundstelle werden nach Vorgabe von AP09 sichtbar als „ohne Beleg“ gezeigt statt ausgeblendet – die Abnahme „wird nicht angezeigt“ ist damit bewusst nicht erfüllt (Entscheidung offen). Offen: Lizenz „unklar“ je Feld, Ereignisdatum, Widersprüche, manuelle Änderungen und Konfidenz.; 2.0.0-dev87 (AP21): je Feld Nutzungsrechte aus der Source Registry, „Lizenz unklar“ sichtbar markiert (Abnahme erfüllt, tests/test_ap21_ux_standards.py::FieldMetaTests), Widersprüche zwischen Belegen, Handänderungen (ab dev87 protokolliert), Ereignisdatum laut Quelle. Offen: Konfidenz je Feld (bewusst nicht geschätzt) und die Entscheidung zu „ohne Beleg“; 2.0.0-dev103 (Abschluss-Sheet 17.12.2026): Entscheidung – Felder ohne Fundstelle bleiben sichtbar als „ohne Beleg“, Konfidenz wird nicht geschätzt; stattdessen je Feld Prüfstatus und Zahl der Quellen, die denselben Wert nennen (akte_belege.field_evidence „sources“, tests/test_ap09_belegte_akte.py::FieldEvidenceTests::test_imprint_fields_carry_source_date_excerpt_and_hash_of_original).
- **U8 Suche und Akquise-Ablauf.** Natürlichsprachliche Suche wird in sichtbare, änderbare Filter übersetzt; Ablauf Recherche → Qualifizierung → Ansprechpartner → Bedarfsanalyse → Prüfung Kontaktweg → Kontaktaufnahme → Gespräch → Wiedervorlage → Angebot; keine automatische Kontaktaufnahme.
  Baut auf: `sales_tool/public/search.js`, `sales_tool/workday.py`.
  Stand: vorhanden: Strg+K-Suche, Suchprofile mit Budget, Ablauf-Schritte in der Firmenakte; 2.0.0-dev87 (AP21): Suchtext wird in sichtbare Filter übersetzt (Passung, Fälligkeit, Kontakterlaubnis, Phase, Rest als Suche); jeder Filter erscheint als Chip und lässt sich per Tastatur einzeln entfernen (tests/e2e/test_ap21_ux_browser.py); Kontaktaufnahme weiter nur nach Sperrprüfung (Regel 1). Grenzen: nur feste Wörter, keine freie Sprache; Filter nur für die Firmenliste.
- **U9 Zustände, Barrierefreiheit, Leistung und Sicherheit.** Lade-, Leer-, Teil-, Fehler- (mit Wiederholen), Offline-, Rechte- und Veraltet-Zustand je Ansicht; WCAG 2.2 AA und Tastaturbedienung; Seiten/Virtualisierung und abbrechbare Abfragen für die Firmenliste; Prüfung gespeicherter Ansichten, Exporte, Mandantentrennung, Rollen und XSS.
  Baut auf: `sales_tool/public/leadlist.js`.
  Stand: 2.0.0-dev84 (AP16): Lade-, Teil-, Fehler- (mit Wiederholen), Offline-, Rechte- und Veraltet-Zustand je Ansicht zentral (zustand.js), Leer-Zustand je Ansicht; automatische Prüfung von Textkontrast AA, Schriftgröße und seitlichem Scrollen in allen Ansichten im Browser-Test der CI (tests/e2e/test_ap16_ux_browser.py); 2.0.0-dev85 (AP20): Firmenliste mit 5.000 Firmen in Seiten (50/100/250), Laden abbrechbar (Zustand „abgebrochen“, voriger Stand bleibt), Suche bricht die vorige Abfrage ab; automatische WCAG-Prüfung aller Ansichten in der CI (1.4.11 Bedienelemente ≥3:1, Namen und Rollen, Fokus sichtbar, Überschriften, Verweise); gespeicherte Ansichten geprüft und je Organisation getrennt, Rolle „lesen“ darf nicht speichern, XSS in allen Ansichten (tests/test_ap20_shell.py, tests/e2e/test_ap20_shell_browser.py). Grenzen: „gelesen“ bei Benachrichtigungen gilt je Browser; die Seiten der Firmenliste sind clientseitig (alle Firmen werden geladen, gezeichnet wird nur die Seite); WCAG wird automatisch nur in Teilen geprüft (Kontrast Text und Bedienelemente, Namen, Rollen, Fokus, Überschriften, Breite) – kein Test mit Bildschirmleser von Hand; Exporte wurden in AP12 geprüft.
- **U10 Tests und Bewertung je Ansicht.** Visuelle Regression und Browser-Tests je Ansicht; Bewertung 0–100 je Ansicht mit prüfbarem Nachweis; verbleibende Schwächen dokumentiert, keine Behauptung vollständiger Marktreife.
  Baut auf: `tools/run_e2e.py`.
  Stand: 2.0.0-dev86 (AP17): docs/UX_BEWERTUNG.md bewertet alle 26 Ansichten 0–100 nach sechs festen, durch Tests belegten Kriterien (Durchschnitt 60, Höchstwert 90); tests/test_ap17_ux_score.py rechnet die Tabelle nach. Restschwächen in EINSCHRAENKUNGEN. Grenzen: keine visuelle Regression (Bildvergleich), Tastatur nur für 5 Ansichten einzeln belegt, Bewertung misst Testabdeckung, keine Gestaltungsqualität oder Nutzerstudie.

## So wird der Plan gepflegt

1. Status, Nachweis oder Abhängigkeit nur in `docs/plan/open_intelligence.json` ändern.
2. `python tools/plan_status.py --write` erzeugt diese Datei und den Plan-Abschnitt in `docs/ROADMAP.md` neu.
3. `tests/test_plan_structure.py` prüft Felder, Abhängigkeiten (keine späteren Phasen, keine Zyklen), Pfade der Grundlagen, F01–F12-Abdeckung, Skills, Versionsangaben und ob die erzeugten Dokumente aktuell sind.
4. „erledigt“ verlangt einen Nachweis mit Version und Test; „teilweise“ einen Nachweis, was schon da ist.
