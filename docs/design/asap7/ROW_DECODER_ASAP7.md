# ASAP7 row decoder and word-line drivers (FreePDK45 → ASAP7 transfer, stage 4)

Stage 4 adds the row side of the ASAP7 bank: a pitch-matched word-line driver under every word line and a
row decoder built from asap7sc7p5t library cells, verified with the official Calibre decks and FineSim on the
extracted block. The user set the order (row decoder and word-line drivers before TIME_CONTROL and the
replica column) and the enable point: `wl_en` enters the last gate of every row, as the compiler's
WORDLINEDRIVER (NAND2 + INV) does, so the replica word line can reuse the same driver with its row input tied
high.

Scope of this record: address and `wl_en` are ideal ports (no address registers), the target word line is
32 cells long, and the bank is 32 rows. 64 or more cells per word line still need the stage-3a strap decision.

It builds on the [122 cell](BITCELL_LAYOUT_ASAP7.md), the [column periphery](PERIPHERY_LAYOUT_ASAP7.md) and
the [stage-3a word-line sizing](PERIPHERY_SIZING_ASAP7.md).

## Geometry

Word line `k` of the array is the M2 line at x = 108 k + 54 (two gate tracks per word line; fins and bit
lines run along x, gates and word lines along y). The array's bottom edge is y = 0, with the gate-end ring
(gate stubs to −20 nm inside a GCUT band at −40..−13.5). The driver strip sits below it, one 108 nm slot per
word line, on the array's fin grating; the decoder rows follow below the strip.

### Pitch probe

A 108 nm slot cannot hold a series stack: a NAND2 needs three source/drain columns with its output at a slot
edge, which the neighbour shares. Only even-finger devices with their supplies on both slot edges abut at
108 nm. The slot is therefore an inverter, and the NANDs go in library-cell rows below.

Driver slot (`sram_compiler/layout/asap7/rowperi.py`, `make_wl_driver`): `rows` standard 270 nm rows, each a
two-finger inverter on the library INVx2 geometry (gates at x = 27 / 81, 3 N + 3 P fins per finger), VSS/VDD
source columns at the slot edges shared with the neighbouring slots, continuous active along the strip, the
output column at x = 54 with N and P LISD joined by an M1 strap that jogs to x = 81 through the middle band.
The input is one LIG over both gates in the middle band → V0 / M1 / V1 / M2 pad at x = 27 → V2 → an M3 line
down through every row. Row outputs join on M2 at x = 54 only across the shared rails (rail ± 49 nm), and
the top row's output continues on M2 as the word line. The strip ends in a 162 nm cell with dummy gates,
a P+ substrate tap to VSS and an N+ well tap to VDD, 92 nm (two dummy gates) from the slot active.

The probe (`dev/asap7/wlprobe.py`: a 4 × 2 array with four slots and the end cells) passes flat DRC 0 /
LVS CORRECT and extracts. What it taught:
- the strip's top rail sits at y = −67.5 so its fins continue the array's 27 nm grid, and its rail GCUT is
  joined to the array band; gate lines must then be drawn continuous through the band up to the array's
  stubs (GATE.AUX.2: "GATE may not be discontinuous along the vertical axis");
- LIG ends 11 nm past the gates (32 nm end gap to the neighbour), M1 strap tips 25 nm from the rails, every
  V1 under an M2 shape;
- extracted per slot (two rows): input 0.73 fF, word line 0.80 fF with two cells, 0.34 fF of input↔output
  coupling.

## Word-line path sizing (schematic)

`dev/asap7/wlpath.py`: library NAND3 → slot inverter (`drv_rows` two-finger rows) → word line with the
extracted per-cell RC (63 Ω, 165 aF) and real 122 cells, FineSim at the seven PVT points. Rules fixed
before the runs: the far cell's word line reaches ≥ 0.9 VDD within the shortest class word-line time (80 ps,
the 16-row class), the far-end 10–90 % rise is ≤ 50 ps (the stage-3a driver rule), every other word line
stays below 0.1 VDD, and the `wl_en` → word-line delays are reported for the controller.

| 32 cells per line | wl_en → far WL 50 % rise / fall | far 10–90 % rise | 80-ps pulse: far peak, time ≥ 0.9 VDD | Verdict |
|---|---|---|---|---|
| NAND3xp33 + 1 row | 33–66 / 29–55 ps | 38–75 ps | 0.51–0.76 V, never ≥ 0.9 VDD at SS/125, FS/125 | fails |
| NAND3xp33 + 2 rows | 33–61 / 28–52 ps | 29–51 ps | ≥ 0.93 VDD, 17–48 ps | fails the edge rule at SS/125 |
| NAND3x1 + 1 row | 24–47 / 28–52 ps | 36–73 ps | 0.58–0.77 V | fails |
| **NAND3x1 + 2 rows** | **21–38 / 26–47 ps** | **26–45 ps** | **≥ 0.99 VDD, 46–59 ps** | **chosen** |
| NAND3x2 + 2 rows | 18–32 / 22–38 ps | 25–42 ps | ≥ 0.99 VDD, 46–59 ps | 6 ps faster, 486 nm wider |
| NAND3x1 + 4 rows | 22–37 / 28–50 ps | 22–32 ps | ≥ 0.99 VDD, 57–64 ps | 540 nm taller |

