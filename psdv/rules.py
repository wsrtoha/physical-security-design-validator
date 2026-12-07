"""Semantic rules R04 to R18 on a structurally valid design.

All arithmetic is on Python integers. Demand is rounded up and capacity rounded down, so a rounding
step can only make a check stricter. Each rule returns a RuleResult with a status, the sorted entity
references it concerns, and bounded numeric operands in documented units.
"""

from dataclasses import dataclass, field

PASS = "PASS"
FAIL = "FAIL"
NOT_APPLICABLE = "NOT_APPLICABLE"
NOT_EVALUATED = "NOT_EVALUATED"

BP = 10000  # basis points in one whole
BYTES_PER_MB = 1000000  # decimal megabyte
SECONDS_PER_DAY = 86400

TITLES = {
    "R01": "Strict schema and cardinality",
    "R02": "Unique identifiers and correct references",
    "R03": "Site ownership and complete assignment",
    "R04": "Camera and recorder zone roles",
    "R05": "Controller, management and door zone roles",
    "R06": "Declared flows for required zone pairs",
    "R07": "Retention storage capacity",
    "R08": "Recorder ingest capacity",
    "R09": "Recorder channel allocation",
    "R10": "Door controller channel capacity",
    "R11": "Camera license counts",
    "R12": "Door license counts",
    "R13": "Modeled power budget",
    "R14": "Backup runtime",
    "R15": "Required standby presence and independence",
    "R16": "Single-primary loss capacity on the standby",
    "R17": "Contradictory declarations",
    "R18": "Checklist derivation and traceability",
}

UNITS = {"R07": "bytes", "R08": "kbps", "R09": "channels", "R10": "channels", "R11": "licenses",
         "R12": "licenses", "R13": "mW", "R14": "minutes"}


@dataclass
class RuleResult:
    rule: str
    status: str
    affected: list = field(default_factory=list)   # entity references that fail (complete)
    evaluated: int = 0                               # entities the rule evaluated
    failed: int = 0
    not_applicable: int = 0
    not_evaluated: int = 0
    operands: list = field(default_factory=list)    # one record per evaluated entity, passing or failing


