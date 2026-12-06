import json
from decimal import Decimal
from typing import Any, Dict, List

from . import rules
from .model import InputError


def base_name(path: str) -> str:
    return path.replace(chr(92), "/").split("/")[-1]


def read_text(path: str) -> str:
    name = base_name(path)
    try:
        with open(path, "rb") as fh:
            blob = fh.read(rules.MAX_BYTES + 1)
    except OSError:
        raise InputError("%s: cannot read the file" % name)
    if len(blob) > rules.MAX_BYTES:
        raise InputError("%s: the file is too large (limit is %d bytes)" % (name, rules.MAX_BYTES))
    try:
        return blob.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("%s: the file is not UTF-8 text" % name)


def load_document(text: str, name: str) -> Dict[str, Any]:
    try:
        data = json.loads(text, parse_float=Decimal)
    except ValueError:
        raise InputError("%s: the file is not valid JSON" % name)
    if not isinstance(data, dict):
        raise InputError("%s: expected a JSON object" % name)
    for key, limit in (("orders", rules.MAX_ORDERS), ("responses", rules.MAX_ORDERS)):
        value = data.get(key, [])
        if not isinstance(value, list) or len(value) > limit or any(not isinstance(v, dict) for v in value):
            raise InputError("%s: %s must be a list of at most %d objects" % (name, key, limit))
    book = data.get("book")
    if book is not None:
        if not isinstance(book, dict):
            raise InputError("%s: book must be an object" % name)
        for side in ("bids", "asks"):
            levels: List[Any] = book.get(side, [])
            if not isinstance(levels, list) or len(levels) > rules.MAX_LEVELS or any(not isinstance(v, dict) for v in levels):
                raise InputError("%s: book.%s must be a list of at most %d objects" % (name, side, rules.MAX_LEVELS))
    return data
