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
page = st.sidebar.radio("Go to", ["TGA Balance", "BTC Correlation Analysis", "Net Liquidity Analysis"])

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
        # Rebase to 1 at start of selected period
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
```
