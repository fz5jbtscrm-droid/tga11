import ccxt
import pandas as pd
import pandas_datareader.data as web
import numpy as np
from datetime import datetime, timedelta
import time

def fetch_btc_data_ccxt(start_date: str, end_date: str = None, timeframe: str = "1h") -> pd.DataFrame:
    """
    Fetches BTC/USDT OHLCV data from Binance Futures via CCXT.
    """
    print(f"Fetching BTC data from Binance Futures ({start_date})...")
    exchange = ccxt.binanceusdm()
    
    # Convert dates to timestamps (ms)
    since = exchange.parse8601(f"{start_date}T00:00:00Z")
    if end_date:
        end_ts = exchange.parse8601(f"{end_date}T00:00:00Z")
    else:
        end_ts = exchange.milliseconds()
        
    all_ohlcv = []
    while since < end_ts:
        try:
            ohlcv = exchange.fetch_ohlcv("BTC/USDT", timeframe, since, limit=1000)
            if not ohlcv:
                break
            
            all_ohlcv.extend(ohlcv)
            since = ohlcv[-1][0] + 1 # Move to next timestamp
            
            # Rate limit sleep
            time.sleep(exchange.rateLimit / 1000)
            
            if since >= end_ts:
                break
                
        except Exception as e:
            print(f"Error fetching OHLCV: {e}")
            break
            
    df = pd.DataFrame(all_ohlcv, columns=["timestamp", "Open", "High", "Low", "Close", "Volume"])
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
    df.set_index("timestamp", inplace=True)
    
    # Filter by end_date if needed
    if end_date:
        df = df[df.index <= end_date]
        
    return df

def fetch_liquidation_data_ccxt(start_date: str, end_date: str = None) -> pd.DataFrame:
    """
    Fetches Liquidation Orders (Force Orders) from Binance Futures via CCXT.
    Note: This can be slow for long time ranges.
    """
    print(f"Fetching Liquidation data from Binance Futures ({start_date})...")
    exchange = ccxt.binanceusdm()
    exchange.load_markets()
    
    since = exchange.parse8601(f"{start_date}T00:00:00Z")
    if end_date:
        end_ts = exchange.parse8601(f"{end_date}T00:00:00Z")
    else:
        end_ts = exchange.milliseconds()
        
    all_liquidations = []
    
    # Binance forceOrders endpoint usually returns recent data or allows time range.
    # CCXT method: fetch_liquidations or fetch_force_orders
    # We need to paginate carefully.
    
    current_start = since
    # Fetch in 24h chunks to avoid timeouts/limits if possible, or just loop
    # Binance limit is usually 100-1000 items per call.
    
    while current_start < end_ts:
        try:
            # Binance Futures API: GET /fapi/v1/allForceOrders
            # Params: symbol, startTime, endTime, limit
            # CCXT Implicit API: fapiPublicGetAllForceOrders
            
            params = {
                'symbol': 'BTCUSDT',
                'startTime': current_start,
                'limit': 1000
            }
            
            # Use manual request to bypass missing implicit method
            # Endpoint: /fapi/v1/allForceOrders
            # CCXT api: 'fapiPublic'
            orders = exchange.request('allForceOrders', api='fapiPublic', method='GET', params=params)
            
            if not orders:
                current_start += 3600 * 1000 # Advance 1 hour
                continue
            
            all_liquidations.extend(orders)
            
            # Update current_start to the last order timestamp + 1
            last_ts = orders[-1]['time'] # Note: 'time' in raw response, not 'timestamp'
            if last_ts <= current_start:
                 current_start += 1000 
            else:
                current_start = last_ts + 1
                
            if current_start >= end_ts:
                break
                
            time.sleep(0.5) 
            
        except Exception as e:
            print(f"Error fetching liquidations: {e}")
            current_start += 3600 * 1000 
            
    # Process data
    data = []
    for order in all_liquidations:
        ts = order['time']
        # Raw response: 'executedQty', 'price', 'side'
        # side: 'SELL' (Long Liq), 'BUY' (Short Liq)
        amount = float(order['executedQty']) * float(order['price']) 
        side = order['side'] 
        
        data.append({
            'timestamp': ts,
            'amount': amount,
            'side': side
        })
        
    df = pd.DataFrame(data)
    if df.empty:
        print("Warning: No liquidation data fetched.")
        return pd.DataFrame(columns=["liquidation_long", "liquidation_short"])
        
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
    df.set_index("timestamp", inplace=True)
    
    # Resample to 1H
    # side='SELL' -> Long Liquidation
    # side='BUY' -> Short Liquidation
    
    long_liqs = df[df['side'] == 'SELL']['amount'].resample('1h').sum()
    short_liqs = df[df['side'] == 'BUY']['amount'].resample('1h').sum()
    
    res = pd.DataFrame({
        'liquidation_long': long_liqs,
        'liquidation_short': short_liqs
    })
    
    res.fillna(0, inplace=True)
    return res

