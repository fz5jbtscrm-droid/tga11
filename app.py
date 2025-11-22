import streamlit as st
import pandas as pd
import altair as alt

# Page config
st.set_page_config(
    page_title="TGA & BTC Analysis",
    page_icon="💰",
    layout="wide"
)

# Sidebar Navigation
page = st.sidebar.radio("Go to", ["TGA Balance", "BTC Correlation Analysis", "Net Liquidity Analysis", "Liquidity & Risk Index", "Reversal Strategy Backtest"])

# Load data
DATA_FILE = "tga_data.csv"
BTC_FILE = "btc_data.csv"
FRED_FILE = "fred_data.csv"

@st.cache_data
def load_data():
    try:
        df = pd.read_csv(DATA_FILE)
        df['record_date'] = pd.to_datetime(df['record_date'])
        return df
    except FileNotFoundError:
        return pd.DataFrame()

@st.cache_data
def load_btc_data():
    try:
        df = pd.read_csv(BTC_FILE)
        df['record_date'] = pd.to_datetime(df['record_date'])
        return df
    except FileNotFoundError:
        return pd.DataFrame()

if page == "TGA Balance":
    # Title
    st.title("🇺🇸 米国財務省一般会計 (TGA) 最終残高")
    st.markdown("データソース: [Fiscal Data Treasury](https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/operating-cash-balance)")

    df = load_data()

    if df.empty:
        st.warning("データが見つかりません。スクリプトを実行してデータを取得してください。")
    else:
        # Sort by date
        df = df.sort_values('record_date')
        
        # Get latest data
        latest_record = df.iloc[-1]
        latest_date = latest_record['record_date'].strftime('%Y-%m-%d')
        latest_balance = latest_record['close_balance']
        
        # Calculate change
        if len(df) > 1:
            prev_record = df.iloc[-2]
            prev_balance = prev_record['close_balance']
            change = latest_balance - prev_balance
            change_pct = (change / prev_balance) * 100
        else:
            change = 0
            change_pct = 0

        # Metrics
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric(
                label=f"最終残高 ({latest_date})",
                value=f"${latest_balance:,.0f} M",
                delta=f"${change:,.0f} M ({change_pct:.2f}%)"
            )

        # Chart
        st.subheader("最終残高の推移")
        
        # Date filter
        min_date = df['record_date'].min().date()
        max_date = df['record_date'].max().date()
        
        # Default to last 90 days if available
        default_start = max(min_date, max_date - pd.Timedelta(days=90))
        
        start_date, end_date = st.slider(
            "期間を選択",
            min_value=min_date,
            max_value=max_date,
            value=(default_start, max_date),
            format="YYYY-MM-DD"
        )
        
        filtered_df = df[(df['record_date'].dt.date >= start_date) & (df['record_date'].dt.date <= end_date)]

        chart = alt.Chart(filtered_df).mark_line(point=True).encode(
            x=alt.X('record_date', title='日付'),
            y=alt.Y('close_balance', title='最終残高 (百万ドル)'),
            tooltip=[
                alt.Tooltip('record_date', title='日付', format='%Y-%m-%d'),
                alt.Tooltip('close_balance', title='残高', format='$,.0f')
            ]
        ).properties(
            height=500
        ).interactive()

        st.altair_chart(chart, use_container_width=True)

        # Data Table
        with st.expander("生データを表示"):
            st.dataframe(filtered_df.sort_values('record_date', ascending=False))

