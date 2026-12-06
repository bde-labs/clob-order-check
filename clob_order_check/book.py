from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from . import rules
from .decimals import parse, places, is_multiple
from .model import Finding
from .orders import Sink, table_row


def read_levels(sink: Sink, levels: List[Dict[str, Any]], side: str) -> Optional[List[Decimal]]:
    prices: List[Decimal] = []
    for level in levels:
        price, size = parse(level.get("price")), parse(level.get("size"))
        if price is None or size is None:
            sink.add("book-and-response", "error", "a %s level needs price and size as decimal strings" % side, rules.SRC_BOOK)
            return None
        prices.append(price)
    return prices


def check_side(sink: Sink, prices: List[Decimal], side: str, descending: bool, row: Optional[Tuple[Decimal, Tuple[int, int, int]]], declared: str) -> None:
    if len(set(prices)) != len(prices):
        sink.add("book-and-response", "error", "%s has a duplicate price level" % side, rules.SRC_BOOK)
    if row is not None and any(places(p) > row[1][0] or not is_multiple(p, row[0]) for p in prices):
        sink.add("book-and-response", "error", "%s has a price off the tick grid" % side, rules.SRC_GUIDE)
    if not prices:
        return
    best = max(prices) if descending else min(prices)
    if declared == "bids_desc_asks_asc":
        pairs = zip(prices, prices[1:])
        ordered = all(a > b if descending else a < b for a, b in pairs)
        if not ordered:
            sink.add("book-and-response", "error", "%s are not strictly %s" % (side, "descending" if descending else "ascending"), rules.SRC_BOOK)
    elif declared == "as_listed" and prices[0] != best:
        sink.add("book-and-response", "warning", "element 0 of %s is not the top of book" % side, rules.SRC_BOOK)


def check_book(doc: Dict[str, Any], file: str) -> List[Finding]:
    book = doc.get("book")
    if book is None:
        return []
    sink = Sink(file, rules.BOOK_ID)
    declared = book.get("declared_order")
    if declared not in rules.BOOK_ORDERS:
        sink.add("book-and-response", "error", "declared_order must be bids_desc_asks_asc or as_listed", rules.SRC_BOOK)
    bids = read_levels(sink, book.get("bids", []), "bids")
    asks = read_levels(sink, book.get("asks", []), "asks")
    if bids is None or asks is None:
        return sink.found
    row = table_row(doc)
    check_side(sink, bids, "bids", True, row, str(declared))
    check_side(sink, asks, "asks", False, row, str(declared))
    best_bid = max(bids) if bids else None
    best_ask = min(asks) if asks else None
    sink.add("book-and-response", "info", "best_bid %s, best_ask %s" % (best_bid if best_bid is not None else "none", best_ask if best_ask is not None else "none"), rules.SRC_BOOK)
    if best_bid is not None and best_ask is not None and best_bid >= best_ask:
        sink.add("book-and-response", "error", "the book is crossed: best_bid is at or above best_ask", rules.SRC_BOOK)
    return sink.found


def check_responses(doc: Dict[str, Any], file: str) -> List[Finding]:
    found: List[Finding] = []
    for index, resp in enumerate(doc.get("responses", []), 1):
        sink = Sink(file, "response-%d" % index)
        success = resp.get("success")
        status = resp.get("status")
        if not isinstance(success, bool):
            sink.add("book-and-response", "error", "success must be true or false", rules.SRC_RESPONSE)
        elif success:
            if resp.get("errorMsg"):
                sink.add("book-and-response", "error", "success is true but errorMsg is not empty", rules.SRC_ERRORS)
            if status not in rules.SUCCESS_STATUSES:
                sink.add("book-and-response", "error", "success is true but status is not live, matched or delayed", rules.SRC_RESPONSE)
        if status == "matched" and not resp.get("tradeIDs"):
            sink.add("book-and-response", "warning", "status is matched but tradeIDs is missing or empty", rules.SRC_RESPONSE)
        found += sink.found
    return found
