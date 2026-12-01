import sqlite3
from werkzeug.security import generate_password_hash
from pathlib import Path

DB_PATH = Path(__file__).parent / "pronto.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def add_column_if_missing(db, table, column, definition):
    columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in columns:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    db = get_db()

    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('customer','helper','admin')),
        phone TEXT,
        is_online INTEGER DEFAULT 0,
        latitude REAL,
        longitude REAL,
        last_location_update TEXT
    );

    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        helper_id INTEGER NOT NULL,
        task TEXT NOT NULL,
        address TEXT,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT,
        FOREIGN KEY(customer_id) REFERENCES users(id),
        FOREIGN KEY(helper_id) REFERENCES users(id)
    );

    CREATE TABLE IF NOT EXISTS sos_alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        booking_id INTEGER,
        latitude REAL,
        longitude REAL,
        created_at TEXT NOT NULL,
        status TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    );
    """)

    # Payment fields are added safely so an existing pronto.db keeps working.
    booking_columns = [
        ("amount_paise", "INTEGER DEFAULT 0"),
        ("payment_status", "TEXT DEFAULT 'UNPAID'"),
        ("platform_commission_paise", "INTEGER DEFAULT 0"),
        ("helper_payout_paise", "INTEGER DEFAULT 0"),
        ("razorpay_order_id", "TEXT"),
        ("razorpay_payment_id", "TEXT"),
        ("razorpay_signature", "TEXT"),
        ("transfer_id", "TEXT"),
        ("settlement_status", "TEXT DEFAULT 'NOT_STARTED'"),
    ]
    for column, definition in booking_columns:
        add_column_if_missing(db, "bookings", column, definition)

    add_column_if_missing(db, "users", "razorpay_account_id", "TEXT")

    seed = [
        ("Demo Customer", "customer@pronto.com", "customer123", "customer", "9999999991"),
        ("Rahul Helper", "helper@pronto.com", "helper123", "helper", "9999999992"),
        ("Priya Helper", "priya@pronto.com", "helper123", "helper", "9999999993"),
        ("Pronto Admin", "admin@pronto.com", "admin123", "admin", "9999999994"),
    ]

    for name, email, password, role, phone in seed:
        existing = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if not existing:
            db.execute("""
            INSERT INTO users(name,email,password,role,phone)
            VALUES(?,?,?,?,?)
        """, (name, email, generate_password_hash(password, method="pbkdf2:sha256"), role, phone))

    # Make demo helpers appear online
    db.execute("""
        UPDATE users
        SET is_online = 1
        WHERE email IN ('helper@pronto.com', 'priya@pronto.com')
    """)

    # Existing databases created by the earlier version may still contain old hashes.
    # New seed rows use PBKDF2 so they work with the Python 3.9 environment used by this project.
    db.commit()
    db.close()
