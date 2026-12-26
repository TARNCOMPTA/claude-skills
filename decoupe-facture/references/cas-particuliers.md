# Décrire les pièces : format et cas difficiles

## Les champs de `pieces.json`

| Champ | Obligatoire | Contenu |
|---|---|---|
| `page` | oui | image produite par `rendre`, par exemple `pages/scan_p1.png` |
| `cadre` | oui | `[gauche, haut, droite, bas]` en pixels de cette image |
| `angle` | non | degrés à appliquer, positif = sens inverse des aiguilles d'une montre |
| `masques` | non | rectangles à blanchir, dans le repère de la page |
| `couleur` | non | `true` pour garder la couleur (tampons, manuscrit, bordereaux) |
| `date` | non | `AAAA-MM-JJ`, ou `null` si elle est illisible |
| `nature` | non | `Facture`, `Ticket de caisse`, `Avoir`… |
| `fournisseur` | non | nom lu sur la pièce |
| `montant` | non | TTC, nombre ou texte (`42.5`, `"42,50"`), négatif pour un avoir |

Le nom du fichier est `date_nature_fournisseur_montant.pdf`. Une donnée absente
devient `DATE-A-VERIFIER` ou `MONTANT-A-VERIFIER`.

## Trouver l'angle

- Pièce à l'envers : `180`.
- Haut de la pièce tourné vers la droite : `90` ; vers la gauche : `-90`.
- Pièce penchée vers la droite de quelques degrés : angle positif (`7`). Vers la
  gauche : angle négatif. Une ligne de texte doit être horizontale sur la planche.

Prendre un cadre un peu plus large que la pièce avant de la tourner : les coins
ne sont ainsi pas coupés.

## Cas difficiles

| Situation | Que faire |
|---|---|
| Deux tickets se chevauchent | un cadre par ticket, et un masque sur le morceau du voisin |
| Le script annonce un recouvrement | regarder les deux PDF : resserrer un cadre ou ajouter un masque |
| Facture sur deux pages | une seule page par PDF : garder la page du total et le signaler |
| Recto et verso d'un même ticket | garder le côté qui porte le total |
| Facturette CB agrafée sur la facture | c'est la même dépense : ne pas en faire deux pièces, le signaler |
| Ticket thermique pâle | `couleur: true`, et demander un nouveau scan si le total reste illisible |
| Pièce coupée au bord du scan | la produire, et la citer dans les points à vérifier |
| Montant en devise | mettre `null` et le signaler : le nom du fichier suppose des euros |

## Messages du script

| Message | Sens |
|---|---|
| `cadre … hors de la page` | coordonnées prises sur une autre image ou une image réduite |
| `aucune pièce découpée dans …` | une page entière a peut-être été oubliée |
| `page presque blanche` | le cadre vise une zone vide |
| `… n'est pas vide, choisir un dossier neuf` | évite de mélanger deux lots |
