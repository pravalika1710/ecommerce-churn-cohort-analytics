"""Validate four relational CSVs, quarantine every rejected row, and reconcile totals."""
from __future__ import annotations
import argparse,json,os
from pathlib import Path
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from dotenv import load_dotenv
load_dotenv()

REQUIRED_COLUMNS={
 "products":["product_id","category","unit_price"],
 "customers":["customer_id","signup_date","region","acquisition_channel","tier"],
 "orders":["order_id","customer_id","order_date","order_amount","discount_amount","status","payment_method"],
 "order_items":["order_item_id","order_id","product_id","quantity","line_total"]}
PK={"products":"product_id","customers":"customer_id","orders":"order_id","order_items":"order_item_id"}
VALID_STATUSES={"completed","returned","cancelled"}

def run_etl(raw_dir="data/raw",database_url=None,reports_dir=None):
    db=database_url or os.getenv("DATABASE_URL","sqlite:///data/ecommerce_analytics.db")
    if db.startswith("sqlite:///"):
        Path(db.removeprefix("sqlite:///")).parent.mkdir(parents=True,exist_ok=True)
    data={k:pd.read_csv(Path(raw_dir)/f"{k}.csv",dtype=str) for k in REQUIRED_COLUMNS}
    counts={k:len(v) for k,v in data.items()}
    quarantine=[]
    def reject(name,mask,reason):
        df=data[name]
        mask=pd.Series(mask,index=df.index).fillna(True).astype(bool)
        for row in df.loc[mask].to_dict("records"):
            quarantine.append(dict(source_table=name,reason=reason,raw_payload=json.dumps(row,default=str)))
        data[name]=df.loc[~mask].copy()
    for name,cols in REQUIRED_COLUMNS.items():
        missing=set(cols)-set(data[name].columns)
        if missing: raise ValueError(f"{name}: missing columns {sorted(missing)}")
        data[name]=data[name][cols].copy()
        for col in cols: data[name][col]=data[name][col].str.strip().replace("",np.nan)
        reject(name,data[name][cols].isna().any(axis=1),"null_required_field")
        reject(name,data[name][PK[name]].duplicated(),"duplicate_primary_key")
    for name,cols in {"products":["unit_price"],"orders":["order_amount","discount_amount"],"order_items":["quantity","line_total"]}.items():
        for col in cols: data[name][col]=pd.to_numeric(data[name][col],errors="coerce")
        reject(name,~np.isfinite(data[name][cols]).all(axis=1),"invalid_numeric")
    for name,col in [("customers","signup_date"),("orders","order_date")]:
        data[name][col]=pd.to_datetime(data[name][col],errors="coerce",format="mixed")
        reject(name,data[name][col].isna(),"invalid_date")
    reject("products",data["products"].unit_price<=0,"invalid_price")
    reject("orders",(data["orders"].order_amount<=0)|(data["orders"].discount_amount<0),"invalid_amount")
    reject("orders",~data["orders"].status.isin(VALID_STATUSES),"invalid_status")
    reject("orders",~data["orders"].customer_id.isin(data["customers"].customer_id),"orphan_customer_fk")
    signup=data["customers"].set_index("customer_id").signup_date
    reject("orders",data["orders"].order_date<data["orders"].customer_id.map(signup),"order_before_signup")
    reject("order_items",~data["order_items"].order_id.isin(data["orders"].order_id)|~data["order_items"].product_id.isin(data["products"].product_id),"orphan_item_fk")
    reject("order_items",(data["order_items"].quantity<=0)|(data["order_items"].quantity%1!=0)|(data["order_items"].line_total<=0),"invalid_line")
    # Check detail reconciliation; reject orders lacking complete, valid lines.
    item_sums=data["order_items"].groupby("order_id").line_total.sum()
    totals=data["orders"].order_id.map(item_sums)
    reject("orders",totals.isna()|((data["orders"].order_amount-totals).abs()>.011),"item_total_mismatch")
    reject("order_items",~data["order_items"].order_id.isin(data["orders"].order_id),"parent_order_quarantined")
    data["order_items"]["quantity"]=data["order_items"].quantity.astype(int)
    for name,col in [("customers","signup_date"),("orders","order_date")]:
        data[name][col]=data[name][col].dt.strftime("%Y-%m-%d")
    q=pd.DataFrame(quarantine,columns=["source_table","reason","raw_payload"])
    engine=create_engine(db)
    with engine.begin() as conn:
        # Isolated demo database only; replaces its tables, not a production migration.
        for name,frame in data.items(): frame.to_sql(name,conn,if_exists="replace",index=False)
        q.to_sql("quarantined_records",conn,if_exists="replace",index=False)
    engine.dispose()
    summary={"tables":{k:{"raw":counts[k],"clean":len(data[k]),"rejected":counts[k]-len(data[k])} for k in data},
          "orders_raw":counts["orders"],"orders_loaded":len(data["orders"]),"quarantined_count":len(q),
          "products_loaded":len(data["products"]),"customers_loaded":len(data["customers"]),"order_items_loaded":len(data["order_items"])}
    assert sum(v["rejected"] for v in summary["tables"].values())==len(q)
    if reports_dir is not None:
        out=Path(reports_dir);out.mkdir(parents=True,exist_ok=True)
        (out/"etl_summary.json").write_text(json.dumps(summary,indent=2))
        q.groupby(["source_table","reason"],as_index=False).size().rename(columns={"size":"count"}).to_csv(out/"quarantine_summary.csv",index=False)
    return summary

def main():
    p=argparse.ArgumentParser();p.add_argument("--raw",default="data/raw");p.add_argument("--db");p.add_argument("--reports",default="reports")
    a=p.parse_args();print(json.dumps(run_etl(a.raw,a.db,a.reports),indent=2))
if __name__=="__main__": main()
