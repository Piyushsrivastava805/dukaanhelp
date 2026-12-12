"""Dukaan Saathi - shopkeeper dashboard, inventory, and billing (demo data only).

Run it with:  streamlit run app.py

This file is the "screen": it only displays numbers and collects input.
All the database work lives in demo_data.py.

The page has five tabs:
  1. Dashboard       - the command assistant, today's numbers, the 7-day chart,
                       low stock, and expiry
  2. Inventory       - add, edit, and restock products
  3. New sale        - build a cart, review the bill, confirm the sale
  4. Customer order  - a demo customer picks products, pickup or delivery
  5. Orders (shop)   - accept, prepare, deliver, or cancel those orders
"""

from datetime import date, timedelta

import pandas as pd
import streamlit as st

import command_parser
import demo_data
import gemini_assistant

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


def interpret_command(command_text, product_names):
    """Read one command and return (parsed, engine, problem).

    Gemini is tried first, then the hand-written parser in command_parser.py.
    That fallback is what keeps the assistant working with no key, no network,
    or an answer that does not fit the contract.

    The typed box and the voice recording both call this ONE function, so a
    spoken command can never be interpreted differently from a typed one.
    """
    if gemini_assistant.is_configured():
        try:
            return (
                gemini_assistant.interpret(command_text, product_names),
                f"Gemini ({gemini_assistant.MODEL_NAME})",
                None,
            )
        except gemini_assistant.AssistantError as error:
            problem = str(error)
    else:
        problem = None

    return (
        command_parser.parse_command(command_text, product_names),
        "Rule-based parser (fallback)",
        problem,
    )


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.title("Dukaan Saathi - Shopkeeper Dashboard")

st.warning(
    "**Demo / sample data only.** This app uses fictional products, simulated "
    "sales, and fictional demo customer orders. You can add and edit products, "
    "restock them, record sample sales, and move demo orders from Pending to "
    "Delivered, but no real shop, customer, order, or payment data is used "
    "anywhere. No real money moves and nothing is sent to a real customer."
)

tab_dashboard, tab_inventory, tab_billing, tab_order, tab_manage = st.tabs(
    [
        "📊 Dashboard",
        "📦 Inventory",
        "🧾 New sale (billing)",
        "🛒 Customer order (demo)",
        "📋 Orders (shop)",
    ]
)

