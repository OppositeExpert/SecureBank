import streamlit as st
import requests
import pandas as pd
import locale
from datetime import datetime
import plotly.express as px

# --- Config ---
BACKEND_URL = "http://127.0.0.1:5001"

# --- Page Setup ---
st.set_page_config(page_title="Investment Calculator", page_icon="📈", layout="wide")
st.title("📈 Investment Portfolio")

# --- Custom CSS for Centering Headings ---
st.markdown("""
<style>
h1, h2, h3 {
    text-align: center;
}
</style>
""", unsafe_allow_html=True)

# --- Locale Setup ---
try:
    locale.setlocale(locale.LC_ALL, 'en_IN.UTF-8')
except locale.Error:
    locale.setlocale(locale.LC_ALL, '')

# Check for login status
if not st.session_state.get('logged_in'):
    st.warning("Please log in to access this page.")
    st.stop()

# Helper function to create authorization headers
def get_auth_headers():
    if "jwt_token" in st.session_state and st.session_state.jwt_token:
        return {"authorization": f"Bearer {st.session_state.jwt_token}"}
    return {}

# --- Helper Functions ---
@st.cache_data(ttl=900)
def get_market_data():
    headers = get_auth_headers()
    if not headers: return None
    try:
        res = requests.get(f"{BACKEND_URL}/market_data", headers=headers)
        res.raise_for_status()
        return res.json()
    except requests.exceptions.RequestException as e:
        error_msg = e.response.json().get('error', str(e)) if e.response else str(e)
        st.error(f"Could not fetch live market data: {error_msg}")
        return None

@st.cache_data(ttl=86400)
def get_historical_data():
    headers = get_auth_headers()
    if not headers: return None
    try:
        res = requests.get(f"{BACKEND_URL}/historical_data", headers=headers)
        res.raise_for_status()
        return res.json()
    except requests.exceptions.RequestException as e:
        error_msg = e.response.json().get('error') if e.response and e.response.content else str(e)
        st.error(f"Could not build graph: {error_msg}")
        return None

def get_transactions():
    headers = get_auth_headers()
    if not headers: return pd.DataFrame()
    try:
        res = requests.get(f"{BACKEND_URL}/transactions", headers=headers)
        res.raise_for_status()
        df = pd.DataFrame(res.json())
        if not df.empty:
            df['purchase_date'] = pd.to_datetime(df['purchase_date'], errors='coerce')
            df['quantity'] = pd.to_numeric(df['quantity'])
            df['purchase_price'] = pd.to_numeric(df['purchase_price'])
            df.dropna(subset=['purchase_date'], inplace=True)
        return df
    except Exception as e:
        st.error(f"Failed to get transactions: {e}")
        return pd.DataFrame()

# --- Live Price Dashboard ---

market_data = get_market_data()
transactions_df = get_transactions()

st.header("Live Market Prices")
if market_data:
    cols = st.columns(3)
    usd_to_inr = market_data.get('USD_INR', 83.5)

    # Bitcoin
    btc_price_usd = market_data.get('Bitcoin', {}).get('price', 0)
    btc_price_inr = btc_price_usd * usd_to_inr
    formatted_btc_inr = locale.format_string("₹%.2f", btc_price_inr, grouping=True)
    formatted_btc_usd_delta = f"${btc_price_usd:,.2f}"
    cols[0].metric("Bitcoin Price", formatted_btc_inr, formatted_btc_usd_delta)

    # Gold
    gold_price_usd = market_data.get('Gold', {}).get('price', 0)
    gold_price_inr = gold_price_usd * usd_to_inr
    formatted_gold_inr = locale.format_string("₹%.2f", gold_price_inr, grouping=True)
    formatted_gold_usd_delta = f"${gold_price_usd:,.2f}"
    cols[1].metric("Gold (GLD ETF) Price", formatted_gold_inr, formatted_gold_usd_delta)

    # Nifty 50
    nifty_price = market_data.get('Nifty 50', {}).get('price', 0)
    formatted_nifty_inr = locale.format_string("₹%.2f", nifty_price, grouping=True)
    cols[2].metric("Nifty 50 (NIFTYBEES.NS) Price", formatted_nifty_inr)
else:
    st.error("Could not load market data.")

# --- Current Portfolio Value Section ---
st.header("Current Portfolio Value")
transactions_df = get_transactions()

if not transactions_df.empty and market_data:
    total_portfolio_value = 0.0
    portfolio_breakdown = []
    
    assets = transactions_df['asset_name'].unique()
    
    for asset in assets:
        total_quantity = transactions_df[transactions_df['asset_name'] == asset]['quantity'].sum()
        current_price = market_data.get(asset, {}).get('price', 0)
        currency = market_data.get(asset, {}).get('currency', 'INR')
        
        current_value = total_quantity * current_price
        if currency == 'USD':
            current_value *= market_data.get('USD_INR', 83.0)
            
        total_portfolio_value += current_value
        portfolio_breakdown.append({'Asset': asset, 'Value (INR)': current_value})

    col1, col2 = st.columns([1, 2])
    
    with col1:
        formatted_total_value = locale.format_string("₹%.2f", total_portfolio_value, grouping=True)
        st.metric("Total Value", formatted_total_value)

    with col2:
        if portfolio_breakdown:
            df_breakdown = pd.DataFrame(portfolio_breakdown)
            fig = px.pie(df_breakdown, names='Asset', values='Value (INR)', title='Portfolio Allocation')
            st.plotly_chart(fig, use_container_width=True)

