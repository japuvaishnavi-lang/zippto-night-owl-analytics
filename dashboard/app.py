from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
st.set_page_config(page_title="Zippto Night Owl Analytics", page_icon="🌙", layout="wide")
st.title("🌙 Zippto Night Owl — Delivery Analytics")
st.caption("India AI Open · Round 2 · Actual uploaded dataset · IST reporting")
df = pd.read_csv(DATA / "delivered_orders_since_launch.csv", parse_dates=["created_ist", "order_date"])
df["hour_band"] = pd.cut(
    df["hour"], bins=[-1, 3, 7, 15, 23],
    labels=["00:00–03:59", "04:00–07:59", "08:00–15:59", "16:00–23:59"]
).astype(str)
df["week"] = df["created_ist"].dt.to_period("W-SUN").apply(lambda p: p.start_time.strftime("%Y-%m-%d"))

with st.sidebar:
    st.header("Dashboard filters")
    cities = ["All cities"] + sorted(df["city_clean"].dropna().unique().tolist())
    city = st.selectbox("City", cities)
    periods = ["All", "Night", "Day"]
    period = st.selectbox("Night / day", periods)
    hour_bands = ["All hour bands"] + sorted(df["hour_band"].unique().tolist())
    hour_band = st.selectbox("Hour band (IST)", hour_bands)
    weeks = ["All weeks"] + sorted(df["week"].unique().tolist())
    week = st.selectbox("Week", weeks)
    groups = ["All groups"] + sorted(df["experiment_group"].dropna().unique().tolist())
    group = st.selectbox("Experiment group", groups)

f = df.copy()
if city != "All cities":
    f = f[f["city_clean"] == city]
if period == "Night":
    f = f[f["is_night"] == True]
elif period == "Day":
    f = f[f["is_night"] == False]
if hour_band != "All hour bands":
    f = f[f["hour_band"] == hour_band]
if week != "All weeks":
    f = f[f["week"] == week]
if group != "All groups":
    f = f[f["experiment_group"] == group]

active_customers = f.groupby("customer_id").size()
repeat_rate = (active_customers.ge(2).mean() * 100) if len(active_customers) else 0
on_time = (f["delivered_minutes"] <= f["promised_minutes"]).mean() * 100 if len(f) else 0
c1,c2,c3 = st.columns(3)
c1.metric("Delivered orders", f"{len(f):,}")
c2.metric("GMV", f"₹{f['gmv'].sum():,.0f}")
c3.metric("Average order value", f"₹{f['gmv'].mean():,.2f}" if len(f) else "—")
c4,c5,c6 = st.columns(3)
c4.metric("Contribution margin / order", f"₹{f['contribution_margin'].mean():,.2f}" if len(f) else "—")
c5.metric("Repeat rate", f"{repeat_rate:.2f}%")
c6.metric("On-time delivery", f"{on_time:.2f}%")

left,right=st.columns(2)
with left:
    st.subheader("Orders by hour")
    hourly=f.groupby("hour",as_index=False).size().rename(columns={"size":"orders"})
    st.plotly_chart(px.bar(hourly,x="hour",y="orders",labels={"hour":"Hour (IST)","orders":"Orders"}),use_container_width=True)
with right:
    st.subheader("Contribution margin by city")
    cm=f.groupby("city_clean",as_index=False).agg(margin=("contribution_margin","mean"),orders=("order_id","count"))
    st.plotly_chart(px.bar(cm,x="city_clean",y="margin",labels={"city_clean":"City","margin":"Margin/order (₹)"}),use_container_width=True)

left,right=st.columns(2)
with left:
    st.subheader("Weekly orders: night vs day")
    trend=f.groupby(["week","is_night"],as_index=False).size().rename(columns={"size":"orders"})
    trend["period"]=trend["is_night"].map({True:"Night",False:"Day"})
    st.plotly_chart(px.line(trend,x="week",y="orders",color="period",markers=True),use_container_width=True)
with right:
    st.subheader("Experiment group performance")
    exp=f[f["is_night"]].groupby("experiment_group",as_index=False).agg(
        night_orders=("order_id","count"),aov=("gmv","mean"),
        margin_per_order=("contribution_margin","mean"))
    st.dataframe(exp,hide_index=True,use_container_width=True)

st.subheader("Order-level drill-down")
cols=["order_id","created_ist","city_clean","customer_id","gmv","discount","refund_gmv",
      "delivery_fee","contribution_margin","experiment_group"]
st.dataframe(f[cols].sort_values("created_ist",ascending=False),hide_index=True,use_container_width=True)
st.info("Contribution margin includes 22% goods margin, discount, linked refund adjustment, delivery fee, rider cost, packaging and allocated night store cost.")
