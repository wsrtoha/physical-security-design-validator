# Evidence provenance

## What is invented

Every fixture value was authored for this repository. The three scenarios – an office, a two-site campus and a warehouse – use round counts and retention periods (12 or 20 cameras, 14 or 30 days) and invented capacities, loads and entitlements. No value comes from a real site, product data sheet or deployment record. Ids are fixed patterns such as `CAM001` and `ZONE01`; the schema has no field for a name, address, location, vendor or network address.

## Who did what

- Requirements, acceptance scenarios and scope: the author, with an engineering specification drafted by a second AI provider.
- Implementation, fixtures, tests and documentation: AI-assisted (Claude).
- Review: a second AI provider reviews the exact archive before any release. These reviews are not human audits.

## How results were produced

Tests and demonstrations run from the archive as delivered, on CPython 3.11, 3.12 and 3.13, and once more as an unprivileged user without network. The committed files in `demo/results/` are produced by `demo/run_demos.py` and compared byte for byte in CI. Expected numbers in the tests are hand-derived literals ([calculations.md](calculations.md)) plus an exact-fraction recomputation that does not use the validator's own functions.
