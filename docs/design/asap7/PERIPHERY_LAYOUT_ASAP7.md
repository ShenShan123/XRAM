# ASAP7 read/write periphery: schematic and layout (FreePDK45 → ASAP7 transfer, stage 3b)

Stage 3b completes the column periphery of one 2:1-mux column pair:
- schematic in ASAP7 fins, checked in FineSim slices;
- layout in all cells, checked with the official ASAP7 r1p7 Calibre decks;
- an extracted 32-row × 2-pair slice that writes, reads and registers its data at all seven PVT points.

It builds on the [122 cell](BITCELL_LAYOUT_ASAP7.md) and the
[stage-3a sizing](PERIPHERY_SIZING_ASAP7.md).

**Scope.** Controls are ideal PWL sources and TIME_CONTROL is stage 4, so no clock, period or macro is claimed.
- The 32-row class is the only class laid out and extracted.
- Extraction uses the deck's typical RC only.
- Mismatch is limited to the stage-3a terms: the SA offset and a 3σ-weak target cell.

## Decisions taken in this stage

| Item | Decision | Why |
|---|---|---|
| Output | One library DFF per output bit behind the SA (user). It is DFFLQNx3: falling edge, CLK = SAEN, D from the Q-side isolation inverter, QN = rd = stored bit. | The SA nodes re-precharge through ISO before the next clock edge. A flop on the next macro clk edge captures precharged data; the negative control fails every read 0. |
| DFF hookup | INVxp33 on SA Q and on SA QB (user). | A DFF D pin on one SA node shifts the trip by 25–40 mV or more, against σ_os = 16 mV. The symmetric inverter pair keeps the shift within ±0.5 mV (`sa_load`). |
| Writes | SEL-gated, word = cols/2 (user), using the V2.3.1 `GatedWriteDriver` topology (`feat/v231` 4338710): ENB = NAND(W_EN, SEL), EN_loc = !ENB. | With an ungated driver the half-selected cell flips. That negative control fails at every PVT point. |
| SA | SENSEAMP plus a 2-fin PMOS equalizer, Q–QB, gate PREB (user). This deliberately deviates from the compiler topology. | Without it a read after a read needs a 70 ps precharge. With it the residual SAQ−SAQB at the next read is ≈ 0 mV in schematic (50 ps) and ≤ 21 mV post-layout (60 ps). |
| Word-line driver | Deferred to the decoder stage (user). | |
| Metal scheme | The periphery uses the library's directions: M1 local (vertical straps, rails), M2 horizontal (BL/BLB plus local tracks), M3 vertical (global controls). The array keeps M1 BL / M2 WL. | The mux's split-gate contacts cannot fit between M1 bit-line tracks. The library's TGs use vertical M1 straps. |

## Schematic (32-row class)

`dev/asap7/colslice2.py` holds one pair of 32-row columns with the extracted cell RC. The far target cell is weakened by 3σ for read 0.

Sequence: `P W0 P R0 P R1(T2) P R0 P W1 P R1 P R1 P`. This covers:
- read → precharge → read of opposite data;
- a repeated read, for rd glitches;
- writes with the unselected column half-selected.

Pass rules, fixed before the runs:
- **Write:** Q flips, and the dynamic write margin (stage-1 trip − far BL at WL close)/26.7 mV is ≥ 5σ.
- **Half-select:** half-selected and T2 cells never cross VDD/2.
- **Restore:** ≥ 0.95 VDD and |BL−BLB| < 10 mV at both ends.
- **Read:** split ≥ 100 mV on all five reads.
- **rd:** correct and stable.

| Block | Fins (N/P) or cell |
|---|---|
| Precharge (×3 devices) | 6 P (post-layout; 4 in schematic stage 3a) |
| Write-driver tristate stacks | 4/4 as 2 fingers × 2 fins |
| Write enable: NAND(SEL, W_EN) / EN_loc inverter / DIN inverter | NAND2xp67 (4 series / 2) / INVx1 (3/3) / INVx1 |
| Column-mux TGs / select inverter | 2/2 / 1/1 |
| SA latch / load / pass / footer / equalizer | 8 / 4 / 6 / 8 / 2 |
| Output | INVxp33 ×2, DFFLQNx3, rd load 5 fF |

The enable gates started as NAND2xp33 and INVxp33, the smallest cells that pass in schematic. On the extracted slice they left EN_loc 33–50 ps behind W_EN and fought the precharge, so the schematic now uses the layout's cells.

**Schematic results.** T_dev = 60 ps, precharge 50 ps, SAEN high 40 ps, ISO reopens 10 ps after SAEN falls. The write slot equals the read slot (150 ps): the WL rises 30 ps after W_EN, and W_EN falls with the WL. All 7 PVT points pass.

| PVT | Write (WL→Q) | Min split | SAEN↓→rd 50 / 90 % |
|---|---|---|---|
| TT/25/0.70 | 13 ps | 254 mV | 40–43 / 54 ps |
| SS/−40/0.63 | 30 ps | 126 mV | 53–57 / 70–72 ps |
| SS/125/0.63 | 33 ps | 133 mV | 56–63 / 77–81 ps |
| SF/−40/0.63 | 37 ps | 121 mV | 47 / 60 ps |
| FS/125/0.63 | 15 ps | 200 mV | 50–56 / 70–71 ps |

