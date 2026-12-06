from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from . import rules
from .decimals import div_floor, effective_price, floor_to, fmt, is_multiple, mul, parse, places, round_usd, units
from .model import Finding


class Sink:
    def __init__(self, file: str, order: str) -> None:
        self.file = file
        self.order = order
        self.found: List[Finding] = []

    def add(self, check: str, severity: str, message: str, source: str) -> None:
        self.found.append(Finding(self.file, self.order, check, severity, message, source))


def order_name(order: Dict[str, Any], index: int) -> str:
    name = order.get("id")
    if isinstance(name, str) and name != "" and " " not in name:
        return name
    return "order-%d" % index


def table_row(doc: Dict[str, Any]) -> Optional[Tuple[Decimal, Tuple[int, int, int]]]:
    tick = parse(doc.get("tick_size"))
    if tick is None or tick not in rules.TABLE:
        return None
    return tick, rules.TABLE[tick]


def decimal_field(sink: Sink, order: Dict[str, Any], key: str) -> Optional[Decimal]:
    value = order.get(key)
    if isinstance(value, (int, float, Decimal)):
        sink.add("precision", "error", "%s must be a decimal string, not a JSON number" % key, rules.SRC_GUIDE)
        return None
    found = parse(value)
    if found is None:
        sink.add("precision", "error", "%s must be a decimal string" % key, rules.SRC_GUIDE)
    return found


def price_key(order: Dict[str, Any]) -> str:
    if order.get("kind") == "market":
        return "max_price" if order.get("side") == "BUY" else "min_price"
    return "price"


def precision(sink: Sink, order: Dict[str, Any], tick: Decimal, row: Tuple[int, int, int], minimum: Optional[Decimal]) -> Optional[Dict[str, Decimal]]:
    values: Dict[str, Decimal] = {}
    ok = True
    price_name = price_key(order)
    size_name = "amount" if order.get("kind") == "market" and order.get("side") == "BUY" else "size"
    price = decimal_field(sink, order, price_name)
    size = decimal_field(sink, order, size_name)
    if price is None or size is None:
        return None
    if price <= 0 or price >= 1:
        sink.add("precision", "error", "Price (%s) is outside 0 to 1, exclusive" % order[price_name], rules.SRC_GUIDE)
        ok = False
    elif places(price) > row[0] or not is_multiple(price, tick):
        sink.add("precision", "error", "Price (%s) breaks minimum tick size rule: %s" % (order[price_name], tick), rules.SRC_GUIDE)
        ok = False
    if size_name == "amount":
        if size <= 0 or places(size) > rules.UNITS:
            sink.add("precision", "error", "amount (%s) must be above 0 with at most %d decimals" % (order["amount"], rules.UNITS), rules.SRC_GUIDE)
            ok = False
        elif price > 0 and minimum is not None:
            shares = div_floor(size, price, row[2])
            if shares < minimum:
                sink.add("precision", "error", "Size (%s) lower than the minimum: %s" % (fmt(shares), minimum), rules.SRC_GUIDE)
                ok = False
    else:
        if places(size) > row[1]:
            sink.add("precision", "error", "Size (%s) has more than %d decimals" % (order["size"], row[1]), rules.SRC_GUIDE)
            ok = False
        if minimum is not None and floor_to(size, row[1]) < minimum:
            sink.add("precision", "error", "Size (%s) lower than the minimum: %s" % (order["size"], minimum), rules.SRC_GUIDE)
            ok = False
    values[price_name], values[size_name] = price, size
    return values if ok else None


def expected_pair(order: Dict[str, Any], values: Dict[str, Decimal], row: Tuple[int, int, int]) -> Tuple[int, int]:
    buy = order["side"] == "BUY"
    if order["kind"] == "market" and buy:
        amount = values["amount"]
        return units(amount), units(div_floor(amount, values["max_price"], row[2]))
    price = values["price"] if order["kind"] == "limit" else values["min_price"]
    shares = floor_to(values["size"], row[1])
    usd = round_usd(mul(price, shares), row[2])
    return (units(usd), units(shares)) if buy else (units(shares), units(usd))


