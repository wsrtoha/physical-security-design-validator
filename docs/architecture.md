# Architecture

## Pipeline

1. **Read.** The command line reads at most 65,537 bytes from stdin and passes them on. Anything larger is refused as `INPUT_TOO_LARGE` before decoding.
2. **Parse** (`psdv/strictjson.py`). An iterative parser with an explicit stack, so nesting depth cannot exhaust the interpreter. It accepts objects, arrays, strings, integers, `true`, `false` and `null`. It refuses invalid UTF-8, lone surrogates, control characters in strings, duplicate keys, fractions, exponents, leading zeros, NaN, Infinity and trailing content. Limits: depth 12, 8,192 nodes (keys included), 64 UTF-8 bytes per string, 13 digits per number.
3. **Structural checks** (`psdv/schema.py`, rules R01-R03). The checker requires exact root and entity keys, list lengths, integer ranges (booleans are not integers), id patterns, enums and unique ids per type. References must exist, have the right type and belong to the same site, and each license pool must match its category. The input needs at least one camera and one door, and no flow entry may repeat. The first violation in document order stops the run with `INVALID`.
4. **Rules** (`psdv/rules.py`, R04-R17). Integer arithmetic only. Each rule records a status, the sorted references of failing entities, counts, and numeric operands for every evaluated entity, passing or failing.
5. **Report** (`psdv/report.py`). Adds R01-R03 as passed, derives the checklist and R18, sets the global status, checks every output bound and serializes compact, sorted JSON.

`psdv/api.py` joins these steps into one function, `evaluate(bytes) -> dict`. It keeps no state and opens no file.

## Statuses

Rule level: `PASS`, `FAIL`, `NOT_APPLICABLE` (nothing to evaluate, for example a power group with no load) and `NOT_EVALUATED` (a prerequisite failed, for example R16 for a primary whose standby failed R15).

Global: `INVALID` for any structural error; otherwise `FAIL` if any rule fails, `INCOMPLETE` if a rule could not be evaluated or an output bound was reached, else `PASS_FOR_MODELED_RULES`. The tool never reports a design as secure, compliant, approved or ready for installation.

## Unused declarations

Sites with no camera or door, zones no device uses, pools and power groups with nothing assigned, recorders that are neither assigned nor a standby, controllers without doors, and flows that no rule requires are listed under `unused`. They never change the global status.

## Output bounds

A result holds at most 18 rule records. Each record has at most 640 references of at most 16 bytes each (delimiter included) and at most 4,096 bytes of other metadata. The checklist has at most 18 items of at most 512 bytes, the unused list at most 640 references, and the envelope at most 4,096 bytes. In total at most 18 x (640 x 16 + 4,096) + 18 x 512 + 640 x 16 + 4,096 = 281,600 bytes. If any bound is exceeded, the result is `INCOMPLETE` with a constant reason and no rule results, so a cut-off list can never read as a pass. A stress fixture with wide values (8 sites, 192 cameras, 128 doors, every capacity check failing) produces about 20 KB. With every numeric operand at its widest (32 recorders and 32 power groups), no rule's metadata exceeds 4,096 bytes.

## Checklist

| Item | Evidence type | Rules |
|---|---|---|
| CL01 | DESIGN_REVIEW | R01-R03 |
| CL02 | DESIGN_REVIEW | R04, R05 |
| CL03 | POLICY_REVIEW | R06, R17 |
| CL04 | CAPACITY_VERIFICATION | R07 |
| CL05 | CAPACITY_VERIFICATION | R08, R09 |
| CL06 | CAPACITY_VERIFICATION | R10 |
| CL07 | LICENSE_REVIEW | R11, R12 |
| CL08 | POWER_REVIEW | R13, R14 |
| CL09 | RESILIENCE_REVIEW | R15, R16 |

An item is `BLOCKED_BY_FINDING` when a mapped rule fails or was not evaluated, `NOT_APPLICABLE` when every mapped rule is, and `REVIEW_REQUIRED` otherwise. No calculation can complete an item.
