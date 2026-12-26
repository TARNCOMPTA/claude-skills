---
name: compte-devises
description: Comptabilise un compte bancaire en devises (dollar, livre, franc suisse…). Contrôle le relevé dans sa devise, convertit chaque opération au cours du jour, calcule le gain ou la perte de change à la clôture et livre les écritures à importer. Utiliser ce skill dès que l'utilisateur fournit un relevé en devise, un compte Wise, Revolut ou PayPal en dollars, demande un écart de change, une conversion au cours de la BCE, ou n'arrive pas à justifier le solde d'un compte en devises.
license: MIT
metadata:
  category: Banque & imports
  version: "1.0.0"
  exemples: "Comptabilise ce relevé en dollars ; Calcule l'écart de change du compte USD au 31 décembre ; Convertis ces opérations en livres au cours de la BCE ; Pourquoi le solde du compte en francs suisses est-il faux ?"
  entrees: "Le relevé du compte, en CSV ou Excel ; Le solde de départ, en devise et en euros ; Les cours de change (fichier de la BCE ou ceux du cabinet)"
  resultat: "Un fichier d'écritures à importer (18 colonnes du FEC, avec la devise) et un classeur Excel de contrôle"
---

# Compte bancaire en devises

Le solde se contrôle d'abord dans la devise. Ensuite seulement, on convertit. L'écart de change est ce qui reste entre la comptabilité et la valeur du compte au cours de clôture.

## Étape 1 : réunir les informations

1. **Le relevé**, avec date, libellé et montant en devise (ou débit et crédit). Trois colonnes facultatives améliorent le résultat :
   - `Montant en euros` : pour un virement entre le compte en devises et un compte en euros, la somme réellement reçue ;
   - `Valeur comptable` : pour le règlement d'une facture, son montant en euros dans la comptabilité ;
   - `Compte` : la contrepartie.
2. **Le solde de départ**, en devise sur le relevé et en euros dans la comptabilité.
3. **La date de clôture** et le compte de banque.
4. **Les cours**. Demander si le cabinet a une source habituelle. Sinon, prendre le fichier officiel de la Banque centrale européenne, « eurofxref-hist », sur https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates . Garder la même source toute l'année.

Ne jamais estimer un cours ni le citer de mémoire. Sans accès au fichier, le demander.

## Étape 2 : vérifier la lecture

`python scripts/tableau.py releve.csv` montre les titres et les premières lignes.

**Sens des cours** : le script attend des unités de devise pour 1 euro (1 € = 1,16 USD), comme la BCE. Si le fichier donne l'inverse, le convertir avant.

Un relevé qui mélange plusieurs devises est refusé : garder les lignes d'une seule devise, puis relancer pour chaque compte.

## Étape 3 : calculer

```bash
python scripts/devises.py releve.csv --devise USD --cours eurofxref-hist.csv \
  --solde-depart "5 000,00" --solde-depart-euros "4 310,34" --solde-final "6 605,00" \
  --cloture 30/11/2025 --compte-banque 51240000 -o sortie
```

| Option | Par défaut |
|---|---|
| `--compte-attente` | 47100000, pour les opérations sans contrepartie |
| `--compte-perte`, `--compte-gain` | 66600000 et 76600000, écart de change du compte de banque |
| `--compte-perte-commercial`, `--compte-gain-commercial` | 65600000 et 75600000, écart sur une facture réglée |
| `--journal` | BQD |

Adapter la longueur des comptes au plan comptable du dossier.

Code de sortie 0 : fichiers créés. Code 2 : rien n'est écrit. Un solde qui ne suit pas le relevé, une ligne illisible ou un cours absent plus de sept jours bloquent tout, avec le numéro de la ligne.

Bibliothèque nécessaire : `openpyxl`.

## Étape 4 : répondre

1. Dire si le relevé est complet dans sa devise.
2. Donner le solde final dans les deux monnaies, le cours de clôture et sa date.
3. Expliquer l'écart de change en une phrase : la comptabilité affiche tant, le compte vaut tant.
4. Lister les points à vérifier : opérations à affecter, virements vers l'euro sans montant réel, écarts de plus de 5 %.

Le fichier `ecritures-….txt` est un fichier d'import, pas un FEC à remettre à l'administration. Ne rien importer sans l'accord de l'utilisateur.

## Limites

- Une seule devise par relevé.
- Les factures en devises encore impayées à la clôture ne sont pas traitées : leur écart passe par les comptes 476 et 477.
- Couvertures de change (achats à terme, options) : hors du champ de ce skill.
- Règles et sources : `references/regles.md`.
