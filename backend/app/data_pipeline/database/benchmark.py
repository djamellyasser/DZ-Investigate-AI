from datetime import timedelta
from platform import machine, system
from statistics import median
from os import cpu_count

from sqlalchemy import text


MOVEMENTS = """
 SELECT receiver_account_id AS peer, amount_centimes, transaction_status, 'outgoing' AS direction
 FROM banking.transactions WHERE sender_account_id=:account AND timestamp BETWEEN :start AND :end
 UNION ALL
 SELECT sender_account_id AS peer, amount_centimes, transaction_status, 'incoming' AS direction
 FROM banking.transactions WHERE receiver_account_id=:account AND timestamp BETWEEN :start AND :end
"""
ACCOUNT_HISTORY = """
 SELECT * FROM banking.transactions
 WHERE (sender_account_id=:account OR receiver_account_id=:account) AND timestamp BETWEEN :start AND :end
 ORDER BY timestamp DESC, transaction_id DESC
"""
QUERIES = {
    "recent_100": ACCOUNT_HISTORY + " LIMIT 100",
    "customer_accounts": "SELECT account_id FROM banking.accounts WHERE customer_id=:customer ORDER BY account_id",
    "six_month_history": ACCOUNT_HISTORY,
    "historical_kyc": """SELECT * FROM banking.kyc_profiles WHERE customer_id=:customer
        AND valid_from <= CAST(:day AS date) AND (valid_until IS NULL OR valid_until > CAST(:day AS date))
        AND recorded_date <= CAST(:day AS date)""",
    "monthly_financial_profiles": """SELECT * FROM banking.financial_profiles WHERE customer_id=:customer
        AND available_from <= CAST(:release_day AS date) ORDER BY profile_period_end DESC""",
    "counterparties": f"""SELECT peer, count(*), sum(amount_centimes) FROM ({MOVEMENTS}) p
       WHERE peer IS NOT NULL AND transaction_status='completed' GROUP BY peer ORDER BY count(*) DESC, peer""",
    "aggregate_flows": f"""SELECT direction,count(*),sum(amount_centimes) FILTER (WHERE transaction_status='completed')
       FROM ({MOVEMENTS}) p GROUP BY direction""",
    "account_failed_attempts": """SELECT transaction_id FROM banking.transactions
      WHERE sender_account_id=:account AND timestamp BETWEEN :start AND :end AND transaction_status='failed'""",
    "global_channel_status": """SELECT count(*) FROM banking.transactions
      WHERE payment_channel='Internet' AND transaction_status='failed'""",
}


def indexes(node):
    names = {node["Index Name"]} if "Index Name" in node else set()
    for child in node.get("Plans", []):
        names.update(indexes(child))
    return sorted(names)


def benchmark(connection, repeats=5):
    connection.execute(text("ANALYZE banking.transactions"))
    account, customer = connection.execute(text("""
        WITH movement AS (
            SELECT sender_account_id AS id FROM banking.transactions WHERE sender_account_id IS NOT NULL
            UNION ALL SELECT receiver_account_id FROM banking.transactions WHERE receiver_account_id IS NOT NULL
        ), account_counts AS (
            SELECT id, count(*) AS n FROM movement GROUP BY id
        ), ranked AS (
            SELECT id, percent_rank() OVER (ORDER BY n, id) AS rank FROM account_counts
        )
        SELECT a.account_id, a.customer_id
        FROM ranked r JOIN banking.accounts a ON r.id=a.account_id
        ORDER BY abs(r.rank - 0.8), a.account_id LIMIT 1
    """)).one()
    start, end = connection.execute(text("SELECT min(timestamp), max(timestamp) FROM banking.transactions")).one()
    day = start.date() + timedelta(days=90)
    release_day = end.date() + timedelta(days=2)
    params = {"account": account, "customer": customer, "start": start, "end": end,
              "day": day, "release_day": release_day}
    results = {}
    for name, query in QUERIES.items():
        statement = text("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query)
        connection.execute(statement, params).scalar_one()
        docs = [connection.execute(statement, params).scalar_one()[0] for _ in range(repeats)]
        times = [doc["Execution Time"] for doc in docs]
        results[name] = {
            "median_ms": median(times), "min_ms": min(times), "max_ms": max(times),
            "indexes": indexes(docs[-1]["Plan"]), "rows": docs[-1]["Plan"]["Actual Rows"],
            "last_explain": docs[-1],
        }
    return {"system": system(), "machine": machine(), "host_logical_cpus": cpu_count(),
            "method": "One warm-up and five invocations per EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON). "
                      "Equivalent table-level SELECT plans exclude client serialization and expose physical index use.",
            "sample_account": account, "sample_customer": customer, "queries": results}