# ===========================================================================
# TAB 1 - the dashboard that already existed
# ===========================================================================
with tab_dashboard:
    # -----------------------------------------------------------------------
    # Dukaan Saathi Command Assistant (Gemini, with a rule-based fallback)
    # -----------------------------------------------------------------------
    # When a Gemini API key is configured, gemini_assistant.py asks Gemini to
    # read a short command in English, Hindi, or Hinglish and answer with the
    # same JSON format as data/shopkeeper_commands.csv. Gemini's answer is
    # checked against the live product list before it is used, and any problem
    # (no key, no network, an answer that does not fit the contract) falls back
    # to the hand-written parser in command_parser.py.
    #
    # Either way this panel only PROPOSES a sale or a restock: the Confirm
    # button below is what calls demo_data.record_sale() or
    # demo_data.restock_product(), so no business rule is repeated here.
    st.subheader("🗣️ Dukaan Saathi Command Assistant (demo)")

    st.info(
        "**Gemini command interpreter, with a rule-based fallback.** When a "
        "Gemini API key is configured, Gemini reads the command and answers "
        "with the same five-field JSON as the dataset's `completion` column. "
        "Every answer is checked against the live product list and the allowed "
        "action names before it is used, and a sale or a restock still needs "
        "the Confirm button below. You can **type** a command or **speak** one: "
        "a recording is transcribed in memory and then handled exactly like "
        "typed text, so voice can never execute anything on its own. If no key "
        "is configured, or Gemini cannot be reached, the hand-written parser in "
        "`command_parser.py` answers instead, so typed commands always keep "
        "working. The Adaption dataset is **not** connected yet. Every figure "
        "and action here is demo data."
    )

    if gemini_assistant.is_configured():
        st.caption(
            f"Gemini is configured, using model `{gemini_assistant.MODEL_NAME}`. "
            "The API key is never shown on screen."
        )
    else:
        with st.expander("Gemini is not connected yet - how to switch it on"):
            st.markdown(gemini_assistant.setup_help())

    show_flash("assistant")

    all_products = demo_data.get_all_products()
    product_names = all_products["name"].tolist()
    product_ids = dict(zip(all_products["name"], all_products["id"]))

    command_text = st.text_input(
        "Type a command",
        placeholder=(
            "Chai Patti ke 3 packet bech do  |  Restock Namkeen Mix 200g with "
            "8 packs  |  कितना स्टॉक बचा है?"
        ),
        key="assistant_command",
    )

    interpret_col, clear_col = st.columns(2)

    if interpret_col.button(
        "Interpret command", type="primary", key="assistant_interpret"
    ):
        if not command_text.strip():
            st.warning(
                "Type a command first, for example: Restock Chai Patti 250g with "
                "12 packs."
            )
        else:
            # The same helper the voice recording uses, so a typed and a spoken
            # command always follow the identical path.
            parsed_answer, engine, gemini_problem = interpret_command(
                command_text, product_names
            )

            st.session_state["assistant_parsed"] = parsed_answer
            st.session_state["assistant_text"] = command_text
            st.session_state["assistant_label"] = "You typed"
            st.session_state["assistant_engine"] = engine
            st.session_state["assistant_problem"] = gemini_problem

    if clear_col.button("Clear assistant", key="assistant_clear"):
        st.session_state.pop("assistant_parsed", None)
        st.session_state.pop("assistant_text", None)
        st.session_state.pop("assistant_engine", None)
        st.session_state.pop("assistant_problem", None)
        st.session_state.pop("assistant_label", None)
        # A fresh widget key gives the recorder an empty state again.
        st.session_state["assistant_audio_round"] = (
            st.session_state.get("assistant_audio_round", 0) + 1
        )
        st.rerun()

    # -----------------------------------------------------------------------
    # Voice input (demo) - the recording is heard, never acted on
    # -----------------------------------------------------------------------
    # The recording is read into memory, sent to Gemini to be transcribed, and
    # then dropped. Nothing is written to disk, to the demo database, or to a
    # customer record. The words then take the SAME path as the typed box, so a
    # spoken sale still stops at the Confirm button below.
    if "assistant_audio_round" not in st.session_state:
        st.session_state["assistant_audio_round"] = 0

    with st.expander("🎤 Voice input (demo) - speak a command"):
        st.caption(
            "Record a short demo command in English, Hindi, or Hinglish. The "
            "recording is transcribed in memory and then treated exactly like a "
            "typed command: you see the JSON first, and a sale or a restock still "
            "needs the Confirm button. No recording is saved to disk, to the demo "
            "database, or to any customer record."
        )

        if not gemini_assistant.is_configured():
            # The microphone is the only part that needs Gemini. The typed box
            # above keeps working through the rule-based parser.
            st.warning(gemini_assistant.VOICE_NEEDS_GEMINI)
        else:
            recorded_audio = st.audio_input(
                "Record a short demo command",
                key=f"assistant_audio_{st.session_state['assistant_audio_round']}",
            )

            if recorded_audio is None:
                st.caption(
                    "Nothing recorded yet. Press the microphone, speak one short "
                    "command, then press **Use this recording**."
                )
            else:
                # The bytes are read straight into memory - no temporary file.
                audio_bytes = (
                    recorded_audio.getvalue()
                    if hasattr(recorded_audio, "getvalue")
                    else recorded_audio.read()
                )
                audio_type = getattr(recorded_audio, "type", None) or "audio/wav"
                st.caption(
                    f"Recording ready ({len(audio_bytes):,} bytes, {audio_type}). "
                    "It stays in memory only."
                )

                if st.button("Use this recording", key="assistant_voice_use"):
                    try:
                        transcript = gemini_assistant.transcribe_audio(
                            audio_bytes, audio_type
                        )
                    except gemini_assistant.AssistantError as error:
                        st.error(str(error))
                    else:
                        # From here on this is just text, so it is checked and
                        # confirmed exactly like something typed by hand.
                        parsed_answer, engine, gemini_problem = interpret_command(
                            transcript, product_names
                        )
                        st.session_state["assistant_parsed"] = parsed_answer
                        st.session_state["assistant_text"] = transcript
                        st.session_state["assistant_label"] = (
                            "You said (transcribed from the recording)"
                        )
                        st.session_state["assistant_engine"] = engine
                        st.session_state["assistant_problem"] = gemini_problem

    parsed = st.session_state.get("assistant_parsed")

    if parsed:
        input_label = st.session_state.get("assistant_label", "You typed")
        st.caption(f"**{input_label}:** {st.session_state.get('assistant_text', '')}")

        engine_used = st.session_state.get(
            "assistant_engine", "Rule-based parser (fallback)"
        )
        st.caption(f"**Interpreted by:** {engine_used} - demo command only.")
        gemini_problem = st.session_state.get("assistant_problem")
        if gemini_problem:
            st.warning(f"Gemini was not used: {gemini_problem}")

        st.markdown(
            "**What the assistant understood** - the same five JSON fields as "
            "the dataset:"
        )
        st.code(command_parser.to_json(parsed), language="json")

        action = parsed["action"]
        product_name = parsed["product"]
        quantity = parsed["quantity"]

        # -------------------------------------------------------------------
        # Not clear enough - ask, and change nothing
        # -------------------------------------------------------------------
        if action == "clarify":
            st.warning(f"❓ {parsed['reply']}")
            st.caption(
                "Nothing was changed. Naming the exact demo product and a number "
                "usually helps, for example: *Sold 2 packs of Ghar Ka Atta 5kg.*"
            )

        # -------------------------------------------------------------------
        # A sale or a restock - show it, then wait for Confirm
        # -------------------------------------------------------------------
        elif action in command_parser.STOCK_CHANGING_ACTIONS:
            product_id = product_ids.get(product_name)
            product = demo_data.get_product(product_id) if product_id else None

            st.warning(
                "**This would change the demo stock. Nothing is saved until you "
                "press Confirm.**"
            )

            if product is None:
                st.error(
                    "That product is no longer in the inventory, so nothing can be "
                    "done. Press Clear assistant and try again."
                )
            else:
                if action == "record_sale":
                    st.write(
                        f"Proposed action: **sell {quantity} x {product_name}** "
                        f"(demo). Stock would go from **{product['stock_qty']}** to "
                        f"**{product['stock_qty'] - quantity}**, and one demo bill "
                        f"would be recorded."
                    )
                    if quantity > product["stock_qty"]:
                        st.error(
                            f"Only {product['stock_qty']} unit(s) of "
                            f"{product_name} are in stock, so this sale will be "
                            f"refused when you confirm."
                        )
                else:
                    st.write(
                        f"Proposed action: **restock {quantity} unit(s) of "
                        f"{product_name}** (demo). Stock would go from "
                        f"**{product['stock_qty']}** to "
                        f"**{product['stock_qty'] + quantity}**."
                    )

                st.caption(
                    "The preview above is only arithmetic. The real checks happen "
                    "when you confirm: `record_sale()` refuses expired products and "
                    "never sells more than the stock you have."
                )

                confirm_col, cancel_col = st.columns(2)

                if confirm_col.button(
                    "✅ Confirm (demo)", type="primary", key="assistant_confirm"
                ):
                    try:
                        if action == "record_sale":
                            receipt = demo_data.record_sale({product_id: quantity})
                        else:
                            new_total = demo_data.restock_product(product_id, quantity)
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        if action == "record_sale":
                            message = (
                                f"Demo sale recorded as "
                                f"{demo_data.format_bill_no(receipt['bill_no'])}: "
                                f"{quantity} x {product_name}. The stock was "
                                f"reduced."
                            )
                        else:
                            message = (
                                f"Demo restock saved: added {quantity} unit(s) of "
                                f"{product_name}. It now has {new_total} in stock."
                            )
                        st.session_state["flash_assistant"] = message
                        st.session_state.pop("assistant_parsed", None)
                        st.session_state.pop("assistant_text", None)
                        st.rerun()

                if cancel_col.button("Cancel", key="assistant_cancel"):
                    st.session_state.pop("assistant_parsed", None)
                    st.session_state.pop("assistant_text", None)
                    st.rerun()

        # -------------------------------------------------------------------
        # Read-only checks - they only show what demo_data.py already knows
        # -------------------------------------------------------------------
        elif action == "check_stock":
            product_id = product_ids.get(product_name)
            product = demo_data.get_product(product_id) if product_id else None
            if product is None:
                st.error("That product is no longer in the inventory.")
            else:
                st.metric(
                    f"{product_name} - units left (demo)", int(product["stock_qty"])
                )
                st.write(
                    f"Reorder level: **{product['reorder_level']}** units  |  "
                    f"Expiry date: **{product['expiry_date'] or 'does not expire'}**"
                )

        elif action == "check_low_stock":
            low = demo_data.get_low_stock_items()
            if low.empty:
                st.success("Nothing is at or below its reorder level right now.")
            else:
                st.dataframe(
                    low.rename(
                        columns={
                            "name": "Product",
                            "category": "Category",
                            "stock_qty": "Units left",
                            "reorder_level": "Reorder at",
                        }
                    ),
                    hide_index=True,
                )

        elif action == "check_expiring_soon":
            expiring_soon = demo_data.get_expiring_items()
            if expiring_soon.empty:
                st.success("Nothing expires in the next 7 days.")
            else:
                st.dataframe(
                    expiring_soon.rename(
                        columns={
                            "name": "Product",
                            "expiry_date": "Expiry date",
                            "days_left": "Days left",
                            "stock_qty": "Units in stock",
                        }
                    ),
                    hide_index=True,
                )

        elif action == "check_expired":
            already_expired = demo_data.get_expired_items()
            if already_expired.empty:
                st.success("No expired products in the demo data.")
            else:
                expired_table = already_expired.rename(
                    columns={
                        "name": "Product",
                        "expiry_date": "Expiry date",
                        "days_left": "Days since expiry",
                        "stock_qty": "Units in stock",
                    }
                )
                # days_left is negative once a date has passed; show a plain count.
                expired_table["Days since expiry"] = expired_table[
                    "Days since expiry"
                ].abs()
                st.dataframe(expired_table, hide_index=True)

        elif action == "check_product_expiry":
            product_id = product_ids.get(product_name)
            product = demo_data.get_product(product_id) if product_id else None
            if product is None:
                st.error("That product is no longer in the inventory.")
            elif product["expiry_date"] is None:
                st.success(
                    f"**{product_name}** does not expire - no expiry date is saved."
                )
            else:
                days = (date.fromisoformat(product["expiry_date"]) - date.today()).days
                if days < 0:
                    when = f"that date passed {abs(days)} day(s) ago"
                elif days == 0:
                    when = "that is today, and it can still be sold today"
                else:
                    when = f"that is in {days} day(s)"
                st.write(f"Expiry date: **{product['expiry_date']}** ({when}).")
                st.caption(
                    "A demo product expires at the end of its expiry date, so it "
                    "can still be sold on that day. Whether a sale is allowed is "
                    "decided by `demo_data.record_sale()`, not by this panel."
                )

        st.caption(
            "This panel is a demo. It calls the same "
            "`demo_data.record_sale()` and `demo_data.restock_product()` as the "
            "Billing and Inventory tabs, so the expiry and stock rules are not "
            "copied here."
        )

    with st.expander("Example demo commands to try"):
        st.markdown(
            "- **Sale:** `Sold 2 packs of Ghar Ka Atta 5kg.` / "
            "`Chai Patti ke 3 packet bech do.` / `दो पैकेट चाय पत्ती बेच दो।`\n"
            "- **Restock:** `Restock Chai Patti 250g with 12 packs.` / "
            "`आटा 5 किलो के 10 पैकेट और मंगाओ।`\n"
            "- **Stock:** `How much Chai Patti 250g is left?` / "
            "`Kitna stock bacha hai Meetha Sugar 1kg ka?`\n"
            "- **Low stock:** `Which items are low on stock?` / "
            "`Low stock items dikhao.`\n"
            "- **Expiry:** `What is expiring in the next 7 days?` / "
            "`Koi expired product hai kya?` / "
            "`When does Namkeen Mix 200g expire?`\n"
            "- **Clarify:** `Sell one packet.` / `Doodh bech do.` / "
            "`Chai Patti bech do.`\n"
            "- **Voice:** open *Voice input (demo)*, press the microphone, say "
            "`Chai Patti ke 3 packet bech do`, then press **Use this "
            "recording**.\n"
            "- Every one of these also appears in "
            "`data/shopkeeper_commands.csv`."
        )

    st.divider()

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
        "Pick products, review the bill, then confirm. Confirming records the sale, "
        "reduces the stock, and gives the bill one bill number that every line shares. "
        "This is sample data - no real money moves."
    )
    show_flash("billing")

    # The cart lives in st.session_state, so it survives the page redrawing
    # itself every time you click something. It is {product_id: quantity}.
    if "cart" not in st.session_state:
        st.session_state["cart"] = {}
    cart = st.session_state["cart"]

    # Expired products are left out of the picker. record_sale() refuses them
    # as well, so they cannot be sold by any route, not just this screen.
    sellable = demo_data.get_sellable_products()
    expired = demo_data.get_expired_items()
    if not expired.empty:
        st.warning(
            "Not for sale because the expiry date has passed: "
            + ", ".join(expired["name"])
            + ". Clear them out of the stock in the Inventory tab."
        )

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
                        f"Sale recorded as {demo_data.format_bill_no(receipt['bill_no'])}: "
                        f"{receipt['line_count']} item line(s) for {money(receipt['total'])}. "
                        f"Stock was reduced, and each sale line saved the cost price it "
                        f"was sold at."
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
            pd.DataFrame(
                {
                    "Bill no": recent["bill_no"].apply(demo_data.format_bill_no),
                    "Sale date": recent["sale_date"],
                    "Product": recent["name"],
                    "Qty": recent["quantity"],
                    "Price each (₹)": recent["unit_price"],
                    "Cost each (₹)": recent["unit_cost"],
                    "Line total (₹)": recent["line_total"],
                }
            ),
            hide_index=True,
        )
        st.caption(
            "Newest first. **Bill no** is the same for every line of one bill. "
            "**Cost each** is the cost saved at the moment of that sale, "
            "which is what keeps past estimated gross profit correct."
        )

