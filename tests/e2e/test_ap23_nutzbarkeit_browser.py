"""Browserprüfung 2.0.0-dev105 (AP23–AP26): Bleibt die Oberfläche mit 120 Firmen benutzbar?

- Kontakt & Termine: das Gesprächsformular beginnt auf dem ersten Bildschirm, Vorschläge kommen danach und in Schritten.
- Recherche und Datenpflege wachsen nicht mit der Zahl der Firmen; „Weitere … anzeigen“ nennt die Gesamtzahl, die Suche findet alles.
- Kein Eingabefeld und kein Knopf in roher Browser-Gestaltung, kein Text läuft in die Nachbarspalte (alle Ansichten, 1280 px).
- Erster Start: „Erste Schritte“ ist offen, solange keine Firma da ist; danach zu. Kein Hauptknopf für null Berichte.
Fiktive Firmen, keine Abrufe nach außen."""
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import VIEWS, launch, serve, settle, sync_playwright

from sales_tool.model import connect, init_db

NAMES = ('Nordlicht', 'Birkenhof', 'Kastanie', 'Rheinblick', 'Sonnental', 'Eichwald', 'Talquell', 'Morgenrot', 'Silberbach', 'Hafenkante')
TRADES = ('Elektro', 'Malerei', 'Praxis', 'Tischlerei', 'Gartenbau', 'Metallbau')
STAGES = ('recherche', 'qualifiziert', 'kontakt', 'antwort', 'termin', 'angebot')
N = 120
TOP = 's => Math.round(document.querySelector(s).getBoundingClientRect().top + scrollY)'
HEIGHT = '() => document.querySelector(".content:not(.hidden)").getBoundingClientRect().height'
# rohe Browser-Gestaltung erkennt man am Rahmen inset/outset; Überlauf: Text einer Zelle ragt über die Zelle hinaus und wird nicht abgeschnitten
RAW = r'''() => {
  const root = document.querySelector('.content:not(.hidden)'), seen = e => e.offsetParent !== null && e.getBoundingClientRect().height > 0;
  const raw = [...root.querySelectorAll('button,select,textarea,input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=file]):not([type=hidden])')]
    .filter(seen).filter(e => ['inset', 'outset'].includes(getComputedStyle(e).borderTopStyle)).map(e => 'roh: ' + (e.id || e.name || e.textContent.trim().slice(0, 30)));
  const over = [];
  for (const cell of root.querySelectorAll('td')) {
    if (!seen(cell) || getComputedStyle(cell).overflowX !== 'visible') continue;
    for (const e of cell.querySelectorAll('b,small,span')) {
      let clipped = false;
      for (let p = e; p !== cell; p = p.parentElement) clipped = clipped || getComputedStyle(p).overflowX !== 'visible';
      const r = document.createRange(); r.selectNodeContents(e);
      if (!clipped && seen(e) && r.getBoundingClientRect().right > cell.getBoundingClientRect().right + 6) over.push('Überlauf: ' + e.textContent.trim().slice(0, 30));
    }
  }
  return [...new Set([...raw, ...over])];
}'''


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class UsabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'n.sqlite3'
        with connect(self.db) as conn:
            init_db(conn)
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def seed(self):
        with connect(self.db) as conn:
            for i in range(N):
                conn.execute('INSERT INTO leads(company,website,stage,city,zip,industry,next_step,next_date) VALUES (?,?,?,?,?,?,?,?)',
                             (f'{NAMES[i % 10]} {TRADES[i // 10 % 6]} {i:03d} Fiktiv GmbH', f'https://f{i}.example' if i % 4 else '', STAGES[i % 6],
                              'Köln', '50667', TRADES[i // 10 % 6], 'Rückruf' if i % 5 == 0 else '', '2026-01-02' if i % 5 == 0 else ''))
            for i in range(20):  # doppelte Firmen: gleiche Website, ähnlicher Name
                conn.execute("INSERT INTO leads(company,website,stage) VALUES (?,?,'recherche')", (f'Doppel {i:02d} Fiktiv GmbH', f'https://doppel{i}.example'))
                conn.execute("INSERT INTO leads(company,website,stage) VALUES (?,?,'recherche')", (f'Doppel {i:02d} Fiktiv', f'https://doppel{i}.example'))
            conn.commit()

    def open(self, page, path):
        page.goto(self.base + '/#/' + path)
        settle(page, 0.2)

    def test_long_lists_stay_short_and_work_comes_first(self):
        self.seed()
        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            self.open(page, 'heute/kontakt-termine')
            self.assertLess(page.evaluate(TOP, '#wsCallForm'), 800, 'Gesprächsformular beginnt auf dem ersten Bildschirm')
            self.assertLess(page.evaluate(TOP, '#wsMeetingForm'), page.evaluate(TOP, '#suggestions'), 'Vorschläge nach den Formularen')
            sugg = page.locator('#siDaySuggestions .si-suggest')
            self.assertEqual(sugg.count(), 5)
            page.locator('[data-ui-more="vorschlaege"]').click()
            self.assertEqual(sugg.count(), 10)
            self.assertEqual(page.evaluate('() => document.activeElement.dataset.uiMore'), 'vorschlaege', 'Tastatur: Fokus bleibt am Knopf')
            self.assertEqual(page.text_content('#wsDue'), str(N // 5))

            # Freigaben: offene zuerst, zu fünft; eine angefangene Rechtsgrundlage bleibt beim Nachladen stehen
            with connect(self.db) as conn:
                for i in range(8):
                    conn.execute("INSERT INTO tasks(lead_id,title,due_date,permission_status,channel) VALUES (1,?,'2099-01-02',?,'telefon')",
                                 (f'Kontaktaktion {i}', 'freigegeben' if i < 2 else 'zu_pruefen'))
                conn.commit()
            page.reload()
            settle(page, 0.2)
            forms = page.locator('#siPermissions form')
            self.assertEqual(forms.count(), 5)
            forms.nth(1).locator('[name=basis]').fill('Rückruf erbeten am 02.12.2026')
            page.locator('[data-ui-more="freigaben"]').click()
            self.assertEqual((forms.count(), page.locator('#siPermissions .si-permitem').count()), (6, 8))
            self.assertEqual(forms.nth(1).locator('[name=basis]').input_value(), 'Rückruf erbeten am 02.12.2026')
            self.assertEqual(forms.nth(0).locator('[name=basis]').input_value(), '')

            self.open(page, 'finden/recherche')
            rows = page.locator('#rcRows tr')
            self.assertEqual(rows.count(), 25)
            self.assertIn(f'25 von {N + 40}', page.inner_text('#rcMore'))
            page.locator('#rcAll').check()
            self.assertEqual(page.inner_text('#rcSelInfo'), '25 ausgewählt', 'nur angezeigte Firmen werden ausgewählt')
            page.locator('[data-ui-more="center"]').click()
            self.assertEqual(rows.count(), 50)
            self.assertEqual(page.inner_text('#rcSelInfo'), '25 ausgewählt', 'Nachladen ändert die Auswahl nicht')
            self.assertFalse(page.locator('#rcAll').is_checked())
            page.fill('#rcSearch', 'Hafenkante Metallbau')  # weit hinten in der Liste: Suche geht über alle, nicht nur die gezeigten
            self.assertEqual(rows.count(), 2)
            self.assertEqual(page.inner_text('#rcMore'), '')
            page.fill('#rcSearch', '')
            self.assertEqual(rows.count(), 25, 'nach neuer Suche wieder von vorn')
            page.select_option('#rcFilter', 'closed')
            page.wait_for_function('() => window.uiStates && !uiStates.busy')
            self.assertEqual(rows.count(), 25)

            self.open(page, 'firmen/datenpflege')
            page.locator('#qDups .q-dup').first.wait_for()
            self.assertEqual(page.locator('#qDups .q-dup').count(), 10)
            self.assertLess(page.evaluate(HEIGHT), 5000)
            page.locator('[data-ui-more="dups"]').click()
            pair = page.locator('#qDups .q-dup').nth(12)  # Knöpfe nachgeladener Paare treffen das richtige Paar
            name = pair.locator('.q-dup-side b').first.inner_text()
            pair.locator('[data-q-notdup]').click()
            page.wait_for_function('n => ![...document.querySelectorAll("#qDups .q-dup-side b")].some(b => b.innerText === n)', arg=name)
            self.assertEqual(errors, [])
            browser.close()

    def test_no_raw_controls_and_no_overlap_in_any_view(self):
        self.seed()
        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            self.open(page, 'heute')
            bad = {}
            for view in VIEWS:
                page.evaluate('v => switchView(v)', view)
                settle(page, 0.1)
                found = page.evaluate(RAW)
                if found:
                    bad[view] = found[:4]
            browser.close()
            self.assertEqual(bad, {})

    def test_first_start_opens_first_steps_and_no_button_for_nothing(self):
        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            self.open(page, 'heute')
            box = page.locator('#tdOnboarding')
            self.assertTrue(page.locator('#tdOnbList li').first.is_visible())
            box.locator('summary').click()  # zugeklappt bleibt zugeklappt, auch wenn die Übersicht neu lädt
            page.evaluate('() => switchView("tasks")')
            page.evaluate('() => switchView("dashboard")')
            settle(page)
            self.assertIsNone(box.get_attribute('open'))
            with connect(self.db) as conn:
                conn.execute("INSERT INTO leads(company,stage,next_step) VALUES ('Ohne Website Fiktiv GmbH','recherche','Impressum prüfen')")
                conn.commit()
            page.reload()
            settle(page)
            self.assertIsNone(box.get_attribute('open'), 'mit Firma steht „Als Nächstes“ im Mittelpunkt')
            self.open(page, 'heute/aufgaben')
            page.locator('#tk-recherche').wait_for()
            self.assertEqual(page.locator('[data-tk-bulk]').count(), 0, 'kein Hauptknopf für null Berichte')
            with connect(self.db) as conn:
                conn.execute("UPDATE leads SET website='https://eins.example'")
                conn.commit()
            page.reload()
            settle(page)
            self.assertIn('Firmen-Bericht für 1 Firma mit Website', page.inner_text('[data-tk-bulk]'))
            browser.close()


if __name__ == '__main__':
    unittest.main()
