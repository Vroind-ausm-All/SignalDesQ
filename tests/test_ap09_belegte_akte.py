"""AP09 (2.0.0-dev78): Belegte Firmenakte – Prüfsiegel, Quelle je Feld, Frische beim Öffnen.

Jeder Test hier ist ohne die zugehörige Regel rot:
- Siegel nur bei vollständigem Beleg (bestätigt, Quelle, Auszug mit Wert, Wert = Firmenprofil); Kandidaten zählen nie.
- Je Feld Quelle, Datum, Fundstelle und Prüfsumme des Originals (Abrufbytes bzw. Dateibytes); sonst „ohne Beleg“.
- Neuprüfung beim Öffnen nur über der Schwelle, über die Warteschlange; Sperre, robots.txt, Budget, Offline-Modus und
  Mandantengrenze gelten; Ergebnisse sind Hinweise, nie Änderungen an Stammdaten oder Personen.
Alle Firmen, Personen, Domains und LEIs sind erfunden; Netzwerk nur über das simulierte Netz (tests/webfixtures.py).
"""
import datetime as dt
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_r3_documents import make_pdf  # noqa: E402
from test_r3_register_group import AUSZUG, lei  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402
from webfixtures import WEB, FixtureServer, simulated_network  # noqa: E402

from sales_tool import akte_belege as ab  # noqa: E402
from sales_tool import imprint, imprint_batch, netpolicy, register_docs, tenancy  # noqa: E402
from sales_tool.company_data import add_fact, add_suppression, set_fact_status  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import budget, jobs  # noqa: E402
from sales_tool.research import policy as pol  # noqa: E402
from sales_tool.research import settings as rsettings  # noqa: E402
from sales_tool.server import prepare_database  # noqa: E402
from sales_tool.workday import lead_file  # noqa: E402

SITE = 'http://mueller-metall.example'  # das simulierte Netz spricht nur HTTP
IMPRINT = SITE + '/impressum'


def no_network(*a, **k):
    raise AssertionError('Für diese Firma darf nichts abgerufen werden.')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'ap09.sqlite3'
        prepare_database(self.db)
        self.conn = connect(self.db)

    def tearDown(self):
        jobs.stop_all_workers()
        self.conn.close()
        cleanup_tmp(self.tmp)

    def lead(self, company='Müller Metallbau GmbH', website=SITE, **extra):
        data = {'company': company, 'website': website, **extra}
        lid = self.conn.execute(f"INSERT INTO leads({','.join(data)}) VALUES ({','.join('?' * len(data))})", tuple(data.values())).lastrowid
        self.conn.commit()
        return lid

    def row(self, lid):
        return self.conn.execute('SELECT * FROM leads WHERE id=?', (lid,)).fetchone()

    def fact(self, lid, field, value, excerpt, url=IMPRINT, status='bestaetigt', stype='impressum_html'):
        fid = add_fact(self.conn, lid, field, value, stype, url, excerpt, 'regel:impressum-v1', 'hoch', status)
        self.conn.commit()
        return fid


