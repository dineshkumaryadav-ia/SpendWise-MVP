
import streamlit as st
import pandas as pd
import sqlite3
import plotly.express as px
from datetime import date

# ---------------- PAGE CONFIG ----------------
st.set_page_config(
    page_title="SpendWise",
    page_icon="💰",
    layout="wide"
)

# ---------------- DATABASE ----------------
conn = sqlite3.connect("spendwise.db", check_same_thread=False)

conn.execute("""
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transaction_date TEXT,
    transaction_type TEXT,
    category TEXT,
    amount REAL,
    payment_method TEXT,
    description TEXT
)
""")
conn.commit()


def get_data():
    return pd.read_sql_query(
        "SELECT * FROM transactions ORDER BY transaction_date DESC",
        conn
    )


# ---------------- SIDEBAR ----------------
st.sidebar.title("💰 SpendWise")
st.sidebar.caption("Track Smart. Spend Better.")
page = st.sidebar.radio(
    "Navigation",
    ["Dashboard", "Add Transaction", "Transaction History", "Budget"]
)

# ---------------- DASHBOARD ----------------
if page == "Dashboard":
    st.title("💰 SpendWise Dashboard")
    st.write("Your personal finance overview")

    df = get_data()

    if not df.empty:
        df["transaction_date"] = pd.to_datetime(df["transaction_date"])
        current_month = date.today().strftime("%Y-%m")

        monthly = df[
            df["transaction_date"].dt.strftime("%Y-%m") == current_month
        ]

        income = monthly.loc[
            monthly["transaction_type"] == "Income", "amount"
        ].sum()

        expenses = monthly.loc[
            monthly["transaction_type"] == "Expense", "amount"
        ].sum()

        balance = income - expenses
    else:
        income = expenses = balance = 0

    col1, col2, col3 = st.columns(3)
    col1.metric("Monthly Income", f"₹{income:,.2f}")
    col2.metric("Monthly Expenses", f"₹{expenses:,.2f}")
    col3.metric("Net Balance", f"₹{balance:,.2f}")

    st.divider()
    st.subheader("Spending Analysis")

    if not df.empty:
        expenses_df = df[df["transaction_type"] == "Expense"]

        if not expenses_df.empty:
            left, right = st.columns(2)

            with left:
                category_data = expenses_df.groupby(
                    "category"
                )["amount"].sum().reset_index()

                fig = px.pie(
                    category_data,
                    names="category",
                    values="amount",
                    title="Expenses by Category",
                    hole=0.4
                )
                st.plotly_chart(fig, width="stretch")

            with right:
                monthly_data = df.copy()
                monthly_data["Month"] = pd.to_datetime(
                    monthly_data["transaction_date"]
                ).dt.strftime("%Y-%m")

                chart_data = monthly_data.groupby(
                    ["Month", "transaction_type"]
                )["amount"].sum().reset_index()

                fig2 = px.bar(
                    chart_data,
                    x="Month",
                    y="amount",
                    color="transaction_type",
                    barmode="group",
                    title="Income vs Expenses"
                )
                st.plotly_chart(fig2, width="stretch")
        else:
            st.info("Add expense transactions to see spending charts.")
    else:
        st.info("No transactions yet. Add your first transaction!")

# ---------------- ADD TRANSACTION ----------------
elif page == "Add Transaction":
    st.title("➕ Add Transaction")

    with st.form("transaction_form"):
        transaction_type = st.selectbox(
            "Transaction Type", ["Expense", "Income"]
        )

        category_options = (
            ["Food", "Travel", "Shopping", "Education",
             "Bills", "Entertainment", "Health", "Other"]
            if transaction_type == "Expense"
            else ["Salary", "Business", "Freelance", "Other"]
        )

        category = st.selectbox("Category", category_options)
        amount = st.number_input("Amount (₹)", min_value=1.0, step=100.0)
        transaction_date = st.date_input("Date", value=date.today())

        payment_method = st.selectbox(
            "Payment Method",
            ["Cash", "UPI", "Debit Card", "Credit Card", "Net Banking"]
        )

        description = st.text_input("Description (optional)")

        submitted = st.form_submit_button("Save Transaction")

        if submitted:
            conn.execute("""
                INSERT INTO transactions
                (transaction_date, transaction_type, category,
                 amount, payment_method, description)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                str(transaction_date),
                transaction_type,
                category,
                amount,
                payment_method,
                description
            ))
            conn.commit()
            st.success("Transaction added successfully!")
            st.rerun()

# ---------------- TRANSACTION HISTORY ----------------
elif page == "Transaction History":
    st.title("📋 Transaction History")

    df = get_data()

    if not df.empty:
        search = st.text_input("Search by category or description")

        if search:
            df = df[
                df["category"].str.contains(search, case=False, na=False)
                | df["description"].str.contains(search, case=False, na=False)
            ]

        st.dataframe(df, width="stretch", hide_index=True)

        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download CSV",
            data=csv,
            file_name="spendwise_transactions.csv",
            mime="text/csv"
        )
    else:
        st.info("No transactions available yet.")

# ---------------- BUDGET ----------------
elif page == "Budget":
    st.title("🎯 Monthly Budget")

    budget = st.number_input(
        "Set your monthly expense budget (₹)",
        min_value=0.0,
        value=5000.0,
        step=500.0
    )

    df = get_data()

    if not df.empty:
        df["transaction_date"] = pd.to_datetime(df["transaction_date"])
        current_month = date.today().strftime("%Y-%m")

        monthly_expenses = df[
            (df["transaction_type"] == "Expense")
            & (df["transaction_date"].dt.strftime("%Y-%m") == current_month)
        ]["amount"].sum()
    else:
        monthly_expenses = 0

    remaining = budget - monthly_expenses

    st.metric("Total Monthly Budget", f"₹{budget:,.2f}")
    st.metric("Amount Spent", f"₹{monthly_expenses:,.2f}")
    st.metric("Remaining Budget", f"₹{remaining:,.2f}")

    if budget > 0:
        st.progress(min(monthly_expenses / budget, 1.0))

    if remaining < 0:
        st.error("You have exceeded your monthly budget!")
    else:
        st.success("You are within your monthly budget.")

# ---------------- FOOTER ----------------
st.sidebar.divider()
st.sidebar.caption("SpendWise MVP | College Project 2026")
