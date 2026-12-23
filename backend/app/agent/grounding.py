"""Check that amounts in the model's answer really came from a tool."""

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

# Dates and document numbers are not amounts.
_NOT_AMOUNTS = re.compile(r"\d{4}-\d{2}-\d{2}|\b[A-Z]+-\d+\b")
# 1,234.56 or 1234.56 or 12345
_NUMBERS = re.compile(
    r"(?<![\w.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\w)|(?<![\w.,])\d+(?:\.\d+)?(?!\w)"
)


def _numbers_in(value: Any) -> set[Decimal]:
    if isinstance(value, dict):
        return set().union(*(_numbers_in(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(_numbers_in(item) for item in value))
    if isinstance(value, int):
        return {Decimal(value)}
    if isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?", value):
        return {abs(Decimal(value))}
    return set()


def find_unverified_amounts(answer: str, tool_results: list[Any]) -> list[str]:
    """Return amounts in the answer that no tool returned.

    Only numbers with decimals or from 1,000 upwards are checked. Smaller whole numbers
    are often counts or list positions. This catches invented or miscalculated amounts,
    but not a correct amount attached to the wrong customer.
    """
    known = _numbers_in(tool_results)
    # A tool amount may be repeated without its cents.
    known |= {number.quantize(Decimal(1), ROUND_HALF_UP) for number in known}
    unverified = []
    for text in _NUMBERS.findall(_NOT_AMOUNTS.sub(" ", answer)):
        number = Decimal(text.replace(",", ""))
        is_year = "," not in text and "." not in text and 1900 <= number <= 2100
        if ("." in text or number >= 1000) and not is_year and number not in known:
            unverified.append(text)
    return list(dict.fromkeys(unverified))
