import re
from typing import Dict, Any, List, Tuple
from rapidfuzz import fuzz

from .db import DB

STOPWORDS = set(
    [
        "the",
        "is",
        "are",
        "a",
        "an",
        "to",
        "for",
        "of",
        "और",
        "का",
        "की",
        "के",
        "है",
        "यह",
        "ये",
        "तो",
        "पर",
    ]
)

FAKE_RULE_KEYWORDS = [
    "send aadhaar",
    "processing fee",
    "whatsapp registration",
    "deposit",
    "agent",
    "fees",
    "आधार",
    "फीस",
    "वॉट्सएप",
    "रजिस्ट्रेशन",
    "डिपॉजिट",
    "एजेंट",
]


def tokenize(text: str) -> List[str]:
    text = text.lower()
    # split on non-word; keep Devanagari by not removing chars, just split spaces
    tokens = re.findall(r"[\w\-]+", text, flags=re.UNICODE)
    # remove pure digits and stopwords
    tokens = [t for t in tokens if not t.isdigit() and t not in STOPWORDS]
    return tokens


def contains_fake_indicators(text: str) -> bool:
    t = text.lower()
    for kw in FAKE_RULE_KEYWORDS:
        if kw in t:
            return True
    return False


def verify_message(message: str, db: DB) -> Tuple[str, Dict[str, Any]]:
    """Return (label, context) where label is Verified/Fake/Suspicious."""
    # Rule-based immediate fake
    if contains_fake_indicators(message):
        return "Fake", {"reason": "Message contains known scam indicators (fees, WhatsApp, Aadhaar, deposit, agent)."}

    tokens = tokenize(message)
    # Connect DB and search
    ok, err = db.connect()
    if not ok:
        # Without DB, we can only be suspicious unless rule-based fake matched
        return "Suspicious", {"reason": f"DB lookup unavailable: {err}"}

    db.ensure_indexes()

    schemes = db.search_official_schemes(tokens)
    if schemes:
        # pick best scheme by fuzzy matching of scheme_name in message
        best = max(
            schemes,
            key=lambda s: fuzz.partial_ratio(s.get("scheme_name", "").lower(), message.lower()),
        )
        return "Verified", {"scheme": best}

    scams = db.search_known_scams(tokens)
    if scams:
        best = max(
            scams,
            key=lambda s: fuzz.partial_ratio(" ".join(s.get("indicators", [])).lower(), message.lower()),
        )
        return "Fake", {"scam": best}

    return "Suspicious", {"reason": "No matching official scheme or known scam found in DB."}