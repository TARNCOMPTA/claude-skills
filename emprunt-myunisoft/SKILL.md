---
name: emprunt-myunisoft
description: >
  Transforme un tableau d'amortissement d'emprunt (PDF, scan, ou tableur) en un
  fichier ZIP normé prêt à être importé dans MyUnisoft (deux CSV liés :
  Emprunts + Echéances). Utiliser ce skill DÈS QUE l'utilisateur veut intégrer,
  importer ou saisir un emprunt / prêt bancaire dans MyUnisoft à partir d'un
  tableau d'amortissement, d'un échéancier ou d'une offre de prêt. Déclencher
  pour toute formulation du type « transforme cet emprunt en zip MyUnisoft »,
  « importe ce prêt dans MyUnisoft », « fais le fichier d'import emprunt »,
  « génère le zip emprunt », « intègre le tableau d'amortissement »,
  « échéancier MyUnisoft », « saisie emprunt MyUnisoft », ou quand un PDF de
  tableau d'amortissement / d'échéancier de prêt est fourni avec l'objectif de
  l'intégrer en compta. Le livrable est un .zip contenant les fichiers
  Emprunts et Echéances au format exact attendu par MyUnisoft (séparateur
  point-virgule, décimales à la virgule, dates JJ/MM/AAAA, encodage latin-1),
  accompagné d'un rapport de contrôle de cohérence. Calcule aussi, pour une
  clôture, le capital restant dû, la part à moins d'un an et les intérêts courus.
license: MIT
metadata:
  category: Comptabilité
  version: "1.2.0"
  exemples: "Transforme ce tableau d'amortissement en ZIP pour MyUnisoft ; Fais le fichier d'import de ce prêt bancaire ; Intègre ces deux emprunts dans le dossier EXEMPLE ; Calcule les intérêts courus et le capital restant dû au 31 décembre"
---

# Import emprunt MyUnisoft

Ce skill convertit un **tableau d'amortissement d'emprunt** en **ZIP d'import
MyUnisoft** : deux CSV liés (`Emprunts_<dossier>.csv` et
`Echéances_<dossier>.csv`) au format exact attendu par l'outil, avec contrôles
de cohérence comptable.

## Quand l'utiliser

Dès que l'utilisateur veut intégrer un prêt / emprunt bancaire dans MyUnisoft à partir
d'un tableau d'amortissement (PDF bancaire, scan, échéancier, offre de prêt).

## Déroulé

### 1. Identifier le dossier client (CRM en priorité)

Si un nom de client/société est mentionné, **consulter d’abord le CRM du cabinet** (si disponible)
pour récupérer le nom exact du dossier et,
si disponible, le plan de comptes (numéros de compte capital / intérêts /
assurance). Le `nom_dossier` doit correspondre au dossier MyUnisoft.

### 2. Lire le tableau d'amortissement

Le fichier source est presque toujours un PDF. Lire son contenu :
- PDF texte → extraction directe (`pdfplumber`).
- PDF scanné → le lire à l'image ou par reconnaissance de texte, puis **relire
  attentivement** les colonnes (la reconnaissance confond souvent virgule/point et décale les colonnes).

Extraire, depuis l'en-tête du tableau :
capital emprunté, taux nominal, durée, date de souscription/déblocage, date de
1re échéance, organisme prêteur, périodicité.

Puis, **ligne par ligne** dans le tableau : date, capital remboursé, intérêts,
assurance de chaque échéance.

Voir `references/format_myunisoft.md` pour le détail des champs, les valeurs
comptables usuelles et les points de vigilance (différé, assurance hors
échéance, etc.).

### 3. Construire le JSON

Rassembler les données extraites dans un fichier JSON selon le schéma de
`references/format_myunisoft.md`. Structure résumée :

```json
{
  "nom_dossier": "DUPONT SARL",
  "emprunts": [ { "num": 1, "motif": "...", "compte_capital": "164110",
                  "compte_interet": "661160", "compte_assurance": "661160",
                  "montant": 30000, "date_souscription": "28/04/2016",
                  "echeance1": "15/06/2016", "type_organisme": "Organisme de crédit",
                  "organisme": "CMDP", "echeance_constante": "Oui",
                  "type_remboursement": "Mois", "taux": 1.5, "duree": 84,
                  "assurance_constante": "Oui", "assurance_mt_tx": 7.61 } ],
  "echeances": [ { "num": 1, "date": "15/06/2016", "rbt_capital": 338.94,
                   "montant_int": 20.54, "montant_ass": 7.61 } ]
}
```

**Comptes comptables — TOUJOURS LES DEMANDER.** Avant de générer le fichier,
demander explicitement à l'utilisateur les trois numéros de compte à utiliser :
- **compte capital** (classe 16 — emprunts auprès des établissements de crédit ;
  souvent un sous-compte dédié par emprunt) ;
