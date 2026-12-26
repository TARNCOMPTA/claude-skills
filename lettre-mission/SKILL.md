---
name: lettre-mission
description: Génère une lettre de mission comptable en PDF pour une société à l'IS, un BIC, un BNC ou une SCI. Mission de présentation des comptes (norme NP 2300), lettre prête à signer. Comprend les prestations retenues, les honoraires donnés par le cabinet, le tableau de répartition des travaux et les conditions générales, adaptées selon que le client est professionnel ou non. Utiliser ce skill dès que l'utilisateur parle de lettre de mission, de contrat de mission, de LDM, d'engagement avec un nouveau client, de reprise de dossier à formaliser ou de renouvellement de mission. Refuse un honoraire manquant, une date impossible ou une prestation incohérente avec le régime du client.
license: MIT
metadata:
  category: Documents client
  version: "1.0.1"
  exemples: "Fais une lettre de mission pour cette SARL ; Prépare la lettre de mission d'une infirmière libérale ; Lettre de mission avec la paie pour ce nouveau client"
  entrees: "Les informations du client, les prestations retenues et vos honoraires"
  resultat: "Un PDF de 6 à 8 pages à relire et à signer : la lettre, la répartition des travaux et les conditions générales"
---

# Lettre de mission

Produit un PDF de 6 à 8 pages : la lettre (mission, limites, responsabilités, durée, prestations et
honoraires, mandat, signatures), l'annexe 1 « Répartition des travaux » et l'annexe 2 « Conditions générales ».

**Quand l'utiliser** : nouveau client, reprise d'un dossier, renouvellement ou changement de mission.
**Quand ne pas l'utiliser** : simple devis, audit, examen limité, attestation particulière, client consommateur.

Le script s'appuie sur `reportlab`, déjà présent dans Claude.

## Règles à respecter

1. **Ne jamais inventer un honoraire.** Il est fixé par l'expert-comptable, par écrit, avant la mission. S'il manque, le demander.
2. **Ne jamais deviner** le régime, les dates, le SIREN, le régime de TVA ou le statut du client. Chercher dans les documents fournis, sinon demander.
3. **Ne pas réécrire les clauses.** Une demande propre au dossier va dans `conditions_particulieres` ou `repartition`.
4. **Faire relire avant l'envoi.** Ce modèle n'est pas un modèle officiel de l'Ordre ; le cabinet le valide avec son assureur ou son conseil.

## Étapes

### 1. Régler le cabinet (une seule fois)

Compléter `assets/cabinet.json` : coordonnées, signataire, assureur, préavis, clauses facultatives. Voir `assets/LISEZMOI.md`.
`python3 scripts/mise_en_page.py essai.pdf` produit une page d'essai pour vérifier le logo, la couleur et la signature.
Si les coordonnées d'exemple sont encore là, le demander à l'utilisateur ; un autre fichier peut être donné avec `--cabinet`.

### 2. Réunir les informations

| Il faut | Exemples |
|---|---|
| Client | nom, adresse, SIREN, représentant et sa fonction |
| Statut | `professionnel`, ou `non-professionnel` pour une personne morale qui n'agit pas pour une activité professionnelle, comme une SCI familiale |
| Entité | forme juridique, activité, régime `IS`, `BIC`, `BNC` ou `SCI`, régime de TVA, dates d'exercice |
| Situation | reprise d'un confrère ? salariés ? commissaire aux comptes ? |
| Honoraires | un montant par cadre de prestations, au forfait ou à l'unité |
| Règlement | périodicité, mode, délai |

### 3. Choisir les prestations

```bash
python3 scripts/textes.py IS --paie
```

Présenter la liste à l'utilisateur, par cadre ; celles marquées `*` sont proposées par défaut. Lui faire valider les
prestations **et** l'honoraire de chaque cadre en une seule fois.

### 4. Remplir le fichier et générer

```bash
python3 scripts/genere_lettre.py modele IS mission.json --paie
python3 scripts/genere_lettre.py generer mission.json "Lettre de mission - CLIENT.pdf"
```

Tous les champs sont expliqués dans `references/structure_mission.md`.

### 5. Contrôler et remettre

| Code retour | Sens | Que faire |
|---|---|---|
| 0 | PDF produit | Vérifier les montants affichés, puis remettre |
| 2 | PDF produit, points à vérifier | Transmettre chaque point de la liste à l'utilisateur |
| 1 | Refus, aucun PDF | Corriger ou demander **toutes** les données listées, puis relancer |

Relire le PDF : page 1 (identité, dates), tableau des honoraires, annexe 1, bloc de signatures. Dire ensuite à l'utilisateur, en quelques lignes :

- le total HT et TTC, et l'échéancier ;
- la date limite pour mettre fin au contrat ;
- les clauses écartées pour ce client, s'il y en a, et les points à vérifier.

Ne jamais envoyer la lettre au client sans l'accord explicite de l'utilisateur.

## Ce que le script adapte seul

- **Annexe 1** : une prestation non retenue passe du côté du client.
- **Client non professionnel** : ni plafond de responsabilité, ni prescription réduite, ni indemnité de rupture, ni pénalités entre professionnels ;
  l'information annuelle sur la reconduction est ajoutée.
- **Choix du tribunal** : écrit seulement entre deux sociétés commerciales, hors sociétés d'exercice libéral.
- **Commissaire aux comptes** : un compte rendu de travaux remplace l'attestation.
- **Signature tardive** : si le préavis est déjà entamé, la lettre laisse au client une date limite plus lointaine.

Les textes officiels derrière chaque clause sont dans `references/sources.md`. Le lire avant de répondre à une question juridique sur la lettre.

## Cas particuliers

- **Consommateur** (particulier hors activité) : refusé, ce modèle ne prévoit ni rétractation ni médiateur.
- **Exercice de plus ou moins de 12 mois** : un forfait mensuel est compté sur la durée réelle ; vérifier les autres montants.
- **Paie** : cadre `social`, souvent facturé au bulletin. Sans quantité, demander le nombre de bulletins prévu sur l'exercice.
- **Prestation hors catalogue** : ligne libre avec `libelle` et `valeur`.
- **Signature électronique** : renseigner `ancre_signature` dans `assets/cabinet.json` si l'outil du cabinet repère un texte dans le PDF.