class SealTests(Base):
    def test_identity_register_needs_both_parts_confirmed_with_excerpt(self):
        lid = self.lead(register_court='Amtsgericht Stuttgart', register_number='HRB 700001')
        s = ab.seals(self.conn, self.row(lid))['identity']
        self.assertFalse(s['sealed'], 'Werte im Profil ohne Feldbeleg sind kein Beleg')
        self.assertTrue(any('Register' in m for m in s['missing']))
        self.fact(lid, 'register_number', 'HRB 700001', 'Registernummer: HRB 700001')
        court = self.fact(lid, 'register_court', 'Amtsgericht Stuttgart', 'Registergericht: Amtsgericht Stuttgart', status='ungeprueft')
        s = ab.seals(self.conn, self.row(lid))['identity']
        self.assertFalse(s['sealed'], 'ungeprüftes Registergericht reicht nicht')
        self.assertIn('Registergericht', ' '.join(s['missing']))
        set_fact_status(self.conn, court, 'bestaetigt')
        s = ab.seals(self.conn, self.row(lid))['identity']
        self.assertTrue(s['sealed'])
        self.assertEqual(s['basis'][0]['kind'], 'register')
        self.assertEqual(s['missing'], [])

    def test_excerpt_without_value_or_other_value_is_no_evidence(self):
        lid = self.lead(register_court='Amtsgericht Stuttgart', register_number='HRB 700001')
        self.fact(lid, 'register_court', 'Amtsgericht Stuttgart', 'Registergericht: Amtsgericht Stuttgart')
        self.fact(lid, 'register_number', 'HRB 700001', 'Handelsregister siehe Startseite')  # Auszug ohne den Wert
        self.assertFalse(ab.seals(self.conn, self.row(lid))['identity']['sealed'])
        lid2 = self.lead('Zweite Beispiel GmbH', 'https://zweite.example', register_court='Amtsgericht Stuttgart', register_number='HRB 700002')
        self.fact(lid2, 'register_court', 'Amtsgericht Stuttgart', 'Registergericht: Amtsgericht Stuttgart')
        self.fact(lid2, 'register_number', 'HRB 700009', 'Registernummer: HRB 700009')  # belegt ist ein anderer Wert als im Profil
        fields = {f['field']: f for f in ab.field_evidence(self.conn, self.row(lid2))}
        self.assertEqual(fields['register_number']['state'], 'ohne_beleg')
        self.assertIsNone(fields['register_number']['evidence'])
        self.assertFalse(ab.seals(self.conn, self.row(lid2))['identity']['sealed'])

    def test_lei_needs_valid_check_digits_and_confirmation(self):
        good, bad = lei('FIKTIVSIEGEL'), 'FIKTIVSIEGEL00000099'
        lid = self.lead('LEI Beispiel AG', '')
        self.fact(lid, 'lei', bad, f'{bad} · LEI Beispiel AG · Musterstadt', url=f'https://search.gleif.org/#/record/{bad}', stype='gleif_katalog')
        self.assertFalse(ab.seals(self.conn, self.row(lid))['identity']['sealed'], 'Prüfziffer falsch')
        lid2 = self.lead('LEI Zwei AG', '')
        self.fact(lid2, 'lei', good, f'{good} · LEI Zwei AG · Musterstadt', url=f'https://search.gleif.org/#/record/{good}', stype='gleif_katalog',
                  status='ungeprueft')
        self.assertFalse(ab.seals(self.conn, self.row(lid2))['identity']['sealed'], 'ungeprüfte LEI')
        self.conn.execute("UPDATE company_facts SET status='bestaetigt' WHERE lead_id=?", (lid2,))
        s = ab.seals(self.conn, self.row(lid2))['identity']
        self.assertTrue(s['sealed'])
        self.assertEqual(s['basis'][0]['kind'], 'lei')

    def test_domain_only_when_imprint_of_that_domain_names_the_firm(self):
        lid = self.lead(legal_name='Müller Metallbau GmbH')
        self.fact(lid, 'legal_name', 'Müller Metallbau GmbH', 'Müller Metallbau GmbH', url='https://fremd.example/impressum')
        self.assertFalse(ab.seals(self.conn, self.row(lid))['identity']['sealed'], 'Impressum einer anderen Domain')
        self.fact(lid, 'legal_name', 'Müller Metallbau GmbH', 'Müller Metallbau GmbH', url=IMPRINT)
        s = ab.seals(self.conn, self.row(lid))['identity']
        self.assertTrue(s['sealed'])
        self.assertEqual(s['basis'][0]['kind'], 'domain')

    def test_contacts_seal_ignores_candidates_and_contacts_without_source(self):
        lid = self.lead()
        run = self.conn.execute('INSERT INTO contact_research_runs(lead_id) VALUES (?)', (lid,)).lastrowid
        self.conn.execute("""INSERT INTO contact_candidates(run_id, lead_id, full_name, job_title, source_url, evidence, status)
                             VALUES (?,?,?,?,?,?,'kandidat')""", (run, lid, 'Erika Beispiel', 'Geschäftsführerin', IMPRINT,
                                                                  'Vertreten durch die Geschäftsführerin: Erika Beispiel'))
        self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name, job_title) VALUES (?,?,?)", (lid, 'Max Mustermann', 'Einkauf'))
        self.conn.commit()
        s = ab.seals(self.conn, self.row(lid))['contacts']
        self.assertFalse(s['sealed'], 'Kandidat und Kontakt ohne Fundstelle zählen nicht')
        self.assertIn('1 Kontakt(e) im CRM ohne Fundstelle', s['missing'])
        self.assertTrue(any('Kandidat' in m for m in s['missing']))
        self.conn.execute("""INSERT INTO decision_contacts(lead_id, full_name, job_title, source_url, source_excerpt, verification_status)
                             VALUES (?,?,?,?,?,'quelle_geprueft')""", (lid, 'Erika Beispiel', 'Geschäftsführung (laut Impressum)', IMPRINT,
                                                                       'Vertreten durch die Geschäftsführerin: Erika Beispiel'))
        self.conn.commit()
        s = ab.seals(self.conn, self.row(lid))['contacts']
        self.assertTrue(s['sealed'])
        self.assertEqual([p['name'] for p in s['basis']], ['Erika Beispiel'])
        self.assertEqual(self.row(lid)['permission'], 'unbekannt', 'belegt ist nicht erlaubt')
        f = lead_file(self.conn, lid)
        self.assertTrue(f['proof']['seals']['contacts']['sealed'])
        self.assertIn('nicht erlaubt', f['proof']['seals']['notice'])


