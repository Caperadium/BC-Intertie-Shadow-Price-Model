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

    df = fetch.read_interchange()

    fig = px.line(df, x="datetime", y="ab_flow", title="BC-AB Interchange Flow")

    fig.show()

    return df

def aeso_price_viz():

    df = fetch.read_aeso_prices()

   ## df = pd.read_sql_query("SELECT * FROM aeso_prices", conn)
    
    fig = px.line(df, x="datetime", y="pool_price", title="AESO Pool Price")

    fig.show()

    return

def switch_func(value): #helper function for bin_probit to easily assign data to axis without needing to type out the full thing each time

    value = value 
    switcher ={
        1: "BC-AB tie-line flow (MW)",
        2: "AB Forecast Load (MW)",
        3: "AESO pool price ($/MWh)",
        4: "AB Actual Load (MW)",
        5: "export_import",
        6: "water_anomaly",
        7: "ln_price"

    }
    result = switcher[value]
    return result

def bin_probit(x,y): # Uses binsreg library to plot the binned conditional mean of data you choose

    combined = fetch.combined_data()

    combined = combined[combined["pool_price"] != 0] #Drop 0 prices as there were 2406 of them and they were filling up multiple bins and not allowing CI's
   ##prices = prices[prices["pool_price"] != 999.99] #Drop 999.99 prices as that's when AESO Caps prices

    combined = combined.rename(columns={
        "ab_flow": "BC-AB tie-line flow (MW)",
        "load_forecast": "AB Forecast Load (MW)",
        "pool_price": "AESO pool price ($/MWh)",
        "load": "AB Actual Load (MW)"
            })
    
    x = switch_func(x)
    y = switch_func(y)

    combined["export_import"] = (combined["BC-AB tie-line flow (MW)"] > 0 ).astype(int) #creates a new column of 1 if BC exported, 0 if in imported
    combined["ln_price"] = np.log(combined["AESO pool price ($/MWh)"])

    #shift prices down by two hours so prices are closer to what Powerex actually sees before submitting asks
    #From binsreg docs recommended ci is 3,3
    plot = binsreg(x = x, y= y, ci=(3,3), data=combined)

    #print(combined[["water_anomaly","datetime"]].head(30))


bin_probit(7,5)
    
