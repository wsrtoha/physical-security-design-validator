# Worked calculations

Hand-derived values for the three fictional scenarios. The tests compare the validator with these literals (`tests/oracle_expected.json`) and separately recompute every figure with exact fractions.

## Office (one site)

- One camera: 4,000 kbps x 1,000 x 86,400 s x 14 days x 10,000 bp / 80,000 = 604,800,000,000 bytes.
- REC001, 12 cameras: 12 x 604,800,000,000 = 7,257,600,000,000 bytes.
- REC001 capacity: 10,000,000 MB x 1,000,000 x 9,000 / 10,000 = 9,000,000,000,000 bytes. Margin 1,742,400,000,000 bytes.
- REC001 ingest: 12 x 4,000 = 48,000 kbps of 100,000. Channels 12 of 16.
- PWR001: 12 cameras x 6,000 mW = 72,000 mW; budget 120,000 x 8,000 / 10,000 = 96,000 mW.
  Runtime 200,000 x 9,000 x 60 / (10,000 x 72,000) = 150 minutes against a 60-minute target.
- PWR002: one controller at 10,000 mW; budget 40,000 mW; runtime 50,000 x 9,000 x 60 / (10,000 x 10,000) = 270 minutes against 120.

## Campus (two sites)

- Site S01 camera: 4,000 kbps, 30 days, full duty = 1,296,000,000,000 bytes.
- REC001, 16 cameras: 20,736,000,000,000 bytes of 21,600,000,000,000 (24,000,000 MB at a 10 % reserve).
- REC002, 4 cameras: 5,184,000,000,000 bytes of 27,000,000,000,000.
- Loss of REC001 on REC002: 20 cameras, 25,920,000,000,000 bytes of 27,000,000,000,000; ingest 80,000 kbps of 100,000; 20 channels of 24.
- Site S02 camera: 2,000 kbps, 14 days, 5,000 bp duty = 151,200,000,000 bytes; 12 cameras = 1,814,400,000,000 bytes of 3,600,000,000,000. Ingest counts the full 2,000 kbps: 24,000 kbps.
- PWR001: 20 x 6,000 = 120,000 mW of 160,000; runtime 400,000 x 9,000 x 60 / (10,000 x 120,000) = 180 minutes.
- PWR003: 72,000 mW of 96,000; runtime 150 minutes.

## Warehouse (one site)

- One camera: 2,000 kbps, 30 days, full duty = 648,000,000,000 bytes; 20 cameras = 12,960,000,000,000 bytes.
- REC001 and REC002 capacity: 16,000,000 MB at a 10 % reserve = 14,400,000,000,000 bytes each.
- Loss of REC001 on REC002 (no own cameras): 12,960,000,000,000 bytes, 40,000 kbps, 20 channels.
- PWR001: 120,000 mW of 160,000; runtime 300,000 x 9,000 x 60 / (10,000 x 120,000) = 135 minutes.
