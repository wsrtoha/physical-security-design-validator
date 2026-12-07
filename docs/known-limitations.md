# Known limitations

Each limit is deliberate for this first version. Where a demonstration shows it, the check id is given.

1. **No coverage geometry.** The tool does not know where a camera points, what it sees or whether an area is covered.
2. **No door behavior.** Egress, locking modes and life-safety interaction are out of scope. Doors are counted for controller channels and licenses only.
3. **Declared flows are not network tests.** R06 checks that the declared policy contains an explicit ALLOW for each required pair. It does not test routing, firewalls or reachability.
4. **Flows to a standby recorder are not required** (L-1). If a standby sits in another zone, a camera has no declared path to it and R06 still passes.
5. **Extra ALLOW flows are not judged** (L-2). A broader policy than needed is listed as unused, never as a failure.
6. **One primary loss at a time** (L-3). A shared standby is checked against each primary separately. Two simultaneous losses that would overflow it still pass R16.
7. **Stream bytes only** (L-4). No allowance for file-system, index, audio, metadata or variable-bitrate overhead. A recorder filled exactly to its declared capacity passes.
8. **A pass is not an approval** (L-5). `PASS_FOR_MODELED_RULES` says the declared values are consistent under these rules. Every checklist item still needs human review.
9. **No cabling, switch-port or PoE port model.** Power is a sum of declared loads per group.
10. **No standards or code interpretation.** Thresholds are the design's own declared values.
11. **First structural error only.** An invalid input reports one violation; fixing it may reveal the next.
12. **Storage granularity.** The smallest storage excess the model can express is 20 bytes (see [assumptions.md](assumptions.md)).
13. **Input size caps cardinality in practice.** Every list at its maximum count at once does not fit in 64 KiB, even with the shortest values allowed (83,653 bytes). Cameras and doors alone do reach their maximums: 256 cameras and 128 doors with short values take 59,491 bytes.
14. **Python-level guards.** The tests show that the tool makes no socket or subprocess attempt and opens no file while evaluating. That is not an operating-system sandbox.
