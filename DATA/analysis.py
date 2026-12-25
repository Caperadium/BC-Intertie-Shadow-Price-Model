import pandas as pd
import numpy as np
import data_fetch as fetch
import statsmodels.formula.api as smf
import data_fetch as fetch


def probit():

    combined = fetch.combined_data()

    combined["export_import"] = (combined["ab_flow"] > 0 ).astype(int) # makes a new column that contains a 1 if BC is exporting and a 0 if BC is importing
    combined = combined[combined["pool_price"] != 0]
    combined["ln_price"] = np.log(combined["pool_price"])
    

    res = smf.probit("export_import ~ pool_price + water_anomaly", data=combined).fit()
    b = res.params
    lam = lambda w: -(b["Intercept"] + b["water_anomaly"] * w) / b["pool_price"]
    #print(res.get_margeff().summary())
    #print(res.summary())
    #print(lam)
    

probit()






