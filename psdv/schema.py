"""Structural validation of a parsed design (rules R01 to R03).

Every check here is structural: a failure makes the whole input INVALID and no calculation runs. The
first violation in document order is reported as a constant code plus a schema path built from field
names and list indexes only. No input value is ever copied into an error.
"""

import re

SCHEMA_VERSION = "1.0"

ROOT_KEYS = ("schema_version", "sites", "cameras", "doors", "recorders", "controllers",
             "power_groups", "zones", "flows", "license_pools")

# collection -> (min, max)
CARDINALITY = {
    "sites": (1, 8), "cameras": (0, 256), "doors": (0, 128), "recorders": (0, 32),
    "controllers": (0, 32), "power_groups": (0, 32), "zones": (0, 32), "flows": (0, 128),
    "license_pools": (0, 32),
}

ID_PATTERNS = {
    "site": re.compile(r"S[0-9]{2}"), "camera": re.compile(r"CAM[0-9]{3}"),
    "door": re.compile(r"DOOR[0-9]{3}"), "recorder": re.compile(r"REC[0-9]{3}"),
    "controller": re.compile(r"CTL[0-9]{3}"), "power_group": re.compile(r"PWR[0-9]{3}"),
    "zone": re.compile(r"ZONE[0-9]{2}"), "license_pool": re.compile(r"LIC[0-9]{2}"),
}

ZONE_ROLES = ("CAMERA", "CONTROLLER", "RECORDER", "MANAGEMENT")
DECISIONS = ("ALLOW", "DENY")
CATEGORIES = ("CAMERA", "DOOR")

# Field kinds: ("id", type) own id; ("ref", type) reference; ("int", lo, hi); ("bool",);
# ("enum", values); ("ref_or_null", type).
FIELDS = {
    "sites": (("id", ("id", "site")),),
    "cameras": (
        ("id", ("id", "camera")), ("site", ("ref", "site")), ("recorder", ("ref", "recorder")),
        ("zone", ("ref", "zone")), ("power_group", ("ref", "power_group")),
        ("license_pool", ("ref", "license_pool")), ("bitrate_kbps", ("int", 1, 100000)),
        ("duty_bp", ("int", 0, 10000)), ("retention_days", ("int", 1, 3650)),
        ("load_mW", ("int", 1, 1000000)),
    ),
    "doors": (
        ("id", ("id", "door")), ("site", ("ref", "site")), ("controller", ("ref", "controller")),
        ("zone", ("ref", "zone")), ("license_pool", ("ref", "license_pool")),
    ),
    "recorders": (
        ("id", ("id", "recorder")), ("site", ("ref", "site")), ("zone", ("ref", "zone")),
        ("usable_MB", ("int", 0, 1000000000000)), ("storage_reserve_bp", ("int", 0, 9000)),
        ("ingest_kbps", ("int", 0, 1000000000)), ("max_channels", ("int", 0, 256)),
        ("resilience_required", ("bool",)), ("standby_recorder", ("ref_or_null", "recorder")),
    ),
    "controllers": (
        ("id", ("id", "controller")), ("site", ("ref", "site")), ("zone", ("ref", "zone")),
        ("management_zone", ("ref", "zone")), ("power_group", ("ref", "power_group")),
        ("max_channels", ("int", 0, 128)), ("load_mW", ("int", 1, 1000000)),
    ),
    "power_groups": (
        ("id", ("id", "power_group")), ("site", ("ref", "site")),
        ("usable_power_mW", ("int", 0, 1000000000)), ("power_reserve_bp", ("int", 0, 9000)),
        ("usable_energy_mWh", ("int", 0, 1000000000000)), ("efficiency_bp", ("int", 1, 10000)),
        ("target_runtime_min", ("int", 0, 1440)),
    ),
    "zones": (("id", ("id", "zone")), ("site", ("ref", "site")), ("role", ("enum", ZONE_ROLES))),
    "flows": (
        ("site", ("ref", "site")), ("source_zone", ("ref", "zone")),
        ("destination_zone", ("ref", "zone")), ("decision", ("enum", DECISIONS)),
    ),
    "license_pools": (
        ("id", ("id", "license_pool")), ("site", ("ref", "site")),
        ("category", ("enum", CATEGORIES)), ("entitlement", ("int", 0, 1000000)),
    ),
}

COLLECTION_OF = {"site": "sites", "camera": "cameras", "door": "doors", "recorder": "recorders",
                 "controller": "controllers", "power_group": "power_groups", "zone": "zones",
                 "license_pool": "license_pools"}

# Order in which collections are checked (document order of the root keys).
ORDER = ROOT_KEYS[1:]


