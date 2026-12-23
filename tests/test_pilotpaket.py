"""Pilotpaket (2.0.0-dev107, R5.2): vollständig, nur erfundene Daten, Karten verraten keine Bezeichnungen, Starter je Person getrennt."""
import contextlib
import re
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import pilotpaket  # noqa: E402


class PilotPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.zip = zipfile.ZipFile(pilotpaket.bauen(cls.tmp.name))
        cls.base = cls.zip.namelist()[0].split('/')[0] + '/'

    @classmethod
    def tearDownClass(cls):
        cls.zip.close()
        cls.tmp.cleanup()

    def text(self, name):
        return self.zip.read(self.base + name).decode('utf-8')

    def test_package_is_complete_and_sessions_are_separate(self):
        names = {n[len(self.base):] for n in self.zip.namelist()}
        self.assertTrue({'1_Leitfaden.html', '2_Aufgabenkarten.html', '3_Beobachtungsbogen.html', 'Programm/SignalDesk_offline_starten.bat',
                         'Programm/SignalDesk_starten.command', 'Programm/sales_tool/bootstrap.py'} <= names)
        ports = set()
        for nr in range(6):
            bat, sh = self.text(f'P{nr}_starten.bat'), self.text(f'P{nr}_starten.command')
            self.assertEqual(bat.count('\n'), bat.count('\r\n'), 'Windows-Zeilenenden')
            self.assertNotIn('\r', sh)
            for t in (bat, sh):
                self.assertIn(f'P{nr}.sqlite3', t)
                self.assertIn('--no-shortcut', t)
                self.assertRegex(t, 'offline')
            ports.add(re.search(r'--port (\d+)', bat).group(1))
            self.assertIn(f'Sitzungen/P{nr}.sqlite3', names)
            self.assertTrue(self.zip.getinfo(f'{self.base}P{nr}_starten.command').external_attr >> 16 & 0o100, 'ausführbar')
        self.assertEqual(len(ports), 6)

    def test_data_is_invented_and_lock_is_set(self):
        db = Path(self.tmp.name) / 'p.sqlite3'
        db.write_bytes(self.zip.read(self.base + 'Sitzungen/P1.sqlite3'))
        with contextlib.closing(sqlite3.connect(db)) as c:
            leads = c.execute('SELECT company, website, business_phone, permission, stage FROM leads').fetchall()
            self.assertEqual(c.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0, 'niemand vorab übernommen')
            self.assertGreater(c.execute('SELECT COUNT(*) FROM suppression_list').fetchone()[0], 0)
        self.assertEqual(len(leads), 23)
        for company, website, phone, _permission, _stage in leads:
            self.assertIn('Fiktiv', company)
            self.assertTrue(website.endswith('.example'), website)
            self.assertRegex(phone or '', r'^(\+49 \d+ 0000\d{3})?$')
        locked = [r for r in leads if r[0] == pilotpaket.daten.GESPERRT]
        self.assertEqual(locked[0][3:], ('nicht_kontaktieren', 'gesperrt'))

    def test_cards_do_not_give_the_answer_away(self):
        cards = self.text('2_Aufgabenkarten.html')
        self.assertEqual(cards.count('class="blatt"'), len(pilotpaket.AUFGABEN))
        for word in ('Chance', 'Bedarf', 'Kandidat', 'übernehmen', 'Kontaktsperre', 'gesperrt', 'Hypothese', 'bestätigt', 'Buying', 'Akte',
                     'Impressum', 'Anna Probe', pilotpaket.daten.ZIEL, pilotpaket.daten.TELEFON):
            self.assertNotIn(word.lower(), cards.lower())
        guide = self.text('1_Leitfaden.html')
        self.assertNotIn('{{', guide)
        for task in pilotpaket.AUFGABEN:
            self.assertIn(pilotpaket.html.escape(task['weg']), guide)

    def test_never_writes_into_the_repository(self):
        with self.assertRaises(SystemExit):
            pilotpaket.bauen(ROOT / 'dist')

    def test_pages_load_nothing_from_outside(self):
        for name in ('1_Leitfaden.html', '2_Aufgabenkarten.html', '3_Beobachtungsbogen.html'):
            self.assertNotRegex(self.text(name), r'https?://|src=|fetch\(|XMLHttpRequest|sendBeacon')


if __name__ == '__main__':
    unittest.main()
