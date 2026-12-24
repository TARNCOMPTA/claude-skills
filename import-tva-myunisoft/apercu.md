Exemple fictif : deux CA3 (janvier et février) d'un même dossier. Extrait de la feuille `TVA` à importer :

| NODOSSIER | ETAT | ZONE | VALEUR | PERIODE |
|---|---|---|---|---|
| 000123 | 3310CA3 | CA | 1000 | 202601 |
| 000123 | 3310CA3 | FP | 1000 | 202601 |
| 000123 | 3310CA3 | HB | 500 | 202601 |
| 000123 | 3310CA3 | HD | 300 | 202602 |

Le rapport de contrôle qui l'accompagne (extrait) :

```
[OK] 01.pdf | SIREN 123456789 | 202601 | NODOSSIER 000123 | 8 zones | crédit 300
[OK] 02.pdf | SIREN 123456789 | 202602 | NODOSSIER 000123 | 10 zones | TVA due 600

2 déclaration(s), 0 erreur(s), 0 alerte(s).
```
