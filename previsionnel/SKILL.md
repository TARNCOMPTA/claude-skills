---
name: previsionnel
description: Génère un dossier prévisionnel financier PDF complet, sur 1 à 5 exercices, pour votre cabinet d'expertise comptable. Utiliser ce skill chaque fois que l'utilisateur demande un prévisionnel, un dossier prévisionnel, un business plan financier, un plan de financement, un dossier banque, un dossier de financement, un plan de continuation, un dossier tribunal, un prévisionnel pour création d'entreprise / reprise / cession, ou mentionne des termes comme "prévi", "BP financier", "compte de résultat prévisionnel", "plan de trésorerie prévisionnel", "bilan prévisionnel". Le livrable est un PDF d'une vingtaine de pages avec page de garde personnalisable, sommaire numéroté, synthèse, états financiers (investissements, financements, emprunts, CA, salaires, frais généraux, amortissements, compte de résultat, SIG, CAF, ratios, seuil de rentabilité, BFR, plan de financement, trésorerie, bilan), graphiques intégrés et annexes mensuelles trésorerie + TVA.
license: MIT
metadata:
  category: Prévisionnel & financement
  version: "1.2.2"
  exemples: "Fais-moi un prévi pour [client] ; Dossier de financement pour la banque, reprise d'un fonds de commerce ; Prévisionnel sur 3 ans pour une infirmière libérale ; Plan de continuation pour le tribunal"
  entrees: "Les hypothèses du projet : activité, investissements, financements, chiffre d'affaires, charges et salaires"
---

# Skill : Dossier Prévisionnel

## Quand déclencher

Ce skill se déclenche dès que l'utilisateur demande la production d'un dossier prévisionnel financier pour un client. Exemples de phrases déclenchantes :
- "fais-moi un prévi pour [client]"
- "dossier prévisionnel pour création SAS"
- "plan de financement banque"
- "prévi sur 3 ans"
- "BP financier infirmière libérale"
- "plan de continuation tribunal"
- "prévisionnel reprise fonds de commerce"

## Workflow général

### Étape 1 : collecter les hypothèses

Réunir les données ci-dessous. **Ne jamais inventer de chiffre** : si une donnée manque, la demander. Proposer des choix pour les options structurantes, une question ouverte pour les nombres.

1. **Client** : raison sociale, forme juridique, activité, dirigeant, adresse, code NAF
2. **Dossier** : création, reprise, demande de financement ou plan de continuation ; date de début ; nombre d'exercices (3 en général)
3. **Fiscalité** : IS ou IR, droit au taux réduit d'IS, TVA mensuelle, trimestrielle ou franchise
4. **Investissements** : montant HT, durée d'amortissement et mois d'achat de chaque bien
5. **Financements** : capital, comptes courants, subventions, emprunts (montant, taux, durée, différé, assurance)
6. **Chiffre d'affaires** : par activité, avec son évolution, son taux de marge, sa saisonnalité, sa TVA et le délai de règlement des clients
7. **Achats** : délai de paiement des fournisseurs, stock moyen en jours
8. **Frais généraux, impôts et taxes** : poste par poste (loyer, énergie, assurances, honoraires, CFE...)
9. **Personnel** : effectif, bruts, taux de charges, dates d'embauche ; rémunération et cotisations du dirigeant
10. **Dividendes** ou prélèvements envisagés
11. **Entreprise existante** : dernier bilan, déficits reportables, emprunts en cours

Signaler tout chiffre qui paraît incohérent, par exemple un chiffre d'affaires qui triple sans explication, avant de continuer.

### Étape 2 : écrire le fichier d'hypothèses

Copier `tests/exemple-creation.json`, ou `tests/exemple-continuation.json` pour une entreprise existante, puis **remplacer toutes les valeurs**. Chaque champ est décrit dans `references/structure_hypotheses.md`.

Mettre les coordonnées du cabinet dans le bloc `cabinet`. Si elles ne sont pas connues, les demander.

