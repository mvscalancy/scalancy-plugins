---
name: fabriquer-excel
description: "Fabrique le fichier Excel définitif du business plan une fois le cadrage gelé par la simulation : générateur qui lit le registre gelé, toutes les cellules calculées en formules, une version par lecteur, vérification contre le simulateur, présentation. À utiliser après le « go production » de l'utilisateur, ou quand il dit « sors l'Excel du BP », « régénère le BP », « fais la version investisseurs »."
---

# Business plan guidé · fabrication du fichier Excel

Cette skill fabrique le fichier défini par `demarrer` (architecture, codes, format, contenu des onglets). Elle ne s'ouvre qu'après le gel du cadrage : fiche de gel validée et « go production » de l'utilisateur (skills `demarrer` phase 8 et `simuler`). Elle ne décide d'aucune hypothèse : elle traduit en formules le registre gelé. Si la fabrication fait apparaître une question de fond, on s'arrête : elle repasse par le registre des arbitrages (simulation, options chiffrées, décision de l'utilisateur), elle n'est jamais tranchée dans le générateur. Lire aussi la skill `xlsx` (recalcul LibreOffice, pièges openpyxl).

## Procédure (une fois, après le gel)
1. Copier `scripts/engine.py` du plugin (deux dossiers au-dessus du dossier de cette skill) tel quel dans le dossier de travail. Ne pas le modifier pour un client : une brique propre au client va dans son générateur.
2. Reprendre le générateur du client s'il existe : sous-dossier `_generateur` du dossier client (`gen_[client].py`). Sinon le créer : il importe le moteur et le registre gelé (`_simulation/hyp_[client].py`, seule source des valeurs), puis décrit, dans l'ordre, Hypothèses, onglets de travail (CA, RH, Charges, Financement), agrégateurs (P&L, Cash flow), KPIS, Check, Journal des choix, Lisez-moi, puis `finalize`. Une ligne Excel = une série du simulateur, même mécanique.
3. Un seul générateur produit toutes les versions du cahier des livrables (paramètre de version : investisseurs, interne…) et tous les scénarios : aucun script de post-traitement qui retouche un fichier déjà produit.
4. Générer, puis recalculer avec `recalc.py` de la skill `xlsx` : zéro erreur. Le script de fabrication s'arrête sur la première erreur et l'affiche ; il écrit sous un nom temporaire et ne remplace l'ancien fichier qu'en cas de succès.
5. Relire les valeurs (`load_workbook(data_only=True)`) : Check = OK partout ; chaque série mensuelle et annuelle du fichier égale à celle du simulateur, dans chaque scénario et chaque version, pas seulement les résultats clés. Un écart signale une formule fausse, pas une hypothèse. `finalize` ne doit lister aucune ligne sans commentaire.
6. Rapprochements indépendants sur les valeurs du fichier : pont d'ARR ou de clients, trésorerie = départ + flux, EBITDA = CA − coûts, lecture par nature = lecture par fonction, personnel du P&L = RH, années = somme des mois, emploi des fonds = flux, aucune constante dans les formules mensuelles.
7. Stress tests : décaler la date de levée, basculer chaque scénario, faire tourner le dégradé avec le plan d'investissement de la cible (le matelas doit passer en KO), mettre une ligne de la liste Équipe à 0 ETP ; zéro erreur, Check OK.
8. Présentation (si elle est au cahier des livrables) : générée dans le même dossier, chiffres lus dans le fichier recalculé, plan slide par slide validé au cadrage ; régénérée à chaque version du fichier ; rendu relu slide par slide.
9. Livrer les versions `BP_[Client]_[version]_v[AAAAMMJJ].xlsx` dans le dossier client, avec `_generateur/engine.py`, `_generateur/gen_[client].py` et le dossier `_simulation`, pour reprendre dans une autre session ; garder le BP dans AI CFO si le connecteur est branché.

