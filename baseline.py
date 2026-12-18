"""Offline benchmark. Flag unusually large events or clustered activity at hour close."""
import json
import sys
from pathlib import Path
import duckdb

def benchmark(out, data):
    with duckdb.connect(str(out/'warehouse.duckdb'),read_only=True) as con:
        con.execute("SET threads=2")
        con.execute("SET memory_limit='2GB'")
        con.execute("""
        CREATE TEMP TABLE limits AS
        SELECT channel, segment, quantile_disc(amount_cents,0.995) AS cap
        FROM silver.transactions JOIN raw.customers USING(customer_id)
        WHERE event_utc < DATE '2024-01-01' GROUP BY 1,2
        """)
        con.execute("""
        CREATE TEMP TABLE scores AS
        WITH events AS (
          SELECT tx_id,year(event_utc) AS yr,amount_cents,cap,
                 count(*) OVER (PARTITION BY account_id,date_trunc('hour',event_utc)) AS events_in_hour
          FROM silver.transactions JOIN raw.customers USING(customer_id)
          JOIN limits USING(channel,segment)
          WHERE event_utc >= DATE '2024-01-01'
        )
        SELECT tx_id,yr,amount_cents>cap OR events_in_hour>=4 AS alert FROM events
        """)
        con.execute("CREATE TEMP TABLE labels AS SELECT * FROM read_parquet(?)", [str(data/'evaluation/scenarios.parquet')])
        rows = con.execute("""
        SELECT yr,count(*) AS events,count(scenario) AS planted,countif(alert) AS flagged,
               countif(alert AND scenario IS NOT NULL) AS hits
        FROM scores LEFT JOIN labels USING(tx_id) GROUP BY yr ORDER BY yr
        """).fetchall()
        results = [dict(year=y,events=n,planted=p,alerts=a,hits=h,
                        precision=round(h/a,5) if a else None,recall=round(h/p,5) if p else None)
                   for y,n,p,a,h in rows]
        (out/'baseline.json').write_text(json.dumps(results,indent=2)+'\n')
        print(results)
        return results

if __name__=='__main__':
    benchmark(Path(sys.argv[1]),Path(sys.argv[2]))
