---
name: encaissements-en-ligne
description: Transforme l'export d'une plateforme d'encaissement (Stripe, SumUp, GoCardless ou autre) en écritures comptables prêtes à importer. Reprend les ventes au montant brut, isole les commissions et leur TVA, suit les remboursements et les litiges, contrôle le solde de la plateforme et retrouve chaque virement sur le relevé de banque. Utiliser ce skill dès que l'utilisateur fournit un export Stripe, SumUp ou GoCardless, demande de comptabiliser des paiements par carte ou des prélèvements en ligne, de convertir un export en FEC, d'expliquer un virement net de commissions ou un compte d'attente qui ne se solde pas.
license: MIT
metadata:
  category: Banque & imports
  version: "1.0.0"
  exemples: "Comptabilise cet export Stripe de novembre ; Transforme l'export SumUp en écritures à importer ; Le virement GoCardless ne correspond pas aux factures, explique l'écart ; Rapproche les virements Stripe de ce relevé de banque"
  entrees: "L'export CSV ou Excel de la plateforme ; Les comptes à utiliser, et si les ventes sont déjà facturées en comptabilité ; La facture de commissions et le relevé de banque, si possible"
  resultat: "Un fichier d'écritures à importer (18 colonnes du FEC) et un classeur Excel de contrôle"
---

# Encaissements en ligne : de l'export aux écritures

La banque reçoit un montant net, après commissions, qui regroupe plusieurs ventes. Ce skill repart de l'export de la plateforme pour retrouver les ventes brutes, les commissions et les virements.

## Étape 1 : réunir les informations

L'export, en CSV. Celui qui convient :
- **Stripe** : Soldes, toutes les transactions, Exporter ; ou un rapport détaillé qui contient les virements ;
- **GoCardless** : l'export des transactions d'un ou de plusieurs versements (*Payout breakdown*, *Payout reconciliation*) ;
- **SumUp** : le rapport détaillé des transactions, avec les colonnes *Transaction type* et *Payout ID*.

Puis, **toujours demander** :
1. **les ventes sont-elles déjà en comptabilité**, par des factures ou un logiciel de caisse ? C'est la question la plus importante : si oui, l'encaissement solde le client ; sinon, il crée la vente. Se tromper compte le chiffre d'affaires deux fois ;
2. les comptes : attente de la plateforme, clients ou ventes, commissions, TVA ;
3. ce que dit la **facture de commissions** : TVA facturée, autoliquidation ou exonération ;
4. si le journal de banque contient déjà les virements reçus ;
5. le solde de la plateforme au début et à la fin de la période.

Ne jamais deviner un compte, un taux ou un traitement de TVA.

## Étape 2 : vérifier la lecture

```bash
python scripts/lecture_export.py export.csv
```

Contrôler la plateforme reconnue, les colonnes et le nombre d'opérations par type. Si l'export n'est pas reconnu, indiquer les colonnes : `--colonnes "date=Jour,brut=Montant,frais=Commission,net=Net,type=Nature"`. Pour un type inconnu, demander à l'utilisateur ce que c'est, puis `--types "topup=vente"`. Même option pour un statut inconnu : `--types "a verifier=ignorer"`.

## Étape 3 : écrire les paramètres

`python scripts/encaissements.py --modele` affiche un modèle. À enregistrer en JSON et à garder pour les mois suivants :

```json
{
  "journal": "STR", "journal_libelle": "Stripe", "compte_attente": "51180000",
  "ventes": {"mode": "client", "compte": "41100000"},
  "commissions": {"compte": "62780000", "tva": "autoliquidation", "taux": 20,
                  "compte_tva_due": "44520000", "compte_tva_deductible": "44566000"},
  "compte_litiges": "46700000", "virements": "banque"
}
```

| Clé | Valeurs |
|---|---|
| `ventes.mode` | `client` : ventes déjà facturées, une ligne par paiement pour le lettrage. `vente` : ventes à créer, avec `tva` (taux) et `compte_tva`, regroupées par jour |
| `commissions.tva` | `aucune`, `autoliquidation` (avec `taux`), ou `facturee` avec `montant_tva` recopié de la facture, un mois à la fois |
| `virements` | `banque` : le journal de banque les contient déjà, rien n'est écrit. `ecrire` : les écrire ici, avec `compte_banque` |

## Étape 4 : créer les écritures

```bash
python scripts/encaissements.py export.csv --parametres stripe.json --banque releve.csv \
  --debut 01/11/2025 --fin 30/11/2025 --solde-depart 120,00 --solde-final 0,00 -o sortie
```

Le relevé de banque est un tableau Date, Libellé, Montant (ou Débit et Crédit). Lui donner dix jours de plus que la période, pour retrouver les derniers virements.

Code de sortie 0 : fichiers créés. Code 2 : rien n'est écrit, le message dit quoi corriger. Une ligne dont le net ne correspond pas, une opération en double, une autre devise que l'euro ou un solde qui ne tombe pas juste bloquent tout.

## Livrables

Dans `sortie` :
- `ecritures-….txt` : les écritures équilibrées, au format des 18 colonnes du FEC que la plupart des logiciels importent. C'est un fichier d'import, pas un FEC à remettre à l'administration ;
- `controle-….xlsx` : synthèse, écritures, opérations et virements.

Bibliothèque nécessaire : `openpyxl`.

## Étape 5 : répondre

Commencer par le résultat : ventes brutes, commissions, virements, solde. Donner ensuite les points à vérifier, dans l'ordre d'importance :
- un virement d'un **montant différent** ou introuvable en banque ;
- les **remboursements** : l'avoir existe-t-il ?
- les **litiges et retenues**, à suivre un par un ;
- la TVA des ventes et celle des commissions.

Le compte d'attente doit être égal au solde de la plateforme plus les virements en route. S'il en diffère, ne pas passer la différence en charges : chercher l'opération.

Après l'import, l'utilisateur lettre les clients et valide. Ne rien importer ni envoyer à sa place. L'export contient des noms de clients : ne pas le transmettre à un service extérieur.

## Limites

- Euros seulement : un compte en devises demande un cours pour chaque opération.
- Un seul taux de TVA en mode `vente`. Pour plusieurs taux, ou des ventes à l'étranger, enregistrer les ventes à part et utiliser le mode `client`.
- Un relevé de carte American Express n'est pas un encaissement : c'est un relevé de dépenses, à traiter comme un relevé de banque.
- Les plateformes changent leurs exports. Les colonnes de Stripe et de GoCardless viennent de leur documentation ; celles de SumUp, d'un outil public qui lit ses exports. `references/formats.md` donne le détail et les sources.
