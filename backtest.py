from backtesting import Backtest
from data_loader import prepare_dataset
from strategy import LiquidationContrarianStrategy
import pandas as pd

def run_backtest():
    # 1. Load Data
    print("Loading data...")
    # Fetching 2 years of data for a good sample
    df = prepare_dataset(start_date="2024-01-01")
    
    # Rename columns to match backtesting.py requirements
    # backtesting.py expects: Open, High, Low, Close, Volume
    # Our df has MultiIndex columns from yfinance: (Price, Ticker)
    # We need to flatten and rename
    
    # Check column structure
    print("Columns before cleanup:", df.columns)
    
    # Flatten columns if they are tuples (from MultiIndex)
    new_columns = []
    for col in df.columns:
        if isinstance(col, tuple):
            new_columns.append(col[0])
        else:
            new_columns.append(col)
    df.columns = new_columns

    # Ensure required columns exist
    required_cols = ["Open", "High", "Low", "Close", "Volume"]
    for col in required_cols:
        if col not in df.columns:
            # Try to find case-insensitive match
            for existing_col in df.columns:
                if isinstance(existing_col, str) and existing_col.lower() == col.lower():
                    df.rename(columns={existing_col: col}, inplace=True)
                    break
    
    # 2. Run Backtest
    print("Running backtest...")
    bt = Backtest(df, LiquidationContrarianStrategy, cash=1000000, commission=.001, exclusive_orders=True)
    stats = bt.run()
    
    print("\n--- Backtest Results ---")
    print(stats)
    
    # 3. Plot (Optional, saves to HTML)
    # bt.plot(filename="backtest_plot.html", open_browser=False)
    print("\nBacktest complete.")

if __name__ == "__main__":
    run_backtest()