# ===========================================================================
# TAB 4 - customer order (the demo customer's side)
# ===========================================================================
with tab_order:
    st.subheader("Customer order (demo data)")
    st.caption(
        "A fictional customer picks products, then chooses pickup or delivery. Placing "
        "the order does **not** reduce the stock. The stock is only taken when the shop "
        "accepts the order, in the Orders tab. No real customer details are used."
    )
    show_flash("order")

    delivery_radius = demo_data.get_delivery_radius_km()

    # The order cart is kept separate from the billing cart, so building an
    # order never mixes with a counter bill.
    if "order_cart" not in st.session_state:
        st.session_state["order_cart"] = {}
    order_cart = st.session_state["order_cart"]

    order_products = demo_data.get_sellable_products()

    order_pick_col, order_review_col = st.columns(2)

    # -----------------------------------------------------------------------
    # Step 1: the customer picks products
    # -----------------------------------------------------------------------
    with order_pick_col:
        st.markdown("#### 1. Choose products")

        if order_products.empty:
            st.info(
                "No product can be ordered right now. Restock something in the "
                "Inventory tab first."
            )
        else:
            order_labels = {
                f"{row['name']} - {money(row['selling_price'])} each "
                f"({row['stock_qty']} in stock)": row["id"]
                for row in order_products.to_dict("records")
            }
            order_label = st.selectbox("Product", list(order_labels), key="order_product")
            order_picked_id = order_labels[order_label]
            order_picked = demo_data.get_product(order_picked_id)

            order_already = order_cart.get(order_picked_id, 0)
            order_available = order_picked["stock_qty"] - order_already

            if order_available <= 0:
                st.warning("All remaining stock of this product is already in the order.")
            else:
                order_quantity = st.number_input(
                    f"Quantity (max {order_available})",
                    min_value=1,
                    max_value=order_available,
                    value=1,
                    step=1,
                    key=f"order_qty_{order_picked_id}_{order_available}",
                )
                if st.button("Add to order"):
                    order_cart[order_picked_id] = order_already + int(order_quantity)
                    st.rerun()

    # -----------------------------------------------------------------------
    # Step 2: review the order, then pickup or delivery
    # -----------------------------------------------------------------------
    with order_review_col:
        st.markdown("#### 2. Review and choose pickup or delivery")

        if not order_cart:
            st.info("The order is empty. Add a product on the left.")
        else:
            order_rows = []
            order_total = 0.0
            for product_id, quantity in order_cart.items():
                product = demo_data.get_product(product_id)
                if product is None:
                    continue
                line_total = quantity * product["selling_price"]
                order_total += line_total
                order_rows.append(
                    {
                        "Product": product["name"],
                        "Qty": quantity,
                        "Price each": money(product["selling_price"]),
                        "Line total": money(line_total),
                    }
                )

            st.dataframe(pd.DataFrame(order_rows), hide_index=True)
            st.metric("Order total (demo)", money(order_total))

            fulfilment = st.radio(
                "How would you like your order?",
                ["Pickup", "Delivery"],
                horizontal=True,
                key="order_fulfilment",
            )

            distance_km = None
            can_deliver = True

            if fulfilment == "Delivery":
                # No maps and no GPS: the distance is simply typed in by hand.
                distance_km = st.number_input(
                    f"Approximate distance from the shop in km "
                    f"(delivery radius {delivery_radius:g} km)",
                    min_value=0.1,
                    max_value=100.0,
                    value=1.0,
                    step=0.5,
                    key="order_distance",
                )
                if distance_km > delivery_radius:
                    can_deliver = False
                    st.error(
                        f"About {distance_km:g} km is outside the {delivery_radius:g} km "
                        f"delivery radius, so delivery is not available at this address. "
                        f"Please choose pickup instead."
                    )
                else:
                    st.success(
                        f"Within the {delivery_radius:g} km delivery radius."
                    )
            else:
                st.caption(
                    "Pickup: the customer collects the order from the shop, so no "
                    "distance is needed."
                )

            place_col, clear_order_col = st.columns(2)

            if place_col.button(
                "Place order", type="primary", disabled=not can_deliver
            ):
                try:
                    summary = demo_data.create_order(
                        order_cart, fulfilment, distance_km
                    )
                except ValueError as error:
                    st.error(str(error))
                else:
                    st.session_state["order_cart"] = {}
                    st.session_state["flash_order"] = (
                        f"Order {summary['order_no']} placed ({summary['fulfilment']}) for "
                        f"{money(summary['total'])}. It is **Pending** - no stock has been "
                        f"taken yet. Accept it in the Orders tab."
                    )
                    st.rerun()

            if clear_order_col.button("Clear order"):
                st.session_state["order_cart"] = {}
                st.rerun()

