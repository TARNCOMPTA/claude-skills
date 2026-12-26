---
name: valorisation-stock
description: Valorise un stock de clôture à partir des mouvements d'entrée et de sortie, au coût moyen pondéré et au premier entré, premier sorti. Compare les quantités à l'inventaire physique, repère les stocks négatifs, signale les articles à déprécier et livre un classeur Excel avec le détail du calcul. Utiliser ce skill dès que l'utilisateur demande de valoriser un stock, de calculer un CUMP, un PEPS ou un FIFO, de contrôler un inventaire, de chiffrer une variation de stock ou une dépréciation de stock.
license: MIT
metadata:
  category: Révision & contrôle
  version: "1.0.0"
  exemples: "Valorise ce stock au coût moyen pondéré ; Compare le CUMP et le premier entré premier sorti ; Contrôle cet inventaire avec les mouvements de l'année ; Quels articles faut-il déprécier ?"
  entrees: "Les mouvements de stock : article, date, type, quantité, coût unitaire hors taxes ; L'inventaire physique, avec les prix de vente si possible ; La méthode utilisée l'an dernier"
  resultat: "Un classeur Excel : synthèse, valeur de chaque article selon trois méthodes, détail mouvement par mouvement"
---

# Valorisation d'un stock

Le script calcule trois valeurs pour chaque article, vérifie les quantités et n'arrondit qu'à la fin. La méthode, elle, ne se choisit pas : c'est celle des exercices précédents.

## Étape 1 : réunir les informations

1. **Les mouvements** de l'exercice, en CSV ou Excel. Une ligne par mouvement :

| Article | Date | Type | Quantité | Coût unitaire HT |
|---|---|---|---|---|
| A | 01/01/2025 | Stock de départ | 100 | 10,00 |
| A | 10/02/2025 | Entrée | 50 | 13,00 |
| A | 15/03/2025 | Sortie | 120 | |

2. **L'inventaire physique** : article, quantité comptée et, si possible, prix de vente et frais de vente.
3. **La méthode de l'an dernier**. La demander si elle n'est pas connue.

Le coût d'entrée est hors taxes récupérables, remises déduites, avec les frais d'approche (transport, douane). Demander si ces frais sont compris. Ne jamais inventer un coût ni une quantité.

## Étape 2 : calculer

`python scripts/tableau.py mouvements.csv` montre les titres et les premières lignes : vérifier que le fichier est bien lu. Puis :

```bash
python scripts/valoriser.py mouvements.csv --inventaire inventaire.csv \
  --debut 01/01/2025 --fin 31/12/2025 --methode cump --methode-precedente cump -o stock.xlsx
```

| `--methode` | Calcul |
|---|---|
| `cump` | coût moyen pondéré, recalculé après chaque entrée |
| `cump-periode` | coût moyen pondéré de toute la période, stock de départ compris |
| `peps` | premier entré, premier sorti |

Sans `--methode`, le classeur compare les trois et demande de choisir.

Code de sortie 0 : classeur créé. Code 2 : rien n'est écrit, le message donne les lignes à corriger. Un retour client se saisit en entrée au coût d'origine, un retour fournisseur en sortie.

Bibliothèque nécessaire : `openpyxl`.

## Étape 3 : répondre

Commencer par la valeur du stock selon la méthode retenue et la variation par rapport au départ. Puis les points à vérifier, dans cet ordre :
- **stock négatif** : une entrée manque ou une date est fausse. Seule la moyenne de la période est donnée, à titre provisoire. Faire corriger avant de comptabiliser ;
- **article absent de l'inventaire**, ou écart entre compté et attendu. La quantité comptée est retenue : l'écart passe dans le coût des sorties, mais il doit être expliqué ;
- **dépréciation à étudier** : le prix de vente, moins les frais de vente, est sous le coût ;
- **changement de méthode** : il se justifie et se mentionne en annexe. Il ne se choisit pas pour améliorer le résultat.

Proposer les écritures seulement si l'utilisateur les demande : annulation du stock de départ, constatation du stock final, dépréciation éventuelle. Comptes habituels : 37 et 6037 pour des marchandises, 31 et 6031 pour des matières premières, 35 et 7135 pour des produits finis, 397 et 6817 pour une dépréciation de marchandises. Faire confirmer.

## Limites

- Le coût de production d'un produit fabriqué n'est pas calculé : il faut l'apporter.
- Un article identifiable à l'unité (véhicule, œuvre, chantier) s'évalue à son propre coût, pas par une moyenne.
- Le prix de vente ne dit pas tout : demander aussi les articles abîmés, périmés ou sans vente depuis longtemps.
- Règles et sources : `references/regles.md`.
