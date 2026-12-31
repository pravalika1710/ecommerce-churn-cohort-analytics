"""Retention intelligence dashboard. Reads reproducible, synthetic demo reports."""
from __future__ import annotations
import json,sys
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
REPORTS=ROOT/"reports"
st.set_page_config(page_title="Retention Intelligence",page_icon="📊",layout="wide")
st.markdown("""<style>.block-container{max-width:1440px;padding-top:2rem;padding-bottom:2.4rem}div[data-testid="stMetric"]{background:#14263a;border:1px solid #2b4256;padding:16px;border-radius:14px}div[data-testid="stMetric"] *{color:#f2f7fb!important}div[data-testid="stMetricLabel"]{color:#b5c5d5!important}</style>""",unsafe_allow_html=True)
required=["metrics.json","etl_summary.json","quarantine_summary.csv","monthly_kpis.csv","cohort_retention.csv","rfm_segments.csv","risk_summary.csv","customer_risk.csv","model_curves.csv","feature_importance.csv"]
if any(not (REPORTS/n).exists() for n in required):
    st.error("Reports are missing. Run python -m src.run_demo from the repository root, then reload.")
    st.stop()
@st.cache_data
def load():
    return json.loads((REPORTS/"metrics.json").read_text()),json.loads((REPORTS/"etl_summary.json").read_text()),{n[:-4]:pd.read_csv(REPORTS/n) for n in required if n.endswith(".csv")}
m,etl,d=load();p=m["portfolio"];risk=d["customer_risk"];best=m["best_model"];test=m["models"][best]
PALETTE=["#16b8a6","#7799ed","#f4ba69","#ee7e7e","#ac9be8","#517185"]
def figstyle(fig,height=330):
    return fig.update_layout(height=height,margin=dict(l=10,r=12,t=28,b=12),font=dict(family="Inter, Arial"),legend=dict(orientation="h",y=1.12),colorway=PALETTE,template="plotly_white")
def dollars(x):return f"${x:,.0f}"
st.title("Retention Intelligence")
st.caption(f"Synthetic e-commerce demo  ·  Observed through {p['as_of']}  ·  {m['churn_window_days']}-day prediction horizon")
view=st.sidebar.radio("Explore",["Executive overview","Cohort retention","Customer risk and actions","Model evaluation","Data quality"])
st.sidebar.divider();st.sidebar.caption("All numbers are generated from synthetic transactions. Scores support prioritisation, not guaranteed outcomes.")
if view=="Executive overview":
    cols=st.columns(4)
    for c,label,value in zip(cols,["Completed order sales","Completed orders","Repeat purchase rate","Average order value"],[dollars(p["net_sales"]),f"{p['completed_orders']:,}",f"{p['repeat_purchase_rate']:.1%}",f"${p['aov']:,.2f}"]):c.metric(label,value)
    cols=st.columns(3)
    for c,label,value in zip(cols,["Ever-purchasing customers","Inactive in trailing 90 days","Current scored customers"],[f"{p['ever_buyers']:,}",f"{p['inactive_90d_rate']:.1%}",f"{m['current_scored_customers']:,}"]):c.metric(label,value)
    l,r=st.columns([2,1]);mo=d["monthly_kpis"];mo=mo[mo.complete_month.astype(str).str.lower().eq("true")]
    with l:
        st.subheader("Monthly completed-order sales")
        st.plotly_chart(figstyle(px.area(mo,x="month",y="net_sales",labels={"month":"Month","net_sales":"Net sales ($)"})),use_container_width=True)
    with r:
        st.subheader("Customer mix by RFM segment")
        st.plotly_chart(figstyle(px.pie(d["rfm_segments"],names="segment",values="customers",hole=.62),330),use_container_width=True)
    st.subheader("Monthly commercial metrics")
    st.dataframe(mo[["month","total_orders","active_customers","net_sales","aov","completion_pct","mom_growth_pct"]],hide_index=True,use_container_width=True)
elif view=="Cohort retention":
    st.subheader("First-purchase cohort retention")
    st.caption("Each row is a first completed-purchase cohort. Unobserved or incomplete months remain blank, not zero.")
    cohort=d["cohort_retention"];pivot=cohort.pivot(index="cohort_month",columns="months_since_first",values="retention_pct")
    h=go.Figure(go.Heatmap(z=pivot.values,x=pivot.columns,y=pivot.index,colorscale=[[0,"#edf3f6"],[.35,"#a9ded4"],[1,"#086e70"]],zmin=0,zmax=100,hoverongaps=False,hovertemplate="Cohort %{y}<br>Month %{x}<br>Retention %{z:.1f}%<extra></extra>",colorbar=dict(title="%")))
    h.update_yaxes(autorange="reversed");h.update_xaxes(title="Months since first completed purchase",dtick=1)
    st.plotly_chart(figstyle(h,650),use_container_width=True)
    age=st.slider("Compare mature cohorts at month",1,int(cohort.months_since_first.max()),3)
    sub=cohort[cohort.months_since_first.eq(age)]
    st.plotly_chart(figstyle(px.bar(sub,x="cohort_month",y="retention_pct",labels={"retention_pct":"Retained (%)","cohort_month":"Cohort"})),use_container_width=True)
    st.download_button("Download cohort CSV",cohort.to_csv(index=False),"cohort_retention.csv","text/csv")
