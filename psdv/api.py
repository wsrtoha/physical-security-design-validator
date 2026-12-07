"""Single entry point: bytes in, result document out. Stateless; reads and writes nothing."""

from .report import build_report, invalid_report
from .schema import SchemaError, validate
from .strictjson import ParseError, parse


def evaluate(data):
    """Evaluate one design given as bytes. Returns the result document (a dict)."""
    try:
        doc = parse(data)
    except ParseError as exc:
        return invalid_report(exc.code, "$")
    try:
        validate(doc)
    except SchemaError as exc:
        return invalid_report(exc.code, exc.path)
    return build_report(doc)
