# Colonnes, configuration et corrections automatiques

## Colonnes lues dans l'export

Noms par défaut (export de type Quadra). Ils se changent dans `--config`, clé `source`.

| Clients : champ | Colonne | Articles : champ | Colonne |
|---|---|---|---|
| `code` (obligatoire) | CodeTiers | `reference` (obligatoire) | CodeArticle |
| `nom` (obligatoire) | Nom | `designation` (obligatoire) | Libelle1 |
| `particulier` | Particulier | `note` | BlocNote |
| `adresse` | Adresse1 | `unite` | Mesure |
| `complement` | Adresse2 | `tva` | FamilleTVA |
| `cp` | CodePostal | `famille` | FamilleComptableArt |
| `ville` | Ville | `pu_ht` | PVHT |
| `pays` | CodePays | `prix_achat` | PANet |
| `siret` | SIRET | | |
| `telephone` | Tel1 | | |
| `email` | Email | | |

Séparateur point-virgule, virgule ou tabulation, encodage UTF-8 ou Windows : reconnus seuls.

## Exemple de `--config`

```json
{
  "source": {"code": "Numero", "nom": "Client", "particulier": "Genre"},
  "cible": {"nom": "Raison sociale / Nom"},
  "unites": {"PCE": "Unité"},
  "tva": {"T1": 20, "T2": 5.5},
  "services": ["SER", "MO"]
}
```

- `source` : champ → colonne de l'export.
- `cible` : champ → en-tête exact du modèle, si une colonne n'est pas reconnue.
- `unites` et `tva` : codes de l'ancien logiciel → valeur attendue par Evoliz.
- `services` : débuts de famille comptable qui désignent une prestation.

## Ce que le script corrige seul

| Donnée | Traitement | Signalé |
|---|---|---|
| Code postal à 4 chiffres | zéro ajouté devant | oui |
| Téléphone à 9 chiffres | zéro ajouté devant (France) | non |
| 06, 07, +33 6, +33 7 | placé dans la colonne Portable | non |
| SIREN et TVA intracommunautaire | calculés d'après le SIRET | non |
| SIRET rempli de zéros | traité comme absent | oui, pour un professionnel |
| SIRET abîmé (1,23457E+13) | laissé vide | oui |
| SIRET à clé fausse | conservé | oui |
| Ligne en double | première ligne gardée | oui, si les données diffèrent |

## Ce qui reste à décider avec l'utilisateur

- Professionnels sans SIRET : les compléter, les exclure ou les passer en Particulier.
- Même SIRET sous plusieurs codes : établissement unique saisi deux fois, ou vrais doublons ?
- Codes TVA et unités inconnus : demander leur sens, ne pas le supposer.
