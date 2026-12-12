"""Demo data for the Dukaan Saathi shopkeeper dashboard.

This file is the "data layer". It does five jobs:

1. Creates a small SQLite database file (demo_shop.db) on the first run.
2. Fills it with 8 fictional products and sample sales for the last 7 days.
3. Answers a few simple questions, such as "what were today's sales?".
4. Saves changes: adding and editing products, restocking, and recording sales.
5. Keeps demo customer orders and moves them from Pending to Delivered.
6. Stores demo customer reviews and counts repeat demo customers.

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

# The delivery radius is a shop setting, so it lives in the database instead of
# being hard-coded. 3 km is the starting value the first time the app runs.
DELIVERY_RADIUS_KM = 3.0
DELIVERY_RADIUS_SETTING = "delivery_radius_km"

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


def _is_expired(expiry_date, on_date):
    """True only if the expiry date has already passed.

    A product expires at the END of its expiry date, so it can still be sold
    on that day. None means the product does not expire at all.
    """
    return expiry_date is not None and expiry_date < on_date


def _create_bill(connection, bill_date, bill_kind, total):
    """Save one bill row and return its number.

    bills.bill_no is an INTEGER PRIMARY KEY AUTOINCREMENT, which means SQLite
    hands out the next number by itself. No two bills can ever get the same
    number, and every sale line of that bill stores the same number.

    bill_kind says where the bill came from: "counter" for the billing tab,
    "order" for a delivered customer order, "demo-legacy" for the sample sales
    that were saved before bill numbers existed.
    """
    cursor = connection.execute(
        "INSERT INTO bills (bill_date, bill_kind, total) VALUES (?, ?, ?)",
        (bill_date, bill_kind, float(total)),
    )
    return cursor.lastrowid


def format_bill_no(bill_no):
    """Turn a stored bill number into a label, for example BILL-0007."""
    if bill_no is None or pd.isna(bill_no):
        return "-"
    return f"BILL-{int(bill_no):04d}"


def format_order_no(order_id):
    """Turn a stored order id into a label, for example ORD-0003."""
    return f"ORD-{int(order_id):04d}"


# ---------------------------------------------------------------------------
# Step 1: create the tables and add the demo data (first run only)
# ---------------------------------------------------------------------------
def _add_missing_columns(connection):
    """Add columns that newer versions of this app need.

    An older demo_shop.db was created before sales.unit_cost and sales.bill_no
    existed. This only ADDS those columns. No row is deleted and no saved sale
    is changed, so your existing demo sales are kept exactly as they are.

    The same idea is used for orders.customer_id, which the review and
    repeat-customer feature needs. Adding a column never touches the products,
    sales, bills, or orders that are already saved.
    """
    column_names = [row["name"] for row in connection.execute("PRAGMA table_info(sales)")]
    if "unit_cost" not in column_names:
        connection.execute("ALTER TABLE sales ADD COLUMN unit_cost REAL")
    if "bill_no" not in column_names:
        connection.execute("ALTER TABLE sales ADD COLUMN bill_no INTEGER")

    order_columns = [
        row["name"] for row in connection.execute("PRAGMA table_info(orders)")
    ]
    if "customer_id" not in order_columns:
        connection.execute("ALTER TABLE orders ADD COLUMN customer_id TEXT")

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


def _backfill_demo_customer_ids(connection):
    """Give every older order its stable fictional customer ID.

    Only orders whose customer_id is still empty are filled in, so an order
    that already has an ID is never changed and the counts stay stable.
    """
    old_orders = connection.execute(
        "SELECT id FROM orders WHERE customer_id IS NULL OR customer_id = ''"
    ).fetchall()

    for row in old_orders:
        connection.execute(
            "UPDATE orders SET customer_id = ? WHERE id = ?",
            (_demo_customer_id_for_order(row["id"]), row["id"]),
        )


def _backfill_bill_numbers(connection):
    """Give every older sale row a bill number, so no sale is left without one.

    Sales saved before bill numbers existed each get their own bill, because
    each of those rows was recorded on its own. The sale rows themselves are
    never changed; only the new bill_no column is filled in.
    """
    old_rows = connection.execute(
        """
        SELECT id, sale_date, quantity, unit_price
        FROM sales
        WHERE bill_no IS NULL
        ORDER BY id
        """
    ).fetchall()

    for row in old_rows:
        bill_no = _create_bill(
            connection,
            row["sale_date"],
            "demo-legacy",
            row["quantity"] * row["unit_price"],
        )
        connection.execute(
            "UPDATE sales SET bill_no = ? WHERE id = ?", (bill_no, row["id"])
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
                unit_cost  REAL,
                bill_no    INTEGER
            )
            """
        )
        # One row per confirmed bill. Every sale line of that bill shares its number.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS bills (
                bill_no   INTEGER PRIMARY KEY AUTOINCREMENT,
                bill_date TEXT NOT NULL,
                bill_kind TEXT NOT NULL,
                total     REAL NOT NULL
            )
            """
        )
        # One row per demo customer order.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                order_date    TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                fulfilment    TEXT NOT NULL,
                distance_km   REAL,
                status        TEXT NOT NULL,
                total         REAL NOT NULL,
                stock_taken   INTEGER NOT NULL DEFAULT 0,
                sale_recorded INTEGER NOT NULL DEFAULT 0,
                bill_no       INTEGER
            )
            """
        )
        # The products inside each order.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS order_items (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id   INTEGER NOT NULL,
                product_id INTEGER NOT NULL,
                name       TEXT NOT NULL,
                quantity   INTEGER NOT NULL,
                unit_price REAL NOT NULL
            )
            """
        )
        # Small key/value notebook for shop settings, such as the delivery radius.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )

        # One row per demo order that the demo customer rated. order_id is
        # UNIQUE, which is what stops one order being reviewed twice.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS reviews (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id    INTEGER NOT NULL UNIQUE,
                customer_id TEXT NOT NULL,
                rating      INTEGER NOT NULL,
                comment     TEXT,
                review_date TEXT NOT NULL
            )
            """
        )

        _add_missing_columns(connection)
        _backfill_demo_customer_ids(connection)

        already_seeded = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        if already_seeded == 0:
            _insert_demo_data(connection)

        # Runs after seeding too, so the sample sales also get a bill number.
        _backfill_bill_numbers(connection)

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

    Expired products are refused here as well as on screen, because stock can
    sit on the shelf for days after the shopkeeper last looked at the screen.
    """
    if not cart:
        raise ValueError("The cart is empty, so there is nothing to bill.")

    connection = _connect()
    try:
        sale_date = date.today().isoformat()
        lines = []
        sale_rows = []
        total = 0.0
        gross_profit = 0.0

        for product_id, quantity in cart.items():
            quantity = int(quantity)
            if quantity <= 0:
                raise ValueError("Quantity must be at least 1.")

            product = connection.execute(
                """
                SELECT name, cost_price, selling_price, stock_qty, expiry_date
                FROM products
                WHERE id = ?
                """,
                (product_id,),
            ).fetchone()
            if product is None:
                raise ValueError("A product in the cart no longer exists.")

            if _is_expired(product["expiry_date"], sale_date):
                raise ValueError(
                    f"{product['name']} expired on {product['expiry_date']}, so it "
                    f"cannot be sold. Remove it from the cart and from the stock."
                )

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
            sale_rows.append(
                (product_id, quantity, product["selling_price"], product["cost_price"])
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

        # One bill number for the whole bill, shared by every line in it.
        bill_no = _create_bill(connection, sale_date, "counter", total)
        for product_id, quantity, unit_price, unit_cost in sale_rows:
            connection.execute(
                """
                INSERT INTO sales
                    (product_id, sale_date, quantity, unit_price, unit_cost, bill_no)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (product_id, sale_date, quantity, unit_price, unit_cost, bill_no),
            )

        connection.commit()
    except Exception:
        connection.rollback()  # undo the whole bill
        raise
    finally:
        connection.close()

    return {
        "bill_no": bill_no,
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
        SELECT s.bill_no AS bill_no,
               s.sale_date AS sale_date,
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


# ---------------------------------------------------------------------------
# Step 5: which products may be sold right now
# ---------------------------------------------------------------------------
def get_sellable_products():
    """Products that can be sold right now: in stock and not past expiry.

    A product that expires today can still be sold today, because it expires at
    the end of that day. One that expired yesterday cannot be sold at all.

    The check is written in SQL so that the screen and the database always
    agree on what "expired" means, instead of each one guessing.
    """
    return _read_sql(
        """
        SELECT id, name, category, cost_price, selling_price,
               stock_qty, reorder_level, expiry_date
        FROM products
        WHERE stock_qty > 0
          AND (expiry_date IS NULL OR expiry_date >= ?)
        ORDER BY name ASC
        """,
        (date.today().isoformat(),),
    )


# ---------------------------------------------------------------------------
# Step 6: shop settings (the delivery radius)
# ---------------------------------------------------------------------------
def get_setting(key, default):
    """Read one saved setting, or return `default` if it was never saved."""
    rows = _read_sql("SELECT value FROM settings WHERE key = ?", (key,))
    return default if rows.empty else rows["value"].iloc[0]


def set_setting(key, value):
    """Save one setting. Saving the same key again simply replaces the old value."""
    _run_write(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (key, str(value)),
    )


def get_delivery_radius_km():
    """The delivery radius in km. It starts at DELIVERY_RADIUS_KM (3 km)."""
    return float(get_setting(DELIVERY_RADIUS_SETTING, DELIVERY_RADIUS_KM))


def set_delivery_radius_km(radius_km):
    """Change the delivery radius. It must be more than 0 km."""
    radius_km = float(radius_km)
    if radius_km <= 0:
        raise ValueError("The delivery radius must be more than 0 km.")
    set_setting(DELIVERY_RADIUS_SETTING, radius_km)
    return radius_km


# ---------------------------------------------------------------------------
# Step 7: demo customer orders
# ---------------------------------------------------------------------------
# The order flow, in order. "Out for delivery" only makes sense for delivery,
# so a pickup order goes straight from Ready to Delivered.
PICKUP_FLOW = ["Pending", "Accepted", "Preparing", "Ready", "Delivered"]
DELIVERY_FLOW = [
    "Pending",
    "Accepted",
    "Preparing",
    "Ready",
    "Out for delivery",
    "Delivered",
]
ORDER_STATUSES = [
    "Pending",
    "Accepted",
    "Preparing",
    "Ready",
    "Out for delivery",
    "Delivered",
    "Cancelled",
]

# There are no real customers in this app, so every order uses the same
# fictional name. The order number is what tells two orders apart.
DEMO_CUSTOMER = "Demo customer"

# Fictional customer IDs, used ONLY to count repeat customers. They are labels,
# not people: no name, phone number, address, or other real detail is stored or
# shown anywhere. Orders take one of these IDs in turn, so the same demo
# customer naturally comes back and the repeat count means something.
DEMO_CUSTOMERS = [f"DEMO-CUST-{number:02d}" for number in range(1, 6)]


def _demo_customer_id_for_order(order_id):
    """The fictional customer ID for one order, chosen by its order number.

    Taking the IDs in turn (order 1 -> ID 01, order 6 -> ID 01 again) keeps the
    choice STABLE: the same order always belongs to the same demo customer, so
    the repeat-customer count does not jump around between page reloads.
    """
    return DEMO_CUSTOMERS[(int(order_id) - 1) % len(DEMO_CUSTOMERS)]


def get_orders():
    """All orders, newest first, as a table for the shop view."""
    return _read_sql(
        """
        SELECT id, order_date, customer_name, fulfilment, distance_km, status,
               total, stock_taken, sale_recorded, bill_no
        FROM orders
        ORDER BY id DESC
        """
    )


def get_order(order_id):
    """One order as a plain dict, or None if it does not exist."""
    connection = _connect()
    try:
        row = connection.execute(
            """
            SELECT id, order_date, customer_name, fulfilment, distance_km, status,
                   total, stock_taken, sale_recorded, bill_no
            FROM orders
            WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
    finally:
        connection.close()
    return dict(row) if row is not None else None


def get_order_items(order_id):
    """The product lines inside one order."""
    return _read_sql(
        """
        SELECT product_id, name, quantity, unit_price,
               quantity * unit_price AS line_total
        FROM order_items
        WHERE order_id = ?
        ORDER BY id ASC
        """,
        (order_id,),
    )


def get_next_statuses(order):
    """The statuses this order is allowed to move to next.

    An order moves one step forward in its flow, or it can be cancelled - but
    only while it has not been delivered yet. Accepting the order again is not
    offered, which is what stops the stock being taken twice.
    """
    status = order["status"]
    if status in ("Delivered", "Cancelled"):
        return []

    flow = DELIVERY_FLOW if order["fulfilment"] == "Delivery" else PICKUP_FLOW
    options = []
    if status in flow:
        next_index = flow.index(status) + 1
        if next_index < len(flow):
            options.append(flow[next_index])
    options.append("Cancelled")
    return options


def create_order(items, fulfilment, distance_km=None):
    """Save a new demo order as Pending, and return a small summary.

    `items` is a dict like {product_id: quantity}.

    Placing an order does NOT reduce the stock. The stock is only taken when
    the shop accepts the order, so an order that is never accepted never
    touches the shelves.
    """
    if not items:
        raise ValueError("Choose at least one product for the order.")

    if fulfilment not in ("Pickup", "Delivery"):
        raise ValueError("Please choose pickup or delivery.")

    # The radius is checked here too, not only on the screen, so a delivery
    # outside the radius can never be saved by any route.
    if fulfilment == "Delivery":
        if distance_km is None or float(distance_km) <= 0:
            raise ValueError("Please enter the approximate distance in km.")
        radius = get_delivery_radius_km()
        if float(distance_km) > radius:
            raise ValueError(
                f"That address is about {float(distance_km):g} km away, which is "
                f"outside the {radius:g} km delivery radius. Pickup is still available."
            )
        distance_value = float(distance_km)
    else:
        distance_value = None

    connection = _connect()
    try:
        order_date = date.today().isoformat()
        rows = []
        total = 0.0

        for product_id, quantity in items.items():
            quantity = int(quantity)
            if quantity <= 0:
                raise ValueError("Quantity must be at least 1.")

            product = connection.execute(
                """
                SELECT name, selling_price, stock_qty, expiry_date
                FROM products
                WHERE id = ?
                """,
                (product_id,),
            ).fetchone()
            if product is None:
                raise ValueError("A product in the order no longer exists.")

            if _is_expired(product["expiry_date"], order_date):
                raise ValueError(
                    f"{product['name']} has expired, so it cannot be ordered."
                )

            # A first availability check, so the customer is told straight away.
            # The real check happens again when the shop accepts the order.
            if quantity > product["stock_qty"]:
                raise ValueError(
                    f"Only {product['stock_qty']} unit(s) of {product['name']} are "
                    f"in stock, so you cannot order {quantity}."
                )

            total += quantity * product["selling_price"]
            rows.append(
                (product_id, product["name"], quantity, product["selling_price"])
            )

        cursor = connection.execute(
            """
            INSERT INTO orders
                (order_date, customer_name, fulfilment, distance_km, status,
                 total, stock_taken, sale_recorded)
            VALUES (?, ?, ?, ?, ?, ?, 0, 0)
            """,
            (
                order_date,
                DEMO_CUSTOMER,
                fulfilment,
                distance_value,
                "Pending",
                total,
            ),
        )
        order_id = cursor.lastrowid

        # Give the new order its stable fictional customer ID. This is a label
        # used to count repeat customers, not a real person.
        connection.execute(
            "UPDATE orders SET customer_id = ? WHERE id = ?",
            (_demo_customer_id_for_order(order_id), order_id),
        )

        for product_id, name, quantity, unit_price in rows:
            connection.execute(
                """
                INSERT INTO order_items (order_id, product_id, name, quantity, unit_price)
                VALUES (?, ?, ?, ?, ?)
                """,
                (order_id, product_id, name, quantity, unit_price),
            )

        connection.commit()
    except Exception:
        connection.rollback()  # nothing is saved if anything went wrong
        raise
    finally:
        connection.close()

    return {
        "order_id": order_id,
        "order_no": format_order_no(order_id),
        "status": "Pending",
        "fulfilment": fulfilment,
        "distance_km": distance_value,
        "total": total,
        "line_count": len(rows),
    }


def set_order_status(order_id, new_status):
    """Move an order to its next status and do the matching stock/sale work.

    The rules that keep stock changes happening only once:

    * Pending -> Accepted   : the stock is taken, once.
    * Preparing, Ready, Out for delivery : nothing happens to the stock.
    * Delivered             : the sale is recorded, once, with its own bill.
    * Cancelled             : the stock is given back, but only if it had been
                              taken, and never after delivery.

    Everything runs inside ONE transaction, so a half-finished order is
    impossible.
    """
    connection = _connect()
    try:
        order = connection.execute(
            """
            SELECT id, fulfilment, status, stock_taken, sale_recorded, bill_no
            FROM orders
            WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
        if order is None:
            raise ValueError("That order no longer exists.")

        old_status = order["status"]
        if new_status not in get_next_statuses(order):
            raise ValueError(
                f"An order that is '{old_status}' cannot move to '{new_status}'."
            )

        items = connection.execute(
            """
            SELECT product_id, name, quantity, unit_price
            FROM order_items
            WHERE order_id = ?
            ORDER BY id
            """,
            (order_id,),
        ).fetchall()

        bill_no = order["bill_no"]
        today_iso = date.today().isoformat()

        if new_status == "Accepted":
            # Take the stock now - this is the only place stock goes down for
            # an order, and it can only happen once.
            for item in items:
                product = connection.execute(
                    """
                    SELECT name, cost_price, stock_qty, expiry_date
                    FROM products
                    WHERE id = ?
                    """,
                    (item["product_id"],),
                ).fetchone()
                if product is None:
                    raise ValueError(f"{item['name']} is no longer in the inventory.")

                if _is_expired(product["expiry_date"], today_iso):
                    raise ValueError(
                        f"{item['name']} has expired, so this order cannot be accepted."
                    )

                cursor = connection.execute(
                    "UPDATE products SET stock_qty = stock_qty - ? "
                    "WHERE id = ? AND stock_qty >= ?",
                    (item["quantity"], item["product_id"], item["quantity"]),
                )
                if cursor.rowcount != 1:
                    raise ValueError(f"Not enough stock left for {item['name']}.")

        elif new_status == "Delivered":
            # Record the sale once, and only once.
            if order["sale_recorded"]:
                raise ValueError("This order has already been recorded as a sale.")
            if not order["stock_taken"]:
                raise ValueError("Accept the order first, so its stock is taken.")

            order_total = sum(item["quantity"] * item["unit_price"] for item in items)
            bill_no = _create_bill(connection, today_iso, "order", order_total)

            for item in items:
                # The cost is read now, when the sale is recorded, so the
                # dashboard's estimated gross profit uses the real cost of the
                # goods that just left the shop.
                product = connection.execute(
                    "SELECT cost_price FROM products WHERE id = ?",
                    (item["product_id"],),
                ).fetchone()
                unit_cost = product["cost_price"] if product is not None else 0.0

                connection.execute(
                    """
                    INSERT INTO sales
                        (product_id, sale_date, quantity, unit_price, unit_cost, bill_no)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["product_id"],
                        today_iso,
                        item["quantity"],
                        item["unit_price"],
                        unit_cost,
                        bill_no,
                    ),
                )

        elif new_status == "Cancelled":
            if order["sale_recorded"]:
                raise ValueError(
                    "This order was already delivered, so it cannot be cancelled."
                )
            # Give the stock back, but only if it was taken in the first place.
            if order["stock_taken"]:
                for item in items:
                    connection.execute(
                        "UPDATE products SET stock_qty = stock_qty + ? WHERE id = ?",
                        (item["quantity"], item["product_id"]),
                    )

        if new_status == "Accepted":
            stock_taken = 1
        elif new_status == "Cancelled":
            stock_taken = 0
        else:
            stock_taken = order["stock_taken"]

        sale_recorded = 1 if new_status == "Delivered" else order["sale_recorded"]

        # "AND status = ?" makes sure the order has not changed since it was
        # read. If it has, nothing is saved and the page is reloaded.
        cursor = connection.execute(
            """
            UPDATE orders
            SET status = ?, stock_taken = ?, sale_recorded = ?, bill_no = ?
            WHERE id = ? AND status = ?
            """,
            (
                new_status,
                stock_taken,
                sale_recorded,
                bill_no,
                order_id,
                old_status,
            ),
        )
        if cursor.rowcount != 1:
            raise ValueError(
                "This order was changed somewhere else. Please reload the page."
            )

        connection.commit()
    except Exception:
        connection.rollback()  # undo everything if anything went wrong
        raise
    finally:
        connection.close()

    return get_order(order_id)


# ---------------------------------------------------------------------------
# Step 8: demo customer reviews and repeat-customer insight
# ---------------------------------------------------------------------------
# A review is a star rating (1-5) plus an optional short comment, left on a
# DELIVERED demo order. Everything here is sample data about fictional
# customers: no names, phone numbers, addresses, or real people are involved.
REVIEW_MIN_RATING = 1
REVIEW_MAX_RATING = 5
REVIEW_MAX_COMMENT = 300


def get_reviewable_orders():
    """Delivered demo orders that have not been reviewed yet, newest first."""
    return _read_sql(
        """
        SELECT orders.id AS order_id,
               orders.order_date,
               orders.fulfilment,
               orders.total
        FROM orders
        LEFT JOIN reviews ON reviews.order_id = orders.id
        WHERE orders.status = 'Delivered'
          AND reviews.order_id IS NULL
        ORDER BY orders.id DESC
        """
    )


def add_review(order_id, rating, comment=None):
    """Save one demo review for a delivered order.

    A plain ValueError is raised (with a message fit for the screen) when the
    order is not delivered, has already been reviewed, or the rating is not a
    whole number from 1 to 5. Everything happens in one transaction, so a
    half-saved review is impossible.
    """
    try:
        rating = int(rating)
    except (TypeError, ValueError):
        raise ValueError("Please choose a rating from 1 to 5 stars.") from None

    if not REVIEW_MIN_RATING <= rating <= REVIEW_MAX_RATING:
        raise ValueError("Please choose a rating from 1 to 5 stars.")

    comment = (comment or "").strip()
    if len(comment) > REVIEW_MAX_COMMENT:
        raise ValueError(
            f"Please keep the review under {REVIEW_MAX_COMMENT} characters."
        )

    connection = _connect()
    try:
        order = connection.execute(
            "SELECT id, status, customer_id FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if order is None:
            raise ValueError("That order no longer exists.")

        # Only a delivered order can be rated: before delivery there is nothing
        # for the customer to judge.
        if order["status"] != "Delivered":
            raise ValueError("Only a delivered order can be reviewed.")

        already = connection.execute(
            "SELECT id FROM reviews WHERE order_id = ?", (order_id,)
        ).fetchone()
        if already is not None:
            raise ValueError("This order has already been reviewed.")

        # Fall back to the stable ID in case an order was saved before the
        # customer_id column existed.
        customer_id = order["customer_id"] or _demo_customer_id_for_order(order_id)

        connection.execute(
            """
            INSERT INTO reviews (order_id, customer_id, rating, comment, review_date)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                order_id,
                customer_id,
                rating,
                comment or None,
                date.today().isoformat(),
            ),
        )
        connection.commit()
    except Exception:
        connection.rollback()  # nothing is saved if anything went wrong
        raise
    finally:
        connection.close()

    return {
        "order_id": order_id,
        "order_no": format_order_no(order_id),
        "rating": rating,
        "comment": comment,
    }


def get_reviews(limit=20):
    """The most recent demo reviews, for the shopkeeper's own list.

    The demo customer ID is deliberately NOT returned. The shopkeeper sees the
    rating, the comment, and which order it belongs to - not who left it.
    """
    return _read_sql(
        """
        SELECT order_id, rating, comment, review_date
        FROM reviews
        ORDER BY id DESC
        LIMIT ?
        """,
        (int(limit),),
    )


def get_review_summary():
    """The three aggregate numbers the shopkeeper is shown.

    Returns a small dict:

    * review_count          - how many demo reviews were left.
    * average_rating        - their average, or 0.0 when there are none.
    * repeat_customer_count - demo customers with two or more DELIVERED orders.

    Only counts and an average are returned, never a customer's own rows, so no
    individual customer detail leaves this function.
    """
    connection = _connect()
    try:
        totals = connection.execute(
            "SELECT COUNT(*) AS review_count, AVG(rating) AS average_rating FROM reviews"
        ).fetchone()

        repeat_customers = connection.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT customer_id
                FROM orders
                WHERE status = 'Delivered' AND customer_id IS NOT NULL
                GROUP BY customer_id
                HAVING COUNT(*) >= 2
            )
            """
        ).fetchone()[0]
    finally:
        connection.close()

    return {
        "review_count": int(totals["review_count"] or 0),
        "average_rating": float(totals["average_rating"] or 0.0),
        "repeat_customer_count": int(repeat_customers or 0),
    }