Per word-line length with NAND3x1 + 2 rows: 16 cells 15–28 / 11–22 ps (delay / far edge); 64 cells 43–65 ps
delay, 80–110 ps far edge, far peak 0.50–0.68 V in 80 ps; 128 cells 123–152 ps delay, 267–330 ps far edge.
NAND3x2 + 4 rows at 64 cells still gives a 70–86 ps far edge and 0.56–0.70 V. The 64- and 128-cell lines are
wire-limited, as stage 3a found; they need word-line straps (a cell-metal change) and are left open.

## Decoder block

`rowperi.make_decoder` places the rows under the strip (array frame; rails alternate, rows mirrored so
neighbours share rails), for `n` word lines with `bits = log2 n` address bits:

| Rows (top → bottom) | Content |
|---|---|
| S0–S1 | driver slots (2 rows, 540 nm) |
| D0–D5 | NAND3x1 for word line k in row k mod 6 at x = 108 k − 540, so its Y pin lies under the slot's M3 input line at x = 108 k + 27; `WLB_k = NAND3(PLO[k mod 8], PHI[k div 8], WLEN_B[k mod 6])`; each row starts with a mirrored INVx8 (`WLEN_BB` → `WLEN_B[r]`) driving the row's enable line |
| band A (3 rows) | M4 bus: PLO0–7, PHI0–2^(bits−3) |
| P0 | AND3x1 × 8 (PLO, address bits 0–2) on a 432 nm pitch (cell + FILLER) |
| band B (3 rows at 5 bits, 4 at 6) | M4 bus: A0 AB0 A1 AB1 A2 AB2 · A3 AB3 … · WLEN; the address and WLEN pins at its left end |
| P1 | INVx8 (`WLEN` → `WLEN_BB`) at the far left, its output on the M3 vertical at x = −621 that feeds every row's INVx8; AND2x2 × 4 (PHI, bits 3–4) at +108 nm in the first 432 nm periods; INVx2 × bits (address complements) at +216 nm in the following periods |

Routing: M3 verticals 18 nm wide on three tracks per 108 nm column (27: slot input, 63: NAND B input at
108 k − 45, 99: NAND A input at 108 k − 117); M2 jogs on the row tracks (Y pad on T2, A jog on T3, B jog on
T4, the row's `WLEN_B[r]` line on T5 from its INVx8 through every C pin; the `WLEN_BB` M3 vertical at x = −621
runs from the P1 inverter to row D0 over the left TAPCELLs); M4 lines 24 nm wide on the 48 nm routing
tracks, lower edge at 48 N; V3 18 × 24 with 5 nm M3 end
caps and 11 nm M4 side enclosure. Every row spans the same x range (−1242..3618 at 32 rows) and gate lines
are filled across the two bus bands. The P rows use a 432 nm period because at the library's 324 nm pitch the
pin positions (all ≡ 27 mod 54) occupy every M3 track, so no vertical could pass another row; with the
period, outputs sit on 27-tracks (free below the NAND rows) and inputs on 81-tracks.

The 32-row block (`dev/asap7/decprobe.py`: array, strip and decoder) passes flat DRC 0 / LVS CORRECT. It is
16 rows (4.32 µm) deep under a 3.46 µm array and 4.86 µm wide.

## Post-layout

The 32 × 32 block (array, strip and decoder; flat DRC 0 / LVS CORRECT) was extracted with xACT (R + C +
coupling) and run in FineSim (`dev/asap7/postdec.py`): bit lines at VDD, every cell holding 1, three
accesses per PVT point (addresses 0, 31, 22), each with an 80 ps `WLEN` pulse and a 300 ps pulse, 300 ps
between accesses. Rules fixed before the runs: the far cell's word line reaches ≥ 0.9 VDD within the 80 ps
pulse, the far-end 10–90 % rise is ≤ 50 ps, and every unselected word line stays below 0.1 VDD through the
access. All seven PVT points pass; the unselected word lines stay below 5 mV.

