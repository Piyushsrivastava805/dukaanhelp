"""Gemini command interpretation for the Dukaan Saathi assistant (optional).

WHAT THIS FILE DOES
    This is an OPTIONAL upgrade for the command box on the Dashboard. When a
    Gemini API key is configured, this file asks Gemini to read ONE short
    command - in English, Hindi, or Hinglish - and to answer with the SAME
    five-field JSON object that the hand-written parser in command_parser.py
    produces, and that data/shopkeeper_commands.csv uses as its `completion`
    column:

        {"action": ..., "product": ..., "quantity": ...,
         "requires_confirmation": ..., "reply": ...}

    If no key is configured, or Gemini cannot be reached, or the answer does
    not fit the contract, app.py quietly falls back to command_parser.py. The
    Dashboard therefore works exactly as it did before this file existed.

THE THREE SAFETY RULES
    1. Gemini never decides what is allowed. Every answer is checked against
       the LIVE product list and the allowed action names. An answer that does
       not fit becomes `clarify`, never a sale.
    2. `requires_confirmation` is forced to True for `record_sale` and
       `restock_product`, whatever Gemini said. The Confirm button in app.py
       is still the only thing that changes the stock.
    3. Nothing in this file writes to the database. app.py calls
       demo_data.record_sale() or demo_data.restock_product() after Confirm,
       so the expiry, stock, and bill-number rules stay in one place.

WHERE THE KEY COMES FROM
    Only from an already-configured environment variable, or from Streamlit
    secrets:

        GEMINI_API_KEY

    This file never opens .env, never calls load_dotenv(), and never scans a
    file for a key. The key is never printed, logged, or shown on screen.
"""

import json
import os

import command_parser

# ---------------------------------------------------------------------------
# 1. The contract, taken from the existing dataset
# ---------------------------------------------------------------------------
# These are the five keys, in the same order as the `completion` column in
# data/shopkeeper_commands.csv. command_parser.py uses the same list, and the
# allowed action names come straight from it too, so the two can never drift.
CONTRACT_FIELDS = ["action", "product", "quantity", "requires_confirmation", "reply"]

ALLOWED_ACTIONS = command_parser.ACTIONS
STOCK_CHANGING_ACTIONS = command_parser.STOCK_CHANGING_ACTIONS

# The Gemini model, used for BOTH typed command interpretation and voice
# transcription. Change this one line to use a different model; it must be a
# model that can answer in JSON and accept audio input.
#
# gemini-2.5-flash answers 404 ("no longer available to new users") for new API
# keys, so this uses the model the error names as its replacement.
MODEL_NAME = "gemini-3.5-flash-lite"

# The name of the environment variable / Streamlit secret to read.
ENV_VAR_NAME = "GEMINI_API_KEY"


class AssistantError(Exception):
    """Gemini could not be used this time.

    app.py catches this and falls back to the rule-based parser, so a Gemini
    problem never breaks the Dashboard.
    """


# ---------------------------------------------------------------------------
# 2. Reading the key (never from .env, never shown, never logged)
# ---------------------------------------------------------------------------
def get_api_key():
    """The Gemini API key, or "" when none is configured.

    Two places are checked, in this order:

        1. an already-configured environment variable  GEMINI_API_KEY
        2. Streamlit secrets, for a hosted deployment

    If neither has a key, "" is returned and the rule-based parser is used.
    The value is only ever held in memory - it is never written to a file,
    printed, logged, or put on screen.
    """
    from_environment = os.environ.get(ENV_VAR_NAME, "")
    if from_environment and from_environment.strip():
        return from_environment.strip()

    # Streamlit secrets are optional. When the person has not created a
    # secrets file, simply touching st.secrets raises an error - which here
    # just means "no key was configured".
    try:
        import streamlit as st

        if ENV_VAR_NAME in st.secrets:
            from_secrets = str(st.secrets[ENV_VAR_NAME]).strip()
            if from_secrets:
                return from_secrets
    except Exception:
        return ""

    return ""


