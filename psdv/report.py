"""Assemble the bounded, deterministic result document and the commissioning review checklist."""

import json

from . import __version__
from .rules import FAIL, NOT_APPLICABLE, NOT_EVALUATED, PASS, TITLES, UNITS, RuleResult, evaluate_rules
from .schema import SCHEMA_VERSION

TOOL = "physical-security-design-validator"

PASS_FOR_MODELED_RULES = "PASS_FOR_MODELED_RULES"
GLOBAL_FAIL = "FAIL"
INCOMPLETE = "INCOMPLETE"
INVALID = "INVALID"
EXIT_CODES = {PASS_FOR_MODELED_RULES: 0, GLOBAL_FAIL: 1, INCOMPLETE: 2, INVALID: 3}

# Normative output bounds (specification section 4)
MAX_RULES = 18
MAX_REFS = 640
MAX_REF_BYTES = 16          # one encoded reference including its delimiter
MAX_RULE_META = 4096        # per-rule metadata and operands
MAX_CHECK_ITEMS = 18
MAX_CHECK_ITEM_BYTES = 512
MAX_ENVELOPE = 4096
MAX_TOTAL = MAX_RULES * (MAX_REFS * MAX_REF_BYTES + MAX_RULE_META) + MAX_CHECK_ITEMS * MAX_CHECK_ITEM_BYTES \
    + MAX_REFS * MAX_REF_BYTES + MAX_ENVELOPE   # 281600 bytes

# Checklist: stable ids, generic evidence types, mapped rules. Calculation never completes an item.
CHECKLIST = (
    ("CL01", "Confirm that every device and declaration is assigned within its own site",
     "DESIGN_REVIEW", ("R01", "R02", "R03")),
    ("CL02", "Review zone roles for cameras, recorders, controllers and management",
     "DESIGN_REVIEW", ("R04", "R05")),
    ("CL03", "Review the declared zone-to-zone flow policy", "POLICY_REVIEW", ("R06", "R17")),
    ("CL04", "Verify retention storage against usable capacity after reserve",
     "CAPACITY_VERIFICATION", ("R07",)),
    ("CL05", "Verify recorder ingest and channel allocation", "CAPACITY_VERIFICATION", ("R08", "R09")),
    ("CL06", "Verify door controller channel allocation", "CAPACITY_VERIFICATION", ("R10",)),
    ("CL07", "Review camera and door license entitlements", "LICENSE_REVIEW", ("R11", "R12")),
    ("CL08", "Review the modeled power budget and backup runtime", "POWER_REVIEW", ("R13", "R14")),
    ("CL09", "Review standby recorder declarations and single-primary loss capacity",
     "RESILIENCE_REVIEW", ("R15", "R16")),
)

REVIEW_REQUIRED = "REVIEW_REQUIRED"
BLOCKED_BY_FINDING = "BLOCKED_BY_FINDING"
ITEM_NOT_APPLICABLE = "NOT_APPLICABLE"


