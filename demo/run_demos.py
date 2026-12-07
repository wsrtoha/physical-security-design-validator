#!/usr/bin/env python3
"""Deterministic demonstrations on the fictional scenarios.

Each check states its expected outcome and records what the validator actually returned. A check is
PASS when the outcome matches, LIMITATION when it shows a documented limit of the model (the expected
outcome is the limited behavior), FINDING when the validator disagrees with a check, and FAIL when a
check cannot run. The runner writes only results.json and summary.md, creating each file exclusively,
into an empty directory chosen by the caller (argument or RESULTS_DIR). It refuses a non-empty
directory and a symbolic link, and on failure removes only the files it created itself.

Usage: python3 demo/run_demos.py [OUTPUT_DIR]      (default: a new directory named demo-results)
"""
import io
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import variants  # noqa: E402
from psdv import __version__, cli  # noqa: E402
from psdv.api import evaluate  # noqa: E402
from psdv.rules import camera_bytes, storage_capacity  # noqa: E402


def failing(rep):
    return sorted(r["id"] for r in rep.get("rules", []) if r["status"] == "FAIL")


def rule(rep, rid):
    return next(r for r in rep["rules"] if r["id"] == rid)


def exit_code(doc_bytes):
    return cli.main(["validate"], stdin=io.BytesIO(doc_bytes), stdout=io.StringIO(), stderr=io.StringIO())


def checks():
    """Yield (id, kind, title, expected, observed). kind is PASS or LIMITATION."""
    n = 0
    for name in ("office", "campus", "warehouse"):
        n += 1
        data = variants.dump(variants.load(name))
        rep = evaluate(data)
        yield ("D-%02d" % n, "PASS", "Clean %s scenario passes every modeled rule" % name,
               {"status": "PASS_FOR_MODELED_RULES", "failing": [], "exit": 0},
               {"status": rep["status"], "failing": failing(rep), "exit": exit_code(data)})
    for name in sorted(variants.SEMANTIC):
        n += 1
        doc, exp = variants.semantic(name)
        data = variants.dump(doc)
        rep = evaluate(data)
        yield ("D-%02d" % n, "PASS", "Seeded fault %s is reported by %s" % (name, ", ".join(sorted(exp))),
               {"status": "FAIL", "failing": sorted(exp), "exit": 1},
               {"status": rep["status"], "failing": failing(rep), "exit": exit_code(data)})
    raw = json.dumps(variants.load("office"))
    invalid = (
        ("trailing comma", raw[:-1] + ",}", "JSON_SYNTAX"),
        ("duplicate key", raw.replace('"id": "CAM001"', '"id": "CAM001", "id": "CAM002"', 1), "DUPLICATE_KEY"),
        ("fraction in an integer field", raw.replace('"bitrate_kbps": 4000', '"bitrate_kbps": 4000.5', 1),
         "NUMBER_FORMAT"),
        ("dangling recorder reference", raw.replace('"recorder": "REC001"', '"recorder": "REC009"', 1),
         "DANGLING_REFERENCE"),
        ("camera on a door license", raw.replace('"license_pool": "LIC01"', '"license_pool": "LIC02"', 1),
         "WRONG_TYPE_REFERENCE"),
        ("no door anywhere", json.dumps(dict(variants.load("office"), doors=[])), "CARDINALITY_EMPTY_GLOBAL"),
    )
    for title, text, code in invalid:
        n += 1
        rep = evaluate(text.encode())
        yield ("D-%02d" % n, "PASS", "Invalid input (%s) stops with a constant code and no calculation" % title,
               {"status": "INVALID", "code": code, "exit": 3, "keys": ["error", "input_schema_version", "status",
                                                                      "tool", "tool_version"]},
               {"status": rep["status"], "code": rep.get("error", {}).get("code"), "exit": exit_code(text.encode()),
                "keys": sorted(rep)})
    # documented limits
    lim = []
    lim.append(("Flows to a standby recorder are not required: a standby in its own zone, with no declared flow "
                "from the camera zone, still passes R06", _standby_other_zone_flow_not_required()))
    d = variants.load("office")
    d["flows"].append({"site": "S01", "source_zone": "ZONE01", "destination_zone": "ZONE04", "decision": "ALLOW"})
    rep = evaluate(variants.dump(d))
    lim.append(("Extra ALLOW flows are not judged: a camera zone allowed to reach the management zone passes "
                "and is only listed as unused", {"status": rep["status"], "unused": rep["unused"]}))
    d = variants.load("campus")
    recs = {r["id"]: r for r in d["recorders"]}
    d["recorders"].append(dict(recs["REC001"], id="REC004"))
    recs["REC002"]["usable_MB"] = 20000000
    for c in d["cameras"][:16]:
        c["recorder"] = "REC004" if int(c["id"][3:]) > 8 else "REC001"
    rep = evaluate(variants.dump(d))
    both = sum(camera_bytes(c) for c in d["cameras"] if c["recorder"] in ("REC001", "REC002", "REC004"))
    lim.append(("A shared standby is checked for one primary loss at a time: two primaries whose combined load "
                "exceeds the standby's storage still pass R16",
                {"status": rule(rep, "R16")["status"], "combined_exceeds": both > storage_capacity(recs["REC002"])}))
    d = variants.load("office")
    rec = d["recorders"][0]
    rec["usable_MB"], rec["storage_reserve_bp"] = 7257600, 0
    rep = evaluate(variants.dump(d))
    lim.append(("Storage covers stream bytes only: a recorder filled exactly to capacity passes, with no allowance "
                "for file-system, index or variable-bitrate overhead", {"status": rule(rep, "R07")["status"]}))
    rep = evaluate(variants.dump(variants.load("office")))
    lim.append(("The result is a consistency check of declared values, not an approval: a clean design returns "
                "PASS_FOR_MODELED_RULES and every checklist item still requires human review",
                {"status": rep["status"], "states": sorted({i["state"] for i in rep["checklist"]})}))
    expected = (
        {"status": "PASS_FOR_MODELED_RULES"},
        {"status": "PASS_FOR_MODELED_RULES", "unused": ["ZONE01>ZONE04"]},
        {"status": "PASS", "combined_exceeds": True},
        {"status": "PASS"},
        {"status": "PASS_FOR_MODELED_RULES", "states": ["NOT_APPLICABLE", "REVIEW_REQUIRED"]},
    )
    for i, ((title, observed), exp) in enumerate(zip(lim, expected), 1):
        yield ("L-%d" % i, "LIMITATION", title, exp, observed)


