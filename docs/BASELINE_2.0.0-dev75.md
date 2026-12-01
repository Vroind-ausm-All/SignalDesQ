# Baseline 2.0.0-dev75

> Erzeugt mit `python tools/baseline.py` am 2026-12-01. Commit `c20e419bcd83`, Linux x86_64.

Was hier steht, ist in diesem Lauf ausgeführt worden. CI-Ergebnis nur, wenn mit `--ci` angegeben.

## Testläufe

| Suite | gefunden | gelaufen | übersprungen | Ergebnis | Dauer |
|---|---|---|---|---|---|
| Unit (`tests/`, Python 3.13.18) | 1223 | 1223 | 18 | bestanden | 477.5 s |
| Unit (`tests/`, Python 3.11.18) | 1223 | 1223 | 6 | bestanden | 553.3 s |
| Browser (`tests/e2e/`, Python 3.13.18) | 67 | 67 | 0 | bestanden | 290.8 s |

## Übersprungene Tests mit Grund

- Unit (`tests/`, Python 3.13.18): `test_foreign_key_is_refused (test_dev68_schluessel.SignedBackupTests.test_foreign_key_is_refused)` – cryptography nicht installiert – Signatur nur in der Variante „team“
- Unit (`tests/`, Python 3.13.18): `test_key_material_not_in_the_set (test_dev68_schluessel.SignedBackupTests.test_key_material_not_in_the_set)` – cryptography nicht installiert – Signatur nur in der Variante „team“
- Unit (`tests/`, Python 3.13.18): `test_manifest_rewritten_with_matching_checksums_is_refused (test_dev68_schluessel.SignedBackupTests.test_manifest_rewritten_with_matching_checksums_is_refused)` – cryptography nicht installiert – Signatur nur in der Variante „team“
- Unit (`tests/`, Python 3.13.18): `test_removed_signature_needs_explicit_switch (test_dev68_schluessel.SignedBackupTests.test_removed_signature_needs_explicit_switch)` – cryptography nicht installiert – Signatur nur in der Variante „team“
- Unit (`tests/`, Python 3.13.18): `test_replacement_system_needs_the_public_key (test_dev68_schluessel.SignedBackupTests.test_replacement_system_needs_the_public_key)` – cryptography nicht installiert – Signatur nur in der Variante „team“
- Unit (`tests/`, Python 3.13.18): `test_set_is_signed_and_verifies (test_dev68_schluessel.SignedBackupTests.test_set_is_signed_and_verifies)` – cryptography nicht installiert – Signatur nur in der Variante „team“
- Unit (`tests/`, Python 3.13.18): `test_roundtrip_and_wrong_password (test_phase6_quality.EncryptedBackupTests.test_roundtrip_and_wrong_password)` – cryptography nicht installiert – verschlüsselte Sicherung übersprungen
- Unit (`tests/`, Python 3.13.18): `test_baseline_report_exists_when_r01_done (test_plan_structure.GeneratedDocsTests.test_baseline_report_exists_when_r01_done)` – läuft innerhalb von tools/baseline.py – der Bericht entsteht erst am Ende dieses Laufs
- Unit (`tests/`, Python 3.13.18): `test_real_model_proposes_with_evidence (test_r2_nlp.RealModelTests.test_real_model_proposes_with_evidence)` – NLP-Profil optional (requirements-lock-nlp.txt, requirements-nlp-model.txt)
- Unit (`tests/`, Python 3.13.18): `test_windows_dpapi_roundtrip (test_sdq004_credentials.CredentialStoreTests.test_windows_dpapi_roundtrip)` – nur unter Windows (CI)
- Unit (`tests/`, Python 3.13.18): `test_encrypted_set (test_sdq017_operations.BackupTests.test_encrypted_set)` – Paket cryptography fehlt
- Unit (`tests/`, Python 3.13.18): `test_roundtrip (test_sdq021_security.EncryptedExportTests.test_roundtrip)` – Paket cryptography fehlt (requirements-team.txt)
- Unit (`tests/`, Python 3.13.18): `test_rules (test_sdq021_security.EncryptedExportTests.test_rules)` – Paket cryptography fehlt (requirements-team.txt)
- Unit (`tests/`, Python 3.13.18): `test_cli_xlsx (test_sdq029_betrieb_more.ReferenceTableTests.test_cli_xlsx)` – openpyxl nicht installiert – xlsx-Weg übersprungen (CSV ist getestet)
- Unit (`tests/`, Python 3.13.18): `test_encrypted_set_via_cli (test_sdq029_betrieb_more.RestoreInstallationTests.test_encrypted_set_via_cli)` – cryptography nicht installiert – verschlüsselter Satz übersprungen
- Unit (`tests/`, Python 3.13.18): `test_scrapling (test_sprintS1_fetch.ParseTests.test_scrapling)` – Scrapling optional (requirements-research.txt)
- Unit (`tests/`, Python 3.13.18): `test_trafilatura_optional (test_sprintS2_extraction.ContentTests.test_trafilatura_optional)` – Trafilatura optional
- Unit (`tests/`, Python 3.13.18): `test_encrypted_backup_roundtrip (test_sprintS6_release.RestoreTests.test_encrypted_backup_roundtrip)` – cryptography nicht installiert (Variante „team“)
- Unit (`tests/`, Python 3.11.18): `test_rendered_capture_contains_screenshots_and_measurements (test_phase2_scoring.RealBrowserTests.test_rendered_capture_contains_screenshots_and_measurements)` – Playwright nicht installiert – Browser-Test übersprungen
- Unit (`tests/`, Python 3.11.18): `test_weak_site_is_flagged_from_real_rendering (test_phase2_scoring.RealBrowserTests.test_weak_site_is_flagged_from_real_rendering)` – Playwright nicht installiert – Browser-Test übersprungen
- Unit (`tests/`, Python 3.11.18): `test_baseline_report_exists_when_r01_done (test_plan_structure.GeneratedDocsTests.test_baseline_report_exists_when_r01_done)` – läuft innerhalb von tools/baseline.py – der Bericht entsteht erst am Ende dieses Laufs
- Unit (`tests/`, Python 3.11.18): `test_real_model_proposes_with_evidence (test_r2_nlp.RealModelTests.test_real_model_proposes_with_evidence)` – NLP-Profil optional (requirements-lock-nlp.txt, requirements-nlp-model.txt)
- Unit (`tests/`, Python 3.11.18): `test_windows_dpapi_roundtrip (test_sdq004_credentials.CredentialStoreTests.test_windows_dpapi_roundtrip)` – nur unter Windows (CI)
- Unit (`tests/`, Python 3.11.18): `test_cli_xlsx (test_sdq029_betrieb_more.ReferenceTableTests.test_cli_xlsx)` – openpyxl nicht installiert – xlsx-Weg übersprungen (CSV ist getestet)

