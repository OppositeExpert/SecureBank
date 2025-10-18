# In frontend/app_new.py

import streamlit as st
import requests
from phe import paillier
import json
import pandas as pd
import locale
import logging
from decimal import Decimal

# --- Page Configuration ---
st.set_page_config(
    page_title="SecureBank Main",
    page_icon="🏦",
    layout="wide"
)

# --- Custom CSS ---
st.markdown("""
<style>
/* Center all main headings */
h1, h2, h3 {
    text-align: center;
}

/* Center the login page hero image and text */
.empty-hero {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    margin-top: 2rem;
}
.empty-hero img {
    width: 150px; /* Adjust size as needed */
    margin-bottom: 1rem;
}
</style>
""", unsafe_allow_html=True)


# --- Config ---
BACKEND_URL = "http://127.0.0.1:5001"
BALANCE_PRECISION = 100

# --- Locale Setup ---
try:
    locale.setlocale(locale.LC_ALL, 'en_IN.UTF-8')
except locale.Error:
    locale.setlocale(locale.LC_ALL, '')

# --- JSON Encoder for Paillier ---
class PaillierEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, paillier.PaillierPublicKey): return {'n': obj.n}
        if isinstance(obj, paillier.EncryptedNumber):
            return {'public_key': {'n': obj.public_key.n}, 'ciphertext': obj.ciphertext(be_secure=False)}
        return super().default(self)

# --- Session Init ---
def init_session_state():
    defaults = {
        'logged_in': False, 'username': None, 'public_key': None,
        'private_key': None, 'accounts': pd.DataFrame(),
        'jwt_token': None
    }
    for key, value in defaults.items():
        if key not in st.session_state: st.session_state[key] = value

# Helper function to create authorization headers
def get_auth_headers():
    if "jwt_token" in st.session_state and st.session_state.jwt_token:
        return {"authorization": f"Bearer {st.session_state.jwt_token}"}
    return {}

def fetch_accounts():
    headers = get_auth_headers()
    if not headers:
        st.error("Authentication error. Please log in again.")
        st.session_state.accounts = pd.DataFrame()
        return

    try:
        response = requests.get(f"{BACKEND_URL}/accounts", headers=headers)
        response.raise_for_status()
        df = pd.DataFrame(response.json())
        if not df.empty:
            # Convert balance to a numeric type for calculations
            df['balance'] = pd.to_numeric(df['balance'])
        st.session_state.accounts = df
    except requests.exceptions.RequestException as e:
        st.error(f"Failed to fetch accounts. Backend error: {e}")
        st.session_state.accounts = pd.DataFrame()

def safe_float(val, default=0.0):
    try:
        if val is None or (isinstance(val, str) and val.strip() == ""):
            return default
        return float(val)
    except (TypeError, ValueError):
        return default

