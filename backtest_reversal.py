import pandas as pd
import numpy as np

DATA_FILE = "btc_data_5m.csv"
RISK_INDEX_FILE = "risk_index.csv"
OUTPUT_FILE = "reversal_backtest_results.csv"

# Parameters
SIGMA_WINDOW = 288 * 30 # 30 days (288 5m bars per day)
SIGMA_THRESHOLD = 2.0
ATR_WINDOW = 14
RISK_REWARD = 1.5
STOP_LOSS_ATR = 2.0
TIME_EXIT_BARS = 48 # 4 hours
JUMP_FILTER_RATIO = 3.0 # Current Range / Avg Range > 3.0 => Skip

# Fees
TAKER_FEE = 0.000383
MAKER_FEE = 0.000128

def calculate_features(df):
    df['log_ret'] = np.log(df['close'] / df['close'].shift(1))
    
    # Rolling Std Dev (Sigma)
    df['sigma'] = df['log_ret'].rolling(window=SIGMA_WINDOW).std()
    
    # ATR
    df['tr'] = np.maximum(
        df['high'] - df['low'],
        np.maximum(
            abs(df['high'] - df['close'].shift(1)),
            abs(df['low'] - df['close'].shift(1))
        )
    )
    df['atr'] = df['tr'].rolling(window=ATR_WINDOW).mean()
    
    # Jump Filter: Range Ratio
    # Current Range / Avg Range (1h = 12 bars)
    df['range'] = df['high'] - df['low']
    df['avg_range_1h'] = df['range'].rolling(window=12).mean()
    df['range_ratio'] = df['range'] / df['avg_range_1h'].shift(1) 
    
    return df

def load_risk_index(df_5m):
    try:
        risk_df = pd.read_csv(RISK_INDEX_FILE)
        risk_df['record_date'] = pd.to_datetime(risk_df['record_date']).dt.normalize()
        
        df_5m['date'] = df_5m['timestamp'].dt.normalize()
        merged = pd.merge(df_5m, risk_df[['record_date', 'Total_Score']], left_on='date', right_on='record_date', how='left')
        merged['Total_Score'] = merged['Total_Score'].ffill()
        
        return merged
    except FileNotFoundError:
        print("Risk Index file not found. Proceeding without filter.")
        df_5m['Total_Score'] = 0
        return df_5m

# Refactored Backtest Function with Score Tracking
def backtest_strategy_v2(df):
    trades = []
    position = 0
    entry_price = 0
    stop_loss = 0
    take_profit = 0
    entry_time = None
    entry_index = 0
    entry_score = 0
    
    start_idx = max(SIGMA_WINDOW, ATR_WINDOW) + 1
    
    for i in range(start_idx, len(df)):
        row = df.iloc[i]
        prev_row = df.iloc[i-1]
        
        if position != 0:
            exit_reason = None
            exit_fee_rate = TAKER_FEE # Default to Taker (Time/SL)
            
            if i - entry_index >= TIME_EXIT_BARS:
                exit_reason = 'Time'
                exit_price = row['close']
                exit_fee_rate = TAKER_FEE
            elif position == 1:
                if row['low'] <= stop_loss:
                    exit_reason = 'SL'
                    exit_price = stop_loss
                    exit_fee_rate = TAKER_FEE
                elif row['high'] >= take_profit:
                    exit_reason = 'TP'
                    exit_price = take_profit
                    exit_fee_rate = MAKER_FEE
            elif position == -1:
                if row['high'] >= stop_loss:
                    exit_reason = 'SL'
                    exit_price = stop_loss
                    exit_fee_rate = TAKER_FEE
                elif row['low'] <= take_profit:
                    exit_reason = 'TP'
                    exit_price = take_profit
                    exit_fee_rate = MAKER_FEE
            
            if exit_reason:
                # Calculate Net PnL
                # Gross Return
                gross_pnl = (exit_price - entry_price) / entry_price * position
                
                # Fees (as % of Entry Capital)
                # Entry Fee = TAKER_FEE
                # Exit Fee = Exit Value * exit_fee_rate / Entry Value = (Exit Price / Entry Price) * exit_fee_rate
                
                entry_fee_cost = TAKER_FEE
                exit_fee_cost = (exit_price / entry_price) * exit_fee_rate
                
                net_pnl = gross_pnl - entry_fee_cost - exit_fee_cost
                
                trades.append({
                    'entry_time': entry_time,
                    'exit_time': row['timestamp'],
                    'type': 'Long' if position == 1 else 'Short',
                    'entry_price': entry_price,
                    'exit_price': exit_price,
                    'pnl': net_pnl, # Net PnL
                    'gross_pnl': gross_pnl,
                    'reason': exit_reason,
                    'entry_score': entry_score
                })
                position = 0
                continue

        if position == 0:
            if row['range_ratio'] > JUMP_FILTER_RATIO:
                continue
            
            score = row.get('Total_Score', 0)
            
            prev_extreme_low = prev_row['log_ret'] < -1 * SIGMA_THRESHOLD * prev_row['sigma']
            prev_extreme_high = prev_row['log_ret'] > SIGMA_THRESHOLD * prev_row['sigma']
            prev_jump = prev_row['range_ratio'] > JUMP_FILTER_RATIO
            
            if prev_extreme_low and not prev_jump:
                if row['close'] > prev_row['high']:
                    position = 1
                    entry_price = row['close']
                    entry_time = row['timestamp']
                    entry_index = i
                    stop_loss = row['low'] - STOP_LOSS_ATR * row['atr']
                    take_profit = entry_price + (entry_price - stop_loss) * RISK_REWARD
                    entry_score = score
                    continue

            if prev_extreme_high and not prev_jump:
                if row['close'] < prev_row['low']:
                    position = -1
                    entry_price = row['close']
                    entry_time = row['timestamp']
                    entry_index = i
                    stop_loss = row['high'] + STOP_LOSS_ATR * row['atr']
                    take_profit = entry_price - (stop_loss - entry_price) * RISK_REWARD
                    entry_score = score
                    continue
                    
    return pd.DataFrame(trades)

