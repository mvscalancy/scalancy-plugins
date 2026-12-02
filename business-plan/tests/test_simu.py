# Tests du simulateur : python3 -m unittest discover -s tests (depuis le dossier du plugin)
import datetime as dt, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
from simu import Registre, Simulateur, mois_axe, annuel, point_bas, premier_mois  # noqa: E402

MOIS = mois_axe(dt.date(2027, 1, 1), 24)


def registre():
    H = Registre()
    H.val('treso_depart', 'Trésorerie de départ', 300_000, '€', '[Données] banque au 31/12/2026', 'valide', 'Financement', None)
    H.val('ca_mois', 'CA mensuel de départ', 20_000, '€', '[Fondateurs] call du 01/12', 'valide', 'CA')
    H.val('croissance', 'Croissance mensuelle du CA', 0.05, '%', '[À valider] repère', 'a_valider', 'CA',
          reel={'12m': 0.03, '6m': 0.02, 'source': 'facturation'})
    H.val('charges_mois', 'Charges mensuelles', 45_000, '€', '[Données] FEC 6 mois', 'valide', 'Charges', optimiste_si='moins')
    H.val('levee', 'Levée', {'cible': 500_000, 'worst': 500_000}, '€', '[Toi] décidé', 'valide', 'Financement', None,
          intouchable=True)
    H.val('mois_levee', 'Mois de la levée', 9, 'index', '[Toi] décidé', 'valide', 'Financement', None)
    H.val('coef', 'Coefficient du scénario', {'cible': 1.0, 'worst': 0.6}, '', '[Méthode] scénario', 'valide', 'Scénarios', None)
    return H


def modele(P, sc):
    tr, ca, r = P['treso_depart'], P['ca_mois'], {'ca': [], 'ebitda': [], 'tresorerie': []}
    for i, _ in enumerate(MOIS):
        ca = ca * (1 + P['croissance'] * P['coef']) if i else ca
        eb = ca - P['charges_mois']
        tr += eb + (P['levee'] if i == P['mois_levee'] else 0)
        r['ca'].append(ca); r['ebitda'].append(eb); r['tresorerie'].append(tr)
    r['mois'] = MOIS
    return r


def sorties(r):
    pb, m = point_bas(r['tresorerie'], r['mois'])
    return {'CA 2027': annuel(r['ca'], r['mois'])[2027], 'Point bas': pb, 'Mois du point bas': m,
            'EBITDA positif dès': premier_mois(r['ebitda'], r['mois'])}


class TestOutils(unittest.TestCase):
    def test_axe_et_agregats(self):
        self.assertEqual(len(MOIS), 24)
        self.assertEqual(MOIS[0], dt.date(2027, 1, 31))
        self.assertEqual(MOIS[1], dt.date(2027, 2, 28))
        self.assertEqual(annuel([1] * 24, MOIS), {2027: 12, 2028: 12})
        self.assertEqual(annuel(list(range(24)), MOIS, 'fin'), {2027: 11, 2028: 23})
        self.assertEqual(point_bas([5, 2, 7], MOIS[:3]), (2, MOIS[1]))
        self.assertEqual(premier_mois([-1, 1, -1, 2, 3], MOIS[:5]), MOIS[3])
        self.assertIsNone(premier_mois([1, -1], MOIS[:2]))


class TestRegistre(unittest.TestCase):
    def test_etiquette_obligatoire(self):
        with self.assertRaises(AssertionError):
            Registre().val('x', 'X', 1, source='sans étiquette')

    def test_cle_unique(self):
        H = registre()
        with self.assertRaises(AssertionError):
            H.val('ca_mois', 'doublon', 1, source='[Toi]')

    def test_valeur_par_scenario(self):
        H = registre()
        self.assertEqual(H.valeur('coef', 'worst'), 0.6)
        self.assertEqual(H.valeur('ca_mois', 'worst'), 20_000)
        self.assertEqual(H.valeur('ca_mois', 'cible', {'ca_mois': 1}), 1)


class TestSimulateur(unittest.TestCase):
    def setUp(self):
        self.H = registre()
        self.S = Simulateur(modele, sorties, self.H, ('cible', 'worst'), resume=['Point bas', 'Mois du point bas'])
        self.S.regle('Matelas', lambda o, sc: o['Point bas'] >= 100_000, 'Point bas',
                     leviers=[('Lever 3 mois plus tôt', {'mois_levee': 6})])

    def test_resultats_deterministes(self):
        a, b = self.S.tableau(), self.S.tableau()
        self.assertEqual(a, b)
        self.assertLess(a['worst']['CA 2027'], a['cible']['CA 2027'])

    def test_levier_intouchable_refuse(self):
        with self.assertRaises(AssertionError):
            self.S.regle('X', lambda o, sc: True, 'Point bas', leviers=[('Lever plus', {'levee': 900_000})])

    def test_detection_des_sujets(self):
        familles = {s.famille for s in self.S.detecter(pivot='Point bas', cles=['croissance', 'charges_mois'])}
        self.assertIn('Garde-fou', familles)          # matelas KO
        self.assertIn('Écart au réel', familles)      # croissance 5 % face à 3 % mesurés
        for s in self.S.ouverts():
            self.assertEqual(len(s.chiffrage), len(s.options))
        q = self.S.questions(4)
        self.assertLessEqual(len(q), 4)
        self.assertTrue(all(2 <= len(x['options']) <= 4 for x in q))

    def test_decision_puis_gel(self):
        self.S.detecter(pivot='Point bas', top=0)
        while self.S.ouverts():
            s = self.S.ouverts()[0]
            self.S.decider(s.id, s.reco, par='Test')
            self.S.detecter(pivot='Point bas', top=0)
        self.assertEqual(self.H.h['croissance']['statut'], 'valide')
        self.assertTrue(self.H.h['croissance']['source'].startswith('[Toi]'))
        with tempfile.TemporaryDirectory() as d:
            ok, bloquants = self.S.gel(os.path.join(d, 'fiche_gel.md'))
            self.assertTrue(ok, bloquants)
            self.assertIn('prêt à produire : oui', open(os.path.join(d, 'fiche_gel.md'), encoding='utf-8').read())

    def test_gel_bloque_si_a_valider(self):
        ok, bloquants = self.S.gel()
        self.assertFalse(ok)
        self.assertTrue(any('croissance' in b for b in bloquants))


if __name__ == '__main__':
    unittest.main()
