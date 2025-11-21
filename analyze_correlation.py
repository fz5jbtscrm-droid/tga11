import pandas as pd
import numpy as np

TGA_FILE = "tga_data.csv"
BTC_FILE = "btc_data_15m.csv"

def analyze_correlation():
    """
    Analyzes correlation between TGA and BTC.
    Resamples 15m BTC data to daily for correlation.
    """
    # Load data
    try:
        tga_df = pd.read_csv(TGA_FILE)
        btc_df = pd.read_csv(BTC_FILE)
    except FileNotFoundError:
        print("Data files not found. Please run fetch scripts first.")
        return None

    # Convert dates
    tga_df['record_date'] = pd.to_datetime(tga_df['record_date'])
    btc_df['timestamp'] = pd.to_datetime(btc_df['timestamp'])

    # Resample BTC data to Daily
    # TGA data is usually released around 16:00 EST (21:00 UTC).
    # We want the BTC price at that time to see the immediate reaction or correlation.
    # Or we can just take the daily close (UTC midnight) which is standard.
    # Let's stick to UTC midnight close for simplicity first, as TGA date is just YYYY-MM-DD.
    
    btc_df.set_index('timestamp', inplace=True)
    btc_daily = btc_df['close'].resample('D').last().reset_index()
    btc_daily.rename(columns={'timestamp': 'record_date', 'close': 'btc_price'}, inplace=True)
    
    # Ensure record_date is just date part for merging
    btc_daily['record_date'] = btc_daily['record_date'].dt.normalize()

    # Merge on date
    merged_df = pd.merge(tga_df, btc_daily, on='record_date', how='inner')
    
    if merged_df.empty:
        print("No overlapping dates found.")
        return None

    # Calculate daily percentage changes
    merged_df['tga_change_pct'] = merged_df['close_balance'].pct_change() * 100
    merged_df['btc_change_pct'] = merged_df['btc_price'].pct_change() * 100

    # Rolling correlation (30 days)
    merged_df['rolling_corr_30d'] = merged_df['tga_change_pct'].rolling(window=30).corr(merged_df['btc_change_pct'])
    
    # Rolling correlation (90 days)
    merged_df['rolling_corr_90d'] = merged_df['tga_change_pct'].rolling(window=90).corr(merged_df['btc_change_pct'])

    return merged_df

if __name__ == "__main__":
    df = analyze_correlation()
    if df is not None:
        print(df.tail())
        print("\nOverall Correlation (Daily Change):")
        print(df[['tga_change_pct', 'btc_change_pct']].corr())