def is_configured():
    """True when a Gemini key is available, so the caller can try Gemini."""
    return bool(get_api_key())


def setup_help():
    """The beginner-friendly setup message shown when there is no key.

    It explains the two supported places to put the key. It never shows, asks
    for, or echoes a key value.
    """
    return (
        "**Gemini is not connected yet, so the rule-based parser is doing the "
        "work.** Nothing is broken - the panel behaves exactly as before.\n\n"
        "To switch Gemini on, give the app a Gemini API key in ONE of these two "
        "ways:\n\n"
        "1. **Environment variable** - set `GEMINI_API_KEY` before you start "
        "Streamlit, then restart the app.\n"
        "2. **Streamlit secrets** - add this line to "
        "`.streamlit/secrets.toml`:\n"
        '   `GEMINI_API_KEY = "your-key-here"`\n\n'
        "Then restart the app. Nothing else changes: if the key is missing, "
        "wrong, or Gemini cannot be reached, the rule-based parser answers "
        "instead, so the Dashboard always keeps working.\n\n"
        "The key is read only from those two places. It is never shown on "
        "screen, never logged, and never written to the demo database."
    )


# ---------------------------------------------------------------------------
# 3. The prompt sent to Gemini
# ---------------------------------------------------------------------------
SYSTEM_INSTRUCTION = (
    "You are the command interpreter for 'Dukaan Saathi', a DEMO shopkeeper "
    "assistant for a fictional Indian grocery shop. All products, sales, and "
    "customers are fictional demo data.\n\n"
    "Read ONE short command typed in English, Hindi, or Hinglish, and answer "
    "with ONE JSON object and nothing else.\n\n"
    "The JSON object must have EXACTLY these five fields, in this order:\n"
    '  "action"                one of: ' + ", ".join(ALLOWED_ACTIONS) + "\n"
    '  "product"               the exact product name from the list, or null\n'
    '  "quantity"              a whole number greater than 0, or null\n'
    '  "requires_confirmation" true for record_sale and restock_product, '
    "false for every other action\n"
    '  "reply"                 one short sentence, in the same language the '
    "shopkeeper used\n\n"
    "RULES - follow every one of them:\n"
    "1. Never invent or translate a product name. Use a name from the list "
    "exactly as written. If the command does not clearly mean exactly one "
    'product from the list, set "product" to null and "action" to "clarify".\n'
    "2. Never guess a quantity. For record_sale and restock_product the "
    "quantity must be a whole number actually written in the command. If there "
    'is no clear number, set "quantity" to null and "action" to "clarify".\n'
    '3. If the intent is unclear, use "clarify".\n'
    '4. For "clarify", the reply must be a question the shopkeeper can answer, '
    "and the quantity must be null.\n"
    "5. check_stock and check_product_expiry need one product.\n"
    "6. check_low_stock, check_expiring_soon, check_expired and clarify need no "
    "product and no quantity.\n"
    "7. Use clarify, not a guess, when a word could mean two products. For "
    "example 'doodh' could be Dukaan Fresh Milk 1L or Doodh Biscuit Pack, and "
    "'1 kilo wala' could be Meetha Sugar 1kg or Basmati Rice 1kg.\n"
    "8. Never add extra fields and never write text outside the JSON object.\n\n"
    "EXAMPLES (all fictional demo data):\n"
    'Command: Sold 2 packs of Ghar Ka Atta 5kg at the counter.\n'
    'Answer: {"action": "record_sale", "product": "Ghar Ka Atta 5kg", '
    '"quantity": 2, "requires_confirmation": true, "reply": "Record a sale of '
    '2 x Ghar Ka Atta 5kg and reduce stock by 2. Please confirm."}\n\n'
    "Command: Restock Chai Patti 250g with 12 packs.\n"
    'Answer: {"action": "restock_product", "product": "Chai Patti 250g", '
    '"quantity": 12, "requires_confirmation": true, "reply": "Add 12 packs to '
    'Chai Patti 250g and increase its stock by 12. Please confirm."}\n\n'
    "Command: Low stock items dikhao.\n"
    'Answer: {"action": "check_low_stock", "product": null, "quantity": null, '
    '"requires_confirmation": false, "reply": "Low stock items ki list dikha '
    'raha hoon."}\n\n'
    "Command: Sell one packet.\n"
    'Answer: {"action": "clarify", "product": null, "quantity": null, '
    '"requires_confirmation": false, "reply": "Which product should I bill? '
    'Please say the exact product name."}\n\n'
    "Command: Doodh bech do.\n"
    'Answer: {"action": "clarify", "product": null, "quantity": null, '
    '"requires_confirmation": false, "reply": "Doodh se aapka matlab Dukaan '
    'Fresh Milk 1L hai ya Doodh Biscuit Pack? Aur kitne packet bechne hain?"}'
)


