"""Build a local analytical warehouse from a trusted synthetic release."""
import argparse
import json
from pathlib import Path
import duckdb
from generate import digest

BASE = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise ValueError(message)


def run(root, output, models=BASE/'reference'):
    root, output = Path(root).resolve(), Path(output)
    meta = json.loads((root/'manifest.json').read_text())
    check(set(meta['files']) == {p.relative_to(root).as_posix() for p in root.rglob('*.parquet')},
          'Unexpected or missing Parquet file')
    for name, item in meta['files'].items():
        check(digest(root/name)==item['sha256'], f'Checksum failure: {name}')
    output.mkdir(parents=True,exist_ok=True)
    target = output/'warehouse.duckdb'
    temp = output/'building.duckdb'
    check(not temp.exists(), 'Use a fresh output directory after a failed run')
    with duckdb.connect(str(temp)) as db:
        q = db.execute
        q("SET threads=3")
        q("SET memory_limit='2GB'")
        q("SET preserve_insertion_order=false")
        for schema in ('raw','silver','gold'):
            q('CREATE SCHEMA '+schema)
        for name in ('banks','customers','accounts','loans','reports','transactions'):
            path = root/('transactions/month=*/part.parquet' if name=='transactions' else name+'.parquet')
            q(f"CREATE VIEW raw.{name} AS SELECT * FROM read_parquet('{path.as_posix().replace(chr(39),chr(39)*2)}', hive_partitioning=true)")
        for name, key in [('banks','bank_id'),('customers','customer_id'),('accounts','account_id'),('loans','loan_id')]:
            check(q(f'SELECT count(*),count(DISTINCT {key}) FROM raw.{name}').fetchone()==(meta[name],)*2,name)
        for sql in ['01_silver.sql','02_gold.sql']:
            q((Path(models)/sql).read_text())
        def scalar(sql):
            return q(sql).fetchone()[0]
        n = meta['valid_transactions']
        check(scalar('SELECT count(*) FROM raw.transactions')==n+96,'Raw total')
        check(scalar('SELECT count(*) FROM silver.transactions')==n,'Clean total')
        check(scalar('SELECT count(DISTINCT tx_id) FROM silver.transactions')==n,'Duplicate ID')
        check(not scalar("""SELECT count(*) FROM silver.transactions
            WHERE month <> strftime(event_utc,'%Y-%m') OR amount_cents<=0"""),'Bad event')
        errors = dict(q('SELECT reason,count(*) FROM silver.exceptions GROUP BY 1').fetchall())
        check(errors=={'unknown_account':48,'duplicate':48},'Exception counts')
        check(q('SELECT count(*),count(DISTINCT (bank_id,period)),sum(transaction_count) FROM gold.bank_month').fetchone()
              ==(meta['banks']*48,meta['banks']*48,n),'Coverage')
        check(not scalar("""SELECT count(*) FROM gold.bank_month WHERE
          actual_in_cents IS NULL OR actual_out_cents IS NULL OR out_gap_cents<>0
          OR assets_cents<>liabilities_cents+equity_cents OR assets_cents<>loans_cents+cash_cents
          OR computed_loans_cents<>loans_cents OR computed_impaired_cents<>impaired_cents"""),'Balance checks')
        # Offline scoring only, after all transformations are complete.
        db.read_parquet(str(root/'evaluation/discrepancies.parquet')).create_view('expected')
        check(not scalar("""WITH actual AS
          (SELECT bank_id,month_idx,in_gap_cents AS delta_cents FROM gold.bank_month WHERE in_gap_cents<>0)
          SELECT count(*) FROM actual FULL OUTER JOIN expected USING(bank_id,month_idx,delta_cents)
          WHERE actual.bank_id IS NULL OR expected.bank_id IS NULL"""),'Reconciliation mismatch')
        summary = dict(profile=meta['profile'],seed=meta['seed'],valid_transactions=n,
            exceptions=errors, bank_months=meta['banks']*48,
            flagged_reports=scalar('SELECT count(*) FROM gold.bank_month WHERE in_gap_cents<>0'),
            absolute_gap_cents=scalar('SELECT sum(abs(in_gap_cents)) FROM gold.bank_month'))
        for name,stmt in [('bank_month','SELECT * FROM gold.bank_month ORDER BY period,bank_id'),
                          ('exceptions','SELECT * FROM silver.exceptions ORDER BY tx_id'),
                          ('banks','SELECT * FROM raw.banks ORDER BY bank_id')]:
            q(f'COPY ({stmt}) TO ? (HEADER, DELIMITER \',\')',[str(output/(name+'.csv'))])
        q('DROP VIEW expected')
    temp.replace(target)
    (output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(summary)
    return summary


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('data',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--models',type=Path,default=BASE/'reference')
    args = p.parse_args()
    run(args.data,args.output,args.models)
