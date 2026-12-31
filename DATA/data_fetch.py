import os
import requests
import sqlite3
import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from dateutil.relativedelta import relativedelta
from pathlib import Path
import time


PROJECT_ROOT = Path(__file__).resolve().parent

DATA_DIR = PROJECT_ROOT / "interchange"

DB = PROJECT_ROOT / "bc_ab_power.db"
BACKFILL_START = datetime(2012, 1, 1, tzinfo=timezone.utc)
NUM_INTERCHANGE_FILES = 15

load_dotenv()

AESO_API_KEY = os.environ["AESO_API_KEY"]
GRIDSTATUS_API_KEY = os.environ["GRIDSTATUS_API_KEY"]


def call_interchange_data():
    # BC Hydro hourly tieline data. ab_flow: positive = BC exports to AB, negative = BC imports from AB. MW.
    # Timestamps are local prevailing Pacific time, hour-ending; converted to UTC hour-beginning.
    dfs = []
    files = {}

    for file in Path(DATA_DIR).glob("*.xls"):
        files[int(file.stem[-4:])] = file

    min_date = min(files.keys())

    for i in range(NUM_INTERCHANGE_FILES):
        dfs.append(pd.read_excel(files[min_date], engine="xlrd", header=1))
        min_date += 1

    df = pd.concat(dfs, ignore_index=True)

    # HE1 = 00:00-01:00, so hour start = HE - 1
    df["datetime"] = pd.to_datetime(df["Date"]) + pd.to_timedelta(df["HE"] - 1, unit="h")

    # America/Vancouver: DST switches up to 2026, permanent UTC-7 after Mar 8, 2026.
    # ambiguous="infer": repeated HE2 on fall-back days resolved by row order.
    # nonexistent=-1h: on spring-forward days, a row starting at the skipped 02:00 is moved to 01:00.
    #   2014, 2020-2026 style (HE2 skipped): HE3 is the real 01:00-02:00 hour, so this places it correctly.
    #   Other years (HE3 is a 0/0 placeholder): it collides with the real HE2 and is dropped below.
    df["datetime"] = (
        df["datetime"]
        .dt.tz_localize("America/Vancouver", ambiguous="infer", nonexistent=pd.Timedelta("-1h"))
        .dt.tz_convert("UTC")
    )
    df = df.drop_duplicates(subset="datetime", keep="first")

    df = df[["datetime", "AB Tielines"]].rename(columns={"AB Tielines": "ab_flow"})

    return df
                    


def call_price_data(startDate, endDate):

    headers={"API-KEY": AESO_API_KEY,
                       "Accept-Encoding": "br, gzip"}

    response = requests.get(
                            "https://apimgw.aeso.ca/public/poolprice-api/v1.1/price/poolPrice",
                            headers={"API-KEY": AESO_API_KEY},
                            params={"startDate": startDate, "endDate": endDate},
                )
    response.raise_for_status()
    return response


def gridstatus_get(url, headers, params, max_retries=6):
    # Free/basic tier: 1 req/s, 30 req/min, 600 req/hr. Space requests and back off on 429.
    for attempt in range(max_retries):
        time.sleep(2.5)
        response = requests.get(url, headers=headers, params=params)
        if response.status_code != 429:
            response.raise_for_status()
            return response.json()
        wait = int(response.headers.get("Retry-After", 15 * 2 ** attempt))
        print(f"429 from GridStatus, waiting {wait}s (attempt {attempt + 1}/{max_retries})")
        time.sleep(wait)
    response.raise_for_status()



def call_load_data(startDate, endDate):
    all_rows = []
    headers = {"x-api-key": GRIDSTATUS_API_KEY}
    url = "https://api.gridstatus.io/v1/datasets/aeso_load_forecast/query"
    params = {"start_time": startDate,
              "end_time": endDate,
              "publish_time": "latest",
              "cursor": ""}

    body = gridstatus_get(url, headers, params)
    all_rows.extend(body["data"])

    while body["meta"].get("hasNextPage"):
        params["cursor"] = body["meta"]["cursor"]
        body = gridstatus_get(url, headers, params)
        all_rows.extend(body["data"])

    return all_rows

