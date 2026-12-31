import pandas as pd
import numpy as np
import data_fetch as fetch
import statsmodels.formula.api as smf
import matplotlib.pyplot as plt
import data_fetch as fetch


def probit():

    combined = fetch.combined_data()

    combined["export_import"] = (combined["ab_flow"] > 0 ).astype(int) # makes a new column that contains a 1 if BC is exporting and a 0 if BC is importing
    combined = combined[combined["pool_price_lag"] != 0]

    low_normal = combined[combined["storage"] != "high"] #only 240 high storage hours in 2023-2025, not enough to use
    late_data = low_normal[low_normal["datetime"].dt.year.isin([2023, 2024, 2025])]
    late_data["storage"] = late_data["storage"].cat.remove_unused_categories() #removes the empty "high" label so probit does not try to fit it

    days = late_data["datetime"].dt.date.astype("category").cat.codes #gives each day a number so hours in the same day are grouped together
    res = smf.probit("export_import ~ ln_price_lag + storage + C(datetime.dt.year)", data=late_data).fit(cov_type="cluster", cov_kwds={"groups": days})
    b = res.params

    low = np.exp(-b["Intercept"] / b["ln_price_lag"])
    normal = np.exp(-(b["Intercept"] + b["storage[T.normal]"]) / b["ln_price_lag"])

    #print(res.get_margeff().summary())
    print(res.summary())
    print("low:", low)
    print("normal:", normal)
    

def monthly_threshold(): #fits a separate probit for each month and plots the price where BC is 50% likely to export

    combined = fetch.combined_data()

    combined["export_import"] = (combined["ab_flow"] > 0 ).astype(int)
    combined = combined.dropna(subset=["ln_price_lag", "storage"])

    local_time = combined["datetime"].dt.tz_convert("America/Vancouver") #use BC time so months start and end at midnight in BC
    combined["month"] = local_time.dt.strftime("%Y-%m")
    combined["day"] = local_time.dt.date.astype("category").cat.codes

    results = []

    for month in sorted(combined["month"].unique()):

        month_data = combined[combined["month"] == month]

        export_share = month_data["export_import"].mean()
        storage = month_data["storage"].mode()[0] #most common storage level that month
        lowest_price = month_data["pool_price_lag"].min()
        highest_price = month_data["pool_price_lag"].max()

        #probit needs both export and import hours to compare, and at least 28 days of data, the length of the shortest month
        only_one_direction = export_share == 0 or export_share == 1
        days_of_data = month_data["day"].nunique()

        if only_one_direction or days_of_data < 28:
            results.append([month, np.nan, np.nan, np.nan, np.nan, np.nan, export_share, storage, lowest_price, highest_price, "could not fit"])
            continue

        res = smf.probit("export_import ~ ln_price_lag", data=month_data).fit(cov_type="cluster", cov_kwds={"groups": month_data["day"]}, disp=0)
        b = res.params
        cov = res.cov_params()

        slope = b["ln_price_lag"] #positive means a higher price makes exports more likely
        slope_error = 1.96 * res.bse["ln_price_lag"]

        #no threshold here, but the month is kept because it goes against the assumption that exports rise with price
        if slope <= 0:
            results.append([month, slope, slope_error, np.nan, np.nan, np.nan, export_share, storage, lowest_price, highest_price, "exports fell with price"])
            continue

        ln_threshold = -b["Intercept"] / b["ln_price_lag"]

        #standard error of the log threshold (delta method), needed because the threshold is one coefficient divided by another: AI RECOMMENDED
        variance = (cov.loc["Intercept", "Intercept"]
                    + 2 * ln_threshold * cov.loc["Intercept", "ln_price_lag"]
                    + ln_threshold**2 * cov.loc["ln_price_lag", "ln_price_lag"]) / b["ln_price_lag"]**2
        error = 1.96 * np.sqrt(variance)

        threshold = np.exp(ln_threshold)
        low_ci = np.exp(ln_threshold - error)
        high_ci = np.exp(ln_threshold + error)

        #if the threshold is a price that never happened that month, we only know it is below the lowest or above the highest price
        status = "ok"
        if threshold < lowest_price:
            status = "threshold below prices seen"
        elif threshold > highest_price:
            status = "threshold above prices seen"

        results.append([month, slope, slope_error, threshold, low_ci, high_ci, export_share, storage, lowest_price, highest_price, status])

    results = pd.DataFrame(results, columns=["month", "slope", "slope_error", "threshold", "low_ci", "high_ci", "export_share", "storage", "lowest_price", "highest_price", "status"])
    results["month"] = pd.to_datetime(results["month"])
    print(results.to_string())
    print(results["status"].value_counts())

    plt.figure(figsize=(12, 6))
    good = results[results["status"] == "ok"]

    for storage, color in [("low", "navy"), ("normal", "darkred"), ("high", "green")]:
        group = good[good["storage"] == storage]
        bars = [group["threshold"] - group["low_ci"], group["high_ci"] - group["threshold"]]
        plt.errorbar(group["month"], group["threshold"], yerr=bars, fmt="o", color=color, capsize=3, label=storage + " storage")

    #the threshold is somewhere below the lowest price that month
    always_export = results[(results["status"] == "threshold below prices seen") | (results["export_share"] == 1)]
    plt.scatter(always_export["month"], always_export["lowest_price"], marker="v", color="gray", label="threshold below lowest price")

    #the threshold is somewhere above the highest price that month
    always_import = results[results["status"] == "threshold above prices seen"]
    plt.scatter(always_import["month"], always_import["highest_price"], marker="^", color="black", label="threshold above highest price")

    #these months go against the hypothesis and have no threshold, so they are marked along the bottom of the graph
    against = results[results["status"] == "exports fell with price"]
    plt.scatter(against["month"], [0.0065] * len(against), marker="x", color="red", label="exports did not rise with price (no threshold)")

    plt.yscale("log")
    plt.ylim(0.005, 2000) #a few very wide bars run off the graph
    plt.yticks([0.01, 0.1, 1, 10, 100, 1000], ["$0.01", "$0.10", "$1", "$10", "$100", "$1000"])
    plt.grid(alpha=0.3)
    plt.legend(fontsize=8)
    plt.title("Monthly export threshold price")
    plt.ylabel("Price where BC is 50% likely to export ($/MWh)")

    not_shown = len(results) - len(good) - len(always_export) - len(always_import) - len(against)
    plt.figtext(0.01, 0.01, "Bars are 95% confidence intervals, a few run off the graph. " + str(not_shown) + " month not shown because its data is incomplete (Feb 2026).", fontsize=8)
    plt.tight_layout(rect=(0, 0.03, 1, 1))
    plt.savefig(fetch.PROJECT_ROOT / "exports_monthly_threshold.png", dpi=300)
    plt.show()

    return results

