# ASAP7 read/write periphery sizing (FreePDK45 → ASAP7 transfer, stage 3a)

Stage 3a sizes the compiler's 6T periphery topologies in ASAP7 fins: precharge,
write driver, 2:1 column mux, sense amplifier and word-line driver. The base is
the [122 cell](BITCELL_SIZING_ASAP7.md) and its
[extracted wire RC](BITCELL_LAYOUT_ASAP7.md).

Stage 3b ([PERIPHERY_LAYOUT_ASAP7.md](PERIPHERY_LAYOUT_ASAP7.md)) supersedes the 32-row sizes and
timing below: SEL-gated write drivers, a per-bit output DFF, an SA equalizer, 6-fin precharge and
post-layout T_dev 90 ps (schematic 60 ps). Stage 3c lays out and extracts the 16/64/128-row classes, with
8-fin write-driver stacks, and supersedes the class estimates below. Stage 3d keeps this sense amp (a
gate-input SA was evaluated and rejected, see below) and makes the output stage SLVT. This record is kept as
the stage-3a evidence.

Everything here comes from FineSim schematic slices driven by ideal PWL
controls. TIME_CONTROL is stage 4, so no clock, period or macro waveform is
claimed. The 32-row class is the target class: sized in schematic with ideal
controls, with one of its five periphery cells drawn. Other classes are
labelled as estimates.

Topologies are unchanged from `sram_compiler/subcircuits`:
- `PRECHARGE`: M1–M3 on `PREB`.
- `WRITEDRIVER`: M1–M12, one per column, driving BL/BLB directly.
- `COLUMNMUX`: transmission gates plus a select inverter, feeding the sense amp only.
- `SENSEAMP`: M1–M7, PMOS-isolated latch.
- `WORDLINEDRIVER`: PNAND2 + Pinv.

Periphery devices are RVT, written as `nmos_rvt w=27n·nfin l=20n nfin=N`.

## Method

**Sense-amp offset sets the read target.** One-device gate-offset
sensitivities give σ_os (`dev/asap7/sa_offset.py`), using the stage-1
assumption σVt = 30 mV/√nfin. The latch NMOS pair dominates
(∂V_os/∂Vt ≈ ±1.0; PMOS ≈ 0.1; pass PMOS ≈ 0–0.2):

| Latch N / P / pass fins | σ_os | 6σ |
|---|---|---|
| 2 / 1 / 2 | 31.7 mV | 190 mV |
| 4 / 2 / 3 | 22.5 mV | 135 mV |
| 6 / 3 / 4 | 18.9 mV | 113 mV |
| **8 / 4 / 6** (chosen) | **16.4 mV** | **98 mV** |

The read target is therefore **ΔV_req = 100 mV** at the sense-amp inputs.

