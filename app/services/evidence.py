"""Checks that quotes returned by the LLM really come from the source text."""
import json
import re
from typing import Optional

STOPWORDS = frozenset(
    "a an and are as at be by for from had has have i in is it me my of on or our that the their this to was we "
    "were will with you your".split()
)


def normalise(text: str) -> str:
    text = text.lower().translate(str.maketrans("‘’“”–—", "''\"\"--"))
    return " ".join(text.split())


def quote_in(quote: Optional[str], source: str) -> bool:
    """True when the quote appears in the source as whole words."""
    needle = normalise(quote or "").strip(" .,;:\"'")
    if len(needle) < 2:
        return False
    return re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", normalise(source)) is not None


def keywords(text: str) -> set[str]:
    words = re.findall(r"[\w+#]+", normalise(text))
    return {word.removesuffix("s") for word in words if word not in STOPWORDS}


def parse_json_object(raw: str) -> dict:
    """Reads the JSON object in an LLM reply. Raises ValueError when there is none."""
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except RecursionError as exc:
        raise ValueError("LLM returned deeply nested JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("LLM returned no JSON object")
    return data