def water_level_comp(results):

    results = results[results["status"] == "ok"]


    low_months = results[results["storage"] == "low"].rename(columns={
        "threshold":"low_threshold"
    })
    normal_months = results[results["storage"] == "normal"].rename(columns={
        "threshold":"normal_threshold"
    })
    high_months = results[results["storage"] == "high"].rename(columns={
        "threshold":"high_threshold"
    })

    low_above_high = pd.merge(low_months, high_months, how="cross", suffixes=("_low", "_high"))
    low_above_high["Truth"] = (low_above_high["low_threshold"] > low_above_high["high_threshold"]).astype(int)

    low_above_normal = pd.merge(low_months, normal_months, how="cross", suffixes=("_low", "_normal"))
    low_above_normal["Truth"] = (low_above_normal["low_threshold"] > low_above_normal["normal_threshold"]).astype(int)

    normal_above_high = pd.merge(normal_months, high_months, how="cross", suffixes=("_low", "_normal"))
    normal_above_high["Truth"] = (normal_above_high["normal_threshold"] > normal_above_high["high_threshold"]).astype(int)

    LaH = low_above_high["Truth"].mean()
    LaN = low_above_normal["Truth"].mean()
    NaH = normal_above_high["Truth"].mean()

    print(f"Percentage of thresholds during low water months above high water month thresholds = {LaH}")
    print(f"Percentage of thresholds during low water months above normal water month thresholds = {LaN}")
    print(f"Percentage of thresholds during normal months above high water months thresholds = {NaH}")
    


if __name__ == "__main__":
    probit()
    monthly_threshold()
    water_level_comp(monthly_threshold())
