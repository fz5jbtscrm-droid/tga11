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

if __name__ == "__main__":
    fetch_btc_data()