class FieldEvidenceTests(Base):
    def test_imprint_fields_carry_source_date_excerpt_and_hash_of_original(self):
        server = FixtureServer().__enter__()
        try:
            with simulated_network(server), mock.patch.object(imprint, 'SLEEP', lambda s: None):
                pol.ROBOTS.clear()
                run = imprint_batch.create_run(self.conn, {'domains': 'mueller-metall.example'}, self.db, start=False)
                imprint_batch._process(self.db, run['items'][0]['id'], False)
        finally:
            server.__exit__()
        res = imprint_batch.review_item(self.conn, run['items'][0]['id'], {'decision': 'neu', 'include_representatives': False})
        lead = self.row(res['lead_id'])
        fields = {f['field']: f for f in ab.field_evidence(self.conn, lead)}
        raw = (WEB / 'mueller-metall.example__impressum.html').read_bytes()
        ev = fields['register_number']['evidence']
        self.assertEqual(fields['register_number']['state'], 'belegt')
        self.assertTrue(ev['url'].endswith('://mueller-metall.example/impressum'), ev['url'])
        self.assertIn('HRB 700001', ev['excerpt'])
        self.assertTrue(ev['checked_at'] and ev['found_at'])
        self.assertEqual(ev['sha256'], 'sha256:' + hashlib.sha256(raw).hexdigest(), 'Prüfsumme der abgerufenen Originalbytes')
        self.assertEqual(ev['hash_of'], 'Abrufbytes der Seite')
        self.assertEqual(fields['website']['state'], 'belegt', 'Impressum dieser Domain nennt die Firma')
        self.assertTrue(ab.seals(self.conn, lead)['identity']['sealed'])
        self.conn.execute("UPDATE leads SET contact_role='Einkauf', location='Stuttgart', employees=12 WHERE id=?", (lead['id'],))
        self.conn.execute("UPDATE leads SET business_phone='+49 711 9999999' WHERE id=?", (lead['id'],))  # von Hand geändert
        fields = {f['field']: f for f in ab.field_evidence(self.conn, self.row(lead['id']))}
        self.assertEqual(fields['business_phone']['state'], 'ohne_beleg', 'Handeintrag ohne Beleg wird nicht als belegt gezeigt')
        # U7 (2.0.0-dev103): „ohne Beleg“ bleibt sichtbar; statt Konfidenz die Zahl der Quellen für denselben Wert
        self.assertEqual(fields['business_phone']['value'], '+49 711 9999999')
        self.assertEqual((fields['business_phone']['sources'], fields['register_number']['sources']), (0, 1))
        self.assertNotIn('confidence', fields['register_number'])

    def test_register_document_gives_page_and_file_hash(self):
        lid = self.lead('Fiktiv Kind GmbH', 'https://kind.example')
        pdf = make_pdf(AUSZUG)
        register_docs.add_document(self.conn, lid, pdf, 'auszug.pdf')
        for r in self.conn.execute("SELECT id FROM company_facts WHERE lead_id=? AND field IN ('register_court','register_number')", (lid,)).fetchall():
            set_fact_status(self.conn, r['id'], 'bestaetigt')
        court, number = self.conn.execute("SELECT value FROM company_facts WHERE lead_id=? AND field IN ('register_court','register_number') ORDER BY field",
                                          (lid,)).fetchall()
        self.conn.execute('UPDATE leads SET register_court=?, register_number=? WHERE id=?', (court[0], number[0], lid))
        self.conn.commit()
        fields = {f['field']: f for f in ab.field_evidence(self.conn, self.row(lid))}
        ev = fields['register_number']['evidence']
        self.assertEqual(ev['document'], 'auszug.pdf')
        self.assertIn('Seite', ev['where'])
        self.assertEqual(ev['sha256'], 'sha256:' + hashlib.sha256(pdf).hexdigest())
        self.assertEqual(ev['hash_of'], 'Dateibytes des Dokuments')


