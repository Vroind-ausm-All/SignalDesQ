"""Browserprüfung 2.0.0-dev85 (AP20, U3 und U9): Rahmen der Oberfläche, Leistung, Barrierefreiheit, Sicherheit.

U3 – Navigation einklappbar (Tastatur, gespeichert), Benachrichtigungen neben der Suche, Befehle in Strg+K, Filterleiste der
Firmenliste, Schnellansicht auch neben der Pipeline; jeweils Fokus zurück an die auslösende Stelle.
U9 – Firmenliste mit 5.000 Firmen in Seiten, abbrechbares Laden, automatische WCAG-Prüfung über Kontrast und Schrift hinaus
(Namen der Bedienelemente, Randkontrast der Eingabefelder 1.4.11, sichtbarer Fokus 2.4.7, eindeutige IDs, gültige Verweise,
Überschrift je Ansicht, Sprache) in allen 26 Ansichten, XSS-Probe mit feindlichen Texten in allen Ansichten.
Fiktive Firmen, keine Abrufe nach außen."""
import contextlib
import sqlite3
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from test_ap16_ux_browser import AUDIT, VIEWS, launch, post, serve, settle, sync_playwright

from sales_tool.model import connect, init_db

# Barrierefreiheit über Kontrast und Schriftgröße hinaus (WCAG 2.2 AA, soweit automatisch prüfbar)
A11Y = r'''() => {
  const lin = c => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  const parse = s => { const m = String(s).match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const L = c => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const blend = (t, b) => ({r: t.r * t.a + b.r * (1 - t.a), g: t.g * t.a + b.g * (1 - t.a), b: t.b * t.a + b.b * (1 - t.a), a: 1});
  const ratio = (x, y) => (Math.max(L(x), L(y)) + 0.05) / (Math.min(L(x), L(y)) + 0.05);
  function bg(el) {
    const layers = [];
    for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; } }
    let base = {r: 255, g: 255, b: 255, a: 1};
    for (const c of layers.reverse()) base = blend(c, base);
    return base;
  }
  const visible = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && parseFloat(cs.opacity) > 0.1; };
  const scope = e => e.closest('.content:not(.hidden), .sidebar, .topbar, #leadPeek:not(.hidden), #ntPanel:not(.hidden)') && !e.closest('.hidden, [hidden], [inert]');
  const lab = e => `${e.tagName.toLowerCase()}${e.id ? '#' + e.id : ''}.${String(e.className || '').trim().split(/\s+/)[0]} „${(e.textContent || e.value || '').trim().slice(0, 25)}“`;
  function name(e) {
    if (e.getAttribute('aria-label')?.trim()) return e.getAttribute('aria-label');
    const lb = e.getAttribute('aria-labelledby');
    if (lb) return lb.split(/\s+/).map(id => document.getElementById(id)?.textContent || '').join(' ').trim();
    if (e.labels && e.labels.length) return [...e.labels].map(l => l.textContent).join(' ').trim();
    if (['INPUT', 'TEXTAREA'].includes(e.tagName) && e.placeholder) return e.placeholder;
    if (e.tagName === 'INPUT' && ['submit', 'button', 'reset'].includes(e.type)) return e.value;
    return (e.innerText || e.textContent || '').trim() || e.title || '';
  }
  const out = [];
  for (const e of document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=tab], [role=checkbox], [role=option], [role=combobox], summary')) {
    if (!scope(e) || !visible(e)) continue;
    if (!name(e)) out.push(`ohne Namen (4.1.2): ${lab(e)}`);
    if (e.matches('input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]):not([type=color]), select, textarea')) {
      const cs = getComputedStyle(e), outer = bg(e.parentElement), fill = bg(e), bc = parse(cs.borderBottomColor);
      const edge = parseFloat(cs.borderBottomWidth) >= 1 && bc ? ratio(blend(bc, outer), outer) : 1;
      if (Math.max(edge, ratio(fill, outer)) < 3) out.push(`Feldrand unter 3:1 (1.4.11): ${lab(e)} ${edge.toFixed(2)}`);
    }
  }
  const ids = {};
  for (const e of document.querySelectorAll('[id]')) ids[e.id] = (ids[e.id] || 0) + 1;
  for (const [id, n] of Object.entries(ids)) if (n > 1) out.push(`doppelte ID: ${id}`);
  for (const e of document.querySelectorAll('[aria-labelledby],[aria-controls],[aria-describedby],label[for]')) {
    for (const a of ['aria-labelledby', 'aria-controls', 'aria-describedby', 'for']) {
      for (const id of (e.getAttribute(a) || '').split(/\s+/).filter(Boolean)) if (!document.getElementById(id)) out.push(`Verweis ins Leere: ${a}=${id} an ${lab(e)}`);
    }
  }
  for (const e of document.querySelectorAll('img:not([alt]), [role=img]:not([aria-label]):not([aria-labelledby])')) if (scope(e)) out.push(`Bild ohne Alternativtext: ${lab(e)}`);
  const view = document.querySelector('.content:not(.hidden)');
  if (view && !view.querySelector('h1, h2, [role=heading]')) out.push(`Ansicht ohne Überschrift: ${view.id}`);
  if (document.documentElement.lang !== 'de') out.push('Sprache der Seite fehlt');
  if (!document.querySelector('main') || !document.querySelector('nav')) out.push('Landmarken main/nav fehlen');
  return out;
}'''

