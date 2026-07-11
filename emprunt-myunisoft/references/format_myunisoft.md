# Format d'import emprunt MyUnisoft — spécification détaillée

Le ZIP d'import contient **exactement deux fichiers CSV** liés par la colonne `Num` :

1. `Emprunts_<NomDossier>.csv` — une ligne d'en-tête par emprunt.
2. `Echéances_<NomDossier>.csv` — une ligne par échéance (tableau d'amortissement).

> Le `<NomDossier>` est le nom du dossier client dans MyUnisoft. Le script le
> nettoie (retrait des accents) pour le nom de fichier. Le mot **« Echéances »**
> conserve son accent et est encodé en CP850 dans le ZIP (géré par le script).

---

## Contraintes techniques (gérées automatiquement par `build_zip.py`)

| Élément | Valeur attendue |
|---|---|
| Séparateur de colonnes | `;` (point-virgule) |
| Décimales | virgule `,`, zéros de fin supprimés (`1,5` ; `30000` ; `35,8`) |
| Dates | `JJ/MM/AAAA` |
| Encodage du contenu CSV | ISO-8859-1 (latin-1) |
| Fins de ligne | CRLF (`\r\n`) |
| Encodage des noms de fichiers | CP850 / OEM, sans drapeau UTF-8 |
| Pas de guillemets | les champs texte ne sont pas entourés de `"` |

Ne jamais mettre de `;` dans un champ texte (Motif, Organisme) : le script les
remplace par une espace.

---

## Fichier 1 — `Emprunts_<NomDossier>.csv`

En-tête (16 colonnes, ordre strict) :

```
Num;Motif;CompteCapital;CompteInteret;CompteAssurance;Montant;DateSouscription;Echeance1;TypeOrganisme;Organisme;EcheanceConstante;TypeRemboursement;Taux;Duree;AssuranceConstante;AssuranceMtTx
```

| Colonne | Clé JSON | Description | Exemple |
|---|---|---|---|
| Num | `num` | N° de l'emprunt (entier, lie aux échéances) | `1` |
| Motif | `motif` | Libellé de l'emprunt | `Emprunt matériel` |
| CompteCapital | `compte_capital` | Compte du capital emprunté (classe 16) | `164110` |
| CompteInteret | `compte_interet` | Compte de charges d'intérêts (classe 66) | `661160` |
| CompteAssurance | `compte_assurance` | Compte de l'assurance emprunteur | `661160` ou `616600` |
| Montant | `montant` | Capital emprunté (€) | `30000` |
| DateSouscription | `date_souscription` | Date de souscription | `28/04/2016` |
| Echeance1 | `echeance1` | Date de la 1re échéance | `15/06/2016` |
| TypeOrganisme | `type_organisme` | Type d'organisme prêteur | `Organisme de crédit` |
| Organisme | `organisme` | Nom de l'organisme / banque | `CMDP` |
| EcheanceConstante | `echeance_constante` | Annuités constantes ? `Oui`/`Non` | `Oui` |
| TypeRemboursement | `type_remboursement` | Périodicité | `Mois` |
| Taux | `taux` | Taux nominal annuel (%) | `1,5` |
| Duree | `duree` | Nombre de périodes | `84` |
| AssuranceConstante | `assurance_constante` | Assurance à montant constant ? | `Oui` |
| AssuranceMtTx | `assurance_mt_tx` | Montant (si constante) ou taux d'assurance | `7,61` |

### Valeurs usuelles

- **CompteCapital** : `164…` (emprunts auprès des établissements de crédit).
  Souvent un sous-compte par emprunt (`164100`, `164110`, `164200`…).
- **CompteInteret** : `661…` (charges d'intérêts), p.ex. `661160`.
- **CompteAssurance** : selon le plan comptable du dossier — `661160` (regroupé
  avec les intérêts, comme dans le modèle), ou un compte d'assurance dédié
  (`616…` / `6160…`). **À confirmer avec le plan comptable du dossier.**
- **TypeOrganisme** : `Organisme de crédit` (valeur du modèle). Autres libellés
  possibles selon le paramétrage MyUnisoft.
- **TypeRemboursement** : `Mois` (mensuel). Autres : `Trimestre`, `Semestre`,
  `Année` selon la périodicité du prêt.
- **EcheanceConstante** : `Oui` pour un prêt à annuités/mensualités constantes
  (cas le plus fréquent) ; `Non` pour un amortissement à capital constant.

---

## Fichier 2 — `Echéances_<NomDossier>.csv`

En-tête (5 colonnes) :

```
Num;Date;RbtCapital;MontantInt;MontantAss
```

| Colonne | Clé JSON | Description | Exemple |
|---|---|---|---|
| Num | `num` | N° de l'emprunt (= `Num` du fichier Emprunts) | `1` |
| Date | `date` | Date de l'échéance | `15/06/2016` |
| RbtCapital | `rbt_capital` | Part de capital remboursée | `338,94` |
| MontantInt | `montant_int` | Part d'intérêts | `20,54` |
| MontantAss | `montant_ass` | Part d'assurance de la période | `7,61` |

> L'assurance peut **varier** d'une échéance à l'autre (le modèle d'origine le
> montre). On reporte la valeur réelle de chaque ligne du tableau
> d'amortissement, même si `AssuranceConstante = Oui` au niveau de l'emprunt.

---

## Schéma JSON attendu par `build_zip.py`

```json
{
  "nom_dossier": "DUPONT SARL",
  "emprunts": [
    {
      "num": 1,
      "motif": "Emprunt matériel",
      "compte_capital": "164110",
      "compte_interet": "661160",
      "compte_assurance": "661160",
      "montant": 30000,
      "date_souscription": "28/04/2016",
      "echeance1": "15/06/2016",
      "type_organisme": "Organisme de crédit",
      "organisme": "CMDP",
      "echeance_constante": "Oui",
      "type_remboursement": "Mois",
      "taux": 1.5,
      "duree": 84,
      "assurance_constante": "Oui",
      "assurance_mt_tx": 7.61
    }
  ],
  "echeances": [
    { "num": 1, "date": "15/06/2016", "rbt_capital": 338.94, "montant_int": 20.54, "montant_ass": 7.61 },
    { "num": 1, "date": "15/07/2016", "rbt_capital": 339.36, "montant_int": 37.08, "montant_ass": 7.61 }
  ]
}
```

Notes :
- Les nombres peuvent être fournis avec **point** décimal dans le JSON
  (`338.94`) — le script les convertit en virgule. Des chaînes `"338,94"` sont
  aussi acceptées.
- Plusieurs emprunts peuvent coexister dans un même ZIP : ajouter d'autres
  objets dans `emprunts` (avec des `num` distincts) et les échéances
  correspondantes (chaque échéance rattachée par son `num`).

---

## Lire un tableau d'amortissement bancaire (PDF)

Les tableaux d'amortissement varient selon les banques, mais on y retrouve
toujours :

1. **Un bloc d'en-tête** (haut du document) :
   - capital emprunté → `montant`
   - taux nominal / TAEG (utiliser le **taux nominal** pour `taux`)
   - durée (en mois ou en années → convertir en nombre de périodes)
   - date de déblocage / souscription → `date_souscription`
   - date de 1re échéance → `echeance1`
   - prêteur → `organisme`
   - périodicité → `type_remboursement`

2. **Le tableau ligne par ligne**, généralement avec ces colonnes :
   - N° d'échéance / Date → `date`
   - Capital amorti / Capital remboursé → `rbt_capital`
   - Intérêts → `montant_int`
   - Cotisation d'assurance / ADI → `montant_ass`
   - (parfois) Échéance totale, Capital restant dû → **non repris**, sert au
     contrôle.

### Points de vigilance lors de l'extraction

- **Échéance totale = Capital + Intérêts + Assurance.** Vérifier ligne par
  ligne pour détecter une colonne mal lue par l'OCR.
- **Somme des capitaux remboursés = capital emprunté.** C'est le contrôle
  principal (réalisé automatiquement par le script). Un écart signale une
  échéance manquante, une virgule mal lue, ou une dernière échéance d'ajustement.
- **Assurance hors échéance** : certaines banques prélèvent l'assurance à part
  (pas dans le tableau). Dans ce cas, soit la répartir, soit la mettre à `0`
  selon le traitement comptable souhaité — à valider avec le dossier.
- **Différé** : en cas de différé d'amortissement, les 1res échéances n'ont pas
  de capital (`rbt_capital = 0`). C'est normal ; le contrôle de durée peut alors
  alerter — vérifier manuellement.
- **PDF scanné** : passer par l'OCR (voir skill `pdf` / `pdf-reading`) puis
  relire attentivement les colonnes, l'OCR confondant souvent `,` et `.` ou
  décalant des colonnes.
