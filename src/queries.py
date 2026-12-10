"""TPC-H queries used to compare Delta table snapshots."""

QUERIES = {
    "q13": """
        SELECT order_count, COUNT(*) AS customer_count
        FROM (
            SELECT c.c_custkey, COUNT(o.o_orderkey) AS order_count
            FROM customers c LEFT JOIN orders o
              ON c.c_custkey = o.o_custkey
             AND o.o_comment NOT LIKE '%special%requests%'
            GROUP BY c.c_custkey
        ) AS customer_orders
        GROUP BY order_count
        ORDER BY customer_count DESC, order_count DESC
    """,
    "q22": """
        WITH eligible AS (
            SELECT c_custkey, SUBSTRING(c_phone, 1, 2) AS country_code, c_acctbal
            FROM customers
            WHERE SUBSTRING(c_phone, 1, 2) IN ('13','31','23','29','30','18','17')
        )
        SELECT country_code, COUNT(*) AS customer_count, SUM(c_acctbal) AS balance
        FROM eligible c
        WHERE c_acctbal > (SELECT AVG(c_acctbal) FROM eligible WHERE c_acctbal > 0)
          AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.o_custkey = c.c_custkey)
        GROUP BY country_code
        ORDER BY country_code
    """,
}
