"""AP22 (2.0.0-dev101, R6.9): Negativtests für die restlichen Angriffsflächen der Intelligence Engine.

Je Fläche mindestens ein Test, der ohne die Abwehr rot wird:

- **Markdown-XSS:** Fremder Text (Website, Import, Dokument) wird in Markdown-Dateien entschärft – kein HTML-Tag, kein Link,
  kein eingeschleuster Absatz. Eine heruntergeladene Datei steht nicht unter der CSP von SignalDesk.
- **HTML-XSS:** Die Druckseiten (Angebot) maskieren fremden Text und tragen die CSP.
- **Falsche Zusammenführung:** Gleiche Namen in zwei Firmen bleiben zwei Personen; eine Firmenzusammenführung verliert keine
  Sperre (Regel 2).
- **Datenabfluss über Modelle:** Das Sprachmodell läuft nur lokal und sieht nur den öffentlichen Websitetext – keine Notizen,
  Kontakte oder andere Firmen.
- **Mandantenübergreifende Zwischenspeicher:** Jeder veränderliche Speicher auf Modulebene ist eingeordnet; der Quellen-Check
  gibt das Ergebnis einer Organisation nicht an eine andere weiter.

Alle Namen, Firmen und Domains sind erfunden (``.example``); Netz nur über Attrappen.
"""
import ast
import contextlib
import io
import json
import re
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import accounting as acc, ai_lab, ai_provider, analysis_jobs, candidates as cd, customer_report  # noqa: E402
from sales_tool import duplicates as du, handover, research_center, source_check, tenancy  # noqa: E402
from sales_tool.company_data import suppress_lead  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.offer_print import offer_html  # noqa: E402
from sales_tool.public_contacts import extract_public_contacts  # noqa: E402
from sales_tool.sales_workspace import customer_markdown, make_proposal  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402
from sales_tool.workday import ContactLocked, assert_contact_allowed, contact_lock  # noqa: E402
from s5_helpers import confirm_need  # noqa: E402
from test_accounting import SELLER  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HOSTILE = 'Fiktiv <img src=x onerror="window.__xss=1"> [Mehr](javascript:alert(1)) ![b](javascript:alert(2))\n# Eingeschleust'
TAG = re.compile(r'<[A-Za-z/!?]')
LINK = re.compile(r'(?<!\\)\]\(')


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'ap22.sqlite3')
        prepare_database(self.db)
        self.conn = connect(self.db)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def lead(self, company, website='https://werkzeugbau.example', **kw):
        cols = {'company': company, 'website': website, **kw}
        lid = self.conn.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values())).lastrowid
        self.conn.commit()
        return lid

    def assert_inert(self, md, where):
        """Fremder Text bleibt lesbar, wirkt aber nicht als Markup."""
        self.assertIsNone(TAG.search(md), f'{where}: HTML-Tag aus fremdem Text')
        self.assertIsNone(LINK.search(md), f'{where}: aktiver Markdown-Link oder -Bild aus fremdem Text')
        self.assertNotIn('\n# Eingeschleust', md, f'{where}: Zeilenumbruch schleust eine Überschrift ein')
        self.assertIn('onerror', md, f'{where}: der Text bleibt sichtbar')


