import pandas_datareader.data as web
import pandas as pd
import datetime
import os
import yfinance as yf

DATA_FILE = "fred_data.csv"

def fetch_fred_data():
    """
    Fetches WALCL (Fed Total Assets) and RRPONTSYD (Reverse Repo) from FRED.
    Fetches DXY (DX-Y.NYB) and VIX (^VIX) from Yahoo Finance.
    """
    start_date = datetime.datetime(2023, 1, 1)
    end_date = datetime.datetime.now()

    print("Fetching data from FRED and Yahoo Finance...")
    
    try:
        # 1. Fetch FRED Data
        print("Fetching WALCL and RRP from FRED...")
        fred_df = web.DataReader(['WALCL', 'RRPONTSYD'], 'fred', start_date, end_date)
        
        # Forward fill WALCL to make it daily
        fred_df['WALCL'] = fred_df['WALCL'].ffill()
        fred_df = fred_df.dropna()
        fred_df = fred_df.reset_index()
        fred_df.rename(columns={'DATE': 'record_date'}, inplace=True)
        
        # 2. Fetch Yahoo Finance Data (DXY, VIX)
        print("Fetching DXY and VIX from Yahoo Finance...")
        tickers = ["DX-Y.NYB", "^VIX"]
        yf_data = yf.download(tickers, start=start_date, end=end_date)['Close']
        
        # yfinance returns MultiIndex columns if multiple tickers.
        # Structure: Columns = ['DX-Y.NYB', '^VIX']
        yf_data = yf_data.reset_index()
        yf_data.rename(columns={'Date': 'record_date', 'DX-Y.NYB': 'DXY', '^VIX': 'VIX'}, inplace=True)
        
        # Ensure record_date is datetime
        fred_df['record_date'] = pd.to_datetime(fred_df['record_date']).dt.tz_localize(None)
        yf_data['record_date'] = pd.to_datetime(yf_data['record_date']).dt.tz_localize(None)

        # 3. Merge Data
        merged_df = pd.merge(fred_df, yf_data, on='record_date', how='outer')
        merged_df = merged_df.sort_values('record_date')
        
        # Forward fill to handle different trading days (e.g. holidays)
        merged_df = merged_df.ffill()
        
        # Drop rows with NaN at the beginning
        merged_df = merged_df.dropna()

        # Save to CSV
        merged_df.to_csv(DATA_FILE, index=False)
        print(f"Saved {len(merged_df)} records to {DATA_FILE}")
        print(merged_df.tail())

    except Exception as e:
        print(f"Error fetching Macro data: {e}")

if __name__ == "__main__":
    fetch_fred_data()
