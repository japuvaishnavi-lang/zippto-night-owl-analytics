# M7 — AI Judgment

## Where AI helped
- Drafted a reproducible data-cleaning sequence for mixed IST/UTC timestamps, duplicate order IDs, city normalization, test-order exclusion, and refund linkage.
- Helped structure the 12 business-question SQL pack and the Streamlit dashboard.
- Helped translate the experiment results into a CFO-oriented recommendation.

## How the output was checked
- Re-ran the complete pipeline from the original uploaded CSV/JSON files.
- Reconciled raw rows, unique order IDs, duplicate excess rows, test rows, delivered orders, and refund rows.
- Independently recomputed core KPIs with Pandas group-bys and compared them with the saved summary.
- Checked experiment denominators against the 42,000 unique assigned users and verified the two assignment groups have no duplicate customer IDs.
- Checked the city distribution across experiment groups (chi-square p=0.492).

## One place AI was wrong / required correction
An early illustrative dashboard example used made-up KPI values before the source files were available. Those values were not analytical findings and were discarded. The final dashboard and report use only calculations from the uploaded dataset. A second important guardrail was distinguishing 917 raw test rows from 900 unique test orders after deduplication; the business KPI exclusion count is 900.

## Human judgment retained
The recommendation is not to stop night delivery everywhere. It is to stop blanket free delivery and target operational changes at the weakest city/store-hour combinations, then validate incremental contribution margin in a follow-up randomized test.
