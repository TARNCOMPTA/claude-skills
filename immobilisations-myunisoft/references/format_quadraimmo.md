# Format d'import immobilisations — ASCII séquentiel QuadraIMMO

MyUnisoft importe les immobilisations via **Tenue > Flux > Imports**, en
sélectionnant l'éditeur d'immobilisations **Quadra** dans la liste. Le fichier
attendu est le **fichier séquentiel d'entrée ASCII de QuadraIMMO** (Cegid), à
**positions fixes**. Le script `scripts/build_immo_quadra.py` produit ce fichier
à partir d'un JSON ; ce document décrit le format cible et le schéma JSON.

## Sommaire

1. [Contraintes techniques](#1-contraintes-techniques)
2. [Enregistrement constantes du dossier (ID) — facultatif](#2-enregistrement-constantes-du-dossier-id--facultatif)
3. [Enregistrement immobilisation (480 caractères)](#3-enregistrement-immobilisation-480-caractères)
4. [Règles de codage des valeurs](#4-règles-de-codage-des-valeurs)
5. [Schéma JSON attendu](#5-schéma-json-attendu)
6. [Valeurs usuelles et points de vigilance](#6-valeurs-usuelles-et-points-de-vigilance)

---

## 1. Contraintes techniques

| Élément | Valeur attendue |
|---|---|
| Structure | positions fixes, **un enregistrement = une ligne** |
| Longueur enregistrement immobilisation | **480 caractères** (complété d'espaces) |
| Longueur enregistrement constantes (ID) | 180 caractères |
| Fin de ligne | retour chariot — le script écrit **CRLF** (`\r\n`) |
| Montants | **en centimes**, cadrés à droite, complétés de zéros à gauche |
| Dates | **JJMMAA** (6 caractères) |
| Taux | **× 100** sur 5 caractères (5 % → `00500`) |
| Texte | cadré à gauche, complété d'espaces, tronqué à la longueur |
| Encodage | **latin-1 (ISO-8859-1)** |

Le 1er enregistrement (constantes du dossier, débutant par `ID`) **n'est pas
obligatoire si le dossier comptable existe déjà** dans MyUnisoft — ce qui est le
cas usuel. On ne le génère que si la clé `constantes` est présente dans le JSON.

Les enregistrements immobilisation ne portent **pas** de préfixe de type : ils
commencent directement par le n° de compte. C'est l'absence du préfixe `ID` qui
les distingue de l'enregistrement constantes.

---

## 2. Enregistrement constantes du dossier (ID) — facultatif

| Champ | Position | Long. | Format |
|---|---|---|---|
| ID | 1 | 2 | Taper `ID` |
| Nom dossier | 3 | 30 | |
| Adresse 1 | 33 | 30 | |
| Adresse 2 | 63 | 30 | |
| CP Ville | 93 | 30 | |
| SIRET | 123 | 20 | |
| Rcom | 143 | 6 | |
| NAF (APE) | 149 | 4 | |
| Début exercice N | 153 | 6 | JJMMAA |
| Fin exercice N | 159 | 6 | JJMMAA |
| Début exercice N-1 | 165 | 6 | JJMMAA |
| Fin exercice N-1 | 171 | 6 | JJMMAA |
| Nombre de mois N | 177 | 2 | |
| Nombre de mois N-1 | 179 | 2 | |

---

## 3. Enregistrement immobilisation (480 caractères)

Un enregistrement obligatoire par immobilisation.

| Champ | Position | Long. | Format / clé JSON |
|---|---|---|---|
| N° de compte | 1 | 8 | `compte` (classe 2) |
| N° d'immobilisation | 9 | 5 | `num_immo` (ex. `00001`) — auto si absent |
| Libellé | 14 | 30 | `libelle` |
| Libellé 2 | 44 | 30 | `libelle2` |
| Date d'acquisition | 74 | 6 | `date_acquisition` — JJMMAA |
| Date de mise en service | 80 | 6 | `date_mise_service` — JJMMAA |
| Valeur HT | 86 | 13 | `valeur_ht` — centimes |
| État | 99 | 1 | `etat` : E=En cours, A=Amortie, C=Cédée, R=Rebutée |
| Quantité | 100 | 5 | `quantite` — défaut `00001` |
| Durée amort. ÉCO | 105 | 3 | `duree_eco` — années (`020`) |
| Années déjà amorties ÉCO | 108 | 3 | `annees_amorties_eco` |
| Amort. antérieurs ÉCO | 111 | 13 | `amort_ant_eco` — centimes |
| Type amort. ÉCO | 124 | 1 | `type_eco` : L=Linéaire, D=Dégressif, N=Non amortissable |
| Taux linéaire ÉCO | 125 | 5 | `taux_eco` — %×100 (`00500`) |
| Coef. dégressif ÉCO | 130 | 3 | `coef_deg_eco` — ×10 (`025` pour 2,5) |
| Date de cession | 133 | 6 | `date_cession` — JJMMAA |
| Prix de cession | 139 | 13 | `prix_cession` — centimes |
| Dotation ÉCO | 152 | 13 | `dotation_eco` — centimes |
| Type amort. FISCAL | 165 | 1 | `type_fiscal` : L / D |
| Durée amort. FISCAL | 166 | 3 | `duree_fiscal` |
| Taux linéaire FISCAL | 169 | 5 | `taux_fiscal` — %×100 |
| Coef. dégressif FISCAL | 174 | 3 | `coef_deg_fiscal` — ×10 |
| Années déjà amorties FISCAL | 177 | 3 | `annees_amorties_fiscal` |
| Amort. antérieurs FISCAL | 180 | 13 | `amort_ant_fiscal` — centimes |
| Dotation FISCALE | 193 | 13 | `dotation_fiscal` — centimes |
| Libellé Fournisseur | 206 | 30 | `fournisseur` |
| Soumis à Taxe Prof. | 236 | 1 | `taxe_pro` : O/N (défaut O) |
| BASE Taxe Prof. | 237 | 13 | `base_tp` — centimes |
| Maximum Fiscal | 250 | 13 | `maximum_fiscal` — centimes |
| Service | 263 | 5 | `service` |
| Montant TVA | 268 | 13 | `montant_tva` — centimes |
| Coef. dégressif ÉCO (2 déc.) | 281 | 3 | `coef_deg_eco_2dec` — ×100 (`225` pour 2,25) |
| Coef. dégressif FISCAL (2 déc.) | 284 | 3 | `coef_deg_fiscal_2dec` — ×100 |
| DFI — Montant | 287 | 13 | `dfi_montant` (régime agricole) |
| DFI — Amort. antérieur | 300 | 13 | `dfi_amort_ant` |
| DFI — Dotation | 313 | 13 | `dfi_dotation` |
| Bureau | 326 | 10 | `bureau` |
| Famille | 336 | 10 | `famille` |
| Centre analytique | 346 | 10 | `centre_analytique` |
| Nature analytique | 356 | 10 | `nature_analytique` |
| Numéro d'ensemble | 366 | 6 | `num_ensemble` |
| Zone libre 1 | 372 | 10 | `zone_libre_1` |
| Zone libre 2 | 382 | 10 | `zone_libre_2` |
| Zone libre 3 | 392 | 10 | `zone_libre_3` |
| VNC | 402 | 13 | `vnc` — centimes (défaut = valeur − amort − dotation) |
| (Véhicule) Immatriculation | 415 | 10 | `vehicule.immatriculation` |
| (Véhicule) Date immat. | 425 | 6 | `vehicule.date_immat` — JJMMAA |
| (Véhicule) Date mise en service | 431 | 6 | `vehicule.date_mise_service` |
| (Véhicule) Date de cession | 437 | 6 | `vehicule.date_cession` |
| (Véhicule) Taux CO2 | 443 | 4 | `vehicule.co2` (`0098` pour 98) |
| (Véhicule) Puissance fiscale CV | 447 | 3 | `vehicule.puissance_cv` (`007` pour 7) |
| (Véhicule) Supercarburant/GPL | 450 | 1 | `vehicule.gpl` : O/N |
| (Véhicule) Non polluant | 451 | 1 | `vehicule.non_polluant` : O/N |
| (Véhicule) Hybride | 452 | 1 | `vehicule.hybride` : O/N |
| Base d'amortissement | 453 | 13 | `base_amort` — centimes (défaut = valeur HT) |
| Compte fournisseur | 466 | 8 | `compte_fournisseur` |
| Code TVA | 474 | 2 | `code_tva` |
| Taux de TVA | 476 | 5 | `taux_tva` — %×100 |

---

## 4. Règles de codage des valeurs

- **Montants (centimes, 13 car.)** : `2002,50 €` → `0000000200250`.
  Le script multiplie par 100, arrondit, complète de zéros. Un montant absent
  vaut `0000000000000`. QuadraIMMO ne gère pas de signe sur ces zones :
  un montant négatif est refusé.
- **Dates (JJMMAA)** : le JSON accepte `JJ/MM/AAAA`, `JJ-MM-AAAA`, `AAAA-MM-JJ`
  ou déjà `JJMMAA`. Une date absente est laissée en blanc (6 espaces).
- **Taux (5 car.)** : `%×100`. `5 %` → `00500` ; `33,33 %` → `03333` ;
  `20 %` → `02000`.
- **Durée (3 car.)** : nombre d'années. `20` → `020`.
- **Coefficient dégressif** : deux zones. Ancienne (pos. 130/174) = `coef×10`
  (`2,5` → `025`). Nouvelle 2 décimales (pos. 281/284) = `coef×100`
  (`2,25` → `225`). En principe on renseigne l'une **ou** l'autre.
- **Quantité (5 car.)** : défaut `00001`.
- **O/N** : accepte `oui/non/O/N/true/false`.

### Champs dérivés calculés automatiquement (si non fournis)

- **Taux linéaire ÉCO/FISCAL** ← `100 / durée` (si type Linéaire).
- **Base d'amortissement** ← `valeur_ht`.
- **VNC** ← `valeur_ht − amort_ant_eco − dotation_eco` (bornée à 0).
- **Volet FISCAL entier** ← recopie du volet ÉCONOMIQUE si aucun champ fiscal
  n'est fourni (cas le plus fréquent : amortissement fiscal = comptable).
- **N° d'immobilisation** ← numérotation `00001`, `00002`… si absent.
- **État** ← `C` si cédée (même totalement amortie), `A` si totalement amortie, sinon `E`.

---

## 5. Schéma JSON attendu

```json
{
  "nom_dossier": "SARL EXEMPLE",
  "constantes": {
    "ad1": "12 rue de l'Exemple", "cp_ville": "31000 TOULOUSE",
    "siret": "00000000000000", "naf": "6920Z",
    "debut_ex_n": "01/01/2024", "fin_ex_n": "31/12/2024",
    "debut_ex_n1": "01/01/2023", "fin_ex_n1": "31/12/2023",
    "nb_mois_n": 12, "nb_mois_n1": 12
  },
  "immobilisations": [
    {
      "compte": "215400",
      "num_immo": "00001",
      "libelle": "Camion Renault Master",
      "date_acquisition": "15/03/2022",
      "date_mise_service": "15/03/2022",
      "valeur_ht": 25000.00,
      "duree_eco": 5,
      "type_eco": "L",
      "amort_ant_eco": 10000.00,
      "dotation_eco": 5000.00,
      "fournisseur": "GARAGE DURAND",
      "compte_fournisseur": "40100001",
      "code_tva": "20",
      "taux_tva": 20.0,
      "montant_tva": 5000.00,
      "vehicule": {
        "immatriculation": "AB-123-CD", "date_immat": "15/03/2022",
        "co2": 158, "puissance_cv": 7, "gpl": "N", "hybride": "N"
      }
    }
  ]
}
```

Le bloc `constantes` est **facultatif** : ne le fournir que si le dossier
n'existe pas encore dans MyUnisoft.

---

## 6. Valeurs usuelles et points de vigilance

- **Compte d'immobilisation** : classe 2 (`20…` incorporels, `21…` corporels).
  Un compte hors classe 2 déclenche un `[INFO]`.
- **Amortissement dégressif** : mettre `type_eco = "D"`, renseigner le
  coefficient (`coef_deg_eco`) et le taux linéaire de base (dérivé de la durée).
- **Amortissement fiscal ≠ comptable** (dérogatoire) : renseigner explicitement
  les champs `*_fiscal` ; sinon ils recopient l'économique.
- **Immobilisation déjà partiellement amortie** (reprise d'un dossier existant) :
  renseigner `amort_ant_eco` (cumul avant l'exercice N) et `annees_amorties_eco`,
  puis `dotation_eco` (dotation de N). Le contrôle vérifie que
  `amort_ant + dotation ≤ valeur HT`.
- **Véhicule** : renseigner le sous-objet `vehicule` (immatriculation, CO2,
  puissance) pour les VP/VU — utile au calcul du plafond d'amortissement (AND)
  et à la TVS.
- **Cession** : `etat = "C"`, `date_cession` et `prix_cession` renseignés.
- **Contrôle de cohérence** : le script vérifie valeur HT > 0, présence de la
  date de mise en service, `amort + dotation ≤ valeur`, cohérence VNC et
  taux/durée, dotation ≤ une annuité pleine, dates de cession et unicité des n°
  d'immobilisation.
