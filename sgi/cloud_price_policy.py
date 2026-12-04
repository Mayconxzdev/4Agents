"""Exact, fail-closed classification of public inference pricing.

This module qualifies advertised prices only, never an account or a dispatch.
The dispatch boundary must still enforce provider-specific cost controls.
"""
from decimal import Decimal, InvalidOperation
import re

_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", re.ASCII)


def explicit_zero(value: object) -> bool:
    """Do not round a positive cost to zero or accept booleans/null."""
    if type(value) not in (str, int, float, Decimal):
        return False
    token = str(value)
    if len(token) > 128 or not _NUMBER.fullmatch(token):
        return False
    try:
        price = Decimal(token)
    except (InvalidOperation, ValueError):
        return False
    return price.is_finite() and price.is_zero()


def advertised_chat_is_free(pricing: object) -> bool:
    """Require both token prices and explicit zero in every reported fee."""
    return (
        isinstance(pricing, dict)
        and {"prompt", "completion"}.issubset(pricing)
        and all(explicit_zero(value) for value in pricing.values())
    )