elif page == "BTC Correlation Analysis":
    st.title("₿ TGA vs BTC 相関分析")
    
    tga_df = load_data()
    
    # Load BTC 15m data
    try:
        btc_df = pd.read_csv("btc_data_15m.csv")
        btc_df['timestamp'] = pd.to_datetime(btc_df['timestamp'])
    except FileNotFoundError:
        st.warning("BTCデータ (btc_data_15m.csv) が見つかりません。fetch_btc.py を実行してください。")
        btc_df = pd.DataFrame()

    # Load BTC OI data
    try:
        oi_df = pd.read_csv("btc_oi_15m.csv")
        oi_df['timestamp'] = pd.to_datetime(oi_df['timestamp'])
    except FileNotFoundError:
        oi_df = pd.DataFrame()
    
    if tga_df.empty or btc_df.empty:
        st.warning("データが不足しています。")
    else:
        # Resample BTC to daily for correlation
        btc_daily = btc_df.set_index('timestamp')['close'].resample('D').last().reset_index()
        btc_daily.rename(columns={'timestamp': 'record_date', 'close': 'btc_price'}, inplace=True)
        btc_daily['record_date'] = btc_daily['record_date'].dt.normalize()
        
        # Merge data
        merged_df = pd.merge(tga_df, btc_daily, on='record_date', how='inner').sort_values('record_date')
        
        # Calculate daily percentage changes
        merged_df['tga_change_pct'] = merged_df['close_balance'].pct_change() * 100
        merged_df['btc_change_pct'] = merged_df['btc_price'].pct_change() * 100
        
        # Rolling correlation
        merged_df['rolling_corr_30d'] = merged_df['tga_change_pct'].rolling(window=30).corr(merged_df['btc_change_pct'])
        merged_df['rolling_corr_90d'] = merged_df['tga_change_pct'].rolling(window=90).corr(merged_df['btc_change_pct'])

        # Date filter
        min_date = merged_df['record_date'].min().date()
        max_date = merged_df['record_date'].max().date()
        default_start = max(min_date, max_date - pd.Timedelta(days=365))

        start_date, end_date = st.slider(
            "期間を選択",
            min_value=min_date,
            max_value=max_date,
            value=(default_start, max_date),
            format="YYYY-MM-DD"
        )
        
        # Filter for Daily Charts
        filtered_daily = merged_df[(merged_df['record_date'].dt.date >= start_date) & (merged_df['record_date'].dt.date <= end_date)]

        # Dual Axis Chart (Daily)
        st.subheader("TGA残高とBTC価格の推移 (日足)")
        
        base = alt.Chart(filtered_daily).encode(x=alt.X('record_date', title='日付'))

        line_tga = base.mark_line(color='blue').encode(
            y=alt.Y('close_balance', title='TGA残高 (百万ドル)', axis=alt.Axis(titleColor='blue')),
            tooltip=['record_date', 'close_balance']
        )

        line_btc = base.mark_line(color='orange').encode(
            y=alt.Y('btc_price', title='BTC価格 (USD)', axis=alt.Axis(titleColor='orange')),
            tooltip=['record_date', 'btc_price']
        )

        c = alt.layer(line_tga, line_btc).resolve_scale(y='independent').properties(height=400).interactive()
        st.altair_chart(c, use_container_width=True)

        # Correlation Chart
        st.subheader("相関係数の推移")
        
        corr_base = alt.Chart(filtered_daily).encode(x=alt.X('record_date', title='日付'))
        
        line_corr_30 = corr_base.mark_line(color='green').encode(
            y=alt.Y('rolling_corr_30d', title='相関係数'),
            tooltip=['record_date', alt.Tooltip('rolling_corr_30d', title='30日相関')]
        )
        
        line_corr_90 = corr_base.mark_line(color='red').encode(
            y='rolling_corr_90d',
            tooltip=['record_date', alt.Tooltip('rolling_corr_90d', title='90日相関')]
        )
        
        corr_chart = alt.layer(line_corr_30, line_corr_90).properties(height=300).interactive()
        st.altair_chart(corr_chart, use_container_width=True)
        
        # 15m Detail Chart
        st.subheader("BTC 15分足 詳細チャート")
        st.markdown("直近のBTC価格とOpen Interest (OI) の推移")
        
        # Filter 15m data for the last 7 days by default to avoid too much data
        last_7_days = btc_df['timestamp'].max() - pd.Timedelta(days=7)
        btc_15m_recent = btc_df[btc_df['timestamp'] >= last_7_days]
        
        base_15m = alt.Chart(btc_15m_recent).encode(x=alt.X('timestamp', title='日時'))
        
        line_price_15m = base_15m.mark_line(color='orange').encode(
            y=alt.Y('close', title='BTC価格 (USD)', scale=alt.Scale(zero=False)),
            tooltip=['timestamp', 'close']
        )
        
        if not oi_df.empty:
            oi_recent = oi_df[oi_df['timestamp'] >= last_7_days]
            # Merge or layer? Layering requires same dataset or careful handling.
            # Let's just show OI below price
            
            base_oi = alt.Chart(oi_recent).encode(x=alt.X('timestamp', title='日時'))
            line_oi = base_oi.mark_line(color='purple').encode(
                y=alt.Y('openInterest', title='Open Interest (BTC)', scale=alt.Scale(zero=False)),
                tooltip=['timestamp', 'openInterest']
            )
            
            st.altair_chart(line_price_15m.properties(height=300).interactive(), use_container_width=True)
            st.altair_chart(line_oi.properties(height=200).interactive(), use_container_width=True)
    
        else:
            st.altair_chart(line_price_15m.properties(height=400).interactive(), use_container_width=True)



