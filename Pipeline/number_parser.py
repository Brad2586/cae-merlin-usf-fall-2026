"""Deterministic parser for the spoken numeric forms required by SRS R1."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation


_ONES = {
    "zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "niner": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
_SCALES = {"hundred": 100, "thousand": 1000}
_DIGITS = {key: str(value) for key, value in _ONES.items() if value < 10}


def parse_spoken_number(text: str) -> Decimal:
    """Parse digits or English number words in the SRS-supported domain.

    Percent phrases are converted to their fractional value (34 percent -> .34).
    At most two decimal places are accepted and the unscaled spoken value must be
    in the inclusive range -99,999 through 99,999.
    """
    normalized = re.sub(r"[-,]", " ", str(text).casefold()).strip()
    is_percent = bool(re.search(r"\b(percent|percentage)\b", normalized))
    normalized = re.sub(r"\b(percent|percentage)\b", "", normalized).strip()
    negative = normalized.startswith("minus ") or normalized.startswith("negative ")
    normalized = re.sub(r"^(minus|negative)\s+", "", normalized)

    try:
        numeric = Decimal(normalized)
    except InvalidOperation:
        numeric = _parse_words(normalized)

    if negative:
        numeric = -numeric
    if not Decimal("-99999") <= numeric <= Decimal("99999"):
        raise ValueError("number must be between -99,999 and 99,999")
    if max(-numeric.as_tuple().exponent, 0) > 2:
        raise ValueError("number may contain at most two decimal places")
    return numeric / Decimal(100) if is_percent else numeric


def _parse_words(text: str) -> Decimal:
    tokens = [token for token in text.split() if token != "and"]
    if not tokens:
        raise ValueError("no number was provided")
    if "point" in tokens:
        point = tokens.index("point")
        integer_tokens, decimal_tokens = tokens[:point], tokens[point + 1:]
        if not decimal_tokens or len(decimal_tokens) > 2:
            raise ValueError("decimal values require one or two digits")
        try:
            decimal_text = "".join(_DIGITS[token] for token in decimal_tokens)
        except KeyError as exc:
            raise ValueError(f"invalid decimal digit: {exc.args[0]}") from exc
    else:
        integer_tokens, decimal_text = tokens, ""

    total = current = 0
    for token in integer_tokens or ["zero"]:
        if token in _ONES:
            current += _ONES[token]
        elif token in _TENS:
            current += _TENS[token]
        elif token == "hundred":
            current = max(current, 1) * _SCALES[token]
        elif token == "thousand":
            total += max(current, 1) * _SCALES[token]
            current = 0
        else:
            raise ValueError(f"unsupported number word: {token}")
    value = Decimal(total + current)
    if decimal_text:
        value += Decimal(decimal_text) / (Decimal(10) ** len(decimal_text))
    return value


def coerce_number(value: Decimal) -> int | float:
    """Return an int where exact, otherwise a float for JSON/runtime use."""
    return int(value) if value == value.to_integral_value() else float(value)
