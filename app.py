"""Dukaan Saathi - shopkeeper dashboard, inventory, and billing (demo data only).

Run it with:  streamlit run app.py

This file is the "screen": it only displays numbers and collects input.
All the database work lives in demo_data.py.

The page has three tabs:
  1. Dashboard  - today's numbers, the 7-day chart, low stock, expiry
  2. Inventory  - add, edit, and restock products
  3. New sale   - build a cart, review the bill, confirm the sale
"""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

import demo_data

st.set_page_config(
    page_title="Dukaan Saathi - Shopkeeper Dashboard",
    page_icon="🏪",
    layout="wide",
)

# Create the demo database on the very first run. After that this does nothing,
# except add any new column a newer version of the app needs.
demo_data.ensure_demo_database()


# ---------------------------------------------------------------------------
# Small helpers used by more than one tab
# ---------------------------------------------------------------------------
def money(amount):
    """Show a rupee amount with 2 decimals, for example ₹1,250.00."""
    return f"₹{amount:,.2f}"


def show_flash(area):
    """Show a short "it worked" message once, then forget it.

    After saving something we call st.rerun(), which redraws the page from the
    top. A message saved in st.session_state survives that redraw, so we can
    still show it on the fresh page.
    """
    message = st.session_state.pop(f"flash_{area}", None)
    if message:
        st.success(message)


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Dukaan Saathi - Shopkeeper Dashboard")

st.warning(
    "**Demo / sample data only.** This app uses fictional products and simulated "
    "sales. You can now add and edit products, restock them, and record sample "
    "sales, but no real shop, customer, order, or payment data is used anywhere. "
    "No real money moves."
)

tab_dashboard, tab_inventory, tab_billing = st.tabs(
    ["📊 Dashboard", "📦 Inventory", "🧾 New sale (billing)"]
)

# ===========================================================================
# TAB 1 - the dashboard that already existed
# ===========================================================================
with tab_dashboard:
    # -----------------------------------------------------------------------
    # Read the numbers (all from demo_data.py)
    # -----------------------------------------------------------------------
    today_sales = demo_data.get_today_sales()
    today_profit = demo_data.get_today_gross_profit()
    low_stock = demo_data.get_low_stock_items()
    expiring = demo_data.get_expiring_items()
    expired = demo_data.get_expired_items()
    last_7_days = demo_data.get_last_7_days()

    # -----------------------------------------------------------------------
    # Today at a glance
    # -----------------------------------------------------------------------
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

    # -----------------------------------------------------------------------
    # 7-day sales chart
    # -----------------------------------------------------------------------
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

    # -----------------------------------------------------------------------
    # Low stock and expiry tables
    # -----------------------------------------------------------------------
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

    # -----------------------------------------------------------------------
    # Already expired (kept separate, never counted as "expiring soon")
    # -----------------------------------------------------------------------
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

    # -----------------------------------------------------------------------
    # Short explanation of the rules used
    # -----------------------------------------------------------------------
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

