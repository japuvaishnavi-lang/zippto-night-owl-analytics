-- Zippto Night Owl: DuckDB SQL answer pack
-- Run src/analysis.py first. Then run these queries from the project root.
-- The processed CSV contains cleaned delivered orders since launch and calculated refund/cost fields.

CREATE OR REPLACE VIEW night_orders AS
SELECT * FROM read_csv_auto('data/processed/delivered_orders_since_launch.csv', header=true);

CREATE OR REPLACE VIEW all_delivered AS
SELECT * FROM read_csv_auto('data/processed/cleaned_delivered_orders_all_weeks.csv', header=true);

-- Q1. Clean delivered orders, all 16 weeks.
SELECT COUNT(*) AS clean_delivered_orders
FROM all_delivered;

-- Q2. Net GMV by city since launch, ranked.
SELECT city_clean AS city,
       ROUND(SUM(gmv) - SUM(refund_gmv), 2) AS net_gmv_inr
FROM night_orders
GROUP BY city_clean
ORDER BY net_gmv_inr DESC;

-- Q3. Night share of delivered orders since launch.
SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE is_night)
             / COUNT(*), 2) AS night_order_share_pct
FROM night_orders;

-- Q4. AOV (GMV) for night and day orders.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       ROUND(AVG(gmv), 2) AS average_order_value_inr,
       COUNT(*) AS orders
FROM night_orders
GROUP BY is_night
ORDER BY is_night DESC;

-- Q5. On-time delivery percentage.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes
                              THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM night_orders
GROUP BY is_night
ORDER BY is_night DESC;

-- Q6. Contribution margin per order. Night store costs are already allocated
-- across store-night orders; store-nights with zero orders are retained in the
-- fixed-cost total in src/analysis.py.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       ROUND(AVG(contribution_margin), 2) AS contribution_margin_per_order_inr
FROM night_orders
GROUP BY is_night
ORDER BY is_night DESC;

-- Q7. City with most negative night contribution margin per order.
SELECT city_clean AS city,
       ROUND(AVG(contribution_margin), 2) AS margin_per_night_order_inr
FROM night_orders
WHERE is_night
GROUP BY city_clean
ORDER BY margin_per_night_order_inr ASC
LIMIT 1;

-- Q8. Night repeat rate: customers with 2+ night orders / customers with 1+.
WITH customer_nights AS (
  SELECT customer_id, COUNT(*) AS night_orders
  FROM night_orders WHERE is_night
  GROUP BY customer_id
)
SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2)
             / COUNT(*), 2) AS night_repeat_rate_pct
FROM customer_nights;

-- Q9. Refund GMV as a percentage of GMV, night vs day.
SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS period,
       ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
FROM night_orders
GROUP BY is_night
ORDER BY is_night DESC;

-- Q10. Duplicate order rows removed (excess rows over one row per order_id).
SELECT SUM(n - 1) AS duplicate_rows_removed
FROM (
  SELECT order_id, COUNT(*) AS n
  FROM read_csv_auto('data/raw/orders.csv', header=true)
  GROUP BY order_id
  HAVING COUNT(*) > 1
);

-- Q11. Raw rows stamped in UTC (created_at ends with Z).
SELECT COUNT(*) AS utc_stamped_raw_rows
FROM read_csv_auto('data/raw/orders.csv', header=true)
WHERE ends_with(created_at, 'Z');

-- Q12. Night orders per assigned user and lift.
WITH night_counts AS (
  SELECT customer_id, COUNT(*) AS night_orders
  FROM night_orders
  WHERE is_night
  GROUP BY customer_id
),
group_orders AS (
  SELECT a.experiment_group,
         SUM(COALESCE(n.night_orders, 0)) AS night_orders,
         COUNT(DISTINCT a.customer_id) AS assigned_users
  FROM read_csv_auto('data/raw/experiment_assignment.csv', header=true) a
  LEFT JOIN night_counts n ON a.customer_id = n.customer_id
  GROUP BY a.experiment_group
),
rates AS (
  SELECT experiment_group, night_orders, assigned_users,
         night_orders * 1.0 / assigned_users AS orders_per_assigned_user
  FROM group_orders
)
SELECT *,
       ROUND(100.0 * (
         MAX(orders_per_assigned_user) FILTER (WHERE experiment_group='free_delivery')
         / MAX(orders_per_assigned_user) FILTER (WHERE experiment_group='control') - 1
       ), 2) AS free_delivery_lift_pct
FROM rates;
