"""Seeded variants of the three fictional scenarios. Each function returns a new document.

Every variant is built from a clean fixture by a small, named change, so a test or demonstration can
state exactly which rule it expects to fail. All values are invented.
"""
import copy
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / ("%s.json" % name)).read_text())


def dump(doc):
    return json.dumps(doc).encode()


def _by_id(items, ident):
    return next(i for i in items if i["id"] == ident)


def with_change(name, fn):
    doc = copy.deepcopy(load(name))
    fn(doc)
    return doc


# --- seeded semantic faults (each targets one rule) ---

def office_camera_in_recorder_zone(d):        # R04 (and R06: the required flow becomes ZONE02>ZONE02)
    d["cameras"][0]["zone"] = "ZONE02"


def office_door_zone_mismatch(d):             # R05
    d["doors"][0]["zone"] = "ZONE04"


def office_missing_camera_flow(d):            # R06
    d["flows"] = [f for f in d["flows"] if f["source_zone"] != "ZONE01"]


def office_denied_camera_flow(d):             # R06
    d["flows"][0]["decision"] = "DENY"


def office_conflicting_flow(d):               # R06 and R17
    d["flows"].append({"site": "S01", "source_zone": "ZONE01", "destination_zone": "ZONE02", "decision": "DENY"})


def office_long_retention(d):                 # R07: 12 cameras x 30 days exceed 9 TB after reserve
    for c in d["cameras"]:
        c["retention_days"] = 30


def office_low_ingest(d):                     # R08
    d["recorders"][0]["ingest_kbps"] = 40000


def office_few_channels(d):                   # R09
    d["recorders"][0]["max_channels"] = 8


def office_small_controller(d):               # R10
    d["controllers"][0]["max_channels"] = 2


def office_camera_license_short(d):           # R11
    _by_id(d["license_pools"], "LIC01")["entitlement"] = 8


def office_door_license_short(d):             # R12
    _by_id(d["license_pools"], "LIC02")["entitlement"] = 2


def office_power_short(d):                    # R13
    _by_id(d["power_groups"], "PWR001")["usable_power_mW"] = 80000


def office_runtime_short(d):                  # R14
    _by_id(d["power_groups"], "PWR001")["usable_energy_mWh"] = 50000


def office_unrequired_standby(d):             # R17: standby declared although resilience is not required
    d["recorders"].append({"id": "REC002", "site": "S01", "zone": "ZONE02", "usable_MB": 10000000,
                           "storage_reserve_bp": 1000, "ingest_kbps": 100000, "max_channels": 16,
                           "resilience_required": False, "standby_recorder": None})
    d["recorders"][0]["standby_recorder"] = "REC002"


def campus_missing_standby(d):                # R15
    _by_id(d["recorders"], "REC001")["standby_recorder"] = None


def campus_self_standby(d):                   # R15
    _by_id(d["recorders"], "REC001")["standby_recorder"] = "REC001"


def campus_standby_cycle(d):                  # R15 (both directions declared; REC002 then also needs resilience)
    _by_id(d["recorders"], "REC002")["resilience_required"] = True
    _by_id(d["recorders"], "REC002")["standby_recorder"] = "REC001"


def campus_small_standby(d):                  # R16: standby cannot absorb the primary's load
    _by_id(d["recorders"], "REC002")["usable_MB"] = 20000000


def warehouse_combined(d):                    # R07, R09, R13 and R17 at once
    _by_id(d["recorders"], "REC001")["usable_MB"] = 10000000
    _by_id(d["recorders"], "REC001")["max_channels"] = 16
    _by_id(d["power_groups"], "PWR001")["usable_power_mW"] = 100000
    d["flows"].append({"site": "S01", "source_zone": "ZONE03", "destination_zone": "ZONE04", "decision": "DENY"})


SEMANTIC = {
    "office_camera_in_recorder_zone": ("office", office_camera_in_recorder_zone, {"R04", "R06"}),
    "office_door_zone_mismatch": ("office", office_door_zone_mismatch, {"R05"}),
    "office_missing_camera_flow": ("office", office_missing_camera_flow, {"R06"}),
    "office_denied_camera_flow": ("office", office_denied_camera_flow, {"R06"}),
    "office_conflicting_flow": ("office", office_conflicting_flow, {"R06", "R17"}),
    "office_long_retention": ("office", office_long_retention, {"R07"}),
    "office_low_ingest": ("office", office_low_ingest, {"R08"}),
    "office_few_channels": ("office", office_few_channels, {"R09"}),
    "office_small_controller": ("office", office_small_controller, {"R10"}),
    "office_camera_license_short": ("office", office_camera_license_short, {"R11"}),
    "office_door_license_short": ("office", office_door_license_short, {"R12"}),
    "office_power_short": ("office", office_power_short, {"R13"}),
    "office_runtime_short": ("office", office_runtime_short, {"R14"}),
    "office_unrequired_standby": ("office", office_unrequired_standby, {"R17"}),
    "campus_missing_standby": ("campus", campus_missing_standby, {"R15"}),
    "campus_self_standby": ("campus", campus_self_standby, {"R15"}),
    "campus_standby_cycle": ("campus", campus_standby_cycle, {"R15"}),
    "campus_small_standby": ("campus", campus_small_standby, {"R16"}),
    "warehouse_combined": ("warehouse", warehouse_combined, {"R06", "R07", "R09", "R13", "R17"}),
}


def semantic(name):
    base, fn, expected = SEMANTIC[name]
    return with_change(base, fn), expected
