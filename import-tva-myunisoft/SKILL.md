---
name: import-tva-myunisoft
description: >
  Transforme des déclarations de TVA CA3 mensuelles en PDF (3310-CA3, seules ou
  en ZIP) en fichier Excel d'import TVA MyUnisoft, avec contrôles de cohérence
  (base × taux, totaux, report de crédit, doublons, mois manquants). Utiliser ce
  skill pour reprendre ou intégrer un historique de TVA dans MyUnisoft :
  « fais l'import TVA MyUnisoft », « reprends les CA3 de ce dossier »,
  « fais le fichier d'import des TVA », « intègre l'historique de TVA ». Le
  livrable est un .xlsx au format du modèle d'import CA3 de MyUnisoft,
  accompagné d'un rapport de contrôle. Ne gère ni les CA3 trimestrielles, ni la
  CA12, ni les PDF scannés.
license: MIT
metadata:
  category: Comptabilité
  tags: TVA, CA3, MyUnisoft, import
  version: "1.1.0"
  exemples: "Reprends ces CA3 dans MyUnisoft ; Fais le fichier d'import TVA de janvier à juin ; Vérifie que les crédits de TVA se suivent sur ces déclarations"
---

# Import TVA CA3 dans MyUnisoft

Reprend des CA3 PDF mensuelles et produit le classeur d'import TVA de MyUnisoft.

## Format produit

Feuille **TVA**, une ligne par case remplie :

| NODOSSIER | ETAT    | ZONE | VALEUR | PERIODE |
|-----------|---------|------|--------|---------|
| 000123    | 3310CA3 | FP   | 4235   | 202601  |

- **NODOSSIER** : numéro de dossier tel qu'attendu par MyUnisoft (le numéro de
  dossier du cabinet, pas l'identifiant technique). Texte, zéros de tête conservés.
- **ZONE** : code PEDI de la case, partie avant le slash (`FP/MOA` → `FP`).
- **VALEUR** : euros entiers, tels qu'imprimés sur la CA3.
- **PERIODE** : `AAAAMM`.

Seules les cases de saisie sont exportées. MyUnisoft calcule les taxes et les
totaux (lignes 16, 23, 25, TD, 27, 28, 32) et refuse l'import s'ils sont envoyés
(« Le champ est interdit dans un import »). Ils restent lus pour les contrôles.
Les cases vides ou à 0 ne sont pas exportées ; le coefficient 22A ne l'est que
s'il diffère de 100. Correspondance complète : `references/zones-ca3.md`.

## Procédure

Bibliothèques Python : `pdfplumber` et `openpyxl`, déjà présentes dans Claude. Lancer les commandes depuis un
dossier de travail distinct de celui des PDF, avec `python3 -I`.

1. **Lister les déclarations** (PDF, dossier ou ZIP) :
   ```
   python3 -I scripts/ca3_vers_myunisoft.py CHEMIN --lister
   ```
2. **Trouver le numéro de dossier** de chaque SIREN : dans le CRM ou le logiciel
   du cabinet s'il est accessible, sinon le demander. Ne jamais le deviner.
3. **Générer** :
   ```
   python3 -I scripts/ca3_vers_myunisoft.py CHEMIN --dossiers "SIREN=NUMERO,..." \
       -o "NOM - Import TVA CA3 AAAA-MM a AAAA-MM.xlsx"
   ```
   `--dossier NUMERO` suffit si le lot ne contient qu'un SIREN.

   Code retour : 0 = OK ; 2 = fichier produit avec alertes (ou commande mal
   écrite, voir le message) ; 1 = erreur bloquante, aucun fichier produit. Ne
   jamais contourner une erreur bloquante : la signaler à l'utilisateur.
4. **Livrer** le .xlsx et le rapport `…_controle.txt`, avec en quelques lignes :
   dossier, périodes, nombre de lignes, TVA due ou crédit par mois, alertes.

## Contrôles

- base × taux = taxe (tolérance 1 €) ;
- ligne 16 = somme 08 à 5B ; ligne 23 = somme 19 à 2C ; TD ou 25 cohérent avec 16 et 23 ;
- 27 = 25 − 26 − AA ; 28 = TD − X5 ; 32 = 28 + 29 + Z5 − AB ;
- ligne 22 = ligne 27 du mois précédent ; mois manquants ; doublons SIREN + période ;
- un PDF contenant plusieurs périodes, un PDF sans texte ou illisible : bloquant ;
- CA3 sans aucun montant : bloquant, sauf `--accepter-neant` après vérification
  que la déclaration est bien néant.

## Limites

- CA3 mensuelles « formulaire EDI » avec texte, générées par un logiciel de
  production. La mise en page d'autres éditeurs peut demander un ajustement.
- Cases d'accise sur les énergies (X1…Z5, M1…M9) : correspondance non validée sur
  un cas réel, toujours signalée en alerte.
- Lignes 9D et 12 et sous-lignes HK, LP, HH : à vérifier à la main si servies.
- Annexe 3310-A : seul le total (ligne 29) est repris.
- Si MyUnisoft refuse une autre zone, l'ajouter à `ZONES_INTERDITES` dans le script.
- Toujours vérifier la déclaration dans MyUnisoft après l'import.
