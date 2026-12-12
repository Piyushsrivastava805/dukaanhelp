"""Rule-based demo command parser for the Dukaan Saathi shopkeeper assistant.

WHAT THIS FILE DOES
    It turns ONE short sentence that a shopkeeper types - in English, Hindi, or
    Hinglish - into ONE small JSON object, for example:

        "Chai Patti ke 3 packet bech do"
        ->
        {"action": "record_sale", "product": "Chai Patti 250g", "quantity": 3,
         "requires_confirmation": true, "reply": "..."}

HOW IT WORKS
    Plain keyword matching, written by hand. There is NO AI model here, and
    nothing from the Adaption dataset is loaded when the app runs. The JSON
    keys and action names are copied exactly from the `completion` column in
    data/shopkeeper_commands.csv, so a trained model can be dropped in behind
    the same format later without changing app.py.

THE THREE SAFETY RULES
    1. It never invents a product. If it cannot pick exactly one of the demo
       products, the answer is `clarify` and a question.
    2. It never guesses a quantity. A sale or a restock with no number in it is
       `clarify` too.
    3. A `clarify` answer never carries a quantity, so a half-understood
       command can never be confirmed by accident.

Nothing in this file touches the database. app.py is what calls
demo_data.record_sale() or demo_data.restock_product(), and only after the
shopkeeper presses Confirm.
"""

import json
import re

# ---------------------------------------------------------------------------
# 1. The vocabulary of the dataset
# ---------------------------------------------------------------------------
# These are exactly the action names used in data/shopkeeper_commands.csv.
ACTIONS = [
    "record_sale",           # a sale at the counter - reduces stock
    "restock_product",       # new units arrived - increases stock
    "check_stock",           # how much of ONE product is left
    "check_low_stock",       # which products are at or below reorder level
    "check_expiring_soon",   # expiring today or in the next 7 days
    "check_expired",         # already expired
    "check_product_expiry",  # the expiry date of ONE product
    "clarify",               # not enough information - ask a question instead
]

# Only these two actions change stock, so only these two need a confirmation.
STOCK_CHANGING_ACTIONS = ["record_sale", "restock_product"]

# ---------------------------------------------------------------------------
# 2. The demo products and the words people use for them
# ---------------------------------------------------------------------------
# The keys must be the exact names from PRODUCTS in demo_data.py. The values
# are the short words a shopkeeper might type instead of the full name.
PRODUCT_KEYWORDS = {
    "Dukaan Fresh Milk 1L": ["dukaan fresh milk", "fresh milk", "milk", "मिल्क"],
    "Ghar Ka Atta 5kg": ["ghar ka atta", "atta", "aata", "flour", "आटा"],
    "Meetha Sugar 1kg": ["meetha sugar", "sugar", "cheeni", "चीनी", "शुगर"],
    "Chai Patti 250g": ["chai patti", "chai", "tea", "चाय पत्ती", "चाय"],
    "Namkeen Mix 200g": ["namkeen mix", "namkeen", "नमकीन"],
    "Basmati Rice 1kg": [
        "basmati rice",
        "basmati",
        "rice",
        "chawal",
        "चावल",
        "बासमती",
    ],
    "Doodh Biscuit Pack": ["doodh biscuit", "biscuit", "बिस्किट"],
    "Refined Oil 1L": ["refined oil", "oil", "tel", "तेल"],
}

# Words that genuinely mean more than one product. The parser asks which one
# instead of picking. "Doodh" is the best example: milk or the biscuit pack.
AMBIGUOUS_KEYWORDS = {
    "doodh": ["Dukaan Fresh Milk 1L", "Doodh Biscuit Pack"],
    "दूध": ["Dukaan Fresh Milk 1L", "Doodh Biscuit Pack"],
    "1 kilo wala": ["Meetha Sugar 1kg", "Basmati Rice 1kg"],
    "1 किलो वाला": ["Meetha Sugar 1kg", "Basmati Rice 1kg"],
    "kilo wala": ["Meetha Sugar 1kg", "Basmati Rice 1kg"],
    "किलो वाला": ["Meetha Sugar 1kg", "Basmati Rice 1kg"],
}