**Schematic floors** (first failing grid point in brackets):

| Parameter | Floor |
|---|---|
| T_dev | 60 ps (50 ps: SF/−40 gives 98 mV) |
| SAEN high | 20 ps (15 ps: the SA is short of the rail at SS/125) |
| Precharge | 40 ps with 6 fins passes (lowest point tested, not a measured floor) |
| ISO reopen | Passes 15 ps before SAEN falls (lowest point tested) |

## Layout

Code: `sram_compiler/layout/asap7/`
- `periph.py`: cells, bridge and row template.
- `colperi.py`: slot, slice and their CDL.
- `verify.pex`: gains `virtual_connect`.

Standalone cell tests use `dev/asap7/celltest.py`. Every cell, the slot and the slices pass flat DRC (334 checks) with 0 results and LVS CORRECT.

| Cell | Width (pair = 540 nm tall) | Content |
|---|---|---|
| Bit-line bridge | 108 + 162 (tap column) | Odd-row BL/BLB jog 27 nm, so every periphery row (odd rows mirrored) sees BL/BLB on the same row-frame tracks. V1 to M2. |
| Precharge | 270 per row | All-PMOS row, 6 fins (fins 3–8), PREB on an M3 line |
| Write driver pair | 1296 | NAND2xp67, INVx1 ×2 and two custom tristate cells per row. SEL arrives from the mux on M2. |
| Column mux pair | 486 | Split-gate TGs (SEL LIG strip on the N parts, SELB strip fed straight from the inverter's LISD), M3 jumpers join the rows' SA_IN/SA_INB |
| SA + output pair | 2214 | DFFLQNx3 (mirrored: CLK/D face the SA, QN at the outer edge) / DECAPx10, INVxp33 ×2, SA halves (Q side with the equalizer in row A), two M3 cross-coupling jumpers and an n1 jumper |
| Slot | 4374 (+ TAPCELL) | 2.36 µm² per pair (column periphery only) |

The layout checks found rules the templates now encode:
- **Fins:** fin ends must be flush (FIN.S.1), so assemblies draw one rectangular fin grating over the periphery, bridge and array.
- **Diffusion break:** a break is two dummy gates (ACTIVE.S.2A 92 nm).
- **LIG:**
  - LIG-to-LIG corners are checked (LIG.S.1).
  - A LIG must run ≥ 1 nm past the last gate it covers and may not end on a gate edge.
- **Gate cut:** the well and PSELECT must extend ≥ 7 nm past a cut gate piece. GCUT sits at 125–142 nm in the 2-fin template.
- **M1 straps:** a strap tip stays ≥ 25 nm from the rails.
- **Vias:** V0/V1/V2 may stack (probe `dev/asap7/probe.py`).

**Abutment gate.** Two and four array columns, rerun with the final 6-fin precharge, pass DRC 0 / LVS CORRECT with the bit lines as real nets into the precharge devices. LVS therefore proves the odd-row BL/BLB mapping; the 32-row slice proves it again with the whole slot.

**PREB.** PREB reaches the slot on two M3 lines, one for the precharge and one for the SA equalizer. The slice joins them by `VIRTUAL CONNECT`; the controller (stage 4) must join them physically. The same applies to the M4 data lines that DIN/rd lift to.

## Extracted 32-row × 2-pair slice

The slice is 32 word lines × 4 columns of 122 cells plus tap edges, bridges and two slots. It passes flat DRC 0 and LVS CORRECT. Extraction is xACT 3D `-rcc`, typical corner.

| Net | Wiring C (total / coupling) | Schematic assumption |
|---|---|---|
| BL0 / BLB0 | 2.24 / 2.15 fF | 1.60 fF (array only) |
| SA Q / QB | 1.23 / 1.28 fF | 0.1 fF |
| SA_IN / SA_INB | 0.57 / 0.60 fF | 0 |
| WL (4 cells) | 0.67 fF | 0.66 fF |

`dev/asap7/postslice.py` runs the colslice2 sequence and rules on the netlist, with the target cell's PG_L/PD_L gates spliced and weakened. Pair 1 receives the same data and its rd is checked too.

The rd pass rule here is functional: the right value, settled, during the 30 ps before the next capture. The schematic's early-valid window (valid 150 ps after SAEN falls) is reported separately.

**Post-layout point.** T_dev = 90 ps, precharge 60 ps, SAEN high 40 ps, ISO guard 10 ps; read and write slots are 180 ps. All 7 PVT points pass.

| PVT | Write (WL→Q) | Far BL at WL close | Min split | W_EN→EN_loc | SAEN↓→rd 50 / 90 % | Early-valid 150 ps |
|---|---|---|---|---|---|---|
| TT/25/0.70 | 46 ps | 0.4 mV | 232 mV | 20 ps | 73–81 / 93–99 ps | pass |
| SS/−40/0.63 | 82 ps | 6.7 mV | 109 mV | 28 ps | 103–121 / 129–146 ps | fail (falling rd) |
| SS/125/0.63 | 87 ps | 18.0 mV | 108 mV | 29 ps | 106–130 / 137–161 ps | fail (falling rd) |
| FF/−40/0.77 | 23 ps | 0.1 mV | 431 mV | 15 ps | 52–54 / 65–66 ps | pass |
| FF/125/0.77 | 29 ps | 0.8 mV | 364 mV | 16 ps | 57–61 / 73–76 ps | pass |
| SF/−40/0.63 | 90 ps | 11.2 mV | 111 mV | 26 ps | 88–90 / 109–110 ps | pass |
| FS/125/0.63 | 50 ps | 0.9 mV | 167 mV | 24 ps | 90–110 / 117–137 ps | pass |

**Post-layout floors on the final layout.** Each of the following fails, so 90 / 60 / 40 ps is the first passing grid point, with no added margin:
- T_dev 80 ps: split 94–99 mV at SS and SF.
- Precharge 50 ps: the read after an opposite read gets 89–97 mV at SS.
- SAEN high 30 ps: rd is wrong after read 2 at SS.

At SF/−40 the 4/4 driver keeps 5.27σ of write margin in a 180 ps slot, and falls below 5σ if the slot shrinks.

**Write-driver turn-off.** W_EN falls with the word line, 20 ps before the precharge starts. EN_loc still crosses 50 % 13–16 ps after the precharge starts at SS and FS/125 °C (3.6 ps at TT; none at FF). Restore passes only because the 6-fin precharge overpowers the driver. TIME_CONTROL should start the precharge after the measured EN_loc fall.

**Systematic SA offset.** `dev/asap7/postoffset.py` measures it on the extracted slice:
1. All word lines are low and the precharge is off.
2. The BL/BLB ports are forced at VDD − 0.1 V ± dV/2.
3. ISO passes for 150 ps, then closes as SAEN fires.

The trip (BL − BLB at which Q ends high) is +4.5 to +6.5 mV at SS/−40, SF/−40, TT, SS/125, FS/125 and FF/−40, on both pairs. It comes from the Q/QB and SA_IN/SA_INB wiring asymmetry and the row-A-only equalizer. A positive trip favours read 0:
- read 0 needs ≥ 98 − 4.5 mV, and the worst post-layout read-0 split is 108 mV;
- read 1 needs ≥ 98 + 6.5 mV, and the worst post-layout read-1 split is 167 mV.

**rd arrives in the next cycle at SS.** SAEN falls 150 ps into the 180 ps read slot, and rd reaches 90 % up to 161 ps later (SS/125 °C, falling rd). That is about 310 ps after the read slot opens, against a 240 ps slice cycle (180 ps slot + 60 ps precharge). The registered data therefore lands about 70 ps into the next access at SS. It is correct and stable before the next capture, but not within the cycle that read it. Two ways to close this: a faster DFF (LVT/SLVT flavour), or carrying this access time in the stage-4 clock budget.

**Negative control.** With SEL1 also high, the extracted slice writes the "unselected" column, and the half-select check fails at TT and SS.

**Schematic versus layout.** Read development needs 1.5× the time because the bit-line and SA input/latch nodes carry 2.3 fF of wiring the schematic did not have. Writes are 3–3.5× slower: the 4-fin stacks drive the heavier bit lines, and BLB droops to about 0.6 V while the cell still pulls it. The library DFF's clk→Q is 1.7× its schematic value. The first layout's 1-fin enable gates were 3–4× slower post-layout; the NAND2xp67/INVx1 upsizing fixed that.

## Open items

- **SA compaction:** the SA halves keep N and P devices in separate x ranges, so Q/QB carry 1.2 fF of wire. A shared-gate layout would cut T_dev.
- **Write margin:** the write driver is at the 5σ limit at SF/−40 in a 180 ps slot. Options are 8-fin stacks (4 fingers) or a longer WL.
- **rd at SS lands in the next cycle (decision pending):** an LVT/SLVT DFF, or carry the measured access time in the controller budget.
- **Controller-side wiring (stage 4):** PREB joining, M4 data lines, global-control drivers, and timing (W_EN off with the WL, PRE after the driver turns off, SAEN ≥ 40 ps, slots ≥ 180 ps at 32 rows).
- **Other classes:** the 16/64/128-row classes, word-line and bit-line straps, and the decoder/WL driver.

## Evidence

[ASAP7_PERIPHERY_LAYOUT.json](../../data/ASAP7_PERIPHERY_LAYOUT.json) holds:
- the user decisions;
- the SA-load trip shifts;
- per-PVT schematic and post-layout measures;
- floors and negative controls;
- cell, abutment and slice DRC/LVS results;
- extracted wiring C, GDS/CDL hashes;
- the extracted SA offset trips and the EN_loc/precharge overlap;
- the post-layout search runs (s32 → s32d) and the code/tool hashes and commands.

The local tools are `dev/asap7/{colslice2,postslice,postoffset,sa_load,celltest,abut,probe,stdlib,psf,render,drcwhere,periph3b_evidence}.py`. Outputs stay under the ignored `outputs/asap7/periphery3b/`.
