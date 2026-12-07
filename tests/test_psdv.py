"""Acceptance tests A01-A24 for the design validator. Synthetic fixtures only.

Each negative test checks both the expected status and the absence of unsafe effects where that
applies (no input echo, no file writes, no socket or subprocess attempts).
"""
import builtins
import copy
import io
import json
import math
import os
import random
import sys
import tempfile
import threading
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import variants  # noqa: E402
from guard import GuardViolation, NoNetworkNoSubprocess  # noqa: E402
from psdv import cli, report, rules, schema, strictjson  # noqa: E402
from psdv.api import evaluate  # noqa: E402

ORACLE = json.loads((ROOT / "tests" / "oracle_expected.json").read_text())
SENTINEL = "ZZSENTINELZZ"


def run(doc):
    return evaluate(variants.dump(doc) if not isinstance(doc, bytes) else doc)


def failing(rep):
    return {r["id"] for r in rep.get("rules", []) if r["status"] == "FAIL"}


def rule(rep, rid):
    return next(r for r in rep["rules"] if r["id"] == rid)


def invalid_code(rep):
    assert rep["status"] == "INVALID", rep["status"]
    return rep["error"]["code"]


class A01Baseline(unittest.TestCase):
    """Valid multi-site baselines pass, with exact calculated values from the literal oracle."""

    def test_clean_scenarios_pass(self):
        for name in ("office", "campus", "warehouse"):
            rep = run(variants.load(name))
            self.assertEqual(rep["status"], "PASS_FOR_MODELED_RULES", name)
            self.assertEqual(failing(rep), set(), name)
            self.assertEqual([r["id"] for r in rep["rules"]], ["R%02d" % i for i in range(1, 19)])

    def test_literal_oracle(self):
        for name in ("office", "campus", "warehouse"):
            doc, exp = variants.load(name), ORACLE[name]
            cams = {c["id"]: c for c in doc["cameras"]}
            recs = {r["id"]: r for r in doc["recorders"]}
            for cid, v in exp["camera_bytes"].items():
                self.assertEqual(rules.camera_bytes(cams[cid]), v)
            for rid, v in exp["recorder_demand_bytes"].items():
                self.assertEqual(sum(rules.camera_bytes(c) for c in doc["cameras"] if c["recorder"] == rid), v)
            for rid, v in exp["recorder_capacity_bytes"].items():
                self.assertEqual(rules.storage_capacity(recs[rid]), v)
            for rid, v in exp["recorder_ingest_kbps"].items():
                self.assertEqual(sum(c["bitrate_kbps"] for c in doc["cameras"] if c["recorder"] == rid), v)
            groups = {g["id"]: g for g in doc["power_groups"]}
            for gid, v in exp["power_demand_mW"].items():
                self.assertEqual(sum(i["load_mW"] for i in doc["cameras"] + doc["controllers"]
                                     if i["power_group"] == gid), v)
            for gid, v in exp["power_budget_mW"].items():
                self.assertEqual(rules.power_budget(groups[gid]), v)
            for gid, v in exp["runtime_min"].items():
                self.assertEqual(rules.runtime_minutes(groups[gid], exp["power_demand_mW"][gid]), v)

    def test_fraction_cross_check(self):
        """Recompute every camera and recorder figure with exact fractions, independent of the rule code."""
        for name in ("office", "campus", "warehouse"):
            doc = variants.load(name)
            for c in doc["cameras"]:
                exact = Fraction(c["bitrate_kbps"] * 1000 * 86400 * c["retention_days"]) * Fraction(c["duty_bp"], 10000) / 8
                self.assertEqual(rules.camera_bytes(c), math.ceil(exact))
            for r in doc["recorders"]:
                exact = Fraction(r["usable_MB"] * 10 ** 6) * Fraction(10000 - r["storage_reserve_bp"], 10000)
                self.assertEqual(rules.storage_capacity(r), math.floor(exact))
            for g in doc["power_groups"]:
                load = sum(i["load_mW"] for i in doc["cameras"] + doc["controllers"] if i["power_group"] == g["id"])
                if load:
                    exact = Fraction(g["usable_energy_mWh"]) * Fraction(g["efficiency_bp"], 10000) * 60 / load
                    self.assertEqual(rules.runtime_minutes(g, load), math.floor(exact))

    def test_standby_loss_oracle(self):
        for name in ("campus", "warehouse"):
            exp = ORACLE[name]["standby_loss"]["REC001"]
            doc = variants.load(name)
            sb = next(r for r in doc["recorders"] if r["id"] == "REC001")["standby_recorder"]
            assigned = [c for c in doc["cameras"] if c["recorder"] in ("REC001", sb)]
            self.assertEqual(sum(rules.camera_bytes(c) for c in assigned), exp["storage_bytes"])
            self.assertEqual(sum(c["bitrate_kbps"] for c in assigned), exp["ingest_kbps"])
            self.assertEqual(len(assigned), exp["channels"])


class A01bOperands(unittest.TestCase):
    """Regression for review finding F-02: numeric operands for passing checks too (part of A01)."""

    def test_passing_checks_carry_operands(self):
        rep = run(variants.load("office"))
        self.assertEqual(rep["status"], "PASS_FOR_MODELED_RULES")
        for rid in ("R07", "R08", "R09", "R10", "R11", "R12", "R13", "R14"):
            r = rule(rep, rid)
            self.assertEqual(len(r["operands"]), r["counts"]["evaluated"], rid)
            for o in r["operands"]:
                self.assertEqual(o["margin"], o["capacity"] - o["demand"], rid)
                self.assertGreaterEqual(o["margin"], 0, rid)

    def test_operands_match_literal_oracle(self):
        for name in ("office", "campus", "warehouse"):
            rep, exp = run(variants.load(name)), ORACLE[name]
            r07 = {o["e"]: o for o in rule(rep, "R07")["operands"]}
            for rid, v in exp["recorder_demand_bytes"].items():
                if v:
                    self.assertEqual(r07[rid]["demand"], v)
                    self.assertEqual(r07[rid]["capacity"], exp["recorder_capacity_bytes"][rid])
            r08 = {o["e"]: o["demand"] for o in rule(rep, "R08")["operands"]}
            self.assertEqual(r08, {k: v for k, v in exp["recorder_ingest_kbps"].items() if v})
            r13 = {o["e"]: (o["demand"], o["capacity"]) for o in rule(rep, "R13")["operands"]}
            self.assertEqual(r13, {g: (exp["power_demand_mW"][g], exp["power_budget_mW"][g]) for g in exp["power_demand_mW"]})
            r14 = {o["e"]: o["capacity"] for o in rule(rep, "R14")["operands"]}
            self.assertEqual(r14, exp["runtime_min"])

    def test_failure_references_unchanged(self):
        doc, exp = variants.semantic("warehouse_combined")
        rep = run(doc)
        self.assertEqual(rule(rep, "R07")["affected"], ["REC001"])
        self.assertEqual(len(rule(rep, "R07")["operands"]), 1)   # REC002 has no camera: not applicable
        self.assertEqual(rule(rep, "R13")["affected"], ["PWR001"])
        self.assertEqual([o["e"] for o in rule(rep, "R13")["operands"]], ["PWR001", "PWR002"])


