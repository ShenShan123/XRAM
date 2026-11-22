# ASAP7 122 bitcell layout (FreePDK45 → ASAP7 transfer, stage 2)

Stage 2 draws the [stage-1](BITCELL_SIZING_ASAP7.md) 122 SRAM-Vt cell and a
test-array generator with tap edge columns. All of it is checked with the
official encrypted ASAP7 r1p7 Calibre decks.

There is no macro, decoder, periphery or supply grid yet. The physical checks
show the drawn cell is rule-clean and matches its schematic, and that it reads
and writes after extraction. They are not a release qualification.

Code: `sram_compiler/layout/asap7/`
- `lib.py`: builder, layer map, 0.5 nm grid.
- `bitcell.py`: the cell, the tap edge column, test arrays and their CDL.
- `verify.py`: Calibre DRC/LVS/xACT with the decks' fixed conventions.

## Cell

The cell frame is **108 × 270 nm = 0.0292 µm²**: 2 gate pitches × 10 fin
pitches. The 45 nm compact cell is 0.444 µm², so the cell is 15× smaller.

| Item | Geometry |
|---|---|
| Orientation | Fins and bit lines along x; gates and word lines along y. Cells sharing a BL are neighbours in x; cells sharing a WL are neighbours in y. |
| Frame edges | Top/bottom edges are centred on a fin (the SRAM rule set, so 0.5 nm grid). Neighbours are mirrored across every edge, and the cell is point-symmetric. |
| Rows | N_L (fins 1–2): PG_L, PD_L · P_L (fin 4): PU_L · P_R (fin 6): PU_R · N_R (fins 8–9): PD_R, PG_R. One empty fin separates each N–P and P–P pair (SRAM rules: 13.5 nm active-to-well and select enclosure). |
| S/D columns (LISD) | x = 0: BL, VDD, VSS · x = 54: Q (N_L→P_L), QB (P_R→N_R) · x = 108: VSS, VDD, BLB |
| Gates | x = 27: PG_L ‖ inverter R · x = 81: inverter L ‖ PG_R. A GCUT 17 nm tall separates each pair. Inverter gates of vertically adjacent cells are cut at the frame edge; word-line gates continue across it and are shared. |
| Cross-couple | A LIG from each inverter gate to the opposite storage-node LISD, in the P rows |
| Word line | A LIG on the shared PG gate at the frame edge, then V0 → M1 pad → V1 → M2 WL line at the cell centre |
| Metal | M1 along x: BL, BLB, VDD. M2 along y: WL at x = 54 and VSS at x = 0 / 108. M3 and above are free. |
| Markers | SRAMVT and SRAMDRC over the cell; NSELECT on the N rows; PSELECT and WELL on the P rows |

Several rules sit exactly at their limits:
- The 92 nm ACTIVE.S.2A gap between P actives.
- 9 nm active-to-unrelated-gate spacing.
- 17 nm GCUT and LIG-to-gate horizontal spacing.
- 27 nm LISD tip-to-tip (SRAM rule).
- 30 nm SDT horizontal spacing.
- 15 nm LIG-to-LISD corner spacing.

The last of these is why the BL and Q contacts stop 9.5 nm short of the N
actives' outer edge. The DRM allows this, because SRAM SDT needs only a 17 nm
overlap with the active.

![FEOL/MOL, 2×2 cells](BITCELL_122_FEOL_MOL.png)
![Metal, 2×2 cells](BITCELL_122_METAL.png)

Both views show 2×2 cells: fins grey, active green, gate red, LISD blue,
LIG orange, GCUT as outlines, M1 teal, M2 magenta.

## Test arrays and taps

`make_test_array(nx, ny)` mirrors the cells. Each array side gets a
162 nm-wide **tap edge column** containing:
- **Diffusion break:** dummy gates at −27, −81 and −135 nm. The boundary
  actives end 25 nm past the last real gate.
- **Substrate taps:** P+ taps in both N bands, through LISD/V0/M1/V1 to an M2
  VSS line.
- **Well tap:** an N+ tap in the well band, onto the row's VDD M1 line.
- **Select switch:** implant types change at x = −54, at least 7 nm from every
  gate, so each select region stays ≥ 108 nm wide.