# ===========================================================================
# TAB 2 - inventory: add, edit, restock
# ===========================================================================
with tab_inventory:
    st.subheader("Inventory (demo data)")
    st.caption(
        "Add fictional products, correct an existing one, or top up its stock. "
        "Stock is counted in units."
    )
    show_flash("inventory")

    products = demo_data.get_all_products()

    if products.empty:
        st.info("There are no products yet. Add the first one below.")
    else:
        st.dataframe(
            products.rename(
                columns={
                    "id": "ID",
                    "name": "Product",
                    "category": "Category",
                    "cost_price": "Cost (₹)",
                    "selling_price": "Selling (₹)",
                    "stock_qty": "Units left",
                    "reorder_level": "Reorder at",
                    "expiry_date": "Expiry date",
                }
            ),
            hide_index=True,
        )

    # "Name (#3)" -> 3, used by the edit and restock boxes below.
    product_choices = {
        f"{row['name']} (#{row['id']})": row["id"] for row in products.to_dict("records")
    }

    st.divider()
    add_col, edit_col = st.columns(2)

    # -----------------------------------------------------------------------
    # Add a new product
    # -----------------------------------------------------------------------
    with add_col:
        st.markdown("#### Add a new product")

        with st.form("add_product_form", clear_on_submit=True):
            new_name = st.text_input("Product name", placeholder="Dukaan Fresh Curd 500g")
            new_category = st.text_input("Category", value="Staples")
            new_cost = st.number_input(
                "Cost price (₹) - what you pay for one unit",
                min_value=0.0,
                value=20.0,
                step=1.0,
                format="%.2f",
            )
            new_price = st.number_input(
                "Selling price (₹) - what the customer pays",
                min_value=0.0,
                value=25.0,
                step=1.0,
                format="%.2f",
            )
            new_stock = st.number_input("Units in stock", min_value=0, value=10, step=1)
            new_reorder = st.number_input("Reorder level (units)", min_value=0, value=5, step=1)
            new_no_expiry = st.checkbox("This product does not expire", value=True)
            new_expiry = st.date_input(
                "Expiry date",
                value=date.today() + timedelta(days=30),
                disabled=new_no_expiry,
            )
            add_clicked = st.form_submit_button("Add product")

        if add_clicked:
            try:
                demo_data.add_product(
                    name=new_name,
                    category=new_category,
                    cost_price=new_cost,
                    selling_price=new_price,
                    stock_qty=new_stock,
                    reorder_level=new_reorder,
                    expiry_date=None if new_no_expiry else new_expiry.isoformat(),
                )
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state["flash_inventory"] = f"Added **{new_name}** to the inventory."
                st.rerun()

    # -----------------------------------------------------------------------
    # Edit an existing product
    # -----------------------------------------------------------------------
    with edit_col:
        st.markdown("#### Edit an existing product")

        if not product_choices:
            st.info("Add a product first, then you can edit it here.")
        else:
            chosen_label = st.selectbox(
                "Choose a product", list(product_choices), key="edit_choice"
            )
            chosen_id = product_choices[chosen_label]
            chosen = demo_data.get_product(chosen_id)

            # Every widget key includes the product id. When you pick a
            # different product the widgets count as brand new ones, so they
            # start with that product's real values instead of keeping the
            # previous product's numbers.
            with st.form(f"edit_product_form_{chosen_id}"):
                edit_name = st.text_input(
                    "Product name", value=chosen["name"], key=f"edit_name_{chosen_id}"
                )
                edit_category = st.text_input(
                    "Category", value=chosen["category"], key=f"edit_category_{chosen_id}"
                )
                edit_cost = st.number_input(
                    "Cost price (₹)",
                    min_value=0.0,
                    value=float(chosen["cost_price"]),
                    step=1.0,
                    format="%.2f",
                    key=f"edit_cost_{chosen_id}",
                )
                edit_price = st.number_input(
                    "Selling price (₹)",
                    min_value=0.0,
                    value=float(chosen["selling_price"]),
                    step=1.0,
                    format="%.2f",
                    key=f"edit_price_{chosen_id}",
                )
                edit_stock = st.number_input(
                    "Units in stock",
                    min_value=0,
                    value=int(chosen["stock_qty"]),
                    step=1,
                    key=f"edit_stock_{chosen_id}",
                )
                edit_reorder = st.number_input(
                    "Reorder level (units)",
                    min_value=0,
                    value=int(chosen["reorder_level"]),
                    step=1,
                    key=f"edit_reorder_{chosen_id}",
                )

                had_expiry = chosen["expiry_date"] is not None
                edit_no_expiry = st.checkbox(
                    "This product does not expire",
                    value=not had_expiry,
                    key=f"edit_no_expiry_{chosen_id}",
                )
                edit_expiry = st.date_input(
                    "Expiry date",
                    value=(
                        date.fromisoformat(chosen["expiry_date"])
                        if had_expiry
                        else date.today() + timedelta(days=30)
                    ),
                    disabled=edit_no_expiry,
                    key=f"edit_expiry_{chosen_id}",
                )
                save_clicked = st.form_submit_button("Save changes")

            st.caption(
                "Changing the cost price only affects **future** sales. Every sale keeps "
                "the cost it was saved with, so past estimated gross profit does not change."
            )

            if save_clicked:
                try:
                    demo_data.update_product(
                        product_id=chosen_id,
                        name=edit_name,
                        category=edit_category,
                        cost_price=edit_cost,
                        selling_price=edit_price,
                        stock_qty=edit_stock,
                        reorder_level=edit_reorder,
                        expiry_date=None if edit_no_expiry else edit_expiry.isoformat(),
                    )
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.session_state["flash_inventory"] = (
                        f"Saved changes to **{edit_name}**."
                    )
                    st.rerun()

    # -----------------------------------------------------------------------
    # Restock a product
    # -----------------------------------------------------------------------
    st.divider()
    st.markdown("#### Restock a product")
    st.caption("Quick top-up: this only adds units to the stock you already have.")

    if not product_choices:
        st.info("Add a product first, then you can restock it here.")
    else:
        with st.form("restock_form"):
            restock_label = st.selectbox("Product to restock", list(product_choices))
            restock_units = st.number_input("Units to add", min_value=1, value=10, step=1)
            restock_clicked = st.form_submit_button("Add stock")

        if restock_clicked:
            try:
                new_total = demo_data.restock_product(
                    product_choices[restock_label], restock_units
                )
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state["flash_inventory"] = (
                    f"Added {restock_units} unit(s) to **{restock_label}**. "
                    f"It now has {new_total} in stock."
                )
                st.rerun()

