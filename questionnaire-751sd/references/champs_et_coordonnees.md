# 751-SD — Champs, coordonnées et notes

## 1. Nature du formulaire

Le **751-SD** est le « Questionnaire relatif à l'activité professionnelle »
envoyé par le SIE (impôts des entreprises) à la suite d'une **création,
reprise ou d'un transfert d'établissement**. Il sert notamment à établir la
**CFE** et à qualifier les locaux. À retourner sous 30 jours, de préférence via
la messagerie sécurisée de l'espace professionnel.

C'est un **PDF scanné, sans champ de formulaire (AcroForm)**. On le remplit donc
par **superposition** (texte + croix) via `scripts/fill_751sd.py`.
Le gabarit DGFIP est standard : les coordonnées ci-dessous valent pour un scan
A4 (595,2 × 841,68 pt ; 1240 × 1754 px @150 dpi). Si un scan est translaté ou
mal cadré, utiliser `--offset DX DY` (voir §4).

## 2. Liste des champs (noms utilisés dans le JSON de config)

Chaque champ « check » attend `true` pour cocher ; les champs texte attendent
une chaîne ; `cadre5` attend une liste de lignes.

### Page 1 — Cadre 1 : identification
| champ | contenu attendu |
|---|---|
| `adresse_courriel` | souvent déjà pré-imprimé sur le scan → laisser vide sauf demande |
| `telephone_portable` | mobile |
| `telephone_fixe` | fixe (souvent pré-imprimé) |
| `date_debut_activite` | JJ/MM/AAAA — voir note ⓐ |
| `date_cloture_1er_exercice` | JJ/MM/AAAA (BNC : 31/12/AAAA) |

### Page 1 — Cadre 2 : comptable
| champ | valeur par défaut |
|---|---|
| `comptable_nom_adresse` | `Votre Cabinet – 0 rue de l'Exemple, 00000 VOTRE VILLE` |
| `comptable_tel_courriel` | `contact@votre-cabinet.fr` |
| `oga` | n° / nom de l'AGA si adhérent, sinon vide |

### Page 1 — Cadre 3 : locaux
`chk_exerce_domicile` (+ `domicile_m2`) ; `situation_locaux` ;
`numero_lot` ; `precedent_occupant` ; `superficie_totale` ;
`affect_professionnel` / `affect_industriel` / `affect_commercial` /
`affect_habitation` ; `util_magasin` / `util_entrepot` / `util_bureaux` /
`util_autres`. L'`adresse_du_local` est généralement **déjà pré-imprimée** sur
le scan (ne pas la ré-écrire). Coordonnées des lignes de m² approximatives →
calibrer si on les remplit.

### Page 2 — Statut d'occupation (cocher **une seule** case)
`chk_proprietaire` · `chk_locataire` · `chk_sous_locataire` ·
`chk_domiciliation_commerciale` · `chk_domiciliation_gratuite`
+ `statut_detail` (précisions attendues par la case cochée) + `autres_locataires`
(si locaux partagés). Places de parking : `chk_parkings` + `parkings_detail`.
Loueur en meublé : `chk_meuble_tourisme` / `chk_meuble_autre_1459` /
`chk_autre_local_meuble`.

### Page 2 — Cadre 4 : divers
`chk_option_is` (société de personnes optant à l'IS → **joindre la lettre
d'option**) · `chk_membre_scm` + `membre_scm_detail` (SIREN de la SCM, % de
détention, surface à titre privatif) · `chk_chambre_metiers`.

### Page 2 — Cadre 5 : autre / compléments
`cadre5` = liste de lignes libres (rappel activité, transfert, mise à
disposition des locaux…). `fait_a_le` / `qualite` : laissés **vides** par défaut
(le client date, précise sa qualité et signe lui-même).

## 3. Correspondances statut → `statut_detail`
- **Locataire** → nom + adresse du propriétaire (joindre le bail).
- **Sous-locataire** → nom du titulaire du bail (joindre le contrat de sous-location).
- **Domiciliation commerciale** → nom + adresse du propriétaire, société hébergeante (joindre le contrat).
- **Domiciliation à titre gratuit** → nom + adresse du propriétaire, société hébergeante (joindre la convention / l'autorisation de domiciliation).

## 4. Calibrage d'un nouveau scan
```bash
python scripts/fill_751sd.py --scan NOUVEAU.pdf --check
```
Ouvre `calib-1.png` / `calib-2.png` (grille 50 px). Comparer la position d'un
repère connu (p. ex. la case « domiciliation à titre gratuit », centre ≈ x422 / y385)
à la carte du script. Si tout est décalé de façon homogène, relancer avec
`--offset DX DY` (valeurs en px @150 dpi, positives = vers la droite / vers le bas).
Pour un ajustement fin d'un seul champ, éditer `FIELDS` dans le script.

## 5. Notes fiscales sensibles
- **ⓐ Date de début d'activité** : par défaut, date de **création de l'entreprise**
  (CRM `date_creation_entreprise`). En cas de **transfert** d'établissement, le SIE
  peut attendre la date d'installation au **nouveau local** — le confirmer avec l'utilisateur
  et, à défaut, mentionner les deux dates au cadre 5.
- **% de détention en SCM** : ne jamais deviner au-delà d'une hypothèse égalitaire
  évidente (capital / nombre d'associés) ; sinon le demander. Toujours indiquer que
  la valeur est à confirmer si elle est déduite.
- **Surface à titre privatif** : en cas de locaux entièrement partagés, indiquer
  « néant (locaux partagés) » plutôt qu'un chiffre inventé.
- **Ne jamais inventer** de superficie, de n° de lot, d'étage, d'OGA. Laisser vide
  et lister ces champs comme « à compléter » dans le récapitulatif de contrôle.
- Rappeler les **pièces à joindre** selon le statut (bail, convention de
  domiciliation, lettre d'option IS…).