def save_price_data(response,conn):

        TABLE = "aeso_prices"
        data = response.json()
        records = data["return"]["Pool Price Report"]
        df = pd.DataFrame(records)
        df.to_sql(TABLE, conn, if_exists="append", index=False)

        return


def store_water_data(): #stores water data from the water folder into an SQL database, also adds historical averages and anomaly (current height - historical average)
# column header is "Value"
#values are daily average, one value per day

    TABLE = "water_level"
    CSV = PROJECT_ROOT / "water_data/williston_lake_reservoir.csv"
    levels = pd.read_csv(CSV, skiprows=1)
    levels["Date"] = pd.to_datetime(levels["Date"], format="%Y/%m/%d")  # daily, LST day, no tz
    if "PARAM" in levels.columns:
        levels = levels[levels["PARAM"] == 2]   # 2 = water level 
    levels["Value"] = levels["Value"].astype(float)

    with sqlite3.connect(DB) as conn:
        levels.to_sql(TABLE, conn, if_exists="replace", index=False)


    conn.close()

def read_water_data():

    TABLE = "water_level"

    with sqlite3.connect(DB) as conn:
        return pd.read_sql_query(f"SELECT * FROM {TABLE}", conn, parse_dates=["Date"])
    


def store_price_data():
    conn = sqlite3.connect(DB)
    cursor = conn.cursor()
    TABLE = "aeso_prices"

    try:  # table exists: refresh from the latest stored date to today
        cursor.execute(f"SELECT MAX(begin_datetime_utc) FROM {TABLE}")
        result = cursor.fetchone()
        if result[0] is None:
            raise sqlite3.OperationalError

        latest_date = result[0][:10]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        cursor.execute(f"DELETE FROM {TABLE} WHERE begin_datetime_utc >= ?", (latest_date,))
        conn.commit()

        save_price_data(call_price_data(latest_date, today), conn)

    except sqlite3.OperationalError:  # no table: backfill from BACKFILL_START in 1-year chunks
        start = BACKFILL_START
        today = datetime.now(timezone.utc)
        while start < today:
            end = min(start + timedelta(days=365), today)
            save_price_data(call_price_data(start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")), conn)
            start = end

    conn.close()



def get_interchange(): # stores tieline flows between Alberta and BC, Sask, Montana. Positive flows are from AB to destination

    conn = sqlite3.connect(DB)
    cursor = conn.cursor()
    TABLE = "interchange"
    df = call_interchange_data()
    
    cursor.execute(f''' CREATE TABLE IF NOT EXISTS {TABLE} (
                            time_utc DATETIME,
                            british_columbia_flow INTEGER)''')
    
    df.to_sql(TABLE, conn, if_exists="replace", index=False)

    conn.close()



def get_ail_forecasts():
    conn = sqlite3.connect(DB)
    cursor = conn.cursor()
    TABLE = "ail_forecasts"

    try:  # table exists: refresh from the latest stored date to today
        cursor.execute(f"SELECT MAX(interval_start_utc) FROM {TABLE}")
        result = cursor.fetchone()
        if result[0] is None:
            raise sqlite3.OperationalError

        latest_date = result[0][:10]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        cursor.execute(f"DELETE FROM {TABLE} WHERE interval_start_utc >= ?", (latest_date,))
        conn.commit()

        pd.DataFrame(call_load_data(latest_date, today)).to_sql(TABLE, conn, if_exists="append", index=False)

    except sqlite3.OperationalError:  # no table: backfill from BACKFILL_START in 1-year chunks
        start = BACKFILL_START
        today = datetime.now(timezone.utc)
        while start < today:
            end = min(start + timedelta(days=365), today)
            rows = call_load_data(start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
            pd.DataFrame(rows).to_sql(TABLE, conn, if_exists="append", index=False)
            start = end

    conn.close()

def read_load():

    TABLE = "ail_forecasts"
    conn = sqlite3.connect(DB)
    df = pd.read_sql_query(f"SELECT * FROM {TABLE}", conn)
    df["datetime"] = pd.to_datetime(df["interval_start_utc"], utc=True)
    conn.close()
    df = df.drop_duplicates(subset="datetime", keep="last")

    return df

def read_aeso_prices():
    TABLE = "aeso_prices"
    conn = sqlite3.connect(DB)

    df = pd.read_sql_query(f"SELECT * FROM {TABLE}", conn)
    conn.close()
    df["datetime"] = pd.to_datetime(df["begin_datetime_utc"], utc=True)
    df["pool_price"] = pd.to_numeric(df["pool_price"], errors="coerce")
    df = df.drop_duplicates(subset="datetime", keep="last")
    return df

def read_interchange():
    TABLE = "interchange"
    conn = sqlite3.connect(DB)
    df = pd.read_sql_query(f"SELECT * FROM {TABLE}", conn)
    conn.close()
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    df = df.drop_duplicates(subset="datetime", keep="last")
    return df

def read_forecasts():
    TABLE = "ail_forecasts"
    conn = sqlite3.connect(DB)
    df = pd.read_sql_query(f"SELECT * FROM {TABLE}", conn)
    conn.close()
    df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
    df = df.drop_duplicates(subset="datetime", keep="last")
    return df

def combined_data():

    tieline = read_interchange()
    prices =  read_aeso_prices()
    load = read_load()
    water_levels = read_water_data()

    combined = pd.merge(tieline, load, on="datetime", how="inner")
    combined = pd.merge(combined, prices, on="datetime", how="inner")

    water_levels = water_levels[["Date", "Value"]].rename(columns={"Value": "williston_level"}) #read water data csv and rename Value column to williston_level column
    water_levels["Date"] = pd.to_datetime(water_levels["Date"])
    water_levels["Date"] = water_levels["Date"] + pd.Timedelta(days=1) #shift days down by one so day D only see's day D-1
    water_levels["week"] = water_levels["Date"].dt.isocalendar().week
    water_levels["hist_avg"] = water_levels.groupby("week")["williston_level"].transform(lambda week: week.expanding().mean()) #groups levels values by week of the year then calculates expanding historical averages for each week of the year
    water_levels["water_anomaly"] = water_levels["williston_level"] - water_levels["hist_avg"] #creates new column of water anomaly which is the difference between the historical average and current level. Normalizes seasonal differences. ie expected availability/scarcity of water

    combined["Date"] = (
        combined["datetime"].dt.tz_convert("Etc/GMT+8").dt.tz_localize(None).dt.normalize()
    )

#Drop 0 prices as there were 2406 of them and they were filling up multiple bins and not allowing CI's for binsreg
    combined = combined[combined["pool_price"] != 0] 

    combined = pd.merge(combined, water_levels[["Date", "williston_level", "water_anomaly"]], on="Date", how="left").drop(columns="Date")
#create new column of lagged prices closer to what Powerex actually sees before submitting trade. Attempts to remove some endogeneity   
    lagged = prices[["datetime", "pool_price"]].rename(columns={"pool_price": "pool_price_lag"})
    lagged["datetime"] = lagged["datetime"] + pd.Timedelta(hours=2)
    combined = pd.merge(combined, lagged, on = "datetime", how="left")
#Drop 0 prices as there were 2406 of them and they were filling up multiple bins and not allowing CI's for binsreg
    combined = combined[combined["pool_price_lag"] != 0]


    combined["ln_price_lag"] = np.log(combined["pool_price_lag"])
    combined["storage"] = pd.qcut(combined["water_anomaly"], q=3, labels=["low", "normal", "high"])
    combined["ln_price"] = np.log(combined["pool_price"])

    return combined
if __name__ == "__main__":
    get_ail_forecasts()
    combined_data()