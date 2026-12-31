"""Metric definitions shared across exports and the dashboard."""
from __future__ import annotations
import os
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from dotenv import load_dotenv
load_dotenv()

def load_tables(database_url=None):
    engine = create_engine(database_url or os.getenv("DATABASE_URL", "sqlite:///data/ecommerce_analytics.db"))
    with engine.connect() as c:
        customers, orders, items = [pd.read_sql(f"SELECT * FROM {name}", c) for name in ("customers","orders","order_items")]
    engine.dispose()
    customers["signup_date"] = pd.to_datetime(customers["signup_date"])
    orders["order_date"] = pd.to_datetime(orders["order_date"])
    return customers,orders,items

def compute_rfm(customers, orders, as_of=None):
    as_of = pd.Timestamp(as_of or orders.order_date.max())
    done = orders[(orders.status == "completed") & (orders.order_date <= as_of)]
    x = done.groupby("customer_id",as_index=False).agg(last_order=("order_date","max"), frequency=("order_id","nunique"), monetary=("order_amount","sum"))
    x = x.sort_values("customer_id")
    x["recency_days"] = (as_of-x.last_order).dt.days
    for col, direction in [("recency_days",False),("frequency",True),("monetary",True)]:
        score = x[col].rank(method="min",ascending=direction,pct=True)
        x[{"recency_days":"r_score","frequency":"f_score","monetary":"m_score"}[col]] = np.ceil(score*5).clip(1,5).astype(int)
    r,f,m=x.r_score,x.f_score,x.m_score
    x["segment"]=np.select([(r>=4)&(f>=4)&(m>=4),(r>=3)&(f>=3),(r>=4)&(f<=2),(r<=2)&(f>=3),(r<=2)&(f<=2)],["Champions","Loyal Customers","Recent / Promising","At-Risk High Value","Hibernating / Lost"],default="Needs Attention")
    return x.merge(customers,on="customer_id",how="left")

def compute_cohort_retention(orders, as_of=None):
    """First completed purchase cohort; include observed zeros, exclude future/partial months."""
    end = pd.Timestamp(as_of or orders.order_date.max())
    last_complete = end.to_period("M") if end.is_month_end else end.to_period("M")-1
    done=orders[(orders.status=="completed") & (orders.order_date<=last_complete.end_time)].copy()
    done["month"]=done.order_date.dt.to_period("M")
    first=done.groupby("customer_id").month.min().rename("cohort")
    active=done.join(first,on="customer_id").drop_duplicates(["customer_id","month"])
    sizes=first.value_counts().sort_index()
    counts=active.groupby(["cohort","month"]).customer_id.nunique()
    rows=[]
    for c,n in sizes.items():
        for age in range(last_complete.ordinal-c.ordinal+1):
            count=int(counts.get((c,c+age),0))
            rows.append((str(c),int(n),age,count,round(100*count/n,2)))
    return pd.DataFrame(rows,columns=["cohort_month","cohort_size","months_since_first","active_customers","retention_pct"])

def compute_monthly_kpis(orders):
    x=orders.copy()
    x["month"]=x.order_date.dt.to_period("M").astype(str)
    x["completed"]=x.status.eq("completed")
    x["net_sales"]=x.order_amount.where(x.completed,0)
    x["customer_completed"]=x.customer_id.where(x.completed)
    monthly=x.groupby("month",as_index=False).agg(attempted_orders=("order_id","nunique"),total_orders=("completed","sum"),active_customers=("customer_completed","nunique"),net_sales=("net_sales","sum")).sort_values("month")
    monthly["aov"]=monthly.net_sales/monthly.total_orders.replace(0,np.nan)
    monthly["arpu"]=monthly.net_sales/monthly.active_customers.replace(0,np.nan)
    monthly["completion_pct"]=100*monthly.total_orders/monthly.attempted_orders
    monthly["mom_growth_pct"]=100*monthly.net_sales.pct_change(fill_method=None)
    # Keep legacy export field, explicitly defined as net completed-order sales.
    monthly["gross_revenue"]=monthly.net_sales
    monthly["complete_month"]=monthly.month.ne(str(x.order_date.max().to_period("M"))) | x.order_date.max().is_month_end
    return monthly.round(2)

def portfolio_summary(customers,orders,reference_date=None,margin=.30,window=90):
    end=pd.Timestamp(reference_date or orders.order_date.max())
    all_orders=orders[orders.order_date<=end]
    done=all_orders[all_orders.status.eq("completed")]
    counts=done.groupby("customer_id").order_id.nunique()
    last=done.groupby("customer_id").order_date.max()
    eligible=len(counts); rev=float(done.order_amount.sum()); n=int(done.order_id.nunique())
    recent=done[done.order_date>end-pd.Timedelta(days=365)]
    # Observed trailing 12-month contribution per lifetime buyer; not predictive CLV.
    return dict(as_of=str(end.date()),registered_customers=int((customers.signup_date<=end).sum()),
        ever_buyers=int(eligible),completed_orders=n,attempted_orders=int(len(all_orders)),
        net_sales=round(rev,2),aov=round(rev/n,2) if n else None,
        repeat_purchase_rate=round(float((counts>=2).mean()),4) if eligible else None,
        inactive_90d_rate=round(float(((end-last).dt.days>=window).mean()),4) if eligible else None,
        observed_revenue_per_buyer=round(rev/eligible,2) if eligible else None,
        contribution_proxy_12m=round(float(recent.order_amount.sum())*margin/eligible,2) if eligible else None,
        assumed_contribution_margin=margin)
