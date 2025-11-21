import streamlit as st
import pandas as pd
import altair as alt

# Page config
st.set_page_config(
    page_title="TGA Closing Balance",
    page_icon="💰",
    layout="wide"
)

# Title
st.title("🇺🇸 米国財務省一般会計 (TGA) 最終残高")
st.markdown("データソース: [Fiscal Data Treasury](https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/operating-cash-balance)")

# Load data
DATA_FILE = "tga_data.csv"

@st.cache_data
def load_data():
    try:
        df = pd.read_csv(DATA_FILE)
        df['record_date'] = pd.to_datetime(df['record_date'])
        return df
    except FileNotFoundError:
        return pd.DataFrame()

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
