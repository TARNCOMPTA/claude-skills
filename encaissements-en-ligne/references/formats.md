# Formats reconnus et règles appliquées

Vérifié le 26/12/2026.

## Colonnes

| Plateforme | Export | Colonnes lues |
|---|---|---|
| Stripe | Transactions du solde (tableau de bord) | `id`, `Type`, `Amount`, `Fee`, `Net`, `Currency`, `Created (UTC)`, `Description` |
| Stripe | Rapports détaillés | `balance_transaction_id`, `created_utc` ou `created`, `gross`, `fee`, `net`, `currency`, `reporting_category`, `description`, `payout_id`, `invoice_number` |
| GoCardless | Transactions d'un versement | `resources.type`, `resources.charge_date`, `gross_amount`, `gocardless_fees`, `app_fees`, `net_amount`, `currency`, `payouts.id`, `payouts.arrival_date`, `resources.reference` |
| SumUp | Transactions, rapport détaillé | `Date`, `Transaction ID`, `Transaction type`, `Status`, `Description`, `Total`, `Fee`, `Payout`, `Payout date`, `Payout ID` |

Sources :
- Stripe, rapport de solde : https://docs.stripe.com/reports/report-types/balance
- Stripe, catégories d'opérations : https://docs.stripe.com/reports/reporting-categories
- GoCardless, transactions d'un versement : https://support.gocardless.com/hc/en-gb/articles/17144251867548-Payout-breakdown-reports-Transactions
- SumUp : pas de liste officielle trouvée. Colonnes relevées dans un convertisseur public, https://github.com/NightfallAutomotive/sumup-freeagent-converter. **À confirmer sur un vrai export**, surtout si les titres sont en français.

## Types d'opérations

| Classement | Types de l'export |
|---|---|
| Vente | `charge`, `payment`, `sale` |
| Remboursement | `refund`, `payment_refund`, `refund_failure` (remboursement échoué, en sens inverse) |
| Litige ou retenue | `dispute`, `dispute_reversal`, `chargeback`, `adjustment`, `failure`, versement SumUp *adjusted* |
| Commission | `fee`, `stripe_fee`, `network_cost` |
| Virement | `payout`, `payout_cancel`, `payout_failure`, `payout_reversal` |

Sans ligne de virement, les virements sont recalculés en regroupant les opérations par numéro de versement.

## Heure

Stripe date ses opérations en temps universel. Les heures sont ramenées à celle de Paris : une vente du 30 novembre à 23 h 30 UTC est du 1er décembre.

## TVA des commissions

Le skill ne décide pas à la place de la facture. Pour les comptes européens, Stripe indique facturer depuis l'Irlande et sans TVA, sauf dans quelques pays (https://support.stripe.com/questions/global-taxation-of-stripe-fees). Une facture sans TVA peut relever de l'autoliquidation (services reçus d'un prestataire établi hors de France, article 283, 2 du CGI) ou d'une exonération (opérations bancaires et financières, article 261 C du CGI). Lire la mention portée sur la facture, service par service.
