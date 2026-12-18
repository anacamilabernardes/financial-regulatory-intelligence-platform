-- Exact duplicates are interchangeable. A conflicting transaction ID must fail validation.
CREATE TABLE silver.transactions AS
SELECT DISTINCT t.*, a.bank_id, a.customer_id
FROM raw.transactions t JOIN raw.accounts a USING(account_id)
WHERE amount_cents > 0 AND direction IN ('IN','OUT');

CREATE TABLE silver.exceptions AS
SELECT tx_id, 'unknown_account' reason FROM raw.transactions ANTI JOIN raw.accounts USING(account_id)
UNION ALL
SELECT tx_id, 'duplicate' FROM raw.transactions GROUP BY tx_id HAVING count(*)>1;