# --- Main Dashboard ---
def main_app():
    st.title(f"Welcome to SecureBank, {st.session_state.username}!")
    st.info("Navigate to the **📈 Investments** page in the sidebar to track your portfolio.", icon="👈")
    st.markdown('<div class="main-content">', unsafe_allow_html=True)

    if not st.session_state.public_key:
        with st.spinner("Generating secure session keys..."):
            st.session_state.public_key, st.session_state.private_key = paillier.generate_paillier_keypair()

    st.header("💼 Manage Your Accounts")
    
    # Use tabs for better organization
    tab1, tab2, tab3 = st.tabs(["My Accounts", "Add Account", "Transfer Funds"])

    with tab1:
        if not st.session_state.accounts.empty:
            for _, row in st.session_state.accounts.iterrows():
                acc_id, acc_name, acc_balance = row['id'], row['account_name'], row['balance']
                balance_value = safe_float(acc_balance)
                formatted_balance = locale.format_string("₹%.2f", balance_value, grouping=True)
                with st.expander(f"**{acc_name}** — {formatted_balance}"):
                    with st.form(f"edit_form_{acc_id}"):
                        new_name = st.text_input("Account Name", value=acc_name)
                        new_balance = st.number_input("Balance", value=balance_value, min_value=0.0, format="%.2f")
                        col1, col2, _ = st.columns([1,1,5])
                        if col1.form_submit_button("Save Changes"):
                            requests.put(
                                f"{BACKEND_URL}/accounts/{acc_id}",
                                headers=get_auth_headers(),
                                json={'account_name': new_name, 'balance': new_balance}
                            )
                            fetch_accounts(); st.rerun()
                        if col2.form_submit_button("Delete", type="primary"):
                            requests.delete(f"{BACKEND_URL}/accounts/{acc_id}", headers=get_auth_headers())
                            fetch_accounts(); st.rerun()
        else:
            st.info("You have no accounts yet. Add one in the tab above 👆")
    
    with tab2:
        with st.form("add_account_form", clear_on_submit=True):
            st.subheader("➕ Add New Account")
            acc_name = st.text_input("Account Name")
            acc_balance = st.number_input("Initial Balance (₹)", min_value=0.0, step=100.0, format="%.2f")
            if st.form_submit_button("Add Account"):
                payload = {'account_name': acc_name, 'balance': acc_balance}
                requests.post(f"{BACKEND_URL}/accounts", headers=get_auth_headers(), json=payload)
                fetch_accounts(); st.rerun()

    with tab3:
        st.subheader("💸 Transfer Between Your Accounts")
        accounts_df = st.session_state.accounts
        if len(accounts_df) < 2:
            st.info("You need at least two accounts to make a transfer.")
        else:
            with st.form("transfer_form", clear_on_submit=True):
                account_names = accounts_df['account_name'].tolist()
                
                from_account_name = st.selectbox("From Account", options=account_names, index=0)
                to_account_options = [name for name in account_names if name != from_account_name]
                
                if to_account_options:
                    to_account_name = st.selectbox("To Account", options=to_account_options, index=0)
                else:
                    st.warning("No other account to transfer to.")
                    to_account_name = None

                amount = st.number_input("Amount (₹)", min_value=0.01, format="%.2f")

                if st.form_submit_button("Transfer Funds"):
                    if to_account_name:
                        from_account = accounts_df[accounts_df['account_name'] == from_account_name].iloc[0]
                        to_account = accounts_df[accounts_df['account_name'] == to_account_name].iloc[0]
                        
                        if Decimal(str(amount)) > Decimal(str(from_account['balance'])):
                            st.error("Insufficient funds in the 'From' account.")
                        else:
                            payload = {
                                'from_account_id': int(from_account['id']),
                                'to_account_id': int(to_account['id']),
                                'amount': str(amount)
                            }
                            try:
                                response = requests.post(f"{BACKEND_URL}/accounts/transfer", headers=get_auth_headers(), json=payload)
                                response.raise_for_status()
                                st.success("Transfer successful!")
                                fetch_accounts()
                                st.rerun()
                            except requests.exceptions.RequestException as e:
                                error_msg = e.response.json().get('error', 'An unknown error occurred.')
                                st.error(f"Transfer failed: {error_msg}")

    st.divider()
    st.header("🔒 Privacy-Preserving Analytics")
    if not st.session_state.accounts.empty:
        options = st.multiselect("Select accounts:", options=st.session_state.accounts['account_name'])
        operation = st.selectbox("Select operation:", ("sum", "average"))

        if st.button("Calculate Securely"):
            balances = st.session_state.accounts[st.session_state.accounts['account_name'].isin(options)]['balance'].tolist()
            if balances:
                pk, sk = st.session_state.public_key, st.session_state.private_key
                with st.spinner("Encrypting and computing..."):
                    int_balances = [int(safe_float(b) * BALANCE_PRECISION) for b in balances]
                    enc_balances = [pk.encrypt(b) for b in int_balances]
                    payload = json.dumps({'public_key': pk, 'values': enc_balances}, cls=PaillierEncoder)

                    headers = get_auth_headers()
                    headers['Content-Type'] = 'application/json'
                    response = requests.post(f"{BACKEND_URL}/compute", headers=headers, data=payload)

                    if response.status_code == 200:
                        enc_result = paillier.EncryptedNumber(pk, int(response.json()['result']['ciphertext']))
                        dec_sum_int = sk.decrypt(enc_result)
                        final_sum = dec_sum_int / BALANCE_PRECISION
                        result = (final_sum / len(balances)) if operation == 'average' else final_sum
                        formatted_result = locale.format_string("₹%.2f", result, grouping=True)
                        st.metric(label=f"Decrypted {operation.capitalize()}", value=formatted_result)
                    else:
                        st.error(f"Server error: {response.text}")

    st.divider()

    ## FUTURE VALUE CALCULATOR ##
    st.header("Future Value Calculator")
    if not st.session_state.accounts.empty:
        accounts_df = st.session_state.accounts
        account_names = accounts_df['account_name'].tolist()

        selected_account_name = st.selectbox("Select account:", options=account_names, key="fv_account")
        num_years = st.number_input("Number of years:", min_value=1, max_value=100, value=10, step=1, key="fv_years")
        
        # Hardcoded annual interest rate of 5%
        interest_rate = 0.05 

        if st.button("Project Future Value"):
            # Get the current balance for the selected account
            present_value = float(accounts_df[accounts_df['account_name'] == selected_account_name]['balance'].iloc[0])

            # Calculate Future Value using the compound interest formula
            future_value = present_value * ((1 + interest_rate) ** num_years)
            interest_gain = future_value - present_value
            
            # Format for display
            formatted_fv = locale.format_string("₹%.2f", future_value, grouping=True)
            formatted_gain = locale.format_string("₹%.2f", interest_gain, grouping=True)
            
            col1, col2 = st.columns(2)
            with col1:
                st.metric(
                    label=f"Projected Value (after {num_years} yrs at 5%)",
                    value=formatted_fv
                )
            with col2:
                 st.metric(
                    label="Total Interest Gain",
                    value=formatted_gain
                )
    else:
        st.info("Add an account to use the Future Value Calculator.")
    ## END FUTURE VALUE CALCULATOR ##

    st.markdown('</div>', unsafe_allow_html=True)
    st.markdown("<div class='footer'>© 2025 SecureBank </div>", unsafe_allow_html=True)

