import json
from typing import Dict, Any

CLASSIFIER_PROMPT = (
    "You are an agriculture misinformation detection expert for rural India.\n"
    "Classify the given message into:\n"
    "- Verified: Matches a real govt scheme in DB\n"
    "- Fake: Matches a known scam pattern\n"
    "- Suspicious: Not enough info or unverifiable\n\n"
    "Return JSON with:\n"
    "{\n  \"label\": \"Verified/Fake/Suspicious\",\n  \"reason\": \"brief explanation\"\n}\n"
    "Message: <<input>>\n"
)


# Placeholder classifier using rule-based explanation.
# In production, swap this function to call an LLM with CLASSIFIER_PROMPT.

def classify_message(message: str, preliminary_label: str, preliminary_reason: str) -> Dict[str, Any]:
    """
    Wrap the provided prompt and return a JSON structure. We use the verification
    outcome as the classification signal to ensure consistency.
    """
    return {
        "label": preliminary_label,
        "reason": preliminary_reason,
        "prompt": CLASSIFIER_PROMPT.replace("<<input>>", message),
    }