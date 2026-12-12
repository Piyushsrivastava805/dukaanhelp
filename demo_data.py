"""Demo data for the Dukaan Saathi shopkeeper dashboard.

This file is the "data layer". It does four jobs:

1. Creates a small SQLite database file (demo_shop.db) on the first run.
2. Fills it with 8 fictional products and sample sales for the last 7 days.
3. Answers a few simple questions, such as "what were today's sales?".
4. Saves changes: adding and editing products, restocking, and recording sales.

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
def _add_missing_columns(connection):
    """Add columns that newer versions of this app need.

    An older demo_shop.db was created before sales.unit_cost existed. This
    adds that one column and fills it in from the product's current cost, so
    your existing demo sales are kept instead of being thrown away.
    """
    column_names = [row["name"] for row in connection.execute("PRAGMA table_info(sales)")]
    if "unit_cost" not in column_names:
        connection.execute("ALTER TABLE sales ADD COLUMN unit_cost REAL")

    # Only fill in rows that are still empty. A cost that was already saved is
    # never overwritten, so past estimated gross profit never changes.
    connection.execute(
        """
        UPDATE sales
        SET unit_cost = (
            SELECT products.cost_price FROM products WHERE products.id = sales.product_id
        )
        WHERE unit_cost IS NULL
        """
    )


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
                unit_price REAL NOT NULL,
                unit_cost  REAL
            )
            """
        )

        _add_missing_columns(connection)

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
            cost_price = product[2]
            selling_price = product[3]
            typical_daily_sales = product[7]
            quantity = rng.randint(1, typical_daily_sales)
            connection.execute(
                """
                INSERT INTO sales (product_id, sale_date, quantity, unit_price, unit_cost)
                VALUES (?, ?, ?, ?, ?)
                """,
                (product_id, sale_date, quantity, selling_price, cost_price),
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
    The cost comes from sales.unit_cost, the cost saved on the day of the
    sale, so editing a product's cost later does not change past days.
    Shop expenses such as rent, salaries, electricity, and transport are
    NOT subtracted here, so this is not net profit.
    """
    rows = _read_sql(
        """
        SELECT COALESCE(SUM(quantity * (unit_price - unit_cost)), 0) AS total
        FROM sales
        WHERE sale_date = ?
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
        SELECT sale_date AS sale_date,
               SUM(quantity * unit_price) AS sales,
               SUM(quantity * (unit_price - unit_cost)) AS gross_profit
        FROM sales
        WHERE sale_date >= ?
          AND sale_date <= ?
        GROUP BY sale_date
        ORDER BY sale_date ASC
        """,
        (first_day.isoformat(), today.isoformat()),
    )

    # Make sure all 7 days appear, even a day with no sales at all.
    all_days = [(today - timedelta(days=days_ago)).isoformat() for days_ago in range(6, -1, -1)]
    daily = daily.set_index("sale_date").reindex(all_days, fill_value=0).reset_index()

    # A short label for the chart, for example "Mon 08 Dec".
    daily["day"] = pd.to_datetime(daily["sale_date"]).dt.strftime("%a %d %b")

    return daily[["sale_date", "day", "sales", "gross_profit"]]


# ---------------------------------------------------------------------------
# Step 3: inventory - adding, editing, and restocking products
# ---------------------------------------------------------------------------
def _run_write(query, params=()):
    """Run one INSERT/UPDATE query, save it, and close the connection.

    Returns (lastrowid, rowcount) in case the caller needs them.
    """
    connection = _connect()
    try:
        cursor = connection.execute(query, params)
        connection.commit()  # commit = actually save the change to the file
        return cursor.lastrowid, cursor.rowcount
    finally:
        connection.close()


def get_all_products():
    """Every product with the columns the inventory screen shows."""
    return _read_sql(
        """
        SELECT id, name, category, cost_price, selling_price,
               stock_qty, reorder_level, expiry_date
        FROM products
        ORDER BY name ASC
        """
    )


def get_product(product_id):
    """One product as a plain dict, or None if it no longer exists."""
    connection = _connect()
    try:
        row = connection.execute(
            """
            SELECT id, name, category, cost_price, selling_price,
                   stock_qty, reorder_level, expiry_date
            FROM products
            WHERE id = ?
            """,
            (product_id,),
        ).fetchone()
    finally:
        connection.close()
    return dict(row) if row is not None else None


def _check_product_values(name, cost_price, selling_price, stock_qty, reorder_level):
    """Stop obviously wrong input before it reaches the database."""
    if not name.strip():
        raise ValueError("Please type a product name.")
    if cost_price < 0 or selling_price < 0:
        raise ValueError("Prices cannot be negative.")
    if stock_qty < 0:
        raise ValueError("Units in stock cannot be negative.")
    if reorder_level < 0:
        raise ValueError("The reorder level cannot be negative.")


def add_product(name, category, cost_price, selling_price, stock_qty, reorder_level, expiry_date):
    """Add a new product and return its new id.

    expiry_date is a 'YYYY-MM-DD' text, or None for a product that does not
    expire.
    """
    _check_product_values(name, cost_price, selling_price, stock_qty, reorder_level)

    new_id, _ = _run_write(
        """
        INSERT INTO products
            (name, category, cost_price, selling_price, stock_qty, expiry_date, reorder_level)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            name.strip(),
            category.strip() or "Other",
            float(cost_price),
            float(selling_price),
            int(stock_qty),
            expiry_date,
            int(reorder_level),
        ),
    )
    return new_id


