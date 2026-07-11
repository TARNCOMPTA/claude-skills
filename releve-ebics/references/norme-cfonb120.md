# Norme CFONB « Relevé de compte sur support informatique » — 120 caractères

Sources : brochure CFONB juillet 2004 (structure) et brochure « Codes
opérations interbancaires pour les restitutions clientèle » V5.0 nov. 2018.
Positions en base 1. Statut : M = obligatoire, O = optionnel, D = dépendant,
N = zone réservée (toujours à blanc). Format : N = numérique (cadré à droite,
complété de zéros), AN/A = alphanumérique/alphabétique (cadré à gauche,
complété de blancs).

## Règles de structure

Un relevé = enregistrement 01 (ancien solde), puis 0 à n enregistrements 04
(mouvements) chacun suivi de 0 à n enregistrements 05 (compléments), puis
enregistrement 07 (nouveau solde). Un fichier peut contenir plusieurs relevés.
Zones B (banque) et D à H (guichet, devise, décimales, compte) identiques dans
tous les enregistrements d'un même relevé.

1. L'ancien solde et sa date = nouveau solde et sa date du relevé précédent.
2. **Nouveau solde = ancien solde + somme algébrique des mouvements.**
3. Date comptable de chaque mouvement strictement postérieure à la date de
   l'ancien solde et antérieure ou égale à celle du nouveau solde.
4. Les soldes sont définitifs ; le relevé ne contient que des écritures
   comptables.

## Enregistrement 01 « ancien solde » et 07 « nouveau solde »

| Pos. | Lg | St | F | Contenu |
|---|---|---|---|---|
| 1-2 | 2 | M | N | Code enregistrement `01` (ou `07`) |
| 3-7 | 5 | M | N | Code banque |
| 8-11 | 4 | N | | Réservée (blancs) |
| 12-16 | 5 | M | N | Code guichet |
| 17-19 | 3 | M | A | Devise ISO 4217 (`EUR`) |
| 20 | 1 | M | N | Nombre de décimales (`2` pour EUR) |
| 21 | 1 | N | | Réservée |
| 22-32 | 11 | M | AN | Numéro de compte (sans espace ni ponctuation) |
| 33-34 | 2 | N | | Réservée |
| 35-40 | 6 | M | N | Date du solde JJMMAA |
| 41-90 | 50 | N | | Réservée |
| 91-104 | 14 | M | N | Montant du solde, signe superposé (voir table) |
| 105-120 | 16 | N | | Réservée |

## Enregistrement 04 « mouvement »

| Pos. | Lg | St | F | Contenu |
|---|---|---|---|---|
| 1-2 | 2 | M | N | Code enregistrement `04` |
| 3-7 | 5 | M | N | Code banque |
| 8-11 | 4 | O | AN | Code opération interne banque (blancs si inconnu) |
| 12-16 | 5 | M | N | Code guichet |
| 17-19 | 3 | M | A | Devise ISO |
| 20 | 1 | M | N | Nombre de décimales |
| 21 | 1 | N | | Réservée |
| 22-32 | 11 | M | AN | Numéro de compte |
| 33-34 | 2 | M | AN | Code opération interbancaire (voir liste) |
| 35-40 | 6 | M | N | Date de comptabilisation JJMMAA |
| 41-42 | 2 | D | N | Code motif de rejet (blancs sinon) |
| 43-48 | 6 | M | N | **Date de valeur JJMMAA** (lue par les intégrateurs) |
| 49-79 | 31 | M | AN | **Libellé** |
| 80-81 | 2 | N | | Réservée |
| 82-88 | 7 | M | N | N° d'écriture (n° chèque, remise…) ; `0000000` sinon |
| 89 | 1 | O | AN | Indice exonération commission de mouvement |
| 90 | 1 | O | AN | Indice d'indisponibilité |
| 91-104 | 14 | M | N | **Montant**, signe superposé au dernier caractère |
| 105-120 | 16 | O | AN | Zone référence |

## Enregistrement 05 « complément » (facultatif, illimité par mouvement)

| Pos. | Lg | St | F | Contenu |
|---|---|---|---|---|
| 1-32 | | | | Identique au 04 auquel il se rapporte (code `05` en 1-2) |
| 33-34 | 2 | M | AN | Code opération interbancaire (repris du 04) |
| 35-40 | 6 | M | N | Date de comptabilisation (reprise du 04) |
| 41-45 | 5 | N | | Réservée |
| 46-48 | 3 | M | AN | Qualifiant : `LIB` = libellé libre, `MMO` = montant/monnaie d'origine |
| 49-118 | 70 | M | AN | Informations complémentaires (libellé si `LIB`) |
| 119-120 | 2 | N | | Réservée |

Qualifiant `MMO` : devise ISO (49-51), décimales (52), montant d'origine non
signé (53-66), réservée (67-118).

## Codage du signe des montants (fichiers ASCII)

Montant en valeur absolue, cadré à droite sur des zéros ; le **signe est
superposé au dernier caractère** :

| Dernier chiffre | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| Crédit (+) | `{` | `A` | `B` | `C` | `D` | `E` | `F` | `G` | `H` | `I` |
| Débit (−) | `}` | `J` | `K` | `L` | `M` | `N` | `O` | `P` | `Q` | `R` |

Exemples : +130,57 → `0000000001305G` ; −66,00 → `0000000000660}`.

## Jeu de caractères (circulaire FBF 88/327)

Chiffres, lettres MAJUSCULES non accentuées, `* - . / ( )` et espace.
Translittérer tout le reste (accents → lettre nue, autres → espace).

## Codes opérations interbancaires usuels (zone 33-34)

Informatif pour l'import comptable ; en cas de doute, `91`.

| Code | Opération | Sens |
|---|---|---|
| 01 | Chèque payé | D |
| 02 | Remise de chèques | C |
| 03 | Chèque impayé | D |
| 04 | Versement d'espèces | C |
| 05 | Virement reçu | C |
| 06 | Virement émis | D |
| 07 | LCR/BOR domicilié | D |
| 08 | Prélèvement/TIP domicilié (non SEPA) | D |
| 09 | Prélèvement émis (créancier) | C |
| 11 / 28 | Factures cartes (remboursement / payées) | C / D |
| 29 | Retrait DAB-GAB | D |
| 61 | Agios | D |
| 62 | Commissions et frais divers | D |
| 91 | **Opérations diverses (défaut)** | D/C |
| A1 | Prélèvement SEPA émis (créancier) | C |
| B1 | Prélèvement SEPA domicilié (débité) | D |
| C1 / C2 | Virement SEPA instantané émis / reçu | D / C |
