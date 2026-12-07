# Assumptions, units and formulas

All values are invented planning assumptions, not standards or recommended installation values.

## Units

- Bitrate and ingest: kbit/s, with 1 kbit = 1,000 bits.
- Storage: decimal megabytes in the input (1 MB = 1,000,000 bytes); bytes in results.
- Duty cycle and reserves: basis points (10,000 bp = 100 %).
- Power: mW; energy: mWh; runtime: whole minutes.
- Channels and licenses: counts. One camera uses one recorder channel and one camera license; one door uses one controller channel and one door license.

## Formulas

- Recorded bytes per camera = ceil(bitrate_kbps x 1000 x 86400 x retention_days x duty_bp / (8 x 10000)).
  Every valid input gives a whole number here (1,080 bytes per kbps-day-bp), so the rounding step never changes a result.
- Storage capacity = floor(usable_MB x 1,000,000 x (10000 - storage_reserve_bp) / 10000). Demand must not exceed it.
- Ingest demand = sum of nominal bitrates on the recorder. The duty cycle does not reduce it. No reserve applies to ingest or channels.
- Power demand = sum of camera and controller loads on the group. Budget = floor(usable_power_mW x (10000 - power_reserve_bp) / 10000).
- Backup runtime = floor(usable_energy_mWh x efficiency_bp x 60 / (10000 x demand_mW)). A group with zero load or a zero target is not applicable. Zero energy with a positive load fails a positive target.
- Standby check: for each primary with a valid standby, the standby must hold its own allocation plus the primary's whole allocation (storage, ingest, channels), with the standby's own reserve. Primaries are checked one at a time; a shared standby is never charged for two failures at once. The worst margin per resource is reported, ties going to the lowest primary id.

Because demand moves in steps of 1,080 bytes and capacity in steps of 100 bytes, the smallest storage excess the model can express is 20 bytes, not one.

## Interpretation choices

These follow the specification and three clarifications accepted before the build:

1. **Flow references.** Flows have no id. A flow is referenced as `ZONEaa>ZONEbb`; zone ids are unique across sites, so the pair is unambiguous.
2. **No camera or no door at all.** Input without any camera, or without any door, is `INVALID` with code `CARDINALITY_EMPTY_GLOBAL`. A site without cameras or doors is valid and listed as unused.
3. **License category mismatch.** A camera that points to a door license pool, or the reverse, is a wrong-type reference and makes the input `INVALID`.
4. **Zone roles are checked for every declared camera, recorder and controller**, not only assigned ones.
5. **Standby independence.** Missing, self-referencing and chained standby declarations (a standby that declares its own standby, which covers every cycle) fail R15. A standby declared on a recorder that does not require resilience is a contradiction under R17.
6. **Structural errors** report the first violation in document order only.
7. **Overhead** for file systems, indexes, audio, metadata and variable bitrate is not modeled. Usable capacity is a declared figure after any redundancy.
