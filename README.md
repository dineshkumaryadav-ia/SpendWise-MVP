# SpendWise – Personal Expense Tracker

**Track Smart. Spend Better. Save More.**

SpendWise is a personal finance management web application built with Python, Streamlit and SQLite.

## Features

- User registration and login
- Salted PBKDF2-HMAC-SHA256 password hashing
- Logout and session-based access control
- User-specific transaction storage and queries
- Monthly financial dashboard
- Income and expense tracking
- Transaction history and CSV export
- Expense category charts
- Monthly budget tracking

## Technology Stack

- Python
- Streamlit
- SQLite
- Pandas
- Plotly
- Python standard-library modules: `hashlib`, `hmac`, `secrets`

## Authentication design

### Registration

1. The user chooses a username and password.
2. The app generates a cryptographically random 16-byte salt.
3. It derives a PBKDF2-HMAC-SHA256 password hash with 310,000 iterations.
4. Only the hash and salt are stored in the `users` table. The original password is not stored.

### Login

1. The app looks up the normalized username using a parameterized SQL query.
2. It derives a candidate hash using the stored salt.
3. `hmac.compare_digest` compares the candidate and stored hashes.
4. On success, the user ID and username are stored in the current Streamlit session state.

### Data isolation

Each newly added transaction stores the authenticated `user_id`. Dashboard, history, budget calculations and CSV export query only rows for that user. SQL values are passed as parameters.

### Logout

Logout clears the authentication values from the current Streamlit session and reruns the app.

### Existing database migration

At startup, the app creates the `users` table and adds a nullable `user_id` column to an older `transactions` table if needed. Existing legacy rows retain a NULL owner and are not displayed to newly registered accounts. Back up your database before deploying this update.

## How to run locally

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the app:

```bash
streamlit run app.py
```

Create an account in the app, then log in.

## Database tables

- `users`: user ID, unique username, password hash, password salt and creation timestamp.
- `transactions`: transaction fields plus `user_id` ownership column.

## Security notes and production limitations

This is an educational MVP implementation, not a fully security-reviewed production identity system. It does not include email verification, password reset, multi-factor authentication, login rate limiting/account lockout, or centralized session revocation. Use HTTPS when deploying, restrict access to the SQLite database file, configure durable persistent storage for the database, and never commit real credentials or database files. For a public production app, consider an established identity provider or Streamlit's supported OIDC authentication.