# 2.4.7: Jedes sichtbare Bedienelement sieht mit Tastaturfokus anders aus als ohne (Rahmen, Schatten, Rand, Fläche oder Unterstrich)
FOCUS = r'''() => {
  const visible = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden'; };
  const scope = e => e.closest('.content:not(.hidden), .sidebar, .topbar') && !e.closest('.hidden, [hidden], [inert]') && !e.disabled;
  const look = e => { const c = getComputedStyle(e); return [c.outlineStyle !== 'none' && parseFloat(c.outlineWidth) > 0 ? c.outlineColor + c.outlineWidth : '', c.boxShadow, c.borderColor, c.backgroundColor, c.textDecorationLine].join('|'); };
  const bad = [];
  for (const e of [...document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, summary, [tabindex]:not([tabindex="-1"])')].filter(e => scope(e) && visible(e)).slice(0, 200)) {
    document.activeElement?.blur?.();
    const before = look(e);
    e.focus({preventScroll: true});
    if (document.activeElement === e && look(e) === before) bad.push(`Fokus unsichtbar (2.4.7): ${e.tagName.toLowerCase()}${e.id ? '#' + e.id : ''}.${String(e.className || '').trim().split(/\s+/)[0]}`);
  }
  document.activeElement?.blur?.();
  return bad;
}'''

HOSTILE = '<img src=x onerror="window.__xss=1">"><svg onload="window.__xss=2">'
INJECTED = '() => ({ran: window.__xss || 0, nodes: document.querySelectorAll(\'img[src="x"], svg[onload], [onerror]\').length})'


