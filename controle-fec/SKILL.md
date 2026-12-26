---
name: controle-fec
description: Contrôle un fichier des écritures comptables (FEC) et rend une synthèse PDF et un classeur Excel. Vérifie la forme exigée par l'administration (nom, colonnes, dates, montants, numérotation, équilibre, validation) et la cohérence de la comptabilité (à-nouveaux, caisse, comptes d'attente, doublons, tiers, TVA, immobilisations, comptes courants d'associés, capitaux, clôture), soit 74 contrôles avec leur source. Utiliser ce skill dès que l'utilisateur fournit ou mentionne un FEC, un fichier 123456789FEC20251231.txt, un export A47 A-1, demande de contrôler, vérifier, analyser ou auditer un FEC ou une comptabilité avant bilan, de préparer un contrôle fiscal, un examen de conformité fiscale (ECF) ou la reprise d'un dossier.
license: MIT
metadata:
  category: Comptabilité
  version: "1.0.1"
  exemples: "Contrôle ce FEC avant que je l'envoie à l'administration ; Vérifie la comptabilité de [client] à partir de son FEC ; Compare le FEC 2025 à celui de 2024 et dis-moi ce qui cloche ; On reprend un dossier, analyse le FEC de l'ancien cabinet"
  entrees: "Le FEC à contrôler, sous son nom d'origine, et si possible celui de l'exercice précédent"
  resultat: "Une synthèse PDF de 3 à 7 pages et un classeur Excel avec les lignes concernées"
---

# Contrôle de FEC

Deux questions, une synthèse : **le fichier peut-il être remis à l'administration ?** et **la comptabilité tient-elle debout ?**

## Étape 1 : réunir les fichiers

- Le FEC à contrôler (`.txt` ou `.csv`), sous son **nom d'origine** : le nom fait partie du contrôle.
- Le FEC de l'exercice précédent, s'il est disponible. Le demander une fois : sans lui, ni les à-nouveaux ni les variations ne sont comparés.
- La forme juridique et le nom de l'entreprise, s'ils sont connus. Ne pas deviner la forme juridique : sans elle, le contrôle s'exécute quand même.

Ne jamais corriger le FEC à la main ni par script : une correction se fait dans le logiciel comptable, puis on réexporte.

## Étape 2 : lancer le contrôle

```bash
python scripts/controle_fec.py 123456789FEC20251231.txt --precedent 123456789FEC20241231.txt --forme SARL --nom "Société X" -o sortie
```

Seul le fichier est obligatoire. Autres options : `--cloture` et `--debut` (JJ/MM/AAAA) si le nom du fichier est faux ou l'exercice inhabituel, `--seuil` (50 € par défaut, montant sous lequel un point passe en simple information).

## Livrables

Le script écrit dans `sortie` :
- `controle-….pdf` : la synthèse de 3 à 7 pages, avec le verdict, les chiffres clés, les constats classés, les points à écrire dans la notice et la liste des contrôles ;
- `controle-….xlsx` : tous les constats, les lignes concernées, la balance et la liste des contrôles ;
- `controle-….json` : le même résultat, pour l'étape 4.

Code de sortie : 0 rien à corriger, 1 au moins un point à corriger, 2 fichier refusé (le message dit pourquoi).

La lecture et les contrôles n'utilisent que Python. La synthèse demande `reportlab`, le classeur `openpyxl`.

## Étape 3 : lire et critiquer le résultat

Lire tous les constats avant de répondre. Pour chacun, se demander s'il existe une explication normale dans ce dossier : activité, régime de TVA, association, société civile, premier exercice, comptabilité de trésorerie. `references/controles.md` donne pour chaque code ce qui le déclenche, sa source et ses faux positifs connus.

Aller voir les écritures quand un constat pèse lourd ou surprend :

```bash
python scripts/analyse.py 123456789FEC20251231.txt --compte 455
```

Trois niveaux, à ne pas mélanger :
- **À corriger** : erreur certaine ou règle non respectée ;
- **À vérifier** : situation inhabituelle, qui peut être justifiée ;
- **Pour information** : rien d'anormal en soi, ou montant minime.

## Étape 4 : tenir compte des réponses

Quand l'utilisateur justifie un point, ajouter une clé `"reponse"` à ce constat dans le JSON, ou l'enlever s'il est sans objet, puis refaire les documents sans relancer le contrôle :

```bash
python scripts/rapport.py sortie/controle-123456789FEC20251231.json -o sortie
```

Ne jamais retirer un constat de sa propre initiative. Pour afficher le nom du cabinet en pied de page, renseigner `CABINET` en tête de `scripts/rapport.py`.

## Étape 5 : répondre

En quelques lignes : le verdict sur le fichier, le verdict sur la comptabilité, puis les trois à cinq points qui comptent, avec leur montant et ce qu'il faut faire. Joindre le PDF et l'Excel. Dire ce qui n'a pas pu être contrôlé (exercice précédent absent, par exemple).

À respecter :
- ne citer que des montants et des textes figurant dans le résultat ou dans `references/controles.md` ;
- « à vérifier » n'est pas « erreur » : ne pas accuser, poser la question ;
- ne pas annoncer qu'un FEC est « validé par l'administration » : recommander l'outil officiel Test Compta Demat avant une remise ;
- un FEC contient des données confidentielles : ne pas l'envoyer à un service extérieur ni en recopier plus que nécessaire.

## Contrôler une seule partie

| Commande | Ce qu'elle vérifie |
|---|---|
| `python scripts/lecture_fec.py FEC` | la forme du fichier seulement |
| `python scripts/controles_ecritures.py FEC` | écritures, à-nouveaux, trésorerie |
| `python scripts/controles_comptes.py FEC` | tiers, TVA, résultat, bilan, social, capitaux, clôture |
| `python scripts/analyse.py FEC` | aucun contrôle : chiffres clés et balance |

Après une modification des contrôles, lancer `python tests/test_controles.py` : il injecte 74 erreurs, une par contrôle, dans un FEC fictif et vérifie que chacune est vue.
