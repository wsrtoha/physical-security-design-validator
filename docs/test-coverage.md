# Test coverage

## Acceptance groups

`tests/test_psdv.py` holds 53 tests in the acceptance groups A01-A24. A01 has a second class for numeric operands and A03 one for the contract files. Counts below are tests, not groups.

| Group | What it shows | Tests |
|---|---|---|
| A01 | Clean office, campus and warehouse designs pass; every figure matches the hand-derived literals and an exact-fraction recomputation; passing and failing capacity checks carry numeric operands that match the literals | 7 |
| A02 | Invalid bytes and JSON syntax; 300 random documents parse exactly as the standard library parses them | 2 |
| A03 | Duplicate, unknown and missing keys, nested included; schema file, examples and parser agree | 3 |
| A04 | Booleans, negative, oversized, fractional, exponent and non-finite numbers; largest declared values | 3 |
| A05 | Input size, depth, node, string and digit limits; cardinality; 256 cameras and 128 doors fit the input limit while every list at its maximum does not; a wide-value stress fixture stays within the 281,600-byte output bound; the widest operands stay within the per-rule metadata bound; an exceeded bound returns INCOMPLETE without rule results | 7 |
| A06 | Duplicate and malformed ids, including non-ASCII digits; duplicated flow entries | 2 |
| A07 | Dangling, wrong-type and cross-site references (standby and flows included); no calculation after a structural error | 2 |
| A08 | Missing, denied and conflicting flows; the reverse direction is never implied; extra flows are only listed as unused | 3 |
| A09 | Wrong zone roles for cameras, doors and management zones | 1 |
| A10 | Units, whole-byte results, duty cycle 0 and 10,000 | 1 |
| A11 | Storage exactly at capacity, one MB below, and the smallest expressible excess (20 bytes) | 2 |
| A12 | Ingest counts the full nominal bitrate, not the duty-cycle average | 1 |
| A13 | Recorder and controller channels exactly at and one over capacity | 1 |
| A14 | License limits; sites counted independently | 1 |
| A15 | Power budget exactly at the reserve and one mW beyond | 1 |
| A16 | Runtime exactly at target and one unit short; zero energy; zero target; zero load | 1 |
| A17 | Missing, self-referencing and chained standby; unrequired standby | 1 |
| A18 | Standby holds its own load plus the failed primary; a shared standby is checked one primary at a time | 2 |
| A19 | Combined faults: stable order, sorted unique references, no false pass, every seeded variant | 1 |
| A20 | Every failure blocks a checklist item; nothing is marked complete; no approval wording | 1 |
| A21 | No input echo (sentinel in ids, references, keys and truncated input); evaluation opens no file; demo runner refuses non-empty and symlinked directories and never overwrites | 3 |
| A22 | Repeated and concurrent (threaded) evaluations are identical; module state is unchanged; exit codes 0, 1, 2, 3 and 64; the command line reads at most the limit plus one byte | 3 |
| A23 | Guard positive controls; zero socket or subprocess attempts across all inputs; the library imports no process or network module and calls no eval, exec or open | 3 |
| A24 | Privacy scan self-test (positive controls, extensionless file) and a clean tree | 1 |

The credential gate (`tests/credential_gate.py`, detect-secrets 1.5.0) runs separately in two modes: default filters, and all 12 default filters disabled against its own reviewed baseline. Its self-test includes positive controls in an ordinary and an extensionless file.

## Demonstrations

`demo/run_demos.py` runs 33 checks: 28 PASS and 5 documented LIMITATION (L-1 to L-5, see [known-limitations.md](known-limitations.md)), 0 FINDING, 0 FAIL. They cover the three clean scenarios, 19 seeded faults with their expected rules and exit codes, and six invalid inputs. Results are written to an empty directory and compared byte for byte with `demo/results/` in CI.

## How the results were produced

Every run starts from the archive as delivered, extracted into a clean directory. Tests run on CPython 3.11, 3.12 and 3.13 with `-I` and every ResourceWarning shown. The demonstrations are compared byte for byte with the committed results. One more run happens as an unprivileged user in a network namespace with no interface but loopback. No performance timing is asserted; work is bounded by the input limits, and CI jobs have a 10-minute timeout as containment only.
