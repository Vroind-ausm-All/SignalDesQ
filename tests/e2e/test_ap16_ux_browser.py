"""Browserprüfung 2.0.0-dev84 (AP16, UX I): Designsystem, Zustände je Ansicht, Schnellansicht, Tastatur.

- Schnellansicht (472 px) neben der Firmenliste: Leertaste oder Knopf öffnet, Pfeiltasten blättern, Escape schließt und gibt den
  Fokus an die Zeile zurück; Klick/Enter auf die Zeile öffnet wie bisher die Firmenakte; nur mit der Tastatur bis in die Akte.
- Zustände: laden, fehler (mit Wiederholen), teil, offline, rechte (403 für die Rolle Vertrieb), veraltet; leer zeigt die Ansicht.
- Alle 26 Ansichten (seit 2.0.0-dev86 mit Kontakte und Vergleich) bei 1280 und 390 px, hell und dunkel: kein seitliches Scrollen, keine sichtbare Schrift unter 11 px,
  Textkontrast nach WCAG 2.2 AA (aus den berechneten Farben), keine Skriptfehler, kein Fehlerzustand. Die übrigen vier Themes bei 1280 px.
Fiktive Firmen, keine Abrufe nach außen."""
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from sales_tool import auth
from sales_tool.model import connect, init_db
from sales_tool.server import make_handler

VIEWS = ('dashboard', 'tasks', 'workspace', 'sichten', 'finder', 'datacheck', 'center', 'research', 'scoring', 'signals', 'report',
         'leads', 'contacts', 'pipeline', 'compare', 'quality', 'quotes', 'orders', 'insights', 'accounting', 'expenses', 'revenue', 'tax', 'settings', 'studio',
         'playbook', 'workbench', 'signalmonitor', 'geo', 'watchlists', 'kpis')  # dev102 (U4): fünf Arbeitsansichten
PW = 'Fiktiv-Passwort-2026!x'

# Prüft die sichtbare Ansicht: seitliches Scrollen, Schrift unter 11 px, Kontrast (AA: 4,5:1, große Schrift 3:1). Ausgenommen sind
# inaktive Bedienelemente und als Zierde markierte Zeichen (aria-hidden) – wie in WCAG 1.4.3.
AUDIT = r'''() => {
  const lin = c => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  const parse = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).filter(Boolean).map(Number); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const L = c => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b);
  const blend = (t, b) => ({r: t.r * t.a + b.r * (1 - t.a), g: t.g * t.a + b.g * (1 - t.a), b: t.b * t.a + b.b * (1 - t.a), a: 1});
  function bg(el) {
    const layers = [];
    for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; } }
    let base = {r: 255, g: 255, b: 255, a: 1};
    for (const c of layers.reverse()) base = blend(c, base);
    return base;
  }
  const visible = e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && parseFloat(cs.opacity) > 0.1; };
  const out = {small: [], contrast: [], overflow: document.documentElement.scrollWidth - innerWidth};
  for (const e of document.querySelectorAll('body *')) {
    if (!e.closest('.content:not(.hidden), .sidebar, #leadPeek') || e.closest('.hidden, [hidden], [aria-hidden="true"], .ui-sr, script, style, option, svg')) continue;
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || !visible(e)) continue;
    const cs = getComputedStyle(e), fs = parseFloat(cs.fontSize);
    const label = `${e.tagName.toLowerCase()}.${String(e.className || '').trim().split(/\s+/)[0]} „${e.textContent.trim().slice(0, 30)}“`;
    if (fs < 11) out.small.push(`${label} ${fs}px`);
    if (e.disabled || e.closest('[disabled],[aria-disabled="true"]')) continue;
    const fg = parse(cs.color);
    if (!fg) continue;
    const b = bg(e), f = blend(fg, b);
    const ratio = (Math.max(L(f), L(b)) + 0.05) / (Math.min(L(f), L(b)) + 0.05);
    const large = fs >= 24 || (fs >= 18.66 && Number(cs.fontWeight) >= 700);
    if (ratio < (large ? 3 : 4.5)) out.contrast.push(`${label} ${ratio.toFixed(2)}`);
  }
  return out;
}'''
STATE = '() => { const e = document.querySelector(".content:not(.hidden) .ui-state"); return e ? e.dataset.uiState : null }'


