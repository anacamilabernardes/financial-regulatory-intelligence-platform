CREATE TABLE gold.bank_month AS
WITH flows AS (
    SELECT bank_id, month AS period, count(*) AS transaction_count,
           sum(CASE WHEN direction='IN' THEN amount_cents ELSE 0 END)::BIGINT AS actual_in_cents,
           sum(CASE WHEN direction='OUT' THEN amount_cents ELSE 0 END)::BIGINT AS actual_out_cents
    FROM silver.transactions GROUP BY 1,2
), balances AS (
    SELECT a.bank_id, m AS month_idx, sum(principal_cents)::BIGINT AS calculated_loans_cents,
           sum(CASE WHEN impaired_idx <= m
                    THEN principal_cents ELSE 0 END)::BIGINT AS calculated_impaired_cents
    FROM raw.loans l JOIN raw.accounts a USING(account_id)
    CROSS JOIN range(48) AS months(m)
    WHERE start_idx<=m AND m<end_idx GROUP BY 1,2
)
SELECT r.*, f.transaction_count, f.actual_in_cents, f.actual_out_cents,
       reported_in_cents-actual_in_cents AS in_gap_cents,
       reported_out_cents-actual_out_cents AS out_gap_cents,
       coalesce(calculated_loans_cents,0) AS computed_loans_cents,
       coalesce(calculated_impaired_cents,0) AS computed_impaired_cents,
       impaired_cents/nullif(loans_cents,0) AS impaired_share,
       equity_cents/nullif(assets_cents,0) AS equity_share
FROM raw.reports r LEFT JOIN flows f USING(bank_id,period)
LEFT JOIN balances USING(bank_id,month_idx);
