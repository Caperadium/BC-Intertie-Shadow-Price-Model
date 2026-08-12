import os
import requests
import sqlite3
import json
import numpy as np
import pandas as pd

AESO_API_KEY = os.environ["AESO_API_KEY"]


def get_aeso_price():

    conn = sqlite3.connect("aeso_prices.db")

    response = requests.get(
        "https://apimgw.aeso.ca/public/poolprice-api/v1.1/price/poolPrice",
        params={"startDate": "2026-06-01"},
        headers={"API-KEY": AESO_API_KEY}
    )
    data = response.json()
    records = data["return"]["Pool Price Report"]
    df = pd.DataFrame(records)
    df.to_sql("aeso_prices", conn, if_exists="append", index=False)
    print(df.head(20))

get_aeso_price()