import requests
import pandas as pd
import datetime
import yfinance as yf
import time

DATA_FILE = "crypto_macro_data.csv"

def fetch_stablecoin_supply():
    """
    Fetches historical total stablecoin supply from DefiLlama.
    Endpoint: https://stablecoins.llama.fi/stablecoincharts/all
    """
    print("Fetching Stablecoin Supply from DefiLlama...")
    url = "https://stablecoins.llama.fi/stablecoincharts/all"
    try:
        response = requests.get(url)
        data = response.json()
        
        # Debug: Print first item structure
        if isinstance(data, list) and len(data) > 0:
            print(f"Stablecoin Data Sample: {data[0]}")
            
        # Data format might be different. Let's check.
        # If it's a list of dicts, check keys.
        
        records = []
        for item in data:
            date = datetime.datetime.fromtimestamp(int(item['date']))
            # Check for totalCirculatingUSD -> peggedUSD
            if 'totalCirculatingUSD' in item and 'peggedUSD' in item['totalCirculatingUSD']:
                supply = item['totalCirculatingUSD']['peggedUSD']
                records.append({'record_date': date, 'total_stable_supply': supply})
            elif 'totalCirculating' in item and 'peggedUSD' in item['totalCirculating']:
                 supply = item['totalCirculating']['peggedUSD']
                 records.append({'record_date': date, 'total_stable_supply': supply})
            
        df = pd.DataFrame(records)
        return df
    except Exception as e:
        print(f"Error fetching Stablecoin Supply: {e}")
        return pd.DataFrame()

def fetch_aave_utilization():
    """
    Fetches Aave V3 USDT Borrow Utilization from DefiLlama Yields.
    """
    print("Fetching Aave V3 USDT Data from DefiLlama...")
    
    try:
        pools_url = "https://yields.llama.fi/pools"
        response = requests.get(pools_url)
        data = response.json()['data']
        
        # Debug: List unique project names to find Aave V3
        projects = sorted(list(set([p.get('project') for p in data])))
        print(f"Available Projects (first 20): {projects[:20]}")
        
        # Filter for Aave V3, USDT, Ethereum
        pool_id = None
        for pool in data:
            # Check keys carefully
            project = pool.get('project')
            symbol = pool.get('symbol')
            chain = pool.get('chain')
            
            # Try 'aave-v3' or similar if 'Aave V3' failed
            if project in ['aave-v3', 'Aave V3'] and symbol == 'USDT' and chain == 'Ethereum':
                pool_id = pool['pool']
                print(f"Found Pool: {pool}")
                break
        
        if not pool_id:
            print("Aave V3 USDT Pool not found. Trying to list some Aave pools...")
            count = 0
            for pool in data:
                if pool.get('project') == 'Aave V3' and count < 5:
                    print(pool)
                    count += 1
            return pd.DataFrame()
            
        print(f"Found Aave V3 USDT Pool ID: {pool_id}")
        
        # 2. Fetch Chart Data
        chart_url = f"https://yields.llama.fi/chart/{pool_id}"
        chart_response = requests.get(chart_url)
        chart_data = chart_response.json()['data']
        
        # Data: [{'timestamp': '2022-01-01T00:00:00.000Z', 'tvlUsd': 100, 'apy': 2.5, ...}]
        # Note: DefiLlama chart data might not have 'utilization' directly.
        # It usually has TVL, APY, BaseAPY, RewardAPY.
        # Utilization = Total Borrows / Total Deposits.
        # If the API doesn't give Borrows, we might have to skip or use APY as a proxy for demand.
        # Let's check the fields.
        
        # Actually, DefiLlama Yields API mainly tracks APY and TVL.
        # For Utilization, we might need a different source or calculate it if Borrows are available.
        # If not available, we will use Borrow APY as a proxy for "Borrow Demand" (Feature 6).
        # High Borrow APY = High Demand = High Utilization.
        
        records = []
        for item in chart_data:
            date = pd.to_datetime(item['timestamp']).tz_localize(None)
            # Use APY as proxy if utilization is missing
            # Some entries might have 'apyBaseBorrow' if we are lucky, but usually it's just 'apy' (Supply APY).
            # Supply APY is highly correlated with Utilization.
            apy = item['apy']
            records.append({'record_date': date, 'aave_usdt_supply_apy': apy})
            
        df = pd.DataFrame(records)
        return df

    except Exception as e:
        print(f"Error fetching Aave Data: {e}")
        return pd.DataFrame()

def fetch_etf_volume():
    """
    Fetches Volume for IBIT and FBTC as a proxy for ETF Flows.
    """
    print("Fetching ETF Volume (IBIT, FBTC) from Yahoo Finance...")
    try:
        tickers = ["IBIT", "FBTC"]
        start_date = "2024-01-01" # ETFs started Jan 2024
        df = yf.download(tickers, start=start_date)['Volume']
        
        df = df.reset_index()
        df.rename(columns={'Date': 'record_date'}, inplace=True)
        
        # Sum volume
        df['etf_volume'] = df['IBIT'] + df['FBTC']
        df = df[['record_date', 'etf_volume']]
        
        df['record_date'] = pd.to_datetime(df['record_date']).dt.tz_localize(None)
        
        return df
    except Exception as e:
        print(f"Error fetching ETF Data: {e}")
        return pd.DataFrame()

def fetch_crypto_macro():
    stables = fetch_stablecoin_supply()
    aave = fetch_aave_utilization()
    etf = fetch_etf_volume()
    
    # Merge all
    # Start with Stables as base
    if stables.empty:
        print("Stablecoin data missing, cannot proceed.")
        return

    merged = stables
    
    if not aave.empty:
        # Merge on date (nearest?) or exact. Stables are daily.
        merged = pd.merge(merged, aave, on='record_date', how='outer')
        
    if not etf.empty:
        merged = pd.merge(merged, etf, on='record_date', how='outer')
        
    merged = merged.sort_values('record_date')
    merged = merged.ffill() # Forward fill gaps
    merged = merged.dropna(subset=['total_stable_supply']) # Drop rows before stablecoin data
    
    merged.to_csv(DATA_FILE, index=False)
    print(f"Saved {len(merged)} records to {DATA_FILE}")
    print(merged.tail())

if __name__ == "__main__":
    fetch_crypto_macro()