- **compte intérêts** (classe 66 — charges d'intérêts) ;
- **compte assurance** (compte de l'assurance emprunteur ; parfois regroupé avec
  les intérêts).

Poser la question de façon concise en proposant des valeurs usuelles à titre
indicatif (`164110` / `661160` / `661160`), mais **ne pas générer le ZIP tant
que les comptes ne sont pas confirmés**. Si l'utilisateur répond « les valeurs par
défaut » ou équivalent, utiliser `164110` / `661160` / `661160`. S'il a déjà
indiqué les comptes plus tôt dans la conversation, les réutiliser sans
redemander.

Si une autre donnée d'en-tête manque dans le PDF, la déduire si possible (ex.
durée = nombre de lignes du tableau) ou demander à l'utilisateur plutôt que d'inventer.

### 4. Générer le ZIP

```bash
python3 scripts/build_zip.py chemin/vers/entree.json -o "Import_emprunt_<Dossier>.zip"
```

Le script :
- écrit les deux CSV au **format exact MyUnisoft** (séparateur `;`, décimales à
  la virgule avec zéros de fin supprimés, dates `JJ/MM/AAAA`, contenu en
  latin-1, fins de ligne CRLF) ;
- nomme les fichiers `Emprunts_<dossier>.csv` et `Echéances_<dossier>.csv`, le
  « é » étant encodé en CP850 dans le ZIP (comme le modèle d'origine) ;
- exécute des **contrôles de cohérence** et affiche un rapport.

### 5. Vérifier le rapport de contrôle

Le script contrôle notamment :
- **Somme des capitaux remboursés = capital emprunté** (contrôle clé) ;
- **Nombre d'échéances = durée** (pour un remboursement mensuel) ;
- **intérêts de chaque ligne** proches de capital restant dû × taux ÷ 12, ce qui
  désigne la ligne mal lue ;
- échéances en double, montants négatifs ;
- 1re échéance = date `Echeance1` déclarée ;
- échéances rattachées à un emprunt existant ; montant > 0.

Si une **[ALERTE]** ou une **[ERREUR]** apparaît, la signaler à l'utilisateur et
vérifier l'extraction avant de présenter le fichier (souvent : virgule mal lue,
échéance manquante, ou dernière échéance d'ajustement).

Code retour : `0` tout est bon ; `2` ZIP produit mais à vérifier ; `1` donnée
inutilisable (date impossible, compte manquant…), aucun ZIP produit. Ne jamais
corriger un montant pour faire passer un contrôle : revenir au tableau de la banque.

### 6. Présenter le livrable

Remettre le `.zip` à l'utilisateur, accompagné d'un résumé court
du rapport de contrôle (capital, intérêts, assurance, nb d'échéances, statut).
Rappeler que l'import se fait dans MyUnisoft via la fonction d'import des
emprunts du dossier concerné.

### 7. Préparer la clôture (facultatif)

Avec le même JSON, pour réviser un bilan :

```bash
python3 scripts/exercice.py entree.json --debut 01/01/2025 --fin 31/12/2025 --solde-capital "13 182,39"
```

Le script donne, par emprunt : capital remboursé, intérêts, assurance, capital restant dû (à moins d'un
an, de un à cinq ans, au-delà), intérêts courus à la clôture et à l'ouverture, charge d'intérêts de
l'exercice. Il désigne la première ligne du tableau dont les intérêts sont faux, et compare avec les
soldes 164 et 661 si `--solde-capital` et `--solde-interets` sont fournis.

- Intérêts courus = capital restant dû × taux × nombre de jours depuis la dernière échéance ÷ 365.
  Si le contrat compte en 360 jours, ajouter `--base 360`.
- Les montants viennent du **tableau de la banque**, même si une ligne paraît fausse : signaler l'écart,
  ne pas le corriger.
- Écritures à proposer, comptes à confirmer : intérêts courus au débit du 661 et au crédit du 1688, et
  reprise de ceux de l'an dernier.
- `-o emprunts.csv` enregistre le tableau. Code retour : `0` bon, `2` à vérifier, `1` donnée inutilisable.

## Dépendances

Python 3, sans bibliothèque à installer pour les deux scripts.

## Notes

- **Plusieurs emprunts** dans un même ZIP : ajouter d'autres objets dans
  `emprunts` (avec des `num` distincts) + les échéances correspondantes.
- Ne jamais introduire de `;` dans un champ texte (Motif, Organisme) — le script
  les neutralise, mais privilégier des libellés propres.
- En cas de **différé** d'amortissement, les premières échéances ont
  `rbt_capital = 0` : c'est normal, mais le contrôle de durée peut alerter →
  vérification manuelle.
