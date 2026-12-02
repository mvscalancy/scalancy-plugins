# simu.py — simulateur générique du plugin Business plan guidé (méthode Scalancy) : cadrer et calibrer avant tout fichier Excel.
# H = Registre() ; H.val(...) ; S = Simulateur(modele, sorties, H, ('cible', 'worst')) ; S.regle(...)
# S.detecter() -> sujets ; S.questions(4) -> AskUserQuestion ; S.decider('S03', 1) ; S.gel('fiche_gel.md')
# modele(P, sc) -> dict de séries mensuelles ; P[clé] = valeur du scénario sc, surcharges comprises.
# sorties(r) -> dict des résultats clés (mêmes clés dans tous les scénarios).
import datetime as dt, json

ETIQ = ('[Données]', '[Fondateurs]', '[Toi]', '[Méthode]', '[Adapté]', '[Repère]', '[À valider]')
ORDRE = {'Cadrage': 0, 'Garde-fou': 1, 'Conflit de sources': 2, 'Écart au réel': 3, 'Sensibilité': 4, 'Choix à valider': 5}
COURT = {'Cadrage': 'Cadrage', 'Garde-fou': 'Seuil', 'Conflit de sources': 'Sources', 'Écart au réel': 'Réel',
         'Sensibilité': 'Sensib.', 'Choix à valider': 'Valider'}


def mois_axe(debut, n):
    out, y, m = [], debut.year, debut.month
    for _ in range(n):
        nx = dt.date(y + (m == 12), m % 12 + 1, 1)
        out.append(nx - dt.timedelta(days=1))
        y, m = nx.year, nx.month
    return out


def annuel(serie, mois, mode='somme'):
    """{année: somme} (flux) ou {année: dernier mois} (stock, mode='fin')."""
    out = {}
    for m, v in zip(mois, serie):
        out[m.year] = out.get(m.year, 0) + v if mode == 'somme' else v
    return out


def point_bas(serie, mois, depuis=None):
    return min(((v, m) for v, m in zip(serie, mois) if depuis is None or m >= depuis), key=lambda x: x[0])


def premier_mois(serie, mois, test=lambda v: v > 0):
    """Premier mois à partir duquel test(v) reste vrai jusqu'à la fin ; None sinon."""
    for i, m in enumerate(mois):
        if all(test(x) for x in serie[i:]):
            return m
    return None


