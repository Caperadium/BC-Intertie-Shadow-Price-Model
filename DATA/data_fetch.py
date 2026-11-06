import os
import requests
import sqlite3
import numpy as np
import pandas as pd
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
from dateutil.relativedelta import relativedelta



# get_aeso_price fetches latest AESO pool price data

load_dotenv()

AESO_API_KEY = os.environ["AESO_API_KEY"]


def call_data(startDate, endDate):
    response = requests.get(
                            "https://apimgw.aeso.ca/public/poolprice-api/v1.1/price/poolPrice",
                            params={"startDate": startDate, "endDate": endDate},
                            headers={"API-KEY": AESO_API_KEY}
                )
    return response


def save_data(response,conn):
        
        data = response.json()
        records = data["return"]["Pool Price Report"]
        df = pd.DataFrame(records)
        df.to_sql("aeso_prices", conn, if_exists="append", index=False)

        return

def get_aeso_price():

    conn = sqlite3.connect("aeso_prices.db")
    cursor = conn.cursor()

    try: # If data already exists on device fetches latest data starting from latest in db

        cursor.execute("SELECT MAX(begin_datetime_mpt) FROM aeso_prices")
        result = cursor.fetchone()
        latest_date = result[0][:10]
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        cursor.execute("DELETE FROM aeso_prices WHERE begin_datetime_mpt >= ?", (latest_date,)) # delete data from latest date to today to avoid duplicates
        conn.commit()

        response = call_data(latest_date, today)

        save_data(response,conn)

    except sqlite3.OperationalError: # If no data currently exists on device, fetch latest data starting from 5 years ago from current time
        today = datetime.now(timezone.utc)
        startDate = today - relativedelta(years=5)  # Sets start day to be exactly 5 years ago from today

        for i in range(5):

            endDate = startDate + timedelta(days=365)

            response = call_data(startDate.strftime("%Y-%m-%d"), endDate.strftime("%Y-%m-%d"))

            startDate += timedelta(days=365)

            save_data(response,conn)


    conn.close()



