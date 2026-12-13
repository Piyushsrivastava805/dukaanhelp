# Dukaan Saathi — a demo shopkeeper dashboard

**Live demo:** https://dukaanapp-bcqwtlkt2rfcxn5stmwtre.streamlit.app/
**Who it's for:** small kirana (grocery) shop owners in India, and their customers.
**Tech used:** Python, Streamlit, SQLite, pandas, Google Gemini API (typed and voice), rule-based fallback parser, Adaption dataset export (evaluated, see section 4).

A small Streamlit app for a fictional Indian grocery shop. It shows a shopkeeper
their daily numbers, lets them manage stock, record sales, take demo customer
orders, and read demo customer reviews. There is also a command assistant that
understands short typed commands in English, Hindi, and Hinglish.

> **Everything in this app is fictional demo data.**
> There is no real shop, no real product catalogue, no real sales, orders, or
> reviews, and no real customer details anywhere. No real money moves, no payment
> is processed, and nothing is sent to a real customer. No maps, GPS, or real
> addresses are used. The eight products and 56 sample sales are generated
> automatically by the app itself.

---

## 1. What the app can do

The app has five tabs.

### 📊 Dashboard

- Today's sales, estimated gross profit, low-stock count, and items expiring in
  the next 7 days.
- A 7-day sales chart.
- Tables of low-stock items, items expiring soon, and already-expired items.
- The **Command Assistant** (see below).

"Estimated gross profit" is an estimate: it uses the cost price saved at the
moment of each sale, so past figures stay correct even if you change a cost price
later.

### 📦 Inventory

- Add a new product.
- Edit an existing product.
- Restock a product, which adds to the units in stock.

### 🧾 New sale (billing)

- Pick products into a cart and review the bill before confirming.
- Confirming records the sale and reduces stock **in one transaction**, so a
  half-saved bill cannot happen.
- Every line of one bill shares the same **bill number** (for example `BILL-0057`).
- An **expired product cannot be sold.** This is checked in the data layer, not
  just hidden on screen, so it still holds if the page was left open for days.
  A product that expires *today* can still be sold — it expires at the end of the
  day.

### 🛒 Customer order (demo)

A fictional customer builds a separate cart, then chooses pickup or delivery.

- **Pickup / delivery** choice, with the delivery distance typed in by hand.
- **Delivery radius** (default **3 km**) is enforced twice: the *Place order*
  button is disabled outside the radius, and the data layer checks the radius
  again, so an out-of-radius delivery cannot be saved by any route. Outside the
  radius the app tells the customer to choose pickup instead.
- Placing an order does **not** touch stock. It is saved as **Pending**.
- Every order is labelled with a fixed fictional name ("Demo customer"). There is
  no name, phone, or address field, so no real customer data can get in.

### 📋 Orders (shop)

The shopkeeper moves an order through its statuses, one legal step at a time:

| Status | What happens |
|---|---|
| Pending | Order placed. No stock taken. |
| Accepted | Stock is taken, **once**. |
| Preparing / Ready | Nothing happens to stock. |
| Out for delivery | Delivery orders only. Pickup goes Ready → Delivered. |
| Delivered | The sale is recorded **once**, with its own bill number. |
| Cancelled | Stock is returned, but only if it had been taken, and never after delivery. |

The delivery-radius setting also lives in this tab.

### ⭐ Customer reviews (demo)

- A fictional demo customer leaves a **1–5 star rating** and an optional short
  review on a **delivered** order.
- The shopkeeper sees only aggregate numbers: **how many reviews**, the
  **average rating**, and the **repeat-customer count** (demo customer IDs with
  two or more delivered orders).
- Customer IDs are stable fictional labels (`DEMO-CUST-01` … `DEMO-CUST-05`).
  No name, phone number, address, or other real customer detail is stored or
  displayed, and no other shop's figures are shown.

### 🗣️ Command Assistant (demo)

Type a short command such as `Chai Patti ke 3 packet bech do` and the assistant
answers with a five-field JSON action:

```json
{"action": "record_sale", "product": "Chai Patti 250g", "quantity": 3,
 "requires_confirmation": true, "reply": "..."}
```

- Supported actions: record a sale, restock a product, check one product's stock,
  check low stock, check expiring items, check expired items, check one product's
  expiry, and **clarify**.
- If the product, the quantity, or the intent is unclear, it **asks a question**
  instead of guessing.
- A sale or a restock **never happens on its own**. The assistant shows what it
  understood, and you must press **Confirm** before anything changes. Confirming
  calls the same `demo_data` functions the other tabs use, so no business rule is
  duplicated.
- If no Gemini key is configured, or Gemini cannot be reached, the built-in
  **rule-based parser** answers instead, so typed commands always keep working.

### 🎤 Voice input (demo)

- Uses Streamlit's built-in microphone widget.
- A recording is transcribed **in memory** and then handled exactly like typed
  text. No recording is saved to disk, to the database, or to a customer record.
- Voice input **requires Gemini to be configured**. Without it, the voice section
  simply explains that it is unavailable, and typed commands still work.
- A spoken sale or restock still stops at the same **Confirm** button.

---

## 2. Setup and run

You need Python 3.10 or newer.