## Le générateur du client
- Hypothèses : valeurs lues dans le registre gelé (`hyp_[client].py`), même clé ; `H.val(clé, libellé, valeur ou liste, unité, source)` ; la source commence par l'étiquette d'origine. La clé est explicite et stable (ex. `rythme_ae_direct`) : elle devient un nom défini (préfixe de l'onglet + clé, ex. `h_rythme_ae_direct`) que les formules utilisent à la place de l'adresse, repris en colonne N « Nom dans les formules » pour le retrouver d'une recherche. Valeur calculée : `calc=True` (formule, pas une constante). Table par segment : une liste de valeurs (colonnes C, D, E…) et `H.ref(clé, 'D')`.
- Lignes : `ts.row(clé, code, fonction ou segment, libellé, unité, fn, kind, note=…)` où `fn(c, p, i)` rend la formule du mois en colonne `c` (`p` = mois précédent, `None` au premier mois). `kind` : `flow` (somme), `stock` (dernier mois), `open` (premier mois), `ratio` (avec `agg`). `note` est obligatoire : un commentaire en langage naturel posé sur le libellé, qui dit d'où vient la ligne (onglet, hypothèse, donnée) et comment elle est calculée ; `finalize` liste les lignes qui n'en ont pas, il ne doit en rester aucune.
- Présentation : une ligne vide avant chaque section (`section` la pose), colonnes des années, des trimestres et des mois groupées (repliables) dans tous les onglets temporels.
- Contrôles : `ts.control(1..4, libellé, fn)`, nuls chaque mois.
- Journal des choix : une liste de tuples (chapitre, sujet, choix, origine, pourquoi, ce que ça pilote, statut), reprise du registre des arbitrages du simulateur. `engine.VALIDE_PAR` = le nom de celui qui valide.

## Briques de modélisation (avec le moteur)
- Entonnoir avec délai : leads = budget ÷ coût par lead ; signatures du mois = `ts.lagged('opp', délai, c)` × taux.
- Parc par cohortes avec upsell : `ts.cohort('nouveaux', c, facteur, prix, départ, rythme, maximum)` = somme des cohortes × facteur^âge × min(maximum, départ + ent(âge ÷ rythme)) ; facteur mensuel = (1 + croissance) × (1 − churn).
- Contrôle stock contre cohortes : stock = stock précédent × facteur + nouveaux, comparé à `ts.cohort('nouveaux', c, facteur)`.
- Pont d'ARR : début = MRR précédent × 12 (kind `open`) ; new = nouvelles unités × valeur à la signature × 12 ; churn = − MRR précédent × taux × 12 ; expansion = résidu ; fin = MRR × 12 (kind `stock`). Contrôle : fin du mois précédent = début du mois.
- Événements datés (signatures identifiées, salons) : `COUNTIFS(ts.in_month(plage, c))` ou `SUMIFS(montants, ts.in_month(plage, c))`.
- Démarrage à une date : `ts.from_date(référence, c)`.
- Recrutement au ratio : ETP = ROUNDUP(MAX(0, inducteur − capacité existante) ÷ ratio, 0) ; si l'inducteur dépend du cash ou du P&L, le lire au mois précédent.
- Objectif de trajectoire : ligne « Objectif d'ARR » (décembre de chaque année) et ligne d'écart, pour le garde-fou.
- Scénario : une cellule (1 = Référence, 2 = Prudent) et un coefficient appliqué calculé dans Hypothèses, multiplié dans les moteurs concernés.
- Agrégateur P&L ou Cash flow : `aggregator_row(ts, clé, onglet source, code, fonction, libellé)` (SUMIFS sur A et B, toutes colonnes).
- Encaissements : CA × part à M + `ts.lagged('ca', 1, c)` × part à M+1 + `ts.lagged('ca', 2, c)` × part à M+2.

## Robustesse et fichiers modifiés par l'utilisateur
- Les listes (équipe, signatures identifiées, catalogues) ont des lignes de réserve ; une ligne ne se supprime jamais : on met ses ETP ou son montant à 0. Un contrôle du Check vérifie que chaque liste est intacte (nombre de lignes, clés) ; le Lisez-moi dit comment modifier le fichier sans le casser.
- Quand l'utilisateur renvoie un fichier qu'il a modifié : comparer par script chaque cellule d'hypothèse et la structure (lignes ajoutées ou supprimées, formules remplacées par des valeurs, cellules de travail) au fichier livré ; lister les écarts en quelques lignes pour confirmation ; reporter les modifications confirmées au registre ([Toi], date), resimuler, puis régénérer. Ne jamais repartir de son fichier comme base.

## Pièges techniques (impératifs)
- Fonctions compatibles LibreOffice : SUMIFS, COUNTIFS, SUMPRODUCT, INDEX/MATCH, EOMONTH, EDATE, IFERROR, `_xlfn.MINIFS`. Jamais XLOOKUP, FILTER ni SEQUENCE. Un min dans un SUMPRODUCT s'écrit (a + b − ABS(a − b)) ÷ 2.
- Une ligne mensuelle ne contient que des nombres (pas de texte vide), sinon les SUMPRODUCT des colonnes FY et Q échouent.
- Nom d'onglet avec espace ou & entre apostrophes : 'P&L'!D1.
- Règles endogènes (recrutements ou charges qui dépendent du cash ou du P&L) : déclencheurs sur le mois précédent ; aucune formule dans les colonnes A et B des onglets sources ; total des contrôles en D1 ; contrôles d'un onglet source limités à cet onglet ; aucune plage sur toute la ligne mensuelle dans la chaîne ; IS exclu de la trésorerie qui conditionne les recrutements, et trésorerie nette des charges sociales et de la TVA dues le mois suivant.
- Lire les valeurs d'un fichier source sans arrondi.
- Noms définis : préfixe terminé par un tiret bas (jamais un nom qui ressemble à une cellule, comme LIC3), uniques dans le classeur ; une nouvelle hypothèse garde sa clé d'une version à l'autre.
- Plages des agrégateurs et des SUMIFS entre onglets : jusqu'à la ligne 1500 (les onglets RH par ligne d'ETP dépassent 600 lignes).
- LibreOffice et Excel ne lisent pas toujours une formule de la même façon : ne jamais comparer un test logique à un nombre ni additionner des tests sans conversion (écrire `(test)*1` ou `IF(test,1,0)`). Le recalcul LibreOffice ne garantit pas l'affichage dans Excel : relire les cellules sensibles du fichier enregistré par Excel quand l'utilisateur le renvoie.
- Un onglet qui lit une liste par numéro de ligne casse si une ligne est supprimée : préférer une lecture par clé (INDEX/MATCH) ; sinon, le contrôle « liste intacte ».