def seed_many(db, n):
    stages = ['recherche', 'qualifiziert', 'kontakt', 'termin', 'angebot']
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.executemany("INSERT INTO leads(company, stage, permission, next_step, next_date, industry, signal_type, contact_route, offer) "
                         "VALUES (?,?,?,?,?,'','kein_signal','unbekannt','')",
                         [(f'Fiktiv {i:04d} GmbH', stages[i % 5], 'unbekannt' if i % 3 else 'opt_in', 'Anrufen' if i % 2 else '',
                           f'2030-01-{1 + i % 28:02d}' if i % 4 else '') for i in range(n)])
        conn.commit()


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap20BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'shell.sqlite3'
        with connect(self.db) as conn:
            init_db(conn)
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def page(self, browser, width=1280):
        page = browser.new_page(viewport={'width': width, 'height': 860})
        page.errors = []
        page.on('pageerror', lambda exc: page.errors.append(str(exc)))
        return page

    def test_collapsible_navigation_by_keyboard_and_remembered(self):
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = self.page(browser)
                page.goto(self.base + '/#/firmen')
                settle(page)
                wide = page.locator('#sideNav').bounding_box()['width']
                page.locator('#navCollapse').focus()
                page.keyboard.press('Enter')
                self.assertEqual(page.get_attribute('#navCollapse', 'aria-expanded'), 'false')
                self.assertEqual(round(page.locator('#sideNav').bounding_box()['width']), 64)
                self.assertLess(page.locator('#sideNav').bounding_box()['width'], wide)
                # Bereiche bleiben bedienbar und benannt (Name aus dem Knopftext, Tooltip mit dem Namen)
                nav = page.locator('#sideNav .nav[data-area="angebote"]')
                self.assertIn('Angebote', nav.text_content())
                self.assertEqual(nav.get_attribute('title'), 'Angebote')
                nav.focus()
                page.keyboard.press('Enter')
                settle(page)
                self.assertEqual(page.evaluate('currentView'), 'quotes')
                page.reload()
                settle(page)
                self.assertTrue(page.evaluate('document.body.classList.contains("nav-collapsed")'), 'Wahl bleibt gespeichert')
                page.locator('#navCollapse').click()
                self.assertGreater(page.locator('#sideNav').bounding_box()['width'], 150)
                # Schmal: Schublade wie bisher, kein Einklappen-Knopf, kein seitliches Scrollen
                small = self.page(browser, 390)
                small.goto(self.base + '/#/firmen')
                settle(small)
                self.assertFalse(small.is_visible('#navCollapse'))
                self.assertLessEqual(small.evaluate('document.documentElement.scrollWidth - innerWidth'), 0)
                self.assertEqual(page.errors + small.errors, [])
            finally:
                browser.close()

    def test_notifications_next_to_search(self):
        post(self.base, '/tasks', {'title': 'Fiktive Aufgabe überfällig', 'due_date': '2020-01-02'})
        post(self.base, '/tasks', {'title': 'Fiktive Aufgabe heute', 'due_date': time.strftime('%Y-%m-%d')})
        urllib.request.urlopen(self.base + '/api/research/jobs').read()  # Tabellen anlegen
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            conn.execute("INSERT INTO research_jobs(kind, label, status, total, done, failed) VALUES ('website', 'Fiktive Website-Suche', 'failed', 3, 1, 2)")
            conn.commit()
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                for width in (1280, 390):
                    with self.subTest(width=width):
                        page = self.page(browser, width)
                        page.goto(self.base + '/#/firmen')
                        settle(page)
                        page.wait_for_function('() => document.querySelector("#ntOpen .nt-count").textContent === "3"', timeout=8000)
                        self.assertEqual(page.get_attribute('#ntOpen', 'aria-label'), 'Benachrichtigungen, 3 neu')
                        page.locator('#ntOpen').focus()
                        page.keyboard.press('Enter')
                        self.assertTrue(page.is_visible('#ntPanel'))
                        self.assertEqual(page.get_attribute('#ntOpen', 'aria-expanded'), 'true')
                        text = page.text_content('#ntPanel')
                        for part in ('Website-Suche: Fiktive Website-Suche', 'fehlgeschlagen', '1 Aufgabe überfällig', '1 Aufgabe heute fällig'):
                            self.assertIn(part, text)
                        self.assertTrue(page.evaluate('document.activeElement.closest("#ntPanel") !== null'), 'Fokus im Panel')
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth - innerWidth'), 0)
                        a = page.evaluate(AUDIT.replace("'.content:not(.hidden), .sidebar, #leadPeek'", "'#ntPanel'"))
                        self.assertEqual((a['small'], a['contrast']), ([], []))
                        page.keyboard.press('Escape')
                        self.assertFalse(page.is_visible('#ntPanel'))
                        self.assertEqual(page.evaluate('document.activeElement.id'), 'ntOpen', 'Fokus zurück an die Glocke')
                        if width == 1280:
                            page.keyboard.press('Enter')
                            page.click('#ntReadAll')
                            self.assertEqual(page.text_content('#ntOpen .nt-count'), '')
                            page.reload()
                            settle(page, 2)
                            self.assertEqual(page.text_content('#ntOpen .nt-count'), '', 'gelesen bleibt gelesen')
                            page.click('#ntOpen')
                            page.locator('#ntList [data-nt-go="tasks"]').first.click()
                            settle(page)
                            self.assertEqual(page.evaluate('currentView'), 'tasks')
                        self.assertEqual(page.errors, [])
            finally:
                browser.close()

    def test_ctrl_k_commands_reach_every_view(self):
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = self.page(browser)
                page.goto(self.base + '/#/heute')
                settle(page)
                page.keyboard.press('Control+k')
                opts = page.locator('#gsResults [role=option]')
                self.assertEqual([o.text_content().split('Firma')[0] for o in opts.all()][:1], ['Neue '])
                self.assertIn('Navigation ein- oder ausklappen', page.text_content('#gsResults'))
                for query, view in (('pipeline', 'pipeline'), ('steuer', 'tax'), ('ki werk', 'studio'), ('datenpflege', 'quality')):
                    with self.subTest(query=query):
                        page.keyboard.press('Control+k')
                        page.keyboard.type(query)
                        page.wait_for_function('q => document.querySelector("#gsResults [aria-selected=true]")?.textContent.includes("Gehe zu")', arg=query, timeout=3000)
                        page.keyboard.press('Enter')
                        settle(page)
                        self.assertEqual(page.evaluate('currentView'), view)
                page.keyboard.press('Control+k')
                page.keyboard.type('navigation')
                page.wait_for_function('() => document.querySelector("#gsResults [aria-selected=true]")?.textContent.includes("Navigation")', timeout=3000)
                page.keyboard.press('Enter')
                self.assertTrue(page.evaluate('document.body.classList.contains("nav-collapsed")'))
                self.assertEqual(page.errors, [])
            finally:
                browser.close()

    def test_5000_companies_in_pages_with_filter_sidebar(self):
        seed_many(self.db, 5000)
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = self.page(browser)
                page.goto(self.base + '/#/firmen')
                settle(page, 1)
                self.assertEqual(page.locator('#leadRows tr[data-lead]').count(), 100, 'nur eine Seite im DOM')
                self.assertIn('Firmen 1–100 von 5.000 · Seite 1 von 50', page.text_content('#leadPager'))
                ms = page.evaluate('() => { const t = performance.now(); renderLeads(); return performance.now() - t; }')
                self.assertLess(ms, 400, f'Liste zeichnen {ms:.0f} ms')
                page.locator('[data-ll-page="1"]').focus()
                page.keyboard.press('Enter')
                self.assertIn('Firmen 101–200', page.text_content('#leadPager'))
                self.assertEqual(page.evaluate('document.activeElement.dataset.llPage'), '1', 'Fokus bleibt am Knopf')
                page.select_option('[data-ll-size]', '250')
                self.assertEqual(page.locator('#leadRows tr[data-lead]').count(), 250)
                self.assertIn('Firmen 1–250', page.text_content('#leadPager'), 'andere Seitengröße → Seite 1')
                # Schnellansicht blättert über den Seitenrand
                page.locator('#leadRows tr[data-lead]').last.focus()
                page.keyboard.press(' ')
                page.locator('#leadPeek').wait_for(state='visible')
                page.locator('#leadPeek [data-ll-peek-step="1"]').click()
                self.assertIn('Firmen 251–500', page.text_content('#leadPager'))
                self.assertIn('1 von 250 (Seite 2)', page.text_content('#leadPeek .ui-meta'))
                page.keyboard.press('Escape')
                # Filterleiste: Gruppen als Kästchen mit Anzahl; wirkt mit den übrigen Filtern; steht in der Adresse
                page.locator('#leadFacetsBtn').focus()
                page.keyboard.press('Enter')
                self.assertTrue(page.is_visible('#leadFacets'))
                self.assertEqual(round(page.locator('#leadFacets').bounding_box()['width']), 268)
                self.assertEqual(page.get_attribute('#leadFacetsBtn', 'aria-expanded'), 'true')
                self.assertEqual(page.locator('#leadFacets fieldset legend').all_text_contents(), ['Passung', 'Fälligkeit', 'Kontakterlaubnis'])
                self.assertEqual(page.evaluate('document.activeElement.dataset.llFacet'), 'passung', 'Fokus in der Leiste')
                page.check('#leadFacets [data-ll-facet="erlaubnis"][value="opt_in"]')
                self.assertIn('1667 von 5000 Firmen', page.text_content('#leadFilterInfo'))
                self.assertIn('erlaubnis=opt_in', page.url)
                page.check('#leadFacets [data-ll-facet="faellig"][value="ohne"]')
                self.assertIn('417 von 5000 Firmen', page.text_content('#leadFilterInfo'))
                self.assertEqual(page.evaluate('document.activeElement.value'), 'ohne', 'Fokus bleibt am Kästchen')
                page.reload()
                settle(page, 1)
                self.assertIn('417 von 5000 Firmen', page.text_content('#leadFilterInfo'), 'Adresse stellt die Filter wieder her')
                # Eigene Ansicht speichert die Filter der Leiste mit
                page.once('dialog', lambda d: d.accept('Opt-in ohne Datum'))
                page.click('#leadMoreBtn')
                page.click('[data-ll-save]')
                page.wait_for_selector('[data-ll-view]')
                page.click('[data-ll-reset]')
                self.assertIn('5000 Firmen', page.text_content('#leadFilterInfo'))
                page.click('[data-ll-view="0"]')
                self.assertIn('417 von 5000 Firmen', page.text_content('#leadFilterInfo'))
                small = self.page(browser, 390)
                small.goto(self.base + '/#/firmen')
                settle(small, 1)
                # Seit AP17 (U5) steht „Leiste offen“ auf dem Server, nicht nur im Browser: der neue Kontext übernimmt sie;
                # schmal steht sie über der Liste
                small.wait_for_selector('#leadFacetsBtn[aria-expanded="true"]')
                self.assertTrue(small.is_visible('#leadFacets'))
                self.assertLess(small.locator('#leadFacets').bounding_box()['y'], small.locator('#leadTable').bounding_box()['y'])
                self.assertLessEqual(small.evaluate('document.documentElement.scrollWidth - innerWidth'), 0)
                self.assertEqual(page.errors + small.errors, [])
            finally:
                browser.close()

    def test_quick_view_beside_pipeline(self):
        for name in ('Alpha Fiktiv GmbH', 'Beta Fiktiv KG'):
            post(self.base, '/leads', {'company': name, 'stage': 'kontakt'})
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = self.page(browser)
                page.goto(self.base + '/#/firmen/pipeline')
                settle(page)
                btn = page.locator('#pipelineBoard [data-ll-peek]').first
                btn.focus()
                page.keyboard.press('Enter')
                page.locator('#leadPeek').wait_for(state='visible')
                self.assertEqual(page.evaluate('document.activeElement.id'), 'leadPeekTitle')
                self.assertIn('1 von 2', page.text_content('#leadPeek .ui-meta'))
                first = page.text_content('#leadPeekTitle')
                page.keyboard.press('ArrowDown')
                second = page.text_content('#leadPeekTitle')
                self.assertNotEqual(second, first)
                board = page.locator('#pipelineBoard').bounding_box()
                self.assertLessEqual(board['x'] + board['width'], page.locator('#leadPeek').bounding_box()['x'] + 1, 'Pipeline rückt zur Seite')
                page.keyboard.press('Escape')
                self.assertFalse(page.is_visible('#leadPeek'))
                self.assertEqual(page.evaluate('document.activeElement.dataset.llPeek'), page.evaluate('n => String(leads.find(l => l.company === n).id)', second), 'Fokus an die Karte der zuletzt gezeigten Firma')
                page.locator('#pipelineBoard [data-ll-peek]').first.click()
                page.click('[data-ll-peek-open]')
                page.wait_for_selector('#modal:not(.hidden)')
                self.assertIn('/firmen/akte/', page.url)
                self.assertEqual(page.errors, [])
            finally:
                browser.close()

    def test_loading_can_be_cancelled(self):
        post(self.base, '/leads', {'company': 'Alpha Fiktiv GmbH'})
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = self.page(browser)
                page.goto(self.base + '/#/firmen')
                settle(page)
                page.evaluate('''() => { const f = window.fetch; window.fetch = (u, o) => !String(u).endsWith('/api/leads') ? f(u, o)
                    : new Promise((res, rej) => { const t = setTimeout(() => res(f(u, o)), 8000);
                        o?.signal?.addEventListener('abort', () => { clearTimeout(t); rej(new DOMException('abgebrochen', 'AbortError')); }); }); }''')
                page.evaluate('() => { uiStates.retry(); }')
                page.wait_for_selector('#viewLeads .ui-state.is-laden [data-ui-cancel]', timeout=3000)
                page.locator('#viewLeads [data-ui-cancel]').focus()
                page.keyboard.press('Enter')
                page.wait_for_function('() => !uiStates.busy', timeout=3000)
                self.assertEqual(page.evaluate('document.querySelector("#viewLeads .ui-state").dataset.uiState'), 'abgebrochen')
                self.assertEqual(page.locator('#leadRows tr[data-lead]').count(), 1, 'voriger Stand bleibt')
                self.assertEqual(page.errors, [])
            finally:
                browser.close()

    def test_wcag_checks_in_every_view(self):
        post(self.base, '/leads', {'company': 'Alpha Fiktiv GmbH', 'stage': 'kontakt', 'next_step': 'Anrufen', 'next_date': '2030-01-02'})
        problems = []
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                for width, mode in ((1280, 'light'), (390, 'light'), (1280, 'dark')):
                    page = self.page(browser, width)
                    page.goto(self.base + '/#/heute')
                    settle(page)
                    page.evaluate(f'document.documentElement.dataset.mode = "{mode}"')
                    for view in VIEWS:
                        page.evaluate(f'switchView("{view}")')
                        settle(page, 0.1)
                        page.keyboard.press('Shift')  # letzte Eingabe per Tastatur: :focus-visible gilt
                        found = page.evaluate(A11Y) + (page.evaluate(FOCUS) if mode == 'light' else [])
                        problems += [f'{width}/{mode} {view}: {p}' for p in found]
                    problems += [f'{width}/{mode}: Skriptfehler {e}' for e in page.errors]
                # Feldränder in allen Themes (die Randfarbe kommt aus dem Theme)
                page = self.page(browser)
                page.goto(self.base + '/#/heute')
                settle(page)
                for theme in ('klassisch', 'schiefer', 'sand', 'kontrast', 'professionell'):
                    for mode in ('light', 'dark'):
                        page.evaluate(f'document.documentElement.dataset.theme = "{theme}"; document.documentElement.dataset.mode = "{mode}"')
                        for view in ('dashboard', 'workspace', 'sichten', 'finder', 'leads', 'settings'):
                            page.evaluate(f'switchView("{view}")')
                            settle(page, 0.1)
                            problems += [f'{theme}/{mode} {view}: {p}' for p in page.evaluate(A11Y) if '1.4.11' in p]
            finally:
                browser.close()
        self.assertEqual(problems, [])

    def test_hostile_text_is_never_markup(self):
        lead = post(self.base, '/leads', {'company': HOSTILE, 'stage': 'kontakt', 'note': HOSTILE, 'next_step': HOSTILE, 'next_date': '2020-01-02',
                                          'signal_note': HOSTILE, 'location': HOSTILE, 'contact_role': HOSTILE})
        post(self.base, f'/leads/{lead["id"]}/chances', {'title': HOSTILE, 'next_step': HOSTILE, 'next_date': '2020-01-02'})
        post(self.base, '/tasks', {'title': HOSTILE, 'due_date': '2020-01-02', 'lead_id': lead['id']})
        post(self.base, '/lead-views', {'views': [{'name': HOSTILE[:40], 'preset': 'alle'}]}, method='PUT')
        urllib.request.urlopen(self.base + '/api/research/jobs').read()
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            conn.execute("INSERT INTO research_jobs(kind, label, status, total, done) VALUES ('report', ?, 'done', 1, 1)", (HOSTILE,))
            conn.commit()
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = self.page(browser)
                page.goto(self.base + '/#/heute')
                settle(page, 1)
                seen = []
                for view in VIEWS:
                    page.evaluate(f'switchView("{view}")')
                    settle(page, 0.2)
                    seen.append((view, page.evaluate(INJECTED)))
                page.evaluate('switchView("leads")')
                settle(page)
                page.locator('#leadRows [data-ll-peek]').first.click()  # Schnellansicht
                seen.append(('schnellansicht', page.evaluate(INJECTED)))
                page.keyboard.press('Escape')
                page.click('#ntOpen')  # Benachrichtigungen: Auftrag und Aufgabe mit feindlichem Titel
                page.wait_for_function('() => document.querySelector("#ntList").textContent.includes("onerror")', timeout=8000)
                seen.append(('benachrichtigungen', page.evaluate(INJECTED)))
                page.keyboard.press('Escape')
                page.keyboard.press('Control+k')  # Suche
                page.keyboard.type('img src')
                time.sleep(0.8)
                seen.append(('suche', page.evaluate(INJECTED)))
                page.keyboard.press('Escape')
                page.locator('#leadRows tr[data-lead]').first.click()  # Firmenakte
                page.wait_for_selector('#modal:not(.hidden)')
                settle(page, 0.5)
                seen.append(('akte', page.evaluate(INJECTED)))
                self.assertIn('onerror', page.text_content('#modalTitle') + page.text_content('#leadFile'), 'Text sichtbar, nicht ausgeführt')
                self.assertEqual([s for s in seen if s[1] != {'ran': 0, 'nodes': 0}], [])
                self.assertEqual(page.errors, [])
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
