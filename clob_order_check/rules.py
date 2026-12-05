from decimal import Decimal
from typing import Dict, Tuple

MAX_BYTES = 1000000
MAX_ORDERS = 1000
MAX_LEVELS = 1000
MAX_TEXT = 24
USAGE = "error: expected [--json] FILE.json..."
CHECKS = ("precision", "amounts", "order-type", "book-and-response")
SEVERITIES = ("error", "warning", "info")
SIZE_DECIMALS = 2
UNITS = 6
EXTRA_DECIMALS = 4
MIN_GTD_SECONDS = 180
EARLY_EXPIRY_SECONDS = 60
EFFECTIVE_PRICE_DECIMALS = 7
KINDS = ("limit", "market")
SIDES = ("BUY", "SELL")
ORDER_TYPES = ("GTC", "GTD", "FOK", "FAK")
BOOK_ORDERS = ("bids_desc_asks_asc", "as_listed")
SUCCESS_STATUSES = ("live", "matched", "delayed")
FILE_LEVEL = "-"
BOOK_ID = "book"

# tick size -> (price decimals, size decimals, amount decimals), from the place-orders guide table.
TABLE: Dict[Decimal, Tuple[int, int, int]] = {
    Decimal("0.1"): (1, 2, 3),
    Decimal("0.01"): (2, 2, 4),
    Decimal("0.005"): (3, 2, 5),
    Decimal("0.0025"): (4, 2, 6),
    Decimal("0.001"): (3, 2, 5),
    Decimal("0.0001"): (4, 2, 6),
}

SRC_GUIDE = "place-orders guide"
SRC_OPENAPI_TYPES = "OpenAPI order types"
SRC_RESPONSE = "OpenAPI SendOrderResponse"
SRC_ERRORS = "error-codes page"
SRC_BOOK = "OpenAPI book sorting"
