"""First exploration, independent of the reference solution."""
from pathlib import Path
import sys
import duckdb
root = Path(sys.argv[1] if len(sys.argv)>1 else 'sample')
with duckdb.connect() as db:
    db.read_parquet((root/'transactions/month=*/part.parquet').as_posix(),hive_partitioning=True).create_view('events')
    db.read_parquet(str(root/'accounts.parquet')).create_view('accounts')
    print(db.sql("""
      SELECT month, count(*) AS raw_rows, count(*)-count(DISTINCT tx_id) AS extra_ids,
             countif(bank_id IS NULL) AS unmapped
      FROM events LEFT JOIN accounts USING(account_id)
      GROUP BY month ORDER BY month LIMIT 6
    """))