*Stage 3d check of a gate-input SA* (`dev/asap7/sa_offset2.py`, same method): a StrongARM-style latched
comparator with the bit lines on an NMOS input pair gives σ_os 20–55 mV over nine sizes (4/4/4/8 to
16/8/8/16 input/latch-N/latch-P/tail fins) and six PVT points; the best size by worst PVT is 8/8/8/8 at
27.3 mV (6σ 164 mV). The bit-line common mode near VDD gives the input pair a first-stage gain below 1, so
the latch mismatch is amplified (sensitivity 1.2–1.8). Its larger split rule costs more development time
than the removed Q/QB load saves ([record](PERIPHERY_LAYOUT_ASAP7.md#stage-3d-sense-amp-topology-study-accepted-128-row-timing-slvt-output-stage)).

**Column slice** (`dev/asap7/colslice.py`):
- **Array part:** one 2:1 mux pair of N-row columns with the stage-2 wire RC
  (25 Ω and 50 aF per cell on BL/BLB).
- **Target cell:** the far cell, with PG_L and PD_L weakened by 3σ
  (3·30/√2 mV), so read 0 tests a slow cell.
- **Other cells:** they store 1. For read 0 that is the complement, so their
  leakage works against the read. Read 1 does not test that case.
- **Periphery:** the full periphery is included; all columns are written
  together, as in the compiler.
- **Sequence:** precharge → write 0 → precharge → read 0 → precharge →
  write 1 → precharge → read 1.
- **Controls:** ideal 10 ps edges. ISO passes during precharge and read
  development, so the SA nodes precharge with the bit lines, and isolates
  during writes and sensing. The read word line ends when SAEN fires.
- **PVT points:** TT/25 °C/0.70 V; SS/−40 °C and SS/125 °C at 0.63 V;
  FF/−40 °C and FF/125 °C at 0.77 V; synthetic SF/−40 °C/0.63 V; synthetic
  FS/125 °C/0.63 V.

**Checks:**
- **Write:** Q flips within the window.
- **Restore:** both bit lines reach ≥ 0.95 VDD at both ends, with
  |BL−BLB| < 10 mV.
- **Read:** the split is ≥ 100 mV at T_dev and the SA output is correct.
- **Retention:** the target, the half-selected cell (row-written, then
  read-disturbed) and the unselected cells keep their data.

**Sizing rule: the cell limits the timing, not the periphery.**
`dev/asap7/class_size.py` runs three steps per row class:
1. **T_dev:** the smallest read-development time on a 10 ps grid that gives
   100 mV at every PVT point, using the current periphery loading.
2. **Write driver:** the smallest output stack whose write completes within a
   word line of length T_dev.
3. **Precharge:** the smallest device that restores within T_dev.

The steps are iterated until the sizes stop changing, because larger devices
load the bit lines and lengthen T_dev. A first pass searched T_dev with 32-fin
devices; that inflated it (70 ps instead of 50 ps at 32 rows) and was
discarded.

The **word-line driver** is sized in `dev/asap7/rowslice.py`. It is NAND2 +
INV with NAND ≈ (⅔ n, ½ p) of the INV, driving N real cells with the
extracted 63 Ω + 165 aF per cell. The rule: the far-end 10–90 % rise must not
exceed T_dev = 50 ps of the 32-row class at any PVT, so the edge never sets
the read.

## Results

| Row class | T_dev | Min split | Write out N/P | Worst write | Precharge | Min restore | Status |
|---|---|---|---|---|---|---|---|
| 16 | 40 ps | 116 mV | 3 / 3 | 28 ps | 3 | 0.964 VDD | estimate |
| **32** | **50 ps** | 104 mV | **4 / 4** | 36 ps | **4** | 0.973 VDD | target class |
| 64 | 80 ps | 113 mV | 4 / 4 | 71 ps | 4 | 0.971 VDD | estimate |
| 128 | 130 ps | 108 mV | 6 / 6 | 103 ps | 6 | 0.980 VDD | estimate |

The other blocks are the same in every row class above:

| Block | Fins (N / P) |
|---|---|
| Write-driver input inverters | 1 / 1 |
| Column mux TGs | 2 / 2 |
| Select inverter | 1 / 1 |
| SA latch / load / pass / footer | 8 / 4 / 6 / 8 |

- **Provisional sizes:** the write driver (4/4) and the mux (2/2) are
  provisional until two checks run:
  1. **Write margin:** measure the far-end BL level when the word line
     closes, against the 152 mV trip minus kσ (σ ≈ 27 mV), on a cell with a
     weak PG and a strong PU. The slice so far only checks that Q flips, and on
     a cell weakened for read.
  2. **Read recovery:** run read → precharge → read of opposite data, and
     measure SAQ−SAQB when ISO closes. Every read in the slice follows two
     precharge phases, and the 2-fin mux was chosen on read split alone.
- **Mux:** a 4-fin mux gives a 100 mV split at 32 rows, the 2-fin mux 104 mV.
  The smaller gate adds less bit-line load and its resistance does not limit
  the read.
- **Write driver:** the 2- and 3-fin output stacks fail write 0 at SS and SF
  within 50 ps at 32 rows.
- **Precharge:** 3 fins fail restore at SS and FS 125 °C.

| WL class (cells per word line) | NAND | INV | Worst far-end rise | Status |
|---|---|---|---|---|
| 16 | 2 / 2 | 2 / 4 | ≤ 50 ps | estimate |
| **32** | **4 / 6** | **6 / 12** | 41 ps (SS/125 °C) | target class |
| 64 | – | – | 128 ps at 4/8 → 68 ps at 24/48 (floor) | **wire-limited** |
| 128 | – | – | 310 ps at 6/12 → 263 ps at 24/48 (floor) | **wire-limited** |

From 64 cells up, the word line's own RC sets the rise, whatever the driver:
63 Ω and ~370 aF per cell, wire plus two 2-fin PG gates. A 256-cell line is
about 16 kΩ·95 fF. These classes need a strapped (upper-metal) or split word
line, which is a cell-metal change. The 512-row bit line (12.8 kΩ, ~41 fF of
wire) needs the same review.

## Layout progress

- **Standard cells:** the public BSD-licensed `asap7sc7p5t_28` library was
  fetched at the PDK-pinned commit (f970bd3) into the PDK tree. A two-row
  sample was checked with the official decks: TAPCELL, INVx1, NAND2xp33,
  NOR2xp33, BUFx2 and DFFHQNx1, abutted and mirrored. **Flat DRC 0 results,
  LVS CORRECT.** Hierarchical DRC reports FIN.S.1 there, because each library
  cell draws fins of its own width (the DRM's note on FIN.S.1), so
  standard-cell blocks are checked flat.
- **Precharge cell:** `sram_compiler/layout/asap7/periph.py`, on the library's
  7.5-track template. It is one all-PMOS row with a shared diffusion
  VDD | BL | BLB | VDD on three PREB gates (4 fins). It abuts TAPCELL in two
  mirrored rows: **DRC 0 / LVS CORRECT**.
- **Column mux:** this is the hard pitch cell. Its NMOS and PMOS gates carry
  opposite selects, and the BLB M1 track crowds the P-side gate contacts. The
  planned layout uses single-fin finger pairs with cut gates, gate contacts
  outside the N–P gap, and BL/BLB lifted to M3 in the periphery.
- **Array abutment not checked yet.** Periphery rows mirror about axes 13.5 nm
  from the array columns' axes. A mirrored (odd) row therefore needs BL/BLB at
  row-frame 48–66 / 177–195, where the precharge BL contact would meet its
  PREB LIG, so odd rows need a cell variant.
- **SRAMDRC edge:** the rows' LIG rails must also stop short of the tap
  column's SRAMDRC marker. Outside LIG, LISD and ACTIVE may not touch it.
- **Next check:** 2 word lines × 2 columns, the tap column, two precharge rows
  and the BL/BLB wiring, then DRC and LVS. No further periphery cell is drawn
  until this passes. (Done in stage 3b with a bit-line bridge that jogs the odd
  rows; the precharge cell was redrawn with BL/BLB on M2 and PREB on M3.)

## Not done in stage 3 (open)

- Layouts of the column mux, write-driver stacks, sense amp and the 108 nm-pitch
  word-line driver (NAND tiers), and the bank assembly.
- Bank extraction and post-layout waveforms.
- Decoder and predecode, data registers, and the replica column/SA, which
  belong to TIME_CONTROL.
- Word-line and bit-line straps for the large classes.
- 256/512-row column sizing.
- Mismatch beyond the first-order SA offset and the 3σ weak target cell.

## Evidence

[ASAP7_PERIPHERY_SIZING.json](../../data/ASAP7_PERIPHERY_SIZING.json)
contains:
- the class records;
- the SA offset sensitivities;
- word-line driver runs;
- the standard-cell and precharge DRC/LVS results;
- commands.

The local tools are `dev/asap7/{sa_offset,colslice,class_size,rowslice,wl_ladder.sh}`;
outputs stay under the ignored `outputs/asap7/periphery/`.
