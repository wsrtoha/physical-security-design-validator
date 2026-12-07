# Demonstration results

33 checks: 28 PASS, 5 LIMITATION, 0 FINDING, 0 FAIL.

| Check | Result | Title |
|---|---|---|
| D-01 | PASS | Clean office scenario passes every modeled rule |
| D-02 | PASS | Clean campus scenario passes every modeled rule |
| D-03 | PASS | Clean warehouse scenario passes every modeled rule |
| D-04 | PASS | Seeded fault campus_missing_standby is reported by R15 |
| D-05 | PASS | Seeded fault campus_self_standby is reported by R15 |
| D-06 | PASS | Seeded fault campus_small_standby is reported by R16 |
| D-07 | PASS | Seeded fault campus_standby_cycle is reported by R15 |
| D-08 | PASS | Seeded fault office_camera_in_recorder_zone is reported by R04, R06 |
| D-09 | PASS | Seeded fault office_camera_license_short is reported by R11 |
| D-10 | PASS | Seeded fault office_conflicting_flow is reported by R06, R17 |
| D-11 | PASS | Seeded fault office_denied_camera_flow is reported by R06 |
| D-12 | PASS | Seeded fault office_door_license_short is reported by R12 |
| D-13 | PASS | Seeded fault office_door_zone_mismatch is reported by R05 |
| D-14 | PASS | Seeded fault office_few_channels is reported by R09 |
| D-15 | PASS | Seeded fault office_long_retention is reported by R07 |
| D-16 | PASS | Seeded fault office_low_ingest is reported by R08 |
| D-17 | PASS | Seeded fault office_missing_camera_flow is reported by R06 |
| D-18 | PASS | Seeded fault office_power_short is reported by R13 |
| D-19 | PASS | Seeded fault office_runtime_short is reported by R14 |
| D-20 | PASS | Seeded fault office_small_controller is reported by R10 |
| D-21 | PASS | Seeded fault office_unrequired_standby is reported by R17 |
| D-22 | PASS | Seeded fault warehouse_combined is reported by R06, R07, R09, R13, R17 |
| D-23 | PASS | Invalid input (trailing comma) stops with a constant code and no calculation |
| D-24 | PASS | Invalid input (duplicate key) stops with a constant code and no calculation |
| D-25 | PASS | Invalid input (fraction in an integer field) stops with a constant code and no calculation |
| D-26 | PASS | Invalid input (dangling recorder reference) stops with a constant code and no calculation |
| D-27 | PASS | Invalid input (camera on a door license) stops with a constant code and no calculation |
| D-28 | PASS | Invalid input (no door anywhere) stops with a constant code and no calculation |
| L-1 | LIMITATION | Flows to a standby recorder are not required: a standby in its own zone, with no declared flow from the camera zone, still passes R06 |
| L-2 | LIMITATION | Extra ALLOW flows are not judged: a camera zone allowed to reach the management zone passes and is only listed as unused |
| L-3 | LIMITATION | A shared standby is checked for one primary loss at a time: two primaries whose combined load exceeds the standby's storage still pass R16 |
| L-4 | LIMITATION | Storage covers stream bytes only: a recorder filled exactly to capacity passes, with no allowance for file-system, index or variable-bitrate overhead |
| L-5 | LIMITATION | The result is a consistency check of declared values, not an approval: a clean design returns PASS_FOR_MODELED_RULES and every checklist item still requires human review |
