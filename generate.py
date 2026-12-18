"""Create a new, deterministic synthetic data release. Monetary units are USD cents."""
import argparse
import hashlib
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def generate(root, profile='demo', seed=20261218):
    root = Path(root)
    if not isinstance(seed, int) or seed < 0:
        raise ValueError("Use a nonnegative integer seed.")
    if root.exists() and any(root.iterdir()):
        raise ValueError('Choose a new, empty output directory.')
    root.mkdir(parents=True, exist_ok=True)
    b, customers, n = {'demo': (5, 1000, 100000), 'full': (50, 100000, 10000000)}[profile]
    accounts, loans = customers * 3 // 2, customers * 2
    rng = np.random.default_rng(seed)
    db = duckdb.connect()
    db.execute("SET threads=2")
    files = {}

    def save(name, frame):
        path = root / (name + '.parquet')
        path.parent.mkdir(parents=True, exist_ok=True)
        db.register('batch', frame)
        db.execute("COPY batch TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(path)])
        db.unregister('batch')
        files[name + '.parquet'] = dict(rows=len(frame), sha256=digest(path))

    banks = np.arange(1, b + 1, dtype='int32')
    save('banks', pd.DataFrame(dict(bank_id=banks, bank_name=[f'Fiction Bank {x:02}' for x in banks],
                                    region=rng.choice(['North','South','East','West'], b))))
    ids = np.arange(1, customers + 1, dtype='int32')
    segments = rng.choice(['personal','business'], customers, p=[.85,.15])
    save('customers', pd.DataFrame(dict(customer_id=ids, segment=segments)))
    aid = np.arange(1, accounts + 1, dtype='int32')
    owner = np.r_[ids, rng.choice(ids, accounts-customers)]
    bank = np.arange(accounts, dtype='int32') % b
    rng.shuffle(bank)
    biz = segments[owner-1] == 'business'
    save('accounts', pd.DataFrame(dict(account_id=aid, customer_id=owner, bank_id=bank+1)))
    borrower = rng.integers(accounts, size=loans)
    start = rng.integers(-18,48,loans,dtype='int32')
    end = start + rng.choice([12,24,36,48,60],loans)
    bad = rng.random(loans) < .09
    default = np.where(bad, start + rng.integers(2,12,loans), 999)
    principal = rng.integers(100000,3000000,loans) * np.where(biz[borrower], 5, 1)
    save('loans', pd.DataFrame(dict(loan_id=np.arange(1,loans+1,dtype='int32'),
        account_id=aid[borrower], principal_cents=principal, start_idx=start, end_idx=end,
        impaired_idx=np.where(bad,default,999), rate_bps=rng.integers(300,1800,loans,dtype='int32'))))
    reports, labels, issues = [], [], []
    offset = 0
    for m, dt in enumerate(pd.date_range('2022-01-01', periods=48, freq='MS')):
        month = dt.strftime('%Y-%m')
        size = n//48 + int(m < n%48)
        tx = np.arange(offset+1, offset+size+1)
        offset += size
        ix = rng.integers(accounts, size=size)
        sec = rng.integers(0, dt.days_in_month*86400, size=size)
        direction = rng.choice(['IN','OUT'],size)
        channel = rng.choice(['card','wire','cash','mobile'],size,p=[.42,.13,.10,.35])
        amount = np.maximum(1,np.rint(rng.lognormal(8.7,1.1,size) *
            np.where(biz[ix], 8, 1) * (1.22 if dt.month == 12 else 1))).astype('int64')
        # Deliberate review scenarios, kept out of the raw features.
        k = size//500
        large, burst = rng.choice(size, k*2, replace=False).reshape(2,k)
        amount[large] *= 18
        for group in np.array_split(burst, max(1,k//5)):
            ix[group] = ix[group[0]]
            sec[group] = sec[group[0]]//3600*3600 + np.arange(len(group))*30
            channel[group] = 'mobile'
        for subset, reason in [(large,'amount_spike'),(burst,'activity_burst')]:
            labels.append(pd.DataFrame(dict(tx_id=tx[subset],scenario=reason)))
        frame = pd.DataFrame(dict(tx_id=tx, account_id=aid[ix],
            event_utc=dt+pd.to_timedelta(sec,unit='s'), direction=direction,
            channel=channel, amount_cents=amount))
        # Two extra raw rows per month. Never include these in the bank ledger.
        invalid = frame.iloc[[1]].copy()
        invalid['tx_id'] = n+m+1
        invalid['account_id'] = 0
        raw = pd.concat([frame, frame.iloc[[0]], invalid], ignore_index=True)
        save(f'transactions/month={month}/part', raw)
        def sums(keys, values, mask):
            out = np.zeros(b,dtype='int64')
            np.add.at(out,keys[mask],values[mask])
            return out
        active = (start<=m) & (m<end)
        outstanding = sums(bank[borrower],principal,active)
        impaired = sums(bank[borrower],principal,active & (default<=m))
        inflow = sums(bank[ix],amount,direction=='IN')
        outflow = sums(bank[ix],amount,direction=='OUT')
        if m % 3 == 2:
            target = (m//3*7+1)%b
            delta = (1 if m%2 else -1)*12500
            inflow[target] += delta
            issues.append(dict(bank_id=int(target+1),month_idx=m,delta_cents=delta))
        cash = outstanding//4 + 100000000
        assets = outstanding + cash
        equity = assets*rng.integers(75,181,b)//1000
        reports.append(pd.DataFrame(dict(bank_id=banks,month_idx=m,period=month,
            reported_in_cents=inflow,reported_out_cents=outflow,loans_cents=outstanding,
            impaired_cents=impaired,cash_cents=cash,assets_cents=assets,
            liabilities_cents=assets-equity,equity_cents=equity)))
    save('reports',pd.concat(reports,ignore_index=True))
    save('evaluation/scenarios',pd.concat(labels,ignore_index=True))
    save('evaluation/discrepancies',pd.DataFrame(issues))
    db.close()
    metadata = dict(version=1,profile=profile,seed=seed,currency='USD',valid_transactions=n,
                    banks=b,customers=customers,accounts=accounts,loans=loans,files=files)
    (root/'manifest.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(f'Generated {profile} in {root}: {n:,} valid transactions.')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('output',type=Path)
    p.add_argument('--profile',choices=['demo','full'],default='demo')
    p.add_argument('--seed',type=int,default=20261218)
    args = p.parse_args()
    generate(args.output,args.profile,args.seed)