else:
    st.info("Add a transaction to see your portfolio value.")

st.divider()

# --- Portfolio Performance Graph ---
st.header("Portfolio Performance Over Time")
if not transactions_df.empty and market_data:
    historical_data = get_historical_data()
    if historical_data and any(historical_data.values()):
        date_range = pd.date_range(start=transactions_df['purchase_date'].min(), end=pd.Timestamp.today())
        portfolio_values = []
        for current_date in date_range:
            daily_total = 0
            for asset, group in transactions_df.groupby('asset_name'):
                if asset in historical_data and historical_data[asset]:
                    price_series = pd.Series(historical_data[asset], dtype=float)
                    price_series.index = pd.to_datetime(price_series.index)
                    quantity = group[group['purchase_date'] <= current_date]['quantity'].sum()
                    if quantity > 0:
                        price = price_series.asof(current_date)
                        if not pd.isna(price):
                            value = quantity * price
                            if market_data.get(asset, {}).get('currency') == 'USD':
                                value *= market_data.get('USD_INR', 83.5)
                            daily_total += value
            portfolio_values.append({'date': current_date, 'value': daily_total})
        
        if portfolio_values:
            chart_df = pd.DataFrame(portfolio_values)
            # Create a formatted text column for the hover tooltip
            chart_df['Formatted Value'] = chart_df['value'].apply(lambda x: locale.format_string("₹%.2f", x, grouping=True))

            # Create the Plotly figure
            fig_line = px.line(
                chart_df,
                x='date',
                y='value',
                custom_data=['Formatted Value'] # Pass formatted string as custom data for the hover
            )

            # Update hover template and axes
            fig_line.update_traces(hovertemplate='<b>%{x|%b %d, %Y}</b><br>Value: %{customdata[0]}')
            fig_line.update_xaxes(tickformat='%b %Y', title='Date') # Format axis tick like 'Oct 2025'
            fig_line.update_yaxes(title='Portfolio Value (INR)')

            st.plotly_chart(fig_line, use_container_width=True)
        else:
            st.info("Not enough data to plot the graph.")
    else:
        st.info("No historical data available to plot the graph.")
else:
    st.info("Add a transaction to see your portfolio performance.")

st.divider()

# --- Transaction Management ---
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Transaction Log")
    log_transactions_df = get_transactions()
    if not log_transactions_df.empty:
        st.markdown("""<style>.transaction-row {display: grid; grid-template-columns: 2fr 2fr 2fr 2fr 1fr; align-items: center; padding: 0.5rem 0.2rem; border-bottom: 1px solid #333;}</style>""", unsafe_allow_html=True)
        st.markdown('<div class="transaction-row"><strong>Asset</strong><strong>Date</strong><strong>Quantity</strong><strong>Price</strong></div>', unsafe_allow_html=True)
        
        for _, row in log_transactions_df.iterrows():
            tx_id = row['id']
            cols_tx = st.columns((2, 2, 2, 2, 1))
            cols_tx[0].write(row['asset_name'])
            date_str = row['purchase_date'].strftime('%Y-%m-%d') if pd.notna(row['purchase_date']) else "No Date"
            cols_tx[1].write(date_str)
            cols_tx[2].write(f"{row['quantity']:.6f}")
            cols_tx[3].write(locale.format_string("₹%.2f", row['purchase_price'], grouping=True))
            if cols_tx[4].button("🗑️", key=f"del_{tx_id}", help="Delete this transaction"):
                try:
                    requests.delete(f"{BACKEND_URL}/transactions/{tx_id}", headers=get_auth_headers())
                    st.cache_data.clear()
                    st.rerun()
                except requests.exceptions.RequestException as e:
                    st.error("Failed to delete.")
    else:
        st.write("Your transaction log is empty.")

with col2:
    st.subheader("Add a Transaction")
    with st.form("add_tx_form", clear_on_submit=True):
        asset = st.selectbox("Asset", ["Bitcoin", "Gold", "Nifty 50"])
        quantity = st.number_input("Quantity", min_value=0.0, format="%.8f")
        price = st.number_input("Purchase Price (per unit, in original currency)", min_value=0.01)
        date_input = st.date_input("Purchase Date")
        
        if st.form_submit_button("Add Transaction"):
            payload = {
                'asset_name': asset, 'quantity': quantity,
                'purchase_price': price, 'purchase_date': date_input.strftime('%Y-%m-%d')
            }
            requests.post(f"{BACKEND_URL}/transactions", headers=get_auth_headers(), json=payload)
            st.cache_data.clear()
            st.rerun()