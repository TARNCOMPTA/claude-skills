---
name: remboursement-tva
description: Prépare une demande de remboursement de crédit de TVA à partir du FEC. Rapproche le crédit de la déclaration avec la comptabilité, explique d'où il vient, dresse la liste des factures avec TVA et leur date de paiement, et signale les points fragiles avant l'administration (doublons, voitures, logement, services non payés, factures non parvenues). Utiliser ce skill dès que l'utilisateur parle de remboursement de TVA, de crédit de TVA, de formulaire 3519, de la liste des factures demandée par les impôts, ou veut contrôler la TVA déductible d'un FEC.
license: MIT
metadata:
  category: Fiscalité
  version: "1.0.0"
  exemples: "Prépare le remboursement de TVA à partir de ce FEC ; Le SIE demande la liste des factures, sors-la ; Pourquoi ce client a-t-il un crédit de TVA ? ; Contrôle la TVA déductible du trimestre"
  entrees: "Le FEC de l'exercice, même provisoire ; La dernière déclaration de TVA ; La période où le crédit s'est formé"
  resultat: "Un classeur Excel : synthèse, factures, points à vérifier et relevé à joindre à la demande"
---

# Remboursement de crédit de TVA

Le service des impôts vérifie trois choses : le montant du crédit, son origine et les factures. Ce skill prépare les trois, et cherche les faiblesses avant lui.

## Étape 1 : réunir les informations

1. **Le FEC** de l'exercice, jusqu'à la fin de la période demandée. Il n'a pas besoin d'être définitif.
2. **La dernière déclaration** : le crédit affiché.
3. **La période** où le crédit s'est formé, et la périodicité des déclarations.

Demander aussi si c'est une première demande et si le RIB a changé.

## Étape 2 : vérifier le droit au remboursement

| Demande | Seuil |
|---|---|
| En cours d'année | 760 € |
| Fin d'année | 150 € |

Ces règles changent en 2027 avec la fin du régime simplifié : relire `references/regles.md` et la page officielle avant de conclure. Ne jamais inventer un seuil ou une date limite.

## Étape 3 : lancer l'analyse

```bash
python scripts/dossier_tva.py 123456789FEC20251231.txt --fin 30/06/2025 --credit "5 524,68" -o dossier.xlsx
```

| Option | Rôle |
|---|---|
| `--debut`, `--fin` | période où le crédit s'est formé, en JJ/MM/AAAA. Par défaut, tout l'exercice |
| `--credit` | crédit de la déclaration, comparé à la comptabilité |
| `--debits` | ne pas signaler les services non payés, si les fournisseurs ont opté pour les débits |

Code de sortie 0 : classeur créé. Code 2 : rien n'est écrit, le message dit pourquoi. `python scripts/analyse.py FEC --compte 445` affiche les comptes de TVA et `python scripts/lecture_fec.py FEC` contrôle la forme du fichier.

Bibliothèque nécessaire : `openpyxl`.

## Étape 4 : examiner les points signalés

Le classeur contient les feuilles Synthèse, Factures, À vérifier et Relevé à joindre. Le script signale, il ne tranche pas. Pour chaque facture signalée, **ouvrir la pièce** :
- **doublon** : même fournisseur, même numéro, même TVA ;
- **voiture, logement, cadeau, transport** : la TVA est souvent non déductible, mais un utilitaire ou un client logé changent la réponse ;
- **service non payé** : la TVA se déduit au paiement, sauf si le fournisseur a opté pour les débits ;
- **facture non parvenue** : pas de déduction sans facture ;
- **taux au-dessus de 20 %** : erreur de saisie, ou TVA étrangère à demander autrement ;
- **ventes sans TVA** : une exportation donne droit à déduction, une activité exonérée non.

Un écart entre la déclaration et la comptabilité se règle avant d'envoyer la demande.

## Étape 5 : répondre

1. L'avis : **prêt**, **prêt sous réserve** ou **à corriger**, et le montant à demander.
2. L'origine du crédit en trois phrases simples, à reprendre dans la demande : par exemple un investissement, des exportations, un début d'activité.
3. Les corrections à faire, avec leur montant.
4. Les pièces à joindre : les plus grosses factures, le relevé, le RIB si besoin.

Dans le relevé, l'adresse des fournisseurs est à compléter : le FEC ne la contient pas. Ne rien envoyer à l'administration : l'utilisateur dépose la demande lui-même.

## Limites

- Le FEC ne montre ni la facture ni ses mentions. Une facture au nom d'un tiers ou sans numéro de TVA ne se voit pas.
- La date de paiement vient du lettrage des fournisseurs. Sans lettrage, le script le dit.
- Les véhicules, hôtels et cadeaux sont repérés par des mots du libellé : la liste n'est pas complète.
- Le coefficient de déduction d'une entreprise partiellement exonérée n'est pas calculé.