elif page == "Net Liquidity Analysis":
    # ... (Existing Net Liquidity Code) ...
    st.title("💧 ネット流動性分析")
    st.markdown("""
    **Net Liquidity = FRB総資産 (WALCL) - TGA残高 - リバースレポ (RRP)**
    
    市場に出回っている「動きやすい資金」の量を推定する指標です。
    一般的に、ネット流動性が増えるとリスク資産（株やクリプト）に資金が流入しやすいと言われています。
    """)

    # Import analysis function
    from analyze_liquidity import analyze_liquidity
    
    df = analyze_liquidity()
    
    if df is None or df.empty:
        st.warning("データが不足しています。fetch_fred.py を実行してください。")
    else:
        # Date filter
        min_date = df['record_date'].min().date()
        max_date = df['record_date'].max().date()
        default_start = max(min_date, max_date - pd.Timedelta(days=365))

        start_date, end_date = st.slider(
            "期間を選択",
            min_value=min_date,
            max_value=max_date,
            value=(default_start, max_date),
            format="YYYY-MM-DD"
        )
        
        filtered_df = df[(df['record_date'].dt.date >= start_date) & (df['record_date'].dt.date <= end_date)]

        # Net Liquidity vs BTC Chart
        st.subheader("ネット流動性とBTC価格の推移")
        
        base = alt.Chart(filtered_df).encode(x=alt.X('record_date', title='日付'))

        line_liq = base.mark_line(color='teal').encode(
            y=alt.Y('Net_Liquidity', title='ネット流動性 (百万ドル)', axis=alt.Axis(titleColor='teal'), scale=alt.Scale(zero=False)),
            tooltip=['record_date', alt.Tooltip('Net_Liquidity', title='流動性', format=',.0f')]
        )

        line_btc = base.mark_line(color='orange').encode(
            y=alt.Y('btc_price', title='BTC価格 (USD)', axis=alt.Axis(titleColor='orange'), scale=alt.Scale(zero=False)),
            tooltip=['record_date', 'btc_price']
        )

        c = alt.layer(line_liq, line_btc).resolve_scale(y='independent').properties(height=500).interactive()
        st.altair_chart(c, use_container_width=True)

        # Strategy Performance
        st.subheader("バックテスト結果: 流動性フォロー戦略")
        st.markdown("ルール: **直近3日間のネット流動性変化の合計がプラス** の時だけBTCをロング（それ以外はノーポジ）")
        
        # Metrics
        total_btc_ret = (filtered_df['cum_btc_return'].iloc[-1] / filtered_df['cum_btc_return'].iloc[0]) - 1
        total_strat_ret = (filtered_df['cum_strategy_return'].iloc[-1] / filtered_df['cum_strategy_return'].iloc[0]) - 1
        
        col1, col2 = st.columns(2)
        col1.metric("BTC ガチホ収益率", f"{total_btc_ret:.2%}")
        col2.metric("流動性戦略 収益率", f"{total_strat_ret:.2%}")

        # Cumulative Return Chart
        filtered_df['rebased_btc'] = filtered_df['cum_btc_return'] / filtered_df['cum_btc_return'].iloc[0]
        filtered_df['rebased_strat'] = filtered_df['cum_strategy_return'] / filtered_df['cum_strategy_return'].iloc[0]
        
        base_perf = alt.Chart(filtered_df).encode(x=alt.X('record_date', title='日付'))
        
        line_perf_btc = base_perf.mark_line(color='gray').encode(
            y=alt.Y('rebased_btc', title='累積リターン'),
            tooltip=['record_date', alt.Tooltip('rebased_btc', title='BTC Hold', format='.2f')]
        )
        
        line_perf_strat = base_perf.mark_line(color='purple').encode(
            y='rebased_strat',
            tooltip=['record_date', alt.Tooltip('rebased_strat', title='Strategy', format='.2f')]
        )
        
        perf_chart = alt.layer(line_perf_btc, line_perf_strat).properties(height=400).interactive()
        st.altair_chart(perf_chart, use_container_width=True)
        
        st.info("グレー: BTCガチホ, 紫: 流動性戦略\n※単純なバックテストであり、手数料やスリッページは考慮していません。")