def fetch_fed_net_liquidity(start_date: str, end_date: str = None) -> pd.DataFrame:
    """
    Fetches Fed Net Liquidity components from FRED.
    """
    print("Fetching Fed Net Liquidity data from FRED...")
    start = pd.to_datetime(start_date)
    if end_date:
        end = pd.to_datetime(end_date)
    else:
        end = datetime.now()

    try:
        walcl = web.DataReader("WALCL", "fred", start, end)
        tga = web.DataReader("WTREGEN", "fred", start, end)
        rrp = web.DataReader("RRPONTSYD", "fred", start, end)
        
        df = pd.concat([walcl, tga, rrp], axis=1)
        df.columns = ["TotalAssets", "TGA", "RRP"]
        df = df.ffill()
        
        # WALCL/TGA in Millions, RRP in Billions
        df["NetLiquidity"] = df["TotalAssets"] - df["TGA"] - (df["RRP"] * 1000)
        
        if df.index.tz is not None:
            df.index = df.index.tz_convert(None)
            
        return df[["NetLiquidity"]]
        
    except Exception as e:
        print(f"Error fetching FRED data: {e}")
        # Fallback dummy
        dates = pd.date_range(start=start, end=end, freq="D")
        dummy = pd.DataFrame(index=dates)
        dummy["NetLiquidity"] = 6000000 + np.random.randn(len(dummy)).cumsum() * 10000
        return dummy

def prepare_dataset(start_date="2024-01-01", end_date=None):
    """
    Orchestrates the data loading and alignment.
    """
    # 1. Fetch BTC (CCXT)
    btc = fetch_btc_data_ccxt(start_date, end_date)
    
    # 2. Fetch Net Liquidity (FRED)
    net_liq = fetch_fed_net_liquidity(start_date, end_date)
    
    # 3. Fetch Liquidations (CCXT)
    # Note: Fetching 1 year of liquidations might take a while.
    # For testing, we might want to limit the range or warn the user.
    liq_data = fetch_liquidation_data_ccxt(start_date, end_date)
    
    # 4. Align all to BTC index
    # Reindex Net Liquidity
    aligned_net_liq = net_liq.reindex(btc.index, method="ffill")
    
    # Reindex Liquidations (fill missing with 0)
    aligned_liq = liq_data.reindex(btc.index, fill_value=0)
    
    # 5. Merge
    full_df = pd.concat([btc, aligned_net_liq, aligned_liq], axis=1)
    full_df.dropna(subset=["Close"], inplace=True) # Drop rows where we don't have price
    
    return full_df

if __name__ == "__main__":
    # Test run with a short duration to verify CCXT
    print("Testing data loader with short duration...")
    # Use a recent date to ensure liquidation data availability
    start_test = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    df = prepare_dataset(start_date=start_test)
    print(df.head())
    print(df.tail())
    print(f"Data shape: {df.shape}")
