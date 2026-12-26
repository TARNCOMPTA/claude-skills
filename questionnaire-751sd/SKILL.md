---
name: questionnaire-751sd
description: Remplit le questionnaire DGFIP 751-SD « relatif à l'activité professionnelle » (envoyé par le SIE après une création, reprise ou un transfert d'établissement, pour établir la CFE et qualifier les locaux) pour un client de votre cabinet. Déclencher DÈS QU'un PDF « 751-SD » / « Questionnaire relatif à l'activité professionnelle » est joint ou que l'utilisateur demande de le remplir — « remplis ce questionnaire », « remplis le 751-SD », « questionnaire activité professionnelle du SIE », « questionnaire CFE », « questionnaire établissement à retourner sous 30 jours », « le formulaire des impôts pour [client] ». Gère aussi les pièces annexes fournies (autorisation de domiciliation, bail, notification, statuts) à intégrer. Le formulaire est un PDF scanné SANS champ AcroForm — le livrable est le même PDF avec texte et croix superposés aux bons emplacements, plus un récapitulatif de contrôle des champs remplis et de ceux restant à confirmer.
license: MIT
metadata:
  category: Fiscalité
  version: "1.1.1"
  exemples: "Remplis ce questionnaire 751-SD pour mon client ; Complète le questionnaire CFE du SIE avec cette autorisation de domiciliation ; Quelles pièces joindre au 751-SD ?"
  entrees: "Le questionnaire 751-SD en PDF, les informations du client et les pièces annexes (bail, domiciliation, statuts)"
---

# Skill : Questionnaire 751-SD (SIE)

Remplit le **751-SD** DGFIP par superposition sur le PDF scanné (pas de champ de
formulaire). Le gabarit est standard, les coordonnées sont figées dans
`scripts/fill_751sd.py`. **Ne jamais inventer** de donnée : ce qui manque est
laissé vide et signalé au récapitulatif.

## Quand déclencher
Un scan « 751-SD » est joint, ou l'utilisateur demande de remplir le questionnaire
d'activité professionnelle / CFE d'un client (souvent après un transfert de
siège ou une création). Des pièces annexes peuvent accompagner (autorisation de
domiciliation, bail, statuts de SCM…).

## Workflow

### Étape 1 — Identifier le contribuable et lire les annexes
Le 751-SD vise **un contribuable précis** : lire l'en-tête (nom, adresse,
**« Référence à rappeler »** = SIREN + NIC de l'établissement concerné).
⚠️ Attention aux homonymies : la référence peut viser l'**exploitant individuel**
(EI/BNC) et **non** la SCM dont il est membre — les deux ont des SIREN distincts.

Consulter **le dossier du client** (logiciel du cabinet ou CRM, si disponible) :
1. trouver le bon dossier avec le nom ou le SIREN de la référence ;
2. y relever : forme juridique, régime fiscal, date de création, date de première
   clôture, code APE (→ nature de l'activité), adresse, courriel, téléphone,
   associés et dirigeants.

Sans accès à ce dossier, demander ces éléments à l'utilisateur.

Lire attentivement chaque **pièce jointe** (elles conditionnent le cadre 3/4) :
autorisation de domiciliation → statut d'occupation + société hébergeante +
propriétaire + date d'effet ; bail → locataire ; statuts → % de détention.

### Étape 2 — Construire la config JSON
Créer un dictionnaire `{nom_de_champ: valeur}`. La liste complète des noms, les
correspondances statut→précisions, le calibrage et les **notes fiscales
sensibles** sont dans `references/champs_et_coordonnees.md` — **le lire** avant
de remplir, en particulier pour la date de début d'activité, le % de détention
en SCM et la surface à titre privatif.

Champs texte = chaîne ; cases = `true` ; `cadre5` = liste de lignes.
Au cadre 2, mettre les coordonnées réelles du cabinet : le script refuse les
valeurs d'exemple ci-dessous.
Ne pas ré-écrire les éléments déjà **pré-imprimés** sur le scan (souvent :
adresse courriel, téléphone, adresse du local).

Exemple minimal :
```json
{
  "date_debut_activite": "31/05/2021",
  "date_cloture_1er_exercice": "31/12/2021",
  "comptable_nom_adresse": "Votre Cabinet – 0 rue de l'Exemple, 00000 VOTRE VILLE",
  "comptable_tel_courriel": "contact@votre-cabinet.fr",
  "chk_domiciliation_gratuite": true,
  "statut_detail": "Propriétaire : Mme X. Société hébergeante : SCM Y. Convention jointe.",
  "autres_locataires": "Mme Z (associée de la SCM Y)",
  "chk_membre_scm": true,
  "membre_scm_detail": "SCM Y – SIREN 000 000 000 – 50 % – surface à titre privatif : néant (locaux partagés).",
  "cadre5": ["Ligne 1…", "Ligne 2…"]
}
```

### Étape 3 — Générer le PDF rempli
```bash
python3 scripts/fill_751sd.py --scan SCAN.pdf --config data.json --out 751-SD_<CLIENT>_rempli.pdf --apercu
```
Le script refuse un champ mal nommé, deux statuts cochés, une date impossible ou un
scan sans verso. Un texte trop long est réduit ; s'il reste trop long, le code
retour est 2 et le champ est cité : le raccourcir et relancer.

Puis **vérifier visuellement** les deux images écrites à côté du PDF. Contrôler qu'aucun texte ne chevauche une
consigne imprimée et que les croix tombent dans les cases.

Si le scan est décalé (croix hors des cases de façon homogène) : lancer d'abord
`--check` pour la grille de calibrage, puis relancer avec `--offset DX DY`
(px @150 dpi). Détails dans la référence, §4.

### Étape 4 — Livrer + récapitulatif de contrôle
Remettre le PDF, puis reprendre le récapitulatif affiché par le script :
- les champs **remplis** (résumé),
- les champs **laissés vides à compléter** (superficie, étage, n° de lot, OGA…),
- les **hypothèses à confirmer** (date de début d'activité si transfert, % de détention),
- les **pièces à joindre** selon le statut (bail, convention de domiciliation,
  lettre d'option IS…),
- le rappel que le cadre « date, qualité et signature » reste à compléter et
  signer par le client, et le retour recommandé via la messagerie sécurisée du SIE.

## Dépendances
`reportlab`, `pypdf`, `pypdfium2` et `pillow`, déjà présentes dans Claude. Aucun
programme ni police à installer.
