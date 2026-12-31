## OVERVIEW AND FINDINGS

This project aimed to answer the question "How do BC power exports to Alberta respond to AESO price and reservoir storage levels" with the hypothesis that higher AESO prices and more storage will lead to higher exports to Alberta.

## IMPACT OF AESO PRICE ON EXPORTS:
By fitting a probit model monthly to hourly AESO prices and BC-AB import-export flows, I was able to show that usually the hypothesis holds. 89% of fitted months showed that exports rose with AESO price (126 of 141 months). This is demonstrated by the below graph, showing the 50% export threshold price as calculated by the probit function from the statsmodels library. The error bars demonstrate the 95% confidence intervals calculated using the delta method. For months with small error bars the threshold price is well estimated. For months with large error bars, the threshold price is uncertain. This can happen because AESO price did not explain import-export decisions well that month, or because the threshold is far from most of the prices seen that month. Months with a downward or upward pointing arrow indicate that the fitted probit output a threshold price that was outside of the prices seen during that month and that only a direction for where the threshold price may be can be determined. A downward arrow means the model estimated that BC was more likely than not to export at every price seen that month, and an upward arrow means it estimated that BC was more likely than not to import at every price seen that month. Months marked with an x have no threshold because exports did not rise with price.

The graph also shows a large jump in the threshold price around October 2022. The median threshold was about $24/MWh before then and about $94/MWh after, using only the months with a threshold inside the range of prices seen. This analysis does not identify what caused the jump.

![Monthly export threshold price](DATA/exports_monthly_threshold.png)


## IMPACT OF RESERVOIR LEVEL ON EXPORTS
The Williston reservoir was chosen as a proxy to represent BC Hydro reservoir levels. From the below table it can be seen that while scarcer water can generally be expected to lead to a higher export threshold price, this does not always hold true. If storage played no role in export decisions it would be expected that the table below would show 50% for all levels. From the monthly graph above it can be inferred that reservoir levels exhibit a significant degree of persistence (autocorrelation) across multi year periods. Therefore, the data only covers a few separate wet and dry periods, and the evidence for the effect of storage is weaker than the number of months suggests.

| Comparison | How often the first month had the higher threshold |
|---|---|
| Low storage month vs. normal storage month | 80% |
| Normal storage month vs. high storage month | 76% |
| Low storage month vs. high storage month | 91% |

Every month in one group was compared to every month in the other. 50% would mean storage level made no difference. Only the 94 months with a threshold inside the range of prices seen that month are included. The 36 months with an arrow and the months marked with an x are left out.

Storage level and time period are also mixed together. There are no high storage months on the graph after early 2022, and most of the low storage months come after the October 2022 jump. To check this, the same comparison was done separately for each period:

| Comparison | Before October 2022 | October 2022 onward |
|---|---|---|
| Low storage month vs. normal storage month | 66% | 74% |
| Normal storage month vs. high storage month | 66% | No high storage months |
| Low storage month vs. high storage month | 71% | No high storage months |

Lower storage still goes with a higher threshold in both periods, but the effect is smaller than in the first table. Part of the difference in the first table is therefore likely due to other effects during the time period and not storage.


## LIMITATIONS AND ASSUMPTIONS
The limitations and assumptions made during this analysis are outlined below.
This analysis examines only two factors out of many which impact BC's decision to export to Alberta. Other factors could include but are not limited to: Alberta generation, tieline limits, BC and Alberta demand, Mid-C prices, gas or other generation fuel prices.
Endogeneity, and specifically simultaneity, is a major factor that is well documented in energy markets, but has not been explored in depth in this analysis. In an effort to manage scope, no complex endogeneity reduction method such as 2SLS was implemented. However, AESO power prices were shifted back by 2 hours to match the realtime price traders at Powerex would see. This does not consider potential price forecasts that Powerex may use when making trades. The 2 hour shift also does not fully solve the simultaneity problem, since exports to Alberta can lower the AESO price and prices are similar from one hour to the next.
This analysis also does not consider pumped hydro or Mid-C exports.
Reservoir limits were also not taken into account. When reservoirs are close to full, BC may need to release water and export even at low AESO prices. When they are close to their minimum level, BC may be limited in how much it can export even at high AESO prices. In both cases exports would depend less on AESO price.
Hours with a $0 AESO price were removed because the natural log of 0 does not exist. These are the hours where BC would be least expected to export, so removing them may affect the thresholds.
The BC Hydro data is actual tieline flow, which can be different from the trades that Powerex scheduled.

## DATA

| Data | Source | Used for | How to get it |
|---|---|---|---|
| Hourly BC-AB tieline flow, 2014 to 2026 | BC Hydro | Whether BC was exporting or importing | Download the yearly .xls files from [BC Hydro historical data](https://www.bchydro.com/energy-in-bc/operations/transmission/transmission-system/actual-flow-data/historical-data.html) and put them in `DATA/interchange`. File names must end in the year |
| Hourly AESO pool price | AESO Pool Price API | Price in the probit model | Downloaded by the code. Needs an [AESO API](https://www.aeso.ca/market/market-and-system-reporting/aeso-application-programming-interface-api/) key |
| Daily Williston Lake water level, 1976 to 2026 | Water Survey of Canada, station 07EF002 | Storage level | Search for station 07EF002 on [Wateroffice](https://wateroffice.ec.gc.ca/), download the daily water level as a .csv and save it as `DATA/water_data/williston_lake_reservoir.csv` |
| Hourly AESO load forecast | [Grid Status](https://www.gridstatus.io/) API, `aeso_load_forecast` dataset | Not used in the results, but the code needs it to run | Downloaded by the code. Needs a Grid Status API key |

The API keys go in a file named `.env` as `AESO_API_KEY` and `GRIDSTATUS_API_KEY`.

| Variable | Where it's used | Description |
|---|---|---|
| `export_import` | Probit | 1 if BC was exporting to Alberta that hour, 0 if not |
| `pool_price_lag` | Making `ln_price_lag`, and the lowest and highest price each month | AESO pool price from 2 hours earlier. Hours with a $0 price were removed |
| `ln_price_lag` | Probit | Natural log of `pool_price_lag` |
| `water_anomaly` | Making `storage` | Previous day's Williston level minus the historical average for that week of the year, in metres |
| `storage` | Graph colours and percentage table | Splits all hours into three equal groups by `water_anomaly`. Low is more than 1.49 m below average, high is more than 0.66 m above average, normal is in between. Each month uses its most common group |
| `threshold` | Graph and percentage table | Price where BC is 50% likely to export that month, from the probit |
| `low_ci`, `high_ci` | Error bars on the graph | 95% confidence interval for `threshold` |

## USING THIS MODEL
To replicate the results seen in this analysis the user must simply download the required .xls and .csv data, input the required API keys, install the required packages listed in requirements.txt with `pip install -r requirements.txt`, then run the run.py file in the `DATA` folder.

## AI USE DISCLAIMER

AI (Claude) was used in some parts of this project. As this was my first project using SQL and my first major project using NumPy and Pandas, it assisted in syntax and suggesting specific capabilities of those libraries to achieve my desired outcome, it implemented the monthly_threshold function at my direction. It also gave feedback on the method, assisted in data analysis checks and helped edit this README. I am responsible for all results and conclusions.