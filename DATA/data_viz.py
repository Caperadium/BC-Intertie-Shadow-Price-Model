import plotly.express as px
import pandas as pd
import xlrd
from pathlib import Path
import sqlite3
import data_fetch as fetch
from binsreg import binsregselect, binsreg, binsqreg, binsglm, binstest, binspwc
import scipy
import statsmodels
import numpy as np
import matplotlib.pyplot as plt
from plotnine import labs, scale_x_continuous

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

    
##prices = prices[prices["pool_price"] != 999.99] #Drop 999.99 prices as that's when AESO Caps prices
    combined = combined[combined["pool_price_lag"] != 0]

    combined = combined.rename(columns={
        "ab_flow": "BC-AB tie-line flow (MW)",
        "load_forecast": "AB Forecast Load (MW)",
        "pool_price_lag": "AESO pool price ($/MWh)",
        "load": "AB Actual Load (MW)",
        "ln_price_lag": "2 hour lagged log AESO pool price",

            })
    
    x = switch_func(x)
    y = switch_func(y)

    combined["export_import"] = (combined["BC-AB tie-line flow (MW)"] > 0 ).astype(int) #creates a new column of 1 if BC exported, 0 if in imported
    
    combined["after_2023"] = (combined["datetime"].dt.year >= 2023).astype(int) #1 if 2023 onward, 0 if before
    combined["after_2023"] = (combined["datetime"].dt.year >= 2023).astype(int)
    low_data = combined[combined["storage"]=="low"]
    normal_data = combined[combined["storage"]=="normal"]
    high_data = combined[combined["storage"]=="high"]

#From binsreg docs recommended ci is 3,3
    ##plot = binsreg(x = "ln_price_lag", y= "export_import", ci=(3,3), data=low_data)
    combined = combined.dropna(subset=["storage"]) #hours with no water data have no storage group
    combined["storage_num"] = combined["storage"].map({"low": 1, "normal": 2, "high": 3}).astype(int) #binsreg needs numbers for by

    #plot = binsreg(x="ln_price_lag", y="export_import", by="after_2023", ci=(3,3), legendTitle="Low storage: 0 = before 2023, 1 = 2023 onward", data=low_data)
    combined["day"] = combined["datetime"].dt.date.astype("category").cat.codes #number for each day so hours in the same day are grouped
    #low and normal storage hours, split into two groups of years
    low_normal = combined[combined["storage"] != "high"]
    early_data = low_normal[low_normal["datetime"].dt.year.isin([2018, 2019, 2020, 2022])].rename(columns={"export_import": "exports 2018-2020 + 2022"}) #renamed so the plot label shows the years
    late_data = low_normal[low_normal["datetime"].dt.year.isin([2023, 2024, 2025])].rename(columns={"export_import": "2023-2025 Export Share"})


    early_plot = binsreg(x="2 hour lagged log AESO pool price", y="exports 2018-2020 + 2022", by="storage_num", cb=(3,3), plotxrange=(2.5, 6.5), legendTitle="Storage (1=low, 2=normal)", data=early_data, cluster="day", nsims=2000, simsgrid=50, simsseed=1)
    late_plot = binsreg(x="2 hour lagged log AESO pool price", y="2023-2025 Export Share", by="storage_num", cb=(3,3), plotxrange=(2.5, 6.5), legendTitle="Storage (1=low, 2=normal)", data=late_data, cluster="day", nsims=2000, simsgrid=50, simsseed=1)

    #x axis is log price, this labels it in dollars so it is easier to read
    dollar_axis = scale_x_continuous(breaks=[np.log(20), np.log(50), np.log(100), np.log(200), np.log(500)], labels=["$20", "$50", "$100", "$200", "$500"])

    #binsreg has no title option, so titles are added here and the plots are saved for the report
    (early_plot.bins_plot + labs(title="BC exports to Alberta, 2018-2020 and 2022", subtitle="Shaded area is the 95% confidence band",
        x="AESO pool price 2 hours earlier ($/MWh, log scale)", y="Export share") + dollar_axis).save(PROJECT_ROOT / "exports_2018_2022.png", width=8, height=5, dpi=300)
    (late_plot.bins_plot + labs(title="BC exports to Alberta, 2023-2025", subtitle="Shaded area is the 95% confidence band",
        x="AESO pool price 2 hours earlier ($/MWh, log scale)", y="Export share") + dollar_axis).save(PROJECT_ROOT / "exports_2023_2025.png", width=8, height=5, dpi=300)


bin_probit(3,5)
    