def dumps(obj):
    """Compact, deterministic JSON (sorted keys, ASCII only)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def invalid_report(code, path):
    return {"tool": TOOL, "tool_version": __version__, "input_schema_version": SCHEMA_VERSION,
            "status": INVALID, "error": {"code": code, "path": path}}


def incomplete_report(reason):
    return {"tool": TOOL, "tool_version": __version__, "input_schema_version": SCHEMA_VERSION,
            "status": INCOMPLETE, "incomplete": {"reason": reason}}


def build_report(doc):
    """Return the result document for a structurally valid design."""
    results, unused = evaluate_rules(doc)
    entities = sum(len(doc[k]) for k in ("sites", "cameras", "doors", "recorders", "controllers",
                                         "power_groups", "zones", "license_pools")) + len(doc["flows"])
    for rid in ("R01", "R02", "R03"):
        results[rid] = RuleResult(rid, PASS, evaluated=entities)
    rule_status = {rid: results[rid].status for rid in results}
    checklist = []
    for cid, title, evidence, rules in CHECKLIST:
        states = [rule_status[r] for r in rules]
        if FAIL in states or NOT_EVALUATED in states:
            state = BLOCKED_BY_FINDING
        elif all(s == NOT_APPLICABLE for s in states):
            state = ITEM_NOT_APPLICABLE
        else:
            state = REVIEW_REQUIRED
        checklist.append({"id": cid, "title": title, "evidence": evidence, "rules": list(rules), "state": state})
    # R18: every failing or unevaluated rule maps to a blocked checklist item, and nothing is marked complete
    blocked_rules = {r for item in checklist if item["state"] == BLOCKED_BY_FINDING for r in item["rules"]}
    untraced = sorted(r for r, s in rule_status.items() if s in (FAIL, NOT_EVALUATED) and r not in blocked_rules)
    results["R18"] = RuleResult("R18", FAIL if untraced else PASS, untraced, len(CHECKLIST), len(untraced))

    rules_out = []
    for rid in sorted(results):
        r = results[rid]
        entry = {"id": rid, "title": TITLES[rid], "status": r.status, "affected": list(r.affected),
                 "counts": {"evaluated": r.evaluated, "failed": r.failed,
                            "not_applicable": r.not_applicable, "not_evaluated": r.not_evaluated}}
        if rid in UNITS:
            entry["unit"] = UNITS[rid]
        if r.operands:
            entry["operands"] = list(r.operands)
        rules_out.append(entry)
    statuses = [r["status"] for r in rules_out]
    if FAIL in statuses:
        status = GLOBAL_FAIL
    elif NOT_EVALUATED in statuses:
        status = INCOMPLETE
    else:
        status = PASS_FOR_MODELED_RULES
    report = {"tool": TOOL, "tool_version": __version__, "input_schema_version": SCHEMA_VERSION,
              "status": status, "rules": rules_out, "checklist": checklist, "unused": list(unused),
              "scope": "Consistency of declared values against modeled rules only. Not a design approval."}
    reason = _check_bounds(report)
    if reason:
        return incomplete_report(reason)
    return report


def _check_bounds(report):
    """Return None when every normative bound holds, else a constant reason code."""
    if len(report["rules"]) > MAX_RULES:
        return "RULE_COUNT_BOUND"
    for r in report["rules"]:
        if len(r["affected"]) > MAX_REFS:
            return "RULE_REFERENCE_BOUND"
        if any(len(x) + 1 > MAX_REF_BYTES for x in r["affected"]):
            return "REFERENCE_SIZE_BOUND"
        meta = {k: v for k, v in r.items() if k != "affected"}
        if len(dumps(meta)) > MAX_RULE_META:
            return "RULE_METADATA_BOUND"
    if len(report["checklist"]) > MAX_CHECK_ITEMS:
        return "CHECKLIST_COUNT_BOUND"
    if any(len(dumps(i)) > MAX_CHECK_ITEM_BYTES for i in report["checklist"]):
        return "CHECKLIST_ITEM_BOUND"
    if len(report["unused"]) > MAX_REFS or any(len(x) + 1 > MAX_REF_BYTES for x in report["unused"]):
        return "UNUSED_BOUND"
    env = {k: v for k, v in report.items() if k not in ("rules", "checklist", "unused")}
    if len(dumps(env)) > MAX_ENVELOPE:
        return "ENVELOPE_BOUND"
    if len(dumps(report)) > MAX_TOTAL:
        return "TOTAL_SIZE_BOUND"
    return None


def summary_markdown(report):
    """Human-readable summary of a result document. Deterministic; contains no input text."""
    lines = ["# Design check summary", "", "Status: **%s**" % report["status"], ""]
    if report["status"] == INVALID:
        lines += ["Structural error: `%s` at `%s`. No calculation was run." % (report["error"]["code"],
                                                                                  report["error"]["path"]), ""]
        return "\n".join(lines)
    if report["status"] == INCOMPLETE and "rules" not in report:
        lines += ["Output bound reached: `%s`. No result is claimed." % report["incomplete"]["reason"], ""]
        return "\n".join(lines)
    lines += ["| Rule | Title | Status | Affected |", "|---|---|---|---|"]
    for r in report["rules"]:
        aff = ", ".join(r["affected"][:8]) + (" (+%d more)" % (len(r["affected"]) - 8) if len(r["affected"]) > 8 else "")
        lines.append("| %s | %s | %s | %s |" % (r["id"], r["title"], r["status"], aff or "-"))
    lines += ["", "| Checklist item | Evidence type | State |", "|---|---|---|"]
    for i in report["checklist"]:
        lines.append("| %s %s | %s | %s |" % (i["id"], i["title"], i["evidence"], i["state"]))
    lines += ["", "Unused declarations: %s" % (", ".join(report["unused"]) or "none"), "",
              report["scope"], ""]
    return "\n".join(lines)
