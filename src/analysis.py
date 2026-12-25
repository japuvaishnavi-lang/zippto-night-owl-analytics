from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

orders = pd.read_csv(DATA / "orders.csv")
customers = pd.read_csv(DATA / "customers.csv")
stores = pd.read_csv(DATA / "stores.csv")
assign = pd.read_csv(DATA / "experiment_assignment.csv")
rider_cost = pd.read_csv(DATA / "cost_rider_by_hour.csv")
cost = json.loads((DATA / "cost_sheet.json").read_text())

# App timestamps are IST; legacy_pos timestamps ending in Z are UTC.
orders["created_ist"] = pd.NaT
app = orders["source_system"].eq("app")
orders.loc[app, "created_ist"] = pd.to_datetime(
    orders.loc[app, "created_at"], format="mixed", errors="coerce"
)
legacy = ~app
orders.loc[legacy, "created_ist"] = (
    pd.to_datetime(orders.loc[legacy, "created_at"], utc=True, format="mixed", errors="coerce")
      .dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
)
orders["city_clean"] = (
    orders["city"].str.strip().str.lower().map({
        "mumbai": "Mumbai", "bombay": "Mumbai",
        "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
        "gurugram": "Gurugram", "gurgaon": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad"
    })
)
raw_rows = len(orders)
utc_rows = orders["created_at"].str.endswith("Z").sum()
duplicate_rows = orders.duplicated("order_id", keep="first").sum()
orders = orders.drop_duplicates("order_id", keep="first").copy()
test_orders_excluded = int(orders["is_test"].sum())
orders = orders.loc[~orders["is_test"]].copy()

delivered = orders.loc[orders["status"].eq("DELIVERED")].copy()
delivered.to_csv(OUT / "cleaned_delivered_orders_all_weeks.csv", index=False)
refunds = orders.loc[orders["status"].eq("REFUNDED")].copy()
refunds["parent_order_id"] = refunds["order_id"].str.replace(r"-R$", "", regex=True)
refunds["refund_gmv"] = refunds["gmv"].abs()
refund_map = refunds.groupby("parent_order_id")["refund_gmv"].sum()

delivered["refund_gmv"] = delivered["order_id"].map(refund_map).fillna(0)
delivered["order_date"] = delivered["created_ist"].dt.normalize()
delivered["hour"] = delivered["created_ist"].dt.hour
delivered["is_night"] = delivered["hour"].between(0, 3)
delivered["rider_cost"] = delivered["hour"].map(
    rider_cost.set_index("hour")["rider_cost_per_order"]
)
delivered["net_revenue"] = (
    cost["gross_margin_on_goods"] *
    (delivered["gmv"] - delivered["discount"] - delivered["refund_gmv"])
    + delivered["delivery_fee"]
)
delivered["variable_margin"] = (
    delivered["net_revenue"] - delivered["rider_cost"]
    - cost["packaging_cost_per_order"]
)

launch = pd.Timestamp("2026-09-28")
since = delivered.loc[delivered["created_ist"].ge(launch)].copy()
night = since.loc[since["is_night"]].copy()
day = since.loc[~since["is_night"]].copy()

# Allocate night store fixed costs over orders at each store-night.
night_stores = stores.loc[stores["night_enabled"]].copy()
dates = pd.date_range(launch, since["created_ist"].max().normalize(), freq="D")
store_nights = pd.MultiIndex.from_product(
    [night_stores["store_id"], dates], names=["store_id", "order_date"]
).to_frame(index=False)
store_nights = store_nights.merge(
    night_stores[["store_id", "city"]], on="store_id", how="left"
)
counts = night.groupby(["store_id", "order_date"]).size().rename("orders").reset_index()
store_nights = store_nights.merge(counts, on=["store_id", "order_date"], how="left")
store_nights["orders"] = store_nights["orders"].fillna(0)
store_nights["fixed_cost"] = cost["night_store_cost_per_store_per_night_inr"]
store_nights["fixed_cost_per_order"] = (
    store_nights["fixed_cost"] / store_nights["orders"].replace(0, np.nan)
)
night = night.merge(
    store_nights[["store_id", "order_date", "fixed_cost_per_order"]],
    on=["store_id", "order_date"], how="left"
)
night["fixed_cost_per_order"] = night["fixed_cost_per_order"].fillna(0)
night["contribution_margin"] = night["variable_margin"] - night["fixed_cost_per_order"]
day["contribution_margin"] = day["variable_margin"]

