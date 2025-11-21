import pandas as pd
import numpy as np

TGA_FILE = "tga_data.csv"
BTC_FILE = "btc_data_15m.csv"
FRED_FILE = "fred_data.csv"

def analyze_liquidity():
    """
    Analyzes Net Liquidity and backtests BTC strategy.
    Net Liquidity = WALCL (Fed Assets) - TGA - RRP
    """
    # Load data
    try:
        tga_df = pd.read_csv(TGA_FILE)
        btc_df = pd.read_csv(BTC_FILE)
        fred_df = pd.read_csv(FRED_FILE)
    except FileNotFoundError:
        print("Data files not found. Please run fetch scripts first.")
        return None

    # Convert dates
    tga_df['record_date'] = pd.to_datetime(tga_df['record_date'])
    fred_df['record_date'] = pd.to_datetime(fred_df['record_date'])
    btc_df['timestamp'] = pd.to_datetime(btc_df['timestamp'])

    # Resample BTC to daily (UTC midnight close)
    btc_df.set_index('timestamp', inplace=True)
    btc_daily = btc_df['close'].resample('D').last().reset_index()
    btc_daily.rename(columns={'timestamp': 'record_date', 'close': 'btc_price'}, inplace=True)
    btc_daily['record_date'] = btc_daily['record_date'].dt.normalize()

    # Merge all data
    # Merge TGA and FRED first
    merged_df = pd.merge(tga_df, fred_df, on='record_date', how='inner')
    # Merge with BTC
    merged_df = pd.merge(merged_df, btc_daily, on='record_date', how='inner')
    
    merged_df = merged_df.sort_values('record_date')

    # Calculate Net Liquidity
    # WALCL is in Millions (usually), TGA in Millions, RRP in Billions (need to check units!)
    # FRED WALCL: Millions of Dollars
    # FRED RRPONTSYD: Billions of Dollars -> Convert to Millions
    # TGA API: Millions of Dollars (checked in app.py, close_balance is in Millions)
    
    merged_df['RRP_Millions'] = merged_df['RRPONTSYD'] * 1000
    merged_df['Net_Liquidity'] = merged_df['WALCL'] - merged_df['close_balance'] - merged_df['RRP_Millions']

    # Calculate Liquidity Change (3-day rolling sum of daily change)
    merged_df['liq_change_1d'] = merged_df['Net_Liquidity'].diff()
    merged_df['liq_change_3d'] = merged_df['liq_change_1d'].rolling(window=3).sum()

    # Strategy Signal: Long if 3-day liquidity change is positive
    # Shift signal by 1 day to avoid lookahead bias (trade tomorrow based on today's signal)
    merged_df['signal'] = np.where(merged_df['liq_change_3d'] > 0, 1, 0)
    merged_df['signal_shifted'] = merged_df['signal'].shift(1)

    # Calculate BTC Returns
    merged_df['btc_return'] = merged_df['btc_price'].pct_change()
    
    # Strategy Returns
    merged_df['strategy_return'] = merged_df['signal_shifted'] * merged_df['btc_return']

    # Cumulative Returns
    merged_df['cum_btc_return'] = (1 + merged_df['btc_return']).cumprod()
    merged_df['cum_strategy_return'] = (1 + merged_df['strategy_return']).cumprod()

    return merged_df

if __name__ == "__main__":
    df = analyze_liquidity()
    if df is not None:
        print(df[['record_date', 'Net_Liquidity', 'liq_change_3d', 'signal', 'btc_return', 'strategy_return']].tail())
        
        total_btc_ret = df['cum_btc_return'].iloc[-1] - 1
        total_strat_ret = df['cum_strategy_return'].iloc[-1] - 1
        
        print(f"\nTotal BTC Return: {total_btc_ret:.2%}")
        print(f"Total Strategy Return: {total_strat_ret:.2%}")