## Beobachtungen aus früheren Läufen

- AP02: test_ui_akte_browser.test_company_file_page vor der Korrektur 1 von 30 und 3 von 25 Wiederholungen rot, nach der Korrektur (nav.js) 30 von 30 grün (lokal, Linux, Chromium 1243).
- AP02: test_sdq021_two_factor_browser.test_optional_suggestion_later_and_setup im ersten Baseline-Lauf und in 1 von 20 Wiederholungen rot (net::ERR_ABORTED: 401-Umleitung einer noch laufenden Anfrage nach dem Löschen der Cookies); Test verlässt die App jetzt vor dem Abmelden, danach 40 von 40 grün.
- Unit-Suite unter Python 3.11 mit den Varianten research und team (Lockdateien dev75); unter 3.13 und im Browser-Lauf mit der Variante browser (Playwright 1.64.1, Chromium über SIGNALDESK_CHROMIUM_PATH bzw. PLAYWRIGHT_CHROMIUM_EXECUTABLE).

## CI

nicht angegeben (in diesem Lauf nicht gelesen).

## Planstand (R0–R7)

| Phase | offen | teilweise | erledigt | blockiert |
|---|---|---|---|---|
| R0 | 0 | 0 | 8 | 0 |
| R1 | 0 | 1 | 5 | 1 |
| R2 | 0 | 3 | 3 | 0 |
| R3 | 0 | 1 | 4 | 0 |
| R4 | 0 | 0 | 6 | 1 |
| R5 | 1 | 1 | 1 | 3 |
| R6 | 2 | 8 | 0 | 2 |
| R7 | 1 | 1 | 0 | 3 |

## Nicht Teil dieser Baseline

- macOS; echte Websites (alle Tests nutzen Attrappen); Lastmessung; Trefferquote an echten Firmen.