# Refined Backtest Function (2-Stage TP + Timeout)
def backtest_strategy_refined(df):
    trades = []
    
    # Parameters based on Calibration
    SL_PCT = 0.020       # -2.0%
    TP1_PCT = 0.013      # +1.3%
    TP2_PCT = 0.026      # +2.6% (p75)
    TIMEOUT_BARS = 24    # 2 hours
    TIMEOUT_MFE_TH = 0.005 # +0.5%
    
    # State
    position = 0 # 0, 1, -1
    entry_price = 0
    entry_time = None
    entry_index = 0
    entry_score = 0
    
    current_size = 0.0 # 1.0 -> 0.5 -> 0.0
    tp1_hit = False
    
    mfe = 0
    
    start_idx = max(SIGMA_WINDOW, ATR_WINDOW) + 1
    
    for i in range(start_idx, len(df)):
        row = df.iloc[i]
        prev_row = df.iloc[i-1]
        
        if position != 0:
            # Update MFE
            if position == 1:
                current_mfe = (row['high'] - entry_price) / entry_price
            else:
                current_mfe = (entry_price - row['low']) / entry_price
            mfe = max(mfe, current_mfe)
            
            # Check Exits
            events = [] # List of (exit_type, price, size_fraction)
            
            # 1. SL (Check Low/High)
            sl_price = entry_price * (1 - SL_PCT) if position == 1 else entry_price * (1 + SL_PCT)
            sl_hit = False
            if position == 1 and row['low'] <= sl_price:
                sl_hit = True
            elif position == -1 and row['high'] >= sl_price:
                sl_hit = True
            
            if sl_hit:
                events.append(('SL', sl_price, current_size))
                current_size = 0
            
            # 2. TP1 (Check High/Low) - Only if not SL hit (or assume SL hit first? Conservative: SL first)
            elif not tp1_hit:
                tp1_price = entry_price * (1 + TP1_PCT) if position == 1 else entry_price * (1 - TP1_PCT)
                tp1_trigger = False
                if position == 1 and row['high'] >= tp1_price:
                    tp1_trigger = True
                elif position == -1 and row['low'] <= tp1_price:
                    tp1_trigger = True
                
                if tp1_trigger:
                    events.append(('TP1', tp1_price, 0.5)) # Close 50%
                    current_size -= 0.5
                    tp1_hit = True
            
            # 3. TP2 (Check High/Low) - Only if TP1 hit (or if price moves straight to TP2?)
            # If TP1 was just hit, check if we also hit TP2 in same bar?
            # Conservative: One exit per bar? No, big candle can hit both.
            # Let's assume if TP1 hit, we check TP2.
            if current_size > 0:
                tp2_price = entry_price * (1 + TP2_PCT) if position == 1 else entry_price * (1 - TP2_PCT)
                tp2_trigger = False
                if position == 1 and row['high'] >= tp2_price:
                    tp2_trigger = True
                elif position == -1 and row['low'] <= tp2_price:
                    tp2_trigger = True
                
                if tp2_trigger:
                    events.append(('TP2', tp2_price, current_size)) # Close Remainder
                    current_size = 0

            # 4. Timeout
            if current_size > 0 and (i - entry_index >= TIMEOUT_BARS):
                # Check MFE condition
                if mfe < TIMEOUT_MFE_TH:
                    events.append(('Timeout', row['close'], current_size))
                    current_size = 0
            
            # Process Events
            for evt_type, price, size in events:
                # Calculate PnL
                gross_pnl = (price - entry_price) / entry_price * position
                
                # Fees
                # Entry Fee: Already paid? We should allocate entry fee proportionally?
                # Or just calculate Net PnL for this chunk.
                # Entry Fee = TAKER_FEE * size
                # Exit Fee: 
                # TP1/TP2 = Maker (Limit order assumed? Or Taker?)
                # User said: TP = Maker. SL/Time = Taker.
                
                if 'TP' in evt_type:
                    exit_fee_rate = MAKER_FEE
                else:
                    exit_fee_rate = TAKER_FEE
                
                # Net PnL for this chunk
                # PnL = (Exit - Entry) / Entry * Size
                # Fee = (Entry * Taker + Exit * Rate) * Size / Entry_Capital?
                # Let's simplify: PnL % on the chunk size.
                
                chunk_gross_pnl = gross_pnl # % return
                
                # Fee costs in % terms
                entry_fee_cost = TAKER_FEE
                exit_fee_cost = (price / entry_price) * exit_fee_rate
                
                chunk_net_pnl = chunk_gross_pnl - entry_fee_cost - exit_fee_cost
                
                # We record 'pnl' as the return on the *chunk*.
                # But to aggregate trade PnL, we need to weight it?
                # App expects 'pnl' per trade row.
                # If we split a trade into multiple rows, it might confuse the "Trade Count".
                # Better to aggregate into one Trade Record?
                # Or just log as separate executions with same Entry Time.
                
                trades.append({
                    'entry_time': entry_time,
                    'exit_time': row['timestamp'],
                    'type': 'Long' if position == 1 else 'Short',
                    'entry_price': entry_price,
                    'exit_price': price,
                    'pnl': chunk_net_pnl * size, # Weighted PnL contribution to total capital?
                    # Wait, if I have 1.0 size, and close 0.5 at +1% and 0.5 at +2%.
                    # Total return = 0.5*1% + 0.5*2% = 1.5%.
                    # If I log two rows:
                    # Row 1: pnl = 1% (but size 0.5?)
                    # If app sums 'pnl', it assumes each row is a full trade.
                    # I should log 'size' and 'weighted_pnl'.
                    # Let's adjust app later. For now, let's log 'pnl' as weighted.
                    'gross_pnl': chunk_gross_pnl,
                    'reason': evt_type,
                    'entry_score': entry_score,
                    'size': size
                })
            
            if current_size <= 0:
                position = 0
                continue

        if position == 0:
            # Filter Logic (Risk Index)
            if row['range_ratio'] > JUMP_FILTER_RATIO:
                continue
            
            score = row.get('Total_Score', 0)
            
            prev_extreme_low = prev_row['log_ret'] < -1 * SIGMA_THRESHOLD * prev_row['sigma']
            prev_extreme_high = prev_row['log_ret'] > SIGMA_THRESHOLD * prev_row['sigma']
            prev_jump = prev_row['range_ratio'] > JUMP_FILTER_RATIO
            
            if prev_extreme_low and not prev_jump:
                if row['close'] > prev_row['high']:
                    if score >= -0.5:
                        position = 1
                        entry_price = row['close']
                        entry_time = row['timestamp']
                        entry_index = i
                        entry_score = score
                        current_size = 1.0
                        tp1_hit = False
                        mfe = 0
                    continue

            if prev_extreme_high and not prev_jump:
                if row['close'] < prev_row['low']:
                    if score <= 0.5:
                        position = -1
                        entry_price = row['close']
                        entry_time = row['timestamp']
                        entry_index = i
                        entry_score = score
                        current_size = 1.0
                        tp1_hit = False
                        mfe = 0
                    continue
                    
    return pd.DataFrame(trades)

def run_calibration():
    # ... (Existing code)
    pass

def run_refined_backtest():
    print("Running Refined Backtest (2-Stage TP + Timeout)...")
    try:
        df = pd.read_csv(DATA_FILE)
        df['timestamp'] = pd.to_datetime(df['timestamp'])
    except FileNotFoundError:
        print(f"Data file {DATA_FILE} not found.")
        return

    df = calculate_features(df)
    df = load_risk_index(df)
    
    trades = backtest_strategy_refined(df)
    
    if not trades.empty:
        trades.to_csv("reversal_backtest_refined.csv", index=False)
        print(f"Refined Backtest Complete. Trade Executions: {len(trades)}")
        print(f"Total Weighted Return: {trades['pnl'].sum():.2%}")
    else:
        print("No trades generated.")

if __name__ == "__main__":
    # run_backtest()
    # run_calibration()
    run_refined_backtest()
