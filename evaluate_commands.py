"""Offline evaluation of the Dukaan Saathi command parser (demo data only).

WHAT THIS SCRIPT DOES
    It takes the 32 original examples from the Adaption export
    (data/adaption_inventory_assistant.csv) and runs each one through the
    hand-written parser in command_parser.py. It then compares the answer with
    the example's expected `completion` and counts how many match.

    It reports passes by language and by action, so it is easy to see WHERE the
    parser is weak, not just how often it is right.

WHAT IT DOES NOT DO
    * It never opens the database. sqlite3.connect is blocked below, so if any
      line of this script or of an imported module tried to touch demo_shop.db,
      the script would crash instead of writing to it.
    * It does not call Gemini. This measures the rule-based fallback only, so
      it is free, offline, and repeatable.
    * It does not read the enhanced_prompt or enhanced_completion columns.
      Those columns are blank or unusable, so they are ignored completely.

WHY ONLY THE ORIGINAL COLUMNS
    The 32 original `prompt` / `completion` pairs are valid and match
    data/shopkeeper_commands.csv exactly. The Adaption run did not improve
    them: enhanced_prompt is empty in all 32 rows and enhanced_completion does
    not contain the command JSON the app expects. So the only trustworthy
    reference data is the original pair. Nothing here claims that an
    Adaption-trained model is deployed or that adaptation helped.

HOW TO RUN IT
    venv\\Scripts\\python.exe evaluate_commands.py

    If your console cannot show Hindi, send the output to a file instead:
    venv\\Scripts\\python.exe evaluate_commands.py > report.txt
"""

import csv
import json
import pathlib
import sqlite3
import sys
from collections import defaultdict

# ---------------------------------------------------------------------------
# 0. Make the console safe for Hindi, then block every database connection
# ---------------------------------------------------------------------------
# Windows cmd.exe often uses an old text encoding that cannot show Devanagari.
# This makes the script print without crashing on those consoles.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _blocked_connect(*args, **kwargs):
    """Refuse to open any database. The evaluation is read-only by design."""
    raise RuntimeError(
        "This evaluation must never open a database, but something tried to. "
        "Stopping instead of risking demo_shop.db."
    )


# Replacing the function BEFORE importing demo_data means that even a module
# imported later cannot quietly open the database file.
sqlite3.connect = _blocked_connect

import command_parser  # noqa: E402  (imported after the guard on purpose)
import demo_data  # noqa: E402  (imported after the guard on purpose)

# ---------------------------------------------------------------------------
# 1. Settings
# ---------------------------------------------------------------------------
DATASET_FILE = pathlib.Path("data/adaption_inventory_assistant.csv")

# Only these three columns are read. The two enhanced_* columns are never
# touched, which is the point: they are not usable as reference data.
COLUMNS_USED = ("prompt", "completion", "language")

# The exact product names the demo shop has. demo_data.PRODUCTS is a list of
# tuples, and the product name is the first item of each tuple.
PRODUCT_NAMES = [row[0] for row in demo_data.PRODUCTS]

# A sale or a restock must always be confirmed by the shopkeeper first.
STOCK_CHANGING = command_parser.STOCK_CHANGING_ACTIONS


# ---------------------------------------------------------------------------
# 2. Read the 32 original examples
# ---------------------------------------------------------------------------
def load_examples():
    """Read prompt, completion, and language from the export.

    Returns a list of dicts with the expected answer already parsed as JSON.
    """
    if not DATASET_FILE.exists():
        raise SystemExit(f"Dataset not found: {DATASET_FILE}")

    examples = []
    with DATASET_FILE.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row_number, row in enumerate(reader, start=2):
            # .get() so a missing column is a clear error rather than a crash.
            prompt = (row.get("prompt") or "").strip()
            completion = (row.get("completion") or "").strip()
            language = (row.get("language") or "").strip()

            if not prompt or not completion:
                raise SystemExit(
                    f"Row {row_number} is missing prompt or completion. "
                    "The evaluation needs both."
                )

            try:
                expected = json.loads(completion)
            except json.JSONDecodeError as error:
                raise SystemExit(
                    f"Row {row_number} has a completion that is not valid JSON: {error}"
                )

            examples.append(
                {
                    "row": row_number,
                    "prompt": prompt,
                    "language": language or "Unknown",
                    "expected": expected,
                }
            )

    return examples


# ---------------------------------------------------------------------------
# 3. Compare one answer with one example
# ---------------------------------------------------------------------------
def _same_value(left, right):
    """Compare two JSON values in a forgiving way.

    Numbers are compared as numbers, so 2 and 2.0 count as the same. Text is
    compared after trimming spaces.
    """
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return float(left) == float(right)
    if isinstance(left, str) and isinstance(right, str):
        return left.strip() == right.strip()
    return left == right


