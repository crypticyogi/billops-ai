"""Check that amounts and policy sources in the model's answer really came from a tool."""

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

# Dates and document numbers are not amounts.
_NOT_AMOUNTS = re.compile(r"\d{4}-\d{2}-\d{2}|\b[A-Z]+-\d+\b")
# 1,234.56 or 1234.56 or 12345
_NUMBERS = re.compile(
    r"(?<![\w.,])\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\w)|(?<![\w.,])\d+(?:\.\d+)?(?!\w)"
)

_UNIT_BEFORE = re.compile(r"(?:[€$£]|\b(?:EUR|USD|GBP|CHF))\s*$")
_UNIT_AFTER = re.compile(r"\s*(?:[€$£%]|(?:EUR|USD|GBP|CHF|euros?|percent)\b)")


def _numbers_in(value: Any) -> set[Decimal]:
    if isinstance(value, dict):
        return set().union(*(_numbers_in(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(_numbers_in(item) for item in value))
    if isinstance(value, int):
        return {Decimal(value)}
    if isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?", value):
        return {abs(Decimal(value))}
    if isinstance(value, str):  # policy text such as "approves up to 5,000 EUR"
        text = _NOT_AMOUNTS.sub(" ", value)
        return {Decimal(match.group().replace(",", "")) for match in _NUMBERS.finditer(text)}
    return set()


def find_unverified_amounts(answer: str, tool_results: list[Any]) -> list[str]:
    """Return amounts in the answer that no tool returned.

    Checked are numbers with decimals, numbers from 1,000 upwards, and numbers next to a
    currency or percent sign. Other small numbers are often counts. This catches invented
    or miscalculated amounts, but not a correct amount attached to the wrong customer.
    """
    known = _numbers_in(tool_results)
    # A tool amount may be repeated without its cents.
    known |= {number.quantize(Decimal(1), ROUND_HALF_UP) for number in known}
    unverified = []
    cleaned = _NOT_AMOUNTS.sub(" ", answer)
    for match in _NUMBERS.finditer(cleaned):
        text = match.group()
        number = Decimal(text.replace(",", ""))
        before, after = cleaned[: match.start()], cleaned[match.end() :]
        has_unit = bool(_UNIT_BEFORE.search(before) or _UNIT_AFTER.match(after))
        is_year = text.isdigit() and 1900 <= number <= 2100 and not has_unit
        if ("." in text or number >= 1000 or has_unit) and not is_year and number not in known:
            unverified.append(text)
    return list(dict.fromkeys(unverified))


def find_unverified_sources(answer: str, sources: list[str]) -> list[str]:
    """Return cited policies that the search did not return. "POL-02" alone is accepted."""
    policies = {source.split()[0] for source in sources}
    unverified = []
    for policy, section in re.findall(r"(POL-\d+)(?:\s*§\s*(\d+))?", answer):
        source = f"{policy} §{section}" if section else policy
        if source not in sources and not (policy in policies and not section):
            unverified.append(source)
    return list(dict.fromkeys(unverified))
