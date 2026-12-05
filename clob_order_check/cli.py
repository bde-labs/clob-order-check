import sys
from typing import List, Optional, Tuple

from . import rules
from .book import check_book, check_responses
from .loader import base_name, load_document, read_text
from .model import Finding, InputError, counts, render_json, render_text
from .orders import check_orders


def parse_args(argv: List[str]) -> Optional[Tuple[List[str], bool]]:
    as_json = False
    paths: List[str] = []
    for arg in argv:
        if arg == "--json" and not as_json:
            as_json = True
        elif arg == "" or arg.startswith("-"):
            return None
        else:
            paths.append(arg)
    return (paths, as_json) if paths else None


def main(argv: List[str]) -> int:
    parsed = parse_args(argv)
    if parsed is None:
        sys.stderr.write(rules.USAGE + chr(10))
        return 2
    paths, as_json = parsed
    try:
        loaded = [(base_name(p), load_document(read_text(p), base_name(p))) for p in paths]
    except InputError as exc:
        sys.stderr.write("error: %s%s" % (exc, chr(10)))
        return 2
    found: List[Finding] = []
    for name, doc in loaded:
        found += check_orders(doc, name) + check_book(doc, name) + check_responses(doc, name)
    sys.stdout.write(render_json(found, len(paths)) if as_json else render_text(found, len(paths)))
    return 1 if counts(found)["error"] else 0


def main_cli() -> int:
    return main(sys.argv[1:])
