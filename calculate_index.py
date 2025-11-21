import pandas as pd
import numpy as np

# File Paths
TGA_FILE = "tga_data.csv"
FRED_FILE = "fred_data.csv"
BTC_FILE = "btc_data_15m.csv"
CRYPTO_MACRO_FILE = "crypto_macro_data.csv"
FUNDING_FILE = "btc_funding_data.csv"
OUTPUT_FILE = "risk_index.csv"

def calculate_zscore(series, window=365):
    """Calculates rolling z-score."""
    roll = series.rolling(window=window, min_periods=30)
    mean = roll.mean()
    std = roll.std()
    z = (series - mean) / (std + 1e-8) # Avoid division by zero
    return z

def calculate_index():
    print("Calculating Liquidity & Risk Index...")
    
    # 1. Load Data
    try:
        tga = pd.read_csv(TGA_FILE)
        fred = pd.read_csv(FRED_FILE)
        btc = pd.read_csv(BTC_FILE)
        macro = pd.read_csv(CRYPTO_MACRO_FILE)
        funding = pd.read_csv(FUNDING_FILE)
    except FileNotFoundError as e:
        print(f"Error loading data: {e}")
        return None

    # 2. Preprocess Dates
    for df in [tga, fred, macro]:
        df['record_date'] = pd.to_datetime(df['record_date']).dt.normalize()
        
    btc['timestamp'] = pd.to_datetime(btc['timestamp'])
    funding['timestamp'] = pd.to_datetime(funding['timestamp'])
    
    # Resample BTC to Daily
    btc_daily = btc.set_index('timestamp')['close'].resample('D').last().reset_index()
    btc_daily.rename(columns={'timestamp': 'record_date', 'close': 'btc_price'}, inplace=True)
    btc_daily['record_date'] = btc_daily['record_date'].dt.normalize()
    
    # Resample Funding to Daily (Sum of rates)
    # Funding is usually every 8h. Summing gives daily cost.
    funding_daily = funding.set_index('timestamp')['fundingRate'].resample('D').sum().reset_index()
    funding_daily.rename(columns={'timestamp': 'record_date', 'funding_daily_sum': 'fundingRate'}, inplace=True)
    funding_daily['record_date'] = funding_daily['record_date'].dt.normalize()

    # 3. Merge All Data
    # Base is TGA or FRED (Macro data usually dictates the timeline)
    # Let's use outer join to keep all days, then ffill
    
    merged = pd.merge(fred, tga, on='record_date', how='outer')
    merged = pd.merge(merged, macro, on='record_date', how='outer')
    merged = pd.merge(merged, btc_daily, on='record_date', how='outer')
    merged = pd.merge(merged, funding_daily, on='record_date', how='outer')
    
    merged = merged.sort_values('record_date')
    merged = merged.ffill() # Forward fill gaps
    merged = merged.dropna(subset=['btc_price']) # We need BTC price at least
    
    # 4. Feature Engineering
    
    # --- A. Macro Liquidity ---
    # Feature 1: Fed Net Liquidity Δ7d
    # Net Liquidity = WALCL - TGA - RRP (RRP is in Billions in FRED usually, but let's check unit. 
    # In fetch_fred.py we fetched RRPONTSYD. FRED says Billions. WALCL is Millions. TGA is Millions.
    # So RRP * 1000.
    merged['RRP_Millions'] = merged['RRPONTSYD'] * 1000
    merged['Net_Liquidity'] = merged['WALCL'] - merged['close_balance'] - merged['RRP_Millions']
    merged['Net_Liquidity_7d_Change'] = merged['Net_Liquidity'].pct_change(periods=7)
    merged['F1'] = merged['Net_Liquidity_7d_Change'] # Raw value or z-score? Spec says "Δ7d". Let's use raw for now, or normalize later if needed.
    
    # Feature 2: DXY z-score (Inverted)
    # Log DXY
    merged['log_dxy'] = np.log(merged['DXY'])
    merged['F2'] = -1 * calculate_zscore(merged['log_dxy'])
    
    # Feature 3: VIX z-score (Inverted)
    merged['F3'] = -1 * calculate_zscore(merged['VIX'])
    
    # --- B. Crypto Dollar Liquidity ---
    # Feature 4: Total Stablecoin Supply Δ7d
    merged['F4'] = merged['total_stable_supply'].pct_change(periods=7)
    
    # Feature 5: Stables on Exchanges (Skipped/Proxy)
    # Proxy: None for now. Set to 0.
    merged['F5'] = 0
    
    # Feature 6: Stablecoin Borrow Utilization z-score
    # We have 'aave_usdt_supply_apy' as proxy.
    merged['F6'] = calculate_zscore(merged['aave_usdt_supply_apy'])
    
    # --- C. Crypto Risk / Positioning ---
    # Feature 7: BTC Perp OI / BTC MCap z-score
    # We don't have OI history (API limit).
    # Proxy: Use Funding Rate as a proxy for "Overheating"? 
    # Or skip? Spec says "Binance Futures OI" as proxy.
    # Since we failed to fetch historical OI, we will skip F7 or use 0.
    # Wait, we can try to fetch recent OI, but for backtest we need history.
    # Let's use 0 for now.
    merged['F7'] = 0
    
    # Feature 8: BTC Perp Funding 7d Cum z-score
    merged['funding_7d_cum'] = merged['fundingRate'].rolling(window=7).sum()
    merged['F8'] = calculate_zscore(merged['funding_7d_cum'])
    
    # Feature 9: BTC ETF Net Flows / MCap z-score
    # Proxy: ETF Volume z-score.
    # Volume is in 'etf_volume'.
    merged['F9'] = calculate_zscore(merged['etf_volume'])
    
    # Feature 10: Liquidation Imbalance
    # Skipped for now.
    merged['F10'] = 0

    # 5. Scoring
    # Normalize F1 and F4 (changes) to z-scores for averaging?
    # Spec says: "Feature is principally already sign-adjusted / standardized".
    # F1 and F4 are pct changes. Mixing them with z-scores (F2, F3) might be unbalanced.
    # Let's z-score F1 and F4 too.
    merged['F1_z'] = calculate_zscore(merged['F1'])
    merged['F4_z'] = calculate_zscore(merged['F4'])
    
    # Macro Score (F1, F2, F3)
    # F1 is change. F2, F3 are inverted z-scores (Risk On = Positive).
    # Net Liq Increase = Risk On. So F1 should be positive.
    merged['Macro_Liq_Score'] = merged[['F1_z', 'F2', 'F3']].mean(axis=1)
    
    # Crypto Dollar Score (F4, F5, F6)
    # F4 (Supply Increase) = Risk On.
    # F6 (High Borrow/APY) = High Demand = Risk On (or Overheating?).
    # Usually High Borrow = Bullish Sentiment.
    merged['Crypto_Dollar_Score'] = merged[['F4_z', 'F6']].mean(axis=1) # F5 is 0
    
    # Crypto Risk Score (F7, F8, F9, F10)
    # F7 (High Leverage) = Risk (Overheating). Spec says "Crypto Risk".
    # Usually High Risk Score means "Danger" -> "Defense".
    # But we want "Attack/Defense" intensity.
    # If Risk is High (Overheated), should we Attack or Defend?
    # Spec: "Risk Asset Tailwind vs Headwind".
    # If Market is Overheated (High OI, High Funding), it's often a Headwind (Correction Risk).
    # So High F7/F8 should be NEGATIVE for the Total Score?
    # Let's check Spec 5.7/5.8.
    # Spec doesn't explicitly say sign.
    # But usually:
    # High Liquidity = Good (Positive Score)
    # High Risk (Overheating) = Bad (Negative Score)
    # So we should probably INVERT F7, F8.
    # F9 (ETF Flow) = Inflow is Good. Positive.
    
    merged['F7_inv'] = -1 * merged['F7'] # 0
    merged['F8_inv'] = -1 * merged['F8'] # High Funding = Overheated = Bad
    merged['F9_z'] = merged['F9'] # High Volume/Flow = Good
    
    merged['Crypto_Risk_Score'] = merged[['F7_inv', 'F8_inv', 'F9_z']].mean(axis=1)
    
    # Total Score
    # Weights: 0.4, 0.3, 0.3
    merged['Total_Score'] = (
        0.4 * merged['Macro_Liq_Score'] +
        0.3 * merged['Crypto_Dollar_Score'] +
        0.3 * merged['Crypto_Risk_Score']
    )
    
    # 6. Risk Control (Max Net Exposure)
    # BaseRisk = 0.5, k = 0.5
    # MaxLong = Clip(Base * (1 + k * Score), 0.1, 1.0)
    base_risk = 0.5
    k = 0.5
    merged['Max_Net_Long'] = (base_risk * (1 + k * merged['Total_Score'])).clip(0.1, 1.0)
    
    # Save
    merged.to_csv(OUTPUT_FILE, index=False)
    print(f"Saved Risk Index to {OUTPUT_FILE}")
    print(merged[['record_date', 'Total_Score', 'Max_Net_Long']].tail())

if __name__ == "__main__":
    calculate_index()