# ---------------------------------------------------------------------------
# 3. Numbers and the words that follow them
# ---------------------------------------------------------------------------
# Digits are easy ("2"). These are the number WORDS people type.
NUMBER_WORDS = {
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "fifteen": 15, "twenty": 20,
    # Hindi
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "बारह": 12, "बीस": 20,
    # Hinglish
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
}

# A number counts as a quantity when one of these words follows it.
COUNT_UNITS = [
    "packet", "packets", "pack", "packs", "piece", "pieces", "pcs", "pc",
    "unit", "units", "bottle", "bottles", "pouch", "pouches", "box", "boxes",
    "पैकेट", "पैकेट्स", "बोतल", "यूनिट", "डिब्बा", "नग",
]

# Weight and volume words also carry a quantity ("20 kilo"), but a counting
# word is always preferred, because "5 किलो के 10 पैकेट" means 10 packets.
WEIGHT_UNITS = [
    "kilo", "kilos", "kg", "kgs", "gram", "grams", "g", "litre", "litres",
    "liter", "liters", "l", "ml", "किलो", "ग्राम", "लीटर",
]

# ---------------------------------------------------------------------------
# 4. The words that show what the shopkeeper wants to DO
# ---------------------------------------------------------------------------
EXPIRY_WORDS = [
    "expiry", "expire", "expires", "expired", "expiring",
    "एक्सपायर", "एक्सपायरी", "खराब",
]

# These mean "the date has already gone", not "it will go soon".
EXPIRED_ALREADY_WORDS = [
    "already expired", "already expire", "expired product", "expired products",
    "expired hai", "expire ho gaya", "expire ho chuka", "expire ho chuke",
    "एक्सपायर हो चुका", "एक्सपायर हो चुके", "एक्सपायर हो गया", "एक्सपायर हो गए",
]

LOW_STOCK_WORDS = [
    "low stock", "low on stock", "running low", "stock low", "kam stock",
    "reorder", "reorder level", "khatam", "khatm", "खत्म", "कम स्टॉक", "रीऑर्डर",
]

RESTOCK_WORDS = [
    "restock", "restocked", "stock mein add", "stock me add", "stock mein daal",
    "stock badhao", "stock badha", "stock badh", "increase stock", "top up",
    "aa gaya", "aa gaye", "godown", "मंगाओ", "स्टॉक में जोड़", "स्टॉक में डाल",
    "स्टॉक बढ़ा",
]

# "add 15 units" means a restock, but a bare "add" is too vague, because
# "add 4 milk to today's sales" is a sale and not a restock.
RESTOCK_ADD_PATTERN = re.compile(
    r"\badd\b[^.]{0,20}\b(units?|packets?|packs?|pieces?|पैकेट|यूनिट)\b"
)

SALE_WORDS = [
    "sell", "sold", "sale", "sales", "bill", "billed", "counter",
    "bech", "becha", "bika", "bikri", "बेच", "बिक", "बिका", "बिक्री",
]

STOCK_QUESTION_WORDS = [
    "stock", "how much", "how many", "left", "remaining", "bacha", "kitna",
    "kitne", "dikhao", "batao", "स्टॉक", "कितना", "कितने", "बचा", "दिखाओ", "बताओ",
]

# Only used to choose the language of the reply. These words do not appear in
# the English commands, so "Ghar Ka Atta" is not mistaken for Hinglish.
HINGLISH_WORDS = [
    "bech", "bacha", "kitna", "kitne", "karo", "karna", "hai", "hain",
    "dikhao", "batao", "badhao", "hua", "gaya", "gaye", "mein", "nahi", "koi",
    "wala", "khatam", "badha",
]

# ---------------------------------------------------------------------------
# 5. Small helpers
# ---------------------------------------------------------------------------
def _contains_word(text, word):
    """True if `word` appears in `text` as a whole word or phrase.

    This stops "oil" matching inside "boil", and "do" matching inside "doodh".
    """
    pattern = r"(?<![\w])" + re.escape(word) + r"(?![\w])"
    return re.search(pattern, text) is not None


def _has_any(text, words):
    """True if any word or phrase from the list appears in the text."""
    return any(_contains_word(text, word) for word in words)


