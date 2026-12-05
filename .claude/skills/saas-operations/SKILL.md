---
name: saas-operations
description: Prüfliste für jede Änderung an Betrieb und Auslieferung des Servers für mehrere Organisationen von SignalDesk (multi_server.py, tenancy.py, hosting.py, kontingent.py, betreiber.py, backup_restore.py, deploy/, tools/build_release.py, tools/make_sbom.py, tools/load_test.py). Verwenden bei „Deployment ändern“, „Release bauen“, „Sicherung/Wiederherstellung ändern“, „neue Betreiber-Einstellung“, „Kontingent anpassen“, „Mandantentrennung prüfen“, „Lasttest“.
---

# Server für mehrere Organisationen sicher betreiben

Zweck: Eine Änderung am Betrieb lässt Mandanten getrennt, Sicherungen wiederherstellbar, das Paket frei von Geheimnissen und die
Bestandteilliste aktuell. Durchgesetzt wird das im Programm und in den Tests unten; dieser Skill prüft, ob eine Änderung diese
Wege benutzt und die passenden Tests mitlaufen. Er ist keine Sicherheitsgrenze.

## Eingaben
- Der Diff (Server, Verzeichnis, Betreiber-Befehle, Sicherung, Dateien unter `deploy/`, Release- und SBOM-Werkzeuge).
- Betroffene Betriebsart: Einzelplatz, Team-Betrieb oder Server für mehrere Organisationen.
- Bei Einstellungen: Schlüssel, Vorgabe, erlaubter Bereich.

## Prüfliste

1. **Mandantentrennung (Regel 8):** Jede neue Route, jeder Auftrag, Zähler oder Zwischenspeicher wirkt nur in der Datenbank bzw.
   dem Ordner der eigenen Organisation (`tenancy.use`, `tenancy.org_files`); Schlüssel über `tenancy.db_key`, nie global.
   Tests: `tests/test_gate_isolation.py::TenantGateTests`, `tests/test_sdq014_multi_tenant.py`
   (`test_without_login_only_login_page_and_program_files`, `test_session_of_another_organisation_is_rejected`,
   `test_revoked_membership_ends_access_immediately`).
2. **Kontingente:** Neue schreibende Wege laufen durch `multi_server._dispatch` (`kontingent.check_request`), neue Aufträge durch
   `research.jobs.submit` (`kontingent.check_tasks`). Eine Abweisung ist eine deutsche Meldung mit HTTP 429/507 und hinterlässt
   keine halben Einträge oder Upload-Dateien. Grenzen nur über `betreiber … einstellung kontingent_*`.
   Tests: `tests/test_ap13_kontingente.py`. Bei spürbarer Änderung am Anfrageweg: `python tools/load_test.py` (nur 127.0.0.1)
   vorher und nachher, Ergebnis unter `docs/bench/` mit genannter Umgebung.
3. **Deployment:** `deploy/signaldesk-mandanten.service` (fester Port, kein stilles Ausweichen, SIGTERM sauber),
   `deploy/Caddyfile.beispiel` bzw. `deploy/nginx.beispiel.conf` (TLS am Proxy, Server nur auf 127.0.0.1), `/healthz` ohne
   Anmeldung, `/readyz` prüft Schema aller Organisationen. Jeder neue Betreiber-Befehl steht in `docs/BETRIEB_SERVER.md`.
   Tests: `tests/test_sdq020_deploy.py` (`test_handbook_names_every_operator_command`, `test_no_secrets_in_package`),
   `tests/test_sdq017_operations.py::HealthAndLogTests`, `ServiceTests`.
4. **Sicherung und Wiederherstellung (Regeln 2 und 9):** `betreiber sichern --pruefen`, `sicherung-pruefen`, `zurueckspielen`
   behalten spätere Sperren, festgeschriebene Rechnungen, beenden Sitzungen und stellen wartende Aufträge in Quarantäne;
   eine Wiederherstellung über die Weboberfläche bleibt im Server gesperrt.
   Tests: `tests/test_gate_isolation.py::RestoreGateTests::test_restore_keeps_later_suppressions`,
   `tests/test_sprintS6_release.py::RestoreTests::test_gobd_refuses_losing_final_invoices`,
   `tests/test_sdq017_operations.py::BackupTests` (`test_tampered_file_fails_restore_test`, `test_restore_one_org_from_set`),
   `tests/test_ap12_sicherheit.py::QuarantineTests`, `tests/test_sdq033_pruefbericht.py` (`test_web_restore_blocked_in_server`).
5. **Paket und SBOM (Regel 10):** Neue Programmdatei in `RELEASE_ADDITIONS` (`tools/build_release.py`), `check_safe` ohne Fund,
   nach Versionswechsel `python tools/make_sbom.py`. Neue Abhängigkeit: zuerst Skill `dependency-security`.
   Tests: `tests/test_sprintS6_release.py`, `tests/test_ci_gates.py::CiGateTests::test_audit_job_runs_all_checks`.
6. **Ehrlicher Status (Regel 11):** Messwerte nur aus einem Lauf dieser Sitzung, mit Umgebung; was nicht gemessen ist (Staging,
   TLS-Proxy, echte Last), steht als offen in `docs/plan/open_intelligence.json` und `docs/EINSCHRAENKUNGEN.md`.

## Ausgabe
Je Punkt `eingehalten / verletzt / nicht betroffen` mit Datei und Test. Bei „verletzt“: konkrete Korrektur und der Test, der sie belegt.

## Sicherheitsregeln
- Keine Zugangsdaten, Schlüssel oder echten Personendaten in `deploy/`, Paket, Testdaten oder Messergebnissen.
- Lasttests und Mandantentests nur gegen 127.0.0.1 mit erfundenen Organisationen; nie gegen Produktivdaten oder `~/.akquise-tool/`.
- Kein Abschalten einer Grenze (Kontingent, Größe, Zeit, Quarantäne), um einen Test grün zu bekommen.
- Wiederherstellung nur einer Organisation auf einmal; nie Sperren oder festgeschriebene Rechnungen überschreiben.

## Beispiel
Änderung: „Kontingente je Organisation für Import, Speicher und Aufträge.“
Ergebnis: Punkt 1 eingehalten (Zähler in `app_settings` der eigenen Datenbank, Speicher je `org_files`; Test „Süd schreibt
weiter“), Punkt 2 zunächst verletzt (abgewiesener Bericht hinterließ vorbereitete Berichtszeilen) → Korrektur in
`report.create_reports`, belegt in `test_job_quota_per_organization`; Punkt 3 eingehalten (Befehl `kontingent` im
Betriebshandbuch), Punkt 5 eingehalten (`sales_tool/kontingent.py` in `RELEASE_ADDITIONS`, SBOM neu erzeugt).