| PVT | WLEN → far WL 50 % rise / fall | WL off (far < 0.1 VDD after WLEN fall) | far 10–90 % | 80-ps pulse: far peak, time ≥ 0.9 VDD | address → PLO / PHI |
|---|---|---|---|---|---|
| TT/25 °C | 75–80 / 86–92 ps | 111 ps | 34 ps | 0.706 V, 53 ps | 54 / 46 ps |
| SS/−40 °C | 95–101 / 108–115 ps | 135 ps | 39 ps | 0.634 V, 47 ps | 74 / 61 ps |
| SS/125 °C | 96–102 / 118–124 ps | 147 ps | 47 ps | 0.625 V, 45 ps | 81 / 67 ps |
| FF/−40 °C | 62–68 / 69–75 ps | 92 ps | 28 ps | 0.776 V, 56 ps | 38 / 33 ps |
| FF/125 °C | 66–72 / 76–82 ps | 100 ps | 32 ps | 0.774 V, 54 ps | 43 / 37 ps |
| SF/−40 °C | 86–92 / 91–97 ps | 117 ps | 31 ps | 0.638 V, 47 ps | 58 / 50 ps |
| FS/125 °C | 87–93 / 111–118 ps | 138 ps | 47 ps | 0.627 V, 50 ps | 73 / 61 ps |

Where the time goes (SS/125 °C, address 31, rise): `WLEN` → `WLEN_B` 48 ps (the INVx8 → M3 → INVx8 enable
path, `WLEN_B` 10–90 % 38 ps) → `WLB` 24 ps (NAND3x1) → near word line 93 ps, far 102 ps. On the fall: 56 ps
→ 36 ps (the NAND output rises through one 3-fin PMOS) → 115 / 124 ps. The schematic path (ideal `wl_en`, NAND3x1 + driver) was 21–38 ps, so
the enable distribution is the larger half of the delay; a single BUFx6f on one `WLEN_B` line was tried
first and gave 95–116 ps edges (15.8 fF of wire and 32 NAND3x1 C pins), then INVx4 + per-row INVx8 (90 ps
rise at SS/125 °C) before the final INVx8 + per-row INVx8. These are the row-side numbers for the
controller budget: `wl_en` edge → far word line 50 % in 62–102 ps (rise) and 69–124 ps (fall), the word line
off 92–147 ps after `wl_en` falls, and the address stable 38–81 ps before `wl_en`.

The first run showed a 73 mV "glitch" on the previously selected word line: the 150 ps gap between accesses
was shorter than the word line's turn-off (147 ps at SS/125 °C), so the measurement window caught its tail.
The gap is now 300 ps; the turn-off time is reported as the `WL off` column.

### Loop closure with the column slice

The stage-3c/3d class floors were found with ideal 10 ps word-line edges. To see which hold with this driver,
the far-end word line of the 32 × 32 block was sampled on a 2 ps grid at every PVT point
(`postdec --wave`, `dev/asap7/wlwave.py`) and fed to `postslice --wl-pwl` as the slice's word-line source:
the measured rise and fall shapes, each placed with its 50 % crossing where the ideal edge's was (the controller
removes the 62–124 ps `wl_en` lead; what is tested is the edge shape, not the delay). Pass rules and slot
timing as stage 3c. Results (worst read-0 / read-1 split, mV; the floor is set at SS/−40 °C and SF/−40 °C,
TT splits are about 220 mV):

| Rows | Stage 3c/3d point (ideal edges) | Measured edges at that point | New floor with measured edges |
|---|---|---|---|
| 16 | T_dev 80, pre 60, write 130 | reads fail: 69–78 mV at SS/−40, SS/125, SF/−40; write and restore pass | **T_dev 100** (same precharge and write slot): 100–110 mV; T_dev 90 fails (84–94) |
| 32 | T_dev 90, pre 60, write 140 | reads fail: 70–79 mV; write and restore pass | **T_dev 120**: 111–120 mV; T_dev 110 fails SS/125 by 3 mV (97) |
| 128 | T_dev 160, pre 120, write 240 | reads fail: 83–89 mV; restore after the first write fails at FS/125 by 0.7 mV (0.5978 V vs 0.95 VDD) | **T_dev 190** with the write word line falling 10 ps earlier (`--wl-off-guard 10e-12`) or with precharge 130: 106–111 mV; T_dev 180 fails SS/−40 (98); a 20 ps guard breaks the SF/−40 write margin |

So the read development time grows by 20–30 ps per class; the write slots and (at 16/32 rows) the precharge
hold. The 128-row restore miss comes from the measured fall tail (90–10 % 26–42 ps, below 0.1 VDD 19–23 ps
after the 50 % crossing) reaching into the precharge of the longest bit line. The 64-row class was not rerun
(its stage-3c slice has the RVT output stage). Two earlier variants of this test are kept in the record as
bounds only: a 60 ps 0–100 % ramp starting where the ideal edge started (one edge for all PVT, no lead), where
the 32-row read-0 split fails at SS and SF even at T_dev 120, and a 40 ps word-line-off guard with widened write
slots (170/180/280), which also passes but was not needed at 16/32 rows.

