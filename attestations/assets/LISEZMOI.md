# Logo et signature (à fournir par votre cabinet)

Ce skill est un **modèle** : il ne contient volontairement ni logo ni
signature réels. Le script `scripts/generate_attestation.py` les cherche ici :

- `assets/logo.png` — le logo de votre cabinet (en-tête). Absent, le nom du
  cabinet s'affiche en toutes lettres à la place.
- `assets/signature.png` — votre signature manuscrite (sur fond transparent,
  ~600 px de large). Absente, le bloc signature reste vide.

## Personnaliser le modèle

1. Déposez `logo.png` et `signature.png` dans ce dossier.
2. Ouvrez `scripts/generate_attestation.py` et remplacez les valeurs du
   dictionnaire `CABINET` (nom, adresse, code postal, téléphone, email,
   SIRET) ainsi que `SIGNATAIRE_DEFAUT` et `NUMERO_ORDRE_DEFAUT` par les
   informations de votre cabinet.
3. L'accent de couleur (`ACCENT_DEFAULT`, bordeaux par défaut) et les polices
   se règlent dans le script et dans `scripts/style.css`.

Aucune de ces informations ne doit figurer dans le JSON de configuration :
elles sont figées dans le script pour rester cohérentes sur toutes vos
attestations.
