"""Customer support classification and templates (v1.0.4).

Classification is deterministic keyword matching on the message
body, not a language model judgement. Sensitive cases (refund,
dispute, legal) are always flagged for escalation and always
require human approval before any reply is sent, unless a seller
has explicitly configured a narrowly defined automation policy
for that exact case type. No such policy is configured by default.
"""

import re

SENSITIVE_CLASSIFICATIONS = {"refund", "dispute"}

CLASSIFICATION_KEYWORDS: dict[str, list[str]] = {
    "refund": ["refund", "money back", "reimburse"],
    "return": ["return", "send back", "exchange"],
    "shipping": ["shipping", "delivery", "tracking", "arrived", "when will", "late delivery"],
    "complaint": ["broken", "damaged", "wrong item", "not working", "disappointed", "terrible"],
    "dispute": ["dispute", "chargeback", "lawyer", "legal", "sue", "fraud"],
    "question": ["how", "what", "when", "where", "does", "can i", "is it"],
}


def classify_message(body: str) -> dict:
    """Classify a message body with keyword rules."""
    text = (body or "").lower()
    for classification in ("dispute", "refund", "complaint", "return", "shipping", "question"):
        for keyword in CLASSIFICATION_KEYWORDS[classification]:
            if keyword in text:
                return {
                    "classification": classification,
                    "sensitive": classification in SENSITIVE_CLASSIFICATIONS or classification == "complaint",
                    "keyword": keyword,
                    "reason": f"Message contains the keyword '{keyword}'.",
                }
    return {
        "classification": "other",
        "sensitive": False,
        "keyword": None,
        "reason": "No classification keyword matched.",
    }


def is_sensitive(classification: str) -> bool:
    return classification in SENSITIVE_CLASSIFICATIONS


def render_template(body_template: str, context: dict) -> str:
    """Render a template, replacing {key} placeholders with stored values only."""
    result = body_template
    for key, value in context.items():
        result = result.replace("{" + key + "}", str(value))
    result = re.sub(r"\{[a-zA-Z_0-9]+\}", "", result)
    return result.strip()
