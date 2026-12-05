import json
from typing import Any, Dict, List, NamedTuple

from . import rules


class InputError(Exception):
    pass


class Finding(NamedTuple):
    file: str
    order: str
    check: str
    severity: str
    message: str
    source: str


def counts(found: List[Finding]) -> Dict[str, int]:
    return {s: sum(1 for f in found if f.severity == s) for s in rules.SEVERITIES}


def render_text(found: List[Finding], files: int) -> str:
    lines = ["%s %s %s %s: %s [%s]" % (f.file, f.order, f.check, f.severity, f.message, f.source) for f in found]
    n = counts(found)
    lines.append("files: %d, findings: %d errors, %d warnings, %d infos" % (files, n["error"], n["warning"], n["info"]))
    return chr(10).join(lines) + chr(10)


def render_json(found: List[Finding], files: int) -> str:
    n = counts(found)
    doc: Dict[str, Any] = {
        "findings": [dict(f._asdict()) for f in found],
        "summary": {"errors": n["error"], "files": files, "infos": n["info"], "warnings": n["warning"]},
    }
    return json.dumps(doc, indent=2, sort_keys=True) + chr(10)