def _user_prompt(text, product_names):
    """The per-command part of the prompt: the shop's products, then the text."""
    product_lines = "\n".join(f"- {name}" for name in product_names)
    return (
        "The demo shop currently has exactly these products:\n"
        f"{product_lines}\n\n"
        "The shopkeeper typed this command:\n"
        f"{text}\n\n"
        "Answer with the JSON object only."
    )


# ---------------------------------------------------------------------------
# 4. Asking Gemini for one answer
# ---------------------------------------------------------------------------
def _safe_message(error, api_key):
    """A short, safe description of a Gemini problem.

    The API key is scrubbed out of the text as a safety net, and the message is
    cut short, so nothing long or secret can reach the screen or a log.
    """
    name = type(error).__name__
    text = str(error).strip()
    if api_key and api_key in text:
        text = text.replace(api_key, "[hidden]")
    text = text.splitlines()[0] if text else ""
    if len(text) > 160:
        text = text[:160] + "..."
    return (
        f"Gemini could not be reached ({name}: {text}). "
        "The rule-based parser was used instead."
    )


def _json_text(raw):
    """The JSON text inside Gemini's answer.

    Gemini is asked for JSON only, but it sometimes wraps the object in a
    ```json fence. This removes such a fence so json.loads() can read it.
    """
    text = (raw or "").strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
        text = text.rstrip()
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()


def _ask_gemini(text, product_names, api_key):
    """Send one command to Gemini and return its raw answer text."""
    # Imported here, not at the top of the file, so a missing package cannot
    # stop the app from starting. Without it, the rule-based parser is used.
    try:
        from google import genai
        from google.genai import types
    except ImportError as error:
        raise AssistantError(
            "The google-genai package is not installed, so the rule-based "
            "parser was used instead."
        ) from error

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=_user_prompt(text, product_names),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                # Ask Gemini for a JSON answer and keep it predictable.
                response_mime_type="application/json",
                temperature=0,
                max_output_tokens=512,
            ),
        )
    except Exception as error:
        # `from None` hides the original error object, which is one of the ways
        # a request detail could otherwise reach a traceback.
        raise AssistantError(_safe_message(error, api_key)) from None

    raw = getattr(response, "text", None)
    if not raw or not raw.strip():
        raise AssistantError(
            "Gemini returned an empty answer. The rule-based parser was used "
            "instead."
        )
    return raw