night_cm = (
    night["variable_margin"].sum() - store_nights["fixed_cost"].sum()
) / len(night)
day_cm = day["variable_margin"].sum() / len(day)

# Outputs for dashboard and SQL.
since["rider_cost"] = since["hour"].map(rider_cost.set_index("hour")["rider_cost_per_order"])
since["net_revenue"] = cost["gross_margin_on_goods"] * (
    since["gmv"] - since["discount"] - since["refund_gmv"]
) + since["delivery_fee"]
since["variable_margin"] = since["net_revenue"] - since["rider_cost"] - cost["packaging_cost_per_order"]
since = since.merge(
    store_nights[["store_id", "order_date", "fixed_cost_per_order"]],
    on=["store_id", "order_date"], how="left"
)
since["fixed_cost_per_order"] = since["fixed_cost_per_order"].fillna(0)
since["contribution_margin"] = since["variable_margin"] - np.where(
    since["is_night"], since["fixed_cost_per_order"], 0
)
since["experiment_group"] = since["customer_id"].map(
    assign.set_index("customer_id")["experiment_group"]
)
since.to_csv(OUT / "delivered_orders_since_launch.csv", index=False)

# KPI summary.
night_customers = night.groupby("customer_id").size()
metrics = {
    "raw_order_rows": int(raw_rows),
    "duplicate_rows_removed": int(duplicate_rows),
    "utc_stamped_rows": int(utc_rows),
    "test_orders_excluded": test_orders_excluded,
    "clean_delivered_orders_all_16_weeks": int(len(delivered)),
    "delivered_since_launch": int(len(since)),
    "night_orders_since_launch": int(len(night)),
    "day_orders_since_launch": int(len(day)),
    "night_order_share_pct": float(len(night) / len(since) * 100),
    "night_aov_inr": float(night["gmv"].mean()),
    "day_aov_inr": float(day["gmv"].mean()),
    "night_ontime_pct": float((night["delivered_minutes"] <= night["promised_minutes"]).mean() * 100),
    "day_ontime_pct": float((day["delivered_minutes"] <= day["promised_minutes"]).mean() * 100),
    "night_contribution_margin_per_order": float(night_cm),
    "day_contribution_margin_per_order": float(day_cm),
    "night_repeat_rate_pct": float((night_customers >= 2).mean() * 100),
    "night_refund_rate_pct": float(night["refund_gmv"].sum() / night["gmv"].sum() * 100),
    "day_refund_rate_pct": float(day["refund_gmv"].sum() / day["gmv"].sum() * 100),
    "night_store_nights": int(len(store_nights)),
    "zero_order_store_nights": int((store_nights["orders"] == 0).sum()),
    "night_store_cost_total_inr": float(store_nights["fixed_cost"].sum())
}
(OUT / "summary_metrics.json").write_text(json.dumps(metrics, indent=2))
print(json.dumps(metrics, indent=2))


# City outputs.
city_gmv = since.groupby("city_clean").agg(
    gmv=("gmv", "sum"), refund_gmv=("refund_gmv", "sum")
)
city_gmv["net_gmv"] = city_gmv["gmv"] - city_gmv["refund_gmv"]
city_gmv.sort_values("net_gmv", ascending=False).to_csv(OUT / "net_gmv_by_city.csv")

city_store_cost = night_stores.groupby("city").size().rename("night_enabled_stores")
city_store_cost = city_store_cost.to_frame()
city_store_cost["fixed_cost"] = (
    city_store_cost["night_enabled_stores"] * len(dates)
    * cost["night_store_cost_per_store_per_night_inr"]
)
city_margin = night.groupby("city_clean").agg(
    variable_margin=("variable_margin", "sum"),
    night_orders=("order_id", "count")
).join(city_store_cost["fixed_cost"])
city_margin["contribution_margin_total"] = city_margin["variable_margin"] - city_margin["fixed_cost"]
city_margin["margin_per_night_order"] = city_margin["contribution_margin_total"] / city_margin["night_orders"]
city_margin.sort_values("margin_per_night_order").to_csv(OUT / "night_contribution_margin_by_city.csv")