class SchemaError(Exception):
    """Constant code and a path of field names and indexes; never an input value."""

    def __init__(self, code, path):
        super().__init__(code)
        self.code = code
        self.path = path


def _is_int(v):
    return type(v) is int  # bool is a subclass of int and is refused here


def validate(doc):
    """Validate the parsed document. Returns the document unchanged; raises SchemaError."""
    if not isinstance(doc, dict):
        raise SchemaError("ROOT_NOT_OBJECT", "$")
    _keys(doc, ROOT_KEYS, "$")
    if not isinstance(doc["schema_version"], str):
        raise SchemaError("WRONG_TYPE", "$.schema_version")
    if doc["schema_version"] != SCHEMA_VERSION:
        raise SchemaError("SCHEMA_VERSION", "$.schema_version")
    # pass 1: shapes, types, ranges, id patterns, enums, cardinality
    for coll in ORDER:
        items = doc[coll]
        path = "$." + coll
        if not isinstance(items, list):
            raise SchemaError("WRONG_TYPE", path)
        lo, hi = CARDINALITY[coll]
        if not lo <= len(items) <= hi:
            raise SchemaError("CARDINALITY", path)
        names = tuple(f for f, _ in FIELDS[coll])
        for i, item in enumerate(items):
            ipath = "%s[%d]" % (path, i)
            if not isinstance(item, dict):
                raise SchemaError("WRONG_TYPE", ipath)
            _keys(item, names, ipath)
            for name, kind in FIELDS[coll]:
                _field(item[name], kind, "%s.%s" % (ipath, name))
    if not doc["cameras"] or not doc["doors"]:
        raise SchemaError("CARDINALITY_EMPTY_GLOBAL", "$.cameras" if not doc["cameras"] else "$.doors")
    # pass 2: unique ids per type
    index = {}
    for coll in ORDER:
        if coll == "flows":
            continue
        seen = {}
        for i, item in enumerate(doc[coll]):
            if item["id"] in seen:
                raise SchemaError("DUPLICATE_ID", "$.%s[%d].id" % (coll, i))
            seen[item["id"]] = item
        index[coll] = seen
    # pass 3: references exist, have the right type and belong to the same site
    for coll in ORDER:
        for i, item in enumerate(doc[coll]):
            ipath = "$.%s[%d]" % (coll, i)
            for name, kind in FIELDS[coll]:
                if kind[0] not in ("ref", "ref_or_null"):
                    continue
                value = item[name]
                if value is None:
                    continue
                target = index[COLLECTION_OF[kind[1]]].get(value)
                if target is None:
                    raise SchemaError("DANGLING_REFERENCE", "%s.%s" % (ipath, name))
                if kind[1] != "site" and target["site"] != item["site"]:
                    raise SchemaError("CROSS_SITE_REFERENCE", "%s.%s" % (ipath, name))
            if coll in ("cameras", "doors"):
                pool = index["license_pools"][item["license_pool"]]
                if pool["category"] != ("CAMERA" if coll == "cameras" else "DOOR"):
                    raise SchemaError("WRONG_TYPE_REFERENCE", "%s.license_pool" % ipath)
    # pass 4: identical duplicate flows are structurally invalid
    seen_flows = set()
    for i, f in enumerate(doc["flows"]):
        key = (f["site"], f["source_zone"], f["destination_zone"], f["decision"])
        if key in seen_flows:
            raise SchemaError("DUPLICATE_FLOW", "$.flows[%d]" % i)
        seen_flows.add(key)
    return doc


def _keys(obj, expected, path):
    for k in obj:
        if k not in expected:
            # report the position of the unknown key, not its text
            pos = list(obj).index(k)
            raise SchemaError("UNKNOWN_KEY", "%s{key %d}" % (path, pos))
    for k in expected:
        if k not in obj:
            raise SchemaError("MISSING_KEY", "%s.%s" % (path, k))


def _field(value, kind, path):
    t = kind[0]
    if t in ("id", "ref", "ref_or_null"):
        if value is None and t == "ref_or_null":
            return
        if not isinstance(value, str):
            raise SchemaError("WRONG_TYPE", path)
        if not value.isascii() or not ID_PATTERNS[kind[1]].fullmatch(value):
            raise SchemaError("BAD_ID_PATTERN", path)
    elif t == "int":
        if not _is_int(value):
            raise SchemaError("WRONG_TYPE", path)
        if not kind[1] <= value <= kind[2]:
            raise SchemaError("OUT_OF_RANGE", path)
    elif t == "bool":
        if type(value) is not bool:
            raise SchemaError("WRONG_TYPE", path)
    elif t == "enum":
        if not isinstance(value, str):
            raise SchemaError("WRONG_TYPE", path)
        if value not in kind[1]:
            raise SchemaError("BAD_ENUM", path)