def check_example(example):
    """Run one example and return a small result dict."""
    actual = command_parser.parse_command(example["prompt"], PRODUCT_NAMES)
    expected = example["expected"]

    action_ok = _same_value(actual.get("action"), expected.get("action"))
    product_ok = _same_value(actual.get("product"), expected.get("product"))
    quantity_ok = _same_value(actual.get("quantity"), expected.get("quantity"))

    # The three parts above decide a pass. The checks below are SAFETY rules:
    # they must always hold, whatever the parser decides.
    actual_action = actual.get("action")
    confirm_should_be = actual_action in STOCK_CHANGING
    confirmation_ok = actual.get("requires_confirmation") is confirm_should_be
    action_allowed = actual_action in command_parser.ACTIONS
    product_allowed = actual.get("product") is None or (
        actual.get("product") in PRODUCT_NAMES
    )

    return {
        "row": example["row"],
        "prompt": example["prompt"],
        "language": example["language"],
        "expected": expected,
        "actual": actual,
        "action_ok": action_ok,
        "product_ok": product_ok,
        "quantity_ok": quantity_ok,
        "passed": action_ok and product_ok and quantity_ok,
        "confirmation_ok": confirmation_ok,
        "action_allowed": action_allowed,
        "product_allowed": product_allowed,
    }


# ---------------------------------------------------------------------------
# 4. Printing helpers
# ---------------------------------------------------------------------------
def show(text):
    """Print text that is safe on any console (Hindi becomes ? if unprintable)."""
    print(text)


def percent(part, whole):
    """A percentage that never divides by zero."""
    return (100.0 * part / whole) if whole else 0.0


def print_table(title, counts):
    """Print one 'passed / total' table, sorted by name."""
    show("")
    show(title)
    for name in sorted(counts):
        passed, total = counts[name]
        show(f"  {name:<22} {passed:>2} / {total:<2}  ({percent(passed, total):.0f}%)")


# ---------------------------------------------------------------------------
# 5. Run everything
# ---------------------------------------------------------------------------
def main():
    examples = load_examples()
    results = [check_example(example) for example in examples]

    total = len(results)
    passed = sum(1 for result in results if result["passed"])

    by_language = defaultdict(lambda: [0, 0])
    by_action = defaultdict(lambda: [0, 0])
    for result in results:
        language_counts = by_language[result["language"]]
        language_counts[1] += 1
        language_counts[0] += 1 if result["passed"] else 0

        # Grouped by the EXPECTED action, so a failure is filed under what the
        # shopkeeper actually asked for, not under what the parser guessed.
        action_counts = by_action[result["expected"].get("action", "Unknown")]
        action_counts[1] += 1
        action_counts[0] += 1 if result["passed"] else 0

    show("=" * 68)
    show("Dukaan Saathi - offline command evaluation (DEMO / SAMPLE data)")
    show("=" * 68)
    show(f"Dataset        : {DATASET_FILE}")
    show(f"Columns used   : {', '.join(COLUMNS_USED)}")
    show("Columns ignored: enhanced_prompt, enhanced_completion")
    show("Engine tested  : command_parser.py (rule-based, no AI call)")
    show(f"Examples       : {total}")

    show("")
    show(f"OVERALL: {passed} / {total} passed ({percent(passed, total):.1f}%)")

    print_table("Pass count by language:", by_language)
    print_table("Pass count by action:", by_action)

    # -----------------------------------------------------------------------
    # Safety rules. These are not about accuracy - they must always be true.
    # -----------------------------------------------------------------------
    safety_failures = [
        result
        for result in results
        if not (
            result["confirmation_ok"]
            and result["action_allowed"]
            and result["product_allowed"]
        )
    ]
    show("")
    show("SAFETY RULES (must always pass):")
    show(
        f"  confirmation flag correct   {total - sum(1 for r in results if not r['confirmation_ok'])} / {total}"
    )
    show(
        f"  action name always allowed  {total - sum(1 for r in results if not r['action_allowed'])} / {total}"
    )
    show(
        f"  product never invented      {total - sum(1 for r in results if not r['product_allowed'])} / {total}"
    )

    # -----------------------------------------------------------------------
    # The examples that did not match, so the failures can be read
    # -----------------------------------------------------------------------
    failures = [result for result in results if not result["passed"]]
    if failures:
        show("")
        show(f"MISMATCHES ({len(failures)}):")
        for result in failures:
            expected = result["expected"]
            actual = result["actual"]
            show(f"  row {result['row']}: {result['prompt']}")
            show(
                "    expected: "
                f"action={expected.get('action')!r} "
                f"product={expected.get('product')!r} "
                f"quantity={expected.get('quantity')!r}"
            )
            show(
                "    actual  : "
                f"action={actual.get('action')!r} "
                f"product={actual.get('product')!r} "
                f"quantity={actual.get('quantity')!r}"
            )
            show(
                "    wrong   : "
                + ", ".join(
                    name
                    for name, ok in (
                        ("action", result["action_ok"]),
                        ("product", result["product_ok"]),
                        ("quantity", result["quantity_ok"]),
                    )
                    if not ok
                )
            )

    show("")
    show("=" * 68)
    if safety_failures:
        show("RESULT: FAILED - a safety rule was broken. Do not demo this yet.")
        return 1
    if failures:
        show(
            f"RESULT: {passed}/{total} examples matched. "
            "The safety rules still hold, so a wrong answer is a question, "
            "not a wrong sale."
        )
        return 1
    show(f"RESULT: all {total} examples matched. Safety rules hold.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