class A02InvalidBytesAndSyntax(unittest.TestCase):
    def test_codes(self):
        cases = {
            b"\xff\xfe": "INVALID_UTF8", b"\xed\xa0\x80": "INVALID_UTF8", b"": "JSON_SYNTAX",
            b"{": "JSON_SYNTAX", b'{"a":1,}': "JSON_SYNTAX", b"[1,]": "JSON_SYNTAX",
            b"{'a':1}": "JSON_SYNTAX", b'"\\ud800"': "INVALID_STRING", b'"\\udc00"': "INVALID_STRING",
            b'{"a":1} {}': "TRAILING_CONTENT", b"\xef\xbb\xbf{}": "JSON_SYNTAX", b'"a\x01"': "JSON_SYNTAX",
        }
        for data, code in cases.items():
            self.assertEqual(invalid_code(evaluate(data)), code, data)

    def test_differential_against_json_module(self):
        """For random small documents the strict parser agrees with the standard library on accepted input."""
        rnd = random.Random(20301)
        for _ in range(300):
            obj = _random_value(rnd, 0)
            data = json.dumps(obj).encode()
            self.assertEqual(strictjson.parse(data), json.loads(data))


def _random_value(rnd, depth):
    k = rnd.randrange(6 if depth < 4 else 3)
    if k == 0:
        return rnd.randrange(-10 ** 6, 10 ** 6)
    if k == 1:
        return "".join(rnd.choice("abcXYZ09 _-é") for _ in range(rnd.randrange(10)))
    if k == 2:
        return rnd.choice([True, False, None])
    if k == 3:
        return [_random_value(rnd, depth + 1) for _ in range(rnd.randrange(4))]
    return {"k%d" % i: _random_value(rnd, depth + 1) for i in range(rnd.randrange(4))}


class A03Keys(unittest.TestCase):
    def test_duplicate_unknown_missing(self):
        doc = variants.load("office")
        raw = json.dumps(doc)
        self.assertEqual(invalid_code(evaluate(raw.replace('"schema_version": "1.0"', '"schema_version": "1.0", "schema_version": "1.0"', 1).encode())), "DUPLICATE_KEY")
        nested = raw.replace('"id": "CAM001"', '"id": "CAM001", "id": "CAM001"', 1).encode()
        self.assertEqual(invalid_code(evaluate(nested)), "DUPLICATE_KEY")
        d = copy.deepcopy(doc); d["extra"] = 1
        self.assertEqual(invalid_code(run(d)), "UNKNOWN_KEY")
        d = copy.deepcopy(doc); d["cameras"][3]["note"] = "x"
        rep = run(d)
        self.assertEqual(invalid_code(rep), "UNKNOWN_KEY")
        self.assertTrue(rep["error"]["path"].startswith("$.cameras[3]"))
        d = copy.deepcopy(doc); del d["recorders"][0]["standby_recorder"]
        rep = run(d)
        self.assertEqual((invalid_code(rep), rep["error"]["path"]), ("MISSING_KEY", "$.recorders[0].standby_recorder"))
        d = copy.deepcopy(doc); del d["flows"]
        self.assertEqual(invalid_code(run(d)), "MISSING_KEY")


class A03bContracts(unittest.TestCase):
    """The documented schema file, the examples and the parser agree (part of A03)."""

    def test_schema_file_agrees_with_parser(self):
        doc = json.loads((ROOT / "contracts" / "design.v1.0.schema.json").read_text())
        self.assertEqual(doc["required"], list(schema.ROOT_KEYS))
        for coll in schema.ORDER:
            spec = doc["properties"][coll]
            self.assertEqual((spec["minItems"], spec["maxItems"]), schema.CARDINALITY[coll], coll)
            item = spec["items"]
            self.assertFalse(item["additionalProperties"])
            self.assertEqual(item["required"], [f for f, _ in schema.FIELDS[coll]], coll)
            for name, kind in schema.FIELDS[coll]:
                p = item["properties"][name]
                if kind[0] == "int":
                    self.assertEqual((p["type"], p["minimum"], p["maximum"]), ("integer", kind[1], kind[2]))
                elif kind[0] == "enum":
                    self.assertEqual(p["enum"], list(kind[1]))
                elif kind[0] == "bool":
                    self.assertEqual(p["type"], "boolean")
                else:
                    self.assertEqual(p["pattern"], "^" + schema.ID_PATTERNS[kind[1]].pattern + "$")

    def test_examples_are_current(self):
        ex = (ROOT / "contracts" / "design.v1.0.example.json").read_bytes()
        self.assertEqual(ex, (ROOT / "fixtures" / "office.json").read_bytes())
        res = json.loads((ROOT / "contracts" / "result.example.json").read_text())
        self.assertEqual(res, evaluate(ex))


