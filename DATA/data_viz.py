import plotly.express as px
import pandas as pd
import xlrd
from pathlib import Path
import sqlite3

def interchange_viz(): #negative values are exports from BC to AB, positive are imports from AB to BC. Data is in MW

#sorts xls interchange files by date and stores in data frame. Files must end with YYYY.xls
    dfs = []
    files = {}


    for file in Path("interchange").glob("*.xls"):
        files[int(file.stem[-4:])] = file

    min_date = min(files.keys())

    for i in range(7):

        dfs.append(pd.read_excel(files[min_date], engine="xlrd", header=1))
        min_date += 1

    df = pd.concat(dfs, ignore_index=True)
    df["datetime"] = pd.to_datetime(df["Date"]) + pd.to_timedelta(df["HE"]) # add another column which combines date and hour column into one

    fig = px.line(df, x="datetime", y="AB Tielines", title="BC-AB Interchange Flow")

    fig.show()

    return

def aeso_price_viz():

    conn = sqlite3.connect("aeso_prices.db")
    cursor = conn.cursor()

   ## df = pd.read_sql_query("SELECT * FROM aeso_prices", conn)
    cursor.execute(''' CREATE TABLE IF NOT EXISTS aeso_prices (
                        begin_datetime_utc DATETIME,
                        pool_price INTEGER)''')

    df = pd.read_sql_query("SELECT * FROM aeso_prices", conn)

    df["datetime"] = pd.to_datetime(df["begin_datetime_utc"])

    df["pool_price"] = pd.to_numeric(df["pool_price"], errors="coerce")

    fig = px.line(df, x="datetime", y="pool_price", title="AESO Pool Price")

    fig.show()

    conn.close()

    return