def _alternation(words):
    """Turn a list of words into one regex choice, longest word first."""
    return "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))


# Built once when the file is imported, so the patterns are not rebuilt for
# every command.
_COUNT_UNIT_PART = _alternation(COUNT_UNITS)
_WEIGHT_UNIT_PART = _alternation(WEIGHT_UNITS)
_NUMBER_WORD_PART = _alternation(NUMBER_WORDS)

_DIGIT_PLUS_UNIT = {
    "count": re.compile(rf"(?<![\w.])(\d{{1,4}})\s*(?:{_COUNT_UNIT_PART})\b"),
    "weight": re.compile(rf"(?<![\w.])(\d{{1,4}})\s*(?:{_WEIGHT_UNIT_PART})\b"),
}
_WORD_PLUS_UNIT = {
    "count": re.compile(
        rf"(?<![\w.])({_NUMBER_WORD_PART})\s+(?:{_COUNT_UNIT_PART})\b"
    ),
    "weight": re.compile(
        rf"(?<![\w.])({_NUMBER_WORD_PART})\s+(?:{_WEIGHT_UNIT_PART})\b"
    ),
}

# A plain number with no unit after it, for example "Bill 1".
_BARE_DIGIT = re.compile(r"(?<![\w.])(\d{1,4})(?![\w.])")

# ---------------------------------------------------------------------------
# 6. Which product is this sentence about?
# ---------------------------------------------------------------------------
def _match_product(lowered, product_names):
    """Find which demo product the sentence is about.

    Returns three things:

        product     the exact product name, or None when it is unclear
        ambiguous   the products it could be when more than one fits
        working     the sentence with the product words cut out, so a number
                    inside a name like "Ghar Ka Atta 5kg" is never mistaken
                    for a quantity

    Three tries, best first: the full name, then a short keyword that belongs
    to exactly one product, then a word that really is ambiguous.
    """
    # (a) The full product name, exactly as it appears in demo_data.py.
    for name in product_names:
        if name.lower() in lowered:
            return name, [], lowered.replace(name.lower(), " ")

    # (b) A short keyword that belongs to exactly one product.
    found_names = []
    found_words = []
    for name, words in PRODUCT_KEYWORDS.items():
        if name not in product_names:
            continue  # the product was renamed or deleted, so skip it
        for word in words:
            if _contains_word(lowered, word):
                found_names.append(name)
                found_words.append(word)
                break

    unique_names = list(dict.fromkeys(found_names))
    if len(unique_names) == 1:
        working = lowered
        for word in found_words:
            working = working.replace(word, " ")
        return unique_names[0], [], working
    if len(unique_names) > 1:
        # Two different products were named, for example "atta aur chawal".
        return None, unique_names, lowered

    # (c) A word that could mean more than one product, such as "doodh".
    for word, choices in AMBIGUOUS_KEYWORDS.items():
        if _contains_word(lowered, word):
            available = [name for name in choices if name in product_names]
            if len(available) > 1:
                return None, available, lowered.replace(word, " ")

    return None, [], lowered


# ---------------------------------------------------------------------------
# 7. How many?
# ---------------------------------------------------------------------------
def _number_before_unit(text, unit_kind, allow_words):
    """The last number followed by a unit word, or None.

    `unit_kind` is "count" (packets, units) or "weight" (kilo, litre).
    `allow_words` says whether number WORDS like "do" are allowed; they are
    only allowed directly before a counting word, because "bech do" means
    "sell" and not "2".
    """
    pattern = (
        _WORD_PLUS_UNIT[unit_kind] if allow_words else _DIGIT_PLUS_UNIT[unit_kind]
    )

    found = None
    for match in pattern.finditer(text):
        token = match.group(1)
        found = int(token) if token.isdigit() else NUMBER_WORDS[token]
    return found