class A04ValueTypes(unittest.TestCase):
    def test_types_and_ranges(self):
        cases = [
            (lambda d: d["cameras"][0].__setitem__("bitrate_kbps", True), "WRONG_TYPE"),
            (lambda d: d["cameras"][0].__setitem__("bitrate_kbps", -1), "OUT_OF_RANGE"),
            (lambda d: d["cameras"][0].__setitem__("bitrate_kbps", 0), "OUT_OF_RANGE"),
            (lambda d: d["cameras"][0].__setitem__("bitrate_kbps", 100001), "OUT_OF_RANGE"),
            (lambda d: d["cameras"][0].__setitem__("retention_days", "14"), "WRONG_TYPE"),
            (lambda d: d["recorders"][0].__setitem__("resilience_required", 0), "WRONG_TYPE"),
            (lambda d: d["recorders"][0].__setitem__("storage_reserve_bp", 9001), "OUT_OF_RANGE"),
            (lambda d: d["power_groups"][0].__setitem__("efficiency_bp", 0), "OUT_OF_RANGE"),
            (lambda d: d["zones"][0].__setitem__("role", "camera"), "BAD_ENUM"),
            (lambda d: d.__setitem__("schema_version", "1.1"), "SCHEMA_VERSION"),
            (lambda d: d.__setitem__("schema_version", 1), "WRONG_TYPE"),
        ]
        for change, code in cases:
            d = variants.load("office")
            change(d)
            self.assertEqual(invalid_code(run(d)), code)

    def test_number_syntax(self):
        raw = json.dumps(variants.load("office"))
        for bad, code in (("4000.0", "NUMBER_FORMAT"), ("4e3", "NUMBER_FORMAT"), ("04000", "NUMBER_FORMAT"),
                          ("NaN", "JSON_SYNTAX"), ("Infinity", "JSON_SYNTAX"), ("12345678901234", "NUMBER_TOO_LONG")):
            data = raw.replace('"bitrate_kbps": 4000', '"bitrate_kbps": ' + bad, 1).encode()
            self.assertEqual(invalid_code(evaluate(data)), code, bad)

    def test_largest_declared_values_parse(self):
        d = variants.load("office")
        d["recorders"][0]["usable_MB"] = 1000000000000
        d["power_groups"][0]["usable_energy_mWh"] = 1000000000000
        self.assertIn(run(d)["status"], ("PASS_FOR_MODELED_RULES", "FAIL"))