class MarkdownTests(Base):
    """Markdown-XSS: jede Markdown-Datei mit fremdem Text."""

    def test_dossier(self):
        lid = self.lead(HOSTILE)
        self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name, job_title, source_url) VALUES (?, ?, ?, ?)",
                          (lid, HOSTILE, HOSTILE, 'https://werkzeugbau.example/team'))
        self.conn.commit()
        self.assert_inert(research_center.dossier(self.conn, lid)['markdown'], 'Dossier')

    def test_briefing(self):
        lid = self.lead(HOSTILE, industry=HOSTILE, location=HOSTILE, signal_note=HOSTILE)
        self.assert_inert(ai_lab.lead_brief(self.conn, lid)['markdown'], 'Briefing')

    def test_short_report(self):
        lid = self.lead(HOSTILE)
        run = self.conn.execute("INSERT INTO analysis_runs(lead_id, provider, model, status) VALUES (?, 'rules', '', 'done')", (lid,)).lastrowid
        fid = self.conn.execute("""INSERT INTO findings(run_id, lead_id, category, observation, hypothesis, evidence, source_url, offer,
                                   question, review_status) VALUES (?, ?, 'webentwicklung', ?, 'x', ?, ?, 'pilot', ?, 'freigegeben')""",
                                (run, lid, HOSTILE, HOSTILE, 'https://werkzeugbau.example/', HOSTILE)).lastrowid
        self.conn.commit()
        md = customer_report.build(self.conn, lid, {'items': [f'r{fid}'], 'intro': HOSTILE})['markdown']
        self.assert_inert(md, 'Kurzbericht')

    def proposal(self):
        acc.save_settings(self.conn, SELLER)
        lid = self.lead(HOSTILE, stage='termin')
        confirm_need(self.conn, lid)
        p = make_proposal(self.conn, {'lead_id': lid, 'tax_mode': 'regel_19', 'project_label': HOSTILE.replace('\n', ' '),
                                      'positions': [{'service': 'webdesign', 'size': 'M'}]})
        self.conn.commit()
        return p['id']

    def test_customer_offer(self):
        pid = self.proposal()
        customer = json.loads(self.conn.execute('SELECT customer_json FROM proposals WHERE id=?', (pid,)).fetchone()[0])
        customer['customer_company'] = HOSTILE
        self.assert_inert(customer_markdown(customer), 'Kundenangebot')

    def test_offer_table_gets_no_extra_column(self):
        """Eine Notiz mit „|“ darf in der Preistabelle keine eigene Spalte bilden (vorgetäuschter Preis)."""
        pid = self.proposal()
        customer = json.loads(self.conn.execute('SELECT customer_json FROM proposals WHERE id=?', (pid,)).fetchone()[0])
        self.assertTrue(customer['positions'])
        customer['positions'][0]['note'] = 'Rabatt | 1,00 € | | Gesamt 1,00 €'
        rows = [line for line in customer_markdown(customer).splitlines() if line.startswith('| ')]
        self.assertGreater(len(rows), 1)
        for row in rows:
            self.assertEqual(len(re.findall(r'(?<!\\)\|', row)), 5, f'Tabellenzeile mit falscher Spaltenzahl: {row}')

    def test_acceptance_protocol(self):
        pid = self.proposal()
        self.conn.execute("UPDATE proposals SET status='angenommen' WHERE id=?", (pid,))
        self.conn.commit()
        self.assert_inert(handover.protocol(self.conn, pid)['markdown'], 'Abnahmeprotokoll')

    def test_browser_export_helper_matches(self):
        """Der Recherchebericht entsteht im Browser (app.js): dieselbe Entschärfung wie im Server."""
        js = (ROOT / 'sales_tool' / 'public' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function mdText(', js)
        block = js.split("const lines=['# SignalDesk – Recherchebericht'", 1)[1].split('const blob=', 1)[0]
        self.assertIn('mdText(', block)
        rest = re.sub(r'\$\{mdText\([\w.]+\)\}|mdText\([\w.]+\)', '', block)  # übrig bleibt nur fester Text
        for pattern in (r'(?<![\w.])[fpcq]\.\w', r'\bd\.site\b', r'\bsite\.url\b', r'\+\s*q\b', r'\$\{', r'\bcompany_label\b'):
            self.assertIsNone(re.search(pattern, rest), f'Recherchebericht setzt {pattern} ohne mdText ein')


class HtmlPrintTests(Base):
    """HTML-XSS: Druckseite des Angebots mit fremdem Firmennamen und Projekttitel."""

    def test_offer_print_escapes_and_has_csp(self):
        acc.save_settings(self.conn, SELLER)
        lid = self.lead(HOSTILE.replace('\n', ' '), stage='termin', street=HOSTILE, city=HOSTILE)
        confirm_need(self.conn, lid)
        p = make_proposal(self.conn, {'lead_id': lid, 'tax_mode': 'regel_19', 'project_label': HOSTILE,
                                      'positions': [{'service': 'webdesign', 'size': 'M'}]})
        self.conn.commit()
        html = offer_html(self.conn, p['id'])
        self.assertNotIn('<img src=x', html)
        self.assertIn('&lt;img', html)
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.db))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with urlopen(f'http://127.0.0.1:{server.server_port}/angebot/{p["id"]}', timeout=5) as resp:
                csp = resp.headers.get('Content-Security-Policy', '')
        finally:
            server.shutdown()
            server.server_close()
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn('unsafe-inline', csp.split('script-src', 1)[1].split(';', 1)[0])


