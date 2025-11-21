import pandas as pd
import numpy as np
from backtesting import Strategy
from backtesting.lib import crossover

class LiquidationContrarianStrategy(Strategy):
    # Parameters
    liquidation_z_threshold = 2.0  # Z-score threshold for significant liquidation
    lookback_period = 24 * 7       # Lookback for Z-score calculation (1 week)
    atr_period = 14
    tp_atr_multiplier = 2.0
    sl_atr_multiplier = 1.0
    
    def init(self):
        # Precompute indicators
        
        # 1. Liquidation Z-Score
        # We need to handle both long and short liquidations
        # Long Liquidation -> Price likely to bounce up (Oversold) -> Buy Signal
        # Short Liquidation -> Price likely to drop (Overbought) -> Sell Signal
        
        # Calculate rolling mean and std for liquidations
        self.long_liq_mean = self.I(lambda x: pd.Series(x).rolling(self.lookback_period).mean(), self.data.liquidation_long)
        self.long_liq_std = self.I(lambda x: pd.Series(x).rolling(self.lookback_period).std(), self.data.liquidation_long)
        
        self.short_liq_mean = self.I(lambda x: pd.Series(x).rolling(self.lookback_period).mean(), self.data.liquidation_short)
        self.short_liq_std = self.I(lambda x: pd.Series(x).rolling(self.lookback_period).std(), self.data.liquidation_short)
        
        # 2. Net Liquidity Change (3-day)
        # 3 days = 72 hours
        self.net_liq_change = self.I(lambda x: pd.Series(x).diff(72), self.data.NetLiquidity)
        
        # 3. ATR for TP/SL
        self.atr = self.I(self.calculate_atr, self.data.High, self.data.Low, self.data.Close, self.atr_period)
        
    def calculate_atr(self, high, low, close, period):
        high = pd.Series(high)
        low = pd.Series(low)
        close = pd.Series(close)
        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        return tr.rolling(period).mean()

    def next(self):
        # Current values
        current_long_liq = self.data.liquidation_long[-1]
        current_short_liq = self.data.liquidation_short[-1]
        
        # Z-Scores
        if self.long_liq_std[-1] > 0:
            z_long = (current_long_liq - self.long_liq_mean[-1]) / self.long_liq_std[-1]
        else:
            z_long = 0
            
        if self.short_liq_std[-1] > 0:
            z_short = (current_short_liq - self.short_liq_mean[-1]) / self.short_liq_std[-1]
        else:
            z_short = 0
            
        # Net Liquidity Filter
        net_liq_trend = self.net_liq_change[-1]
        
        # Entry Logic
        
        # LONG Signal:
        if z_long > self.liquidation_z_threshold and net_liq_trend > 0:
            # print(f"LONG SIGNAL: Z={z_long:.2f}, NetLiq={net_liq_trend:.2f}")
            if not self.position.is_long:
                if self.position.is_short:
                    self.position.close()
                
                entry_price = self.data.Close[-1]
                atr = self.atr[-1]
                sl = entry_price - (atr * self.sl_atr_multiplier)
                tp = entry_price + (atr * self.tp_atr_multiplier)
                
                # print(f"BUY: Price={entry_price}, SL={sl}, TP={tp}")
                self.buy(sl=sl, tp=tp, size=0.95)
                
        # SHORT Signal:
        elif z_short > self.liquidation_z_threshold and net_liq_trend < 0:
            # print(f"SHORT SIGNAL: Z={z_short:.2f}, NetLiq={net_liq_trend:.2f}")
            if not self.position.is_short:
                if self.position.is_long:
                    self.position.close()
                    
                entry_price = self.data.Close[-1]
                atr = self.atr[-1]
                sl = entry_price + (atr * self.sl_atr_multiplier)
                tp = entry_price - (atr * self.tp_atr_multiplier)
                
                # print(f"SELL: Price={entry_price}, SL={sl}, TP={tp}")
                self.sell(sl=sl, tp=tp, size=0.95)