**1. Create a virtual environment** (from the project folder):

```
python -m venv venv
```

**2. Activate it**

Windows:
```
venv\Scripts\activate
```

macOS / Linux:
```
source venv/bin/activate
```

**3. Install the dependencies**

```
pip install -r requirements.txt
```

**4. Run the app**

```
streamlit run app.py
```

Streamlit prints a local address (usually `http://localhost:8501`). Open it in
your browser.

On the first run the app creates its own database file, `demo_shop.db`, and fills
it with the eight fictional products and 56 sample sales. You do not need to
create or prepare anything.

### About the Gemini key

The app reads a Gemini key only from an environment variable or from Streamlit
secrets, **if one is already configured**. Nothing else is needed to use the app:
without a key the rule-based parser handles every typed command.

This repository does not contain an API key, and this README does not ask you to
add one. The app never reads a `.env` file and never shows a key on screen.

### Running the offline evaluation

```
python evaluate_commands.py
```

This checks the rule-based parser against the 32 example commands in
`data/adaption_inventory_assistant.csv`. It never opens the database and never
calls Gemini, so it is free and repeatable.

---

## 3. The files

| File | What it is |
|---|---|
| `app.py` | The screen. Builds the five tabs and all the widgets. Contains no SQL. |
| `demo_data.py` | All the database work: the schema, the demo data, sales, orders, reviews, and the delivery-radius setting. |
| `command_parser.py` | The rule-based command parser. Pure text matching, no AI, no database. |
| `gemini_assistant.py` | The optional Gemini path for typed and spoken commands, plus the strict validation that checks every answer before it is used. |
| `evaluate_commands.py` | The offline check of the rule-based parser against the 32 example commands. |
| `data/shopkeeper_commands.csv` | 32 hand-written example commands (English, Hindi, Hinglish) in the five-field JSON format. |
| `data/adaption_inventory_assistant.csv` | The Adaption export of those same 32 examples. See below. |
| `requirements.txt` | The Python packages to install. |
| `demo_shop.db` | Created automatically on first run. Holds the demo shop's data. |

Deleting `demo_shop.db` makes the app build a fresh demo shop on the next run —
but it also **destroys** every sale, order, and review you recorded in it.

---

## 4. About the Adaption export — stated honestly

`data/adaption_inventory_assistant.csv` is an export of an Adaption Adaptive Data
run over the 32 original example commands. Two things are true of it:

- The **32 original `prompt` / `completion` pairs are valid**, and they match
  `data/shopkeeper_commands.csv`. `evaluate_commands.py` uses only those.
- The **`enhanced_prompt` and `enhanced_completion` columns are unusable**: all 32
  `enhanced_prompt` fields are blank, and all 32 `enhanced_completion` fields fail
  the app's expected command JSON format. They are therefore **ignored
  completely** and are **not used by the evaluation code**.

To be precise: the evaluator does read the CSV file row by row, so those columns
are present in each row it parses. It simply never looks at them. Only the
original `prompt`, `completion`, and `language` values are used.

Adaption's own evaluation of that run reported a **-15.7% relative improvement**
(a quality score going from 7.0 to 5.9) — that is, it got **worse**, not better.

So, plainly:

- **No Adaption-trained model is deployed** in this app.
- **Nothing here claims that adaptation improved results.**
- `gemini_assistant.py` contains a clearly marked placeholder for connecting a
  future Adaption output. It is switched off and raises a clear "not connected
  yet" message rather than guessing.

### What the "32 / 32" means

`evaluate_commands.py` currently reports **32 / 32** (English 12/12, Hindi 9/9,
Hinglish 11/11).

This is a check that the **rule-based parser reproduces the same 32 original
examples it was designed against**. It is **not** an independent benchmark, and
it is not evidence of generalisation: the examples and the parser's keywords were
written together, so a high score here is expected. A real test would use
commands nobody wrote in advance.

---

## 5. What was and was not verified

**Verified in the latest check:**

- All modules compile.
- `evaluate_commands.py` passes 32/32, and the safety rules hold (the
  confirmation flag is correct, the action name is always one of the allowed
  ones, and a product is never invented).
- An offline Streamlit test (Streamlit `AppTest`), run against a **fresh temporary
  database** (never the real one), passed **41/41 checks**: all five tabs render,
  the reviews section shows its three aggregate metrics, and the Command Assistant
  falls back to the rule-based parser without a key.
- In that same test, a sale and a restock were **not** saved before **Confirm**,
  and were saved exactly once after it. An unclear command produced `clarify`,
  offered no Confirm button, and sold nothing.

**Not verified:**

- **Gemini and live voice were not tested**, because API access was disabled for
  the check. The Gemini request path and the microphone path have therefore not
  been exercised against the real service.
- The app handles that case safely: with no key it falls back to typed,
  rule-based commands, which are fully tested.

---

## 6. Deliberate limitations

This is a demo, not a shop system. It has no login, no payment processing, no QR
codes, no maps or GPS, no real customer records, and no AI model trained on this
shop's data. The delivery distance is typed in by hand. Everything is fictional,
and all figures are labelled as demo/sample data.



## Team
- Piyush Srivastava: app and code
- Vaibhavi Shukla: deploying, presentation, testing and documentation
