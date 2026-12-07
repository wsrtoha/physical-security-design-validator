# Review history

## v0.1.1

A second AI provider reviewed v0.1.0 and reported two findings. Both were reproduced on the unmodified v0.1.0 archive with the reviewer's own inputs before any fix.

1. **F-01: wrong claim about the input limit.** The documentation said the largest fixture that fits 64 KiB holds 192 of the 256 allowed cameras. That figure came from one stress fixture with wide values. With short values, 256 cameras and 128 doors take 59,491 bytes and are accepted. The documentation now states what holds: every list at its maximum at once does not fit (83,653 bytes even with the shortest values), cameras and doors alone do. New tests pin both facts. They also pass on v0.1.0, because the defect was in the text, not the code.
2. **F-02: no numbers for passing checks.** Capacity, license, power and runtime rules (R07-R14) reported operands only for failures, while the specification asks for numeric operands and margins. Each evaluated entity now has an operand record, passing or failing. Failure references and statuses are unchanged. New tests check that passing checks carry operands and that those operands match the hand-derived literals. Two more confirm that failure references are unchanged and that the widest operands stay within the 4,096-byte metadata bound. These tests fail on v0.1.0.

## v0.1.0 (first candidate)

No external review yet. Defects the builder found in its own work before delivery:

1. **Wrong hand calculation in a test.** An early unit test expected 2 bytes for one kbps over one day at one basis point of duty. The correct figure is 1,080 bytes. The test was corrected, and the documentation now states that the formula always yields whole bytes.
2. **Impossible boundary test.** A test tried to show a one-byte storage excess. Demand moves in steps of 1,080 bytes and capacity in steps of 100, so the smallest expressible excess is 20 bytes. The test now checks exactly-at and 20-bytes-beyond, and the limit is documented.
3. **Worst-case fixture larger than the input limit.** A fixture with every list at its maximum count does not fit in 64 KiB. The output-bound test then used a 192-camera fixture, described as the largest that fits. That description was wrong and is corrected in v0.1.1 (F-01).
