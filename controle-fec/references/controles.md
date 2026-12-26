# Les 74 contrôles

Montants en euros. « Info » : point signalé sans être une anomalie. Un constat à vérifier ou à corriger de moins de 50 € passe en information, sauf pour la forme, les écritures, les à-nouveaux et la caisse.

Sources citées : article A47 A-1 du livre des procédures fiscales (LPF), BOFiP BOI-CF-IOR-60-40-20 (FEC) et BOI-BIC-DECLA-30-10-20-40 (validation), plan comptable général (PCG), code de commerce (C. com.), code général des impôts (CGI). Un contrôle sans source est une règle de bon sens comptable, pas une obligation légale.

Un FEC non conforme expose à l'amende de l'article 1729 D du CGI : 5 000 €, ou 10 % des droits en cas de rectification si ce montant est plus élevé.

## Forme du fichier

| Code | Ce qui déclenche un constat | Source |
|---|---|---|
| F01 | Nom différent de `SIRENFECAAAAMMJJ` ; clé du SIREN fausse (à vérifier) | A47 A-1 |
| F02 | Encodage autre que ASCII, ISO 8859-15 ou UTF-8 | A47 A-1 |
| F03 | Séparateur autre que tabulation ou barre verticale | A47 A-1 |
| F04 | Colonne obligatoire absente, mal nommée ou mal placée. Des colonnes ajoutées après les 18 premières sont admises | A47 A-1 ; BOFiP § 410 |
| F05 | Ligne vide, ou nombre de colonnes différent de l'en-tête | A47 A-1 |
| F06 | Champ obligatoire vide. Règles allégées pour les BNC et BA de trésorerie | A47 A-1 ; BOFiP § 70 |
| F07 | Date qui n'est pas au format AAAAMMJJ | A47 A-1 |
| F08 | Montant avec un point, un séparateur de milliers, ou illisible | A47 A-1 |
| F09 | Compte dont les trois premiers caractères ne sont pas des chiffres du plan comptable | BOFiP § 130 |
| F10 | Débit et crédit sur la même ligne, ou ligne sans montant | BOFiP § 260 |
| F11 | Compte auxiliaire sans libellé | BOFiP § 160 |
| F12 | Lettrage sans date. Info si le logiciel n'exporte jamais la date | BOFiP § 240 |
| F13 | Plus de 5 % des lignes avec une référence de pièce conventionnelle (`0000`, `-`…). Info : admis si expliqué | BOFiP § 180 et 190 |
| F14 | Compte ou journal à plusieurs libellés, accents abîmés, libellés vides de sens | BOFiP § 90 |

## Écritures et à-nouveaux

| Code | Ce qui déclenche un constat | Source et limites |
|---|---|---|
| E01 | Total des débits différent du total des crédits | PCG 921-1 |
| E02 | Un numéro d'écriture dont les lignes ne s'équilibrent pas | PCG 921-1 ; BOFiP § 100 |
| E03 | Numéros manquants, ou numéros qui ne suivent pas la validation. Suite unique ou par journal, détectée toute seule | BOFiP § 100. Un trou peut venir d'un brouillard supprimé : à expliquer dans la notice |
| E04 | Une écriture qui porte plusieurs dates ou plusieurs journaux | BOFiP § 100 |
| E05 | Date hors de l'exercice, ou nom de fichier qui ne correspond pas au contenu | BOFiP § 50 et 120 |
| E06 | Validation plus de douze mois après la clôture, ou plus de cinq mois après, donc sans doute après le dépôt de la liasse. Info si toutes les écritures ont la même date de validation | PCG 921-3 et 921-4 ; BOI-BIC-DECLA-30-10-20-40. Certains logiciels écrivent la date d'export |
| E07 | Libellé contenant « ?? », « à voir », « facture manquante », « inconnu »… | |
| E08 | Écriture qui solde les comptes 6 et 7 : elle ne doit pas figurer au FEC | A47 A-1 |
| O01 | Pas d'à-nouveaux, ou à-nouveaux non identifiables | BOFiP § 50, 100 et 110. Normal pour un premier exercice |
| O02 | Bilan d'ouverture différent de la clôture du FEC précédent, compte par compte puis par racine de trois chiffres | C. com. L123-19 |

## Trésorerie

| Code | Ce qui déclenche un constat | Source et limites |
|---|---|---|
| T01 | Caisse créditrice un jour quelconque. À corriger si elle l'est encore en fin de mois, sinon à vérifier | CAA Versailles, 9 mars 2023, n° 20VE03108 : soldes créditeurs répétés, comptabilité écartée. Faux positif si les recettes sont saisies une fois par mois |
| T02 | Paiement en espèces de plus de 1 000 € | Code monétaire et financier, L112-6 et D112-3. Le plafond ne s'applique pas entre particuliers |
| T03 | Apport en espèces de l'exploitant ou d'un associé | L'origine doit pouvoir être justifiée |
| T04 | Compte 58 non soldé | |
| T05 | Mois sans mouvement sur un compte bancaire habituellement actif | |
| T06 | Banque créditrice à la clôture (info) | Vérifier les intérêts courus et l'autorisation |
| T07 | Compte 511 créditeur, ou remises datant de l'exercice précédent | |

## Clients et fournisseurs

