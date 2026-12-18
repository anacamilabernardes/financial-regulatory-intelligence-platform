-- Exercise 1. Replace both placeholders. Raw views are registered by pipeline.py.
-- Preserve all transaction fields plus bank_id and customer_id from raw.accounts.
CREATE TABLE silver.transactions AS
SELECT * FROM raw.transactions WHERE false;

-- One exception per rejected extra row. Required reasons: duplicate, unknown_account.
CREATE TABLE silver.exceptions AS
SELECT tx_id, '' AS reason FROM raw.transactions WHERE false;
