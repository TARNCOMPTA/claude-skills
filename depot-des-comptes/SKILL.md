---
name: depot-des-comptes
description: >
  Prépare le dépôt des comptes annuels au greffe à partir d'une liasse fiscale
  PDF : extrait le bilan et le compte de résultat (2050 à 2053 ou 2033-A et
  2033-B), joint l'annexe, renomme le fichier avec la société et la date de
  clôture, et liste les pièces restant à fournir. Utiliser ce skill pour
  « dépôt des comptes », « prépare les comptes à déposer au greffe », « sors le
  bilan et le compte de résultat de cette liasse », seul ou en lot. Le livrable
  est un PDF des comptes annuels. Le skill ne réalise pas le dépôt lui-même.
license: MIT
metadata:
  category: Comptabilité
  tags: dépôt des comptes, greffe, liasse fiscale, bilan
  version: "1.1.1"
  exemples: "Prépare les comptes à déposer au greffe à partir de cette liasse ; Sors le bilan et le compte de résultat de ces trois liasses ; Quelles pièces faut-il pour le dépôt des comptes de cette SARL ?"
  entrees: "Une ou plusieurs liasses fiscales en PDF, et l'annexe si elle est à déposer"
---

# Dépôt des comptes

## Procédure

1. Depuis un dossier de travail distinct de celui des liasses
   (bibliothèque `pypdf`, déjà présente dans Claude) :
   ```
   python3 -I scripts/comptes_annuels.py liasse.pdf --outdir sortie --annexe annexe.pdf
   ```
   Plusieurs liasses possibles (sans `--annexe`). Si le nom ou la clôture ne sont
   pas lus : `--nom "…" --cloture JJ-MM-AAAA`, avec des valeurs confirmées par
   l'utilisateur.
2. En cas d'erreur, regarder les pages de la liasse et expliquer le blocage.
   Ne pas deviner un nom ni une date.
3. Ouvrir le PDF produit et vérifier : bonne société, bon exercice, total actif
   égal au total passif.
4. Livrer le PDF avec la liste des pièces ci-dessous qui restent à réunir.

Les pages de détail par compte ne se déposent pas. `--avec-detail` les écrit à
part, pour un usage interne.

## Pièces à réunir (société française)

| Catégorie (2 critères sur 3) | Bilan / CA HT / effectif |
|---|---|
| Micro | ≤ 450 000 € / ≤ 900 000 € / ≤ 10 |
| Petite | ≤ 7 500 000 € / ≤ 15 000 000 € / ≤ 50 |
| Moyenne | ≤ 25 000 000 € / ≤ 50 000 000 € / ≤ 250 |

- bilan, compte de résultat, annexe (les micro-entreprises en sont en principe
  dispensées, sauf si elles détiennent des participations ou des titres) ;
- procès-verbal avec l'affectation du résultat proposée et votée ;
- rapport du commissaire aux comptes s'il y en a un ;
- groupes et moyennes entreprises : pièces supplémentaires possibles (comptes
  consolidés, rapport de gestion), à vérifier selon la forme ;
- confidentialité, si souhaitée : déclaration à joindre au dépôt (comptes pour
  une micro, compte de résultat pour une petite, publication simplifiée pour une
  moyenne). Elle se demande au moment du dépôt, pas après. Une petite ou moyenne
  entreprise qui appartient à un groupe n'y a pas droit.

Un seuil franchi ne change la catégorie qu'après **deux exercices de suite**.

Délai : 1 mois après l'approbation au greffe, 2 mois par voie électronique
(guichet unique).

Pièces par situation, textes et messages du script : `references/depot-greffe.md`.

Seuils et règles à vérifier avant usage sur
https://entreprendre.service-public.gouv.fr/vosdroits/F31214 (relevé le
24/12/2026).

## Limites

- Lecture calibrée sur le gabarit Cegid Quadra ; un autre logiciel peut demander
  `--nom` / `--cloture` ou un ajustement des repères.
- L'annexe n'est pas générée : la fournir en PDF.
- Le script ne contrôle pas les montants.