# ===========================================================================
# TAB 5 - orders (the shopkeeper's side)
# ===========================================================================
with tab_manage:
    st.subheader("Orders (shop view, demo data)")
    st.caption(
        "Accept an order to take its stock, then move it along until it is delivered. "
        "Delivering records the sale exactly once. Cancelling before delivery gives the "
        "stock back. All orders here are fictional demo orders."
    )
    show_flash("manage")

    # -----------------------------------------------------------------------
    # The delivery radius is a shop setting, saved in the database
    # -----------------------------------------------------------------------
    with st.expander("Delivery radius setting"):
        st.caption(
            "The demo customer can only choose delivery when the approximate distance "
            "is within this radius. Beyond it, only pickup is offered. The distance is "
            "typed in by hand - there are no maps and no GPS."
        )
        new_radius = st.number_input(
            "Delivery radius (km)",
            min_value=0.5,
            max_value=20.0,
            value=float(demo_data.get_delivery_radius_km()),
            step=0.5,
            key="radius_setting",
        )
        if st.button("Save delivery radius"):
            try:
                demo_data.set_delivery_radius_km(new_radius)
            except ValueError as error:
                st.error(str(error))
            else:
                st.session_state["flash_manage"] = (
                    f"Delivery radius is now {new_radius:g} km."
                )
                st.rerun()

    orders = demo_data.get_orders()

    if orders.empty:
        st.info("No orders yet. Place a demo order in the 'Customer order (demo)' tab.")
    else:
        status_counts = orders["status"].value_counts()
        st.caption(
            " | ".join(
                f"{status}: {int(status_counts.get(status, 0))}"
                for status in demo_data.ORDER_STATUSES
            )
        )

        shown_statuses = st.multiselect(
            "Show orders with these statuses",
            demo_data.ORDER_STATUSES,
            default=demo_data.ORDER_STATUSES,
            key="order_status_filter",
        )
        visible_orders = orders[orders["status"].isin(shown_statuses)]

        if visible_orders.empty:
            st.info("No orders match that filter.")
        else:
            st.dataframe(
                pd.DataFrame(
                    {
                        "Order": visible_orders["id"].apply(demo_data.format_order_no),
                        "Placed": visible_orders["order_date"],
                        "Customer": visible_orders["customer_name"],
                        "Pickup / delivery": visible_orders["fulfilment"],
                        "Distance (km)": visible_orders["distance_km"],
                        "Status": visible_orders["status"],
                        "Total (₹)": visible_orders["total"],
                        "Bill no": visible_orders["bill_no"].apply(
                            demo_data.format_bill_no
                        ),
                    }
                ),
                hide_index=True,
            )

            # The order number is unique, so this label stays the same after a
            # status change and the selectbox does not jump to another order.
            order_labels = {
                f"{demo_data.format_order_no(row['id'])} - {row['fulfilment']} - "
                f"{money(row['total'])}": row["id"]
                for row in visible_orders.to_dict("records")
            }
            chosen_order_label = st.selectbox(
                "Open an order", list(order_labels), key="open_order"
            )
            chosen_order_id = order_labels[chosen_order_label]
            chosen_order = demo_data.get_order(chosen_order_id)
            chosen_items = demo_data.get_order_items(chosen_order_id)

            st.divider()
            order_info_col, order_effect_col = st.columns(2)

            with order_info_col:
                st.markdown(f"**Order {demo_data.format_order_no(chosen_order_id)}**")
                st.write(f"Status: **{chosen_order['status']}**")
                st.write(f"Pickup or delivery: **{chosen_order['fulfilment']}**")
                if chosen_order["distance_km"] is not None:
                    st.write(
                        f"Approximate distance: **{chosen_order['distance_km']:g} km**"
                    )
                st.write(f"Order total: **{money(chosen_order['total'])}**")

            with order_effect_col:
                stock_state = (
                    "taken from stock"
                    if chosen_order["stock_taken"]
                    else "not taken from stock yet"
                )
                sale_state = (
                    f"recorded as {demo_data.format_bill_no(chosen_order['bill_no'])}"
                    if chosen_order["sale_recorded"]
                    else "not recorded as a sale yet"
                )
                st.markdown("**What this order has done so far**")
                st.write(f"Stock: **{stock_state}**")
                st.write(f"Sale: **{sale_state}**")

            st.dataframe(
                pd.DataFrame(
                    {
                        "Product": chosen_items["name"],
                        "Qty": chosen_items["quantity"],
                        "Price each": chosen_items["unit_price"].apply(money),
                        "Line total": chosen_items["line_total"].apply(money),
                    }
                ),
                hide_index=True,
            )

            # -------------------------------------------------------------------
            # The next step(s) this order is allowed to take
            # -------------------------------------------------------------------
            next_statuses = demo_data.get_next_statuses(chosen_order)

            if not next_statuses:
                st.info(
                    f"This order is '{chosen_order['status']}' and cannot change any more."
                )
            else:
                st.markdown("#### Move this order to the next status")
                st.caption(
                    "Accepting takes the stock once. Delivering records the sale once. "
                    "Cancelling gives the stock back, but only before delivery."
                )
                status_columns = st.columns(len(next_statuses))
                for column, next_status in zip(status_columns, next_statuses):
                    if column.button(
                        next_status, key=f"set_status_{chosen_order_id}_{next_status}"
                    ):
                        try:
                            demo_data.set_order_status(chosen_order_id, next_status)
                        except ValueError as error:
                            st.error(str(error))
                        else:
                            st.session_state["flash_manage"] = (
                                f"Order {demo_data.format_order_no(chosen_order_id)} is "
                                f"now **{next_status}**."
                            )
                            st.rerun()

    # -----------------------------------------------------------------------
    # Demo customer reviews and repeat-customer insight
    # -----------------------------------------------------------------------
    # A demo customer rates a DELIVERED order. The shopkeeper only ever sees
    # this shop's own totals and its own reviews - never another shop's figures,
    # and never a customer's name or contact details.
    st.divider()
    st.markdown("#### ⭐ Customer reviews (demo data)")

    review_summary = demo_data.get_review_summary()
    review_metric_cols = st.columns(3)
    review_metric_cols[0].metric("Reviews left (demo)", review_summary["review_count"])
    review_metric_cols[1].metric(
        "Average rating (demo)",
        f"{review_summary['average_rating']:.1f} / 5"
        if review_summary["review_count"]
        else "no reviews yet",
    )
    review_metric_cols[2].metric(
        "Repeat customers (demo)", review_summary["repeat_customer_count"]
    )
    st.caption(
        "**Demo / sample data.** Ratings are left by fictional demo customers on "
        "delivered demo orders. A **repeat customer** is a demo customer ID with "
        "two or more delivered orders. These are this demo shop's own numbers: no "
        "other shop's figures are shown, and no customer name, phone number, or "
        "address is stored or displayed."
    )

    with st.expander("Rate a delivered demo order"):
        reviewable_orders = demo_data.get_reviewable_orders()

        if reviewable_orders.empty:
            st.info(
                "No delivered order is waiting for a review. Deliver a demo order "
                "in this tab first, then come back here."
            )
        else:
            review_order_labels = {
                f"{demo_data.format_order_no(row['order_id'])} - {row['fulfilment']} "
                f"- {money(row['total'])}": row["order_id"]
                for row in reviewable_orders.to_dict("records")
            }
            review_order_label = st.selectbox(
                "Delivered order to review",
                list(review_order_labels),
                key="review_order_choice",
            )
            review_order_id = review_order_labels[review_order_label]

            # A form keeps the stars and the comment together, so one click
            # saves one review.
            with st.form("demo_review_form", clear_on_submit=True):
                review_rating = st.slider(
                    "Stars (1 = poor, 5 = excellent)", 1, 5, 4
                )
                review_comment = st.text_area(
                    "Short review (optional)",
                    max_chars=demo_data.REVIEW_MAX_COMMENT,
                    placeholder="For example: Delivery was quick and the atta was fresh.",
                )
                if st.form_submit_button("Save demo review", type="primary"):
                    try:
                        saved_review = demo_data.add_review(
                            review_order_id, review_rating, review_comment
                        )
                    except ValueError as error:
                        st.error(str(error))
                    else:
                        st.session_state["flash_manage"] = (
                            f"Demo review saved for {saved_review['order_no']}: "
                            f"{saved_review['rating']} / 5."
                        )
                        st.rerun()

    demo_reviews = demo_data.get_reviews()
    if demo_reviews.empty:
        st.caption("No demo reviews yet.")
    else:
        st.dataframe(
            pd.DataFrame(
                {
                    "Order": demo_reviews["order_id"].apply(demo_data.format_order_no),
                    "Stars": demo_reviews["rating"].apply(
                        lambda value: "⭐" * int(value)
                    ),
                    "Rating": demo_reviews["rating"],
                    "Review": demo_reviews["comment"].fillna("(no comment written)"),
                    "Date": demo_reviews["review_date"],
                }
            ),
            hide_index=True,
        )
        st.caption(
            "The demo customer ID is kept in the database for the repeat-customer "
            "count, but it is not shown here."
        )

    with st.expander("How the order statuses work"):
        st.markdown(
            "- **Pending** - the order is placed. No stock has been taken yet.\n"
            "- **Accepted** - the shop accepts it, and the stock is taken **once**.\n"
            "- **Preparing** / **Ready** - nothing happens to the stock.\n"
            "- **Out for delivery** - delivery orders only. A pickup order goes "
            "straight from Ready to Delivered.\n"
            "- **Delivered** - the sale is recorded **once**, with its own bill number, "
            "so the dashboard's estimated gross profit stays correct.\n"
            "- **Cancelled** - the stock is given back, but only if it had been taken, "
            "and never after delivery.\n"
            "- **Delivery radius** - a delivery order is only allowed when the "
            "approximate distance typed in is within the radius. Outside it, pickup is "
            "the only option. There are no maps and no GPS in this app."
        )
