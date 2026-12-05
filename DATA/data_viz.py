import plotly.express as px
import pandas as pd
import xlrd
from pathlib import Path
import sqlite3
import data_fetch as fetch
from binsreg import binsregselect, binsreg, binsqreg, binsglm, binstest, binspwc
import scipy
from plotnine import labs
import statsmodels
import numpy as np
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parent

DATA_DIR = PROJECT_ROOT / "interchange"


def interchange_viz():

    df = fetch.store_tieline()

    fig = px.line(df, x="datetime", y="AB Tielines", title="BC-AB Interchange Flow")

    fig.show()

    return df

def aeso_price_viz():

    df = fetch.read_aeso_prices()

   ## df = pd.read_sql_query("SELECT * FROM aeso_prices", conn)
    
    fig = px.line(df, x="datetime", y="pool_price", title="AESO Pool Price")

    fig.show()

    return


def bin_probit(x,y): # Uses binsreg library to plot the binned conditional mean of prices vs flows


    tieline = fetch.store_tieline()
    prices =  fetch.read_aeso_prices()
    load = fetch.read_load()

   ## prices = prices[prices["pool_price"] != 0] #Drop 0 prices as there were 2406 of them and they were filling up multiple bins and not allowing CI's
   ##prices = prices[prices["pool_price"] != 999.99] #Drop 999.99 prices as that's when AESO Caps prices


    combined = pd.merge(tieline, load, on="datetime", how="inner")
    combined = pd.merge(combined, prices, on="datetime", how="inner")

    combined = combined.rename(columns={
        "AB Tielines": "BC-AB tie-line flow (MW)",
        "load_forecast": "AB Forecast Load (MW)",
        "pool_price": "AESO pool price ($/MWh)",
        "load": "AB Actual Load (MW)"
            })

    #shift prices down by two hours so prices are closer to what Powerex actually sees before submitting asks
    #From binsreg docs recommended ci is 3,3
    ##plot = binsreg(x = x, y= y, ci=(3,3), data=combined)


    combined["load_bin"] = pd.qcut(combined["AB Forecast Load (MW)"], q=20)  # 20 equal-count bins
    g = combined.groupby("load_bin", observed=True)[["AESO pool price ($/MWh)", "BC-AB tie-line flow (MW)"]].mean()
    plt.scatter(g["AESO pool price ($/MWh)"], g["BC-AB tie-line flow (MW)"])
    plt.show()


bin_probit("AB Actual Load (MW)","BC-AB tie-line flow (MW)")
    
