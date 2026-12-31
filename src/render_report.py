"""Render an offline portfolio report from the generated results."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

def main():
    rep=Path("reports");doc=Path("docs");assets=doc/"assets";assets.mkdir(parents=True,exist_ok=True)
    m=json.loads((rep/"metrics.json").read_text());p=m["portfolio"];e=json.loads((rep/"etl_summary.json").read_text())
    monthly=pd.read_csv(rep/"monthly_kpis.csv");monthly=monthly[monthly.complete_month]
    c=pd.read_csv(rep/"cohort_retention.csv").pivot(index="cohort_month",columns="months_since_first",values="retention_pct")
    risk=pd.read_csv(rep/"rfm_segments.csv").sort_values("customers")
    curves=pd.read_csv(rep/"model_curves.csv")
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,"axes.spines.right":False,"axes.labelcolor":"#355069","xtick.color":"#355069","ytick.color":"#355069","axes.titleweight":"bold","axes.titlecolor":"#142D42"})
    fig,ax=plt.subplots(2,2,figsize=(13.2,9),gridspec_kw={"height_ratios":[1,1.25]})
    fig.patch.set_facecolor("#F5F8FB")
    fig.suptitle("Retention intelligence | Synthetic e-commerce",x=.07,ha="left",y=.99,fontsize=20,fontweight="bold",color="#132B40")
    fig.text(.07,.929,f"{p['completed_orders']:,} completed orders    •    ${p['net_sales']:,.0f} net sales    •    {p['repeat_purchase_rate']:.1%} repeat buyers",fontsize=12,color="#355069")
    a=ax[0,0];x=np.arange(len(monthly));a.fill_between(x,monthly.net_sales,alpha=.16,color="#0C9C8C");a.plot(x,monthly.net_sales,color="#0C8F85",lw=2.5);a.set_title("Completed-order sales by month",loc="left");idx=np.arange(0,len(x),5);a.set_xticks(idx,monthly.month.iloc[idx],rotation=25,ha="right");a.set_ylabel("Net sales ($)");a.grid(axis="y",alpha=.18)
    a=ax[0,1];a.barh(risk.segment,risk.customers,color="#5687BD");a.set_title("RFM customer segments",loc="left");a.set_xlabel("Customers");a.grid(axis="x",alpha=.18)
    a=ax[1,0];cm=LinearSegmentedColormap.from_list("teal",["#EFF5F6","#7AC8BF","#08676B"]);cm.set_bad("#E8ECF1");mat=c.iloc[:,:13];im=a.imshow(mat,aspect="auto",vmin=0,vmax=100,cmap=cm);a.set_title("Cohort retention, first 12 months",loc="left");a.set_xlabel("Months since first purchase");a.set_xticks(np.arange(13));sel=np.arange(0,len(mat),3);a.set_yticks(sel,mat.index[sel]);fig.colorbar(im,ax=a,shrink=.75,label="Retention (%)")
    a=ax[1,1]
    for name,group in curves[curves.curve.eq("PR")].groupby("model"):
        a.plot(group.x,group.y,lw=2,label=name.replace("_"," ").title())
    a.axhline(m["churn_rate"],ls="--",color="#8D9DAB",label="Test prevalence");a.set_title("Temporal holdout precision–recall",loc="left");a.set_xlabel("Recall");a.set_ylabel("Precision");a.set_xlim(0,1);a.set_ylim(0,1.03);a.legend(fontsize=8,loc="lower left");a.grid(alpha=.18)
    fig.text(.07,.025,"Seed 42 · Real calculated demo outputs · Incomplete months excluded · Synthetic data, not customer outcomes",fontsize=10,color="#586D7D")
    fig.subplots_adjust(left=.15,right=.95,top=.86,bottom=.10,wspace=.48,hspace=.42)
    fig.savefig(assets/"retention_overview.png",dpi=155,bbox_inches="tight",facecolor=fig.get_facecolor());plt.close(fig)
    selected=m["models"][m["best_model"]]
    rows="".join(f"<tr><td>{k.replace('_',' ').title()}</td><td>{v['roc_auc']:.4f}</td><td>{v['pr_auc']:.4f}</td><td>{v['f1']:.4f}</td><td>{v['brier_score']:.4f}</td></tr>" for k,v in m["models"].items())
    doc.joinpath("index.html").write_text(f"""<!doctype html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Retention Intelligence | Portfolio results</title><style>
