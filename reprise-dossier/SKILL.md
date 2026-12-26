---
name: reprise-dossier
description: Prépare la reprise d'un client qui quitte un autre expert-comptable. Rédige en Word la lettre au confrère, l'accord du client, la lettre de fin de mission, la relance et, si les honoraires sont impayés ou contestés, les courriers prévus par le code de déontologie. Dresse la liste des documents à récupérer selon le profil du client et les contrôles à faire à la réception. Utiliser ce skill dès que l'utilisateur parle de reprise de dossier, de lettre au confrère, de lettre déontologique, de succession d'un confrère, d'un nouveau client qui change de cabinet ou de documents à demander à l'ancien comptable.
license: MIT
metadata:
  category: Gestion du cabinet
  version: "1.0.0"
  exemples: "Prépare la reprise du dossier de ce client ; Écris la lettre au confrère ; Le confrère ne répond pas, fais une relance ; Quels documents demander à l'ancien expert-comptable ?"
  entrees: "Les coordonnées du cabinet, du confrère et du client ; Le premier exercice repris et la mission confiée ; Le profil du client et la situation des honoraires"
  resultat: "Les courriers en Word, prêts à relire et à signer, et un classeur Excel de suivi des documents"
---

# Reprise d'un dossier

L'article 163 du code de déontologie fixe l'ordre : informer le confrère **avant** d'accepter la mission, s'assurer que ses honoraires sont payés, puis récupérer le dossier avec l'accord du client.

## Étape 1 : réunir les informations

Demander, sans inventer ni deviner :
1. les coordonnées du confrère et du client ;
2. la mission confiée et le premier exercice repris ;
3. le **profil** du client : `is`, `ir`, `bnc`, `tva`, `salaries`, `immobilisations`, `emprunts`, `stock`, `sci`, `association`, `agricole`, `groupe` ;
4. la **situation des honoraires** du confrère : `inconnu`, `regles`, `impayes` ou `contestes` ;
5. qui met fin à l'ancienne mission, et le **préavis** prévu dans l'ancienne lettre de mission. La lire si possible : un préavis oublié coûte des honoraires au client.

Si un outil donne accès aux fiches du cabinet, y prendre les coordonnées et les faire confirmer.

## Étape 2 : remplir le fichier

`python scripts/reprise.py --modele` affiche un modèle JSON. Le compléter, puis l'enregistrer. Points à connaître :

| Clé | Rôle |
|---|---|
| `reponse_avant` | date souhaitée pour la réponse du confrère. Le code ne fixe pas de délai |
| `resiliation` | la mettre à `null` si le client a déjà mis fin à la mission. `preavis_verifie` à `true` seulement si l'ancienne lettre a été lue |
| `relance_du` | date du premier courrier, pour créer une relance |

## Étape 3 : créer les documents

```bash
python scripts/reprise.py reprise.json -o reprise-exemple
```

| Situation | Courriers |
|---|---|
| Premier envoi | lettre au confrère avec la liste en annexe, accord du client |
| Client encore lié au confrère | lettre de fin de mission |
| Honoraires contestés | proposition de conciliation au client |
| Honoraires impayés | information du conseil régional, réserves au client |
| Pas de réponse (`relance_du` rempli) | relance seule, avec la liste en annexe |

Code de sortie 0 : fichiers créés. Code 2 : rien n'est écrit, le message dit ce qui manque.

Pour voir seulement la liste des documents : `python scripts/documents.py is tva salaries`. Pour la liste des courriers : `python scripts/lettres.py`.

Bibliothèques nécessaires : `python-docx` et `openpyxl`.

## Étape 4 : relire et remettre

Vérifier les noms, les dates et ce qui reste entre crochets. Donner les fichiers avec, en deux ou trois phrases, l'ordre des envois :
1. le client signe son accord et sa lettre de fin de mission ;
2. le cabinet écrit au confrère et attend sa réponse ;
3. la lettre de mission est signée, puis les travaux commencent.

**Ne rien envoyer.** L'expert-comptable relit, signe et envoie. Le secret professionnel interdit de donner au confrère d'autres informations sur le client que celles de la reprise.

## Étape 5 : à la réception

La deuxième feuille du classeur donne les contrôles à faire avant la première écriture : à-nouveaux identiques à la clôture, crédit de TVA et déficits repris, immobilisations, emprunts, paie, délégations, échéances des trois prochains mois.

## Limites

- Les textes sont résumés dans `references/deontologie.md`. En cas de litige, relire le texte en vigueur sur Légifrance ou appeler le conseil régional.
- La lettre de mission et la vigilance contre le blanchiment font l'objet d'autres documents.
- Les échéances fiscales et sociales ne sont pas calculées.
