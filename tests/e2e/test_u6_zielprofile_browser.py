"""Browserprüfung U6 (2.0.0-dev103): zweites Zielprofil anlegen, aktiv schalten, Passung je Profil in der Firmenakte,
Profil löschen. Lokale, fiktive Testdaten; keine Netzabfragen."""
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from sales_tool import qualification as q
from sales_tool.model import connect, init_db
from sales_tool.server import make_handler

PROFILE = {'name': 'Handwerk Stuttgart', 'industries': ['elektro'], 'excluded_industries': [], 'employees_min': 1, 'employees_max': 30,
           'home': '70173', 'radius_km': 30, 'min_order_eur': 1500, 'weekly_hours': 30, 'prefer_owner_led': True,
           'max_attempts': 3, 'retry_days': 2, 'park_days': 90}


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class ZielprofileBrowserTests(unittest.TestCase):
    def test_second_profile_switch_and_fit_per_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'u6.sqlite3'
            with connect(db) as conn:
                init_db(conn)
                q.save(conn, dict(PROFILE))
                conn.execute("""INSERT INTO leads(company, location, employees, legal_form, zip, city)
                                VALUES ('Elektro Fiktiv e.K.', '70173 Stuttgart', 6, 'e.K.', '70173', 'Stuttgart')""")
                conn.commit()
            server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                    try:
                        for width in (1280, 390):
                            page = browser.new_page(viewport={'width': width, 'height': 900})
                            errors = []
                            page.on('pageerror', lambda exc: errors.append(str(exc)))
                            page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                            page.goto(f'http://127.0.0.1:{server.server_port}/#/einstellungen?abschnitt=zielkunden')
                            sel = page.locator('#tpActive')
                            sel.wait_for(timeout=15000)
                            page.wait_for_function("() => document.querySelectorAll('#tpActive option').length >= 1", timeout=15000)
                            if width == 1280:
                                # Neues Profil: Name leeren, neuen Namen speichern → zweites Profil, aktiv
                                page.locator('#tpNew').click()
                                form = page.locator('#targetProfileForm')
                                self.assertEqual(form.locator('input[name="name"]').input_value(), '')
                                form.locator('input[name="name"]').fill('Praxen Hamburg')
                                form.locator('input[name="home"]').fill('20095')
                                form.locator('summary').click()
                                page.locator('#targetIndustries [data-tp="elektro"]').select_option('aus')
                                form.locator('button[type="submit"]').click()
                                page.wait_for_function("() => document.querySelectorAll('#tpActive option').length === 2", timeout=15000)
                                self.assertEqual(sel.input_value(), 'Praxen Hamburg')
                                # zurück auf das erste Profil
                                sel.select_option('Handwerk Stuttgart')
                                page.wait_for_function("""async () => (await (await fetch('/api/profile/targets')).json()).active === 'Handwerk Stuttgart'""",
                                                       timeout=15000)
                            self.assertFalse(page.locator('#tpDelete').is_hidden())
                            overflow = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                            self.assertLessEqual(overflow, 0, f'waagrechter Überlauf bei {width}px')

                            # Firmenakte: Passung je Zielprofil
                            page.goto(f'http://127.0.0.1:{server.server_port}/#/firmen')
                            row = page.locator('#leadRows tr', has_text='Elektro Fiktiv')
                            row.wait_for(timeout=15000)
                            row.click()
                            page.locator('#lfFit > summary').click()
                            fits = page.locator('#lfAssessment .as-profiles')
                            fits.wait_for(timeout=15000)
                            text = fits.inner_text()
                            self.assertIn('Handwerk Stuttgart', text)
                            self.assertIn('(aktiv)', text)
                            self.assertIn('Praxen Hamburg', text)
                            self.assertEqual(fits.locator('li', has_text='Handwerk Stuttgart').locator('.as-grade').inner_text(), 'A')
                            self.assertEqual(fits.locator('li', has_text='Praxen Hamburg').locator('.as-grade').inner_text(), '✕')
                            self.assertEqual(errors, [])
                            page.close()

                        # Löschen über den Dialog (nie das aktive Profil)
                        page = browser.new_page(viewport={'width': 1280, 'height': 900})
                        page.goto(f'http://127.0.0.1:{server.server_port}/#/einstellungen?abschnitt=zielkunden')
                        page.locator('#tpDelete').click()
                        dlg = page.locator('#tpDeleteDialog')
                        self.assertEqual(dlg.locator('select').input_value(), 'Praxen Hamburg')
                        dlg.locator('button[value="ja"]').click()
                        page.wait_for_function("() => document.querySelectorAll('#tpActive option').length === 1", timeout=15000)
                        self.assertTrue(page.locator('#tpDelete').is_hidden())
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()
