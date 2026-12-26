---
name: attestations
description: Génère des attestations PDF professionnelles pour votre cabinet d'expertise comptable. Utiliser ce skill chaque fois que l'utilisateur demande la production d'une attestation pour un client, quel que soit le type — attestation de chiffre d'affaires, attestation comptable, attestation d'honoraires, attestation de tenue de comptabilité, attestation de paiement de salaires/cotisations, attestation de qualité de dirigeant ou d'associé, attestation pour banque/financement, ou toute autre attestation signée par l'expert-comptable. Déclencher dès que l'utilisateur écrit "attestation", "fais-moi une attestation", "atteste le CA de", "attestation pour [client]", "attestation banque", "attestation d'honoraires", ou demande un document signé du cabinet certifiant des éléments comptables/financiers. Le livrable est un PDF élégant en charte bordeaux personnalisable (accent #8d1f4f, titre « Attestation » en Fraunces, texte Inter), avec en-tête logo, encadré bénéficiaire, sections à pastille, bloc signature et pied de page légal, prêt à être signé via JeSignExpert.
license: MIT
metadata:
  category: Documents client
  version: "2.0.1"
  exemples: "Fais une attestation de chiffre d'affaires pour la banque de ce client ; Prépare une attestation de tenue de comptabilité ; Atteste les honoraires versés par ce client en 2025"
  entrees: "Le type d'attestation, les coordonnées du client et les chiffres à attester"
---

# Skill : Attestations

Génère une attestation PDF au design du cabinet : page A4 blanche, accent **bordeaux #8d1f4f**, titre **« Attestation »**
en **Fraunces** (serif), texte en **Inter**, en-tête logo + coordonnées, encadré
bénéficiaire à coins arrondis, intitulés de section à pastille, bloc signature avec
cachet, et pied de page légal pleine largeur.

Le PDF est dessiné avec **ReportLab**. Les polices Fraunces et Inter sont fournies
dans `assets/fonts/`.

**Première utilisation** : compléter `assets/cabinet.json` (coordonnées, signataire,
n° d'ordre, couleur) et déposer le logo et la signature, voir `assets/LISEZMOI.md`.
Le script prévient tant que les coordonnées d'exemple sont en place.

## Quand déclencher

Dès que l'utilisateur demande une attestation signée par le cabinet. Exemples :

- "fais-moi une attestation de CA pour [client]"
- "attestation comptable pour la banque de [client]"
- "atteste les honoraires perçus de [client] sur 2024"
- "attestation de tenue de comptabilité pour [client]"
- "attestation de rémunération / d'absence de dividende du gérant"
- "attestation pour MSA / Pôle Emploi / URSSAF / dossier de financement"

## Workflow

### Étape 1 — Collecte des données

Identifier avant de générer :

1. **Type d'attestation** (CA, honoraires, cotisations, tenue de compta, dirigeant, rémunération, financement…).
2. **Bénéficiaire / client** : raison sociale ou nom, SIREN/SIRET, adresse.
3. **Données à attester** : tous les chiffres / faits à reprendre — **jamais inventés**.
4. **Destinataire** (oriente la mention finale) : banque, administration, MSA, URSSAF…
5. **Date** : date du jour par défaut. **Lieu** : votre ville par défaut.

**Ne jamais inventer de chiffres.** Si une donnée manque, la demander à l'utilisateur
(question courte et précise). Les données clients peuvent
être récupérées via le CRM du cabinet (si disponible) ou la messagerie, si pertinent.

### Étape 2 — Préparation du JSON

Construire un fichier de config selon `references/structure_config.md`. Squelette :

```json
{
  "beneficiaire": {
    "nom": "RAISON SOCIALE",
    "siren": "812 345 678 00021",
    "adresse": "Adresse complète"
  },
  "objet": "Corps de l'attestation (texte libre).",
  "sections": [
    {"titre": "...", "type": "rows", "lignes": [{"libelle": "...", "valeur": "1 234 €"}]}
  ],
  "mention_finale": "…pour servir auprès des établissements bancaires…",
  "fait_a": "votre ville",
  "fait_le": "2025-06-26"
}
```

- `objet` = corps principal (paragraphe sous « Objet de l'attestation »).
- `sections` (optionnel) = blocs structurés complémentaires de type `rows`, `table` ou `text`.
- Les coordonnées du cabinet et le signataire viennent de `assets/cabinet.json`, les mentions légales du script : ne pas les mettre dans le JSON de l'attestation.
- Le document ne comporte **pas** de champ « Référence ».

### Étape 3 — Génération du PDF

```bash
python3 scripts/generate_attestation.py config.json <NomClient>_Attestation_<AAAAMMJJ>.pdf
```

Le script refuse (code 1, aucun PDF) : bénéficiaire ou objet absent, montant vide,
date impossible, ligne de tableau incomplète, texte à compléter oublié (`[montant]`,
`XXX`). Demander alors la donnée à l'utilisateur, ne pas la deviner.

Nommage de sortie : `<NomClient>_Attestation_<AAAAMMJJ>.pdf`.

### Étape 4 — Vérification visuelle

Avant de remettre le fichier, convertir chaque page en image (`pypdfium2`) et
contrôler le rendu : montants, nom du client, coupures. Remettre ensuite le PDF.

En cas de modification demandée (libellés, chiffres, mention…), **modifier le JSON et
regénérer**. Ne pas réécrire le script sauf demande explicite de changement
durable de charte.

## Charte graphique (figée)

Appliquée automatiquement :

- **Accent** : bordeaux `#8d1f4f`, modifiable dans `assets/cabinet.json`.
- **Titre** « Attestation » : Fraunces SemiBold ; **texte** : Inter.
- **En-tête** : logo `assets/logo.png` à gauche, coordonnées du cabinet à droite.
- **Bénéficiaire** : carte à bordure fine arrondie, intitulé à pastille bordeaux.
- **Sections** : `rows` (lignes alternées, valeur en bordeaux), `table` (en-tête bordeaux, dernière colonne mise en avant), `text` (paragraphe).
- **Signature** : « Fait à / Le » à gauche, image `assets/signature.png` + nom & qualité à droite.
- **Pied de page** : encadré gris pleine largeur avec mentions légales.

Les coordonnées, le signataire et la couleur se changent dans `assets/cabinet.json`, une
fois pour toutes les attestations.

## Bonnes pratiques rédactionnelles

- **Montants** : fournis déjà formatés (`"1 435 440 €"`). Le script ne calcule rien.
- **Dates dans le texte** : en toutes lettres (« exercice clos le 31 décembre 2024 »).
- **`fait_le`** : ISO `AAAA-MM-JJ` → converti en « 26 juin 2025 ».
- **Mention finale**, selon le destinataire :
  - Banque : *« …pour servir auprès des établissements bancaires dans le cadre d'une demande de financement. »*
  - Administration : *« …pour servir auprès des organismes administratifs. »*
  - Générique : *« …pour servir et valoir ce que de droit. »*
- **Signataire** : celui de `assets/cabinet.json`.

## Anti-patterns à éviter

- ❌ Inventer des chiffres non fournis par l'utilisateur.
- ❌ Mettre l'en-tête, le pied de page, la signature ou les coordonnées dans le JSON (gérés par le script).
- ❌ Produire autre chose qu'un PDF (pas de sortie HTML/Excel sauf demande).
- ❌ Changer l'accent ou les polices sans demande explicite — ils définissent l'identité du document.

## Ressources

- `scripts/generate_attestation.py` — Générateur PDF.
- `assets/cabinet.json` — Coordonnées du cabinet, signataire, couleur.
- `assets/logo.png` — Logo de l'en-tête.
- `assets/signature.png` — Signature manuscrite intégrée au bloc signature.
- `assets/fonts/` — Polices Fraunces et Inter (TTF) embarquées.
- `references/structure_config.md` — Schéma JSON détaillé + templates par type d'attestation.

## Dépendances

Python 3 et `reportlab`, déjà présents dans Claude. `pypdfium2` pour la vérification
visuelle, facultatif.
