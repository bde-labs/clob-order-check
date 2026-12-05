from decimal import Decimal, ROUND_CEILING, ROUND_DOWN, ROUND_HALF_UP
from typing import Any, Optional

from . import rules

DIGITS = "0123456789"


def parse(text: Any) -> Optional[Decimal]:
    if not isinstance(text, str) or text == "" or len(text) > rules.MAX_TEXT or text.count(".") > 1:
        return None
    if any(c not in DIGITS + "." for c in text) or not any(c in DIGITS for c in text):
        return None
    return Decimal(text)


def places(value: Decimal) -> int:
    exponent = value.normalize().as_tuple().exponent
    return max(0, -int(exponent))


def step(count: int) -> Decimal:
    return Decimal(1).scaleb(-count)


def floor_to(value: Decimal, count: int) -> Decimal:
    return value.quantize(step(count), rounding=ROUND_DOWN)


def ceil_to(value: Decimal, count: int) -> Decimal:
    return value.quantize(step(count), rounding=ROUND_CEILING)


def round_usd(value: Decimal, amount_decimals: int) -> Decimal:
    if places(value) > amount_decimals:
        return floor_to(ceil_to(value, amount_decimals + rules.EXTRA_DECIMALS), amount_decimals)
    return value


def units(value: Decimal) -> int:
    return int(value.scaleb(rules.UNITS).to_integral_value())


def is_multiple(value: Decimal, tick: Decimal) -> bool:
    return value % tick == 0


def effective_price(maker: int, taker: int) -> str:
    return str((Decimal(maker) / Decimal(taker)).quantize(step(rules.EFFECTIVE_PRICE_DECIMALS), rounding=ROUND_HALF_UP))