def _standby_other_zone_flow_not_required():
    d = variants.load("campus")
    d["zones"].append({"id": "ZONE09", "site": "S01", "role": "RECORDER"})
    for r in d["recorders"]:
        if r["id"] == "REC002":
            r["zone"] = "ZONE09"
    for c in d["cameras"]:
        if c["recorder"] == "REC002":
            c["recorder"] = "REC001"
    d["recorders"][0]["max_channels"] = 24
    d["recorders"][0]["usable_MB"] = 30000000
    rep = evaluate(variants.dump(d))
    return {"status": rep["status"]}


def run():
    out = []
    for cid, kind, title, expected, observed in checks():
        if observed == expected:
            result = kind
        else:
            result = "FINDING"
        out.append({"id": cid, "title": title, "result": result, "expected": expected, "observed": observed})
    counts = {k: sum(1 for c in out if c["result"] == k) for k in ("PASS", "LIMITATION", "FINDING", "FAIL")}
    return {"tool_version": __version__, "checks": out, "counts": counts}


def summary(results):
    c = results["counts"]
    lines = ["# Demonstration results", "",
             "%d checks: %d PASS, %d LIMITATION, %d FINDING, %d FAIL." % (len(results["checks"]), c["PASS"],
                                                                          c["LIMITATION"], c["FINDING"], c["FAIL"]),
             "", "| Check | Result | Title |", "|---|---|---|"]
    for x in results["checks"]:
        lines.append("| %s | %s | %s |" % (x["id"], x["result"], x["title"]))
    return "\n".join(lines) + "\n"


def prepare_output(path):
    """Return None when path is a usable empty directory, else a constant reason."""
    p = Path(path)
    if p.is_symlink():
        return "OUTPUT_IS_SYMLINK"
    if not p.exists():
        p.mkdir(parents=False)
        return None
    if not p.is_dir():
        return "OUTPUT_NOT_DIRECTORY"
    if any(p.iterdir()):
        return "OUTPUT_NOT_EMPTY"
    return None


def write_exclusive(directory, name, text):
    """Create one file; never overwrite and never follow a symbolic link at the target name."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(Path(directory) / name, flags, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main(argv):
    target = Path(argv[1] if len(argv) > 1 else os.environ.get("RESULTS_DIR", "demo-results"))
    reason = prepare_output(target)
    if reason:
        print("refusing output directory: %s" % reason)
        return 64
    results = run()
    created = []
    try:
        for name, text in (("results.json", json.dumps(results, indent=1, sort_keys=True) + "\n"),
                           ("summary.md", summary(results))):
            write_exclusive(target, name, text)
            created.append(target / name)
    except OSError:
        for p in created:
            p.unlink()
        raise
    c = results["counts"]
    print("%d checks: %d PASS, %d LIMITATION, %d FINDING, %d FAIL" % (len(results["checks"]), c["PASS"],
                                                                    c["LIMITATION"], c["FINDING"], c["FAIL"]))
    return 1 if c["FINDING"] or c["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
