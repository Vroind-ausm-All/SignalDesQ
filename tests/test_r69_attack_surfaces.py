"""R6.9 (2.0.0-dev101): Negativtests für die übrigen Angriffsflächen der Intelligence Engine.

1. HTML-/Markdown-XSS: Fremdtext (Website, OSM, GLEIF, Import) erscheint in Dossier, Kurzbericht, Angebot, Abnahmeprotokoll
   und Recherche-Export ohne rohes HTML, ohne Link- oder Bild-Syntax und ohne ``javascript:``-Ziel.
2. Falsche Personen-Zusammenführung: gleichnamige Personen werden nach einer Firmenzusammenführung nicht still zu einer.
3. Datenabfluss über Modelle: im Server für mehrere Organisationen kein Sprachmodell; lokal gehen nur Website-Auszüge hinaus.
4. Mandantenübergreifende Caches: die Seiten-Zwischenablage hat keinen gemeinsamen Bereich.

Alle Firmen und Personen sind erfunden; keine Netzabfragen (Attrappen).
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
from s5_helpers import confirm_need, release_offer  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import ai_lab, ai_provider, hosting, mdsafe, org_graph, tenancy  # noqa: E402
from sales_tool import customer_report as cr  # noqa: E402
from sales_tool import handover as ho  # noqa: E402
from sales_tool import offer_flow as of  # noqa: E402
from sales_tool.duplicates import merge_leads  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import pagecache  # noqa: E402
from sales_tool.research.evidence import text_ref  # noqa: E402
from sales_tool.research.fetchers.base import FetchResult  # noqa: E402
from sales_tool.research_center import dossier  # noqa: E402
from sales_tool.sales_workspace import customer_markdown, make_proposal  # noqa: E402
from sales_tool.server import prepare_database  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVIL = '<img src=x onerror=alert(1)> [klick](javascript:alert(1)) ![b](https://evil.example/p.png)\n[x]: javascript:alert(2)'
EVIL_URL = 'javascript:alert(1)'


def assert_markdown_safe(test, md):
    test.assertNotRegex(md, r'<\s*(img|script|svg|iframe|a)\b', 'rohes HTML im Markdown')
    test.assertNotRegex(md, r'(?<!\\)\]\(\s*javascript:', 'Markdown-Link mit javascript:-Ziel')
    test.assertNotRegex(md, r'(?<!\\)!\[[^\]]*(?<!\\)\]\(', 'Markdown-Bild aus Fremdtext')
    test.assertNotRegex(md, r'(?m)^\s*\[[^\]\n]*\]:\s*\S', 'Link-Referenzdefinition am Zeilenanfang')
    test.assertNotRegex(md, r'(?<![\\\w])\[[^\]\n]*(?<!\\)\]\((?!https?://)', 'Link ohne http(s)-Ziel')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / 'a.sqlite3')
        prepare_database(self.db)
        self.conn = connect(self.db)

    def tearDown(self):
        self.conn.close()
        hosting.unregister_all()
        pagecache.clear()
        cleanup_tmp(self.tmp)


class MarkdownXssTests(Base):
    def test_mdsafe_text_and_url(self):
        out = mdsafe.text(EVIL)
        self.assertNotIn('\n', out, 'kein Zeilenumbruch: Fremdtext kann keine eigene Markdown-Zeile beginnen')
        self.assertNotIn('<img', out)
        self.assertNotIn('](', out.replace('\\](', ''))
        for bad in ('javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'java\nscript:alert(1)', 'data:text/html,<b>', 'vbscript:x', '//evil.example/x', 'https://', ''):
            self.assertEqual(mdsafe.url(bad), '', bad)
        self.assertEqual(mdsafe.url('https://fiktiv.example/a(b)<c>[d]'), 'https://fiktiv.example/a%28b%29%3Cc%3E%5Bd%5D')
        self.assertEqual(mdsafe.url(' https://fiktiv.example/x '), 'https://fiktiv.example/x')

    def test_dossier_escapes_foreign_text(self):
        c = self.conn
        lid = c.execute('INSERT INTO leads(company, website, contact_route) VALUES (?,?,?)',
                        (EVIL, 'https://fiktiv-xss.example', EVIL)).lastrowid
        c.execute("INSERT INTO decision_contacts(lead_id, full_name, job_title, decision_role, source_url) VALUES (?,?,?,?,?)",
                  (lid, '[Max](javascript:alert(3))', '<script>x</script>', 'unbekannt', EVIL_URL))
        c.commit()
        md = dossier(c, lid)['markdown']
        assert_markdown_safe(self, md)
        self.assertIn('&lt;img', md, 'Inhalt bleibt lesbar, nur unschädlich')
        self.assertIn('(Quelle: –)', md, 'javascript:-Quelle wird nicht als Link ausgegeben')

    def test_customer_report_escapes_website_quotes(self):
        c = self.conn
        lid = c.execute("INSERT INTO leads(company, website) VALUES (?, 'https://bericht-xss.example')", (EVIL,)).lastrowid
        run = c.execute("INSERT INTO analysis_runs(lead_id, status) VALUES (?, 'done')", (lid,)).lastrowid
        fid = c.execute("""INSERT INTO findings(run_id, lead_id, category, observation, hypothesis, evidence, source_url, offer, question,
                           review_status, reviewed_at) VALUES (?, ?, 'Kontakt', ?, 'intern', 'Beleg', ?, 'conversion', ?, 'freigegeben', '2026-11-11')""",
                        (run, lid, EVIL, EVIL_URL, EVIL)).lastrowid
        c.commit()
        md = cr.build(c, lid, {'items': [f'r{fid}'], 'intro': EVIL, 'title': EVIL})['markdown']
        assert_markdown_safe(self, md)
        self.assertNotIn('Fundstelle', md, 'javascript:-Fundstelle entfällt statt als Link zu erscheinen')

    def test_offer_and_protocol_escape_company_and_labels(self):
        c = self.conn
        lid = c.execute("INSERT INTO leads(company, stage) VALUES ('Abnahme Fiktiv GmbH', 'termin')").lastrowid
        c.commit()
        confirm_need(c, lid)
        p = make_proposal(c, {'lead_id': lid, 'tax_mode': 'regel_19', 'project_label': EVIL, 'positions': [{'service': 'webdesign', 'size': 'M'}]})
        c.execute('UPDATE leads SET company=? WHERE id=?', (EVIL, lid))
        c.commit()
        assert_markdown_safe(self, customer_markdown(p['customer']))
        forged = dict(p['customer'], customer_company=EVIL, goal=EVIL, included=[EVIL], excluded=[EVIL], tax_note=EVIL,
                      payment_plan=EVIL, change_requests=EVIL, guarantee=EVIL, assumptions=EVIL)
        assert_markdown_safe(self, customer_markdown(forged))
        release_offer(c, p['id'])
        of.set_status(c, p['id'], {'status': 'gesendet_manuell'})
        of.set_status(c, p['id'], {'status': 'angenommen'})
        ho.state(c, p['id'])
        md = ho.protocol(c, p['id'])['markdown']
        assert_markdown_safe(self, md)
        self.assertIn('&lt;img', md)

    @unittest.skipUnless(shutil.which('node'), 'Node.js fehlt')
    def test_client_export_helpers_match_server(self):
        js = (ROOT / 'sales_tool' / 'public' / 'app.js').read_text(encoding='utf-8')
        helpers = [line for line in js.splitlines() if line.startswith(('const mdText=', 'const mdUrl='))]
        self.assertEqual(len(helpers), 2, 'mdText und mdUrl stehen vor exportResearchBrief')
        self.assertIn('mdText(', js[js.index('function exportResearchBrief'):][:4000])
        samples = [EVIL, 'Müller & Söhne [GmbH]', '', None]
        urls = [EVIL_URL, 'https://fiktiv.example/a(b)<c>[d]', ' https://fiktiv.example/x ', 'data:text/html,x', '//evil.example', '']
        # Nur ASCII ausgeben: Windows liest die Ausgabe von Node sonst in der Codepage des Systems („M�ller“).
        script = '\n'.join(helpers) + (f'\nconsole.log(JSON.stringify([{json.dumps(samples)}.map(mdText), {json.dumps(urls)}.map(mdUrl)])'
                                         ".replace(/[\\u007f-\\uffff]/g, c => '\\\\u' + c.charCodeAt(0).toString(16).padStart(4, '0')))")
        out = json.loads(subprocess.run(['node', '-e', script], capture_output=True, text=True, encoding='utf-8', check=True, timeout=30).stdout)
        self.assertEqual(out[0], [mdsafe.text(s) for s in samples])
        self.assertEqual(out[1], [mdsafe.url(u) for u in urls])

    def test_print_views_escape_html(self):
        import html as h
        from sales_tool import invoice_print, offer_print
        for mod in (offer_print, invoice_print):
            src = Path(mod.__file__).read_text(encoding='utf-8')
            self.assertIn('escape', src, f'{mod.__name__} maskiert Fremdtext')
        self.assertEqual(h.escape(EVIL).count('<'), 0)


def _ev(name, title, url):
    t = f'{name} – {title}'
    return json.dumps({'refs': {'full_name': text_ref('full_name', name, t, url, 'test-v1'),
                                'job_title': text_ref('job_title', title, t, url, 'test-v1')}})


class PersonMergeTests(Base):
    def _contact(self, lid, name, title, url):
        return self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name, job_title, decision_role, source_url, evidence_json) VALUES (?,?,?,?,?,?)",
                                 (lid, name, title, 'unbekannt', url, _ev(name, title, url))).lastrowid

    def test_namesakes_after_company_merge_stay_apart(self):
        c = self.conn
        a = c.execute("INSERT INTO leads(company, website) VALUES ('Fiktiv Bau GmbH', 'https://fiktiv-bau.example')").lastrowid
        b = c.execute("INSERT INTO leads(company, website) VALUES ('Fiktiv Bau', 'https://fiktiv-bau.example')").lastrowid
        boss = self._contact(a, 'Max Müller', 'Geschäftsführer', 'https://fiktiv-bau.example/impressum')
        trainee = self._contact(b, 'Max Müller', 'Auszubildender', 'https://fiktiv-bau.example/team')
        org_graph.derive(c, a)
        org_graph.derive(c, b)
        c.commit()
        merge_leads(c, a, b)
        res = org_graph.derive(c, a)
        c.commit()
        owners = {r['src_contact_id'] for r in c.execute("SELECT src_contact_id FROM relation_claims WHERE lead_id=? AND kind='works_for'", (a,))}
        self.assertIn(boss, owners, 'die Kante des Geschäftsführers bleibt beim Geschäftsführer')
        self.assertNotEqual(owners, {trainee}, 'keine stille Übernahme durch den gleichnamigen Auszubildenden')
        self.assertTrue(any('gleichnamig' in k for k in (res.get('skipped') or {})), res)

    def test_add_claim_refuses_rebinding_to_other_contact(self):
        c = self.conn
        lid = c.execute("INSERT INTO leads(company) VALUES ('Fiktiv Dublette KG')").lastrowid
        one = self._contact(lid, 'Erika Beispiel', 'Prokuristin', 'https://dublette.example/impressum')
        org_graph.derive(c, lid)
        c.commit()
        other = self._contact(lid, 'Erika Beispiel', 'Werkstudentin', 'https://dublette.example/team')
        claim = c.execute("SELECT * FROM relation_claims WHERE lead_id=? AND src_contact_id=?", (lid, one)).fetchone()
        self.assertIsNotNone(claim)
        with self.assertRaisesRegex(org_graph.GraphError, 'Gleichnamige'):
            org_graph.add_claim(c, lid, claim['kind'], ('contact', other), ('org', claim['dst_org_id']) if claim['dst_org_id'] else ('lead', lid),
                                origin=claim['origin'], period=claim['period'])

    def test_same_name_at_two_companies_never_shares_a_node(self):
        c = self.conn
        a = c.execute("INSERT INTO leads(company) VALUES ('Alpha Fiktiv GmbH')").lastrowid
        b = c.execute("INSERT INTO leads(company) VALUES ('Beta Fiktiv GmbH')").lastrowid
        ca = self._contact(a, 'Jan Muster', 'Geschäftsführer', 'https://alpha.example/impressum')
        cb = self._contact(b, 'Jan Muster', 'Geschäftsführer', 'https://beta.example/impressum')
        org_graph.derive(c, a)
        org_graph.derive(c, b)
        c.commit()
        rows = list(c.execute("SELECT lead_id, src_contact_id FROM relation_claims WHERE src_contact_id IN (?,?)", (ca, cb)))
        self.assertEqual({(r['lead_id'], r['src_contact_id']) for r in rows} - {(a, ca), (b, cb)}, set(), 'Kanten bleiben in ihrer Akte')
        ids_a = {n['id'] for n in org_graph.graph(c, a)['nodes']}
        self.assertNotIn(f'contact:{cb}', ids_a)


class ModelLeakTests(Base):
    PAGES = {'pages': [{'url': 'https://fiktiv-ki.example/', 'title': 'Start', 'text': 'Wir bauen Treppen aus Holz. ' * 10}]}

    def test_no_language_model_in_hosted_server(self):
        hosting.register(self.db)
        with tenancy.use(self.db), mock.patch.object(ai_provider, 'urlopen') as net:
            with self.assertRaisesRegex(ai_provider.AnalysisError, 'kein Sprachmodell'):
                ai_provider.analyze(self.PAGES, provider='ollama')
            with self.assertRaisesRegex(ValueError, 'kein Sprachmodell'):
                ai_lab.demo_analysis({'text': 'Öffentlicher Websitetext einer fiktiven Firma. ' * 3, 'provider': 'ollama'})
            self.assertFalse(ai_lab.ollama_health()['online'])
            net.assert_not_called()
            self.assertIn('findings', ai_provider.analyze(self.PAGES, provider='rules'), 'Regel-Auswertung bleibt möglich')

    def test_local_model_gets_only_website_excerpts(self):
        sent = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return json.dumps({'message': {'content': json.dumps({'summary': 'x', 'findings': []})}}).encode()

        def fake(req, timeout=None):
            sent['url'], sent['body'] = req.full_url, json.loads(req.data)
            return Resp()

        crawl = {'pages': self.PAGES['pages'], 'crm_note': 'GEHEIM-NOTIZ', 'contacts': ['Erika Beispiel']}
        with mock.patch.object(ai_provider, 'urlopen', side_effect=fake):
            try:
                ai_provider.analyze(crawl, provider='ollama')
            except ai_provider.AnalysisError:
                pass
        self.assertTrue(sent['url'].startswith('http://127.0.0.1:'), 'nur das lokale Modell')
        blob = json.dumps(sent['body'], ensure_ascii=False)
        self.assertNotIn('GEHEIM-NOTIZ', blob)
        self.assertNotIn('Erika Beispiel', blob)
        self.assertIn('Treppen aus Holz', blob)


class TenantCacheTests(Base):
    def _res(self, url, body):
        return FetchResult(source_url=url, final_url=url, status=200, content_type='text/html', body=body,
                           fetched_at='2026-12-15T10:00:00Z', fetcher='http', etag='"v1"')

    def test_pagecache_separates_organisations(self):
        other = str(Path(self.tmp.name) / 'b.sqlite3')
        url = 'https://fiktiv-cache.example/'
        with tenancy.use(self.db):
            pagecache.remember(self._res(url, b'Seite A'))
            self.assertIsNotNone(pagecache.lookup(url))
        with tenancy.use(other):
            self.assertIsNone(pagecache.lookup(url), 'Organisation B sieht die Seite von A nicht')
            self.assertIsNone(pagecache.conditional(url), 'auch kein ETag-Hinweis auf frühere Abrufe von A')
            self.assertEqual(pagecache.stats()['pages'], 0)

    def test_no_shared_bucket_without_tenant_in_hosted_server(self):
        hosting.register(self.db)
        url = 'https://fiktiv-cache.example/ohne'
        self.assertIsNone(tenancy.current())
        pagecache.remember(self._res(url, b'ohne Organisation'))
        self.assertIsNone(pagecache.lookup(url))
        self.assertEqual(pagecache.stats(), {'pages': 0, 'bytes': 0})
        self.assertNotIn('', pagecache._STORE, 'kein gemeinsamer Bereich im Server für mehrere Organisationen')

    def test_local_program_keeps_cache_without_tenant(self):
        url = 'https://fiktiv-cache.example/lokal'
        pagecache.remember(self._res(url, b'lokal'))
        self.assertIsNotNone(pagecache.lookup(url), 'Einzelplatz ohne Mandant: Zwischenablage funktioniert weiter')


if __name__ == '__main__':
    unittest.main()