# ---------------------------------------------------------------------------
# 5. Checking Gemini's answer before anything is done with it
# ---------------------------------------------------------------------------
def _clean_product(value, product_names):
    """The exact demo product name, or None. Never a name the shop does not have.

    An exact match (ignoring capital letters) is tried first. A short form is
    then accepted only when it points at exactly ONE product, so "Chai Patti"
    can mean "Chai Patti 250g" but "Doodh" can never pick one of two products.
    """
    if not isinstance(value, str):
        return None
    wanted = value.strip().lower()
    if not wanted:
        return None

    for name in product_names:
        if name.lower() == wanted:
            return name

    # The dataset already says these words mean more than one product, so a
    # short-form guess must never pick one of them. "Doodh" is the example: it
    # is both "Dukaan Fresh Milk 1L" and "Doodh Biscuit Pack", so it stays a
    # question instead of becoming a sale of the wrong product.
    for word, choices in command_parser.AMBIGUOUS_KEYWORDS.items():
        in_shop = [name for name in choices if name in product_names]
        if wanted == word and len(in_shop) > 1:
            return None

    short_matches = [name for name in product_names if wanted in name.lower()]
    if len(short_matches) == 1:
        return short_matches[0]
    return None


def _clean_quantity(value):
    """A whole number greater than 0, or None."""
    # bool is a kind of int in Python, so it is rejected first: True is not 1.
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, float):
        return int(value) if value.is_integer() and value > 0 else None
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            number = int(text)
            return number if number > 0 else None
    return None


def _clean_reply(value):
    """One short sentence for the shopkeeper."""
    if isinstance(value, str) and value.strip():
        return value.strip()[:400]
    return "I could not read that command. Please say the product and a number."


def _clarify_reply(language, product):
    """A question used when Gemini's own answer was not usable."""
    if product:
        return {
            "English": (
                f"How many units of {product}? Please give a number, for example 2."
            ),
            "Hindi": f"{product} के कितने पैकेट? कृपया संख्या बताएँ।",
            "Hinglish": f"{product} ke kitne packet? Quantity batao.",
        }[language]
    return {
        "English": (
            "Which product do you mean? Please say the exact demo product name."
        ),
        "Hindi": "कौन सा प्रोडक्ट? कृपया पूरा नाम बताएँ।",
        "Hinglish": "Kaunsa product? Poora product naam batao.",
    }[language]


def validate(payload, product_names, language="English"):
    """Check one Gemini answer against the contract and the live product list.

    Returns a clean five-key dict in the dataset order. Raises AssistantError
    when the answer is not an object with exactly the five contract fields,
    because such an answer cannot be trusted at all.
    """
    if not isinstance(payload, dict):
        raise AssistantError(
            "Gemini did not return a JSON object, so the rule-based parser was "
            "used instead."
        )

    if set(payload.keys()) != set(CONTRACT_FIELDS):
        raise AssistantError(
            "Gemini returned the wrong JSON fields, so the rule-based parser was "
            "used instead."
        )

    action = payload.get("action")
    if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
        raise AssistantError(
            "Gemini returned an action name that is not in the dataset, so the "
            "rule-based parser was used instead."
        )

    product = _clean_product(payload.get("product"), product_names)
    quantity = _clean_quantity(payload.get("quantity"))
    reply = _clean_reply(payload.get("reply"))
    answered_clarify = action == "clarify"

    # Safety rule 1: a sale or a restock is impossible without a real product
    # and a real quantity, whatever Gemini said. It becomes a question instead.
    if action in STOCK_CHANGING_ACTIONS and (product is None or quantity is None):
        action = "clarify"

    # Safety rule 2: a stock or expiry check needs one product.
    if action in ("check_stock", "check_product_expiry") and product is None:
        action = "clarify"

    if action == "clarify" and not answered_clarify:
        # The answer was downgraded, so Gemini's reply sentence no longer
        # describes what will happen. Ask a real question instead.
        reply = _clarify_reply(language, product)

    # Safety rule 3: only a sale or a restock ever asks for confirmation, and
    # a question never carries a quantity. This is forced here, not trusted
    # from the model.
    if action in STOCK_CHANGING_ACTIONS:
        requires_confirmation = True
    else:
        requires_confirmation = False
        quantity = None

    return {
        "action": action,
        "product": product,
        "quantity": quantity,
        "requires_confirmation": requires_confirmation,
        "reply": reply,
    }