def _f(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime('%m/%Y')
    if isinstance(v, dict):
        return '{' + ', '.join(f'{k}: {_f(x)}' for k, x in v.items()) + '}'
    if isinstance(v, (list, tuple)):
        return '[' + ' / '.join(_f(x) for x in v) + ']'
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return str(v)
    a = abs(v)
    s = f'{v / 1e6:.2f} M' if a >= 1e6 else f'{v / 1e3:.1f} k' if a >= 1e4 else f'{v:,.0f}' if a >= 100 else f'{v:.4g}'
    return s.replace(',', ' ').replace('.', ',')


def _varier(v, choc):
    """Valeurs basse et haute : ('rel', 0.2) = ±20 %, ('abs', x) = ±x (élément par élément), liste = alternatives."""
    if not (isinstance(choc, (tuple, list)) and len(choc) == 2 and choc[0] in ('rel', 'abs')):
        return list(choc)
    k, x = choc
    def ap(a, s):
        if isinstance(a, dict):
            return {c: ap(b, s) for c, b in a.items()}
        if isinstance(a, list):
            return [ap(b, s) for b in a]
        if isinstance(a, bool) or not isinstance(a, (int, float)):
            return a
        return a * (1 + s * x) if k == 'rel' else a + s * x
    return [ap(v, -1), ap(v, 1)]


class Registre:
    """Seule source des valeurs d'entrée : lue par le simulateur, puis par le générateur Excel."""

    def __init__(self):
        self.h, self.conflits = {}, []

    def val(self, cle, libelle, valeur, unite='', source='', statut='a_valider', chapitre='', choc=('rel', 0.2),
            reel=None, optimiste_si='plus', intouchable=False, type_suivi=None):
        """valeur : nombre, liste (années, segments) ou {scénario: valeur}.
        statut : valide | a_valider | defaut (choix de Claude jamais dit par l'utilisateur) | provisoire_accepte.
        choc : ('rel', 0.2), ('abs', x), liste d'alternatives, ou None (pas de sensibilité).
        reel : {'12m': x, '6m': y, 'source': '…'} ; optimiste_si : 'plus' (signatures, prix) ou 'moins' (coûts, délais).
        intouchable : décision ferme de l'utilisateur, jamais proposée comme levier."""
        assert cle not in self.h, f'clé en double : {cle}'
        assert statut in ('valide', 'a_valider', 'defaut', 'provisoire_accepte'), statut
        assert source.startswith(ETIQ), f'{cle} : la source commence par une étiquette d\'origine'
        self.h[cle] = dict(cle=cle, libelle=libelle, valeur=valeur, unite=unite, source=source, statut=statut,
                           chapitre=chapitre, choc=choc, reel=reel, optimiste_si=optimiste_si,
                           intouchable=intouchable, type_suivi=type_suivi)

    def conflit(self, cle, sources, note=''):
        """Sources en désaccord sur une même donnée : {libellé de la source: valeur}."""
        self.conflits.append(dict(cle=cle, sources=sources, note=note))

    def valeur(self, cle, sc, sur=None):
        v = sur[cle] if sur and cle in sur else self.h[cle]['valeur']
        return v[sc] if isinstance(v, dict) and sc in v else v

    def exporter(self, chemin):
        json.dump(dict(hypotheses=self.h, conflits=self.conflits), open(chemin, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1, default=str)


class _P:
    def __init__(self, H, sc, sur):
        self.H, self.sc, self.sur = H, sc, sur

    def __getitem__(self, cle):
        return self.H.valeur(cle, self.sc, self.sur)


class Sujet:
    def __init__(self, sid, famille, question, constat, options, cle, reco=0, impact=0.0):
        self.id, self.famille, self.question, self.constat, self.cle = sid, famille, question, constat, cle
        self.options = options  # [{'libelle', 'sur', 'note'}] ; l'option 0 laisse le modèle tel quel
        self.reco, self.impact, self.statut, self.decision, self.chiffrage = reco, impact, 'ouvert', None, []


class Simulateur:
    def __init__(self, modele, sorties, H, scenarios=('cible',), resume=None):
        self.modele, self.sorties, self.H, self.sc = modele, sorties, H, tuple(scenarios)
        self.resume = resume  # sorties montrées dans les options et les tableaux (défaut : toutes)
        self.regles, self.sujets, self.journal, self.ko_acceptes, self._c = [], [], [], set(), {}

    def run(self, sc, sur=None):
        k = (sc, json.dumps(sur or {}, sort_keys=True, default=str))
        if k not in self._c:
            self._c[k] = self.sorties(self.modele(_P(self.H, sc, sur), sc))
        return self._c[k]

    def tableau(self, sur=None):
        return {sc: self.run(sc, sur) for sc in self.sc}

    def regle(self, nom, test, sortie, scenarios=None, leviers=()):
        """Garde-fou : test(sorties, sc) -> bool. leviers : [(libellé, surcharges)] chiffrés si KO.
        Un levier ne touche jamais une hypothèse intouchable ; baisser un garde-fou n'est pas un levier."""
        for lib, sur in leviers:
            bad = [c for c in sur if self.H.h.get(c, {}).get('intouchable')]
            assert not bad, f'levier sur une hypothèse intouchable : {bad}'
        self.regles.append(dict(nom=nom, test=test, sortie=sortie, scenarios=scenarios or self.sc, leviers=leviers))

    def _ouvert(self, cle):
        return any(s.cle == cle and s.statut == 'ouvert' for s in self.sujets)

    def _sujet(self, famille, question, constat, options, cle, reco=0, impact=0.0):
        self.sujets.append(Sujet(f'S{len(self.sujets) + 1:02d}', famille, question, constat, options, cle, reco, impact))

    def ajouter(self, question, constat, options, cle, reco=0):
        """Sujet du catalogue de la méthode (livrables, définitions, scénarios…) : options = [(libellé, surcharges)],
        surcharges vides si le choix ne change aucun chiffre ; chiffré au prochain detecter()."""
        if not self._ouvert(cle):
            self._sujet('Cadrage', question, constat, [dict(libelle=l, sur=s, note='') for l, s in options], cle, reco)

    def detecter(self, pivot=None, top=8, cles=None):
        """Cinq détecteurs : garde-fous, conflits de sources, écarts au réel, sensibilités (top hypothèses du
        tornado sur la sortie pivot), choix par défaut ou à valider ; plus les sujets de cadrage ajoutés.
        Une clé = un seul sujet ouvert. Chaque option est chiffrée dans chaque scénario."""
        self._c = {}
        piv = pivot or (self.regles[0]['sortie'] if self.regles else None)
        base = self.tableau()
        for r in self.regles:
            for sc in r['scenarios']:
                k = r['nom'] + ' · ' + sc
                if not r['test'](base[sc], sc) and k not in self.ko_acceptes and not self._ouvert(k):
                    opts = [dict(libelle='Garder, Check KO assumé', sur={}, note='')]
                    opts += [dict(libelle=l, sur=s, note='') for l, s in r['leviers']]
                    self._sujet('Garde-fou', f'{r["nom"]} non tenu en {sc} : que fait-on ?',
                                f'{r["sortie"]} {_f(base[sc][r["sortie"]])}', opts, k, reco=1 if len(opts) > 1 else 0)
        for c in self.H.conflits:
            if not c.get('tranche') and not self._ouvert(c['cle']):
                self._sujet('Conflit de sources', f'{self.H.h[c["cle"]]["libelle"]} : quelle source fait foi ?',
                            ' ; '.join(f'{k} {_f(v)}' for k, v in c['sources'].items()) + (f' ({c["note"]})' if c['note'] else ''),
                            [dict(libelle=f'{k} : {_f(v)}', sur={c['cle']: v}, note='') for k, v in c['sources'].items()],
                            c['cle'])
        for h in self.H.h.values():
            r, v = h['reel'], h['valeur']
            if not r or h['intouchable'] or h['statut'] == 'valide' or not isinstance(v, (int, float)):
                continue
            ref = r.get('12m', r.get('6m'))
            if ref is None or self._ouvert(h['cle']):
                continue
            e = (v - ref) / abs(ref) if ref else (v > 0) - (v < 0)
            if (e if h['optimiste_si'] == 'plus' else -e) > 0.1:
                opts = [dict(libelle=f'Garder {_f(v)}', sur={}, note=h['source']),
                        dict(libelle=f'Réel 12 mois : {_f(ref)}', sur={h['cle']: ref}, note=r.get('source', ''))]
                if r.get('6m') not in (None, ref):
                    opts.append(dict(libelle=f'Réel 6 mois : {_f(r["6m"])}', sur={h['cle']: r['6m']}, note=r.get('source', '')))
                self._sujet('Écart au réel', f'{h["libelle"]} : le plan est au-dessus du réel, que retient-on ?',
                            f'plan {_f(v)} {h["unite"]} ; réel 12 mois {_f(ref)}' +
                            (f', 6 mois {_f(r["6m"])}' if r.get('6m') is not None else ''), opts, h['cle'])
        for cle, d, lo, hi in (self.tornado(piv, cles=cles) if piv else [])[:top]:
            h = self.H.h[cle]
            if h['statut'] != 'valide' and not self._ouvert(cle):
                self._sujet('Sensibilité', f'{h["libelle"]} pèse sur {piv} : on confirme {_f(h["valeur"])} ?',
                            f'choc → {piv} de {_f(lo)} à {_f(hi)} ; source {h["source"]}',
                            [dict(libelle=f'Confirmer {_f(h["valeur"])}', sur={}, note='')] +
                            [dict(libelle=f'Retenir {_f(x)}', sur={cle: x}, note='') for x in _varier(h['valeur'], h['choc'])],
                            cle, impact=d)
        for h in self.H.h.values():
            if h['statut'] in ('defaut', 'a_valider') and not self._ouvert(h['cle']):
                alt = _varier(h['valeur'], h['choc']) if h['choc'] else []
                self._sujet('Choix à valider', f'{h["libelle"]} : on valide {_f(h["valeur"])} ?',
                            ('choix par défaut de Claude' if h['statut'] == 'defaut' else 'à valider') + f' ; {h["source"]}',
                            [dict(libelle=f'Valider {_f(h["valeur"])}', sur={}, note='')] +
                            [dict(libelle=f'Retenir {_f(x)}', sur={h["cle"]: x}, note='') for x in alt], h['cle'])
        for s in self.ouverts():
            s.chiffrage = [self.tableau(o['sur']) for o in s.options]
            if piv and not s.impact:
                vs = [t[self.sc[0]][piv] for t in s.chiffrage if isinstance(t[self.sc[0]][piv], (int, float))]
                s.impact = max(vs) - min(vs) if vs else 0
        return self.ouverts()

    def ouverts(self):
        return sorted([s for s in self.sujets if s.statut == 'ouvert'], key=lambda s: (ORDRE[s.famille], -abs(s.impact)))

    def tornado(self, sortie, sc=None, cles=None):
        """[(clé, amplitude, bas, haut)] de la sortie, hypothèses non intouchables à choc défini, amplitude décroissante."""
        sc, out = sc or self.sc[0], []
        for cle, h in self.H.h.items():
            if h['intouchable'] or not h['choc'] or (cles and cle not in cles):
                continue
            vals = [self.run(sc, {cle: x})[sortie] for x in _varier(h['valeur'], h['choc'])]
            if all(isinstance(x, (int, float)) for x in vals):
                out.append((cle, max(vals) - min(vals), min(vals), max(vals)))
        return sorted(out, key=lambda x: -x[1])

    # ---------- restitution ----------
    def _txt(self, t):
        cles = self.resume or list(t[self.sc[0]].keys())
        return ' · '.join(f'{sc} : ' + ', '.join(f'{k} {_f(t[sc][k])}' for k in cles) for sc in self.sc)

    def rendu_sujets(self, tous=False):
        """Registre des arbitrages (markdown) : question, constat, options chiffrées, recommandation, statut."""
        L = ['| Sujet | Famille | Question | Constat | Options chiffrées | Reco | Statut |', '|---|---|---|---|---|---|---|']
        for s in (self.sujets if tous else self.ouverts()):
            opts = '<br>'.join(f'{i + 1}. {o["libelle"]} → {self._txt(t)}' for i, (o, t) in enumerate(zip(s.options, s.chiffrage)))
            st = 'ouvert' if s.statut == 'ouvert' else 'tranché : ' + s.options[s.decision]['libelle']
            L.append(f'| {s.id} | {s.famille} | {s.question} | {s.constat} | {opts} | {s.reco + 1} | {st} |')
        return '\n'.join(L)

    def questions(self, n=4):
        """Les n premiers sujets ouverts au format AskUserQuestion, option recommandée en premier."""
        out = []
        for s in self.ouverts()[:n]:
            idx = ([s.reco] + [i for i in range(len(s.options)) if i != s.reco])[:4]
            out.append(dict(question=f'{s.id} · {s.question} Constat : {s.constat}.', header=f'{s.id} {COURT[s.famille]}',
                            multiSelect=False, options=[dict(
                                label=s.options[i]['libelle'][:34] + (' (Recommandé)' if i == s.reco else ''),
                                description=self._txt(s.chiffrage[i]) + (f' — {s.options[i]["note"]}' if s.options[i]['note'] else ''))
                                for i in idx]))
        return out

    def comparer(self, variantes):
        """Boucle de calibration : [(libellé, surcharges)] -> tableau des sorties par scénario, plan actuel en tête."""
        cles = self.resume or list(self.run(self.sc[0]).keys())
        L = ['| Variante | Scénario | ' + ' | '.join(cles) + ' |', '|---|---|' + '---|' * len(cles)]
        for lib, sur in [('Plan actuel', {})] + list(variantes):
            L += [f'| {lib} | {sc} | ' + ' | '.join(_f(self.run(sc, sur)[k]) for k in cles) + ' |' for sc in self.sc]
        return '\n'.join(L)

    def face_au_reel(self, tol=0.1):
        """Hypothèses mesurables face au réel 12 et 6 mois : plus prudent, aligné ou au-dessus du réel."""
        L = ['| Hypothèse | Plan | Réel 12 mois | Réel 6 mois | Lecture | Source |', '|---|---|---|---|---|---|']
        for h in self.H.h.values():
            r, v = h['reel'], h['valeur']
            if not r or not isinstance(v, (int, float)):
                continue
            ref = r.get('12m', r.get('6m'))
            e = (v - ref) / abs(ref) if ref else (v > 0) - (v < 0)
            e = e if h['optimiste_si'] == 'plus' else -e
            lec = 'aligné' if abs(e) <= tol else 'au-dessus du réel' if e > 0 else 'plus prudent'
            L.append(f'| {h["libelle"]} | {_f(v)} {h["unite"]} | {_f(r.get("12m", "—"))} | {_f(r.get("6m", "—"))} | '
                     f'{lec} | {r.get("source", "")} |')
        return '\n'.join(L)

    # ---------- décisions et gel ----------
    def decider(self, sid, option, par='Utilisateur', date=None):
        """Reporte l'option retenue dans le registre (valeur, statut valide, source [Toi]) et au journal."""
        s, date = next(x for x in self.sujets if x.id == sid), date or dt.date.today().isoformat()
        o = s.options[option]
        for cle, v in o['sur'].items():
            h = self.H.h[cle]
            h['valeur'], h['statut'], h['source'] = v, 'valide', f'[Toi] {date} ({sid}) ; avant : {h["source"]}'
        if not o['sur'] and s.cle in self.H.h and self.H.h[s.cle]['statut'] != 'valide':
            h = self.H.h[s.cle]
            h['statut'], h['source'] = 'valide', f'[Toi] {date} ({sid}, confirmé) ; source : {h["source"]}'
        if s.famille == 'Garde-fou' and not o['sur']:
            self.ko_acceptes.add(s.cle)
        for c in self.H.conflits:
            if s.famille == 'Conflit de sources' and c['cle'] == s.cle:
                c['tranche'] = o['libelle']
        s.statut, s.decision, self._c = 'tranche', option, {}
        self.journal.append(dict(sujet=sid, famille=s.famille, question=s.question, constat=s.constat,
                                 choix=o['libelle'], par=par, date=date))

    def gel(self, chemin=None):
        """Prêt à produire si : aucun sujet ouvert, garde-fous tenus ou KO assumé par l'utilisateur, aucune valeur
        par défaut ou à valider. Écrit la fiche de gel et renvoie (prêt, bloquants)."""
        self._c, base = {}, self.tableau()
        bl = [f'{s.id} ouvert : {s.question}' for s in self.ouverts()]
        bl += [f'garde-fou {r["nom"]} KO en {sc}' for r in self.regles for sc in r['scenarios']
               if not r['test'](base[sc], sc) and r['nom'] + ' · ' + sc not in self.ko_acceptes]
        bl += [f'{h["cle"]} : {h["statut"]}' for h in self.H.h.values() if h['statut'] in ('defaut', 'a_valider')]
        if chemin:
            L = ['# Fiche de gel du cadrage', '', f'{dt.date.today().isoformat()} · prêt à produire : '
                 + ('oui' if not bl else 'non'), '']
            L += (['## Bloquants'] + [f'- {b}' for b in bl] + ['']) if bl else []
            L += ['## Résultats par scénario', '', '| Sortie | ' + ' | '.join(self.sc) + ' |', '|---|' + '---|' * len(self.sc)]
            L += [f'| {k} | ' + ' | '.join(_f(base[sc][k]) for sc in self.sc) + ' |' for k in base[self.sc[0]]]
            L += ['', '## Garde-fous', ''] + [f'- {r["nom"]} ({sc}) : ' + ('OK' if r['test'](base[sc], sc) else 'KO assumé')
                                             for r in self.regles for sc in r['scenarios']]
            L += ['', '## Hypothèses', '', '| Chapitre | Clé | Hypothèse | Valeur | Unité | Source | Statut |',
                  '|---|---|---|---|---|---|---|']
            L += [f'| {h["chapitre"]} | {h["cle"]} | {h["libelle"]} | {_f(h["valeur"])} | {h["unite"]} | {h["source"]} | '
                  f'{h["statut"]} |' for h in sorted(self.H.h.values(), key=lambda x: x['chapitre'])]
            L += ['', '## Arbitrages tranchés', ''] + [f'- {j["sujet"]} · {j["question"]} → **{j["choix"]}** ({j["par"]}, {j["date"]})'
                                                       for j in self.journal]
            open(chemin, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
        return not bl, bl