# --- Authentication View ---
def auth_view():
    st.title("Welcome to SecureBank")
    st.markdown("""
    <div class="empty-hero">
        <img src="https://cdn-icons-png.flaticon.com/512/3135/3135706.png" />
        <p>Experience secure, encrypted banking analytics powered by homomorphic encryption.</p>
    </div>
    """, unsafe_allow_html=True)

    choice = st.sidebar.selectbox("Menu", ["Login", "Register"])
    with st.sidebar.form(f"{choice.lower()}_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.form_submit_button(choice):
            try:
                response = requests.post(f"{BACKEND_URL}/{choice.lower()}", json={'username': username, 'password': password})
                if response.status_code in [200, 201]:
                    if choice == "Login":
                        response_data = response.json()
                        st.session_state.logged_in = True
                        st.session_state.username = response_data['username']
                        st.session_state.jwt_token = response_data['token']
                        fetch_accounts()
                        st.rerun()
                    else:
                        st.sidebar.success("Registration successful! Please login.")
                else:
                    st.sidebar.error(response.json().get('error', 'An unknown error occurred.'))
            except requests.exceptions.ConnectionError:
                st.sidebar.error("Connection failed. Is the backend running?")

# --- Controller ---
init_session_state()
if st.session_state.get('logged_in', False):
    main_app()
    if st.sidebar.button("Logout"):
        for key in list(st.session_state.keys()):
            if key != 'page_scripts':
                del st.session_state[key]
        st.rerun()
else:
    auth_view()