def serve(db):
    server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f'http://127.0.0.1:{server.server_port}'


def post(base, path, body, method='POST'):
    req = urllib.request.Request(base + '/api' + path, method=method, headers={'Content-Type': 'application/json', 'Origin': base},
                                 data=json.dumps(body).encode())
    return json.loads(urllib.request.urlopen(req).read())


def launch(playwright):
    return playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)


def settle(page, seconds=0.3):
    page.wait_for_load_state('networkidle')
    time.sleep(seconds)  # Abfragen, die erst nach dem Laden starten, sollen mitzählen
    page.wait_for_function('() => window.uiStates && !uiStates.busy', timeout=15000)  # Ladezyklus ausgewertet


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap16BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'ux.sqlite3'
        with connect(self.db) as conn:
            init_db(conn)
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def seed(self):
        post(self.base, '/leads', {'company': 'Alpha Fiktiv GmbH', 'stage': 'kontakt', 'next_step': 'Unterlagen schicken',
                                   'next_date': '2030-01-02', 'note': 'Erfundene Notiz für die Schnellansicht.'})
        post(self.base, '/leads', {'company': 'Beta Fiktiv KG', 'stage': 'gesperrt'})
        post(self.base, '/leads', {'company': 'Gamma Fiktiv OHG', 'stage': 'recherche'})

    def test_quick_view_beside_list_and_keyboard_only_to_file(self):
        self.seed()
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                for width in (1280, 390):
                    with self.subTest(width=width):
                        page = browser.new_page(viewport={'width': width, 'height': 860})
                        errors = []
                        page.on('pageerror', lambda exc: errors.append(str(exc)))
                        page.goto(self.base + '/#/firmen')
                        settle(page)
                        rows = page.locator('#leadRows tr[data-lead]')
                        self.assertEqual(rows.count(), 3)
                        first = rows.first.text_content()
                        rows.first.focus()
                        page.keyboard.press(' ')
                        panel = page.locator('#leadPeek')
                        panel.wait_for(state='visible')
                        self.assertEqual(page.evaluate('document.activeElement.id'), 'leadPeekTitle')
                        self.assertEqual(page.get_attribute('#leadPeek', 'role'), 'dialog')
                        box = panel.bounding_box()
                        self.assertEqual(round(box['width']), min(472, width))
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth - innerWidth'), 0, 'kein seitliches Scrollen')
                        self.assertIn(page.text_content('#leadPeekTitle'), first)
                        if width == 1280:  # Liste rückt zur Seite und bleibt lesbar: Firma und Phase neben dem Panel
                            table = page.locator('#leadTable').bounding_box()
                            self.assertLessEqual(table['x'] + table['width'], box['x'])
                            self.assertTrue(page.locator('#leadRows tr[data-lead] td.ui-main').first.is_visible())
                        # Blättern mit Pfeiltasten in der Reihenfolge der Liste; gesperrte Firma sagt es deutlich
                        names = [page.text_content('#leadPeekTitle')]
                        for _ in range(2):
                            page.keyboard.press('ArrowDown')
                            names.append(page.text_content('#leadPeekTitle'))
                        self.assertEqual(len(set(names)), 3)
                        page.locator('#leadPeekTitle').focus()
                        while 'Beta Fiktiv KG' not in page.text_content('#leadPeekTitle'):
                            page.keyboard.press('ArrowUp')
                        self.assertIn('Keine Kontaktaufnahme', page.text_content('#leadPeek'))
                        # Escape: zu, Fokus auf der Zeile der zuletzt gezeigten Firma
                        page.keyboard.press('Escape')
                        panel.wait_for(state='hidden')
                        self.assertIn('Beta Fiktiv KG', page.evaluate('document.activeElement.closest("tr")?.textContent || ""'))
                        # Nur Tastatur bis in die Akte: Leertaste → Tab bis „Akte öffnen“ → Enter
                        page.keyboard.press(' ')
                        panel.wait_for(state='visible')
                        for _ in range(12):
                            page.keyboard.press('Tab')
                            if page.evaluate('document.activeElement.matches("[data-ll-peek-open]")'):
                                break
                        self.assertTrue(page.evaluate('document.activeElement.matches("[data-ll-peek-open]")'))
                        page.keyboard.press('Enter')
                        page.locator('#leadTabs').wait_for(state='visible')
                        self.assertEqual(page.text_content('#modalTitle'), 'Beta Fiktiv KG')
                        self.assertFalse(panel.is_visible())
                        page.goto(self.base + '/#/firmen')
                        settle(page)
                        # Knopf am Zeilenende öffnet die Schnellansicht, nicht die Akte; Klick auf die Zeile öffnet weiter die Akte
                        page.locator('#leadRows [data-ll-peek]').nth(2).click()
                        panel.wait_for(state='visible')
                        self.assertFalse(page.locator('#modal').is_visible())
                        page.locator('[data-ll-peek-close]').click()
                        panel.wait_for(state='hidden')
                        rows.nth(1).click()
                        page.locator('#leadTabs').wait_for(state='visible')
                        self.assertEqual(errors, [])
                        page.close()
            finally:
                browser.close()

    def test_states_loading_error_partial_offline_stale(self):
        post(self.base, '/leads', {'company': 'Alpha Fiktiv GmbH'})
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = browser.new_page(viewport={'width': 1280, 'height': 860})
                errors = []
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                # Fehler: Hauptdaten der Firmenliste scheitern → Fehlerzustand mit Wiederholen; danach geladen
                page.route('**/api/leads', lambda r: r.fulfill(status=500, content_type='application/json', body='{"error":"Probefehler"}'))
                page.goto(self.base + '/#/firmen')
                settle(page)
                self.assertEqual(page.evaluate(STATE), 'fehler')
                self.assertEqual(page.get_attribute('#viewLeads .ui-state', 'role'), 'alert')
                self.assertIn('Probefehler', page.text_content('#viewLeads .ui-state'))
                page.unroute('**/api/leads')
                page.locator('#viewLeads [data-ui-retry]').focus()
                page.keyboard.press('Enter')
                settle(page)
                self.assertIsNone(page.evaluate(STATE))
                self.assertEqual(page.locator('#leadRows tr[data-lead]').count(), 1)
                # Teil: Nebendaten scheitern, die Liste steht
                page.route('**/api/tasks', lambda r: r.fulfill(status=500, content_type='application/json', body='{"error":"Probe"}'))
                page.evaluate('() => { uiStates.retry(); }')
                settle(page)
                self.assertEqual(page.evaluate(STATE), 'teil')
                self.assertEqual(page.locator('#leadRows tr[data-lead]').count(), 1)
                page.unroute('**/api/tasks')
                # Offline: Netzfehler; Wiederholen nach der Unterbrechung lädt neu
                page.route('**/api/**', lambda r: r.abort('failed'))
                page.evaluate('() => { uiStates.retry(); }')
                settle(page, 1)
                self.assertEqual(page.evaluate(STATE), 'offline')
                self.assertIn('Keine Verbindung', page.text_content('#viewLeads .ui-state'))
                page.unroute('**/api/**')
                page.locator('#viewLeads [data-ui-retry]').click()
                settle(page)
                self.assertIsNone(page.evaluate(STATE))
                # Laden: erst nach 400 ms sichtbar, mit aria-busy
                page.evaluate('''() => { const f = window.fetch; window.fetch = (u, o) => String(u).endsWith('/api/leads')
                    ? new Promise(r => setTimeout(() => r(f(u, o)), 1500)) : f(u, o); }''')
                page.evaluate('() => { uiStates.retry(); }')
                page.wait_for_function('() => document.querySelector("#viewLeads .ui-state.is-laden")', timeout=1400)
                self.assertEqual(page.get_attribute('#viewLeads', 'aria-busy'), 'true')
                page.wait_for_function('() => !document.querySelector("#viewLeads .ui-state")', timeout=5000)
                self.assertEqual(page.get_attribute('#viewLeads', 'aria-busy'), 'false')
                # Veraltet: Stand älter als 10 Minuten → Uhrzeit und „Aktualisieren“
                page.evaluate('() => uiStates.ageView("leads", 11 * 60 * 1000)')
                self.assertEqual(page.evaluate(STATE), 'veraltet')
                self.assertIn('vor 11 Minuten', page.text_content('#viewLeads .ui-state'))
                page.locator('#viewLeads [data-ui-retry]').click()
                settle(page, 2)
                self.assertIsNone(page.evaluate(STATE))
                # Leer: die Ansicht sagt selbst, warum und was als Nächstes geht (kein Zustandsstreifen)
                page.evaluate('() => switchView("pipeline")')
                settle(page)
                self.assertIsNone(page.evaluate(STATE))
                self.assertIn('Noch keine Firma', page.text_content('#viewPipeline'))
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_rights_state_for_sales_role(self):
        with connect(self.db) as conn:
            auth.init_auth(conn)
            admin = auth.setup_admin(conn, {'username': 'anna.admin', 'password': PW})
            auth.set_auth_required(conn, {'auth_required': True}, dict(admin))
            user = auth.create_user(conn, {'username': 'max.muster', 'password': PW, 'role': 'vertrieb'}, dict(admin))
            token = auth.create_session(conn, user['id'])
            conn.commit()
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                context = browser.new_context(viewport={'width': 1280, 'height': 860})
                context.add_cookies([{'name': auth.COOKIE, 'value': token, 'url': self.base}])
                page = context.new_page()
                page.goto(self.base + '/#/firmen')
                settle(page)
                self.assertIsNone(page.evaluate(STATE), 'Start: 403 anderer Bereiche gehört nicht zur Firmenliste')
                page.goto(self.base + '/#/einstellungen')
                settle(page)
                self.assertEqual(page.evaluate(STATE), 'rechte')
                self.assertIn('Für deine Rolle nicht freigegeben', page.text_content('#viewSettings .ui-state'))
                self.assertEqual(page.locator('#viewSettings [data-ui-retry]').count(), 0, 'Wiederholen ändert an Rechten nichts')
            finally:
                browser.close()

    def test_every_view_width_font_contrast_and_states(self):
        self.seed()
        problems = []
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                runs = [('professionell', w, m) for w in (1280, 390) for m in ('light', 'dark')]
                runs += [(t, 1280, m) for t in ('klassisch', 'schiefer', 'sand', 'kontrast') for m in ('light', 'dark')]
                for theme, width, mode in runs:
                    post(self.base, '/ui/appearance', {'theme': theme, 'mode': 'system', 'density': 'normal'}, 'PUT')
                    page = browser.new_page(viewport={'width': width, 'height': 860}, color_scheme=mode)
                    errors = []
                    page.on('pageerror', lambda exc: errors.append(str(exc)))
                    page.goto(self.base + '/')
                    settle(page, 0.3)
                    for view in VIEWS:
                        page.evaluate(f'() => switchView("{view}")')
                        settle(page, 0.35)
                        audit = page.evaluate(AUDIT)
                        where = f'{theme}/{mode}/{width}px/{view}'
                        if audit['overflow'] > 0:
                            problems.append(f'{where}: seitliches Scrollen {audit["overflow"]} px')
                        problems += [f'{where}: Schrift {s}' for s in audit['small'][:3]]
                        problems += [f'{where}: Kontrast {c}' for c in audit['contrast'][:3]]
                        state = page.evaluate(STATE)
                        if state in ('fehler', 'teil', 'offline', 'rechte'):
                            problems.append(f'{where}: Zustand {state}')
                    problems += [f'{theme}/{mode}/{width}px: Skriptfehler {e}' for e in errors]
                    page.close()
            finally:
                browser.close()
        self.assertEqual(problems, [])


if __name__ == '__main__':
    unittest.main()
