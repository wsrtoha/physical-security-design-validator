# Physical Security Design Validator (fictional planning model)

[![ci](https://github.com/wsrtoha/physical-security-design-validator/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/wsrtoha/physical-security-design-validator/actions/workflows/ci.yml?query=branch%3Amain)

A small, offline tool for one question: **do the declared numbers in an electronic security design add up?** It reads a fictional multi-site design with cameras, recorders, door controllers, power groups, zones, flows and license pools. Then it checks storage, ingest, channels, licenses, power, backup runtime and standby recorders against the values the design itself declares. It reports what fails, by how much, and which review items a person still has to complete.

It runs on the Python 3.11+ standard library. No network, no device connections, no model, no database, no configuration changes.

> **Scope and maturity.** This is a reference implementation of a fictional planning model, tested on invented designs. It is not a design tool of record, not an installation guide and not a compliance check. It does not model camera coverage, door egress behavior, cabling or vendor products, and it never calls a design secure, approved or ready to install. A clean result means only that the declared values are consistent under the rules below. Every checklist item still needs review by a qualified person.

## Example in action

The demonstrations validate three clean fictional designs, a set of designs with one seeded fault each, and invalid input. They run offline:

```
python3 demo/run_demos.py demo-results
```

Excerpt (rows D-01, D-04, D-23, L-5) from the committed [`demo/results/summary.md`](demo/results/summary.md):

| Check | Result | Title |
|---|---|---|
| D-01 | PASS | Clean office scenario passes every modeled rule |
| D-04 | PASS | Seeded fault campus_missing_standby is reported by R15 |
| D-23 | PASS | Invalid input (trailing comma) stops with a constant code and no calculation |
| L-5 | LIMITATION | The result is a consistency check of declared values, not an approval: a clean design returns PASS_FOR_MODELED_RULES and every checklist item still requires human review |

Full run: 33 checks, 28 PASS, 5 documented LIMITATION, 0 FINDING, 0 FAIL.

## Architecture

```mermaid
flowchart TD
  IN[/"design JSON on stdin<br/>(untrusted, max 64 KiB)"/] --> P[bounded parser<br/>size, depth, nodes, strings, integers]
  P -- violation --> INV[INVALID<br/>constant code + schema path]
  P --> S[structural checks R01-R03<br/>keys, ranges, ids, same-site references]
  S -- violation --> INV
  S --> C[capacity and policy rules R04-R17<br/>integer arithmetic]
  C --> F[sorted findings<br/>bounded references and operands]
  F --> K[review checklist R18<br/>never marks an item complete]
  K --> B{output bounds}
  B -- exceeded --> INC[INCOMPLETE]
  B -- within --> OUT[/"result JSON on stdout<br/>PASS_FOR_MODELED_RULES or FAIL"/]
```

Source: [`architecture/components.mmd`](architecture/components.mmd).

## What it checks

| Rules | What | How |
|---|---|---|
| R01-R03 | Structure | Exact keys, integer ranges, fixed id patterns, unique ids, references of the right type within the same site. Any violation makes the whole input INVALID and nothing is calculated. |
| R04, R05 | Zone roles | Cameras sit in CAMERA zones and recorders in RECORDER zones. Controllers sit in CONTROLLER zones with a MANAGEMENT zone, and each door is in its controller's zone. |
| R06, R17 | Declared flow policy | Every camera zone to recorder zone pair and every controller zone to management zone pair needs an explicit ALLOW. Nothing is implied, not even the reverse direction. Opposing decisions for one pair are a contradiction. |
| R07-R09 | Recorders | Retention storage after the reserve, ingest at the full nominal bitrate, and one channel per camera. |
| R10-R12 | Controllers and licenses | One controller channel per door; cameras and doors counted against licenses of the matching category. |
| R13, R14 | Power | Summed device loads against the budget after the reserve, and backup runtime against the declared target. |
| R15, R16 | Standby recorders | A required standby must exist and must not itself declare a standby. The standby must hold its own load plus one failed primary's full load, one primary loss at a time. |
| R18 | Checklist | Every failing rule blocks at least one review item; no item is ever marked complete by a calculation. |

The formulas, units and rounding are in [docs/assumptions.md](docs/assumptions.md), with worked numbers in [docs/calculations.md](docs/calculations.md).

## Run it

```
python3 -m unittest discover -s tests -v                    # acceptance tests A01-A24
python3 demo/run_demos.py demo-results                      # deterministic demonstrations into an empty directory
python3 -m psdv validate < fixtures/office.json             # one result as JSON
python3 -m psdv validate --format markdown < fixtures/campus.json
```

Exit codes: 0 `PASS_FOR_MODELED_RULES`, 1 `FAIL`, 2 `INCOMPLETE`, 3 `INVALID`, 64 usage error.

## Validation evidence

The candidate passes 53 tests covering acceptance groups A01-A24, and 33 demonstration checks (28 PASS, 5 documented LIMITATION, 0 FINDING, 0 FAIL). Both run on CPython 3.11, 3.12 and 3.13, including a run as an unprivileged user without network. Expected numbers come from literal values computed by hand and from a separate exact-fraction cross-check. Negative cases assert both the status and the absence of unsafe effects: no input echo, no file access during evaluation, no socket or subprocess attempt. A second AI provider reviews the exact archive before any release. See [docs/test-coverage.md](docs/test-coverage.md).

## What it does not do

No camera coverage geometry, door egress or locking behavior, cabling or PoE port modeling, standards or code interpretation, vendor formats, real network testing, or any action on a device. The full list, each with a demonstration where possible: [docs/known-limitations.md](docs/known-limitations.md).

## Documents

- [docs/architecture.md](docs/architecture.md) – pipeline, statuses, output bounds
- [docs/assumptions.md](docs/assumptions.md) – units, formulas, rounding, interpretation choices
- [docs/calculations.md](docs/calculations.md) – worked numbers for the three scenarios
- [docs/threat-model.md](docs/threat-model.md) – threats to the tool itself, controls, residual risk
- [docs/known-limitations.md](docs/known-limitations.md)
- [docs/test-coverage.md](docs/test-coverage.md) – acceptance groups, demonstrations, how results were produced
- [docs/evidence-provenance.md](docs/evidence-provenance.md) – what is invented and who did what
- [docs/review-history.md](docs/review-history.md)
- [contracts/](contracts/) – input schema, an example design and its result

## Authorship

Architecture, requirements and acceptance scenarios: the author, drawing on a background in electronic security systems engineering, with an engineering specification drafted by a second AI provider. Implementation: AI-assisted (Claude). Review: a second AI provider (ChatGPT) reviews the exact archive before any release.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE).