class A05Bounds(unittest.TestCase):
    def test_input_size_depth_nodes_strings(self):
        self.assertEqual(invalid_code(evaluate(b" " * 65537)), "INPUT_TOO_LARGE")
        self.assertEqual(invalid_code(evaluate(b"[" * 13 + b"]" * 13)), "DEPTH_LIMIT")
        self.assertEqual(invalid_code(evaluate(b"[" + b"0," * 8192 + b"0]")), "NODE_LIMIT")
        self.assertEqual(invalid_code(evaluate(b'"' + b"a" * 65 + b'"')), "STRING_TOO_LONG")
        self.assertEqual(invalid_code(evaluate(b'"' + "é".encode() * 33 + b'"')), "STRING_TOO_LONG")
        self.assertEqual(invalid_code(evaluate(b'"' + b"a" * 64 + b'"')), "ROOT_NOT_OBJECT")

    def test_cardinality(self):
        for coll, n in (("sites", 9), ("recorders", 33), ("flows", 129)):
            d = variants.load("office")
            d[coll] = [d[coll][0]] * n
            self.assertEqual(invalid_code(run(d)), "CARDINALITY", coll)
        d = variants.load("office"); d["sites"] = []
        self.assertEqual(invalid_code(run(d)), "CARDINALITY")

    def test_stress_fixture_within_output_bound(self):
        # A stress fixture with wide values and every capacity check failing: 8 sites, 32 recorders, controllers
        # and power groups, 128 doors, and as many cameras as fit in 64 KiB with these wide values (192 here).
        # This is one stress case, not the largest cardinality the limit allows (see the two tests below).
        cams = 256
        while True:
            doc = max_fixture(fail_everything=True, cameras_per_site=cams // 8)
            data = json.dumps(doc, separators=(",", ":")).encode()
            if len(data) <= strictjson.MAX_BYTES:
                break
            cams -= 8
        self.assertGreaterEqual(cams, 160)
        self.assertEqual(len(doc["doors"]), 128)
        rep = evaluate(data)
        self.assertEqual(rep["status"], "FAIL")
        out = report.dumps(rep).encode()
        self.assertLessEqual(len(out), report.MAX_TOTAL)
        self.assertEqual(report.MAX_TOTAL, 281600)
        for r in rep["rules"]:
            self.assertLessEqual(len(r["affected"]), report.MAX_REFS)
        self.assertTrue(all(len(x) < report.MAX_REF_BYTES for r in rep["rules"] for x in r["affected"]))

    def test_all_cameras_and_doors_fit(self):
        # Regression for review finding F-01: 256 cameras and 128 doors fit within 64 KiB with short values.
        doc = variants.load("office")
        c, d = doc["cameras"][0], doc["doors"][0]
        doc["cameras"] = [dict(c, id="CAM%03d" % i) for i in range(1, 257)]
        doc["doors"] = [dict(d, id="DOOR%03d" % i) for i in range(1, 129)]
        raw = report.dumps(doc).encode()
        self.assertEqual(len(raw), 59491)
        rep = evaluate(raw)
        self.assertEqual(rep["status"], "FAIL")
        self.assertLessEqual(len(report.dumps(rep).encode()), report.MAX_TOTAL)

    def test_every_list_at_maximum_exceeds_input_limit(self):
        # Every list at its maximum count at once does not fit, even with the shortest values allowed.
        doc = every_list_at_maximum()
        self.assertEqual({k: len(v) for k, v in doc.items() if isinstance(v, list)},
                         {k: hi for k, (lo, hi) in schema.CARDINALITY.items()})
        raw = report.dumps(doc).encode()
        self.assertGreater(len(raw), strictjson.MAX_BYTES)
        self.assertEqual(invalid_code(evaluate(raw)), "INPUT_TOO_LARGE")

    def test_widest_operands_within_metadata_bound(self):
        # 32 recorders and 32 power groups, each with one camera at the widest values, plus 32 controllers:
        # every numeric operand at its longest. Each rule's metadata must stay within 4096 bytes.
        doc = widest_operands()
        raw = report.dumps(doc).encode()
        self.assertLessEqual(len(raw), strictjson.MAX_BYTES)
        rep = evaluate(raw)
        self.assertIn(rep["status"], ("FAIL", "PASS_FOR_MODELED_RULES"))
        sizes = {r["id"]: len(report.dumps({k: v for k, v in r.items() if k != "affected"})) for r in rep["rules"]}
        self.assertTrue(all(s <= report.MAX_RULE_META for s in sizes.values()), sizes)
        self.assertEqual(len(rule(rep, "R07")["operands"]), 32)
        self.assertEqual(len(rule(rep, "R13")["operands"]), 32)

    def test_overflow_is_incomplete_not_success(self):
        doc = variants.load("office")
        saved = report.MAX_RULE_META
        try:
            report.MAX_RULE_META = 10
            rep = run(doc)
        finally:
            report.MAX_RULE_META = saved
        self.assertEqual(rep["status"], "INCOMPLETE")
        self.assertEqual(rep["incomplete"]["reason"], "RULE_METADATA_BOUND")
        self.assertNotIn("rules", rep)


def max_fixture(fail_everything=False, cameras_per_site=32):
    """Large fixture across 8 sites: 4 recorders, controllers and power groups each, 16 doors per site."""
    d = {"schema_version": "1.0", "sites": [{"id": "S%02d" % i} for i in range(1, 9)], "cameras": [], "doors": [],
         "recorders": [], "controllers": [], "power_groups": [], "zones": [], "flows": [], "license_pools": []}
    for s in range(1, 9):
        site = "S%02d" % s
        z = [(s - 1) * 4 + k for k in range(1, 5)]
        for k, role in zip(z, ("CAMERA", "RECORDER", "CONTROLLER", "MANAGEMENT")):
            d["zones"].append({"id": "ZONE%02d" % k, "site": site, "role": role})
        for j in range(4):
            r = (s - 1) * 4 + j + 1
            d["recorders"].append({"id": "REC%03d" % r, "site": site, "zone": "ZONE%02d" % z[1],
                                   "usable_MB": 1 if fail_everything else 10 ** 9, "storage_reserve_bp": 1000,
                                   "ingest_kbps": 1 if fail_everything else 10 ** 6,
                                   "max_channels": 1 if fail_everything else 256,
                                   "resilience_required": fail_everything, "standby_recorder": None})
            d["controllers"].append({"id": "CTL%03d" % r, "site": site, "zone": "ZONE%02d" % z[2],
                                     "management_zone": "ZONE%02d" % z[3], "power_group": "PWR%03d" % r,
                                     "max_channels": 1 if fail_everything else 128, "load_mW": 1000})
            d["power_groups"].append({"id": "PWR%03d" % r, "site": site, "usable_power_mW": 1 if fail_everything else 10 ** 6,
                                      "power_reserve_bp": 0, "usable_energy_mWh": 0, "efficiency_bp": 10000,
                                      "target_runtime_min": 60})
        for lic, cat in ((2 * s - 1, "CAMERA"), (2 * s, "DOOR")):
            d["license_pools"].append({"id": "LIC%02d" % lic, "site": site, "category": cat,
                                       "entitlement": 0 if fail_everything else 1000})
        if not fail_everything:
            d["flows"] += [{"site": site, "source_zone": "ZONE%02d" % z[0], "destination_zone": "ZONE%02d" % z[1],
                            "decision": "ALLOW"},
                           {"site": site, "source_zone": "ZONE%02d" % z[2], "destination_zone": "ZONE%02d" % z[3],
                            "decision": "ALLOW"}]
        for j in range(cameras_per_site):
            c = (s - 1) * cameras_per_site + j + 1
            d["cameras"].append({"id": "CAM%03d" % c, "site": site, "recorder": "REC%03d" % ((s - 1) * 4 + j % 4 + 1),
                                 "zone": "ZONE%02d" % z[0], "power_group": "PWR%03d" % ((s - 1) * 4 + j % 4 + 1),
                                 "license_pool": "LIC%02d" % (2 * s - 1), "bitrate_kbps": 100000, "duty_bp": 10000,
                                 "retention_days": 3650, "load_mW": 1000000})
        for j in range(16):
            dn = (s - 1) * 16 + j + 1
            d["doors"].append({"id": "DOOR%03d" % dn, "site": site, "controller": "CTL%03d" % ((s - 1) * 4 + j % 4 + 1),
                               "zone": "ZONE%02d" % z[2], "license_pool": "LIC%02d" % (2 * s)})
    return d


def every_list_at_maximum():
    """Every list at its maximum count, with the shortest values the ranges allow."""
    d = {"schema_version": "1.0", "sites": [{"id": "S%02d" % i} for i in range(1, 9)], "cameras": [], "doors": [],
         "recorders": [], "controllers": [], "power_groups": [], "zones": [], "flows": [], "license_pools": []}
    for s in range(1, 9):
        site, z = "S%02d" % s, ["ZONE%02d" % ((s - 1) * 4 + k) for k in range(1, 5)]
        for zid, role in zip(z, ("CAMERA", "RECORDER", "CONTROLLER", "MANAGEMENT")):
            d["zones"].append({"id": zid, "site": site, "role": role})
        d["flows"] += [{"site": site, "source_zone": a, "destination_zone": b, "decision": "ALLOW"} for a in z for b in z]
        for j in range(4):
            n = (s - 1) * 4 + j + 1
            d["recorders"].append({"id": "REC%03d" % n, "site": site, "zone": z[1], "usable_MB": 0, "storage_reserve_bp": 0,
                                   "ingest_kbps": 0, "max_channels": 0, "resilience_required": False,
                                   "standby_recorder": None})
            d["controllers"].append({"id": "CTL%03d" % n, "site": site, "zone": z[2], "management_zone": z[3],
                                     "power_group": "PWR%03d" % n, "max_channels": 0, "load_mW": 1})
            d["power_groups"].append({"id": "PWR%03d" % n, "site": site, "usable_power_mW": 0, "power_reserve_bp": 0,
                                      "usable_energy_mWh": 0, "efficiency_bp": 1, "target_runtime_min": 0})
            d["license_pools"].append({"id": "LIC%02d" % n, "site": site, "category": "CAMERA" if j < 2 else "DOOR",
                                       "entitlement": 0})
        for j in range(32):
            n = (s - 1) * 32 + j + 1
            d["cameras"].append({"id": "CAM%03d" % n, "site": site, "recorder": "REC%03d" % ((s - 1) * 4 + j % 4 + 1),
                                 "zone": z[0], "power_group": "PWR%03d" % ((s - 1) * 4 + j % 4 + 1),
                                 "license_pool": "LIC%02d" % ((s - 1) * 4 + j % 2 + 1), "bitrate_kbps": 1,
                                 "duty_bp": 0, "retention_days": 1, "load_mW": 1})
        for j in range(16):
            n = (s - 1) * 16 + j + 1
            d["doors"].append({"id": "DOOR%03d" % n, "site": site, "controller": "CTL%03d" % ((s - 1) * 4 + j % 4 + 1),
                               "zone": z[2], "license_pool": "LIC%02d" % ((s - 1) * 4 + 3 + j % 2)})
    return d


def widest_operands():
    """32 recorders, controllers and power groups with one camera each at the widest values."""
    d = every_list_at_maximum()
    d["flows"] = [f for f in d["flows"] if (f["source_zone"], f["destination_zone"]) in
                  {(z["id"], z2["id"]) for z in d["zones"] for z2 in d["zones"]
                   if z["site"] == z2["site"] and (z["role"], z2["role"]) in
                   (("CAMERA", "RECORDER"), ("CONTROLLER", "MANAGEMENT"))}]
    by_rec = {}
    for c in d["cameras"]:
        by_rec.setdefault(c["recorder"], c)
    d["cameras"] = sorted(by_rec.values(), key=lambda c: c["id"])
    for c in d["cameras"]:
        c.update(bitrate_kbps=100000, duty_bp=10000, retention_days=3650, load_mW=1000000)
    d["doors"] = [x for x in d["doors"] if int(x["id"][4:]) % 4 == 1]
    for r in d["recorders"]:
        r.update(usable_MB=1000000000000, storage_reserve_bp=9000, ingest_kbps=1000000000, max_channels=256)
    for g in d["power_groups"]:
        g.update(usable_power_mW=1000000000, power_reserve_bp=9000, usable_energy_mWh=1000000000000,
                 efficiency_bp=10000, target_runtime_min=1440)
    return d


class A06Identifiers(unittest.TestCase):
    def test_duplicate_and_bad_ids(self):
        d = variants.load("office"); d["cameras"][1]["id"] = "CAM001"
        self.assertEqual(invalid_code(run(d)), "DUPLICATE_ID")
        for bad in ("CAM01", "CAM0001", "cam001", "CAM00١", "REC001", " CAM001"):
            d = variants.load("office"); d["cameras"][0]["id"] = bad
            self.assertEqual(invalid_code(run(d)), "BAD_ID_PATTERN", bad)

    def test_duplicate_flow_entry(self):
        d = variants.load("office"); d["flows"].append(dict(d["flows"][0]))
        self.assertEqual(invalid_code(run(d)), "DUPLICATE_FLOW")


class A07References(unittest.TestCase):
    def test_dangling_wrong_type_cross_site(self):
        d = variants.load("office"); d["cameras"][0]["recorder"] = "REC009"
        self.assertEqual(invalid_code(run(d)), "DANGLING_REFERENCE")
        d = variants.load("office"); d["cameras"][0]["recorder"] = "CTL001"
        self.assertEqual(invalid_code(run(d)), "BAD_ID_PATTERN")
        d = variants.load("office"); d["cameras"][0]["license_pool"] = "LIC02"
        self.assertEqual(invalid_code(run(d)), "WRONG_TYPE_REFERENCE")
        d = variants.load("office"); d["doors"][0]["license_pool"] = "LIC01"
        self.assertEqual(invalid_code(run(d)), "WRONG_TYPE_REFERENCE")
        d = variants.load("campus"); d["cameras"][0]["recorder"] = "REC003"
        rep = run(d)
        self.assertEqual((invalid_code(rep), rep["error"]["path"]), ("CROSS_SITE_REFERENCE", "$.cameras[0].recorder"))
        d = variants.load("campus"); d["recorders"][0]["standby_recorder"] = "REC003"
        self.assertEqual(invalid_code(run(d)), "CROSS_SITE_REFERENCE")
        d = variants.load("campus"); d["flows"][0]["destination_zone"] = "ZONE06"
        self.assertEqual(invalid_code(run(d)), "CROSS_SITE_REFERENCE")

    def test_no_calculation_after_structural_error(self):
        d = variants.load("office"); d["cameras"][0]["recorder"] = "REC009"
        rep = run(d)
        self.assertEqual(set(rep), {"tool", "tool_version", "input_schema_version", "status", "error"})


class A08Flows(unittest.TestCase):
    def test_missing_denied_conflicting(self):
        for name, exp in (("office_missing_camera_flow", {"R06"}), ("office_denied_camera_flow", {"R06"}),
                          ("office_conflicting_flow", {"R06", "R17"})):
            doc, _ = variants.semantic(name)
            rep = run(doc)
            self.assertEqual(failing(rep), exp, name)
            self.assertIn("ZONE01>ZONE02", rule(rep, "R06")["affected"])

    def test_reverse_direction_is_not_implied(self):
        d = variants.load("office")
        d["flows"][0]["source_zone"], d["flows"][0]["destination_zone"] = "ZONE02", "ZONE01"
        self.assertEqual(failing(run(d)), {"R06"})

    def test_extra_deny_flow_is_reported_unused_only(self):
        rep = run(variants.load("campus"))
        self.assertEqual(rep["status"], "PASS_FOR_MODELED_RULES")
        self.assertEqual(rep["unused"], ["ZONE02>ZONE01"])


class A09Zones(unittest.TestCase):
    def test_wrong_zone_roles(self):
        doc, exp = variants.semantic("office_camera_in_recorder_zone")
        self.assertEqual(failing(run(doc)), exp)
        doc, exp = variants.semantic("office_door_zone_mismatch")
        rep = run(doc)
        self.assertEqual(failing(rep), exp)
        self.assertEqual(rule(rep, "R05")["affected"], ["DOOR001"])
        d = variants.load("office"); d["controllers"][0]["management_zone"] = "ZONE03"
        self.assertIn("R05", failing(run(d)))


class A10Retention(unittest.TestCase):
    def test_units_rounding_and_duty_edges(self):
        cam = {"bitrate_kbps": 1, "retention_days": 1, "duty_bp": 1}
        # 1 kbps x 1000 bit x 86400 s x 1 day x 1/10000 duty / 8 = 1080 bytes: every input combination gives a
        # whole number of bytes, so the rounding-up step never changes a result for valid input
        self.assertEqual(rules.camera_bytes(cam), 1080)
        self.assertEqual(rules.camera_bytes(dict(cam, duty_bp=0)), 0)
        self.assertEqual(rules.camera_bytes(dict(cam, duty_bp=10000)), 10800000)
        d = variants.load("office")
        for c in d["cameras"]:
            c["duty_bp"] = 0
        rep = run(d)
        self.assertEqual(rule(rep, "R07")["status"], "PASS")
        self.assertEqual(rule(rep, "R08")["status"], "PASS")  # ingest stays at full nominal rate


class A11StorageBoundary(unittest.TestCase):
    def test_exactly_at_and_one_megabyte_below(self):
        d = variants.load("office")
        demand = ORACLE["office"]["recorder_demand_bytes"]["REC001"]
        rec = d["recorders"][0]
        rec["storage_reserve_bp"] = 0
        rec["usable_MB"] = demand // 10 ** 6   # 7257600 MB = demand exactly
        self.assertEqual(rules.storage_capacity(rec), demand)
        self.assertEqual(rule(run(d), "R07")["status"], "PASS")
        rec["usable_MB"] -= 1
        rep = run(d)
        r07 = rule(rep, "R07")
        self.assertEqual(r07["status"], "FAIL")
        self.assertEqual(r07["operands"], [{"e": "REC001", "demand": demand, "capacity": demand - 10 ** 6,
                                            "margin": -10 ** 6}])

    def test_smallest_representable_excess(self):
        # Demand moves in steps of 1080 bytes and capacity in steps of 100 bytes, so a one-byte excess cannot be
        # expressed; the smallest positive excess is 20 bytes. 95 x 1080 = 102600 = capacity at a 8974 bp reserve
        # (exactly at). 94 x 1080 = 101520 against 101500 at a 8985 bp reserve (20 bytes beyond).
        d = variants.load("office")
        d["cameras"] = d["cameras"][:1]
        d["cameras"][0].update(bitrate_kbps=95, retention_days=1, duty_bp=1)
        d["recorders"][0].update(usable_MB=1, storage_reserve_bp=8974)
        self.assertEqual(rule(run(d), "R07")["status"], "PASS")
        d["cameras"][0]["bitrate_kbps"] = 94
        d["recorders"][0]["storage_reserve_bp"] = 8985
        r07 = rule(run(d), "R07")
        self.assertEqual(r07["operands"], [{"e": "REC001", "demand": 101520, "capacity": 101500, "margin": -20}])


class A12Ingest(unittest.TestCase):
    def test_full_rate_not_duty_average(self):
        d = variants.load("office")
        for c in d["cameras"]:
            c["duty_bp"] = 5000
        d["recorders"][0]["ingest_kbps"] = 47999
        rep = run(d)
        self.assertEqual(rule(rep, "R08")["status"], "FAIL")
        self.assertEqual(rule(rep, "R08")["operands"][0]["demand"], 48000)
        d["recorders"][0]["ingest_kbps"] = 48000
        self.assertEqual(rule(run(d), "R08")["status"], "PASS")


class A13ChannelCounts(unittest.TestCase):
    def test_at_and_over_capacity(self):
        d = variants.load("office"); d["recorders"][0]["max_channels"] = 12
        self.assertEqual(rule(run(d), "R09")["status"], "PASS")
        d["recorders"][0]["max_channels"] = 11
        self.assertEqual(rule(run(d), "R09")["status"], "FAIL")
        d = variants.load("office"); d["controllers"][0]["max_channels"] = 4
        self.assertEqual(rule(run(d), "R10")["status"], "PASS")
        d["controllers"][0]["max_channels"] = 3
        self.assertEqual(rule(run(d), "R10")["status"], "FAIL")


class A14Licenses(unittest.TestCase):
    def test_limits_and_independent_sites(self):
        for name in ("office_camera_license_short", "office_door_license_short"):
            doc, exp = variants.semantic(name)
            self.assertEqual(failing(run(doc)), exp)
        d = variants.load("campus")
        next(p for p in d["license_pools"] if p["id"] == "LIC03")["entitlement"] = 11
        rep = run(d)
        self.assertEqual(rule(rep, "R11")["affected"], ["LIC03"])
        next(p for p in d["license_pools"] if p["id"] == "LIC03")["entitlement"] = 12
        self.assertEqual(rule(run(d), "R11")["status"], "PASS")


class A15Power(unittest.TestCase):
    def test_reserve_equality_and_exceedance(self):
        d = variants.load("office")
        g = next(x for x in d["power_groups"] if x["id"] == "PWR001")
        g["usable_power_mW"], g["power_reserve_bp"] = 90000, 2000   # budget 72000 = demand
        self.assertEqual(rule(run(d), "R13")["status"], "PASS")
        g["usable_power_mW"] = 89999                                  # budget 71999
        rep = run(d)
        self.assertEqual(rule(rep, "R13")["operands"][0], {"e": "PWR001", "demand": 72000, "capacity": 71999, "margin": -1})
        self.assertEqual(rule(rep, "R13")["affected"], ["PWR001"])


class A16Runtime(unittest.TestCase):
    def test_efficiency_zero_cases_and_boundaries(self):
        d = variants.load("office")
        g = next(x for x in d["power_groups"] if x["id"] == "PWR001")
        g["usable_energy_mWh"], g["efficiency_bp"], g["target_runtime_min"] = 120000, 10000, 100  # exactly 100 min
        self.assertEqual(rule(run(d), "R14")["status"], "PASS")
        g["usable_energy_mWh"] = 119999                               # 99.99 min, floored to 99
        self.assertEqual(rule(run(d), "R14")["status"], "FAIL")
        g["usable_energy_mWh"] = 0
        self.assertEqual(rule(run(d), "R14")["status"], "FAIL")       # zero energy, positive load and target
        g["target_runtime_min"] = 0
        r14 = rule(run(d), "R14")
        self.assertEqual(r14["status"], "PASS")                       # PWR002 still evaluated
        self.assertEqual(r14["counts"]["not_applicable"], 1)
        d = variants.load("office")
        for c in d["cameras"]:
            c["power_group"] = "PWR002"
        rep = run(d)
        self.assertIn("PWR001", rep["unused"])                        # zero load: not applicable, unused


class A17Standby(unittest.TestCase):
    def test_missing_self_and_chain(self):
        for name in ("campus_missing_standby", "campus_self_standby", "campus_standby_cycle"):
            doc, exp = variants.semantic(name)
            rep = run(doc)
            self.assertEqual(failing(rep), exp, name)
            self.assertEqual(rule(rep, "R16")["status"], "NOT_EVALUATED", name)
        doc, exp = variants.semantic("office_unrequired_standby")
        self.assertEqual(failing(run(doc)), exp)
        rep = run(variants.load("office"))
        self.assertEqual(rule(rep, "R15")["status"], "NOT_APPLICABLE")


class A18StandbyLoss(unittest.TestCase):
    def test_existing_load_plus_failed_primary(self):
        rep = run(variants.load("campus"))
        ops = {o["resource"]: o for o in rule(rep, "R16")["operands"]}
        exp = ORACLE["campus"]["standby_loss"]["REC001"]
        self.assertEqual(ops["storage_bytes"]["demand"], exp["storage_bytes"])
        self.assertEqual(ops["ingest_kbps"]["demand"], exp["ingest_kbps"])
        self.assertEqual(ops["channels"]["demand"], exp["channels"])
        self.assertEqual(ops["storage_bytes"]["capacity"], 27000000000000)
        doc, exp_rules = variants.semantic("campus_small_standby")
        rep = run(doc)
        self.assertEqual(failing(rep), exp_rules)
        self.assertEqual(rule(rep, "R16")["affected"], ["REC001"])
        self.assertEqual(rule(rep, "R07")["status"], "PASS")   # the standby alone still fits its own load

    def test_shared_standby_single_loss_not_summed(self):
        d = variants.load("campus")
        recs = {r["id"]: r for r in d["recorders"]}
        d["recorders"].append(dict(recs["REC001"], id="REC004"))
        for c in d["cameras"][:4]:
            c["recorder"] = "REC004"
        rep = run(d)
        r16 = rule(rep, "R16")
        self.assertEqual(r16["status"], "PASS")
        self.assertEqual(r16["counts"]["evaluated"], 2)
        # worst storage margin comes from REC001 (12 cameras + 4 own) vs REC004 (4 + 4); tie-break by id
        self.assertEqual({o["primary"] for o in r16["operands"]}, {"REC001"})


class A19CombinedFaults(unittest.TestCase):
    def test_stable_order_no_false_pass_no_duplicates(self):
        doc, exp = variants.semantic("warehouse_combined")
        a, b = run(doc), run(doc)
        self.assertEqual(report.dumps(a), report.dumps(b))
        self.assertEqual(failing(a), exp)
        self.assertEqual(a["status"], "FAIL")
        for r in a["rules"]:
            self.assertEqual(r["affected"], sorted(set(r["affected"])))
        self.assertEqual([r["id"] for r in a["rules"]], sorted(r["id"] for r in a["rules"]))
        for name in variants.SEMANTIC:
            doc, exp = variants.semantic(name)
            rep = run(doc)
            self.assertEqual(failing(rep), exp, name)
            self.assertNotEqual(rep["status"], "PASS_FOR_MODELED_RULES", name)


class A20Checklist(unittest.TestCase):
    def test_every_failure_blocks_an_item_and_nothing_completes(self):
        for name in variants.SEMANTIC:
            doc, exp = variants.semantic(name)
            rep = run(doc)
            blocked = {r for i in rep["checklist"] if i["state"] == "BLOCKED_BY_FINDING" for r in i["rules"]}
            self.assertTrue(exp <= blocked, name)
            self.assertEqual(rule(rep, "R18")["status"], "PASS", name)
        rep = run(variants.load("office"))
        states = {i["state"] for i in rep["checklist"]}
        self.assertTrue(states <= {"REVIEW_REQUIRED", "NOT_APPLICABLE"})
        self.assertEqual(next(i for i in rep["checklist"] if i["id"] == "CL09")["state"], "NOT_APPLICABLE")
        evidence = {i["evidence"] for i in rep["checklist"]}
        self.assertTrue(evidence <= {"DESIGN_REVIEW", "CAPACITY_VERIFICATION", "POLICY_REVIEW", "POWER_REVIEW",
                                     "RESILIENCE_REVIEW", "LICENSE_REVIEW"})
        text = report.dumps(rep).lower()
        for word in ("approved", "compliant", "certified", "secure design", "ready for installation"):
            self.assertNotIn(word, text)


class A21NoEchoNoWrites(unittest.TestCase):
    def test_errors_never_echo_input(self):
        d = variants.load("office")
        probes = []
        for field, val in (("id", SENTINEL), ("recorder", SENTINEL), ("zone", SENTINEL)):
            x = copy.deepcopy(d); x["cameras"][0][field] = val; probes.append(variants.dump(x))
        x = copy.deepcopy(d); x[SENTINEL] = 1; probes.append(variants.dump(x))
        probes.append(('{"' + SENTINEL + '": ').encode())
        probes.append(b'"' + SENTINEL.encode() * 6 + b'"')
        for p in probes:
            out = report.dumps(evaluate(p))
            self.assertNotIn(SENTINEL, out)
            self.assertNotIn(SENTINEL.lower(), out.lower())

    def test_evaluate_opens_no_file(self):
        real_open = builtins.open
        calls = []

        def spy(*a, **k):
            calls.append(a[:2])
            raise PermissionError("no file access during evaluation")

        data = variants.dump(variants.load("campus"))
        builtins.open = spy
        try:
            rep = evaluate(data)
        finally:
            builtins.open = real_open
        self.assertEqual(calls, [])
        self.assertEqual(rep["status"], "PASS_FOR_MODELED_RULES")

    def test_demo_runner_output_controls(self):
        sys.path.insert(0, str(ROOT / "demo"))
        import run_demos
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, "results")
            out.mkdir()
            Path(out, "unrelated.txt").write_text("keep")
            self.assertEqual(run_demos.prepare_output(out), "OUTPUT_NOT_EMPTY")
            self.assertEqual(Path(out, "unrelated.txt").read_text(), "keep")
            target = Path(tmp, "elsewhere"); target.mkdir()
            link = Path(tmp, "link"); link.symlink_to(target, target_is_directory=True)
            self.assertEqual(run_demos.prepare_output(link), "OUTPUT_IS_SYMLINK")
            self.assertEqual(list(target.iterdir()), [])
            fresh = Path(tmp, "fresh"); fresh.mkdir()
            self.assertIsNone(run_demos.prepare_output(fresh))
            Path(fresh, "results.json").write_text("x")
            with self.assertRaises(FileExistsError):
                run_demos.write_exclusive(fresh, "results.json", "y")
            self.assertEqual(Path(fresh, "results.json").read_text(), "x")


