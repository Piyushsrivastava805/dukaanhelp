"""Dukaan Saathi - shopkeeper dashboard (demo data only).

Run it with:  streamlit run app.py

This file is the "screen": it only displays numbers.
All the database work lives in demo_data.py.
"""

import streamlit as st

import demo_data

st.set_page_config(
    page_title="Dukaan Saathi - Shopkeeper Dashboard",
    page_icon="🏪",
    layout="wide",
)

# Create the demo database on the very first run. After that this does nothing.
demo_data.ensure_demo_database()

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Dukaan Saathi - Shopkeeper Dashboard")

st.warning(
    "**Demo / sample data only.** This dashboard uses 8 fictional products and "
    "simulated sales for the last 7 days. No real shop, customer, order, or "
    "payment data is used anywhere in this app."
)

# ---------------------------------------------------------------------------
# Read the numbers (all from demo_data.py)
# ---------------------------------------------------------------------------
today_sales = demo_data.get_today_sales()
today_profit = demo_data.get_today_gross_profit()
low_stock = demo_data.get_low_stock_items()
expiring = demo_data.get_expiring_items()
expired = demo_data.get_expired_items()
last_7_days = demo_data.get_last_7_days()

# ---------------------------------------------------------------------------
# Today at a glance
# ---------------------------------------------------------------------------
st.subheader("Today at a glance (demo data)")

col1, col2, col3, col4 = st.columns(4)
col1.metric(
    "Today's sales (demo)",
    f"₹{today_sales:,.0f}",
    help="Total value of the sample sales recorded today.",
)
col2.metric(
    "Estimated gross profit (demo)",
    f"₹{today_profit:,.0f}",
    help=(
        "Sales revenue minus the product cost of the items sold. "
        "This does NOT include shop expenses such as rent, salaries, "
        "electricity, or transport, so it is not net profit."
    ),
)
col3.metric(
    "Low-stock items (demo)",
    len(low_stock),
    help="Products whose stock is at or below their reorder level.",
)
col4.metric(
    "Expiring in 7 days (demo)",
    len(expiring),
    help=(
        "Products expiring from today up to and including today + 7 days. "
        "Already-expired products are counted separately."
    ),
)

st.caption(
    "**Estimated gross profit** = sales revenue minus the product cost of the items sold. "
    "It excludes shop expenses such as rent, salaries, electricity, and transport."
)

# ---------------------------------------------------------------------------
# 7-day sales chart
# ---------------------------------------------------------------------------
st.subheader("Sales for the last 7 days (demo data)")

chart_data = last_7_days.rename(
    columns={
        "sales": "Sales (₹)",
        "gross_profit": "Estimated gross profit (₹)",
    }
).set_index("day")[["Sales (₹)", "Estimated gross profit (₹)"]]

st.bar_chart(chart_data)
st.caption(
    "Sample sales from 6 days ago up to and including today. "
    "Each bar is a ₹ amount, so the gap between the two bars is the product cost."
)

# ---------------------------------------------------------------------------
# Low stock and expiry tables
# ---------------------------------------------------------------------------
left, right = st.columns(2)

with left:
    st.subheader("Low stock (demo data)")
    st.caption("Low stock means units left are less than or equal to the reorder level.")
    if low_stock.empty:
        st.success("Nothing is running low right now.")
    else:
        st.dataframe(
            low_stock.rename(
                columns={
                    "name": "Product",
                    "category": "Category",
                    "stock_qty": "Units left",
                    "reorder_level": "Reorder at",
                }
            ),
            hide_index=True,
        )

with right:
    st.subheader("Expiring in the next 7 days (demo data)")
    st.caption(
        "Includes today through today + 7 days. "
        "Already-expired products are listed separately below."
    )
    if expiring.empty:
        st.success("Nothing expires in the next 7 days.")
    else:
        st.dataframe(
            expiring.rename(
                columns={
                    "name": "Product",
                    "expiry_date": "Expiry date",
                    "days_left": "Days left",
                    "stock_qty": "Units in stock",
                }
            ),
            hide_index=True,
        )

# ---------------------------------------------------------------------------
# Already expired (kept separate, never counted as "expiring soon")
# ---------------------------------------------------------------------------
st.subheader("Already expired - do not sell (demo data)")

if expired.empty:
    st.success("No expired products in the demo data.")
else:
    st.error(
        "These products are already past their expiry date. They are NOT counted "
        "in the 'Expiring in 7 days' figure above."
    )
    expired_table = expired.rename(
        columns={
            "name": "Product",
            "expiry_date": "Expiry date",
            "days_left": "Days since expiry",
            "stock_qty": "Units in stock",
        }
    )
    # days_left is negative for expired items; show it as a plain count instead.
    expired_table["Days since expiry"] = expired_table["Days since expiry"].abs()
    st.dataframe(expired_table, hide_index=True)

# ---------------------------------------------------------------------------
# Short explanation of the rules used
# ---------------------------------------------------------------------------
with st.expander("What do these numbers mean?"):
    st.markdown(
        "- **All figures on this page are demo / sample data.**\n"
        "- **Today's sales** - total value of the sample sales recorded today.\n"
        "- **Estimated gross profit** - sales revenue minus the product cost of the "
        "items sold. It does **not** subtract shop expenses such as rent, salaries, "
        "electricity, or transport, so it is not net profit.\n"
        "- **Low stock** - a product counts as low stock when its units left are less "
        "than or equal to its reorder level.\n"
        "- **Expiring in the next 7 days** - includes today through today + 7 days.\n"
        "- **Already expired** - shown separately, and never counted as expiring soon.\n"
        "- The sample data lives in `demo_shop.db`, which is created automatically on "
        "the first run and ignored by git."
    )