def _find_quantity(text):
    """Find the quantity in a command, or None if there is not one.

    Four tries, best first:
      1. a digit before a counting word      "2 packets", "10 पैकेट"
      2. a number word before a counting word "ek bottle", "दो पैकेट"
      3. a digit before a weight word         "20 kilo"
      4. a bare digit                         "Bill 1"

    A counting word always wins, because "आटा 5 किलो के 10 पैकेट" is 10
    packets and not 5 kilos.
    """
    for unit_kind in ("count", "weight"):
        for allow_words in (False, True):
            found = _number_before_unit(text, unit_kind, allow_words)
            if found is not None:
                return found

    for match in _BARE_DIGIT.finditer(text):
        return int(match.group(1))
    return None


# ---------------------------------------------------------------------------
# 8. What does the shopkeeper want to do?
# ---------------------------------------------------------------------------
def _detect_action(text, product):
    """Pick one action name for a sentence. The first matching rule wins."""
    # Expiry first, because "expiring" is a check and never a sale.
    if _has_any(text, EXPIRY_WORDS):
        if product is not None:
            return "check_product_expiry"
        if _has_any(text, EXPIRED_ALREADY_WORDS):
            return "check_expired"
        return "check_expiring_soon"

    if _has_any(text, LOW_STOCK_WORDS):
        return "check_low_stock"

    # Restock before sale, because "stock mein add kar do" is not a sale.
    if _has_any(text, RESTOCK_WORDS) or RESTOCK_ADD_PATTERN.search(text):
        return "restock_product"

    if _has_any(text, SALE_WORDS):
        return "record_sale"

    if _has_any(text, STOCK_QUESTION_WORDS):
        return "check_stock"

    return "clarify"


def _needs_clarification(action, product, quantity):
    """True when the sentence is missing something the action cannot work without."""
    if action in STOCK_CHANGING_ACTIONS:
        return product is None or quantity is None
    if action in ("check_stock", "check_product_expiry"):
        return product is None
    return False


# ---------------------------------------------------------------------------
# 9. Which language should the reply be in?
# ---------------------------------------------------------------------------
def detect_language(text):
    """Return "Hindi", "Hinglish", or "English" for the typed command."""
    if any("\u0900" <= character <= "\u097f" for character in text):
        return "Hindi"
    lowered = text.lower()
    if any(_contains_word(lowered, word) for word in HINGLISH_WORDS):
        return "Hinglish"
    return "English"


# ---------------------------------------------------------------------------
# 10. The reply sentence for each action, in each language
# ---------------------------------------------------------------------------
# These follow the wording used in data/shopkeeper_commands.csv. The reply is
# what the shopkeeper sees, so it is written in the language they typed.
REPLIES = {
    "record_sale": {
        "English": "Record a sale of {quantity} x {product} and reduce stock by {quantity}. Please confirm.",
        "Hindi": "{product} के {quantity} पैकेट की बिक्री दर्ज करूँ और स्टॉक {quantity} कम करूँ? कृपया पुष्टि करें।",
        "Hinglish": "{product} ke {quantity} packet ki sale record karke stock {quantity} kam kar doon? Please confirm karo.",
    },
    "restock_product": {
        "English": "Add {quantity} units to {product} and increase its stock by {quantity}. Please confirm.",
        "Hindi": "{product} के {quantity} पैकेट स्टॉक में जोड़ूँ? कृपया पुष्टि करें।",
        "Hinglish": "{product} ka stock {quantity} badha doon? Please confirm karo.",
    },
    "check_stock": {
        "English": "Checking the current stock of {product}.",
        "Hindi": "{product} का मौजूदा स्टॉक देख रहा हूँ।",
        "Hinglish": "{product} ka current stock check kar raha hoon.",
    },
    "check_low_stock": {
        "English": "Checking which products are at or below their reorder level.",
        "Hindi": "कौन से प्रोडक्ट रीऑर्डर लेवल पर या उससे नीचे हैं, देख रहा हूँ।",
        "Hinglish": "Low stock items ki list dikha raha hoon.",
    },
    "check_expiring_soon": {
        "English": "Checking which products expire today or in the next 7 days.",
        "Hindi": "अगले 7 दिन में एक्सपायर होने वाले प्रोडक्ट देख रहा हूँ।",
        "Hinglish": "Agle 7 din mein expire hone wale products check kar raha hoon.",
    },
    "check_expired": {
        "English": "Checking which products have already expired. These are not counted as expiring soon.",
        "Hindi": "जो प्रोडक्ट एक्सपायर हो चुके हैं, वे देख रहा हूँ।",
        "Hinglish": "Expired products check kar raha hoon.",
    },
    "check_product_expiry": {
        "English": "Checking the expiry date of {product}.",
        "Hindi": "{product} की एक्सपायरी डेट देख रहा हूँ।",
        "Hinglish": "{product} ki expiry date check kar raha hoon.",
    },
}


