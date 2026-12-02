---
name: simuler
description: "Simule tout le business plan en Python avant tout Excel : registre des hypothèses, sujets à trancher détectés et chiffrés dans chaque scénario, arbitrages validés par l'utilisateur, fiche de gel. À utiliser pendant la construction d'un BP lancée par « démarre mon business plan », ou quand l'utilisateur dit « simule le BP », « teste ce scénario », « qu'est-ce qui reste à trancher », « on gèle le BP »."
---

# Business plan guidé · cadrer par la simulation, avant tout Excel

Cette skill est l'étape entre les questions (`demarrer`, phases 0 à 7) et la fabrication (`fabriquer-excel`). Le BP entier tourne d'abord dans un simulateur Python : on y construit chaque chapitre, on y détecte ce qui reste à trancher, on y chiffre chaque option, et l'utilisateur décide sur des chiffres. L'Excel ne sort qu'au gel, en version définitive. 

Pourquoi : un BP qui part en Excel avec des sujets ouverts revient en dix versions. Chaque question tranchée sur le simulateur coûte une ligne de code ; tranchée sur un Excel livré, elle coûte une régénération, une relecture et une présentation à refaire.

## Le dossier `_simulation` (dans le dossier client)
- `simu.py` : le moteur générique, copié tel quel depuis `scripts/simu.py` du plugin (deux dossiers au-dessus du dossier de cette skill). Ne jamais le modifier pour un client : une brique propre au client va dans son modèle.
- `cadrage.md` : le cahier de cadrage (`demarrer`, phase 0) : livrables et lecteurs, décideurs, période, point de départ, glossaire, scénarios, garde-fous, intouchables, sources.
- `hyp_[client].py` : le registre. Toutes les valeurs d'entrée du BP, et elles seules ; le générateur Excel les lira plus tard sans les ressaisir.
- `modele_[client].py` : le modèle mensuel complet, de l'acquisition à la trésorerie, dans tous les scénarios, avec la mécanique que l'Excel reprendra ligne pour ligne.
- `registre_arbitrages.md` : les sujets, ouverts et tranchés (`S.rendu_sujets(tous=True)`).
- `fiche_gel.md` : la fiche de gel (`S.gel`).

## Le registre (`hyp_[client].py`)
Une entrée par hypothèse : `H.val(clé, libellé, valeur, unité, source, statut, chapitre, choc, reel, optimiste_si, intouchable, type_suivi)`.
- Clé explicite et stable : elle deviendra le nom défini de l'Excel (`h_` + clé) et, si le connecteur Scalancy AI CFO est branché, la clé du registre qui y est gardé.
- Valeur : un nombre, une liste (par année ou par segment) ou un dictionnaire par scénario (`{'cible': 1.0, 'worst': 0.6}`).
- Source : commence par l'étiquette d'origine ([Données], [Fondateurs], [Toi], [Méthode], [Adapté], [Repère], [À valider]) et dit d'où vient le chiffre, avec sa date.
- Statut : `valide` (dit ou confirmé par l'utilisateur), `a_valider`, `defaut` (choix de Claude que l'utilisateur n'a jamais dit : simplification, arrondi, reclassement, optimisation), `provisoire_accepte` (l'utilisateur accepte de produire avec une valeur provisoire, listée au Lisez-moi).
- `reel` : le réel mesuré sur 12 et 6 mois, avec sa source, pour toute hypothèse mesurable (rythmes, conversions, délais, prix, churn, coûts unitaires) ; `optimiste_si` dit dans quel sens le plan devient plus favorable (`plus` pour des signatures, `moins` pour un coût ou un délai).
- `choc` : la variation testée par la sensibilité (`('rel', 0.2)` par défaut, `('abs', x)`, une liste de valeurs alternatives, `None` si sans objet : dates, constantes légales). Une hypothèse entière (mois, nombre de postes) prend une liste d'alternatives.
- `intouchable` : décision ferme de l'utilisateur (financement figé, postes décidés, dates fixes) ; jamais proposée comme levier, le moteur le refuse.
- `type_suivi` (facultatif, seulement avec le connecteur AI CFO) : le type de la liste fermée d'AI CFO (nouveaux_clients, conversion, prix, churn_valeur, etp_role, salaire_role, date_entree, charge_nature…) ou `non_suivie` ; il alimente le registre gardé dans AI CFO.
- Deux sources qui divergent sur une même donnée : `H.conflit(clé, {'source A': x, 'source B': y}, note)`.