def update_product(product_id, name, category, cost_price, selling_price, stock_qty, reorder_level, expiry_date):
    """Change a product's details.

    Changing cost_price here only affects FUTURE sales. Every sale keeps the
    cost that was saved with it, so past profit stays exactly as it was.
    """
    _check_product_values(name, cost_price, selling_price, stock_qty, reorder_level)

    _, changed_rows = _run_write(
        """
        UPDATE products
        SET name = ?, category = ?, cost_price = ?, selling_price = ?,
            stock_qty = ?, reorder_level = ?, expiry_date = ?
        WHERE id = ?
        """,
        (
            name.strip(),
            category.strip() or "Other",
            float(cost_price),
            float(selling_price),
            int(stock_qty),
            int(reorder_level),
            expiry_date,
            product_id,
        ),
    )
    if changed_rows != 1:
        raise ValueError("That product no longer exists.")
    return product_id


def restock_product(product_id, extra_units):
    """Add units to a product's stock and return the new stock count."""
    if extra_units <= 0:
        raise ValueError("Please add at least 1 unit.")

    connection = _connect()
    try:
        cursor = connection.execute(
            "UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?",
            (int(extra_units), product_id),
        )
        if cursor.rowcount != 1:
            raise ValueError("That product no longer exists.")
        connection.commit()
        row = connection.execute(
            "SELECT stock_qty FROM products WHERE id = ?", (product_id,)
        ).fetchone()
    except Exception:
        connection.rollback()  # undo everything if anything went wrong
        raise
    finally:
        connection.close()

    return row["stock_qty"]


# ---------------------------------------------------------------------------
# Step 4: billing - recording a confirmed sale
# ---------------------------------------------------------------------------
def record_sale(cart):
    """Save a confirmed sale, reduce the stock, and return a small receipt.

    `cart` is a dict like {product_id: quantity}, for example {1: 2, 4: 1}.

    Everything happens in ONE transaction: if any line fails, no sale is saved
    and no stock is reduced. That is why the shopkeeper never ends up with
    half a bill.
    """
    if not cart:
        raise ValueError("The cart is empty, so there is nothing to bill.")

    connection = _connect()
    try:
        sale_date = date.today().isoformat()
        lines = []
        total = 0.0
        gross_profit = 0.0

        for product_id, quantity in cart.items():
            quantity = int(quantity)
            if quantity <= 0:
                raise ValueError("Quantity must be at least 1.")

            product = connection.execute(
                """
                SELECT name, cost_price, selling_price, stock_qty
                FROM products
                WHERE id = ?
                """,
                (product_id,),
            ).fetchone()
            if product is None:
                raise ValueError("A product in the cart no longer exists.")

            if quantity > product["stock_qty"]:
                raise ValueError(
                    f"Only {product['stock_qty']} unit(s) of {product['name']} left in "
                    f"stock, so you cannot sell {quantity}."
                )

            # Reduce the stock only if enough is still there. If no row is
            # changed, the stock was too low, so the whole sale is refused.
            cursor = connection.execute(
                "UPDATE products SET stock_qty = stock_qty - ? WHERE id = ? AND stock_qty >= ?",
                (quantity, product_id, quantity),
            )
            if cursor.rowcount != 1:
                raise ValueError(f"Not enough stock left for {product['name']}.")

            # The cost price is copied into the sale row. This is what keeps
            # old estimated gross profit correct after a cost price changes.
            connection.execute(
                """
                INSERT INTO sales (product_id, sale_date, quantity, unit_price, unit_cost)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    product_id,
                    sale_date,
                    quantity,
                    product["selling_price"],
                    product["cost_price"],
                ),
            )

            line_total = quantity * product["selling_price"]
            total += line_total
            gross_profit += quantity * (product["selling_price"] - product["cost_price"])
            lines.append(
                {
                    "name": product["name"],
                    "quantity": quantity,
                    "unit_price": product["selling_price"],
                    "line_total": line_total,
                }
            )

        connection.commit()
    except Exception:
        connection.rollback()  # undo the whole bill
        raise
    finally:
        connection.close()

    return {
        "sale_date": sale_date,
        "lines": lines,
        "line_count": len(lines),
        "total": total,
        "gross_profit": gross_profit,
    }


def get_recent_sales(limit=10):
    """The newest sale lines first, with the cost saved on each sale."""
    return _read_sql(
        """
        SELECT s.sale_date AS sale_date,
               p.name AS name,
               s.quantity AS quantity,
               s.unit_price AS unit_price,
               s.unit_cost AS unit_cost,
               s.quantity * s.unit_price AS line_total
        FROM sales AS s
        JOIN products AS p ON p.id = s.product_id
        ORDER BY s.id DESC
        LIMIT ?
        """,
        (int(limit),),
    )