class FreshBase(Base):
    def setUp(self):
        super().setUp()
        pol.ROBOTS.clear()
        budget.reset_usage()
        rsettings.reset()
        self.server = FixtureServer().__enter__()
        self.netctx = simulated_network(self.server)
        self.net = self.netctx.__enter__()
        self.sleep = mock.patch.object(imprint, 'SLEEP', lambda s: None)
        self.sleep.start()
        ab.ENABLED = True
        self.old = (dt.date.today() - dt.timedelta(days=ab.FRESH_DAYS + 10)).isoformat() + ' 08:00:00'

    def tearDown(self):
        ab.ENABLED = False
        self.sleep.stop()
        self.netctx.__exit__(None, None, None)
        self.server.__exit__()
        pol.ROBOTS.clear()
        budget.reset_usage()
        rsettings.reset()
        super().tearDown()

    def open_akte(self, lid):
        return ab.check_on_open(self.conn, self.db, lid, start=False)

    def tasks(self):
        return self.conn.execute('SELECT * FROM research_tasks WHERE kind=?', (ab.KIND,)).fetchall()


class FreshnessTests(FreshBase):
    def test_check_dates_follow_the_local_calendar(self):
        from sales_tool.quality import local_check_time
        zone = dt.timezone(dt.timedelta(hours=1))
        target = dt.date(2026, 12, 12)
        for value in ('2026-12-11 23:30:00', '2026-12-11T23:30:00Z', '2026-12-12T00:30:00+01:00', '2026-12-12'):
            with self.subTest(value=value):
                self.assertEqual(local_check_time(value, zone).date(), target)
        self.assertIsNone(local_check_time('unbekannt', zone))

    def test_only_stale_data_is_queued_once_and_never_when_disabled(self):
        fresh = self.lead(imprint_checked_at=dt.date.today().isoformat() + ' 08:00:00')
        r = self.open_akte(fresh)
        self.assertEqual((r['state'], r['queued']), ('aktuell', False))
        stale = self.lead('Zweite Beispiel GmbH', 'https://zweite.example', imprint_checked_at=self.old)
        ab.ENABLED = False
        self.assertFalse(self.open_akte(stale)['queued'], 'ausgeschaltet (Tests, Werkzeuge): kein Abruf')
        ab.ENABLED = True
        r = self.open_akte(stale)
        self.assertTrue(r['queued'])
        self.assertEqual(r['state'], 'laeuft')
        self.assertEqual(r['age_days'], ab.FRESH_DAYS + 10, 'Datenalter sichtbar')
        self.assertFalse(self.open_akte(stale)['queued'], 'zweites Öffnen reiht nicht erneut ein')
        self.assertEqual(len(self.tasks()), 1)
        job = self.conn.execute('SELECT params_json, priority FROM research_jobs WHERE kind=?', (ab.KIND,)).fetchone()
        self.assertIn('"quick"', job['params_json'], 'kleinstes Budget je Schritt')
        self.assertEqual(self.server.hits(), [], 'Einreihen blockiert nicht und ruft nichts ab')

    def test_rename_and_management_change_are_hints_only(self):
        lid = self.lead(legal_name='Müller Stahlbau GmbH', register_number='HRB 700001', imprint_checked_at=self.old)
        self.fact(lid, 'representative', 'Max Mustermann (Geschäftsführung)', 'Geschäftsführer: Max Mustermann')
        before_facts = self.conn.execute('SELECT COUNT(*) FROM company_facts').fetchone()[0]
        self.open_akte(lid)
        jobs.run_until_idle(self.db)
        task = self.tasks()[0]
        self.assertEqual(task['status'], 'done', task['last_error'])
        hints = {h['field']: h for h in ab.freshness(self.conn, self.row(lid))['hints']}
        self.assertEqual(hints['legal_name']['new_value'], 'Müller Metallbau GmbH')
        self.assertIn('Umfirmierung', hints['legal_name']['label'])
        self.assertIn('Erika Beispiel', hints['representative']['new_value'])
        self.assertIn('Wechsel der Vertretung', hints['representative']['label'])
        lead = self.row(lid)
        self.assertEqual(lead['legal_name'], 'Müller Stahlbau GmbH', 'Stammdaten bleiben unverändert')
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM company_facts').fetchone()[0], before_facts, 'keine neuen Feldbelege')
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0, 'keine Person angelegt')
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM contact_candidates').fetchone()[0], 0, 'kein Kandidat angelegt')
        fresh = ab.freshness(self.conn, lead)
        self.assertEqual(fresh['state'], 'aktuell')
        self.assertEqual(fresh['age_days'], 0)
        self.assertIn('register_number', fresh['last']['unchanged'])
        self.assertTrue(fresh['last']['sha256'].startswith('sha256:'))

    def test_dead_website_is_a_hint(self):
        lid = self.lead('Verschwunden Beispiel GmbH', 'http://verschwunden.example', imprint_checked_at=self.old)
        self.open_akte(lid)
        jobs.run_until_idle(self.db)
        hints = ab.freshness(self.conn, self.row(lid))['hints']
        self.assertEqual([h['field'] for h in hints], ['erreichbarkeit'])
        self.assertIn('HTTP 404', hints[0]['new_value'])
        self.assertEqual(self.row(lid)['website'], 'http://verschwunden.example', 'Website bleibt eingetragen')

    def test_suppression_blocks_queueing_and_waiting_task(self):
        locked = self.lead('Gesperrt Beispiel GmbH', 'https://gesperrt-beispiel.example', imprint_checked_at=self.old, permission='nicht_kontaktieren')
        self.assertEqual(self.open_akte(locked)['state'], 'gesperrt')
        self.assertEqual(self.tasks(), [])
        late = self.lead('Spät Gesperrt GmbH', 'http://spaet-gesperrt.example', imprint_checked_at=self.old)
        self.assertTrue(self.open_akte(late)['queued'])
        self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (late,))  # Widerspruch, während der Auftrag wartet
        self.conn.commit()
        with mock.patch.object(imprint, 'FETCH', no_network):
            jobs.run_until_idle(self.db)
        task = self.tasks()[0]
        self.assertEqual(task['status'], 'skipped')
        self.assertIn('Firma ist', task['last_error'])
        lid = self.lead(imprint_checked_at=self.old)
        self.assertTrue(self.open_akte(lid)['queued'])
        add_suppression(self.conn, 'domain', SITE, 'Widerspruch (Test)')
        self.conn.commit()
        with mock.patch.object(imprint, 'FETCH', no_network):
            jobs.run_until_idle(self.db)
        task = self.tasks()[1]
        self.assertEqual(task['status'], 'skipped')
        self.assertIn('Sperrliste', task['last_error'])
        self.assertEqual(self.server.hits('mueller-metall.example'), [])

    def test_robots_txt_is_respected_and_no_finding(self):
        lid = self.lead('Geschlossen Beispiel GmbH', 'http://geschlossen.example', legal_name='Andere Firma GmbH', imprint_checked_at=self.old)
        self.open_akte(lid)
        jobs.run_until_idle(self.db)
        task = self.tasks()[0]
        self.assertEqual(task['status'], 'skipped')
        self.assertIn('robots.txt', task['last_error'])
        self.assertEqual([h[1] for h in self.server.hits('geschlossen.example')], ['/robots.txt'], 'nur robots.txt gelesen')
        fresh = ab.freshness(self.conn, self.row(lid))
        self.assertEqual(fresh['hints'], [], 'kein Abruf ist kein Befund')
        self.assertEqual(fresh['state'], 'fehler')
        self.assertFalse(self.open_akte(lid)['queued'], 'gescheitert: frühestens morgen erneut')

    def test_daily_budget_and_offline_mode_stop_the_recheck(self):
        rsettings.save(self.conn, {'daily_pages': 200})
        lid = self.lead(imprint_checked_at=self.old)
        self.assertTrue(self.open_akte(lid)['queued'])
        key = tenancy.db_key(self.db)
        with budget._USAGE_LOCK:
            budget._entry(key)['pages'] = 200  # heute schon 200 Seiten abgerufen
        jobs.run_until_idle(self.db)
        self.assertEqual(self.tasks()[0]['status'], 'queued', 'wartet bis morgen')
        self.assertEqual(self.tasks()[0]['started_at'], '', 'gar nicht erst gestartet')
        self.assertEqual(self.server.hits('mueller-metall.example'), [])
        other = self.lead('Zweite Beispiel GmbH', 'https://zweite.example', imprint_checked_at=self.old)
        r = self.open_akte(other)
        self.assertEqual((r['state'], r['queued']), ('budget', False))
        budget.reset_usage()
        netpolicy.STATE['forced'] = True
        try:
            r = self.open_akte(other)
            self.assertEqual((r['state'], r['queued']), ('offline', False))
            jobs.run_until_idle(self.db)
            self.assertEqual(self.tasks()[0]['status'], 'queued', 'Offline-Modus: Auftrag wartet')
        finally:
            netpolicy.STATE['forced'] = False
        self.assertEqual(self.server.hits('mueller-metall.example'), [])

    def test_task_of_one_organization_never_runs_in_the_other(self):
        other_db = Path(self.tmp.name) / 'andere.sqlite3'
        prepare_database(other_db)
        lid = self.lead(imprint_checked_at=self.old)
        self.assertTrue(self.open_akte(lid)['queued'])
        jobs.run_until_idle(other_db)
        self.assertEqual(self.tasks()[0]['status'], 'queued')
        self.assertEqual(self.server.hits(), [])
        with connect(other_db) as oc:
            self.assertEqual(oc.execute('SELECT COUNT(*) FROM research_tasks').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
