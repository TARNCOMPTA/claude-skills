# Schéma de configuration — Attestations

Le générateur `scripts/generate_attestation.py` consomme un fichier JSON décrivant
le contenu de l'attestation. La charte graphique (logo, couleurs, polices, en-tête,
pied de page, bloc signature) est **figée dans le script** : le JSON ne contient
que le contenu variable.

## Structure générale

```json
{
  "beneficiaire": {
    "nom": "RAISON SOCIALE OU NOM",
    "siren": "812 345 678 00021",
    "adresse": "Adresse complète"
  },
  "objet": "Paragraphe d'objet de l'attestation (texte libre).",
  "sections": [],
  "mention_finale": "Phrase de clôture adaptée au destinataire.",
  "fait_a": "votre ville",
  "fait_le": "2025-06-26"
}
```

## Champs

| Champ | Obligatoire | Description |
|-------|-------------|-------------|
| `beneficiaire.nom` | recommandé | Dénomination ou nom du client. |
| `beneficiaire.siren` | non | SIREN ou SIRET. Omis → cellule masquée. |
| `beneficiaire.adresse` | non | Adresse du bénéficiaire. Omis → cellule masquée. |
| `objet` | recommandé | Corps principal de l'attestation, sous le titre « Objet de l'attestation ». Les retours à la ligne sont conservés. |
| `sections` | non | Liste de sections structurées complémentaires (voir ci-dessous). |
| `mention_finale` | non | Phrase de clôture. Défaut : mention « pour servir et valoir ce que de droit ». |
| `fait_a` | non | Lieu. Défaut : `votre ville`. |
| `fait_le` | non | Date ISO `AAAA-MM-JJ`, convertie en « 26 juin 2025 ». Défaut : date du jour. |
| `accent` | non | Couleur d'accent hex. Défaut : `#8d1f4f` (bordeaux du cabinet). À ne pas changer sans raison. |
| `soussigne_nom` | non | Signataire. Défaut : `Prénom NOM`. |
| `numero_ordre` | non | N° au Tableau de l'Ordre. Défaut : `0000000000`. |

Les coordonnées du cabinet (y compris le **SIRET 000 000 000 00000**, affiché en
en-tête et dans le pied de page), la qualité du signataire, l'image de signature
et les mentions légales du pied de page sont gérées par le script (constantes
`CABINET`, `SIGNATAIRE_DEFAUT`, etc.). Le document ne comporte plus de champ
« Référence ».

## Sections structurées (`sections`)

Chaque section reprend le style « pastille + intitulé en bordeaux » du modèle.
Trois types :

### `rows` — paires libellé → valeur (lignes alternées)
```json
{
  "titre": "Chiffre d'affaires de l'exercice 2024",
  "type": "rows",
  "lignes": [
    {"libelle": "Ventes de marchandises", "valeur": "1 248 900 €"},
    {"libelle": "Chiffre d'affaires total HT", "valeur": "1 435 440 €"}
  ]
}
```

### `table` — tableau multi-colonnes (en-tête bordeaux)
La dernière colonne est automatiquement mise en valeur (bordeaux, gras, alignée à droite).
```json
{
  "titre": "Évolution sur trois exercices",
  "type": "table",
  "entetes": ["Exercice", "CA HT", "Variation"],
  "lignes": [
    ["2022", "1 302 110 €", "—"],
    ["2023", "1 388 700 €", "+6,6 %"]
  ]
}
```

### `text` — paragraphe libre
```json
{
  "titre": "Précisions",
  "type": "text",
  "contenu": "Texte libre. Les retours à la ligne sont conservés."
}
```

## Conseils de formatage

- **Montants** : les saisir déjà formatés en chaîne (`"1 435 440 €"`), espaces des
  milliers compris. Le script ne recalcule rien et n'invente aucun chiffre.
- **Dates dans le texte** : écrire en toutes lettres (« exercice clos le 31 décembre 2024 »).
- **Une page** : une attestation typique (intro + bénéficiaire + objet) tient sur une page.
  Les sections nombreuses ou volumineuses peuvent déborder sur une 2ᵉ page ; les blocs
  (cartes, tableaux, signature) ne se coupent jamais en travers d'une page.

## Templates par type d'attestation

- **CA / résultat** : `objet` introductif + section `rows` ou `table` des montants. `mention_finale` orientée banque.
- **Honoraires** : `objet` attestant le montant d'honoraires perçu + section `rows` par exercice.
- **Cotisations sociales** : `objet` attestant le paiement à jour + éventuelle section `table` (organisme, période, montant).
- **Tenue de comptabilité** : `objet` seul attestant la mission, sans chiffres.
- **Qualité de dirigeant/associé** : `objet` seul, sans bénéficiaire-entreprise si la personne physique est le sujet.
- **Rémunération / dividendes** : `objet` attestant l'absence ou le montant (cf. exemple KAMPA).
