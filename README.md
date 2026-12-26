# Skills Claude pour cabinets comptables

Collection de modèles de skills [Agent Skills](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
open source pour automatiser des travaux courants d'un cabinet d'expertise
comptable avec Claude. Chaque skill est un modèle générique, à adapter à votre
propre cabinet (logo, coordonnées, signature).

Catalogue en ligne (fiches, recherche, téléchargement ZIP) : voir le site
Skills Comptables.

## Les skills

| Skill | Catégorie | Ce qu'il fait |
|---|---|---|
| [attestations](attestations/) | Documents client | Attestations PDF (CA, honoraires, tenue de compta…) à la charte du cabinet, prêtes à signer |
| [lettre-mission](lettre-mission/) | Documents client | Lettre de mission PDF (présentation des comptes) : prestations, honoraires, répartition des travaux et conditions générales adaptées au client |
| [reprise-dossier](reprise-dossier/) | Gestion du cabinet | Courriers Word pour reprendre un client à un confrère, liste des documents à demander et contrôles à la réception |
| [liste-entreprises](liste-entreprises/) | Gestion du cabinet | Complète une liste de clients ou de fournisseurs avec l'annuaire public : SIREN, adresse, activité, entreprises fermées |
| [controle-fec](controle-fec/) | Comptabilité | Contrôle un FEC en 74 points (forme et comptabilité) : synthèse PDF, classeur Excel, comparaison avec l'exercice précédent |
| [valorisation-stock](valorisation-stock/) | Comptabilité | Valorise un stock au coût moyen pondéré ou au premier entré, premier sorti, avec l'inventaire et les dépréciations |
| [previsionnel](previsionnel/) | Prévisionnel & financement | Dossier prévisionnel PDF complet (~22 pages, graphiques) à partir d'un fichier d'hypothèses, avec contrôles de cohérence |
| [fichier-sepa](fichier-sepa/) | Banque & imports | Crée le fichier SEPA (virements ou prélèvements) à déposer à la banque, à partir d'un tableau, avec contrôles et récapitulatif |
| [releve-ebics](releve-ebics/) | Banque & imports | Convertit un relevé bancaire (PDF, scan, Excel) en fichier EBICS/CFONB 120 caractères |
| [encaissements-en-ligne](encaissements-en-ligne/) | Banque & imports | Transforme un export Stripe, SumUp ou GoCardless en écritures, avec commissions et virements rapprochés |
| [compte-devises](compte-devises/) | Banque & imports | Convertit un compte en devises, calcule l'écart de change et prépare les écritures |
| [emprunt-myunisoft](emprunt-myunisoft/) | Comptabilité | Transforme un tableau d'amortissement d'emprunt en ZIP d'import MyUnisoft, et calcule les montants de clôture |
| [immobilisations-myunisoft](immobilisations-myunisoft/) | Comptabilité | Transforme une liste d'immobilisations en fichier ASCII Quadra (QuadraIMMO) d'import MyUnisoft |
| [import-tva-myunisoft](import-tva-myunisoft/) | Comptabilité | Transforme des CA3 PDF mensuelles en fichier Excel d'import TVA MyUnisoft, avec contrôles |
| [depot-des-comptes](depot-des-comptes/) | Comptabilité | Prépare le PDF des comptes annuels à déposer à partir d'une liasse fiscale |
| [decoupe-facture](decoupe-facture/) | Comptabilité | Découpe un scan de plusieurs factures ou tickets en un PDF d'une page par pièce |
| [import-evoliz](import-evoliz/) | Comptabilité | Remplit les modèles d'import Evoliz (clients et articles) à partir d'exports CSV |
| [questionnaire-751sd](questionnaire-751sd/) | Fiscalité | Remplit le questionnaire DGFIP 751-SD (CFE) par superposition sur le PDF scanné |
| [remboursement-tva](remboursement-tva/) | Fiscalité | Prépare une demande de remboursement de TVA à partir du FEC : origine du crédit, factures, points fragiles |

## Installation

Chaque skill est un dossier autonome contenant un `SKILL.md` (+ scripts et
ressources éventuels). Copiez le dossier du skill :

- **Claude Code** : dans `~/.claude/skills/`
- **Claude (app / web)** : importez le dossier dans Paramètres → Capacités → Skills

## Adapter à votre cabinet

Ces skills sont des modèles génériques (logo, coordonnées, charte bordeaux à
personnaliser). Pour votre cabinet, remplacez le logo, les constantes de
coordonnées en tête des scripts (ou `assets/cabinet.json` pour les attestations et la lettre de mission) et ajoutez votre propre logo et signature (voir
`attestations/assets/LISEZMOI.md`). Ni logo ni signature réels ne sont publiés
dans ce dépôt.

## Structure d'un skill

```
mon-skill/
├─ SKILL.md          # en-tête : name, description, license, metadata (category, version, exemples, entrees, resultat)
├─ CHANGELOG.md      # journal des changements, une section par version
├─ apercu.png        # exemple de résultat (ou apercu.md)
├─ scripts/          # scripts Python exécutés par Claude
├─ references/       # documentation de référence chargée à la demande
├─ assets/           # polices, logos, gabarits
└─ tests/cas.json    # cas de test, avec des données inventées
```

Le site exécute `tests/cas.json` dans un environnement isolé et en tire une partie
du score technique affiché sur la fiche.

## Licence

Code et documentation sous [licence MIT](LICENSE). Les polices embarquées
(Fraunces, Inter) sont sous licence [SIL Open Font License](https://openfontlicense.org/).
