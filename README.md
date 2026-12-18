# Financial Regulatory Intelligence Platform

**Which monthly filings disagree with the underlying transactions, and which events deserve review?** This reproducible portfolio project uses entirely fictional institutions to answer two separate questions. An exact accounting check finds discrepancies. A statistical rule ranks no one and only flags unusual activity for review.

[Guia prático em português](GUIA_PT.md) · [Data contract](docs/DATA.md) · [Exercises](sql/) · [Reference SQL](reference/)

## Local architecture

```mermaid
flowchart TD
  A[Python generator] --> B[Monthly Parquet partitions]
  A --> C[Accounts, loans and filings]
  B --> D[Silver transactions]
  C --> D
  D --> E[Exceptions]
  D --> F[Monthly flows]
  C --> G[Loan balances]
  F --> H[Gold reconciliation]
  G --> H
  C --> H
  H --> I[DuckDB and CSV]
  D --> J[Hourly alert rules]
  K[Held-out synthetic scenarios] --> L[Offline scoring]
  J --> L
```

## Run locally

Use Python 3.12 and run from the repository root. Activate a virtual environment first. The sample is included. No cloud credentials required.

```bash
python -m pip install -r requirements.txt
python inspect_data.py sample
python pipeline.py sample build/demo
python baseline.py build/demo sample
python -m unittest discover -s tests -v
```

To generate the large release locally, use an empty destination. Skip generation if you extracted the full package into `data/frip_full`.

```bash
python generate.py data/frip_full --profile full --seed 20261218
python pipeline.py data/frip_full build/full
python baseline.py build/full data/frip_full
```

The warehouse contains persistent Silver and Gold tables. Raw views point at the original absolute Parquet paths. Rebuild after moving files. Use separate output directories per profile. Keep the data and warehouse from the same run together for evaluation.

## Verified reference results

| Measure | Included sample | Full release |
|---|---:|---:|
| Institutions / customers / accounts | 5 / 1,000 / 1,500 | 50 / 100,000 / 150,000 |
| Loan contracts / monthly filings | 2,000 / 240 | 200,000 / 2,400 |
| Raw rows / accepted events | 100,096 / 100,000 | 10,000,096 / 10,000,000 |
| Duplicate rows / invalid accounts | 48 / 48 | 48 / 48 |
| Inconsistent filings / absolute gap | 16 / USD 2,000 | 16 / USD 2,000 |
| 2025 planted events / detections | 96 / 71 | 9,984 / 7,437 |
| 2025 event precision / recall | 39.89% / 73.96% | 42.72% / 74.49% |

Reconcile by bank and month before aggregating. The signed total is zero even though 16 filings disagree. The full 2025 benchmark produces 17,408 alerts, including 9,971 unplanted events. Review cost matters. See [run evidence](docs/results/).

**Scope.** Implemented locally with Python, DuckDB and Parquet. No live financial data, production deployment, regulatory compliance claim or determination of fraud. Simulated balances and anomalies are deliberately simplified. The sample is generated separately from the full release. The generator defines the benchmark, so a high detection score cannot establish operational effectiveness.

**Next milestones.** Implement the independent SQL exercises, incremental load and audit history, Power BI report, ML challenger and optional cloud deployment. Change this section as each deliverable is verified.
