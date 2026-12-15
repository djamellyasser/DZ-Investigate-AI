from sqlalchemy import text

BALANCES = text("""
WITH movements AS (
 SELECT sender_account_id AS account_id, -amount_centimes AS movement
 FROM banking.transactions WHERE transaction_status = 'completed' AND sender_account_id IS NOT NULL
 UNION ALL
 SELECT receiver_account_id, amount_centimes
 FROM banking.transactions WHERE transaction_status = 'completed' AND receiver_account_id IS NOT NULL
), flows AS (
 SELECT account_id, sum(movement) AS net FROM movements GROUP BY account_id
)
SELECT count(*) FILTER (WHERE a.opening_balance_centimes + COALESCE(f.net, 0) <> a.current_balance_centimes) AS mismatch_count,
       COALESCE(sum(a.opening_balance_centimes), 0) AS opening_minor,
       COALESCE(sum(f.net), 0) AS external_net_minor,
       COALESCE(sum(a.current_balance_centimes), 0) AS closing_minor,
       COALESCE(sum(a.current_balance_centimes - a.opening_balance_centimes - COALESCE(f.net, 0)), 0) AS difference_minor
FROM banking.accounts a LEFT JOIN flows f USING (account_id)
""")


def reconcile(connection):
    return {key: int(value) for key, value in connection.execute(BALANCES).mappings().one().items()}