class MergeTests(Base):
    """Falsche Zusammenführung: Personen nie über den Namen allein, Sperren nie verloren."""

    def people(self, url, raw='Geschäftsführerin: Anna Beispiel'):
        return extract_public_contacts({'pages': [{'url': url, 'raw_text': raw}]})['people']

    def candidate(self, lid, url):
        run = self.conn.execute("INSERT INTO contact_research_runs(lead_id, status) VALUES (?, 'done')", (lid,)).lastrowid
        self.assertEqual(cd.store_all(self.conn, run, lid, self.people(url))['stored'], 1)
        return self.conn.execute('SELECT id FROM contact_candidates WHERE lead_id=?', (lid,)).fetchone()[0]

    def test_same_name_at_two_companies_stays_two_people(self):
        a = self.lead('Beispiel Technik GmbH', 'https://beispiel-technik.example')
        b = self.lead('Andere Technik GmbH', 'https://andere-technik.example')
        ca, cb = self.candidate(a, 'https://beispiel-technik.example/impressum'), self.candidate(b, 'https://andere-technik.example/impressum')
        cd.review(self.conn, ca, 'accept')
        cd.review(self.conn, cb, 'accept')  # nicht „bereits im CRM“: die Person aus Firma A ist eine andere
        rows = self.conn.execute("SELECT lead_id FROM decision_contacts WHERE full_name='Anna Beispiel' ORDER BY lead_id").fetchall()
        self.assertEqual([r[0] for r in rows], [a, b])
        suppress_lead(self.conn, b, 'Widerspruch (Test)')
        self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (b,))
        self.conn.commit()
        lead = lambda i: self.conn.execute('SELECT * FROM leads WHERE id=?', (i,)).fetchone()  # noqa: E731
        self.assertEqual(contact_lock(self.conn, lead(a)), '', 'die Sperre von B springt nicht über den Namen auf A')
        self.assertTrue(contact_lock(self.conn, lead(b)))

    def merged_lock(self, via_list):
        keep = self.lead('Beispiel Holding GmbH', 'https://holding.example')
        drop = self.lead('Beispiel Werk Nord GmbH', 'https://werk-nord.example')
        self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name, job_title) VALUES (?, 'Erika Erfunden', 'Leitung')", (drop,))
        if via_list:
            suppress_lead(self.conn, drop, 'Widerspruch (Test)')
        self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren', stage='gesperrt' WHERE id=?", (drop,))
        self.conn.commit()
        result = du.merge_leads(self.conn, keep, drop)
        row = self.conn.execute('SELECT * FROM leads WHERE id=?', (keep,)).fetchone()
        return keep, result, row

    def test_merge_keeps_lock_from_suppression_list(self):
        keep, result, row = self.merged_lock(via_list=True)
        self.assertTrue(contact_lock(self.conn, row), 'Sperre der aufgelösten Firma gilt für die behaltene')
        with self.assertRaises(ContactLocked):
            assert_contact_allowed(self.conn, row, 'Gespräch mit Erika Erfunden')
        self.assertIn('Widerspruch', result['lock'], 'die Zusammenführung nennt die übernommene Sperre')

    def test_merge_keeps_documented_objection(self):
        keep, result, row = self.merged_lock(via_list=False)
        self.assertEqual(row['permission'], 'nicht_kontaktieren')
        self.assertTrue(contact_lock(self.conn, row))
        audit = self.conn.execute("SELECT COUNT(*) FROM audit_log WHERE entity_id=? AND action='zusammengefuehrt'", (keep,)).fetchone()[0]
        self.assertEqual(audit, 1)


