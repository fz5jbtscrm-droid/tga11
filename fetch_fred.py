import pandas_datareader.data as web
import pandas as pd
import datetime
import os

DATA_FILE = "fred_data.csv"

def fetch_fred_data():
    """
    Fetches WALCL (Fed Total Assets) and RRPONTSYD (Reverse Repo) from FRED.
    """
    start_date = datetime.datetime(2023, 1, 1)
    end_date = datetime.datetime.now()

    print("Fetching data from FRED...")
    
    try:
        # Fetch WALCL (Weekly) and RRPONTSYD (Daily)
        # Note: WALCL is weekly (Wednesday), RRP is daily.
        df = web.DataReader(['WALCL', 'RRPONTSYD'], 'fred', start_date, end_date)
        
        # Forward fill WALCL to make it daily (assuming assets stay constant between reports)
        # Or interpolate? Forward fill is safer for "known at the time" logic.
        df['WALCL'] = df['WALCL'].fillna(method='ffill')
        
        # Drop rows where we still don't have data (e.g. before first WALCL)
        df = df.dropna()
        
        # Reset index to make Date a column
        df = df.reset_index()
        df.rename(columns={'DATE': 'record_date'}, inplace=True)
        
        # Save to CSV
        df.to_csv(DATA_FILE, index=False)
        print(f"Saved {len(df)} records to {DATA_FILE}")
        print(df.tail())

    except Exception as e:
        print(f"Error fetching FRED data: {e}")

if __name__ == "__main__":
    fetch_fred_data()
