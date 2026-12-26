---
name: import-evoliz
description: Remplit les modèles d'import officiels Evoliz (clients et articles) à partir d'exports CSV d'un ancien logiciel. Utiliser dès qu'on demande de migrer ou d'importer des clients, des tiers ou des articles dans Evoliz, ou qu'Evoliz renvoie des erreurs d'import.
license: MIT
metadata:
  category: Comptabilité
  tags: Evoliz, facturation, import, migration
  version: "1.1.1"
  exemples: "Importe ces clients dans Evoliz ; Transforme cet export d'articles pour Evoliz ; Evoliz refuse mon fichier d'import, corrige-le"
  entrees: "Le modèle d'import vierge téléchargé depuis Evoliz et l'export CSV de l'ancien logiciel"
  resultat: "Un fichier Excel prêt à importer dans Evoliz, avec la liste des points à vérifier"
---

# Import Evoliz

## Ce qu'il faut demander

- Le **modèle vierge** téléchargé depuis Evoliz (un pour les clients, un pour
  les articles). Ne jamais fabriquer un modèle de mémoire.
- L'export CSV de l'ancien logiciel (plusieurs fichiers possibles).

## Procédure

Bibliothèque Python : `openpyxl`, déjà présente dans Claude. Un modèle en .xls doit
d'abord être enregistré en .xlsx (Excel ou LibreOffice), sans autre changement.
Travailler dans un dossier distinct des fichiers reçus, avec `python3 -I`.

1. `python3 -I scripts/evoliz.py entetes MODELE.xlsx` et regarder les premières
   lignes du CSV. Si les noms de colonnes diffèrent de ceux du script
   (export de type Quadra par défaut), écrire un `--config` (format en tête du script).
2. `python3 -I scripts/evoliz.py clients MODELE.xlsx export.csv -o "DOSSIER-Clients-Import-Evoliz.xlsx"`
   ou `articles` à la place de `clients`.
3. Ouvrir le fichier et contrôler quelques lignes contre le CSV, puis livrer
   avec le nombre de lignes et les points à vérifier (code retour 2, liste dans
   `…_a_verifier.txt`).

Pour essayer sans données réelles : `python3 -I scripts/evoliz.py essai DOSSIER`
écrit deux modèles et deux exports fictifs. Ne jamais les importer dans Evoliz.

Champs, colonnes attendues et exemple de `--config` : `references/colonnes.md`.

## Choix qui reviennent à l'utilisateur

Evoliz exige SIREN, SIRET et TVA intracommunautaire pour un « Professionnel ».
S'il manque des SIRET, les chercher d'abord dans le CRM du cabinet (même nom ET
même adresse ou e-mail), puis demander : passer ces clients en Particulier
(`--pros-incomplets particulier`), les exclure, ou les compléter. Ne pas
reclasser sans accord. Ne jamais inventer un SIRET.

## Erreurs renvoyées par Evoliz

Reprendre le message exact, corriger le `--config` ou la source, et régénérer
depuis un modèle vierge. Unités : Evoliz n'accepte que les libellés complets
(`M2` → « Mètre carré »), la correspondance est dans le script.

## Limites

- Testé sur des modèles reconstitués : vérifier la reconnaissance des colonnes
  avec `entetes` sur les modèles téléchargés d'Evoliz.
- Les taux de TVA et la nature Produit/Service sont déduits de codes
  (`NORMA`, `INTER`, familles `SER…`) : à confirmer pour un autre logiciel.
- Les e-mails vont dans la colonne commentaire si le modèle en a une.