# ===========================================================================
# TAB 3 - new sale: cart, review, confirm
# ===========================================================================
with tab_billing:
    st.subheader("New sale (demo data)")
    st.caption(
        "Pick products, review the bill, then confirm. Confirming records the sale and "
        "reduces the stock. This is sample data - no real money moves."
    )
    st.caption(
        "This first version checks stock only. It does not block expired products yet."
    )
    show_flash("billing")

    # The cart lives in st.session_state, so it survives the page redrawing
    # itself every time you click something. It is {product_id: quantity}.
    if "cart" not in st.session_state:
        st.session_state["cart"] = {}
    cart = st.session_state["cart"]

    products = demo_data.get_all_products()
    sellable = products[products["stock_qty"] > 0]

    pick_col, bill_col = st.columns(2)

    # -----------------------------------------------------------------------
    # Step 1: pick products
    # -----------------------------------------------------------------------
    with pick_col:
        st.markdown("#### 1. Pick products")

        if sellable.empty:
            st.info("No product has stock left. Restock something in the Inventory tab first.")
        else:
            product_labels = {
                f"{row['name']} - {money(row['selling_price'])} each "
                f"({row['stock_qty']} in stock)": row["id"]
                for row in sellable.to_dict("records")
            }
            picked_label = st.selectbox("Product", list(product_labels), key="bill_product")
            picked_id = product_labels[picked_label]
            picked = demo_data.get_product(picked_id)

            already_in_cart = cart.get(picked_id, 0)
            still_available = picked["stock_qty"] - already_in_cart

            if still_available <= 0:
                st.warning("All remaining stock of this product is already in the cart.")
            else:
                # The key includes the number still available. When that number
                # changes, this counts as a new box, so it starts again at 1 and
                # can never ask for more than there is.
                quantity = st.number_input(
                    f"Quantity (max {still_available})",
                    min_value=1,
                    max_value=still_available,
                    value=1,
                    step=1,
                    key=f"bill_qty_{picked_id}_{still_available}",
                )
                if st.button("Add to cart"):
                    cart[picked_id] = already_in_cart + int(quantity)
                    st.rerun()

    # -----------------------------------------------------------------------
    # Step 2: review the bill and confirm
    # -----------------------------------------------------------------------
    with bill_col:
        st.markdown("#### 2. Review the bill")

        if not cart:
            st.info("The cart is empty. Add a product on the left.")
        else:
            bill_rows = []
            bill_total = 0.0
            for product_id, quantity in cart.items():
                product = demo_data.get_product(product_id)
                if product is None:
                    continue
                line_total = quantity * product["selling_price"]
                bill_total += line_total
                bill_rows.append(
                    {
                        "Product": product["name"],
                        "Qty": quantity,
                        "Price each": money(product["selling_price"]),
                        "Line total": money(line_total),
                    }
                )

            st.dataframe(pd.DataFrame(bill_rows), hide_index=True)
            st.metric("Bill total (demo)", money(bill_total))

            confirm_col, clear_col = st.columns(2)

            if confirm_col.button("Confirm sale", type="primary"):
                try:
                    receipt = demo_data.record_sale(cart)
                except ValueError as error:
                    # For example: someone else sold the last unit first.
                    st.error(str(error))
                else:
                    st.session_state["cart"] = {}
                    st.session_state["flash_billing"] = (
                        f"Sale recorded: {receipt['line_count']} item line(s) for "
                        f"{money(receipt['total'])}. Stock was reduced, and each sale "
                        f"saved the cost price it was sold at."
                    )
                    st.rerun()

            if clear_col.button("Clear cart"):
                st.session_state["cart"] = {}
                st.rerun()

    # -----------------------------------------------------------------------
    # Recent sales, newest first
    # -----------------------------------------------------------------------
    st.divider()
    st.markdown("#### Recent sales (demo data)")

    recent = demo_data.get_recent_sales(10)
    if recent.empty:
        st.info("No sales recorded yet.")
    else:
        st.dataframe(
            recent.rename(
                columns={
                    "sale_date": "Sale date",
                    "name": "Product",
                    "quantity": "Qty",
                    "unit_price": "Price each (₹)",
                    "unit_cost": "Cost each (₹)",
                    "line_total": "Line total (₹)",
                }
            ),
            hide_index=True,
        )
        st.caption(
            "Newest first. **Cost each** is the cost saved at the moment of that sale, "
            "which is what keeps past estimated gross profit correct."
        )
