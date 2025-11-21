import requests
import pandas as pd
import os
from datetime import datetime

# Constants
API_URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance"
DATA_FILE = "tga_data.csv"
ACCOUNT_TYPE = "Treasury General Account (TGA) Closing Balance"

def fetch_tga_data():
    """
    Fetches TGA closing balance data from the Treasury API.
    """
    # Determine start date (fetch last 1 year if file doesn't exist, else fetch from last date)
    if os.path.exists(DATA_FILE):
        try:
            existing_df = pd.read_csv(DATA_FILE)
            if not existing_df.empty:
                last_date = existing_df['record_date'].max()
                # Fetch from the day after the last record
                # API filter format: record_date:gt:YYYY-MM-DD
                filter_str = f"record_date:gt:{last_date}"
            else:
                filter_str = "record_date:gte:2023-01-01" # Default to recent history if empty
        except Exception:
             filter_str = "record_date:gte:2023-01-01"
    else:
        # Initial fetch: Get data from a reasonable start date (e.g., 2023)
        filter_str = "record_date:gte:2023-01-01"

    params = {
        "filter": f"account_type:eq:{ACCOUNT_TYPE},{filter_str}",
        "sort": "record_date",
        "page[size]": 5000  # Maximize page size to get all data in fewer requests
    }

    print(f"Fetching data with params: {params}")
    
    try:
        response = requests.get(API_URL, params=params)
        response.raise_for_status()
        data = response.json()
        
        records = data.get('data', [])
        if not records:
            print("No new data found.")
            return

        # Extract relevant fields
        # The API returns 'open_today_bal' as the closing balance for the 'Closing Balance' account type row.
        # We will rename it to 'close_balance' for clarity.
        processed_data = []
        for record in records:
            processed_data.append({
                'record_date': record['record_date'],
                'close_balance': float(record['open_today_bal'])
            })

        new_df = pd.DataFrame(processed_data)
        
        # Save to CSV
        if os.path.exists(DATA_FILE):
            # Append to existing file, avoid duplicates just in case
            existing_df = pd.read_csv(DATA_FILE)
            combined_df = pd.concat([existing_df, new_df]).drop_duplicates(subset=['record_date']).sort_values('record_date')
            combined_df.to_csv(DATA_FILE, index=False)
            print(f"Updated {DATA_FILE}. Added {len(new_df)} new records.")
        else:
            new_df.to_csv(DATA_FILE, index=False)
            print(f"Created {DATA_FILE} with {len(new_df)} records.")

    except requests.exceptions.RequestException as e:
        print(f"Error fetching data: {e}")
    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    fetch_tga_data()