:root{{--navy:#132d42;--ink:#193347;--muted:#5d7180;--teal:#0d827a;--line:#dce6eb;--bg:#f3f7fa}}*{{box-sizing:border-box}}body{{margin:0;font:16px/1.6 system-ui,sans-serif;color:var(--ink);background:var(--bg)}}header{{background:var(--navy);color:white;padding:48px max(22px,calc((100vw - 1140px)/2)) 38px}}h1{{font-size:clamp(30px,5vw,48px);line-height:1.1;margin:0 0 12px}}header p{{max-width:700px;color:#d3e6ec}}main{{max-width:1140px;margin:0 auto;padding:28px 20px 55px}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px}}.metric,.panel{{background:white;border:1px solid var(--line);border-radius:15px;padding:22px}}.metric b{{display:block;font-size:27px;color:var(--teal);letter-spacing:-.6px}}.metric span{{color:var(--muted)}}.panel{{margin:20px 0}}img{{display:block;width:100%;height:auto;border-radius:10px}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}th,td{{text-align:left;padding:10px;border-bottom:1px solid var(--line)}}th{{color:var(--teal)}}.scroll{{overflow:auto}}h2{{margin:0 0 10px}}a{{color:var(--teal)}}footer{{color:var(--muted);font-size:14px}}code{{background:#e8f1f3;padding:2px 5px;border-radius:4px}}</style></head><body><header><h1>E-commerce retention intelligence</h1><p>Portfolio evidence: customer behaviour, cohort retention, and time-aware churn prediction. A reproducible synthetic-data demonstration.</p></header><main><div class="metrics"><div class="metric"><span>Completed net sales</span><b>${p['net_sales']:,.0f}</b></div><div class="metric"><span>Completed orders</span><b>{p['completed_orders']:,}</b></div><div class="metric"><span>Repeat purchase rate</span><b>{p['repeat_purchase_rate']:.1%}</b></div><div class="metric"><span>Scored customers</span><b>{m['current_scored_customers']:,}</b></div></div><section class="panel"><h2>Portfolio overview</h2><img src="assets/retention_overview.png" alt="Four charts: monthly sales, RFM, cohort retention and holdout precision recall."></section><section class="panel"><h2>Model evaluation</h2><p>Validation PR-AUC selected {m['best_model'].replace('_',' ').title()} before evaluating the {m['customers_modeled']:,}-buyer holdout; test prevalence {m['churn_rate']:.1%}. Recency baseline PR-AUC {m['recency_baseline']['pr_auc']:.4f}.</p><div class="scroll"><table><thead><tr><th>Model</th><th>ROC-AUC</th><th>PR-AUC</th><th>F1</th><th>Brier</th></tr></thead><tbody>{rows}</tbody></table></div><p>Selected model top-decile lift: <strong>{selected['lift_at_top10pct']:.2f}×</strong>. This is predictive ranking lift on synthetic data, not measured incremental retention lift.</p></section><section class="panel"><h2>Data quality and actions</h2><p>{e['orders_raw']:,} raw orders → {e['orders_loaded']:,} clean orders; {e['quarantined_count']} rejected rows. Use ranked customers for proposed retention experiments. A randomised campaign holdout is needed to measure incremental impact.</p><p>Run <code>python -m src.run_demo</code> to reproduce exports. Run <code>streamlit run dashboard/app.py</code> to explore the full dashboard.</p></section><footer>Adapted from <a href="https://github.com/Koushik1708/ecommerce-churn-cohort-analytics">Koushik1708/ecommerce-churn-cohort-analytics</a> (MIT declared). Outputs are synthetic.</footer></main></body></html>""",encoding="utf-8")
    print("Wrote docs/index.html and docs/assets/retention_overview.png")
if __name__=="__main__":main()
