import ccxt
import pandas as pd
import time
from datetime import datetime, timedelta

DATA_FILE = "btc_data_15m.csv"
SYMBOL = 'BTC/USDT'
TIMEFRAME = '15m'
SINCE_STR = '2023-01-01 00:00:00'

def fetch_btc_data():
    print(f"Initializing Binance Futures connection...")
    exchange = ccxt.binance({
        'options': {
            'defaultType': 'future',  # Use futures market
        },
        'enableRateLimit': True,
    })

    # Convert start time to timestamp
    since = exchange.parse8601(SINCE_STR)
    
    all_ohlcv = []
    
    print(f"Fetching {TIMEFRAME} OHLCV for {SYMBOL} since {SINCE_STR}...")
    
    while True:
        try:
            # Fetch OHLCV
            ohlcv = exchange.fetch_ohlcv(SYMBOL, timeframe=TIMEFRAME, since=since, limit=1000)
            
            if not ohlcv:
                break
            
            all_ohlcv.extend(ohlcv)
            
            # Update 'since' to the timestamp of the last candle + 1 timeframe duration
            # But fetch_ohlcv returns candles starting >= since. 
            # So we can just use the last timestamp + 1ms.
            last_timestamp = ohlcv[-1][0]
            since = last_timestamp + 1
            
            # Progress indicator
            last_date = datetime.fromtimestamp(last_timestamp / 1000)
            print(f"Fetched up to {last_date} (Total: {len(all_ohlcv)})")
            
            # Break if we reached near current time
            if last_timestamp >= exchange.milliseconds() - 15 * 60 * 1000:
                break
                
            # Rate limit is handled by enableRateLimit=True, but a small sleep is good practice
            # time.sleep(0.1) 
            
        except Exception as e:
            print(f"Error fetching data: {e}")
            time.sleep(5) # Wait and retry on error
            continue

    if not all_ohlcv:
        print("No data fetched.")
        return

    # Convert to DataFrame
    df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    
    # Rename for consistency with other scripts if needed, or keep as is
    # We'll keep standard OHLCV names but ensure timestamp is readable
    
    # Save OHLCV to CSV
    df = pd.DataFrame(all_ohlcv, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
    df['timestamp'] = pd.to_datetime(df['timestamp'], unit='ms')
    df.to_csv(DATA_FILE, index=False)
    print(f"Saved {len(df)} records to {DATA_FILE}")

    print("Skipping Open Interest fetch due to API limitations for historical data.")
    # OI fetching logic removed to avoid errors.

    # Fetch Funding Rate
    print(f"Fetching Funding Rate for {SYMBOL}...")
    all_funding = []
    since = exchange.parse8601(SINCE_STR)
    
    while True:
        try:
            # Binance funding rate history
            funding_data = exchange.fetch_funding_rate_history(SYMBOL, since=since, limit=1000)
            
            if not funding_data:
                break
            
            all_funding.extend(funding_data)
            
            last_timestamp = funding_data[-1]['timestamp']
            since = last_timestamp + 1
            
            last_date = datetime.fromtimestamp(last_timestamp / 1000)
            print(f"Fetched Funding up to {last_date} (Total: {len(all_funding)})")
            
            if last_timestamp >= exchange.milliseconds() - 8 * 60 * 60 * 1000: # 8 hours buffer
                break
                
            time.sleep(0.5)
            
        except Exception as e:
            print(f"Error fetching Funding Rate: {e}")
            if "not supported" in str(e).lower():
                break
            time.sleep(5)
            continue

    if all_funding:
        # Funding data structure: {'symbol': 'BTC/USDT', 'timestamp': 123..., 'fundingRate': 0.0001, ...}
        funding_df = pd.DataFrame(all_funding)
        if 'fundingRate' in funding_df.columns and 'timestamp' in funding_df.columns:
            funding_df = funding_df[['timestamp', 'fundingRate']]
            funding_df['timestamp'] = pd.to_datetime(funding_df['timestamp'], unit='ms')
            funding_df.to_csv("btc_funding_data.csv", index=False)
            print(f"Saved {len(funding_df)} Funding records to btc_funding_data.csv")
    else:
        print("No Funding Rate data fetched.")

    # Fetch 5m OHLCV
    print(f"Fetching 5m OHLCV for {SYMBOL}...")
    all_ohlcv_5m = []
    since = exchange.parse8601(SINCE_STR)
    
    while True:
        try:
            ohlcv = exchange.fetch_ohlcv(SYMBOL, timeframe='5m', since=since, limit=1000)
            if not ohlcv:
                break
            
            all_ohlcv_5m.extend(ohlcv)
            last_timestamp = ohlcv[-1][0]
            since = last_timestamp + 1
            
            last_date = datetime.fromtimestamp(last_timestamp / 1000)
            print(f"Fetched 5m up to {last_date} (Total: {len(all_ohlcv_5m)})")
            
            if last_timestamp >= exchange.milliseconds() - 5 * 60 * 1000:
                break
                
            time.sleep(0.1) # Rate limit
            
        except Exception as e:
            print(f"Error fetching 5m OHLCV: {e}")
            time.sleep(5)
            continue
            
    if all_ohlcv_5m:
        df_5m = pd.DataFrame(all_ohlcv_5m, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
        df_5m['timestamp'] = pd.to_datetime(df_5m['timestamp'], unit='ms')
        df_5m.to_csv("btc_data_5m.csv", index=False)
        print(f"Saved {len(df_5m)} records to btc_data_5m.csv")

if __name__ == "__main__":
    fetch_btc_data()