elif view=="Customer risk and actions":
    st.subheader("Prioritise retention outreach")
    region=st.multiselect("Region",sorted(risk.region.unique()),default=sorted(risk.region.unique()))
    bands=st.multiselect("Risk band",["Low","Medium","High"],default=["High","Medium"])
    filtered=risk[risk.region.isin(region)&risk.risk_band.isin(bands)].sort_values("priority_rank")
    maxn=max(1,len(filtered));n=st.slider("Campaign capacity (customers)",1,maxn,min(250,maxn)) if maxn>1 else 1
    selected=filtered.head(n);st.metric("Selected customers",f"{len(selected):,}")
    st.caption("Priority is model risk rank. Historical sales are contextual, not revenue guaranteed to be saved.")
    st.dataframe(selected[["customer_id","region","segment","risk_band","churn_probability","hist_revenue","recency_days","suggested_action"]],hide_index=True,use_container_width=True,column_config={"churn_probability":st.column_config.ProgressColumn("Churn score",min_value=0,max_value=1,format="%.2f")})
    st.download_button("Download ranked audience",selected.to_csv(index=False),"campaign_audience.csv","text/csv")
    st.subheader("Campaign economics simulator")
    st.caption("Hypothetical incremental retention uplift vs control; not a predicted treatment effect.")
    c1,c2,c3=st.columns(3)
    uplift=c1.slider("Absolute incremental conversion (pp)",0,30,5)/100
    value=c2.number_input("Contribution per incremental order ($)",0.,500.,30.)
    cost=c3.number_input("Campaign cost per contact ($)",0.,50.,1.)
    incremental=len(selected)*uplift;net=incremental*value-len(selected)*cost
    a,b,c=st.columns(3);a.metric("Incremental orders (scenario)",f"{incremental:.1f}");b.metric("Net contribution (scenario)",dollars(net));c.metric("Break-even uplift",f"{cost/value:.1%}" if value else "N/A")
elif view=="Model evaluation":
    st.subheader("Temporal holdout results")
    st.caption(f"Validation PR-AUC selected {best.replace('_',' ')}. Final test cutoff: {m['test_cutoff']}; no test-set threshold tuning.")
    a,b,c,dcol=st.columns(4)
    for col,lab,val in zip((a,b,c,dcol),("ROC-AUC","PR-AUC","Top-10% lift","Brier score"),(test["roc_auc"],test["pr_auc"],test["lift_at_top10pct"],test["brier_score"])):
        col.metric(lab,f"{val:.3f}")
    st.dataframe(pd.DataFrame(m["models"]).T[["roc_auc","pr_auc","f1","precision","recall","brier_score","lift_at_top10pct"]],use_container_width=True)
    st.caption(f"Recency-only ranking baseline: ROC-AUC {m['recency_baseline']['roc_auc']:.3f}; PR-AUC {m['recency_baseline']['pr_auc']:.3f}. Test prevalence: {m['churn_rate']:.1%}.")
    x,y=st.columns(2)
    curves=d["model_curves"]
    with x:
        st.plotly_chart(figstyle(px.line(curves[curves.curve.eq("ROC")],x="x",y="y",color="model",labels={"x":"False-positive rate","y":"True-positive rate"})),use_container_width=True)
    with y:
        st.plotly_chart(figstyle(px.line(curves[curves.curve.eq("PR")],x="x",y="y",color="model",labels={"x":"Recall","y":"Precision"})),use_container_width=True)
    st.subheader("Feature importance (predictive, not causal)")
    imp=d["feature_importance"].head(8).sort_values("importance_pr_auc_drop")
    st.plotly_chart(figstyle(px.bar(imp,x="importance_pr_auc_drop",y="feature",orientation="h",labels={"importance_pr_auc_drop":"PR-AUC drop","feature":""})),use_container_width=True)
else:
    st.subheader("ETL reconciliation")
    a,b,c=st.columns(3);a.metric("Raw orders",f"{etl['orders_raw']:,}");b.metric("Clean orders",f"{etl['orders_loaded']:,}");c.metric("Rejected records",f"{etl['quarantined_count']:,}")
    st.dataframe(pd.DataFrame(etl["tables"]).T,use_container_width=True)
    st.subheader("Quarantine reasons");st.dataframe(d["quarantine_summary"],hide_index=True,use_container_width=True)
    st.caption("No raw rejected payloads are committed to the repository. Only reason counts are exposed.")
