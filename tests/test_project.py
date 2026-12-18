from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import duckdb
from pipeline import run, BASE
from generate import generate
from baseline import benchmark


class Project(unittest.TestCase):
    def test_sample(self):
        with TemporaryDirectory() as tmp:
            data = BASE/'sample'
            dest = Path(tmp)/'demo'
            summary = run(data,dest)
            self.assertEqual(summary['absolute_gap_cents'],200000)
            self.assertEqual(summary['flagged_reports'],16)
            self.assertEqual(summary,run(data,dest))
            with duckdb.connect(str(dest/'warehouse.duckdb'),read_only=True) as db:
                self.assertEqual(db.execute('SELECT sum(transaction_count) FROM gold.bank_month').fetchone()[0],100000)
                self.assertEqual(db.execute('SELECT count(*) FROM silver.transactions ANTI JOIN raw.customers USING(customer_id)').fetchone()[0],0)
            results = benchmark(dest,data)
            self.assertEqual([r['year'] for r in results],[2024,2025])
            self.assertTrue(all(0 < r['hits'] < r['planted'] for r in results))

    def test_new_seed_and_integrity(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)/'fresh'
            generate(root,seed=123)
            self.assertEqual(run(root,Path(tmp)/'check')['bank_months'],240)
            with self.assertRaises(ValueError):
                generate(root)
            with (root/'accounts.parquet').open('ab') as f:
                f.write(b'corrupt')
            with self.assertRaisesRegex(ValueError,'Checksum failure'):
                run(root,Path(tmp)/'rejected')
