# Logo et signature (à fournir par votre cabinet)

Ce skill est un **modèle** : il ne contient volontairement ni logo ni
signature réels. Le script `scripts/generate_attestation.py` les cherche ici :

- `assets/logo.png` — le logo de votre cabinet (en-tête). Absent, le nom du
  cabinet s'affiche en toutes lettres à la place.
- `assets/signature.png` — votre signature manuscrite (sur fond transparent,
  ~600 px de large). Absente, le bloc signature reste vide.

## Personnaliser le modèle

1. Déposez `logo.png` et `signature.png` dans ce dossier.
2. Ouvrez `cabinet.json`, dans ce même dossier, et remplacez les valeurs
   d'exemple par celles de votre cabinet : nom, adresse, téléphone, courriel,
   SIRET, signataire et numéro d'ordre.
3. La couleur se règle dans ce fichier aussi (`accent`, bordeaux par défaut).

Aucune de ces informations n'a besoin de figurer dans le JSON d'une attestation :
elles sont lues ici pour rester cohérentes sur toutes vos
attestations.
