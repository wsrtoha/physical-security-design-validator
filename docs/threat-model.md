# Threat model

The asset is the integrity of a result. A report must never show a pass that the declared values do not support, and the tool must not become a way to leak data or act on anything. This model covers the tool itself, not any physical system.

| Threat | Control | Test | Residual risk |
|---|---|---|---|
| Oversized or deeply nested input exhausts memory or the stack | Size checked before decoding; iterative parser; depth, node, string and digit limits | A05 | A caller can still run many processes |
| Malformed input causes a silent partial result | Strict parser; structural stage stops the run with `INVALID` before any calculation | A02-A07 | None known |
| Error messages leak input content | Constant codes and schema paths built from field names and indexes only | A21 | None known |
| Rounding hides an overload | Demand rounded up, capacity rounded down, integer arithmetic only | A10, A11, A15, A16 | Model granularity (20 bytes) |
| A truncated report reads as a pass | Every output bound checked; overflow returns `INCOMPLETE` with no rule results | A05 | None known |
| A failing rule is not reflected in the review checklist | R18 checks that every failing or unevaluated rule blocks an item | A20 | None known |
| The tool opens files, sockets or processes | No such imports in the library; evaluation opens no file; guarded runs count zero attempts | A21, A23 | Python-level tripwire only |
| The demonstration runner overwrites unrelated files | Empty-directory check, symlink refusal, exclusive file creation, cleanup of its own files only | A21 | A race with another local process |
| Real site details enter the repository | No free-text field exists in the schema; privacy scan of every tracked file; invented, rounded fixture values | A24 | Depends on review before release |
| A result is mistaken for approval | Statuses and checklist never claim approval or completion; README scope statement | A20 | Reader judgment |

Out of scope: attacks on real security systems, product weaknesses and operational procedures. The tool contains none of these.
