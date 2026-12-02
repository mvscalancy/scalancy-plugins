# Tests du moteur Excel : python3 -m unittest discover -s tests (depuis le dossier du plugin)
# Le recalcul par LibreOffice est testé seulement s'il est installé.
import datetime as dt, glob, os, shutil, subprocess, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import engine  # noqa: E402
from engine import Axis, Hyp, TS, new_wb, aggregator_row, check_sheet, journal_sheet, readme_sheet, finalize  # noqa: E402
from openpyxl import load_workbook  # noqa: E402


def fabriquer(path):
    engine.NO_NOTE.clear()
    ax = Axis(dt.date(2027, 1, 1), 24)
    wb = new_wb()
    H = Hyp(wb, 'Test · Hypothèses')
    H.section('Départ')
    H.val('start', 'Date de départ', dt.date(2027, 1, 1), '', '[Toi] test', fmt='dd/mm/yyyy')
    H.val('ca0', 'CA du premier mois', 10_000, '€', '[Toi] test')
    H.val('g', 'Croissance mensuelle', 0.1, '%', '[Toi] test', fmt='0.0%')
    ca = TS(wb, ax, 'CA', 'Test · CA', H.ref('start'))
    ca.section('Chiffre d\'affaires')
    ca.row('ca', 'PLFRCAR', 'na', 'CA récurrent', '€',
           lambda c, p, i: H.ref('ca0') if p is None else f'{p}{{r}}*(1+{H.ref("g")})'.replace('{r}', str(ca.r)),
           note='CA du mois précédent × (1 + croissance).')
    ca.control(1, 'CA négatif', lambda c, p, i: f'MIN(0,{c}{ca.R("ca")})')
    pl = TS(wb, ax, 'P&L', 'Test · P&L', H.ref('start'))
    pl.section('P&L')
    aggregator_row(pl, 'ca', 'CA', 'PLFRCAR', 'na', 'CA récurrent')
    check_sheet(wb, 'Test · Check', ['CA', 'P&L'])
    journal_sheet(wb, 'Test · Journal', [('CA', 'Croissance', '10 %', '[Toi]', 'test', 'CA', 'Validé')], '02/12/2026')
    readme_sheet(wb, [('Test', 'title')])
    finalize(wb, path)
    return ax


class TestEngine(unittest.TestCase):
    def test_structure(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bp.xlsx')
            ax = fabriquer(p)
            self.assertEqual(engine.NO_NOTE, {})
            wb = load_workbook(p)
            self.assertEqual(wb.sheetnames[:4], ['Lisez-moi', 'Journal des choix', 'Check', 'P&L'])
            self.assertIn('h_ca0', wb.defined_names)
            ws = wb['CA']
            r = 13
            self.assertEqual(ws.cell(r, ax.MC[0]).value, '=h_ca0')
            self.assertTrue(str(ws.cell(r, ax.FY[0]).value).startswith('=SUMPRODUCT('))
            self.assertTrue(str(wb['P&L'].cell(13, ax.MC[0]).value).startswith('=SUMIFS('))
            self.assertEqual(wb['Journal des choix'].cell(5, 9).value, engine.VALIDE_PAR)

    @unittest.skipUnless(shutil.which('soffice'), 'LibreOffice absent')
    def test_recalcul(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bp.xlsx')
            ax = fabriquer(p)
            out = os.path.join(d, 'out')
            subprocess.run(['soffice', '--headless', '--calc', '--convert-to', 'xlsx', '--outdir', out, p],
                           check=True, capture_output=True, timeout=180)
            wb = load_workbook(glob.glob(os.path.join(out, '*.xlsx'))[0], data_only=True)
            ca = [wb['CA'].cell(13, c).value for c in ax.MC]
            self.assertAlmostEqual(ca[0], 10_000)
            self.assertAlmostEqual(ca[11], 10_000 * 1.1 ** 11, places=2)
            self.assertAlmostEqual(wb['CA'].cell(13, ax.FY[0]).value, sum(ca[:12]), places=2)
            self.assertAlmostEqual(wb['P&L'].cell(13, ax.FY[1]).value, sum(ca[12:]), places=2)
            self.assertEqual(wb['Check'].cell(7, 4).value, 'OK')


if __name__ == '__main__':
    unittest.main()