# Experiment readout: all assigned users are retained, including users with zero night orders.
from scipy.stats import t as student_t, ttest_ind, chi2_contingency, norm
night_since = since.loc[since["is_night"]].copy()
night_since["fixed_cost_per_order"] = night_since["fixed_cost_per_order"].fillna(0)
night_since["contribution_margin"] = night_since["variable_margin"] - night_since["fixed_cost_per_order"]
user_base = assign[["customer_id", "experiment_group"]].merge(
    customers[["customer_id", "city"]].rename(columns={"city": "customer_city"}),
    on="customer_id", how="left", validate="one_to_one"
)
user_orders = night_since.groupby("customer_id").agg(
    night_orders=("order_id", "count"),
    total_margin=("contribution_margin", "sum"),
    avg_aov=("gmv", "mean"),
    avg_margin_per_order=("contribution_margin", "mean")
)
user = user_base.merge(user_orders, on="customer_id", how="left")
user[["night_orders", "total_margin"]] = user[["night_orders", "total_margin"]].fillna(0)
exp_summary = user.groupby("experiment_group").agg(
    assigned_users=("customer_id", "count"),
    night_orders=("night_orders", "sum"),
    converted_users=("night_orders", lambda x: int((x > 0).sum())),
    orders_per_assigned_user=("night_orders", "mean"),
    margin_per_assigned_user=("total_margin", "mean")
)
exp_summary["conversion_pct"] = 100 * exp_summary["converted_users"] / exp_summary["assigned_users"]
exp_summary.to_csv(ROOT / "reports" / "experiment_group_summary.csv")

def welch(a, b):
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    diff = a.mean() - b.mean()
    va, vb = a.var(ddof=1), b.var(ddof=1)
    se = np.sqrt(va / len(a) + vb / len(b))
    df = (va / len(a) + vb / len(b)) ** 2 / (
        (va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1)
    )
    crit = student_t.ppf(0.975, df)
    return a.mean(), b.mean(), diff, diff - crit * se, diff + crit * se, ttest_ind(a, b, equal_var=False).pvalue

inference = []
for metric, label, unit in [
    ("night_orders", "Night orders per assigned user", "orders/user"),
    ("total_margin", "Contribution margin per assigned user", "INR/user")
]:
    a = user.loc[user.experiment_group == "free_delivery", metric].values
    b = user.loc[user.experiment_group == "control", metric].values
    ma, mb, d, lo, hi, p = welch(a, b)
    inference.append([label, ma, mb, d, lo, hi, p, unit])
for metric, label, unit in [
    ("avg_aov", "User-level average order value", "INR/order"),
    ("avg_margin_per_order", "User-level average contribution margin/order", "INR/order")
]:
    a = user.loc[(user.experiment_group == "free_delivery") & user[metric].notna(), metric].values
    b = user.loc[(user.experiment_group == "control") & user[metric].notna(), metric].values
    ma, mb, d, lo, hi, p = welch(a, b)
    inference.append([label, ma, mb, d, lo, hi, p, unit])
pd.DataFrame(inference, columns=[
    "metric", "free_delivery_mean", "control_mean", "difference",
    "ci95_low", "ci95_high", "p_value", "unit"
]).to_csv(ROOT / "reports" / "experiment_inference.csv", index=False)

# Weekly novelty readout: night orders per assigned user, with a fixed denominator per arm.
night_since["week_start"] = night_since["created_ist"].dt.to_period("W-SUN").apply(lambda p: p.start_time)
weekly_counts = night_since.groupby(["experiment_group", "week_start"]).size().unstack(0, fill_value=0)
weekly = weekly_counts.copy()
for group in weekly.columns:
    weekly[group] = weekly[group] / exp_summary.loc[group, "assigned_users"]
weekly["lift_pct"] = 100 * (weekly["free_delivery"] / weekly["control"] - 1)
weekly.to_csv(OUT / "experiment_weekly.csv")