class A22Determinism(unittest.TestCase):
    def test_repeated_and_concurrent_evaluations(self):
        inputs = [variants.dump(variants.load(n)) for n in ("office", "campus", "warehouse")]
        inputs += [variants.dump(variants.semantic(n)[0]) for n in sorted(variants.SEMANTIC)]
        expected = [report.dumps(evaluate(x)) for x in inputs]
        snapshot = {m: dict(vars(m)) for m in (rules, report, schema, strictjson)}
        results = [None] * (len(inputs) * 4)

        def work(i):
            results[i] = report.dumps(evaluate(inputs[i % len(inputs)]))

        threads = [threading.Thread(target=work, args=(i,)) for i in range(len(results))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(results, [expected[i % len(inputs)] for i in range(len(results))])
        for m, before in snapshot.items():
            self.assertEqual(set(vars(m)), set(before))
            for k, v in before.items():
                self.assertIs(vars(m)[k], v, "%s.%s" % (m.__name__, k))

    def test_cli_exit_codes_and_usage(self):
        cases = ((variants.load("office"), 0), (variants.semantic("office_low_ingest")[0], 1), ({"x": 1}, 3))
        for doc, code in cases:
            out = io.StringIO()
            rc = cli.main(["validate"], stdin=io.BytesIO(variants.dump(doc)), stdout=out, stderr=io.StringIO())
            self.assertEqual(rc, code)
            json.loads(out.getvalue())
        self.assertEqual(cli.main([], stdin=io.BytesIO(b""), stdout=io.StringIO(), stderr=io.StringIO()), 64)
        self.assertEqual(cli.main(["validate", "--x"], stdin=io.BytesIO(b""), stdout=io.StringIO(),
                                  stderr=io.StringIO()), 64)
        saved = report.MAX_RULE_META
        try:
            report.MAX_RULE_META = 10
            rc = cli.main(["validate"], stdin=io.BytesIO(variants.dump(variants.load("office"))),
                          stdout=io.StringIO(), stderr=io.StringIO())
        finally:
            report.MAX_RULE_META = saved
        self.assertEqual(rc, 2)

    def test_cli_reads_at_most_limit_plus_one(self):
        class Counting(io.BytesIO):
            asked = []

            def read(self, n=-1):
                Counting.asked.append(n)
                return super().read(n)

        cli.main(["validate"], stdin=Counting(b" " * 200000), stdout=io.StringIO(), stderr=io.StringIO())
        self.assertEqual(Counting.asked, [strictjson.MAX_BYTES + 1])


class A23Guards(unittest.TestCase):
    def test_positive_controls(self):
        import socket
        import subprocess
        with NoNetworkNoSubprocess() as g:
            with self.assertRaises(GuardViolation):
                socket.create_connection(("192.0.2.1", 9))
            with self.assertRaises(GuardViolation):
                subprocess.Popen(["true"])
            with self.assertRaises(GuardViolation):
                os.system("true")
        self.assertEqual((g.socket_attempts, g.subprocess_attempts), (1, 2))

    def test_validator_makes_zero_attempts(self):
        inputs = [variants.dump(variants.load(n)) for n in ("office", "campus", "warehouse")]
        inputs += [variants.dump(variants.semantic(n)[0]) for n in variants.SEMANTIC] + [b"{", b"\xff"]
        with NoNetworkNoSubprocess() as g:
            for x in inputs:
                evaluate(x)
            out = io.StringIO()
            cli.main(["validate", "--format", "markdown"], stdin=io.BytesIO(inputs[0]), stdout=out,
                     stderr=io.StringIO())
        self.assertEqual((g.socket_attempts, g.subprocess_attempts), (0, 0))

    def test_library_imports_no_process_or_network_module(self):
        import ast
        banned = {"socket", "subprocess", "urllib", "http", "ftplib", "smtplib", "ssl", "asyncio",
                  "multiprocessing", "shutil", "ctypes", "importlib"}
        for p in sorted((ROOT / "psdv").glob("*.py")):
            tree = ast.parse(p.read_text())
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [(node.module or "").split(".")[0]]
                self.assertFalse(set(names) & banned, p.name)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(node.func.id, {"eval", "exec", "compile", "__import__", "open"}, p.name)


class A24Scanners(unittest.TestCase):
    def test_privacy_scan_self_test_and_clean_tree(self):
        import privacy_scan
        self.assertTrue(privacy_scan.self_test())
        self.assertEqual(privacy_scan.scan(ROOT), [])


if __name__ == "__main__":
    unittest.main()