### 4-row driver slot (tried, not adopted)

At the user's request the 32 × 32 block was rebuilt with a 4-row slot (24/24 fins; `decprobe --rows 4`; flat
DRC 0 / LVS CORRECT, extracted) and the whole chain repeated. The far-end 10–90 % edge improves from 47 to
40 ps at SS/125 °C (30 → 34 ps at SS/−40 °C), the time the far cell spends above 0.9 VDD in the 80 ps pulse
from 45–56 to 50–61 ps, but the NAND3x1 now drives twice the gate load, so `wl_en` → far word line grows by
4–7 ps (rise 66–108 ps, fall 74–135 ps, off 96–157 ps). With its measured shapes the read floors move by one
grid step at two classes:

| Rows | 2-row slot | 4-row slot |
|---|---|---|
| 16 | T_dev 100 (90 fails: 84–94 mV) | T_dev 100 (90 fails: 89–97 mV) |
| 32 | T_dev 120 (110 fails SS/125: 97 mV) | **T_dev 110** (102–109 mV; 100 fails: 88–96) |
| 128 | T_dev 190 (180 fails SS/−40: 98 mV) | **T_dev 180** (101–106 mV; 170 fails: 94–98) |

Ten picoseconds of development time against 4–7 ps more enable delay and 540 nm more strip height: the 32-cell
wire, not the driver, now sets the edge, so the 2-row slot stays the default (`rows=2`) and the 4-row results are
kept in the record (`driver_4_rows`).

For the controller (per PVT, 32 cells per line): `wl_en` must lead the far word line's 50 % crossing by
62–102 ps (rise) and 69–124 ps (fall); the word line is off (< 0.1 VDD) 92–147 ps after `wl_en` falls; the
address must be stable 38–81 ps before `wl_en`. The 40–55 ps PVT spread of these delays is what the replica
path has to track, and the replica word line must therefore include the enable path (INVx8 → `WLEN_BB` →
INVx8 → NAND3 → driver), not only the driver.

## Deviations and limits

- The last gate per row is a NAND3 (`PLO`, `PHI`, `WLEN_B`) with the decode merged in, not the compiler's
  NAND2(decoded row, `wl_en`) + INV. The enable still enters only the last gate, as decided; the replica
  word line reuses NAND3 + slot with `PLO`/`PHI` tied high and must include the enable path.
- Verified blocks: 32 rows (layout, extraction, post-layout at seven PVT points and all 32 addresses) and
  64 rows (layout: flat DRC 0 / LVS CORRECT, 6 address bits, no extraction). 16 rows is not wired (its PHI
  lines come straight from the address complements); 128 rows needs AND4x1 (378 nm) in P1, which breaks the
  432 nm period analysis.
- `wl_en`, the address bits and the bit lines are ideal ports; no address registers, no `wl_en` source.

## Open items

- 64 and 128 cells per word line: word-line straps (cell-metal change), the stage-3a decision.
- A 4-row slot buys 10 ps of T_dev at 32/128 rows for 4–7 ps of enable delay and 540 nm of height (table above).
- The enable distribution is the larger half of the `wl_en` → word-line delay; a controller that drives
  `WLEN_BB` directly, or a per-row enable with less wire, would take 20–40 ps out of it.
- Class timing with real word-line edges: T_dev +20/+30/+30 ps at 16/32/128 rows and a 10 ps word-line-off
  guard (or +10 ps precharge) at 128 rows (table above); the 64-row class and the stage-3c/3d class tables need
  the same rerun once a controller fixes the edges and leads.
- Address registers; the controller's placement and buses. [Stage 5](TIME_CONTROL_ASAP7.md) adds the replica
  word-line slot (`replica=True`) and the self-timed controller.

## Evidence

[ASAP7_ROW_DECODER.json](../../data/ASAP7_ROW_DECODER.json) (`dev/asap7/rowdec_evidence.py`): rules, the pitch
probe, the schematic word-line path table, the 32- and 64-row block checks and hashes, the 32 × 32 post-layout
results and one-hot sweeps, the far-end word-line shapes, the loop-closure runs (measured shapes with and without
the guard, and the uncompensated ramp bound), code and tool hashes. Tools:
`dev/asap7/{wlprobe,wlpath,decprobe,postdec,wlwave,looptable}.py`, `dev/asap7/loopgrid{,2}.sh`,
`postslice --wl-edge | --wl-pwl | --wl-off-guard`; outputs under the ignored `outputs/asap7/rowperi/`.