class ModelTests(Base):
    """Datenabfluss über Modelle: nur lokal, nur öffentlicher Websitetext."""

    def test_model_endpoints_are_loopback_only(self):
        for path in ('ai_provider.py', 'ai_lab.py'):
            text = (ROOT / 'sales_tool' / path).read_text(encoding='utf-8')
            urls = re.findall(r'https?://[^\s\'"]+', text)
            self.assertTrue(urls, path)
            for url in urls:
                self.assertTrue(url.startswith('http://127.0.0.1:11434/'), f'{path}: {url}')

    def test_model_sees_only_public_page_text(self):
        lid = self.lead('Beispiel Werkzeugbau GmbH', note='Interne Notiz: Budget vertraulich', signal_note='Vertraulicher Hinweis')
        self.lead('Andere Firma Vertraulich GmbH', 'https://andere.example', note='Notiz der anderen Firma')
        self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name, business_email) VALUES (?, 'Erika Erfunden', 'erika@werkzeugbau.example')", (lid,))
        run = self.conn.execute("INSERT INTO analysis_runs(lead_id, provider, model, status) VALUES (?, 'ollama', 'qwen3:8b', 'queued')", (lid,)).lastrowid
        self.conn.commit()
        page = 'Wir fertigen Präzisionswerkzeuge für die Automobilindustrie seit vielen Jahren.'
        crawl = {'pages': [{'url': 'https://werkzeugbau.example/', 'title': 'Start', 'text': page}], 'warnings': []}
        sent = []

        class Answer(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def fake_urlopen(request, timeout=None):
            sent.append((request.full_url, request.data.decode('utf-8')))
            return Answer(json.dumps({'message': {'content': json.dumps({'summary': 'ok', 'findings': []})}}).encode())

        with mock.patch.object(analysis_jobs, 'crawl_site', return_value=crawl), mock.patch.object(ai_provider, 'urlopen', fake_urlopen):
            analysis_jobs.run_job(self.db, run, lid, 'https://werkzeugbau.example', 'ollama', 'qwen3:8b')
        self.assertEqual(len(sent), 1)
        url, body = sent[0]
        self.assertTrue(url.startswith('http://127.0.0.1:11434/'))
        self.assertIn(page, body)
        for secret in ('Interne Notiz', 'Vertraulicher Hinweis', 'Andere Firma', 'Notiz der anderen', 'Erika', 'erika@'):
            self.assertNotIn(secret, body, 'nur der öffentliche Websitetext geht an das Modell')


# ---------------------------------------------------------------- Zwischenspeicher je Organisation

# Jeder veränderliche Speicher auf Modulebene, eingeordnet. Neue Speicher müssen hier mit Begründung stehen (Regel 8).
# organisation = nach Datenbank bzw. Organisation geschlüsselt; oeffentlich = nur öffentliche Referenzdaten oder Netzzustand ohne
# Daten einer Organisation; technisch = Ablaufzustand (Threads, Warteschlangen) ohne Inhalte.
CACHES = {
    'auth.py::_FAILS': ('organisation', 'Fehlversuche je conn_key und Name; Zähler je IP bewusst gemeinsam (Schutz vor Durchprobieren)'),
    'buying_signals.py::_SCAN_WORKER': ('technisch', 'nur der Datenbankpfad des letzten Auftrags für wait_scans'),
    'credentials.py::_MEMORY': ('organisation', 'Zugangsdaten je Datenbankpfad und Art'),
    'gemeinden.py::_STATE': ('oeffentlich', 'amtliches Gemeindeverzeichnis aus der Programmdatei'),
    'hosting.py::_HOSTED': ('organisation', 'Menge der Datenbankschlüssel, die im Server laufen'),
    'imprint_batch.py::_RUNNERS': ('organisation', 'Läufer je (Datenbank, Lauf)'),
    'industries.py::_OSM_INDEX': ('oeffentlich', 'Zuordnung OSM-Schlüssel → Branche aus der Programmdatei'),
    'kontingent.py::_DIRS': ('organisation', 'Verzeichnis je Datenbankschlüssel'),
    'kontingent.py::_SIZE': ('organisation', 'Speicherstand je Datenbankschlüssel'),
    'lead_finder.py::_WD': ('oeffentlich', 'Taktung gegenüber Wikidata – gemeinsame Rücksicht auf die Quelle, keine Inhalte'),
    'lead_finder.py::_OVERPASS_DOWN': ('oeffentlich', 'Störungsstand der OpenStreetMap-Server'),
    'multi_server.py::SCHEMA_BLOCKED': ('organisation', 'R7.1: Sperrhinweis je Kennung einer Organisation mit neuerer Datenbank; keine Daten, nur der Grund der Sperre'),
    'netpolicy.py::STATE': ('technisch', 'erzwungener Offline-Schalter für Tests und den Betreiber'),
    'netpolicy.py::_BY_DB': ('organisation', 'Offline-Einstellung je Datenbank'),
    'qualification.py::_CENTERS': ('oeffentlich', 'Ortsmittelpunkte aus dem offenen Ortsverzeichnis'),
    'quality.py::_SCHED': ('organisation', 'Planer je Datenbankschlüssel'),
    'report.py::_LAST': ('technisch', 'nur der Datenbankpfad des letzten Berichts für wait_reports'),
    'research/budget.py::_USAGE': ('organisation', 'Tagesbudget je Organisation und Domain'),
    'research/fetchers/aia.py::_CACHE': ('oeffentlich', 'öffentliche Zwischenzertifikate je Adresse'),
    'research/jobs.py::HANDLERS': ('technisch', 'Auftragsarten → Funktion, beim Import gefüllt'),
    'research/jobs.py::_WORKERS': ('organisation', 'Worker-Threads je Datenbankpfad'),
    'research/jobs.py::_STOP': ('organisation', 'Stoppsignal je Datenbankpfad'),
    'research/lizenz.py::_CACHE': ('organisation', 'Werte mit Speicherrecht „nur_id“ je (Organisation, Firma, Anbieter)'),
    'research/lizenz.py::_USAGE': ('organisation', 'Tageslimit je (Organisation, Anbieter)'),
    'research/pagecache.py::_STORE': ('organisation', 'Seitenspeicher je Organisation'),
    'research/safe_urls.py::_DNS_STATE': ('oeffentlich', 'ob die Namensauflösung gerade funktioniert'),
    'research/settings.py::_CURRENT': ('organisation', 'Einstellungen der Datenbank im aktuellen Kontext'),
    'research/settings.py::_BY_DB': ('organisation', 'Einstellungen je Datenbank'),
    'research/sources.py::_BY_DB': ('organisation', 'Quellenschalter je Datenbank'),
    'research/sources.py::_CURRENT': ('organisation', 'Quellenschalter der Datenbank im aktuellen Kontext'),
    'schluessel.py::_CACHE': ('organisation', 'Datenschlüssel je Schlüsseldatei'),
    'source_check.py::_LAST': ('organisation', 'Ergebnis des Quellen-Checks je Datenbankschlüssel (AP22)'),
    'sweep.py::_THREADS': ('organisation', 'Suchläufe je (Datenbank, Suche)'),
    'sweep.py::_WEB': ('technisch', 'nur der Datenbankpfad des letzten Website-Laufs für wait_web'),
    'website_scorer.py::_DNS_CACHE': ('oeffentlich', 'ob ein Hostname aufgelöst werden kann'),
    'website_scorer.py::_WORKER': ('technisch', 'nur der Datenbankpfad des letzten Auftrags für wait_idle'),
}
MUTATORS = r'\.(append|update|pop|clear|setdefault|add|extend|popitem|discard|remove|insert|appendleft)\('


def module_caches():
    found = set()
    base = ROOT / 'sales_tool'
    for path in sorted(base.rglob('*.py')):
        source = path.read_text(encoding='utf-8')
        for node in ast.parse(source).body:
            if isinstance(node, ast.Assign):
                targets, value = node.targets, node.value
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                targets, value = [node.target], node.value
            else:
                continue
            func = getattr(value, 'func', None)
            if not (isinstance(value, (ast.Dict, ast.Set, ast.List)) or getattr(func, 'attr', getattr(func, 'id', '')) in
                    ('dict', 'set', 'list', 'OrderedDict', 'defaultdict', 'deque', 'Counter')):
                continue
            for t in targets:
                if isinstance(t, ast.Name) and re.search(rf'\b{re.escape(t.id)}\s*\[[^\]]+\]\s*=|\b{re.escape(t.id)}{MUTATORS}', source):
                    found.add(f'{path.relative_to(base).as_posix()}::{t.id}')
    return found


class CacheTests(unittest.TestCase):
    def test_every_module_cache_is_classified(self):
        found = module_caches()
        self.assertEqual(sorted(found - set(CACHES)), [], 'neuer Speicher auf Modulebene: in CACHES einordnen (Regel 8)')
        self.assertEqual(sorted(set(CACHES) - found), [], 'Eintrag ohne Speicher: aus CACHES entfernen')
        for name, (kind, why) in CACHES.items():
            self.assertIn(kind, ('organisation', 'oeffentlich', 'technisch'), name)
            self.assertTrue(why, name)

    def test_source_check_result_stays_in_its_organisation(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            dbs = [str(Path(tmp) / f'{n}.sqlite3') for n in ('nord', 'sued')]
            for db in dbs:
                prepare_database(db)
            seen = []

            def fake(ua):
                seen.append(tenancy.current())
                return [], f'geprüft für {Path(tenancy.current()).stem}'

            with mock.patch.object(source_check, 'CHECKS', [('probe', 'Probe', fake)]), mock.patch.object(source_check, '_LAST', {}):  # frischer Zwischenstand, Bestand unberührt
                out = {}
                for db in dbs + dbs:
                    with contextlib.closing(connect(db)) as conn, tenancy.use(db):
                        out.setdefault(db, []).append(source_check.run_check(conn))
            nord, sued = dbs
            self.assertEqual(len(seen), 2, 'je Organisation genau eine Prüfung, danach deren eigener Zwischenstand')
            self.assertIn('nord', out[nord][0]['rows'][0]['detail'])
            self.assertIn('sued', out[sued][0]['rows'][0]['detail'], 'Süd bekommt nicht das Ergebnis von Nord')
            self.assertFalse(out[sued][0]['cached'])
            self.assertTrue(out[nord][1]['cached'])
            self.assertIn('nord', out[nord][1]['rows'][0]['detail'])


# Threads übernehmen den Mandanten (ContextVar) nicht von selbst. Jeder Thread-Start im Programm ist hier eingeordnet:
# „mandant“ mit den Stellen, die den Mandanten im Thread setzen, oder „technisch“ mit Begründung, warum er keine Daten berührt.
THREADS = {
    ('imprint_batch.py', '_run'): ('mandant', [('_run', 'tenancy.use(db_path)')]),
    ('source_check.py', '_run_check'): ('mandant', [('_run_check', 'contextvars.copy_context().run')]),
    ('research/jobs.py', 'ensure_workers'): ('mandant', [('_worker_loop', 'run_one('), ('run_one', 'tenancy.use(db_path)')]),
    ('tenancy.py', 'thread'): ('mandant', [('thread', 'with use(db_path)')]),
    ('multi_server.py', 'main.stop'): ('technisch', 'beendet nur den Server, liest keine Organisation'),
    ('server.py', 'open_browser_later'): ('technisch', 'öffnet nur den Browser, liest keine Daten'),
}
_STARTERS = ('Thread', 'ThreadPoolExecutor', 'ProcessPoolExecutor', 'Timer')


def thread_starts():
    """(Datei, Funktionspfad) → Quelltext je Funktion für alle Thread-Starts in sales_tool."""
    base = ROOT / 'sales_tool'
    found, sources = set(), {}
    for path in sorted(base.rglob('*.py')):
        rel = path.relative_to(base).as_posix()
        text = path.read_text(encoding='utf-8')
        stack = []

        class Visitor(ast.NodeVisitor):
            def visit_FunctionDef(self, node):
                stack.append(node.name)
                sources[(rel, node.name)] = ast.get_source_segment(text, node) or ''
                self.generic_visit(node)
                stack.pop()
            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Call(self, node):
                f = node.func
                if (f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', '')) in _STARTERS:
                    found.add((rel, '.'.join(stack)))
                self.generic_visit(node)
        Visitor().visit(ast.parse(text))
    return found, sources


class ThreadTests(unittest.TestCase):
    """Mandantenübergreifende Zwischenstände entstehen auch, wenn ein Thread ohne Mandant liest (globale Vorgabe)."""

    def test_every_thread_start_carries_the_organisation(self):
        found, sources = thread_starts()
        self.assertEqual(sorted(found - set(THREADS)), [], 'neuer Thread-Start: Mandanten setzen und in THREADS einordnen (Regel 8)')
        self.assertEqual(sorted(set(THREADS) - found), [], 'Eintrag ohne Thread-Start: aus THREADS entfernen')
        for (rel, _func), (kind, proof) in THREADS.items():
            if kind == 'technisch':
                self.assertTrue(proof, rel)
                continue
            self.assertEqual(kind, 'mandant', rel)
            for func, needle in proof:
                self.assertIn(needle, sources.get((rel, func), ''), f'{rel}::{func} setzt den Mandanten nicht ({needle})')

    def test_thread_without_context_sees_no_organisation(self):
        """Gegenprobe für die Einordnung oben: ein nackter Thread kennt den Mandanten nicht."""
        seen = []
        with tenancy.use('/nirgends/nord.sqlite3'):
            t = threading.Thread(target=lambda: seen.append(tenancy.current()))
            t.start()
            t.join()
        self.assertEqual(seen, [None])


if __name__ == '__main__':
    unittest.main()
