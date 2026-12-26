# Réglages du cabinet

Ce skill est un modèle : il ne contient ni logo, ni signature, ni coordonnées réelles.

1. Ouvrir `cabinet.json` et remplacer les valeurs d'exemple.
2. Déposer, si besoin, `logo.png` et `signature.png` (fond transparent) dans ce dossier.
   Sans logo, le nom du cabinet s'affiche. Sans signature, l'espace reste vide.

## Valeurs de `cabinet.json`

| Clé | Rôle |
|---|---|
| `nom`, `forme`, `adresse`, `cp_ville`, `ville`, `tel`, `email`, `siret` | En-tête, pied de page et lieu de signature |
| `ordre` | Mention d'inscription à l'Ordre, en pied de page |
| `signataire` | Expert-comptable responsable de la mission |
| `assureur` | Nom et adresse de l'assureur de responsabilité civile professionnelle |
| `accent` | Couleur, au format `#RRVVBB` |
| `taux_tva` | Taux de TVA des honoraires, en % |
| `preavis_mois` | Préavis avant la clôture pour ne pas reconduire (1 à 6 mois) |

## Clauses facultatives

Avec `null`, la clause n'est pas écrite. **À décider avec votre assureur ou votre conseil.**

| Clé | Effet |
|---|---|
| `plafond_responsabilite` | Montant maximal en euros. Un plafond dérisoire est réputé non écrit |
| `prescription_ans` | Durée pour agir en responsabilité, de 1 à 10 ans |
| `indemnite_rupture_pourcent` | Indemnité réciproque si le contrat est rompu avant son terme, en % des honoraires annuels |
| `indice_revision` | Nom précis de l'indice qui révise les honoraires. Sans lui, toute hausse demande un accord écrit |
| `tribunal` | Tribunal choisi, écrit seulement entre sociétés commerciales |
| `ancre_signature` | Texte invisible repéré par votre outil de signature électronique |

Les trois premières clauses et le choix du tribunal sont écartés pour un client non professionnel.
