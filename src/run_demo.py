"""One command reproduces the project's end-to-end synthetic outputs."""
import argparse,json
from pathlib import Path
from .generate_data import generate_dataset
from .etl_pipeline import run_etl
from .train_model import train_and_evaluate

def main():
    p=argparse.ArgumentParser();p.add_argument("--customers",type=int,default=4000);p.add_argument("--orders",type=int,default=25000);p.add_argument("--seed",type=int,default=42);p.add_argument("--output",default="reports");p.add_argument("--data",default="data")
    a=p.parse_args()
    data=Path(a.data);db=f"sqlite:///{(data/'ecommerce_analytics.db').resolve()}"
    print("Generating synthetic data...",flush=True)
    gen=generate_dataset(a.customers,a.orders,a.seed,data/"raw")
    print("Validating and loading...",flush=True)
    etl=run_etl(data/"raw",db,a.output)
    print("Training temporal models and writing exports...",flush=True)
    metrics=train_and_evaluate(db,a.output)
    print(json.dumps({"generated":gen,"etl":etl,"metrics":metrics},indent=2))
if __name__=="__main__":main()