def ceil_div(a, b):
    return -((-a) // b)


def camera_bytes(cam):
    """Expected recorded bytes for one camera over its retention period, rounded up."""
    num = cam["bitrate_kbps"] * 1000 * SECONDS_PER_DAY * cam["retention_days"] * cam["duty_bp"]
    return ceil_div(num, 8 * BP)


def storage_capacity(rec):
    """Usable bytes after the storage reserve, rounded down."""
    return rec["usable_MB"] * BYTES_PER_MB * (BP - rec["storage_reserve_bp"]) // BP


def power_budget(group):
    return group["usable_power_mW"] * (BP - group["power_reserve_bp"]) // BP


def runtime_minutes(group, load_mw):
    return group["usable_energy_mWh"] * group["efficiency_bp"] * 60 // (BP * load_mw)


def flow_ref(src, dst):
    return "%s>%s" % (src, dst)


def _status(failed, evaluated, not_evaluated=0):
    if failed:
        return FAIL
    if not_evaluated:
        return NOT_EVALUATED
    if evaluated:
        return PASS
    return NOT_APPLICABLE


def evaluate_rules(doc):
    """Run R04-R17 and return (results by rule id, unused references, derived maps)."""
    zones = {z["id"]: z for z in doc["zones"]}
    recorders = {r["id"]: r for r in doc["recorders"]}
    controllers = {c["id"]: c for c in doc["controllers"]}
    cams_by_rec = {}
    for cam in doc["cameras"]:
        cams_by_rec.setdefault(cam["recorder"], []).append(cam)
    doors_by_ctl = {}
    for door in doc["doors"]:
        doors_by_ctl.setdefault(door["controller"], []).append(door)
    out = {}

    # R04: camera zones are CAMERA; recorder zones are RECORDER
    bad = set()
    for cam in doc["cameras"]:
        if zones[cam["zone"]]["role"] != "CAMERA":
            bad.add(cam["id"])
    for rec in doc["recorders"]:
        if zones[rec["zone"]]["role"] != "RECORDER":
            bad.add(rec["id"])
    n = len(doc["cameras"]) + len(doc["recorders"])
    out["R04"] = RuleResult("R04", _status(len(bad), n), sorted(bad), n, len(bad))

    # R05: controller zone CONTROLLER, management zone MANAGEMENT, door zone equals controller zone
    bad = set()
    for ctl in doc["controllers"]:
        if zones[ctl["zone"]]["role"] != "CONTROLLER" or zones[ctl["management_zone"]]["role"] != "MANAGEMENT":
            bad.add(ctl["id"])
    for door in doc["doors"]:
        if door["zone"] != controllers[door["controller"]]["zone"]:
            bad.add(door["id"])
    n = len(doc["controllers"]) + len(doc["doors"])
    out["R05"] = RuleResult("R05", _status(len(bad), n), sorted(bad), n, len(bad))

    # Flow table per site: (src, dst) -> set of decisions
    decisions = {}
    for f in doc["flows"]:
        decisions.setdefault((f["site"], f["source_zone"], f["destination_zone"]), set()).add(f["decision"])

    # R06: explicit ALLOW for every assigned camera->recorder zone pair and controller->management pair
    required = set()
    for cam in doc["cameras"]:
        required.add((cam["site"], cam["zone"], recorders[cam["recorder"]]["zone"]))
    for ctl in doc["controllers"]:
        required.add((ctl["site"], ctl["zone"], ctl["management_zone"]))
    bad = set()
    for key in required:
        if decisions.get(key) != {"ALLOW"}:
            bad.add(flow_ref(key[1], key[2]))
    out["R06"] = RuleResult("R06", _status(len(bad), len(required)), sorted(bad), len(required), len(bad))

    # R07 storage, R08 ingest, R09 channels per recorder (primary allocation only)
    r07 = RuleResult("R07", NOT_APPLICABLE)
    r08 = RuleResult("R08", NOT_APPLICABLE)
    r09 = RuleResult("R09", NOT_APPLICABLE)
    alloc = {}
    for rid in sorted(recorders):
        rec = recorders[rid]
        cams = cams_by_rec.get(rid, [])
        demand_b = sum(camera_bytes(c) for c in cams)
        demand_k = sum(c["bitrate_kbps"] for c in cams)
        demand_c = len(cams)
        alloc[rid] = (demand_b, demand_k, demand_c)
        if not cams:
            for r in (r07, r08, r09):
                r.not_applicable += 1
            continue
        for r, d, cap in ((r07, demand_b, storage_capacity(rec)), (r08, demand_k, rec["ingest_kbps"]),
                          (r09, demand_c, rec["max_channels"])):
            r.evaluated += 1
            r.operands.append({"e": rid, "demand": d, "capacity": cap, "margin": cap - d})
            if d > cap:
                r.failed += 1
                r.affected.append(rid)
    for r in (r07, r08, r09):
        r.status = _status(r.failed, r.evaluated)
        out[r.rule] = r

    # R10 door controller channels
    r10 = RuleResult("R10", NOT_APPLICABLE)
    for cid in sorted(controllers):
        doors = doors_by_ctl.get(cid, [])
        if not doors:
            r10.not_applicable += 1
            continue
        r10.evaluated += 1
        cap = controllers[cid]["max_channels"]
        r10.operands.append({"e": cid, "demand": len(doors), "capacity": cap, "margin": cap - len(doors)})
        if len(doors) > cap:
            r10.failed += 1
            r10.affected.append(cid)
    r10.status = _status(r10.failed, r10.evaluated)
    out["R10"] = r10

    # R11 camera licenses, R12 door licenses
    for rule, cat, items in (("R11", "CAMERA", doc["cameras"]), ("R12", "DOOR", doc["doors"])):
        r = RuleResult(rule, NOT_APPLICABLE)
        use = {}
        for it in items:
            use[it["license_pool"]] = use.get(it["license_pool"], 0) + 1
        for pool in sorted(doc["license_pools"], key=lambda p: p["id"]):
            if pool["category"] != cat:
                continue
            if pool["id"] not in use:
                r.not_applicable += 1
                continue
            r.evaluated += 1
            d = use[pool["id"]]
            r.operands.append({"e": pool["id"], "demand": d, "capacity": pool["entitlement"],
                               "margin": pool["entitlement"] - d})
            if d > pool["entitlement"]:
                r.failed += 1
                r.affected.append(pool["id"])
        r.status = _status(r.failed, r.evaluated)
        out[rule] = r

    # R13 power budget, R14 backup runtime per power group
    load = {}
    for it in doc["cameras"] + doc["controllers"]:
        load[it["power_group"]] = load.get(it["power_group"], 0) + it["load_mW"]
    r13 = RuleResult("R13", NOT_APPLICABLE)
    r14 = RuleResult("R14", NOT_APPLICABLE)
    for group in sorted(doc["power_groups"], key=lambda g: g["id"]):
        gid = group["id"]
        mw = load.get(gid, 0)
        if mw == 0:
            r13.not_applicable += 1
            r14.not_applicable += 1
            continue
        r13.evaluated += 1
        cap = power_budget(group)
        r13.operands.append({"e": gid, "demand": mw, "capacity": cap, "margin": cap - mw})
        if mw > cap:
            r13.failed += 1
            r13.affected.append(gid)
        if group["target_runtime_min"] == 0:
            r14.not_applicable += 1
            continue
        r14.evaluated += 1
        rt = runtime_minutes(group, mw)
        # for runtime the requirement is the target and the capacity is the computed runtime
        r14.operands.append({"e": gid, "demand": group["target_runtime_min"], "capacity": rt,
                             "margin": rt - group["target_runtime_min"]})
        if rt < group["target_runtime_min"]:
            r14.failed += 1
            r14.affected.append(gid)
    for r in (r13, r14):
        r.status = _status(r.failed, r.evaluated)
        out[r.rule] = r

    # R15 standby presence and independence; R17 collects unrequired standby declarations
    r15 = RuleResult("R15", NOT_APPLICABLE)
    unrequired = []
    valid_pairs = []  # (primary, standby) that passed R15
    for rid in sorted(recorders):
        rec = recorders[rid]
        sb = rec["standby_recorder"]
        if not rec["resilience_required"]:
            if sb is not None:
                unrequired.append(rid)
            else:
                r15.not_applicable += 1
            continue
        r15.evaluated += 1
        if sb is None or sb == rid or recorders[sb]["standby_recorder"] is not None:
            # missing, self-reference, or a chain (which includes every cycle)
            r15.failed += 1
            r15.affected.append(rid)
            continue
        valid_pairs.append((rid, sb))
    r15.status = _status(r15.failed, r15.evaluated)
    out["R15"] = r15

    # R16 single-primary loss: standby own allocation + failed primary allocation, one loss at a time
    r16 = RuleResult("R16", NOT_APPLICABLE)
    worst = {}
    for rid in sorted(recorders):
        rec = recorders[rid]
        if not rec["resilience_required"]:
            continue
        if (rid, rec["standby_recorder"]) not in valid_pairs:
            r16.not_evaluated += 1
            continue
        sb = rec["standby_recorder"]
        stb = recorders[sb]
        pb, pk, pc = alloc[rid]
        sbb, sbk, sbc = alloc[sb]
        r16.evaluated += 1
        failed_here = False
        for res, d, cap in (("storage_bytes", sbb + pb, storage_capacity(stb)),
                            ("ingest_kbps", sbk + pk, stb["ingest_kbps"]),
                            ("channels", sbc + pc, stb["max_channels"])):
            m = cap - d
            cur = worst.get(res)
            if cur is None or m < cur["margin"]:  # primaries visited in id order: ties keep the lowest id
                worst[res] = {"resource": res, "primary": rid, "standby": sb, "demand": d,
                              "capacity": cap, "margin": m}
            if d > cap:
                failed_here = True
        if failed_here:
            r16.failed += 1
            r16.affected.append(rid)
    r16.operands = [worst[k] for k in sorted(worst)]
    r16.status = _status(r16.failed, r16.evaluated, r16.not_evaluated)
    out["R16"] = r16

    # R17 contradictions: opposing decisions for one directed pair; standby declared without resilience
    conflicts = sorted({flow_ref(k[1], k[2]) for k, v in decisions.items() if len(v) > 1})
    affected17 = sorted(set(conflicts) | set(unrequired))
    n17 = len(decisions) + sum(1 for r in recorders.values() if not r["resilience_required"])
    out["R17"] = RuleResult("R17", _status(len(affected17), n17), affected17, n17, len(affected17))

    unused = _unused(doc, required, cams_by_rec, doors_by_ctl, load, recorders)
    return out, unused


def _unused(doc, required_flows, cams_by_rec, doors_by_ctl, load, recorders):
    """Declarations nothing refers to. Reported separately; they never change the global status."""
    used_zones = set()
    for it in doc["cameras"] + doc["doors"] + doc["recorders"]:
        used_zones.add(it["zone"])
    for ctl in doc["controllers"]:
        used_zones.add(ctl["zone"])
        used_zones.add(ctl["management_zone"])
    used_pools = {it["license_pool"] for it in doc["cameras"] + doc["doors"]}
    standbys = {r["standby_recorder"] for r in recorders.values() if r["standby_recorder"]}
    sites_used = {it["site"] for it in doc["cameras"] + doc["doors"]}
    refs = set()
    refs |= {s["id"] for s in doc["sites"] if s["id"] not in sites_used}
    refs |= {z["id"] for z in doc["zones"] if z["id"] not in used_zones}
    refs |= {p["id"] for p in doc["license_pools"] if p["id"] not in used_pools}
    refs |= {g["id"] for g in doc["power_groups"] if load.get(g["id"], 0) == 0}
    refs |= {r for r in recorders if r not in cams_by_rec and r not in standbys}
    refs |= {c["id"] for c in doc["controllers"] if c["id"] not in doors_by_ctl}
    req = {(s, a, b) for s, a, b in required_flows}
    refs |= {flow_ref(f["source_zone"], f["destination_zone"]) for f in doc["flows"]
             if (f["site"], f["source_zone"], f["destination_zone"]) not in req}
    return sorted(refs)