Rédiger `introduction` en 4 à 6 paragraphes, à la troisième personne et sur un ton institutionnel (« M. X envisage la création de... », « Le projet s'inscrit dans... ») :
- le porteur du projet et sa motivation ;
- le contexte du secteur et la cohérence du projet ;
- l'activité en détail ;
- le local ou l'outil de production ;
- le modèle économique et l'organisation ;
- une phrase de clôture rappelant que les projections sont estimatives.

N'y affirmer que ce que l'utilisateur a dit.

### Étape 3 : calculer et contrôler

```bash
python scripts/calculs.py hypotheses.json
```

Le script calcule mois par mois et vérifie le bilan, le plan de financement, la trésorerie et la TVA. Il affiche ensuite :
- **les valeurs par défaut retenues** : les faire confirmer par l'utilisateur ;
- **les points d'attention** : trésorerie négative, remboursements non couverts, capitaux propres trop faibles. Les expliquer et proposer un ajustement, sans modifier une hypothèse de sa propre initiative.

Si les hypothèses sont refusées (code 2), corriger les lignes citées, en demandant à l'utilisateur ce qui manque. Si un contrôle échoue (code 3), ne rien livrer et le signaler : ne jamais équilibrer un bilan avec un compte d'attente.

### Étape 4 : produire le PDF

```bash
python scripts/generate_previsionnel.py hypotheses.json "[RaisonSociale]-[AnneeDebut]-[AnneeFin]-Previsionnel.pdf"
```

Seule la bibliothèque `reportlab` est nécessaire. Le PDF compte une vingtaine de pages : garde, sommaire, introduction, synthèse avec graphiques, hypothèses, investissements, financements, emprunts, chiffre d'affaires, salaires, frais généraux, amortissements, compte de résultat, soldes de gestion, autofinancement, ratios, seuil de rentabilité, besoin en fonds de roulement, plan de financement, trésorerie, bilan, puis trésorerie et TVA mensuelles en annexe.

Ne pas réécrire les scripts pour un dossier : tout passe par le fichier d'hypothèses.

### Étape 5 : relire et livrer

1. Relire le PDF page par page : nom du client, coordonnées du cabinet, libellés coupés, texte de l'introduction.
2. Remettre le PDF, avec le fichier d'hypothèses pour pouvoir le refaire.
3. Indiquer en quelques lignes la période, la trésorerie la plus basse, les points d'attention restants et les simplifications qui comptent pour ce dossier (dernière partie de `references/structure_hypotheses.md`).
4. Inviter l'utilisateur à relire avant tout envoi au client, à la banque ou au tribunal.

## Selon le type de dossier

| Dossier | À prévoir |
|---|---|
| Création | Capital et emprunts débloqués le mois 1, premier stock compris dans le besoin de trésorerie |
| Reprise d'un fonds | Fonds en investissement `incorporelle`, `duree_ans` 0 ; stock repris couvert par `stock_jours` |
| Demande de financement d'une entreprise existante | Bloc `ouverture` et emprunts `existant` |
| Plan de continuation | Blocs `ouverture`, `procedure` et `passif_plan`. Au-delà de 5 exercices, le reste du passif figure au bilan |
| Profession libérale, entreprise individuelle | `regime` IR, prélèvements et cotisations dans `dirigeants`, apports de type `exploitant` |

## Personnaliser

- Coordonnées : bloc `CABINET` en tête de `scripts/generate_previsionnel.py`, valable pour tous les dossiers.
- Logo : fichier `logo.png` dans un dossier `assets`.
- Couleurs : constantes `BLEU`, `TURQUOISE` et `CLAIR` du même script.
- Taux et seuils d'IS : constantes en tête de `scripts/calculs.py`, vérifiées en décembre 2026. Les revoir après chaque loi de finances.

## Règles strictes

- Aucun chiffre inventé, aucune valeur par défaut passée sous silence.
- Aucun chiffre du PDF modifié à la main : corriger l'hypothèse et relancer.
- Interpréter les demandes courtes avec bon sens : « ajoute la subvention région 15k » ajoute une ligne dans `subventions`, puis demander son type et le mois de versement.