- **Gate ends:** all gate lines end inside GCUT bands above and below the
  array.
- **Fins:** one fin grating covers the array and its edges. Hierarchical DRC
  needs fins of equal length; per-cell fins gave false FIN.S.1 results.

With taps at both ends, latch-up rule ACTIVE.LUP.1 (≤ 30 µm to a tap) holds
for arrays up to ~555 cells along the bit line. 512 word lines span 55.3 µm,
so the farthest active is 27.6 µm from a tap.

## Verification

The decks were verified upstream on Calibre 2017.4; these runs use Calibre
2025.1.16. The required environment variables, the fixed names (`TOPCELL`,
`design/mytopcell`) and the shared `/tmp/svdb` are handled by `verify.py`.

| Array (word lines × bit columns) | DRC (334 checks) | LVS |
|---|---|---|
| 4 × 4 | 0 results | CORRECT |
| 3 × 5 (odd: twinned right edge, unmirrored top row) | 0 results | CORRECT |
| 8 × 8 | 0 results | CORRECT |

- **LVS setup:** labels are WL/BL/BLB on metal, VDD on the M1 rows and VSS on
  the M2 lines, joined by `VIRTUAL CONNECT NAME VDD VSS`. The well and
  substrate get no labels, so they reach VDD/VSS only through the taps.
- **Extracted devices:** `nmos_sram` nfin = 2 and `pmos_sram` nfin = 1, as
  sized.
- **Before the taps:** the untapped first revision had only ACTIVE.LUP.1
  results.

**Extraction (8 × 8, xACT 3D, `-rcc`).** The deck's default xACT mode lumps
all capacitance to ground. `-rcc` keeps the total and reports coupling
separately (70–81 % of BL and WL capacitance), so `-rcc` is the default.
Wiring and contact capacitance per cell; device capacitance stays in the
BSIM-CMG cards:

| Net | Per cell |
|---|---|
| Word line | 165 aF |
| BL / BLB | 54 / 46 aF (BL has one more edge contact in an 8-cell column) |
| Storage node Q | 193 aF |

**Post-layout transient** (FineSim, ideal LVT precharge and write devices,
+6 fF on BL0/BLB0 for a longer column):

| PVT | Write time sch → ext | BL 100 mV split sch → ext | Data after read |
|---|---|---|---|
| TT / 25 °C / 0.70 V | 8.4 → 10.9 ps | 27.9 → 29.6 ps | held |
| SS / −40 °C / 0.63 V | 10.1 → 13.9 ps | 46.0 → 49.4 ps | held |
| FF / 125 °C / 0.77 V | 7.1 → 9.3 ps | 19.4 → 20.7 ps | held |

Extraction adds 30–37 % to the write time and 6–7 % to the read split. Both
the schematic and the extracted array write and read correctly at all three
points.

## Limits and follow-ups

- **Supply nets need a grid.** VDD runs per row on M1 and VSS per column on M2;
  the macro grid must strap them. The test arrays join them by name only.
- **Bank edges still to come:** bit lines run along x, so the column
  periphery (precharge, mux, sense, write) sits beyond the left/right tap
  columns. Its pitch is 270 nm per bit column, 540 nm per 2:1 pair. Word-line
  drivers and the decoder replace the bottom/top GCUT bands, at 108 nm (two
  gate tracks) per word line.
- **Tap rules:** the test arrays draw SRAMDRC and SRAMVT over the tap columns
  and the gate-end ring, so the taps are checked under the SRAM-relaxed rules.
  Periphery outside the array must use the standard rules, without those
  markers.
- **Extraction corner:** the extraction uses the deck's typical-corner RC only.
- **Mismatch:** the transient check is nominal, with no local mismatch.

## Evidence

[ASAP7_BITCELL_LAYOUT.json](../../data/ASAP7_BITCELL_LAYOUT.json) holds:
- deck hashes and the Calibre environment;
- per-array DRC/LVS results and GDS hashes;
- extracted nets;
- the six transient results;
- code hashes and commands.

Layouts, run directories and netlists stay under the ignored
`outputs/asap7/`.
