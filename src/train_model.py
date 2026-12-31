"""Temporal churn forecasting: train, validation, latest fully observed test, current scoring."""
from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score,roc_auc_score,f1_score,precision_score,recall_score,brier_score_loss,confusion_matrix,precision_recall_curve,roc_curve)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder,StandardScaler
from sklearn.impute import SimpleImputer
from .analytics import load_tables,compute_rfm,compute_cohort_retention,compute_monthly_kpis,portfolio_summary

CAT=["region","acquisition_channel","tier"]
SEED=42

def snapshot(customers,orders,cutoff,horizon=90,label=True):
    """Only events on/before cutoff become features; future purchase defines label."""
    cutoff=pd.Timestamp(cutoff)
    hist=orders[orders.order_date<=cutoff]
    done=hist[hist.status.eq("completed")]
    agg=done.groupby("customer_id",as_index=False).agg(hist_orders=("order_id","nunique"),
      hist_revenue=("order_amount","sum"),avg_order_value=("order_amount","mean"),
      avg_discount=("discount_amount","mean"),first_order=("order_date","min"),last_order=("order_date","max"))
    attempts=hist.groupby("customer_id").agg(total_attempts=("order_id","nunique"),
        unsuccessful=("status",lambda x:(x!="completed").sum())).reset_index()
    recent=done[done.order_date>cutoff-pd.Timedelta(days=90)].groupby("customer_id").agg(orders_last90=("order_id","nunique"),sales_last90=("order_amount","sum")).reset_index()
    prior=done[(done.order_date<=cutoff-pd.Timedelta(days=90))&(done.order_date>cutoff-pd.Timedelta(days=180))].groupby("customer_id").order_id.nunique().rename("orders_prev90")
    f=agg.merge(attempts,on="customer_id").merge(customers,on="customer_id").merge(recent,on="customer_id",how="left").join(prior,on="customer_id")
    f[["orders_last90","sales_last90","orders_prev90"]]=f[["orders_last90","sales_last90","orders_prev90"]].fillna(0)
    f["recency_days"]=(cutoff-f.last_order).dt.days
    f["tenure_days"]=(cutoff-f.first_order).dt.days.clip(lower=1)
    f["frequency_per90"]=f.hist_orders/(f.tenure_days/90).clip(lower=1)
    f["discount_ratio"]=f.avg_discount/(f.avg_order_value+f.avg_discount).clip(lower=.01)
    f["unsuccessful_rate"]=f.unsuccessful/f.total_attempts
    f["order_change90"]=f.orders_last90-f.orders_prev90
    if label:
        future=orders[(orders.order_date>cutoff)&(orders.order_date<=cutoff+pd.Timedelta(days=horizon))&orders.status.eq("completed")]
        f["churn"]=(~f.customer_id.isin(future.customer_id)).astype(int)
    f["cutoff"]=cutoff
    return f.drop(columns=["first_order","last_order","signup_date"])

def feature_cols(frame):
    return [c for c in frame.columns if c not in ["customer_id","cutoff","churn"]]

def build_feature_matrix(customers,orders,cutoff_days=90):
    f=snapshot(customers,orders,orders.order_date.max()-pd.Timedelta(days=cutoff_days),cutoff_days)
    return f[feature_cols(f)],f.churn

def make_models(cols):
    num=[c for c in cols if c not in CAT]
    lr_pre=ColumnTransformer([("num",Pipeline([("impute",SimpleImputer(strategy="median")),("scale",StandardScaler())]),num),("cat",OneHotEncoder(handle_unknown="ignore"),CAT)])
    gb_pre=ColumnTransformer([("num",SimpleImputer(strategy="median"),num),("cat",OneHotEncoder(handle_unknown="ignore",sparse_output=False),CAT)])
    return {"logistic_regression":Pipeline([("pre",lr_pre),("clf",LogisticRegression(max_iter=1000,random_state=SEED))]),
        "hist_gradient_boosting":Pipeline([("pre",gb_pre),("clf",HistGradientBoostingClassifier(max_iter=120,max_depth=4,learning_rate=.06,random_state=SEED))])}

def scores(y,p,t):
    pred=(p>=t).astype(int)
    n=max(1,int(np.ceil(.10*len(y))));idx=np.argsort(-p,kind="stable")[:n];base=float(np.mean(y))
    top=float(np.asarray(y)[idx].mean())
    return {"roc_auc":round(float(roc_auc_score(y,p)),4),"pr_auc":round(float(average_precision_score(y,p)),4),
     "f1":round(float(f1_score(y,pred,zero_division=0)),4),"precision":round(float(precision_score(y,pred,zero_division=0)),4),
     "recall":round(float(recall_score(y,pred,zero_division=0)),4),"brier_score":round(float(brier_score_loss(y,p)),4),
     "precision_at_top10pct":round(top,4),"lift_at_top10pct":round(top/base,4) if base else None,
     "confusion_matrix":confusion_matrix(y,pred,labels=[0,1]).tolist()}

