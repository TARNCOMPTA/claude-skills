# Règles appliquées et sources

Vérifiées en décembre 2026.

## Versions du format

| Opération | Par défaut (version 2019) | `--version 2009` |
|---|---|---|
| Virement | pain.001.001.09 | pain.001.001.03 |
| Prélèvement | pain.008.001.08 | pain.008.001.02 |

La version 2019 est celle à privilégier. La version 2009 des virements reste acceptée par des banques françaises ; celle des prélèvements est déconseillée, par exemple au CIC.

## Adresses

- Facultatives quand les deux banques sont dans l'Espace économique européen. Le skill n'en demande donc pas.
- Obligatoires, avec le BIC, quand une des banques est hors de cet espace : Suisse, Royaume-Uni, Monaco, Andorre, Saint-Marin, Vatican, Albanie, Moldavie, Monténégro, Macédoine du Nord, Serbie.
- Le skill les écrit toujours en champs séparés, avec la ville et le pays. Les adresses en texte libre devaient disparaître en novembre 2026 ; l'European Payments Council a reporté cette fin et doit fixer une nouvelle date d'ici février 2027.

## Ce qui bloque la création

| Sujet | Règle |
|---|---|
| IBAN | Pays de la zone SEPA, longueur du pays, clé modulo 97 |
| Montant | De 0,01 à 999 999 999,99 €, deux décimales. « 1.234 » est refusé : milliers ou décimales ? |
| Référence, RUM | 35 caractères au plus ; lettres sans accent, chiffres, espace et `/ - ? : ( ) . , ' +` ; ni `/` au début ou à la fin, ni `//` |
| ICS | Clé modulo 97 calculée sans le code activité (positions 5 à 7) ; 13 caractères en France |
| Dates | Pas dans le passé ; un prélèvement se remet au plus tard la veille de l'échéance |
| Mandat | RUM et date de signature obligatoires ; une RUM ne sert qu'à un compte ; un mandat ponctuel (OOFF) ne sert qu'une fois |

Les accents et symboles des noms et libellés sont convertis (« é » devient « e », « & » devient « et »). La RUM n'est jamais convertie : elle doit rester identique à celle du mandat signé. Un nom est coupé à 70 caractères et un libellé à 140, avec un avertissement.

## Prélèvements

- **Séquence** : `RCUR` convient aussi pour le premier prélèvement d'une série ; `FRST` reste admis. `OOFF` : prélèvement unique. `FNAL` : dernier.
- **Changement de compte du client** : le même mandat continue. Mettre « oui » dans la colonne Nouvel IBAN et le nouveau compte dans la colonne IBAN ; le fichier porte alors la mention `SMNDA`. À partir du prélèvement suivant, vider la colonne.
- **Information préalable** : 14 jours calendaires avant l'échéance, sauf autre délai convenu avec le client.
- **Mandat inutilisé 36 mois** : il n'est plus valable, en faire signer un nouveau.
- **Contestation** : 8 semaines sans motif pour un prélèvement CORE, aucune pour un prélèvement B2B autorisé, 13 mois si le prélèvement n'était pas autorisé.
- **B2B** : réservé aux clients professionnels, avec un mandat interentreprises que le client déclare à sa banque.

## Vérification du bénéficiaire

Depuis octobre 2025, les banques comparent le nom et l'IBAN des virements. Écrire le nom du **titulaire du compte** tel qu'il figure sur le RIB, pas un nom commercial. Pour un fichier, la banque peut proposer ce contrôle en option.

## Refus courants

| Message de la banque | Cause probable |
|---|---|
| Format ou version non reconnu | Essayer `--version 2009`, ou demander à la banque la version attendue |
| Fichier déjà reçu | Même fichier déposé deux fois : vérifier avant d'en créer un nouveau |
| Émetteur inconnu | L'IBAN émetteur n'est pas dans le contrat de banque en ligne, ou le SIRET est exigé (`--siret`) |
| ICS non autorisé | La remise de prélèvements n'est pas ouverte chez cette banque pour cet identifiant |
| Date d'exécution refusée | Heure limite dépassée ou jour non bancaire |

Cette dernière table vient de la logique du format, pas d'une liste officielle : chaque banque a ses propres messages.

## Sources

- CFONB, guide ISO 20022 des remises de prélèvements, pain.008.001.08, version 1.1, octobre 2025 ; pain.008.001.02, version 1.7.
- CFONB, guides ISO 20022 des remises de virements, pain.001.001.09 et pain.001.001.03.
- CFONB, communication n° 20250044 du 10 décembre 2025 sur les noms et adresses.
- European Payments Council, règles EPC130-08 (prélèvements) et EPC132-08 (virements), version 2025 ; annonce du report de la fin des adresses non structurées, 2026.
- Natixis, guide de remise des ordres, octobre 2025 : information préalable, 36 mois, contestation, vérification du bénéficiaire.
- CIC, page « Virements en télétransmission », octobre 2026 : versions acceptées.
