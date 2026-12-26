---
name: fichier-sepa
description: Crée un fichier bancaire SEPA (XML) à déposer sur le site de la banque, à partir d'un tableau Excel ou CSV. Fait les virements (fournisseurs, salaires, remboursements) au format pain.001 et les prélèvements (honoraires, abonnements, loyers, cotisations) au format pain.008 avec leurs mandats. Contrôle les IBAN, montants, dates, doublons, totaux et changements de RIB, puis rend un récapitulatif PDF à valider. Vérifie aussi un fichier SEPA existant. Utiliser ce skill dès que l'utilisateur demande un fichier SEPA (ou « CEPA »), un fichier de virements ou de prélèvements, un virement groupé, une remise de prélèvements, un XML pour la banque, un pain.001 ou un pain.008, ou quand la banque refuse un tel fichier.
license: MIT
metadata:
  category: Banque & imports
  version: "1.0.1"
  exemples: "Fais-moi le fichier SEPA pour payer ces fournisseurs ; Prépare les virements de salaires de décembre à partir de ce tableau ; Crée le fichier de prélèvement des honoraires de janvier ; La banque refuse ce fichier SEPA, dis-moi pourquoi"
  entrees: "Un tableau Excel ou CSV avec les noms, IBAN et montants, et le compte émetteur ; Pour des prélèvements, l'identifiant créancier (ICS) et les mandats"
  resultat: "Un fichier XML à déposer sur le site de la banque et un récapitulatif PDF à valider"
---

# Fichier SEPA : virements et prélèvements

Un tableau en entrée, un fichier XML à déposer sur le site de la banque en sortie. **Ce fichier déplace de l'argent** : le skill le prépare, l'utilisateur le relit et le valide à la banque.

## Étape 1 : réunir les informations

Toujours : le tableau (nom, IBAN, montant, libellé), le nom et l'IBAN du compte émetteur, la date d'exécution.

Pour des prélèvements, en plus :
- l'**identifiant créancier SEPA (ICS)** de l'entreprise, attribué par la Banque de France à la demande de sa banque ;
- pour chaque client, la **référence unique du mandat (RUM)** et la **date de signature** du mandat.

Ce qui manque se demande. Ne jamais inventer, compléter ou « réparer » un IBAN, un ICS, une RUM ou une date de mandat. Un IBAN reçu par e-mail ou lu sur une image se fait confirmer.

Pas de tableau ? En fournir un vide à remplir, avec une feuille d'aide :

```bash
python scripts/lecture_tableau.py --modele virement -o virements.xlsx
python scripts/lecture_tableau.py --modele prelevement -o prelevements.xlsx
```

Les titres de colonnes habituels sont reconnus dans n'importe quel ordre. Pour voir ce qui est compris : `python scripts/lecture_tableau.py tableau.xlsx`.

## Étape 2 : créer le fichier

```bash
python scripts/genere_sepa.py virement fournisseurs.xlsx --nom "Société X" --iban "FR76 …" --date 08/01/2026 -o sortie
python scripts/genere_sepa.py prelevement honoraires.xlsx --nom "Société X" --iban "FR76 …" --ics "FR72 ZZZ 123456" --date 20/01/2026 -o sortie
```

Pour un émetteur régulier, ranger ses coordonnées dans un fichier JSON et passer `--emetteur emetteur.json` :

```json
{"nom": "Société X", "iban": "FR76…", "ics": "FR72ZZZ123456"}
```

| Option | Quand s'en servir |
|---|---|
| `--precedent ancien.xml` | **Dès qu'un fichier précédent existe** : signale les RIB changés, les nouveaux bénéficiaires et ce qui a déjà été envoyé |
| `--total 1234,56` | L'utilisateur a annoncé un total : le fichier est refusé s'il diffère |
| `--salaires` | Virements de paie : code « salaires », une seule ligne sur le relevé |
| `--comptabilisation global` ou `detail` | Une ligne au relevé pour tout le lot, ou une par opération |
| `--b2b` | Prélèvements interentreprises, avec des mandats B2B |
| `--version 2009` | La banque refuse la version 2019, utilisée par défaut |
| `--siret` | La banque demande le SIRET de l'émetteur |

## Livrables

Dans `sortie` :
- `virements-….xml` ou `prelevements-….xml` : le fichier à déposer à la banque, tel quel ;
- le même nom en `.pdf` : le récapitulatif à relire et à signer, tiré du fichier XML lui-même.

Code de sortie 0 : fichier créé. Code 2 : aucun fichier créé, le message donne chaque ligne à corriger. Une seule ligne fausse bloque tout : c'est voulu, un fichier partiel ferait croire que tout est payé.

La création du XML n'utilise que Python. Les tableaux Excel demandent `openpyxl`, le récapitulatif PDF `reportlab`.

## Étape 3 : traiter les points à vérifier

Ils n'empêchent pas la création du fichier, mais l'utilisateur doit y répondre avant l'envoi :
- **IBAN changé** : c'est la fraude au faux RIB la plus courante. Demander d'appeler le bénéficiaire à un numéro déjà connu, jamais à celui du message qui annonce le changement ;
- **doublon**, même montant ou déjà envoyé : faire confirmer ligne par ligne ;
- **moins de 14 jours avant un prélèvement** : demander si les clients ont été prévenus ;
- **mandat de plus de 36 mois** : demander la date du dernier prélèvement.

Ne pas supprimer une ligne sans l'accord de l'utilisateur. Après toute correction du tableau, relancer l'étape 2 : ne jamais modifier le XML à la main.

## Étape 4 : répondre

Donner le total, le nombre d'opérations, la date et le compte, puis les points à vérifier. Joindre le XML et le PDF. Rappeler de comparer le total à celui qu'affiche la banque après le dépôt.

Ne pas déposer le fichier ni valider l'opération à la place de l'utilisateur. Ces fichiers contiennent des coordonnées bancaires : ne pas les envoyer à un service extérieur.

## Contrôler un fichier existant

```bash
python scripts/verifie_sepa.py fichier.xml --liste
```

Fonctionne avec les fichiers d'autres logiciels : totaux, IBAN, références, caractères, mandats, dates, doublons. Pour en tirer un récapitulatif : `python scripts/recapitulatif.py fichier.xml`. Pour un IBAN ou un ICS isolé : `python scripts/regles_sepa.py "FR76 …"`.

## Limites

- Euros et zone SEPA seulement. Pas de virement international, ni d'option « virement instantané ».
- La clé d'un IBAN prouve qu'il est bien recopié, pas qu'il appartient à la bonne personne.
- Le changement d'identifiant créancier (ICS) d'un mandat n'est pas géré.
- Les heures limites et les options de comptabilisation dépendent du contrat avec la banque. Pour un premier envoi, commencer par un fichier d'une seule opération de faible montant.

`references/regles.md` donne les règles appliquées, leurs sources et les réponses aux refus courants.