| Code | Ce qui déclenche un constat | Source et limites |
|---|---|---|
| R01, R02 | Fournisseur débiteur, client créditeur | C. com. L123-19 : pas de compensation au bilan. Acomptes et avoirs sont des explications normales |
| R03 | Solde d'ouverture encore dû, même en imputant tous les règlements sur le plus ancien | C. com. L110-4 : cinq ans entre commerçants |
| R04 | Lettrage dont débits et crédits diffèrent. Un groupe à un seul côté est ignoré : sa contrepartie est dans un autre exercice | |
| R05 | Même tiers, même montant, même numéro de pièce ; ou même date et même libellé quand il n'y a pas de numéro | Les abonnements répétés chaque mois sont écartés |
| R06 | Même montant payé plus de fois qu'il n'a été facturé, compte débiteur | |
| R07 | Comptes 451, 458 ou 46 identiques à l'ouverture | |
| R08 | Clients douteux (416) sans dépréciation (491) | |

## TVA

| Code | Ce qui déclenche un constat | Source et limites |
|---|---|---|
| V01 | TVA collectée supérieure à 20 % du hors taxes, ou taux qui n'existe pas. Info : ventes sans TVA dans une entreprise assujettie | CGI 278 et suivants. Une vente à plusieurs taux sur un seul compte donne un taux moyen |
| V02 | TVA déduite supérieure à 20 % de l'achat | CGI 271 |
| V03 | 4457 débiteur, 4456 créditeur, ou plus de quatre mois de TVA collectée encore au bilan | Normal en déclaration annuelle si l'écriture de TVA n'est pas passée |
| V04 | TVA déduite sur une ligne évoquant train, avion, taxi, VTC ou hôtel | CGI annexe II, 206, IV. Repérage par les libellés, à confirmer avec la pièce |
| V05 | TVA autoliquidée (4452) sans TVA déductible en face | CGI 283. Normal en cas de droit à déduction partiel |

## Charges et produits

| Code | Ce qui déclenche un constat | Source et limites |
|---|---|---|
| P01 | Compte de charge créditeur ou de produit débiteur. Rabais, remboursements et aides sont écartés | |
| P02 | Ligne de plus de 500 € hors taxes en petit équipement, réparation de plus de 2 000 € | BOI-BIC-CHG-20-30-10 § 20 à 40. Un lot de petits articles reste en charges |
| P03 | Amendes, pénalités, dons et mécénat | CGI 39, 2 et 238 bis. Non appliqué aux associations |
| P04 | Cadeaux de plus de 3 000 €, réceptions de plus de 6 100 € | CGI 39, 5 et 54 quater ; annexe IV, 4 J |
| P05 | Loyer, téléphone, cotisations… présents tous les mois sauf un ou deux | |
| P06 | Pièce datée de l'exercice suivant ou précédent, ou date invraisemblable | C. com. L123-12 et L123-21 |
| P07 | Trou dans la suite des factures de vente | CGI annexe II, 242 nonies A. Contrôlé seulement si les références forment une suite |
| P08 | Comptes 79 utilisés dans un exercice ouvert depuis le 1er janvier 2025 | Règlement ANC 2022-06 |
| P09 | Poste qui varie de plus de 20 % et de plus de 1 % des produits (info) | Demande le FEC précédent |
| P10 | Taux de marge brute qui bouge de trois points ou plus | Demande le FEC précédent |

## Immobilisations, emprunts et social

| Code | Ce qui déclenche un constat | Source et limites |
|---|---|---|
| I01 | Bien amortissable sans dotation, alors qu'il reste de la valeur | CGI 39 B. Sans objet pour une société civile à l'impôt sur le revenu |
| I02 | Dotations (6811, 6871) différentes des amortissements passés au bilan, hors sorties | |
| I03 | Bien sorti du bilan sans valeur comptable ni reprise d'amortissement | |
| I04 | Immobilisation en cours (23) sans mouvement de l'année | |
| I05 | Emprunt débiteur, ou capital remboursé sans intérêts | Normal pour un prêt à taux zéro |
| S01 | Salaires sans cotisations, ou taux inférieur à 5 % ou supérieur à 60 % | |
| S02 | Dette sociale ou fiscale de l'ouverture jamais réglée | |
| S03 | Salarié ou organisme social débiteur | Acompte ou trop-versé |

## Associés, capitaux et clôture

| Code | Ce qui déclenche un constat | Source et limites |
|---|---|---|
| K01 | Compte courant débiteur à la clôture (à corriger) ou en cours d'année (à vérifier) | C. com. L223-21 (associés et gérants de SARL), L225-43 (SA), L227-12 (dirigeants de SAS) ; CGI 111, a. L'interdiction vise les personnes physiques. Une société civile n'y est pas soumise |
| K02 | Résultat précédent encore au compte 12 | C. com. L223-26 : assemblée dans les six mois |
| K03 | Réserve légale sous 10 % du capital sans prélèvement de 5 % | C. com. L232-10 |
| K04 | Capitaux propres inférieurs à la moitié du capital | C. com. L223-42 et L225-248 |
| K05 | Bénéfice sans impôt. Info si l'impôt s'écarte du calcul simplifié | CGI 219, I. Le calcul part du résultat comptable, pas du résultat fiscal |
| K06 | Intérêts de comptes courants : taux apparent à comparer au plafond (info) | CGI 39, 1, 3° et 212 |
| C01 | Comptes 471 à 475 non soldés | |
| C02 | Charge à payer ou constatée d'avance de l'ouverture non reprise | |
| C03 | Aucune écriture de rattachement (info) | Normal en comptabilité de trésorerie |
| C04 | Stock identique à l'ouverture, ou achats de marchandises sans stock | C. com. L123-12 |
| C05 | Provision ou dépréciation inchangée depuis l'ouverture | |
| C06 | Produits sans charges, ou charges sans produits : export sans doute partiel | Possible pour une société sans exploitation |

## Ce qui n'est volontairement pas signalé

Écritures du week-end, montants ronds, loi de Benford, montants identiques sans autre point commun : sur un dossier de petite entreprise, ces tests ramènent surtout du bruit.
