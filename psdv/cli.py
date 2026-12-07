"""Command line: read one design from stdin, write one result to stdout.

Exit codes: 0 PASS_FOR_MODELED_RULES, 1 FAIL, 2 INCOMPLETE, 3 INVALID, 64 usage error.
"""

import sys

from .api import evaluate
from .report import EXIT_CODES, dumps, summary_markdown
from .strictjson import MAX_BYTES

USAGE = "usage: python3 -m psdv validate [--format json|markdown] < design.json\n"


def main(argv=None, stdin=None, stdout=None, stderr=None):
    argv = sys.argv[1:] if argv is None else argv
    stdin = sys.stdin.buffer if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    fmt = "json"
    if argv[:1] != ["validate"]:
        stderr.write(USAGE)
        return 64
    rest = argv[1:]
    if rest == ["--format", "json"]:
        fmt = "json"
    elif rest == ["--format", "markdown"]:
        fmt = "markdown"
    elif rest:
        stderr.write(USAGE)
        return 64
    data = stdin.read(MAX_BYTES + 1)  # never read beyond the limit
    report = evaluate(data)
    stdout.write(dumps(report) + "\n" if fmt == "json" else summary_markdown(report))
    return EXIT_CODES[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
