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



# get_aeso_price fetches latest AESO pool price data

load_dotenv()

AESO_API_KEY = os.environ["AESO_API_KEY"]
GRIDSTATUS_API_KEY = os.environ["GRIDSTATUS_API_KEY"]


def call_price_data(startDate, endDate):

    headers = headers={"API-KEY": AESO_API_KEY,
                       "Accept-Encoding": "br, gzip"}

    response = requests.get(
                            "https://apimgw.aeso.ca/public/poolprice-api/v1.1/price/poolPrice",
                            headers={"API-KEY": AESO_API_KEY},
                            params={"startDate": startDate, "endDate": endDate},
                )
    response.raise_for_status()
    return response


def call_load_data(startDate, endDate):

    all_rows = []

    headers={"x-api-key": GRIDSTATUS_API_KEY,}
    url = "https://api.gridstatus.io/v1/datasets/aeso_load_forecast/query"
    params={"start_time": startDate,
                     "end_time": endDate,
                     "publish_time": "latest",
                     "cursor" : ""
                     }
    
    response = requests.get(url,headers=headers, params=params)
    response.raise_for_status()
    body = response.json()

    all_rows.extend(body['data'])

    while body['meta'].get('hasNextPage'):
        params["cursor"] = body['meta']['cursor']
        time.sleep(2)
        response = requests.get(url,headers=headers,params=params)
        response.raise_for_status()
        body = response.json()
        all_rows.extend(body['data'])

    return all_rows

def save_price_data(response,conn):
        
        data = response.json()
        records = data["return"]["Pool Price Report"]
        df = pd.DataFrame(records)
        df.to_sql("aeso_prices", conn, if_exists="append", index=False)

        return


def store_water_data(): #stores water data from the water folder into an SQL database, also adds historical averages and anomaly (current height - historical average)
# column header is "Value"
#values are daily average, one value per day

    DB = "water_level.db"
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
    DB = "water_level.db"

    with sqlite3.connect(DB) as conn:
        return pd.read_sql_query(f"SELECT * FROM {TABLE}", conn, parse_dates=["Date"])
    


def get_aeso_price():

    conn = sqlite3.connect("aeso_prices.db")
    cursor = conn.cursor()

    try: # If data already exists on device fetches latest data starting from latest in db

        cursor.execute("SELECT MAX(begin_datetime_utc) FROM aeso_prices")
        result = cursor.fetchone()
        if result[0] is None:
            raise sqlite3.OperationalError
        
        latest_date = result[0][:10]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        cursor.execute("DELETE FROM aeso_prices WHERE begin_datetime_utc >= ?", (latest_date,)) # delete data from latest date to today to avoid duplicates
        conn.commit()

        response = call_price_data(latest_date, today)

        save_price_data(response,conn)

    except sqlite3.OperationalError: # If no data currently exists on device, fetch latest data starting from 5 years ago from current time
        today = datetime.now(timezone.utc)
        startDate = today - relativedelta(years=5)  # Sets start day to be exactly 5 years ago from today

        for i in range(5):

            endDate = startDate + timedelta(days=365)

            response = call_price_data(startDate.strftime("%Y-%m-%d"), endDate.strftime("%Y-%m-%d"))

            startDate += timedelta(days=365)

            save_price_data(response,conn)


    cursor.execute(''' CREATE TABLE IF NOT EXISTS aeso_prices (
                            begin_datetime_utc DATETIME,
                            pool_price INTEGER)''')
    
    df = pd.read_sql_query("SELECT * FROM aeso_prices", conn)
    
    df["datetime"] = pd.to_datetime(df["begin_datetime_utc"],utc=True)
    
    df["pool_price"] = pd.to_numeric(df["pool_price"], errors="coerce")

    conn.close()

   



def store_tieline(): #stores local tieline xls data in dataframe and returns data frame for future use

    #positive values are exports from BC to AB, negative are imports from AB to BC. Data is in MW
    #sorts xls interchange files by date and stores in data frame. Files must end with YYYY.xls, returns dataframes
    dfs = []
    files = {}


    for file in Path(DATA_DIR).glob("*.xls"):
        files[int(file.stem[-4:])] = file

    min_date = min(files.keys())

    for i in range(7):

        dfs.append(pd.read_excel(files[min_date], engine="xlrd", header=1))
        min_date += 1

    df = pd.concat(dfs, ignore_index=True)
    df["datetime"] = pd.to_datetime(df["Date"]) + pd.to_timedelta(df["HE"]-1, unit="h") # add another column which combines date and hour column into one
    #Unknown how the HE time got affected since BC went to permanent daylight time (UTC -7). Do not trust results past November 1 2026
    df["datetime"] = df["datetime"].dt.tz_localize("Etc/GMT+8").dt.tz_convert("UTC") #converts constant UTC-8 time from BC Hydro data to UTC.

    return df

def get_ail_forecasts(): #Fetches latest and historical AIL forcast data from AESO. Forecasts were run once per day returning data from 7am of the call date to 6am the next day

    conn = sqlite3.connect("ail_forecasts.db")
    cursor = conn.cursor()

    try: # If data already exists on device fetches latest data starting from latest in db

        cursor.execute("SELECT MAX(interval_end_utc) FROM ail_forecasts")
        result = cursor.fetchone()
        if result[0] is None:
            raise sqlite3.OperationalError
        
        latest_date = result[0][:10]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        cursor.execute("DELETE FROM ail_forecasts WHERE interval_end_utc >= ?", (latest_date,)) # delete data from latest date to today to avoid duplicates
        conn.commit()

        response = call_load_data(latest_date, today)

        df = pd.DataFrame(response)
        df.to_sql("ail_forecasts", conn, if_exists="append", index=False)


    except sqlite3.OperationalError: # If no data currently exists on device, fetch latest data starting from 5 years ago from current time
        today = datetime.now(timezone.utc)
        startDate = today - relativedelta(years=5)  # Sets start day to be exactly 5 years ago from today

        for i in range(5):

            endDate = startDate + timedelta(days=365)

            response = call_load_data(startDate.strftime("%Y-%m-%d"), endDate.strftime("%Y-%m-%d"))

            startDate += timedelta(days=365)

            df = pd.DataFrame(response)
            df.to_sql("ail_forecasts", conn, if_exists="append", index=False) #


def read_load():

    conn = sqlite3.connect("ail_forecasts.db")
    df = pd.read_sql_query("SELECT * FROM ail_forecasts", conn)
    df["datetime"] = pd.to_datetime(df["interval_start_utc"], utc=True)
    conn.close()

    return df

def read_aeso_prices():

    conn = sqlite3.connect("aeso_prices.db")
    df = pd.read_sql_query("SELECT * FROM aeso_prices", conn)
    conn.close()
    df["datetime"] = pd.to_datetime(df["begin_datetime_utc"], utc=True)
    df["pool_price"] = pd.to_numeric(df["pool_price"], errors="coerce")
    return df


def combined_data():

    tieline = store_tieline()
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

    combined = pd.merge(combined, water_levels[["Date", "williston_level", "water_anomaly"]], on="Date", how="left").drop(columns="Date")

    return combined

combined_data()