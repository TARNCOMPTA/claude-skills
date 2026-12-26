---
name: liste-entreprises
description: Complète une liste de clients, de fournisseurs ou de prospects avec les données officielles de l'annuaire des entreprises de l'État, à partir du SIREN, du SIRET ou du nom. Contrôle les numéros, rétablit les zéros enlevés par Excel, signale les entreprises cessées, les noms qui ne correspondent pas et les doublons. Utiliser ce skill dès que l'utilisateur fournit une liste d'entreprises à compléter ou à nettoyer, cherche des SIREN, SIRET, codes APE ou adresses de sièges en nombre, prépare un fichier clients pour la facture électronique ou veut savoir quelles sociétés sont fermées.
license: MIT
metadata:
  category: Gestion du cabinet
  version: "1.0.0"
  exemples: "Ajoute les SIREN à cette liste de clients ; Quelles entreprises de ce fichier sont fermées ? ; Vérifie les SIRET avant la facture électronique ; Trouve l'adresse du siège de ces fournisseurs"
  entrees: "Une liste CSV ou Excel avec un nom, un SIREN ou un SIRET ; Le code postal, pour chercher par nom"
  resultat: "La même liste en Excel, dans le même ordre, avec 15 colonnes ajoutées et une feuille des cas à trancher"
---

# Compléter une liste d'entreprises

Le script interroge l'annuaire public de l'État, https://recherche-entreprises.api.gouv.fr, gratuit et sans clé. Il lui envoie les noms, les numéros et les codes postaux de la liste, rien d'autre. **Une connexion à Internet est nécessaire.**

## Étape 1 : vérifier la liste

```bash
python scripts/tableau.py liste.xlsx
python scripts/completer.py liste.xlsx --verifier
```

Le premier montre comment le fichier est lu, le second contrôle les numéros sans Internet. Les colonnes sont reconnues à leur titre : nom, SIREN, SIRET, code postal, commune.

Si la liste contient des particuliers, le dire et proposer de les retirer : ils n'ont rien à faire dans un annuaire d'entreprises.

## Étape 2 : compléter

```bash
python scripts/completer.py liste.xlsx -o liste-completee.xlsx
```

Compter environ quatre lignes par seconde. La liste de départ n'est pas modifiée : les colonnes ajoutées viennent à droite.

| Résultat | Sens |
|---|---|
| trouvé | le numéro existe, les informations sont officielles |
| trouvé par le nom | une seule entreprise porte ce nom à cet endroit : à confirmer |
| plusieurs possibilités | rien n'est choisi, voir la feuille Possibilités |
| introuvable | numéro valide mais absent, ou aucun nom approchant |
| numéro faux | la clé ne correspond pas, ou Excel a abîmé le numéro |
| source indisponible | l'annuaire n'a pas répondu pour cette ligne : relancer |

Code de sortie 0 : classeur créé. Code 2 : liste refusée, le message dit pourquoi. Code 3 : l'annuaire est injoignable, rien n'est écrit.

**Si Internet est bloqué**, le dire et s'arrêter là. Ne jamais compléter un SIREN, une adresse ou un état de mémoire. S'il existe un outil de recherche d'entreprises déjà connecté, le proposer.

Bibliothèque nécessaire : `openpyxl`.

## Étape 3 : trancher les cas douteux

- **Nom différent** : le numéro est bon mais désigne une autre société. C'est souvent un numéro mal recopié. À traiter en premier.
- **Entreprise cessée** : vérifier s'il y a eu une reprise ou un changement de SIREN avant d'écarter le client.
- **Établissement fermé** : la société existe encore, mais elle a déménagé. Prendre le SIRET du siège ou du bon établissement.
- **Plusieurs possibilités** : montrer les choix à l'utilisateur, avec l'adresse. Ne pas choisir à sa place.

## Étape 4 : répondre

Donner le nombre de lignes, de chaque résultat, d'entreprises cessées et de doublons. Lister ensuite les cas à trancher, avec le numéro de ligne. Rappeler que les données datent du jour de la recherche.

## Limites

- Le numéro de TVA est **calculé** à partir du SIREN : il ne prouve pas que l'entreprise est assujettie. Vérifier sur le site européen VIES.
- Une société étrangère, ou qui a refusé la diffusion de ses données, n'apparaît pas.
- Pas de téléphone, d'adresse électronique ni de situation financière.
- Détail des contrôles et des sources : `references/sources.md`.