def _clarify_reply(language, product, ambiguous, intended_action):
    """The question to ask when the sentence was not clear enough."""
    if len(ambiguous) >= 2:
        choices = " or ".join(ambiguous[:3])
        return {
            "English": f"Which one did you mean: {choices}? Please say the full product name.",
            "Hindi": f"क्या आपका मतलब {choices} में से कौन सा है? कृपया पूरा नाम बताएँ।",
            "Hinglish": f"{choices} mein se kaunsa? Poora product naam batao.",
        }[language]

    if product is None:
        return {
            "English": "Which product do you mean? The demo shop has 8 products, for example Ghar Ka Atta 5kg or Chai Patti 250g.",
            "Hindi": "कौन सा प्रोडक्ट? डेमो दुकान में 8 प्रोडक्ट हैं, जैसे Ghar Ka Atta 5kg या Chai Patti 250g।",
            "Hinglish": "Kaunsa product? Demo dukaan mein 8 products hain, jaise Ghar Ka Atta 5kg ya Chai Patti 250g.",
        }[language]

    if intended_action in STOCK_CHANGING_ACTIONS:
        return {
            "English": f"How many units of {product}? Please give a number, for example 2.",
            "Hindi": f"{product} के कितने पैकेट? कृपया संख्या बताएँ।",
            "Hinglish": f"{product} ke kitne packet? Quantity batao.",
        }[language]

    return {
        "English": f"I am not sure what to do with {product}. Try: How much {product} is left?",
        "Hindi": f"{product} के बारे में क्या करना है? जैसे: {product} का स्टॉक कितना है?",
        "Hinglish": f"{product} ke baare mein kya karna hai? Jaise: {product} ka stock kitna hai?",
    }[language]


# ---------------------------------------------------------------------------
# 11. The one function app.py calls
# ---------------------------------------------------------------------------
def _reply(action, intended_action, language, product, quantity, ambiguous):
    """Build the reply sentence for a finished answer."""
    if action == "clarify":
        return _clarify_reply(language, product, ambiguous, intended_action)
    return REPLIES[action][language].format(product=product, quantity=quantity)


def _build_result(action, intended_action, product, quantity, language, ambiguous):
    """Assemble the five-key answer, in the same order as the dataset."""
    if action in STOCK_CHANGING_ACTIONS:
        requires_confirmation = True
        # A quantity is only kept for a sale or a restock. A stock check never
        # carries one, so no number is ever shown where it does not belong.
    else:
        requires_confirmation = False
        quantity = None

    return {
        "action": action,
        "product": product,
        "quantity": quantity,
        "requires_confirmation": requires_confirmation,
        "reply": _reply(action, intended_action, language, product, quantity, ambiguous),
    }


def parse_command(text, product_names):
    """Turn one typed command into the five-key answer dict.

    `product_names` is the list of exact product names in the demo shop,
    normally demo_data.get_all_products()["name"].tolist(). The parser only
    ever returns a name from that list, so it can never invent a product.
    """
    original = (text or "").strip()
    lowered = original.lower()
    language = detect_language(original)

    product, ambiguous, working = _match_product(lowered, product_names)
    quantity = _find_quantity(working)
    intended_action = _detect_action(working, product)

    if _needs_clarification(intended_action, product, quantity):
        action = "clarify"
    else:
        action = intended_action

    return _build_result(
        action, intended_action, product, quantity, language, ambiguous
    )


def to_json(parsed):
    """The answer as a JSON string, ready to show on screen.

    ensure_ascii=False keeps Hindi readable instead of turning it into
    \u0905 style escapes. The keys stay in dataset order.
    """
    return json.dumps(parsed, ensure_ascii=False)
