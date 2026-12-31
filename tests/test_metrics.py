import pandas as pd
import pytest
from src.analytics import compute_cohort_retention,portfolio_summary,compute_rfm
from src.train_model import snapshot
from src.etl_pipeline import run_etl
from src.generate_data import generate_dataset

def toy():
    customers=pd.DataFrame({"customer_id":["a","b","c"],"signup_date":pd.to_datetime(["2024-01-01"]*3),"region":["N"]*3,"acquisition_channel":["Organic"]*3,"tier":["Standard"]*3})
    orders=pd.DataFrame({"customer_id":["a","b","a","a"],"order_id":["1","2","3","4"],"order_date":pd.to_datetime(["2024-01-01","2024-01-31","2024-03-10","2024-04-05"]),"status":["completed"]*4,"order_amount":[10.,20.,30.,40.],"discount_amount":[0.]*4})
    return customers,orders

def test_cohort_zero_vs_unobserved():
    c,o=toy();a=compute_cohort_retention(o,as_of="2024-04-05")
    jan=a[a.cohort_month=="2024-01"]
    assert jan.months_since_first.tolist()==[0,1,2]
    assert jan.retention_pct.tolist()==[100,0,50]

def test_no_future_features():
    c,o=toy()
    before=snapshot(c,o,"2024-01-31",90)
    altered=o.copy();altered.loc[altered.order_date>"2024-01-31","order_amount"]=999999.
    after=snapshot(c,altered,"2024-01-31",90)
    pd.testing.assert_frame_equal(before,after)
    assert dict(zip(before.customer_id,before.churn))=={"a":0,"b":1}
    assert dict(zip(before.customer_id,before.hist_revenue))=={"a":10.,"b":20.}

def test_kpis_grain_and_denominator():
    c,o=toy();p=portfolio_summary(c,o,reference_date="2024-04-05")
    assert p["registered_customers"]==3 and p["ever_buyers"]==2
    assert p["repeat_purchase_rate"]==.5 and p["aov"]==25.
    assert len(compute_rfm(c,o))==2

def test_etl_reconciliation(tmp_path):
    raw=tmp_path/"raw";generate_dataset(20,100,42,raw)
    items=pd.read_csv(raw/"order_items.csv")
    items.loc[0,"quantity"]=None
    items.to_csv(raw/"order_items.csv",index=False)
    result=run_etl(raw,f"sqlite:///{tmp_path/'test.db'}",tmp_path/"reports")
    assert result["orders_loaded"]==99
    assert result["quarantined_count"]==6
    assert sum(v["rejected"] for v in result["tables"].values())==6
