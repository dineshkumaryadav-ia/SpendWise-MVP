import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="SpendWise", page_icon="💰", layout="wide")
DB_PATH = "spendwise.db"
PBKDF2_ITERATIONS = 310_000
USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_.-]{3,30}$")


@st.cache_resource
def get_connection():
    db = sqlite3.connect(DB_PATH, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


conn = get_connection()


def initialize_database():
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL COLLATE NOCASE UNIQUE,
        password_hash TEXT NOT NULL,
        password_salt TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        transaction_date TEXT, transaction_type TEXT, category TEXT,
        amount REAL, payment_method TEXT, description TEXT
    )""")
    columns = {
        r["name"].lower()
        for r in conn.execute("PRAGMA table_info(transactions)").fetchall()
    }
    if "user_id" not in columns:
        try:
            conn.execute(
                "ALTER TABLE transactions ADD COLUMN user_id INTEGER REFERENCES users(id)"
            )
        except sqlite3.OperationalError as exc:
            # Another app instance or an existing schema may have added the
            # column between the schema check and ALTER TABLE.
            refreshed_columns = {
                r["name"].lower()
                for r in conn.execute("PRAGMA table_info(transactions)").fetchall()
            }
            if "user_id" not in refreshed_columns:
                raise exc
    conn.execute("""CREATE INDEX IF NOT EXISTS idx_transactions_user_date
                     ON transactions(user_id, transaction_date)""")
    conn.commit()


initialize_database()


def derive_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)


def create_user(username, password):
    username = username.strip().lower()
    if not USERNAME_PATTERN.fullmatch(username):
        return False, "Username must be 3–30 characters: letters, numbers, ., _ or -."
    if not 8 <= len(password) <= 128:
        return False, "Password must be between 8 and 128 characters."
    salt = secrets.token_bytes(16)
    digest = derive_hash(password, salt)
    try:
        cur = conn.execute(
            "INSERT INTO users(username,password_hash,password_salt) VALUES(?,?,?)",
            (username, digest.hex(), salt.hex()),
        )
        conn.commit()
        return True, int(cur.lastrowid)
    except sqlite3.IntegrityError:
        return False, "That username is already registered."


def authenticate(username, password):
    user = conn.execute(
        "SELECT id,username,password_hash,password_salt FROM users WHERE username=?",
        (username.strip().lower(),),
    ).fetchone()
    if user is None or len(password) > 128:
        return None
    try:
        salt = bytes.fromhex(user["password_salt"])
        expected = bytes.fromhex(user["password_hash"])
    except (ValueError, TypeError):
        return None
    if hmac.compare_digest(derive_hash(password, salt), expected):
        return {"id": user["id"], "username": user["username"]}
    return None


def auth_screen():
    st.title("💰 Welcome to SpendWise")
    st.caption("Track Smart. Spend Better. Save More.")
    login, register = st.tabs(["Login", "Create Account"])
    with login:
        with st.form("login_form"):
            name = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submit = st.form_submit_button("Login", type="primary", use_container_width=True)
        if submit:
            account = authenticate(name, password)
            if account:
                st.session_state["auth_user_id"] = account["id"]
                st.session_state["auth_username"] = account["username"]
                st.rerun()
            st.error("Invalid username or password.")
    with register:
        with st.form("register_form"):
            new_name = st.text_input("Choose a username")
            new_password = st.text_input("Create password", type="password")
            confirm = st.text_input("Confirm password", type="password")
            submit = st.form_submit_button("Create Account", type="primary", use_container_width=True)
        if submit:
            if new_password != confirm:
                st.error("The passwords do not match.")
            else:
                ok, result = create_user(new_name, new_password)
                if ok:
                    st.session_state["auth_user_id"] = result
                    st.session_state["auth_username"] = new_name.strip().lower()
                    st.rerun()
                st.error(result)
    st.caption("Passwords are stored as salted PBKDF2 hashes, never as plain text.")


if "auth_user_id" not in st.session_state:
    auth_screen()
    st.stop()

user_id = int(st.session_state["auth_user_id"])
username = st.session_state.get("auth_username", "User")
if conn.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone() is None:
    st.session_state.pop("auth_user_id", None)
    st.session_state.pop("auth_username", None)
    st.rerun()


def get_data():
    return pd.read_sql_query(
        """SELECT id,transaction_date,transaction_type,category,amount,payment_method,description
           FROM transactions WHERE user_id=? ORDER BY transaction_date DESC""",
        conn, params=(user_id,)
    )


st.sidebar.title("💰 SpendWise")
st.sidebar.caption("Track Smart. Spend Better.")
st.sidebar.write(f"Signed in as **{username}**")
if st.sidebar.button("Logout", use_container_width=True):
    st.session_state.pop("auth_user_id", None)
    st.session_state.pop("auth_username", None)
    st.rerun()
st.sidebar.divider()
page = st.sidebar.radio("Navigation", ["Dashboard", "Add Transaction", "Transaction History", "Budget"])

if page == "Dashboard":
    st.title("💰 SpendWise Dashboard")
    st.write("Your personal finance overview")
    df = get_data()
    if not df.empty:
        df["transaction_date"] = pd.to_datetime(df["transaction_date"])
        month = date.today().strftime("%Y-%m")
        monthly = df[df["transaction_date"].dt.strftime("%Y-%m") == month]
        income = monthly.loc[monthly["transaction_type"] == "Income", "amount"].sum()
        expenses = monthly.loc[monthly["transaction_type"] == "Expense", "amount"].sum()
        balance = income - expenses
    else:
        income = expenses = balance = 0
    c1, c2, c3 = st.columns(3)
    c1.metric("Monthly Income", f"₹{income:,.2f}")
    c2.metric("Monthly Expenses", f"₹{expenses:,.2f}")
    c3.metric("Net Balance", f"₹{balance:,.2f}")
    st.divider()
    st.subheader("Spending Analysis")
    if not df.empty:
        expenses_df = df[df["transaction_type"] == "Expense"]
        if not expenses_df.empty:
            left, right = st.columns(2)
            with left:
                category_data = expenses_df.groupby("category")["amount"].sum().reset_index()
                fig = px.pie(category_data, names="category", values="amount",
                             title="Expenses by Category", hole=0.4)
                st.plotly_chart(fig, use_container_width=True)
            with right:
                monthly_data = df.copy()
                monthly_data["Month"] = pd.to_datetime(monthly_data["transaction_date"]).dt.strftime("%Y-%m")
                chart_data = monthly_data.groupby(["Month", "transaction_type"])["amount"].sum().reset_index()
                fig2 = px.bar(chart_data, x="Month", y="amount", color="transaction_type",
                              barmode="group", title="Income vs Expenses")
                st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("Add expense transactions to see spending charts.")
    else:
        st.info("No transactions yet. Add your first transaction!")

elif page == "Add Transaction":
    st.title("➕ Add Transaction")
    with st.form("transaction_form"):
        kind = st.selectbox("Transaction Type", ["Expense", "Income"])
        categories = (["Food", "Travel", "Shopping", "Education", "Bills", "Entertainment", "Health", "Other"]
                      if kind == "Expense" else ["Salary", "Business", "Freelance", "Other"])
        category = st.selectbox("Category", categories)
        amount = st.number_input("Amount (₹)", min_value=1.0, step=100.0)
        trans_date = st.date_input("Date", value=date.today())
        method = st.selectbox("Payment Method", ["Cash", "UPI", "Debit Card", "Credit Card", "Net Banking"])
        description = st.text_input("Description (optional)")
        submitted = st.form_submit_button("Save Transaction")
    if submitted:
        conn.execute("""INSERT INTO transactions
            (user_id,transaction_date,transaction_type,category,amount,payment_method,description)
            VALUES(?,?,?,?,?,?,?)""",
            (user_id, str(trans_date), kind, category, amount, method, description))
        conn.commit()
        st.success("Transaction added successfully!")
        st.rerun()

elif page == "Transaction History":
    st.title("📋 Transaction History")
    df = get_data()
    if not df.empty:
        search = st.text_input("Search by category or description")
        if search:
            df = df[df["category"].str.contains(search, case=False, na=False) |
                    df["description"].str.contains(search, case=False, na=False)]
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.download_button("Download CSV", data=df.to_csv(index=False).encode("utf-8"),
                           file_name="spendwise_transactions.csv", mime="text/csv")
    else:
        st.info("No transactions available yet.")

elif page == "Budget":
    st.title("🎯 Monthly Budget")
    budget_key = f"monthly_budget_{user_id}"
    if budget_key not in st.session_state:
        st.session_state[budget_key] = 5000.0
    budget = st.number_input("Set your monthly expense budget (₹)", min_value=0.0,
                             step=500.0, key=budget_key)
    df = get_data()
    if not df.empty:
        df["transaction_date"] = pd.to_datetime(df["transaction_date"])
        month = date.today().strftime("%Y-%m")
        spent = df[(df["transaction_type"] == "Expense") &
                   (df["transaction_date"].dt.strftime("%Y-%m") == month)]["amount"].sum()
    else:
        spent = 0
    remaining = budget - spent
    st.metric("Total Monthly Budget", f"₹{budget:,.2f}")
    st.metric("Amount Spent", f"₹{spent:,.2f}")
    st.metric("Remaining Budget", f"₹{remaining:,.2f}")
    if budget > 0:
        st.progress(min(spent / budget, 1.0))
    if remaining < 0:
        st.error("You have exceeded your monthly budget!")
    else:
        st.success("You are within your monthly budget!")

st.sidebar.divider()
st.sidebar.caption("SpendWise MVP | College Project 2026")
