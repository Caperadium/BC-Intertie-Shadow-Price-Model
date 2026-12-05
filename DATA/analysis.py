import pandas as pd
import numpy as np
import data_fetch as fetch
import statsmodels.formula.api as smf
import data_fetch as fetch


def probit():

    combined = fetch.combined_data()

    combined["export_import"] = (combined["AB Tielines"] > 0 ).astype(int)

    res = smf.probit("export_import ~ pool_price + water_anomaly", data=combined).fit()
    b = res.params
    lam = lambda w: -(b["Intercept"] + b["water_anomaly"] * w) / b["pool_price"]
    print(res.summary())
    

probit()