## Le modèle (`modele_[client].py`)
- `modele(P, sc)` rend un dictionnaire de séries mensuelles (listes alignées sur `mois`), de la première signature à la trésorerie : volumes, parc, revenu signé, facturé, reconnu, encaissé ; effectifs par fonction et par ligne de la liste Équipe ; charges par nature et par fonction ; financement ; P&L ; trésorerie. `P[clé]` donne la valeur du scénario `sc`, surcharges des variantes comprises. Aucune constante dans le modèle : tout passe par le registre.
- `sorties(r)` rend les résultats clés, mêmes clés dans tous les scénarios. Au minimum : revenu (CA, ARR si récurrent) par an, marge brute, EBITDA par an, point bas de trésorerie et son mois (`point_bas`), premier mois d'EBITDA durablement positif (`premier_mois`), effectif de fin, besoin avant le tour ; plus les indicateurs du glossaire (Rule of 40, burn multiple…).
- Le point de départ du modèle est le pont validé au cadrage (stocks, bilan d'ouverture) ; l'année en cours, si elle est dans le fichier, y est au réel puis en projection.
- Contrôles internes, lancés à chaque exécution (assert) : années = somme des mois ; trésorerie de fin = début + flux ; pont d'ARR ou de clients (fin du mois précédent = début du mois) ; ETP par fonction = total ; personnel du P&L = équipe ; lecture par nature = lecture par fonction. Un contrôle qui casse est un défaut du modèle, à corriger avant toute présentation de chiffre.

## Le déroulé
1. Cahier de cadrage rempli et validé par les décideurs (`demarrer`, phase 0) ; les sujets de cadrage encore ouverts entrent par `S.ajouter(...)` (livrables, glossaire, définition d'un scénario…).
2. Chapitre par chapitre (`demarrer`, phases 1 à 5) : registre et modèle complétés ; à chaque porte, les résultats clés viennent du simulateur, jamais d'un Excel.
3. Garde-fous déclarés par `S.regle(nom, test, sortie, scenarios, leviers)` : matelas de chaque scénario ; scénario sans financement ≥ 0 si c'est son critère ; trajectoire visée (écart au-delà du seuil fixé) ; premier mois d'EBITDA positif ; efficacité (burn multiple, magic number, revenu par ETP) face aux repères ; capacités (signatures ≤ capacité commerciale, volume ≤ capacité de production). Les leviers d'un garde-fou sont des hypothèses non intouchables, rangés du moins coûteux en revenu au plus coûteux ; baisser le garde-fou n'en est jamais un.
4. `S.detecter(pivot='Point bas')` : détecte et chiffre les sujets dans cet ordre : cadrage, garde-fous, conflits de sources, écarts au réel, sensibilités (les hypothèses non validées qui pèsent le plus dans le tornado), choix par défaut ou à valider. Une clé ne porte qu'un sujet ouvert à la fois. Modèle lent : limiter le tornado (`cles=`, `top=`).
5. Présenter : `S.questions(4)` donne les quatre premiers sujets au format AskUserQuestion (question autonome avec son constat, deux à quatre options, la recommandée en premier, chacune chiffrée dans chaque scénario). En texte, trois lignes au plus ; le registre complet est écrit dans `registre_arbitrages.md`. La recommandation de Claude dit sa raison ; elle ne remplace jamais la décision.
6. `S.decider(sujet, option, par='Utilisateur')` pour chaque réponse : la valeur entre au registre (statut valide, source [Toi] et date), le sujet est tranché et journalisé ; puis `S.detecter()` à nouveau, jusqu'à ce que rien ne reste ouvert. « Garder, Check KO assumé » n'est retenu que sur un choix explicite de l'utilisateur.
7. Calibrage du financement et du plan d'investissement (`demarrer`, phase 7) : une boucle = un levier, `S.comparer([(libellé, surcharges), …])` donne le tableau des variantes par scénario ; le choix de l'utilisateur passe par le registre.
8. `S.face_au_reel()` : le tableau plan / réel 12 mois / réel 6 mois / lecture (plus prudent, aligné, au-dessus du réel), repris tel quel dans les KPIS et la présentation.
9. Gel : `S.gel('_simulation/fiche_gel.md')` doit rendre `(True, [])`. Présenter la fiche en dix lignes (résultats par scénario, garde-fous, arbitrages tranchés, livrables), puis demander le « go production » par AskUserQuestion. Sans go, rien n'est produit.
10. Garder : dossier `_simulation` dans le dossier client ; si le connecteur AI CFO est branché, sauvegarde à chaque porte (registre et modèle, registre des arbitrages, valeurs mensuelles du simulateur), sans fichier Excel avant le gel.

## Après la livraison
Une remarque de l'utilisateur sur un fichier livré devient un sujet du registre (`S.ajouter` ou une valeur passée à `defaut`), chiffré par le simulateur avant toute régénération. Un lot entier se tranche, puis l'Excel est régénéré une fois (`fabriquer-excel`). Si le sujet aurait dû être vu avant le gel, le dire à l'utilisateur.

## Squelette d'un client
```python
# _simulation/modele_client.py
import datetime as dt
from simu import *
from hyp_client import H                    # le registre rempli : H = Registre() ; H.val(...)
MOIS = mois_axe(dt.date(2027, 1, 1), 48)

def modele(P, sc):
    r = {k: [] for k in ('signatures', 'mrr', 'ebitda', 'tresorerie', 'etp')}
    # … mécanique du client, mois par mois, uniquement à partir de P[clé] …
    r['mois'] = MOIS
    return r

def sorties(r):
    pb, mpb = point_bas(r['tresorerie'], r['mois'])
    arr = annuel([x * 12 for x in r['mrr']], r['mois'], 'fin')
    return {'ARR fin': arr[MOIS[-1].year], 'Point bas': pb, 'Mois du point bas': mpb,
            'EBITDA positif dès': premier_mois(r['ebitda'], r['mois'])}

S = Simulateur(modele, sorties, H, ('cible', 'worst'), resume=['ARR fin', 'Point bas', 'Mois du point bas'])
S.regle('Matelas', lambda o, sc: o['Point bas'] >= {'cible': 2e6, 'worst': 1e6}[sc], 'Point bas',
        leviers=[('Décaler le poste X de 6 mois', {'date_poste_x': '2028-01'})])
```


Le moteur `simu.py` est dans `scripts/simu.py` du plugin ; ses fonctions sont documentées en tête de fichier et dans chaque docstring.
