# Data contract v1

All IDs are synthetic and local to a release. The period runs from January 2022 (index 0) to December 2025 (47). All *_cents fields are integer USD cents. Divide by 100 only for display. Monthly cutoffs use UTC. All source files are Parquet except manifest.json, which contains the seed, row counts and SHA-256 digests. The checksums detect accidental modification, not malicious replacement of the manifest.

| Source and grain | Fields and meanings |
|---|---|
| banks, one institution | bank_id PK, bank_name fictional display name, region fictional grouping |
| customers, one owner | customer_id PK, segment personal or business |
| accounts, one account | account_id PK, bank_id → banks, customer_id → customers. One owner per account. All accounts exist for the entire window. |
| transactions/month=YYYY-MM/part, one raw event copy | tx_id business key, account_id → accounts, event_utc timestamp, direction IN or OUT relative to account, channel card/wire/cash/mobile, amount_cents positive magnitude. month is derived from the path. The counterparty is external. |
| loans, one contract | loan_id PK, account_id → accounts, start_idx inclusive, end_idx exclusive, principal_cents original principal, impaired_idx first impaired month (999 means never), rate_bps annual basis points (100 = 1 percentage point). Negative indices predate the window. |
| reports, one submission per bank and month | bank_id + month_idx PK, period YYYY-MM, reported_in_cents and reported_out_cents positive flow totals, loans_cents outstanding principal, impaired_cents impaired principal, cash_cents, assets_cents, liabilities_cents, equity_cents month-end stocks |
| evaluation/scenarios, one injected event | tx_id, scenario amount_spike or activity_burst. Unlisted events are negatives for this simulation. |
| evaluation/discrepancies, one erroneous filing | bank_id, month_idx, delta_cents signed error. For final scoring only. |

## Accounting model and intentional exceptions

Loans are interest-only with principal outstanding until maturity. Include a contract at m when start_idx ≤ m < end_idx. Include impaired exposure when also impaired_idx ≤ m. No amortization, provisions, recoveries or interest flows. Loans that matured before 2022 remain in history. Future impairment dates are known to the simulator only. Never use them as predictive features. Transaction activity and lending are separate processes. Cash and equity are simulated snapshots, not a roll-forward of transaction flows. Assets equal cash plus principal and equal liabilities plus equity.

Each month contains one extra identical transaction copy and one row with account_id 0. Preserve one valid copy. Reject the orphan. Every third month one institution reports an inflow error of +12,500 or −12,500 cents. These filing errors are independent of transaction scenarios. Do not use calendar rules or identifiers as predictors.

## Required outputs

- `silver.transactions` has all transaction fields including month, plus customer_id and bank_id. Unique tx_id. `silver.exceptions` has tx_id and reason (duplicate or unknown_account).
- `gold.bank_month` retains all report fields plus transaction_count, actual_in_cents, actual_out_cents, in_gap_cents and out_gap_cents (reported minus actual), computed_loans_cents, computed_impaired_cents, impaired_share and equity_share. Ratios are fractions, with NULL for zero denominator. Neither ratio is a regulatory capital measure.
- `bank_month.csv`, `banks.csv` and `exceptions.csv` support analysis. `summary.json` records control totals. `baseline.json` records event-level performance by year.
- The reference solution is a full refresh for this fixture. Extra invalid types or conflicting copies need explicit rules before extending the dataset. Source IDs and outcomes are not features. Do not combine demo and full IDs.

## Evaluation protocol

Estimate channel × segment 99.5th percentiles on 2022–23. At hour close, flag events above the corresponding cap or belonging to an account with at least four events that hour. Use 2024 for validation and reserve 2025 for the final comparison. A burst may create multiple event alerts. The rule uses all events within a closed hour and cannot be described as real-time scoring at transaction arrival. Only join scenario labels after computing predictions. The threshold is an exercise setting, not a financial standard.
