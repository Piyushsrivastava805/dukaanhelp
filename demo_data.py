"""Demo data for the Dukaan Saathi shopkeeper dashboard.

This file is the "data layer". It does three jobs:

1. Creates a small SQLite database file (demo_shop.db) on the first run.
2. Fills it with 8 fictional products and sample sales for the last 7 days.
3. Answers a few simple questions, such as "what were today's sales?".

Everything in here is DEMO / SAMPLE data. There is no real shop, customer,
order, or payment information anywhere in this project.

Python's built-in sqlite3 module is used, so there is nothing extra to install.
app.py is the "screen" that displays these numbers; this file is where the
numbers come from.
"""

import random
import sqlite3
from datetime import date, timedelta

import pandas as pd

# ---------------------------------------------------------------------------
# Settings you may want to change
# ---------------------------------------------------------------------------
DB_FILE = "demo_shop.db"  # created automatically on the first run
RANDOM_SEED = 7  # a fixed seed makes the sample sales identical on every run
EXPIRY_WINDOW_DAYS = 7  # "expiring soon" = today through today + 7 days

# ---------------------------------------------------------------------------
# The 8 fictional demo products
# ---------------------------------------------------------------------------
# Each row is:
#   (name, category, cost_price, selling_price, stock_qty,
#    days_until_expiry, reorder_level, typical_daily_sales)
#
# cost_price        = what the shop pays to buy one unit
# selling_price     = what the customer pays for one unit
# days_until_expiry = None means the product does not expire,
#                     a negative number means it is already expired
# typical_daily_sales is used only to generate believable sample sales.
#                     It is NOT stored in the database.
PRODUCTS = [
    ("Dukaan Fresh Milk 1L", "Dairy", 44, 52, 6, 2, 10, 8),
    ("Ghar Ka Atta 5kg", "Staples", 210, 250, 40, None, 10, 3),
    ("Meetha Sugar 1kg", "Staples", 42, 48, 25, None, 8, 5),
    ("Chai Patti 250g", "Beverages", 95, 120, 4, None, 6, 4),
    ("Namkeen Mix 200g", "Snacks", 28, 40, 18, 5, 6, 6),
    ("Basmati Rice 1kg", "Staples", 88, 110, 30, None, 10, 4),
    ("Doodh Biscuit Pack", "Snacks", 18, 25, 3, -1, 5, 7),
    ("Refined Oil 1L", "Staples", 130, 155, 12, 20, 5, 3),
]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _connect():
    """Open the SQLite file and return the connection."""
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row
    return connection


def _read_sql(query, params=None):
    """Run one SELECT query and return the rows as a pandas DataFrame.

    The connection is always closed again, even if the query fails.
    """
    connection = _connect()
    try:
        return pd.read_sql_query(query, connection, params=params)
    finally:
        connection.close()


def _with_days_left(products):
    """Add a 'days_left' column: 0 = expires today, 1 = tomorrow, -2 = expired."""
    today = date.today()
    products["days_left"] = [
        (date.fromisoformat(expiry) - today).days for expiry in products["expiry_date"]
    ]
    return products


# ---------------------------------------------------------------------------
# Step 1: create the tables and add the demo data (first run only)
# ---------------------------------------------------------------------------
def ensure_demo_database():
    """Create the database and demo data if they do not exist yet.

    This is safe to call every time the app starts. It only does work the
    first time, so your sample sales are not multiplied on every restart.
    """
    connection = _connect()
    try:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS products (
                id            INTEGER PRIMARY KEY,
                name          TEXT NOT NULL,
                category      TEXT NOT NULL,
                cost_price    REAL NOT NULL,
                selling_price REAL NOT NULL,
                stock_qty     INTEGER NOT NULL,
                expiry_date   TEXT,
                reorder_level INTEGER NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sales (
                id         INTEGER PRIMARY KEY,
                product_id INTEGER NOT NULL,
                sale_date  TEXT NOT NULL,
                quantity   INTEGER NOT NULL,
                unit_price REAL NOT NULL
            )
            """
        )

        already_seeded = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if already_seeded == 0:
            _insert_demo_data(connection)

        connection.commit()
    finally:
        connection.close()


def _insert_demo_data(connection):
    """Insert the 8 demo products and one sample sale per product per day."""
    today = date.today()
    rng = random.Random(RANDOM_SEED)  # fixed seed = same numbers every run

    # --- products ---
    product_ids = []
    for name, category, cost_price, selling_price, stock_qty, days_until_expiry, reorder_level, _sales in PRODUCTS:
        if days_until_expiry is None:
            expiry_date = None
        else:
            expiry_date = (today + timedelta(days=days_until_expiry)).isoformat()

        cursor = connection.execute(
            """
            INSERT INTO products
                (name, category, cost_price, selling_price, stock_qty, expiry_date, reorder_level)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (name, category, cost_price, selling_price, stock_qty, expiry_date, reorder_level),
        )
        product_ids.append(cursor.lastrowid)

    # --- sales for the previous 6 days and today ---
    # Dates are calculated from today, so "today's sales" is never empty.
    for days_ago in range(6, -1, -1):
        sale_date = (today - timedelta(days=days_ago)).isoformat()
        for product_id, product in zip(product_ids, PRODUCTS):
            selling_price = product[3]
            typical_daily_sales = product[7]
            quantity = rng.randint(1, typical_daily_sales)
            connection.execute(
                """
                INSERT INTO sales (product_id, sale_date, quantity, unit_price)
                VALUES (?, ?, ?, ?)
                """,
                (product_id, sale_date, quantity, selling_price),
            )


