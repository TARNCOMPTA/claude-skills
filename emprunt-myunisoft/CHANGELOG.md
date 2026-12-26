# Journal des changements

## 1.2.0

- Nouveau : montants de clôture (capital restant dû et son échéancier, intérêts courus, charge de l'exercice).
- La première ligne fausse du tableau est désignée, et les soldes 164 et 661 sont comparés.

## 1.1.0

- Correction : une durée ou une première échéance fausse ne donne plus le statut « prêt à importer ».
- Nouveau contrôle des intérêts ligne par ligne, qui désigne la ligne mal lue.
- Échéances en double et montants négatifs signalés, échéances remises dans l'ordre.
- Date impossible, compte manquant ou montant illisible : message clair, aucun ZIP produit.
- Apostrophes et tirets typographiques, « œ » et « € » ne deviennent plus des « ? ».

## 1.0.0

- Première version.
