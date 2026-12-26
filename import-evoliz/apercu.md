Exemple fictif. Extrait du modèle clients rempli :

| Code | Société / Nom | Type | SIREN | Code postal | Portable |
|---|---|---|---|---|---|
| C001 | EXEMPLE SARL | Professionnel | 123456782 | 01000 | |
| C002 | Mme MODÈLE | Particulier | | 31000 | 0600000000 |

Le SIREN et la TVA intracommunautaire sont déduits du SIRET. Les points à vérifier sont listés à part :

```
C003 MENUISERIE EXEMPLE : code postal complété en 01000, à vérifier.
C004 GARAGE EXEMPLE : professionnel sans SIRET, Evoliz refusera probablement la ligne.
SIRET 12345678200010 présent sous plusieurs codes : C001, C009.
```
