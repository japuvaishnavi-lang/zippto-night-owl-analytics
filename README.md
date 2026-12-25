# Zippto Night Owl Analytics

End-to-end analysis for India AI Open Round 2, using the supplied v1.1 dataset.

## Project structure
- `data/raw/` — original competition files
- `data/processed/` — cleaned post-launch delivered orders and supporting outputs
- `src/analysis.py` — reproducible cleaning and KPI pipeline
- `notebooks/zippto_night_owl_analysis.ipynb` — walkthrough notebook
- `sql/business_questions.sql` — DuckDB-compatible SQL for the 12 questions
- `dashboard/app.py` — Streamlit dashboard
- `reports/` — PDF report, answer table, quality audit, experiment inference, and CFO memo

## Setup
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python src/analysis.py
streamlit run dashboard/app.py
```

Open the dashboard URL printed by Streamlit.

## SQL
Run `src/analysis.py` first, then execute `sql/business_questions.sql` with DuckDB from the project root. The SQL reads the processed output and original raw files.

## Definitions used
- Night: 00:00–03:59 IST.
- Launch window: 28 September 2026 onward.
- Delivered orders only for the business KPI analysis.
- Refund rows are linked to their parent order IDs and reduce net GMV / net revenue.
- Duplicate order IDs are deduplicated; test orders are excluded.
- Night store cost: ₹2,300 per night-enabled store-night, allocated across that store-night's orders.

## Main finding
Night contribution margin is -₹24.36/order versus +₹94.88/order for day. Free delivery increases night orders per assigned user by 14.85%, but reduces contribution margin per assigned user by about ₹19.43. The recommendation is to avoid blanket free delivery and target improvements by city/store/hour.

## Important
All figures in the report are calculated from the attached competition dataset. Do not replace them with earlier illustrative examples.