elif page == "Liquidity & Risk Index":
    st.title("🛡️ 流動性・リスク環境インデックス")
    st.markdown("""
    **自動売買システム向け「攻め／守り」判断指標**
    
    マクロ流動性、クリプトドル供給、内部リスクの3カテゴリ（計10指標）を統合し、
    本日の推奨最大ネットエクスポージャ（Max Net Long）を算出します。
    """)
    
    # Load Risk Index Data
    try:
        risk_df = pd.read_csv("risk_index.csv")
        risk_df['record_date'] = pd.to_datetime(risk_df['record_date'])
    except FileNotFoundError:
        st.warning("リスクインデックスデータ (risk_index.csv) が見つかりません。calculate_index.py を実行してください。")
        risk_df = pd.DataFrame()
        
    if not risk_df.empty:
        # Latest Data
        latest = risk_df.iloc[-1]
        latest_date = latest['record_date'].strftime('%Y-%m-%d')
        
        # 1. Gauge / Summary
        st.subheader(f"本日の環境スコア ({latest_date})")
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("総合スコア (Total Score)", f"{latest['Total_Score']:.2f}")
        with col2:
            st.metric("推奨最大ロング (Max Long)", f"{latest['Max_Net_Long']:.0%}")
        with col3:
            st.metric("マクロ流動性スコア", f"{latest['Macro_Liq_Score']:.2f}")
        with col4:
            st.metric("クリプト内部リスク", f"{latest['Crypto_Risk_Score']:.2f}")
            
        # Advice
        score = latest['Total_Score']
        if score > 0.5:
            st.success("🚀 **攻め (Aggressive)**: 流動性が豊富でリスクオン環境です。ポジションサイズを最大化できます。")
        elif score > 0:
            st.info("⚖️ **中立 (Neutral)**: 環境は安定的です。標準的なリスク管理を推奨します。")
        elif score > -0.5:
            st.warning("🛡️ **守り (Defensive)**: 逆風が吹いています。ポジションサイズを落とし、損切りをタイトに。")
        else:
            st.error("🛑 **撤退推奨 (Maximum Defense)**: 非常に危険な環境です。ノーポジまたは最小限のエクスポージャを推奨。")

        # 2. Time Series Chart
        st.subheader("スコアの推移")
        
        # Date filter
        min_date = risk_df['record_date'].min().date()
        max_date = risk_df['record_date'].max().date()
        default_start = max(min_date, max_date - pd.Timedelta(days=180))

        start_date, end_date = st.slider(
            "期間を選択",
            min_value=min_date,
            max_value=max_date,
            value=(default_start, max_date),
            format="YYYY-MM-DD",
            key="risk_slider"
        )
        
        filtered_risk = risk_df[(risk_df['record_date'].dt.date >= start_date) & (risk_df['record_date'].dt.date <= end_date)]
        
        base_score = alt.Chart(filtered_risk).encode(x=alt.X('record_date', title='日付'))
        
        line_total = base_score.mark_line(color='black', strokeWidth=3).encode(
            y=alt.Y('Total_Score', title='スコア'),
            tooltip=['record_date', alt.Tooltip('Total_Score', format='.2f')]
        )
        
        line_macro = base_score.mark_line(color='blue', strokeDash=[5,5], opacity=0.5).encode(
            y='Macro_Liq_Score',
            tooltip=['record_date', alt.Tooltip('Macro_Liq_Score', title='Macro', format='.2f')]
        )
        
        line_crypto = base_score.mark_line(color='green', strokeDash=[5,5], opacity=0.5).encode(
            y='Crypto_Dollar_Score',
            tooltip=['record_date', alt.Tooltip('Crypto_Dollar_Score', title='Dollar', format='.2f')]
        )
        
        line_risk = base_score.mark_line(color='red', strokeDash=[5,5], opacity=0.5).encode(
            y='Crypto_Risk_Score',
            tooltip=['record_date', alt.Tooltip('Crypto_Risk_Score', title='Risk', format='.2f')]
        )
        
        chart_score = alt.layer(line_macro, line_crypto, line_risk, line_total).properties(height=400).interactive()
        st.altair_chart(chart_score, use_container_width=True)
        
        st.caption("黒: 総合スコア, 青: マクロ, 緑: ドル供給, 赤: 内部リスク")
        
        # 3. Feature Heatmap (Table)
        st.subheader("詳細指標 (Features)")
        
        features = ['F1', 'F2', 'F3', 'F4', 'F5', 'F6', 'F7', 'F8', 'F9', 'F10']
        feature_names = {
            'F1': 'Fed Net Liq Δ7d',
            'F2': 'DXY (Inv)',
            'F3': 'VIX (Inv)',
            'F4': 'Stable Supply Δ7d',
            'F5': 'Stables on Ex (Proxy)',
            'F6': 'Borrow Util (Aave)',
            'F7': 'OI/MCap (Proxy)',
            'F8': 'Funding Cum 7d',
            'F9': 'ETF Flow (Vol)',
            'F10': 'Liq Imbalance'
        }
        
        # Show latest values
        latest_features = latest[features].to_frame().T
        latest_features.columns = [feature_names.get(c, c) for c in latest_features.columns]
        st.dataframe(latest_features.style.background_gradient(cmap='RdYlGn', axis=1))
        
        with st.expander("全データの確認"):
            st.dataframe(filtered_risk.sort_values('record_date', ascending=False))