def train_and_evaluate(database_url=None,reports_dir="reports",cutoff_days=90):
    customers,orders,_=load_tables(database_url)
    horizon=int(cutoff_days)
    if horizon<1: raise ValueError("horizon must be positive")
    # Use observed max date (one day before synthetic generator's declared final day).
    end=orders.order_date.max();test_cutoff=end-pd.Timedelta(days=horizon)
    val_cutoff=test_cutoff-pd.Timedelta(days=horizon)
    train_cutoffs=[val_cutoff-pd.Timedelta(days=horizon*n) for n in (3,2,1)]
    train=pd.concat([snapshot(customers,orders,c,horizon) for c in train_cutoffs],ignore_index=True)
    val=snapshot(customers,orders,val_cutoff,horizon)
    test=snapshot(customers,orders,test_cutoff,horizon)
    for name,frame in [("train",train),("validation",val),("test",test)]:
        if frame.churn.nunique()!=2: raise ValueError(f"Need both outcomes in {name}; use more history/orders.")
    cols=feature_cols(train);models=make_models(cols)
    results={};val_results={};thresholds={};curves=[]
    for name,model in models.items():
        model.fit(train[cols],train.churn)
        vp=model.predict_proba(val[cols])[:,1]
        thresholds[name]=float(max(np.linspace(.05,.95,91),key=lambda t:f1_score(val.churn,vp>=t,zero_division=0)))
        val_results[name]=scores(val.churn,vp,thresholds[name])
    best=max(val_results,key=lambda n:val_results[n]["pr_auc"])
    for name,model in models.items():
        p=model.predict_proba(test[cols])[:,1]
        results[name]=scores(test.churn,p,thresholds[name])
        fpr,tpr,_=roc_curve(test.churn,p);pr,rc,_=precision_recall_curve(test.churn,p)
        curves.extend([dict(model=name,curve="ROC",x=float(x),y=float(y)) for x,y in zip(fpr,tpr)])
        curves.extend([dict(model=name,curve="PR",x=float(x),y=float(y)) for x,y in zip(rc,pr)])
    # Recency baseline is a rank benchmark, not calibrated probability.
    baseline={"roc_auc":round(float(roc_auc_score(test.churn,test.recency_days)),4),
        "pr_auc":round(float(average_precision_score(test.churn,test.recency_days)),4)}
    locked=models[best]
    perm=permutation_importance(locked,test[cols],test.churn,n_repeats=3,random_state=SEED,scoring="average_precision",n_jobs=1)
    drivers=sorted([{"feature":c,"importance_pr_auc_drop":round(float(v),4)} for c,v in zip(cols,perm.importances_mean)],key=lambda x:x["importance_pr_auc_drop"],reverse=True)
    current=snapshot(customers,orders,end,horizon,label=False)
    current["churn_probability"]=locked.predict_proba(current[cols])[:,1]
    current["risk_band"]=pd.cut(current.churn_probability,[-.01,.35,.65,1.01],labels=["Low","Medium","High"])
    current=current.sort_values("churn_probability",ascending=False)
    current["priority_rank"]=np.arange(1,len(current)+1)
    out=Path(reports_dir);out.mkdir(parents=True,exist_ok=True)
    rfm=compute_rfm(customers,orders)
    current=current.merge(rfm[["customer_id","segment"]],on="customer_id",how="left")
    current["suggested_action"]=np.select([current.segment.eq("At-Risk High Value"),current.recency_days<=30,current.churn_probability>=.65],["Personalised win-back (test)","Onboarding / second purchase (test)","Low-cost reactivation (test)"],default="Monitor / no blanket discounts")
    current[["priority_rank","customer_id","region","acquisition_channel","tier","segment","recency_days","hist_orders","hist_revenue","churn_probability","risk_band","suggested_action"]].round(4).to_csv(out/"customer_risk.csv",index=False)
    current.groupby(["risk_band"],observed=True,as_index=False).agg(customers=("customer_id","size"),historical_sales=("hist_revenue","sum"),mean_score=("churn_probability","mean")).round(4).to_csv(out/"risk_summary.csv",index=False)
    rfm.groupby("segment",as_index=False).agg(customers=("customer_id","nunique"),avg_recency_days=("recency_days","mean"),avg_frequency=("frequency","mean"),total_revenue=("monetary","sum")).round(2).to_csv(out/"rfm_segments.csv",index=False)
    compute_cohort_retention(orders).to_csv(out/"cohort_retention.csv",index=False)
    compute_monthly_kpis(orders).to_csv(out/"monthly_kpis.csv",index=False)
    pd.DataFrame(curves).to_csv(out/"model_curves.csv",index=False)
    pd.DataFrame(drivers).to_csv(out/"feature_importance.csv",index=False)
    pd.DataFrame([{"cutoff":str(c.date()),"partition":"train","rows":int((train.cutoff==c).sum())} for c in train_cutoffs]+[{"cutoff":str(val_cutoff.date()),"partition":"validation","rows":len(val)},{"cutoff":str(test_cutoff.date()),"partition":"test","rows":len(test)}]).to_csv(out/"temporal_splits.csv",index=False)
    metrics={"data_type":"synthetic demo","observation_end":str(end.date()),"churn_window_days":horizon,"label":"no completed purchase in next horizon days, among prior completed buyers","train_snapshot_rows":len(train),"validation_customers":len(val),"customers_modeled":len(test),"test_cutoff":str(test_cutoff.date()),"churn_rate":round(float(test.churn.mean()),4),"current_scored_customers":len(current),"best_model":best,"selection_metric":"validation PR-AUC","thresholds":{k:round(v,2) for k,v in thresholds.items()},"validation":val_results,"models":results,"recency_baseline":baseline,"top_churn_drivers":drivers[:8],"portfolio":portfolio_summary(customers,orders)}
    (out/"metrics.json").write_text(json.dumps(metrics,indent=2))
    return metrics

def main():
    p=argparse.ArgumentParser();p.add_argument("--db");p.add_argument("--reports",default="reports");p.add_argument("--horizon",type=int,default=90)
    a=p.parse_args();print(json.dumps(train_and_evaluate(a.db,a.reports,a.horizon),indent=2))
if __name__=="__main__":main()
