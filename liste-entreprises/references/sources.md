# Sources et contrôles

Vérifié le 26/12/2026.

## Source

API Recherche d'entreprises, éditée par la direction interministérielle du numérique : https://recherche-entreprises.api.gouv.fr/docs/ . Elle reprend le répertoire Sirene de l'INSEE. Accès libre, sans clé, sept questions par seconde au plus. Le script en pose cinq.

Pour vérifier une fiche à la main : https://annuaire-entreprises.data.gouv.fr

## Contrôle des numéros

- SIREN, 9 chiffres, et SIRET, 14 chiffres : clé de Luhn. Exception : les établissements de La Poste (SIREN 356 000 000), dont la somme des chiffres est un multiple de 5.
- Zéros manquants : rétablis seulement si le numéro complété a une clé juste. La ligne le signale.
- Un nombre du type 7,8E+13 a perdu ses derniers chiffres : il n'est pas récupérable.
- Numéro de TVA français : « FR », une clé de deux chiffres, puis le SIREN. Clé = (12 + 3 × (SIREN modulo 97)) modulo 97.

## Recherche par nom

Une réponse est retenue seulement si trois conditions sont réunies : un code postal ou une commune est donné, le nom officiel contient les mêmes mots, et une seule entreprise en activité correspond. Sinon, les cinq premières réponses sont proposées.

## Travailler sans Internet

`--reponses fichier.json` relit des réponses déjà enregistrées, avec pour clé la question posée. Les essais du skill l'utilisent, avec des entreprises inventées.