def claimed_int(order: Dict[str, Any], key: str) -> Optional[int]:
    value = order.get(key)
    if isinstance(value, str) and value != "" and len(value) <= rules.MAX_TEXT and all(c in "0123456789" for c in value):
        return int(value)
    return None


def amounts(sink: Sink, order: Dict[str, Any], values: Dict[str, Decimal], row: Tuple[int, int, int]) -> None:
    maker, taker = claimed_int(order, "maker_amount"), claimed_int(order, "taker_amount")
    want = expected_pair(order, values, row)
    if maker is None or taker is None:
        sink.add("amounts", "error", "maker_amount and taker_amount must be integer strings; expected %d / %d" % want, rules.SRC_GUIDE)
    elif (maker, taker) != want:
        sink.add("amounts", "error", "claimed makerAmount / takerAmount %d / %d, expected %d / %d" % (maker, taker, want[0], want[1]), rules.SRC_GUIDE)
    if order["kind"] == "market" and order["side"] == "BUY" and want[1] > 0:
        sink.add("amounts", "info", "effective price makerAmount / takerAmount is %s against max_price %s" % (effective_price(want[0], want[1]), order["max_price"]), rules.SRC_GUIDE)


def order_type(sink: Sink, order: Dict[str, Any], now: Any) -> None:
    kind, side, otype = order.get("kind"), order.get("side"), order.get("order_type")
    if kind not in rules.KINDS:
        sink.add("order-type", "error", "kind must be limit or market", rules.SRC_GUIDE)
    if side not in rules.SIDES:
        sink.add("order-type", "error", "side must be BUY or SELL", rules.SRC_GUIDE)
    if otype not in rules.ORDER_TYPES:
        sink.add("order-type", "error", "order_type must be one of GTC, GTD, FOK, FAK", rules.SRC_OPENAPI_TYPES)
        return
    post_only = order.get("post_only", False)
    if not isinstance(post_only, bool):
        sink.add("order-type", "error", "post_only must be true or false", rules.SRC_OPENAPI_TYPES)
    elif post_only and otype in ("FOK", "FAK"):
        sink.add("order-type", "error", "post_only is only supported for GTC and GTD", rules.SRC_OPENAPI_TYPES)
    if kind == "market" and otype in ("GTC", "GTD"):
        sink.add("order-type", "error", "a market order must be FOK or FAK", rules.SRC_GUIDE)
    if otype == "GTD":
        expiration = order.get("expiration")
        if not isinstance(expiration, int) or isinstance(expiration, bool) or not isinstance(now, int) or isinstance(now, bool):
            sink.add("order-type", "error", "a GTD order needs an integer expiration and the file needs an integer now", rules.SRC_GUIDE)
        elif expiration - now < rules.MIN_GTD_SECONDS:
            sink.add("order-type", "error", "expiration is %d seconds after now, at least %d are needed" % (expiration - now, rules.MIN_GTD_SECONDS), rules.SRC_GUIDE)
        else:
            sink.add("order-type", "info", "effective expiry is expiration - %d, that is %d" % (rules.EARLY_EXPIRY_SECONDS, expiration - rules.EARLY_EXPIRY_SECONDS), rules.SRC_GUIDE)


def check_orders(doc: Dict[str, Any], file: str) -> List[Finding]:
    found: List[Finding] = []
    head = Sink(file, rules.FILE_LEVEL)
    row = table_row(doc)
    if row is None:
        head.add("precision", "error", "tick_size is not one of the six values in the guide table", rules.SRC_GUIDE)
    minimum = parse(doc.get("min_order_size"))
    if minimum is None:
        head.add("precision", "error", "min_order_size must be a decimal string", rules.SRC_GUIDE)
    found += head.found
    for index, order in enumerate(doc.get("orders", []), 1):
        sink = Sink(file, order_name(order, index))
        values = None
        if row is not None and order.get("kind") in rules.KINDS and order.get("side") in rules.SIDES:
            values = precision(sink, order, row[0], row[1], minimum)
        if values is not None and row is not None:
            amounts(sink, order, values, row[1])
        order_type(sink, order, doc.get("now"))
        found += sink.found
    return found