# ---------------------------------------------------------------------------
# Step 2: the questions the dashboard asks
# ---------------------------------------------------------------------------
def get_today_sales():
    """Total ₹ value sold today (demo data)."""
    rows = _read_sql(
        "SELECT COALESCE(SUM(quantity * unit_price), 0) AS total "
        "FROM sales WHERE sale_date = ?",
        (date.today().isoformat(),),
    )
    return float(rows["total"].iloc[0])


def get_today_gross_profit():
    """Estimated gross profit for today (demo data).

    Gross profit = sales revenue minus the product cost of the items sold.
    Shop expenses such as rent, salaries, electricity, and transport are
    NOT subtracted here, so this is not net profit.
    """
    rows = _read_sql(
        """
        SELECT COALESCE(SUM(s.quantity * (s.unit_price - p.cost_price)), 0) AS total
        FROM sales AS s
        JOIN products AS p ON p.id = s.product_id
        WHERE s.sale_date = ?
        """,
        (date.today().isoformat(),),
    )
    return float(rows["total"].iloc[0])


def get_low_stock_items():
    """Products where stock_qty is at or below the reorder level."""
    return _read_sql(
        """
        SELECT name, category, stock_qty, reorder_level
        FROM products
        WHERE stock_qty <= reorder_level
        ORDER BY stock_qty ASC, name ASC
        """
    )


def get_expiring_items():
    """Products expiring today through today + 7 days (inclusive).

    Already-expired products are deliberately NOT included here; they are
    reported separately by get_expired_items().
    """
    today = date.today()
    last_day = today + timedelta(days=EXPIRY_WINDOW_DAYS)
    products = _read_sql(
        """
        SELECT name, expiry_date, stock_qty
        FROM products
        WHERE expiry_date IS NOT NULL
          AND expiry_date >= ?
          AND expiry_date <= ?
        ORDER BY expiry_date ASC, name ASC
        """,
        (today.isoformat(), last_day.isoformat()),
    )
    return _with_days_left(products)


def get_expired_items():
    """Products whose expiry date has already passed."""
    products = _read_sql(
        """
        SELECT name, expiry_date, stock_qty
        FROM products
        WHERE expiry_date IS NOT NULL
          AND expiry_date < ?
        ORDER BY expiry_date ASC, name ASC
        """,
        (date.today().isoformat(),),
    )
    return _with_days_left(products)


def get_last_7_days():
    """Sample sales and estimated gross profit for each of the last 7 days.

    Returns one row per day with the columns:
    sale_date, day, sales, gross_profit.
    """
    today = date.today()
    first_day = today - timedelta(days=6)

    daily = _read_sql(
        """
        SELECT s.sale_date AS sale_date,
               SUM(s.quantity * s.unit_price) AS sales,
               SUM(s.quantity * (s.unit_price - p.cost_price)) AS gross_profit
        FROM sales AS s
        JOIN products AS p ON p.id = s.product_id
        WHERE s.sale_date >= ?
          AND s.sale_date <= ?
        GROUP BY s.sale_date
        ORDER BY s.sale_date ASC
        """,
        (first_day.isoformat(), today.isoformat()),
    )

    # Make sure all 7 days appear, even a day with no sales at all.
    all_days = [(today - timedelta(days=days_ago)).isoformat() for days_ago in range(6, -1, -1)]
    daily = daily.set_index("sale_date").reindex(all_days, fill_value=0).reset_index()

    # A short label for the chart, for example "Mon 08 Dec".
    daily["day"] = pd.to_datetime(daily["sale_date"]).dt.strftime("%a %d %b")

    return daily[["sale_date", "day", "sales", "gross_profit"]]
