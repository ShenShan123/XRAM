# ASAP7 read/write periphery: schematic and layout (FreePDK45 → ASAP7 transfer, stages 3b–3d)

Stage 3b completes the column periphery of one 2:1-mux column pair:
- schematic in ASAP7 fins, checked in FineSim slices;
- layout in all cells, checked with the official ASAP7 r1p7 Calibre decks;
- an extracted 32-row × 2-pair slice that writes, reads and registers its data at all seven PVT points.

[Stage 3c](#stage-3c-compact-sense-amp-8-fin-write-driver-row-classes) replaces the sense-amp layout and the
write driver, and lays out and extracts the 16-, 64- and 128-row classes on the same slot. The stage-3b
sections below are kept as that stage's record; where they differ, stage 3c is the current design.

[Stage 3d](#stage-3d-sense-amp-topology-study-accepted-128-row-timing-slvt-output-stage) closes the stage-3c
decisions: a gate-input sense amp is rejected at the offset level (the ISO latch stays), the 128-row timing is
accepted, and the output stage (INVxp33 ×2, DFFLQNx3) becomes SLVT for the rd timing at SS. The slot with the
SLVT output stage is the current design. The class timing below was found with ideal 10 ps word-line edges;
[stage 4](ROW_DECODER_ASAP7.md) reruns the 16/32/128-row points with the extracted driver's edges and moves
T_dev by +20/+30/+30 ps (write slots and precharge hold; 128 rows needs the write word line off 10 ps earlier).

It builds on the [122 cell](BITCELL_LAYOUT_ASAP7.md) and the
[stage-3a sizing](PERIPHERY_SIZING_ASAP7.md).

**Scope.** Controls are ideal PWL sources and TIME_CONTROL is stage 4, so no clock, period or macro is claimed.
- Stage 3b laid out and extracted the 32-row class only; stage 3c adds 16, 64 and 128 rows.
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

## Stage 3c: compact sense amp, 8-fin write driver, row classes

The user asked for three changes:
- a compact sense-amp layout, expected to cut the 1.2 fF on Q/QB and bring T_dev back toward 60 ps;
- 8-fin write-driver stacks, because the write margin sat at the 5σ limit at SF/−40;
- the 16-, 64- and 128-row classes.

The pass rules, sequence and PVT points are those of stage 3b. SAEN is high for 40 ps, the ISO guard is 10 ps,
the WL leads by 30 ps, and W_EN falls with the WL. The read slot is T_dev + 90 ps. The write slot is now
searched separately. Every value below is the first passing point of a 10 ps grid.

### Result

One slot serves every class: the compact SA, 8-fin write driver, 6-fin precharge and 2-fin mux. All four slices
(2 pairs, extracted) pass flat DRC 0 / LVS CORRECT and all checks at the seven PVT points.

| Rows | T_dev | Precharge | Read slot | Write slot | BL wire C | Worst read 0 / 1 split | Worst write margin |
|---|---|---|---|---|---|---|---|
| 16 | 80 ps | 60 ps | 170 ps | 130 ps | 1.75 fF | 110 / 176 mV | 5.45σ |
| 32 | 90 ps | 60 ps | 180 ps | 140 ps | 2.47 fF | 105 / 164 mV | 5.34σ |
| 64 | 120 ps | 70 ps | 210 ps | 160 ps | 3.91 fF | 110 / 172 mV | 5.01σ |
| 128 | 160 ps | 120 ps | 250 ps | 240 ps | 6.78 fF | 101 / 157 mV | 5.36σ |

What fails one grid step below each floor:
- **T_dev:** the read-0 split at SS and SF. At 64 rows, 110 ps misses by 0.12 mV.
- **Precharge:** the read after an opposite read (16 and 32 rows), and the restore after a write at SS/125 °C
  and FS/125 °C (32, 64 and 128 rows).
- **Write slot:** the margin at SF/−40.
- **SAEN:** 30 ps still fails at SS/125 °C (rd after read 2).

T_dev grows slowly with rows (80 → 160 ps from 16 to 128) because the SA side (Q/QB 1.1–1.2 fF, SA_IN 0.6 fF,
mux) is the same in every class. The worst margins are at SF/−40 for writes and SS/−40 for reads.

Other measures:
- **Negative control:** with SEL1 also high, the half-select check fails at TT and SS.
- **SA offset trip:** +2.5..5.5 mV (stage 3b: +4.5..6.5).
- **rd timing:** unchanged; rd still reaches 90 % up to 161 ps after SAEN falls at SS/125 °C.
- **Schematic at the new sizes:** passes at T_dev 60 ps and fails at 50 ps (SS/−40, SF/−40), as in stage 3b.

### Compact sense amplifier: built, but T_dev does not move

Each SA half-row is now 9 CPP (486 nm, was 864). N and P share the gate columns:
- j3 is a shared GIN gate;
- the gates whose N and P nets differ (SAEN/GIN, GIN/ISO) are cut at the middle band;
- PREB and the second SAEN gate carry one device each.

OUT is strapped N+P at two columns. The pass and latch-P devices put a third OUT column on the P side. The
cross-coupling uses two M3 jumpers. Devices, fins and CDL names are unchanged, including the 2-fin
equalizer in row A only. The SA + output pair shrinks from 2214 to 1836 nm.

| Extracted C (32 rows, fF) | Stage 3b | Stage 3c |
|---|---|---|
| Q / QB total | 1.23 / 1.29 | 1.11 / 1.18 |
| Q↔QB coupling | 0.48 | 0.42 |
| Q↔n1 / Q↔ISO / Q↔SAEN | 0.15 / 0.11 / 0.085 | 0.16 / 0.12 / 0.069 |
| Q ground | 0.28 | 0.22 |

Q/QB fall by only 8–10 %. |Q − QB| grew from 0.05 to 0.07 fF (row A carries the equalizer), while the
extracted offset trip still improved. Most of the capacitance couples to the latch's own nets (QB, n1, ISO).
That points to contact-to-gate and contact-to-contact (MOL) coupling inside the latch. This attribution is
inferred from the coupling partners, not from a per-layer extraction:
- each OUT contact sits between QB, ISO or PREB gates;
- each n1 contact sits one gate away.

The routing the compact layout shortens is the smaller part.

Two measurements bound what any SA layout can buy:
- **Schematic slope.** At T_dev 60 ps the read-0 split falls about 24 mV per fF of Q/QB wire. At SF/−40 it is
  121 / 113 / 95 mV at 0.1 / 0.4 / 1.2 fF.
- **What-if on the stage-3b netlist.** Scaling every parasitic C on Q/QB (`dev/asap7/capscale.py`), the 32-row
  read floor becomes:
  - 80 ps at ×0.5 (read 0 ≥ 110 mV);
  - 70 ps at ×0 (read 0 ≥ 110 mV). At 60 ps the read-0 split is still only 93–97 mV at SS.

  In these runs SF/−40 fails only the 4-fin write margin, because the write slot shrinks with the read slot.

So even a Q/QB with no parasitics would not reach 60 ps. The bit line (2.2–2.5 fF of wire at 32 rows) and
SA_IN (0.57 fF, mostly mux gate coupling) carry the rest.

Worst read-0 split (mV) at T_dev 80 ps / precharge 60 ps, 32 rows; every variant fails the 100 mV rule here:

| Layout | SS/−40 | SS/125 | SF/−40 |
|---|---|---|---|
| Stage 3b (old SA, 4-fin driver) | 95.3 | 93.9 | 97.0 |
| Compact SA, 4-fin driver | 96.5 | 96.2 | 97.7 |
| Compact SA, 8-fin driver | 91.1 | 90.6 | 92.5 |
| Final (8-fin, NAND2x1/INVx2) | 91.0 | 90.6 | 92.3 |

The compact SA gains 0.7–2.3 mV; the 8-fin driver's bit-line load costs 5–6 mV. The 32-row T_dev floor is
90 ps in every variant.

### 8-fin write driver

The tristate is now two 2-finger blocks sharing a source column: 10 CPP (540 nm) per tristate.
`make_tristate` / `make_wd_pair` take `fingers` (2 or 4). With 2 fingers the tristate reproduces the stage-3b
cell exactly (XOR identical). The write-driver pair differs from stage 3b by its enable gates in either case.

**Enable gates.** The 8-fin stacks double the EN gate load. With the stage-3b NAND2xp67/INVx1:
- EN_loc rose 39–41 ps after W_EN at SS, after the 30-ps WL lead;
- EN_loc fell 24–29 ps after the precharge started (4-fin: 13–16 ps).

NAND2x1 (same 324 nm width, 6/3 fins) and INVx2 (+54 nm, 6/6 fins) bring this to 30–31 ps on and 15–19 ps of
overlap. Stage 3b had 28–29 ps on, before the WL, and 13–16 ps of overlap. At SS/125 °C EN_loc now reaches 50 %
about 1 ps after the WL. The
upsizing also lowered the 64-row precharge floor from 80 to 70 ps. With the old gates, a 20-ps W_EN guard had the
same effect: 64 rows at 70 ps, 128 rows at 120 ps.

The write-driver pair grows from 1296 to 1782 nm and the slot from 4374 to 4482 nm (+2.5 %).

| 32 rows, SF/−40 | Stage 3b (4-fin) | Stage 3c (8-fin) |
|---|---|---|
| WL→Q | 90 ps | 58 ps |
| Write-slot floor at ≥ 5σ | 180 ps (5.27σ) | 140 ps (5.34σ) |
| BL wire C | 2.24 fF | 2.47 fF (BL↔ENL 0.12 → 0.22, BL↔ENB 0.11 → 0.20) |

The margin metric saturates at trip/σ_w = 5.69σ at SF/−40, so the driver's gain shows as a shorter write slot
rather than a larger margin. The write slot no longer has to equal the read slot.

### Row classes

The 128-row class is set by its bit line, not by the SA:
- **Precharge:** 120 ps, restore after a write at 125 °C.
- **Write slot:** 240 ps. WL→Q is 130 ps at SF/−40 on 6.8 fF of bit line.
- **Cycle:** a read cycle (slot + precharge) is about 370 ps, a write cycle about 360 ps.

The 6-fin precharge cell is full. Two ways to shorten the precharge, neither taken here:
- a second precharge cell per column (12 fins, +270 nm, more BL load);
- a longer controller budget.

The 16-row class uses the same slot. Its periphery (4.48 µm) is 2.6× the array length (1.73 µm). A lighter
16-row variant, such as a 4-fin driver, was not built or tested.

## Stage 3d: sense-amp topology study, accepted 128-row timing, SLVT output stage

The user decided the three stage-3c open items: change the sense-amp topology to one that keeps Q/QB off the
bit line during development; accept the 128-row 120 ps precharge and 240 ps write slot in the controller
budget; improve the rd timing at SS. Stage 3c was committed (74133e3) before these changes, so its hashes stay
traceable.

### Gate-input sense amplifier: rejected at the offset level

The candidate is a StrongARM-style latched comparator: an NMOS input pair with its gates on SA_IN/SA_INB and
a SAEN tail, cross-coupled NMOS on the input drains, cross-coupled PMOS, a PMOS reset of Q, QB and the drain
nodes on PREB, and the equalizer. Q/QB never connect to the bit line, so the bit line would lose the pass
device, Q/QB and most of SA_IN, and ISO would disappear.

Its offset was measured by the stage-3a method (`dev/asap7/sa_offset2.py`: one-device 10 mV gate-offset trip
sensitivities, σVt = 30 mV/√nfin, inputs at VDD − 50 mV ± dV/2, six PVT points):

| Input / latch N / latch P / tail fins | σ_os over PVT | Worst-PVT 6σ |
|---|---|---|
| 4 / 4 / 4 / 8 | 34.0–42.1 mV | 252 mV |
| 6 / 4 / 4 / 8 | 28.3–41.3 mV | 248 mV |
| 8 / 2 / 2 / 8 | 37.7–54.8 mV | 329 mV |
| 8 / 4 / 4 / 4 | 27.1–30.7 mV | 184 mV |
| 8 / 4 / 4 / 8 | 26.9–38.2 mV | 229 mV |
| 12 / 4 / 4 / 12 | 27.4–37.9 mV | 227 mV |
| 8 / 8 / 8 / 8 | 25.3–27.3 mV | 164 mV |
| 12 / 8 / 4 / 12 | 20.0–32.2 mV | 193 mV |
| 16 / 8 / 8 / 16 | 24.3–31.6 mV | 190 mV |
| ISO latch 8 / 4 / 6 (stage 3a, current) | 16.4 mV | 98 mV |

The input pair's sensitivity is ±1.0, as expected. The latch NMOS pair's is 1.2–1.8: with the bit-line common
mode near VDD the input pair has a first-stage gain below 1, so the latch mismatch is amplified instead of
attenuated. No size reaches the ISO latch's 16.4 mV; none is below 23.7 mV at SS/−40. Resolution is fast
(17–34 ps) but not the limit.

The gain available to this topology is bounded by the stage-3c what-if (every Q/QB parasitic removed): the
32-row read-0 split at SS/−40 is 93 / 113 / 132 mV at 60 / 70 / 80 ps (1.94 mV/ps). A gate-input SA needs
≥ 142 mV there (≥ 164 mV at its worst PVT for the best size), that is 85–96 ps before its own input-gate load,
against the ISO latch's 90 ps floor. Realistic sizes (6σ 160–230 mV) land at 95–130 ps. Decision: keep the
stage-3c ISO latch; the gate-input SA was not laid out.

### 128-row timing: accepted

The 128-row class keeps T_dev 160 ps, precharge 120 ps, read slot 250 ps and write slot 240 ps. They are
carried in the controller budget; no second precharge cell and no stronger write driver.

### SLVT output stage for rd at SS

Target: rd settled at the 90 % level before the next access starts. After the SAEN fall the budget is
slot − SAEN fall + precharge: 90 ps at 16 and 32 rows, 100 ps at 64, 150 ps at 128. The stage-3c RVT output
stage reached 90 % 137–161 ps after the SAEN fall at SS/125 °C.

Schematic (`dev/asap7/dff_flavour.py`: INVxp33 → DFFLQNx3 of one Vt flavour, rd into 5 fF, CLK 50 % fall →
rd 90 %): R 82 / L 62 / SL 53 ps at SS/125 °C, R 72 / L 54 / SL 44 ps at SS/−40 °C. With the data stepping
30 ps before the clock the R flop misses the first capture at SS/−40 °C; L and SL do not.

Layout: `periph.OUT_FLAVOUR = 'SL'`; `out_flavour` is an appended optional argument of `make_sa_pair`,
`make_slot`, `slot_netlist`, `build_slice`, `library_cdl` and `slice_netlist` (`--out-flavour R|L|SL`). Only
the two INVxp33 and the DFFLQNx3 change (library SL cells carry the slvt marker, layer 97); the DECAP and every
custom device stay RVT. The SA + output pair cell and the 32- and 128-row slices pass flat DRC 0 / LVS CORRECT
and extract. The `R` rebuild is XOR-identical to the stage-3c slice; the default build is identical to the
explicit SL build. The 16- and 64-row slices were not rebuilt (same slot; the rd path is identical at 32 and
128 rows), and the extracted SA offset was not rerun (the SA and its load geometry are unchanged).

Post-layout at the stage-3c final points (SAEN 40 ps), every PVT passes, and the 150-ps early-valid window
now holds at SS as well:

| SAEN fall → rd 90 % (reads 1–3) | Stage 3c, RVT | Stage 3d, SLVT |
|---|---|---|
| TT/25 °C | 93–99 ps | 64–65 ps |
| SS/−40 °C | 129–146 ps | 77 ps |
| SS/125 °C | 137–161 ps | 90–94 ps |
| FS/125 °C | 117–137 ps | 79–82 ps |
| SF/−40 °C | 109–110 ps | 64–65 ps |
| FF/125 °C | 73–76 ps | 59–61 ps |

The 128-row slice gives the same numbers. Against the budget, 64 and 128 rows are inside; 16 and 32 rows are
0–4 ps late at the 90 % level at SS/125 °C (the 50 % level is at 67–74 ps). With SAEN high for 30 ps the SL
slot passes every PVT at 32 rows (the RVT slot failed this at SS/125 °C in stage 3c) and the 16/32-row budget
becomes 100 ps; this is measured only, the 40 ps rule stays until the controller sets it.

## Open items

- **Controller-side wiring and timing (later stages):**
  - PREB joining and the M4 data lines;
  - global-control drivers;
  - timing: precharge after EN_loc falls (15–19 ps of overlap at SS/FS), EN_loc vs the WL lead (1 ps late at
    SS/125 °C), separate read and write slots per class, the SAEN width (30 or 40 ps) and the 0–4 ps rd
    budget at 16/32 rows.
- **Other classes and straps:** 256/512 rows, word-line and bit-line straps.
- **Stage 4 order (user):** row decoder and word-line drivers first, then TIME_CONTROL with the replica column.

## Evidence

[ASAP7_PERIPHERY_LAYOUT.json](../../data/ASAP7_PERIPHERY_LAYOUT.json) holds the stage-3b record at the top
level, the stage-3c record under `stage_3c` and the stage-3d record under `stage_3d`. The stage-3d record has:
- the user decisions;
- the gate-input SA offset table (54 size × PVT points, sensitivities, resolution) and the what-if bound;
- the accepted 128-row timing;
- the DFF flavour table, the SL cell/slice checks and hashes, the identity checks, the 32- and 128-row
  post-layout results with the stage-3c RVT reference, the SAEN 30 ps run, and the code/tool hashes and
  commands.

Stage-3d tools are `dev/asap7/{sa_offset2,dff_flavour,periph3d_evidence}.py`; outputs stay under the ignored
`outputs/asap7/periphery3d/`.

The stage-3c record has:
- the decisions and rules;
- the schematic calibration and the what-if bound;
- the cell, slice and rebuild-identity checks;
- the extracted C breakdowns, including stage 3b;
- the 32-row attribution runs;
- the per-class final points with their one-step-down failures, and the full grid;
- the offset, the negative control, the schematic at the new sizes, and the code/tool hashes and commands.

Three sets of runs used intermediate slices with the NAND2xp67/INVx1 enables, which the final code no longer
builds:
- the 32-row attribution runs (4-fin and 8-fin);
- the W_EN-guard runs;
- the first class grid.

Their GDS/CDL hashes are recorded under `stage_3c.intermediate_slices`. The top-level stage-3b code hashes
describe commit f0e57af.

Stage-3c tools are `dev/asap7/{netcap,capscale,gdsxor,periph3c_evidence}.py` and `dev/asap7/postgrid.sh`. Its
outputs stay under the ignored `outputs/asap7/periphery3c/`.

The stage-3b record holds:
- the user decisions;
- the SA-load trip shifts;
- per-PVT schematic and post-layout measures;
- floors and negative controls;
- cell, abutment and slice DRC/LVS results;
- extracted wiring C, GDS/CDL hashes;
- the extracted SA offset trips and the EN_loc/precharge overlap;
- the post-layout search runs (s32 → s32d) and the code/tool hashes and commands.

The local tools are `dev/asap7/{colslice2,postslice,postoffset,sa_load,celltest,abut,probe,stdlib,psf,render,drcwhere,periph3b_evidence}.py`. Outputs stay under the ignored `outputs/asap7/periphery3b/`.
