---
name: decoupe-facture
description: >
  Découpe un scan ou une photo contenant plusieurs factures ou tickets en un PDF
  lisible d'une page par pièce, nommé date_nature_fournisseur_montant, avec un
  ZIP prêt à importer dans MyUnisoft. Utiliser ce skill dès qu'on demande de
  découper, séparer ou isoler des factures, tickets ou justificatifs scannés
  ensemble.
license: MIT
metadata:
  category: Comptabilité
  tags: factures, scan, MyUnisoft, pré-comptabilité
  version: "1.1.1"
  exemples: "Découpe ce scan en une facture par PDF ; Sépare ces tickets de caisse photographiés ensemble ; Prépare ces justificatifs pour les importer dans MyUnisoft"
  entrees: "Un scan ou une photo contenant plusieurs factures ou tickets"
  resultat: "Un PDF d'une page par pièce, nommé avec la date, le fournisseur et le montant, et un ZIP à importer dans MyUnisoft"
---

# Découpe de factures

## Résultat attendu

Un PDF **d'une seule page** par pièce (une page en plus crée des doublons à
l'import), A4 portrait à 300 dpi, pièce droite et placée en haut, plus un ZIP.

## Méthode

Bibliothèques Python : `pillow` et `pypdfium2`, déjà présentes dans Claude. Travailler dans un
dossier neuf, distinct de celui des scans, avec `python3 -I`.

1. `python3 -I scripts/decoupe.py rendre scan.pdf -o pages` (images JPG et PNG
   acceptées). Ne pas utiliser `pdfimages` : l'image extraite peut être retournée.
2. **Regarder chaque page** et repérer le rectangle de chaque pièce. Traiter
   toutes les pages de tous les fichiers.
3. Écrire `pieces.json` (format en tête du script) : cadre, angle, masques sur
   les morceaux de pièces voisines, date, nature, fournisseur, montant TTC.
4. `python3 -I scripts/decoupe.py decouper pieces.json -o sortie`
5. `python3 -I scripts/decoupe.py controler sortie --pieces N`, où N est le nombre
   de pièces repérées à l'étape 2 : une page A4 par PDF, aucune blanche, aucune oubliée.
6. **Relire `sortie/planche.png`** : sens, redressement, rien de coupé. Corriger
   `pieces.json` et relancer dans un dossier neuf si besoin.

Nature : `Facture`, `Ticket de caisse`, `Ticket CB` (préciser carburant, etc.),
`Releve bancaire`, `Releve remise de cheques`, ou le libellé exact si ce n'est
pas une facture. Mettre `couleur: true` pour les bordereaux bancaires et les
pièces manuscrites. Montant négatif pour un avoir.

Cadres, angles, masques et cas difficiles : `references/cas-particuliers.md`.

## Règles

- Ne jamais retaper ni reconstituer une pièce : le PDF reste l'image du scan.
- Ne pas inventer un montant ou une date illisibles : laisser `null`, le fichier
  est marqué « à vérifier ».
- Deux tickets de même fournisseur et même montant à des dates différentes sont
  deux pièces distinctes : le signaler.

## Réponse

Courte : les fichiers, un tableau date / pièce / montant TTC, les points à
vérifier (bords coupés, chevauchements, manuscrit pâle). Si le scan est peu
lisible, conseiller un nouveau scan en 300 dpi, niveaux de gris, pièces
espacées. Rappeler de supprimer dans MyUnisoft les anciens imports avant de
réimporter.
