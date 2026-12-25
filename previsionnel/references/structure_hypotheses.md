# Fichier d'hypothèses

Les scripts lisent un seul fichier JSON. Partir d'un exemple complet, puis tout remplacer :

- `tests/exemple-creation.json` : création d'une SAS, avec stock, emprunt, subvention et salariés ;
- `tests/exemple-continuation.json` : SARL en redressement, avec bilan d'ouverture et plan d'apurement.

Règles générales :

- Les montants sont des nombres (`12000`), jamais des textes (`"12 000 €"`). Les taux sont en % (`20` pour 20 %).
- `mois` se compte depuis le début du dossier : 1 est le premier mois, 13 le premier mois du deuxième exercice.
- Une valeur « par exercice » est une liste (`[9000, 6500, 6500]`), ou un seul nombre s'il ne change pas.
- Un champ inconnu ou manquant est refusé, et toutes les erreurs sont affichées ensemble.
- Les valeurs par défaut utilisées sont listées à la fin du calcul : les faire confirmer.

## `dossier` (obligatoire)

| Champ | Valeurs |
|---|---|
| `type` | `creation`, `reprise`, `financement` ou `continuation` |
| `date_debut` | premier jour d'un mois, `AAAA-MM-01` |
| `exercices` | 1 à 5, 3 par défaut |
| `regime` | `IS` ou `IR` (entreprise individuelle, BNC, société de personnes) |
| `taux_is_reduit` | `true` si la société remplit les conditions du taux de 15 % (capital libéré, détenu à 75 % par des personnes physiques) |
| `tva` | `mensuelle`, `trimestrielle` ou `franchise`. Le régime simplifié disparaît au 1er janvier 2027 |

## `client`, `cabinet`, textes

- `client` : `nom`, `forme` et `activite` obligatoires ; `dirigeant`, `adresse`, `siren`, `naf`, `email`, `telephone`. `forme` s'écrit en sigle (`SAS`, `SARL`, `EI`) : elle décide de la réserve légale.
- `cabinet` : `nom`, `adresse`, `ville`, `telephone`, `email`, `site`. Remplace les coordonnées d'exemple.
- `introduction` : liste de paragraphes. `procedure` : idem, pour un plan de continuation.

## Investissements et financements

| Bloc (liste) | Champs |
|---|---|
| `investissements` | `libelle`, `montant_ht`, `duree_ans` (0 si non amortissable), `mois` (1), `tva` (20), `nature` : `corporelle`, `incorporelle` ou `financiere` |
| `apports` | `libelle`, `type` : `capital`, `compte_courant` ou `exploitant` (IR), `montant`, `mois` (1), `remboursements` par exercice (comptes courants) |
| `subventions` | `libelle`, `type` : `investissement` ou `exploitation`, `montant`, `mois` (1), `duree_ans` de reprise au résultat |
| `emprunts` | `libelle`, `montant`, `taux`, `duree_mois`, `differe_mois` (0, compris dans la durée, intérêts payés), `mois` de déblocage (1), `assurance_mensuelle` (0) |

Un emprunt déjà en cours porte `"existant": true` : `montant` est alors le capital restant dû et `duree_mois` le nombre d'échéances restantes.

## Activité

| Bloc | Champs |
|---|---|
| `activites` (liste) | `libelle`, `type` : `marchandises`, `production` ou `services`, `ca` par exercice (ou premier exercice avec `croissance` en %), `taux_marge` sur achats consommés (facultatif pour des services sans achats), `tva` (20), `tva_sur` : `debits` ou `encaissements` (par défaut pour les services), `delai_client_jours`, `saisonnalite` : 12 poids |
| `achats` | `tva` (20), `delai_fournisseurs_jours`, `stock_jours` d'achats consommés, `delai_frais_jours` (30) pour les frais généraux |

`saisonnalite` commence au premier mois de l'exercice, pas en janvier. Seules les proportions comptent.

## Charges

| Bloc (liste) | Champs |
|---|---|
| `frais_generaux` | `libelle`, `tva` (20), et `montant` HT par exercice (`croissance` en % possible) ou `pct_ca`. `variable: true` pour le seuil de rentabilité |
| `impots_taxes` | `libelle`, `montant` par exercice, `croissance`, `mois_paiement` dans l'exercice (12) |
| `salaires` | `poste`, `effectif` (0.5 pour un mi-temps), `brut_mensuel`, `augmentation` annuelle en %, `charges_patronales` et `charges_salariales` en % du brut, `mois_debut` (1) |
| `dirigeants` | travailleurs non salariés : `nom`, `remuneration` nette annuelle, `taux_cotisations` en % de cette rémunération |
| `dividendes` | montant versé par exercice, prélevé sur les résultats antérieurs (IS) |

Un président de SAS ou un gérant minoritaire va dans `salaires`. En IR, `remuneration` désigne les prélèvements : ils ne sont pas une charge.

En franchise de TVA, retirer tous les champs `tva` et saisir les montants TTC.

## Entreprise existante

`ouverture` est le bilan au premier jour : `immobilisations_nettes`, `dotations` par exercice, `stocks`, `creances`, `tresorerie`, `capital`, `reserve_legale`, `reserves` (report à nouveau et dernier résultat compris, négatif en cas de pertes), `comptes_courants`, `fournisseurs`, `dettes_fiscales_sociales`. Hors bilan : `deficit_reportable`, `is_precedent` (pour les acomptes).

Le bilan doit équilibrer en comptant les emprunts existants et le passif du plan. Les créances et les dettes d'ouverture sont réglées le premier mois.

`passif_plan`, pour un plan de continuation : `libelle`, `montant` admis, `echeances` par exercice, payées en fin d'exercice. Le reste demeure au bilan.

## Ce que le calcul simplifie

À dire au client si cela compte dans son dossier :

- immobilisations payées comptant et amorties linéairement ; pas de cession ;
- crédit de TVA reporté, jamais remboursé ; TVA sur achats déduite à la facturation, même pour les services ;
- charges sociales des salariés payées le mois suivant ; cotisations du dirigeant payées par trimestre, sans régularisation ni ACRE (l'intégrer dans le taux) ;
- résultat fiscal égal au résultat comptable, après déficits antérieurs ; ni crédit d'impôt, ni participation ;
- emprunts à échéances constantes, première échéance le mois suivant le déblocage ; pas de prêt in fine ;
- en IR, l'impôt personnel de l'exploitant n'est pas chiffré.
