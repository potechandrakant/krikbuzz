"""Small, deterministic chat checks that work without an external AI service."""

import re
import unicodedata


_WORD = re.compile(r"[^a-z0-9]+")
_THREATS = re.compile(
    r"\b(?:kill|hurt|beat|attack)\s+(?:you|yourself)\b|"
    r"\b(?:i will|i am going to|i'm going to|we will)\s+"
    r"(?:find|hurt|kill|beat|attack)\s+you\b|"
    r"\bgo\s+die\b|\bhate\s+you\b"
)
_TARGETED_INSULTS = re.compile(
    r"\b(?:you are|youre|you|u are)\s+"
    r"(?:an?\s+)?(?:idiot|moron|dumbass|loser|scumbag|piece of shit)\b"
)
_WORD_TOKEN = re.compile(r"[a-z0-9]+")
_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)


def moderation_reason(message: str) -> str | None:
    """Return an internal block reason, or None when the message is acceptable.

    Rules target explicit threats/direct insults and high-confidence spam signals.
    Ordinary cricket terms such as "stupid shot" are intentionally allowed.
    """
    normalized = unicodedata.normalize("NFKC", message).casefold()
    normalized = _WORD.sub(" ", normalized).strip()
    if _THREATS.search(normalized) or _TARGETED_INSULTS.search(normalized):
        return "abusive"

    tokens = _WORD_TOKEN.findall(normalized)
    if len(_URL.findall(message)) >= 3:
        return "spam"
    if re.search(r"(.)\1{9,}", normalized):
        return "spam"
    if len(tokens) >= 5 and max(tokens.count(token) for token in set(tokens)) >= 5:
        return "spam"
    # All caps is only a signal when the message is long enough to avoid blocking
    # normal short celebrations such as "SIX!".
    letters = [char for char in message if char.isalpha()]
    if len(letters) >= 16 and sum(char.isupper() for char in letters) / len(letters) >= 0.9:
        return "spam"
    return None