# ---------------------------------------------------------------------------
# 6. The one function app.py calls
# ---------------------------------------------------------------------------
def interpret(text, product_names):
    """Read one command with Gemini and return the validated five-key dict.

    `product_names` is the live list of demo product names, normally
    demo_data.get_all_products()["name"].tolist().

    Raises AssistantError when Gemini is not configured or its answer cannot be
    used, so app.py can fall back to command_parser.parse_command().
    """
    command = (text or "").strip()
    if not command:
        raise AssistantError("There was no command to interpret.")

    api_key = get_api_key()
    if not api_key:
        raise AssistantError("No Gemini API key is configured.")

    raw = _ask_gemini(command, product_names, api_key)

    try:
        payload = json.loads(_json_text(raw))
    except json.JSONDecodeError:
        raise AssistantError(
            "Gemini did not return valid JSON, so the rule-based parser was used "
            "instead."
        ) from None

    language = command_parser.detect_language(command)
    return validate(payload, product_names, language)


# ---------------------------------------------------------------------------
# 7. Voice input: hearing a short recording
# ---------------------------------------------------------------------------
# This section only turns a recording into WORDS. It never decides an action.
# app.py takes those words and sends them through interpret() above, so a
# spoken command is validated exactly like a typed one - and a spoken sale
# still stops at the Confirm button.
#
# The recording stays in memory the whole time. It is read from the audio
# widget, sent to Gemini inside one request, and then dropped. Nothing is
# written to disk, to the demo database, or to any customer record.

# The audio formats Gemini accepts. Streamlit's audio widget records WAV.
SUPPORTED_AUDIO_TYPES = (
    "audio/wav",
    "audio/mp3",
    "audio/webm",
    "audio/ogg",
    "audio/flac",
    "audio/aac",
    "audio/mp4",
)

# Different browsers and tools label the same format in different ways.
AUDIO_TYPE_ALIASES = {
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/vnd.wave": "audio/wav",
    "audio/mpeg": "audio/mp3",
    "audio/x-mp3": "audio/mp3",
    "audio/x-m4a": "audio/mp4",
    "audio/m4a": "audio/mp4",
}

# A short spoken command is only a few hundred kilobytes. This cap keeps a
# very long recording from becoming an expensive request.
MAX_AUDIO_BYTES = 5 * 1024 * 1024

# Gemini answers with this exact word when the recording has no clear speech.
NO_SPEECH_MARKER = "NO_SPEECH"

# Shown by app.py when there is no key, so the microphone is the only thing
# that is unavailable. Typed commands keep working through command_parser.py.
VOICE_NEEDS_GEMINI = (
    "**Voice input needs Gemini, and Gemini is not connected.** The microphone "
    "is the only part that is unavailable - typed commands still work with the "
    "rule-based parser, so the assistant is fully usable. To switch voice on, "
    "give the app a Gemini API key as described in the setup note above, then "
    "restart the app."
)

TRANSCRIBE_INSTRUCTION = (
    "You transcribe short spoken commands for 'Dukaan Saathi', a DEMO "
    "shopkeeper assistant for a fictional Indian grocery shop. All products and "
    "sales are fictional demo data.\n\n"
    "Write down EXACTLY the words that were spoken, and nothing else.\n\n"
    "RULES:\n"
    "1. Do not answer the command, do not explain it, and do not translate it.\n"
    "2. Keep Hindi in Devanagari script if it was spoken in Hindi.\n"
    "3. Keep Hinglish as it was spoken, for example 'Chai Patti ke teen packet "
    "bech do'.\n"
    "4. Keep numbers as words or digits, whichever was spoken.\n"
    "5. Do not add quotes, labels, notes, or punctuation you did not hear.\n"
    "6. If the recording has no clear speech, or is only noise, answer with "
    "exactly this word and nothing else: " + NO_SPEECH_MARKER
)