elif page == "Reversal Strategy Backtest":
    st.title("⚡ 短期リバーサル戦略 (5分足)")
    st.markdown("""
    **ロジック概要**
    *   **エントリー**: 5分足リターンが ±2σ (30日) を超えて乖離し、かつボラティリティが極端でない場合（ジャンプ除外）、逆張りでエントリー。
    *   **エグジット**: 固定リスクリワード (1.5R), ATR損切り, または時間経過 (4時間) で決済。
    *   **手数料**: Taker 0.0383% (Entry/SL/Time), Maker 0.0128% (TP) を考慮した純損益 (Net PnL)。
    """)
    
    # Load Results
    try:
        trades = pd.read_csv("reversal_backtest_results.csv")
        trades['entry_time'] = pd.to_datetime(trades['entry_time'])
        trades['exit_time'] = pd.to_datetime(trades['exit_time'])
    except FileNotFoundError:
        st.warning("バックテスト結果 (reversal_backtest_results.csv) が見つかりません。backtest_reversal.py を実行してください。")
        trades = pd.DataFrame()
        
    if not trades.empty:
        # Summary Metrics
        total_trades = len(trades)
        win_rate = len(trades[trades['pnl'] > 0]) / total_trades
        total_return = trades['pnl'].sum()
        pf = trades[trades['pnl'] > 0]['pnl'].sum() / abs(trades[trades['pnl'] < 0]['pnl'].sum()) if len(trades[trades['pnl'] < 0]) > 0 else float('inf')
        
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("総取引数", total_trades)
        col2.metric("勝率", f"{win_rate:.2%}")
        col3.metric("総リターン (Net)", f"{total_return:.2%}")
        col4.metric("プロフィットファクター", f"{pf:.2f}")
        
        # Cumulative Return Chart
        trades = trades.sort_values('exit_time')
        trades['cum_pnl'] = trades['pnl'].cumsum()
        
        base = alt.Chart(trades).encode(x=alt.X('exit_time', title='決済日時'))
        line = base.mark_line(color='blue').encode(
            y=alt.Y('cum_pnl', title='累積リターン (Net)'),
            tooltip=['exit_time', alt.Tooltip('cum_pnl', format='.2%')]
        )
        st.altair_chart(line.properties(height=400).interactive(), use_container_width=True)
        
        # --- Refined Strategy Analysis ---
        st.markdown("---")
        st.subheader("🚀 改善版戦略 (MFE/MAE Exit + Risk Filter)")
        st.markdown("""
        **戦略設定**:
        *   **フィルター**: Risk Index (Long >= -0.5, Short <= 0.5)
        *   **初期SL**: -2.0% (MAE p80)
        *   **TP1**: +1.3% (MFE p50) で 50% 利確
        *   **TP2**: +2.6% (MFE p75) で 残り全決済
        *   **Timeout**: 2時間経過時に MFE < +0.5% なら撤退
        *   **手数料**: Taker 0.0383% / Maker 0.0128%
        """)
        
        try:
            refined_trades = pd.read_csv("reversal_backtest_refined.csv")
            refined_trades['entry_time'] = pd.to_datetime(refined_trades['entry_time'])
            refined_trades['exit_time'] = pd.to_datetime(refined_trades['exit_time'])
            
            # Aggregate by Trade (entry_time)
            # Because one trade can have multiple exits (TP1, TP2, SL...)
            trade_groups = refined_trades.groupby('entry_time')
            
            trade_metrics = []
            for entry_time, group in trade_groups:
                total_pnl = group['pnl'].sum()
                entry_price = group['entry_price'].iloc[0]
                type_ = group['type'].iloc[0]
                exit_time = group['exit_time'].max() # Last exit
                
                trade_metrics.append({
                    'entry_time': entry_time,
                    'exit_time': exit_time,
                    'type': type_,
                    'pnl': total_pnl
                })
            
            df_trades = pd.DataFrame(trade_metrics)
            
            if not df_trades.empty:
                # Metrics
                n_trades = len(df_trades)
                win_rate = len(df_trades[df_trades['pnl'] > 0]) / n_trades
                total_return = df_trades['pnl'].sum()
                pf = df_trades[df_trades['pnl'] > 0]['pnl'].sum() / abs(df_trades[df_trades['pnl'] < 0]['pnl'].sum()) if len(df_trades[df_trades['pnl'] < 0]) > 0 else float('inf')
                
                c1, c2, c3, c4 = st.columns(4)
                c1.metric("取引数", n_trades)
                c2.metric("勝率", f"{win_rate:.2%}")
                c3.metric("総リターン (Net)", f"{total_return:.2%}")
                c4.metric("PF", f"{pf:.2f}")
                
                # Chart
                df_trades = df_trades.sort_values('exit_time')
                df_trades['cum_pnl'] = df_trades['pnl'].cumsum()
                
                chart = alt.Chart(df_trades).mark_line(color='green').encode(
                    x=alt.X('exit_time', title='決済日時'),
                    y=alt.Y('cum_pnl', title='累積リターン'),
                    tooltip=['exit_time', alt.Tooltip('cum_pnl', format='.2%')]
                ).properties(height=400)
                st.altair_chart(chart.interactive(), use_container_width=True)
                
                # Recent Executions
                st.subheader("直近の約定履歴 (Executions)")
                st.dataframe(refined_trades.tail(20).sort_values('exit_time', ascending=False))
                
        except FileNotFoundError:
            st.warning("改善版バックテスト結果 (reversal_backtest_refined.csv) が見つかりません。")

