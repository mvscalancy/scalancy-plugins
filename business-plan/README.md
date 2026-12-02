# Business plan guidé — plugin Claude

Laissez Claude vous guider dans l'exercice du business plan, de façon fluide et fiable.

Claude construit avec vous le business plan de votre entreprise, quel que soit son modèle (abonnement, services, marketplace, négoce, industrie), même sans document de départ. Il pose les questions dans le bon ordre (cadrage, chiffre d'affaires, équipe, charges, financement), simule tout le plan et ses scénarios en Python avant tout Excel, vous présente chaque sujet à trancher avec ses options chiffrées, puis calibre le besoin de financement : montant et calendrier des tours, matelas de trésorerie tenu dans chaque scénario. L'Excel sort une seule fois, en version définitive : toutes les valeurs calculées sont des formules, chaque hypothèse a sa source, chaque choix est tracé dans un Journal des choix.

## Ce qu'il ne fait pas

- Il ne décide d'aucune hypothèse à votre place : une valeur que vous n'avez pas dite reste « à valider » jusqu'à ce que vous la tranchiez.
- Il ne baisse jamais un garde-fou (matelas, cible) pour qu'un contrôle passe.
- Il n'envoie rien à personne : ni à un investisseur, ni à Scalancy.
- Ce n'est pas un conseil en investissement ni une garantie de levée.

## Confidentialité

- Le plugin n'a ni serveur ni base de données. Il lit les documents que vous lui donnez et, si vous le souhaitez, vos outils branchés à Claude (facturation, banque, CRM), avec vos droits.
- Les fichiers de travail (simulateur, registre des hypothèses, Excel) restent dans votre espace Claude ou dans le dossier que vous choisissez. Rien n'est envoyé à Scalancy.
- Le connecteur Scalancy AI CFO est facultatif : sans lui, tout fonctionne.

## Installation

1. Ouvrez le lien d'installation : `https://claude.ai/customize/plugins/new?marketplace=mvscalancy/scalancy-plugins&plugin=business-plan` (ou, dans Claude : Personnaliser → Plugins → Ajouter une marketplace `mvscalancy/scalancy-plugins`).
   Dans Claude Code : `/plugin install business-plan --marketplace mvscalancy/scalancy-plugins`.
2. Dites « démarre mon business plan ».
3. Facultatif : donnez votre BP existant, votre deck, un export de facturation ou de banque. Ils servent à challenger vos réponses, jamais à remplir le modèle à votre place.

## Au quotidien

| Vous dites | Skill | Ce qui se passe |
| --- | --- | --- |
| « démarre mon business plan », « aide-moi à faire mon BP », « combien je dois lever ? » | `demarrer` | questions guidées, du cadrage au financement |
| « simule le BP », « qu'est-ce qui reste à trancher ? », « teste ce scénario » | `simuler` | simulation de tous les scénarios, sujets à trancher chiffrés, fiche de gel |
| « go production », « sors l'Excel », « fais la version investisseurs » | `fabriquer-excel` | Excel définitif en formules, une version par lecteur, vérifié contre le simulateur |
| « reprends mon BP », « mets à jour le BP » | `demarrer` | reprise du dossier de simulation, lot de modifications chiffré puis régénéré une fois |

## Contenu du plugin

- `skills/` : les trois skills ci-dessus.
- `scripts/simu.py` : le simulateur (registre des hypothèses, détection et chiffrage des sujets à trancher, gel).
- `scripts/engine.py` : le moteur qui écrit l'Excel en formules (axe temps, hypothèses nommées, agrégateurs, Check, Journal des choix).
- `tests/` : `python3 -m unittest discover -s tests`.

Méthode Scalancy, cabinet de conseil finance. Licence MIT.