def _audio_mime_type(mime_type):
    """The Gemini name for an audio format, defaulting to audio/wav.

    Streamlit's recorder produces WAV, so an unknown or missing type falls back
    to that instead of failing.
    """
    text = str(mime_type or "").split(";")[0].strip().lower()
    text = AUDIO_TYPE_ALIASES.get(text, text)
    if text in SUPPORTED_AUDIO_TYPES:
        return text
    return "audio/wav"


def _clean_transcript(raw):
    """One plain line of speech, with any wrapping the model added removed."""
    text = (raw or "").strip()

    # Gemini sometimes wraps its answer in a ``` fence.
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
        text = text.rstrip()
        if text.endswith("```"):
            text = text[:-3]

    # ...or puts the words inside quotes.
    text = text.strip().strip('"').strip("'").strip()

    # A spoken command is one line, so any line breaks become spaces.
    return " ".join(text.split())


def transcribe_audio(audio_bytes, mime_type="audio/wav"):
    """Turn one short recording into the words that were spoken.

    Returns the transcript as a plain string. It does NOT decide an action:
    app.py passes the words to interpret(), so the same five-field contract and
    the same product checks apply to a spoken command.

    Raises AssistantError when there is no key, the recording is empty or too
    large, Gemini cannot be reached, or nothing clear was said.
    """
    if not audio_bytes:
        raise AssistantError(
            "That recording was empty. Please record a short command and try "
            "again."
        )

    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise AssistantError(
            "That recording is too long. Please record one short command of a "
            "few seconds."
        )

    api_key = get_api_key()
    if not api_key:
        raise AssistantError(VOICE_NEEDS_GEMINI)

    try:
        from google import genai
        from google.genai import types
    except ImportError as error:
        raise AssistantError(
            "The google-genai package is not installed, so voice input is not "
            "available. Typed commands still work."
        ) from error

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=MODEL_NAME,
            # The recording is sent as bytes straight from memory. No file is
            # written anywhere, and nothing is kept after this call.
            contents=[
                types.Part.from_bytes(
                    data=audio_bytes, mime_type=_audio_mime_type(mime_type)
                ),
                "Transcribe the spoken command in this recording.",
            ],
            config=types.GenerateContentConfig(
                system_instruction=TRANSCRIBE_INSTRUCTION,
                temperature=0,
                max_output_tokens=256,
            ),
        )
    except Exception as error:
        raise AssistantError(
            _safe_message(error, api_key).replace(
                "The rule-based parser was used instead.",
                "Typed commands still work.",
            )
        ) from None

    transcript = _clean_transcript(getattr(response, "text", None))

    if not transcript or transcript.upper().startswith(NO_SPEECH_MARKER):
        raise AssistantError(
            "I could not hear a clear command in that recording. Please speak "
            "again a little closer to the microphone, or type the command."
        )

    return transcript


# ---------------------------------------------------------------------------
# 8. The place the Adaption dataset will plug in
# ---------------------------------------------------------------------------
# The Adaption job HAS finished, and its export is at
# data/adaption_inventory_assistant.csv. It was checked, and it is not usable as
# a model: enhanced_prompt is empty in all 32 rows and enhanced_completion does
# not contain the command JSON this app expects. Only the original prompt and
# completion columns are valid, and those are the same 32 examples that are
# already in data/shopkeeper_commands.csv.
#
# So NOTHING is connected, and no Adaption-trained model is deployed. The
# rule-based parser in command_parser.py is still the fallback engine, and
# evaluate_commands.py measures it against those 32 original examples.
#
# If a future Adaption run produces usable output, this is the ONE place to load
# it: return the same five-key dict as validate() does, and app.py needs no change.
ADAPTION_CONNECTED = False


def interpret_with_adaption(text, product_names):
    """Not connected yet. Raises, so app.py falls back to the rule-based parser.

    This function is deliberately never called by app.py today. It exists so the
    finished Adaption output has an obvious home, and so calling it early is
    harmless rather than a silent wrong answer.
    """
    raise AssistantError(
        "The Adaption dataset is not connected yet, so the rule-based parser was "
        "used instead."
    )
