# Tracking row, tracking column and a simpler TIME_CONTROL — V2.3.2

Status (2026-12-05): **only arrays with 64 ≤ rows ≤ cols split their columns
around a centre decoder (decision 13); every other array keeps one column span
right of a left-edge decoder with the plain controller (2.1). Tracking
placement, T1 (folded tracking wordline) and T3 (per-half control-bar
observation) are implemented in netlist and layout, opt-in (`tracking`,
`tracking_wordline`) and only on split arrays. T2 is done: one replica K per
row class, frozen in the lookup (2.6). T4 (dummy decode path, 2.8) and T5
(write tracking, 2.9) are opt-in netlist prototypes with schematic evidence
only. T6 is measured, and its 512-row result conflicts with decision 12 (2.10,
open). The T1+T3 post-layout evidence (section 4) was taken on
32×32, 512×32 and 32×512, which are now unsplit: it stays as the record of
T1/T3, not of a shipped floorplan. Split shapes keep their decks and layouts
except where K changed; unsplit shapes keep their clock entries, and section
4.1 lists the ones re-verified post-layout (10T 32×32 fails its 6.50 ns entry).**

## 1. Goal and reference

V2.3.2 replaces the per-class delay-stage tables of TIME_CONTROL with circuits
that measure the slow paths of the macro they sit in. The user chose the
reference style of the TSMC 28 nm macros in `LP_SRAM/sram_6t/layout/`
(`ts1n28hpc{p,h}vtb512x32m4s*`: 128 rows, 4:1 mux, split columns, centre
decoder): a full-length tracking wordline, a tracking bitline column beside the
decoder, both returning to the controller in the centre, the tracking row next to
the IO. The reference evidence rests on cell placement and same-layer metal
traces only (no LVS net trace): `TRKBL` (M2) spans the array height in the
`TRKNORX2` column between decoder and right array; `TKBL_TRKPRE`, `TRKBL` and
`TRKWL` labels sit in the centre strap row next to the controller; `WL_TK[0/1]`
and `TRK_VHI/VLO` suggest a selectable number of tracking cells.

## 2. What V2.3.2 implements

### 2.1 Floorplan: split only large arrays that are not tall (decision 13)

`interconnect.column_split(rows, cols)` is true when 64 ≤ rows ≤ cols
(`SPLIT_MIN = 64`); netlist (testbench, TIME_CONTROL, data register) and layout
(bank, macro) take the floorplan from it, the bank records `column_split` and the
macro fails on a disagreement. A split array is the V2.3.1 centre-decoder bank
with the tracking placement below; its decks are unchanged (6T 64×64, 64×132,
128×128, 256×256 and 10T 128×128, 128×256 diffed against the pre-change tree),
and so are their layouts (6T 64×132 and 10T 128×256 GDS XOR against the
pre-change tree; T2 later changes K on some split shapes, 2.6). Every other array (fewer than 64 rows or columns, or taller than
wide) is **unsplit**:

- From the left edge: a 3.75 µm supply column (M4 VSS at 2.7 µm, VDD at
  3.2 µm, in the left core trunks' place for the left supply straps), the
  decoder and wordline drivers, then the tracking column and its separation
  slot, all data columns and the supply-trunk slot. The controller sits below
  the decoder; the periphery under the array.
- Wordlines, the RWL load row, the column-control bars, the select lines and the
  data-register clock line are driven from the left end over all columns
  (`add_split_line(split=False)`: the two tracking-slot leads, then every
  column to `_far`); there are no `_far_left` nodes or probes. Each control bar
  reaches the controller's drive pin over the same M6 channel crossing a split
  bank's left-half bar provides.
- The plain (tracking-off) controller; `tracking`/`tracking_wordline` raise.
  Recorded controller frames were routed around split banks, so an unsplit bank
  takes the generic frame search. The supply grid iterates the array spans
  (one span right of the decoder).
- The unsplit shapes' clock entries were measured on split layouts (6T 16×4,
  32×{32…256}, 64×32, 128×{32,64}, 256×{32…128}, 512×{32…256}; 10T 32×{32…128},
  64×32, 128×{32,64}). They stay in the tables; section 4.1 lists which were
  re-verified post-layout. 10T 32×32 needs 7.00 ns against its 6.50 ns entry.
- Each control bar is one span from the left end, so the far end sees the full
  array width; the unsplit select negative control (2 pF on both select far
  ends, SS and FF −40 °C mixed) fails 1 004 and 1 049 checks, and the ungated
  write control 112 at both corners (6T 32×32 schematic). The same control on
  the `_seq` cases moved no margin: those cases never change the column, so the
  select line does not switch there.

### 2.2 Tracking placement (netlist and layout)

- **Tracking column**: the right half's first slot beside the decoder, then an
  empty separation slot (a neighbour would share its column-edge WL poly pads),
  then the data columns and the supply-trunk slot. Its periphery pair is the
  right periphery's first, mirrored (6T: 20 nm toward the centre). The K active
  cells stay the top rows.
- **Tracking row**: the RWL load row lies mirrored under the bottom well strap,
  next to the IO, centre-driven over both halves (6T: one dummy per column; 10T:
  one 6T dummy per 10T column under its own strap 300 nm below the array).
- **RWL driver**: at the bottom centre beside the right core, fed by `wl_en` from
  the decoder's bottom band (row 0's tap). No corridor exists for a return from
  the top of the `wl_en` spine, so **tall arrays lose the spine delay in the
  replica path until T4**: on the calibrated 6T 512×32 schematic (SS 0.9 V
  125 °C) the tracking cells' wordline rises 239 ps before the top row's
  (324 against 562 ps from the `wl_en` driver; row 0: 170 ps). At 32 rows the
  spine is 6–7 ps post-layout.
- **Netlist**: `interconnect.add_split_line(lead=2)` models the two tracking
  slots ahead of the right half's first column; the replica periphery taps the
  controls there; RWL carries `RWL_return` (fold-back) and `RWL_riser`.
- **Area**: +1 column pitch for the separation slot and +1 pitch of supply-trunk
  distance (6T: +2.25 µm width), +250 nm on the left for the T3 return column.
  Flagged for the density pass.

### 2.3 T3: per-half observation (`TIME_CONTROL(tracking=True)`)

Each half's PRE, `sa_iso`, `s_en` and `w_en` far end returns to the controller
over a fold-back track with the bar's R per pitch and a bare track's C. The
halves combine per output, so a ready signal asserts on the slower half and drops
on the faster one; the observers stay the mid-rail NAND/NOR gates with today's
settle chains (decision 7):

| Output | V2.3.1 | T3 |
| --- | --- | --- |
| `pre_off_ready` (access admitted) | far PRE high, settled | both halves high (NAND), same chain |
| `pre_on_settled` (recovery) | same chain, low side | both halves low (NOR), own chain |
| `iso_ready` / `iso_released` | far ISO high / `!iso_ready` | both high / both low |
| `write_drive_ready`, `read_resolved`, `read_fired` | far end high | both halves high |
| `sense_released`, `far_enables_off` | far `s_en` / `w_en` low | all far ends low |

With tracking off the netlist is unchanged (6T 32×32, 10T 32×32 and 6T 16×8 4:1
decks diffed).

### 2.4 T1: folded tracking wordline per half (`tracking_wordline=True`)

Both halves' load rows fold back (`RWL_return`, `RWL_returnL`). A gate at the
foot of the tracking column (`XTWL_GATE`, the row-driver cell: NAND2 plus
inverter, A = left fold, B = right fold) raises the riser to the K cells, so the
tracking cells fire after the later half. The controller reads both folds
(`rwl_fold`, `rwl_fold_left`); wordline-off means both folds and the riser top
low; the write timer starts at the riser top. Negative control `twl_half` taps
the folds at each half's midpoint.

### 2.5 Layout (6T and 10T, same scheme)

- `XTWL_GATE` sits where `XRWL` sat, below the decoder beside the right core;
  `XRWL` moves left by one cell. The right fold returns on M4 to the separation
  slot, drops on M5 to an M6 track 92.5 nm below the load row and runs to B; the
  left fold returns on M6 along its wordline height from column 0 to A, hopping
  the left supply-trunk slot on M7. The `RWL` driver crossing moves up into the
  bottom strap row on M6.
- The riser (`RWL_track`) runs on M5 from the load row to the top strap: on M4
  its area against only the K gates failed `Antenna.metal5` at 512 rows.
- The decoder supply bars (M4 at core origin −300/−600 nm) and the 6T PRE bar
  leave M4 room for B only just above the VSS bar; A jogs 300 nm left on M3. A
  wide 512-column cell runs A's M3 under B, so B then lands on its own pin.
- Fold observations: the right fold drops on M5 outside the controller frame to
  a right-edge M7 pin; the left fold is tapped by an M7 riser from a top-edge
  pin at the frame's top-left (`FOLD_TAP_X`, see 2.7).
- T3 left returns: the four left bars continue on M4 past column 0 to a return
  column left of it (in the sense band the bitline drops and output-latch
  risers leave 200–245 nm gaps, under the 425 nm a stack needs), climb on M5 to
  their pin heights and run on M7 to the controller's left edge. The columns are
  planned before routing, so infeasibility fails fast.
- Frame search: a controller that overflows its frame's cell band falls through
  to the next frame candidate (the estimate does not slice wide 512-column
  gates; T1/T3 add about 16 controller units).
- Which end each observation taps: LVS sees both far ends, and both folds, as
  one net. `dev/v232/tap_check.py` computes from the extracted DSPF the
  effective resistance from each observer input to a far-end device on each
  side (`outputs/v232/layout3/tap_check_*.txt`, final-tree macros). Every
  per-half observation has one input near each end: PRE 804/711 and 692/785 Ω
  on 6T 32×32, 920/802 and 789/907 on 512×32, 1050/809 and 861/1103 on 32×512;
  `s_en` 1944/885 and 703/1762 Ω on 32×512. The fold observer's inputs sit
  986/705 and 741/940 Ω from the tracking gate's two inputs on 32×32 (906 Ω
  apart) and 4071/814 and 881/3887 Ω on 32×512 (4004 Ω apart), so each taps a
  different fold. The left fold is tapped at the frame's top-left, before gate
  input A (about 20 µm on 32×32, 137 µm on 32×512), so its observed edge leads
  A's by that track; wordline-off also requires the riser top low. The gates
  are symmetric in their inputs, so LVS's permutation of their device names
  does not matter.

### 2.6 T2: one replica K per row class (decision 3)

The lookup now sets the number of active tracking-bitline cells by row class
only: 32 rows K = 2, 64: 1, 128: 2, 256: 1, 512: 1, with the per-shape replica
overrides removed (`fakeram_sizing_lookup.json`). That changes K on 30 of 330
shape-and-cell points: 6T and 10T arrays of 65–128 rows and more than 128
columns go from 1 to 2, and 6T arrays of 129–256 rows and 129–256 columns go
from 2 to 1. The screen (FineSim schematic, the 19-case set, unchanged scorer,
illustrative RC) covers both directions:

| Shape (clock, ns) | K | Cases | worst sense V | worst read completion (ps) |
| --- | --- | --- | --- | --- |
| 6T 128×256 (14.0 / 10.3) | 1 → 2 | 19/19 at both | 0.84 → 0.68 | 50.4 → 47.6 |
| 6T 256×256 (16.9 / 12.15) | 2 → 1 | 19/19 at both | 0.41 → 0.67 | 15.8 → 30.6 |
| 10T 128×256 (17.0 / 12.5, relaxed) | 1 → 2 | base SF −40 °C `_seq` 1/1; candidate SF −40 °C and SS `_seq`, FF −40 °C mixed 3/3 | 0.81 → 0.63 (SF −40 °C `_seq`) | 66.1 → 57.0 (same case; 50.2 FF −40 °C mixed) |

The other margins move by less than 1 ps, except WL off→sense on 6T 256×256
(1.1 → −2.7 ps, informational for the self-timed controller). The 10T table has
no clock above 128 columns, so 10T 128×256 runs at a relaxed clock; sensing is
self-timed, so the clock does not move the sense margin. Decks of the shapes
whose K stays (6T 16×4, 32×32, 32×256, 32×512, 64×64, 64×132, 128×128,
512×32; 10T 32×32, 32×128, 128×128) are identical with the new lookup. K
reaches the layout through the deck's active rows
(`compact_array.active_replica_rows`); no K-changed macro was rebuilt, while
both K values are built and verified on split banks (K = 2: 6T 32×32 in
`outputs/v232/layout2` and `layout3`; K = 1: 6T 64×132, 10T 128×256).

### 2.7 The 32×32 controller frame (history)

With T1 or T3 the 32×32 frame did not route: the placement-only controller
routes its 25.8 × 30.3 µm frame in 128 rip-ups, but T1-only, T3-only and T1+T3
(24.5–30 µm wide; with a 3.3 µm taller band; 10T at 35.6 µm) all saturate the
router's 400 rip-ups in their first attempt, about 2 h each, with 32 attempts
allowed. Compared without routing (`dev/v232/frame_dump.py`), the frames differ
only by the new pins (four left-edge M7 returns; `rwl_fold` on the right edge;
`rwl_fold_left` on the top edge beside the `rwl` M8/M9 pin) and a second
full-width M6 crossing above the band, while the gates that consume those pins
sat in rows 4–7 by source order: every far net crossed the frame and descended
through the band. Two changes route it:

| Change | Rip-ups (first attempt) |
| --- | --- |
| placement by source order (T1+T3) | >400, restart |
| gates fed by far-end pins placed last (top row under the pins) | 257, routed |
| `rwl_fold_left` tap moved to the top-left (`FOLD_TAP_X` 3500 nm) | >400, restart |
| both | **182**, DRC 0, LVS CORRECT, extracted |

The build logs, frame dumps and probe scripts of this bisect are archived under
`outputs/v232/frame32`. The placement rule applies only to controllers with
per-half ports or a folded tracking wordline: a non-tracking 6T 32×32 macro
built from the final tree is layer-by-layer identical (GDS XOR) to the
placement-only macro of `outputs/v232/layout2`. The routed frames were 6T pad
500, gap 1000, extra 5200 nm (the equal-area gap-0 candidate is unrouted) and 10T
the V2.3.1 25.8 µm recipe with a 1 µm taller band (pad 3400, gap 1000, extra
2200 nm: 161 rip-ups; the generic search's 35.6 µm 10T minimum frame also routes,
in 32 rip-ups, but costs +10.6 % macro area). Since 32×32 is unsplit (decision
13) a tracking controller cannot be built there, and both recorded frames were
removed; the placement rule and `FOLD_TAP_X` stay for split arrays.
`TRACKING_MIN_FRAME` was removed for lack of evidence. Macro area: 6T 2 597.7 µm² against 2 516.3 placement-only
(+3.2 %), 10T 5 699.2 against 5 555.3 (+2.6 %).

### 2.8 T4: dummy decode path (`TIME_CONTROL(tracking_decode=True)`, decision 15; netlist only)

Without T4, `access_settled` is the access phase delayed by `wordline_setup_stages`
(2 at 32 rows, 118 at 512 rows). Post-layout that chain, not the decoder, sets
`wl_en`. On the 6T 512×32 macro at FF −40 °C (Calibre R+C+CC, FineSim,
first-read pattern, 7.0 ns diagnostic period, `outputs/v232/t4/pl_6T_512x32_p7`,
`dev/v232/decoder_reserve.py`),
the decoder settles 211–317 ps after the phase. `access_settled` rises at 1 203 ps
and `wl_en` at 1 285 ps. Decision 15's margin (`wl_en` minus the last decoder
output within 0.1 VDD) is +968 ps, and every access holds (selected ≥ 0.5 VDD,
others ≤ 0.1 VDD while `wl_en` is high). So the chain already meets the criterion
at FF, by about 1 ns. T4 is a speed item this round; decision 12 keeps the
clocks. At SF −40 °C (same macro and pattern) the decoder settles 271–391 ps,
`access_settled` rises at 1 505 ps and `wl_en` at 1 609 ps: margin +1 219 ps,
every access held. FF and SF −40 °C are the only corners run post-layout. The
slowest output is an unselected row next to the selected one: its top-level
complement arrives last and decays through the enable ANDs.

The netlist is opt-in and off by default. Flag-off decks are identical on 6T
16×4, 32×32, 64×132, 512×32 and 10T 32×32, 128×256, and the T5 decks are
unchanged. Flag-on decks build on 6T 16×4, 32×32, 64×132 (split), 512×32 and
10T 32×32; only 6T 32×32 and 512×32 were simulated. T4 and T5 together build
on 6T 32×32 (not simulated).

- **Launch.** `dec_track_reg` copies the access-phase register (same cell, D,
  clock and clear, with the same initial state) and drives `dec_launch` through
  the row address buffer. `access_phase` itself cannot launch: `A_dff` trails it
  by 20–47 ps post-layout, more than two settle stages at FF.
- **Path.** `DecodeTrackingPath` (`decoder.py`) uses the decoder's own slices and
  widths on trunks of the layout's lengths:
  - the cascade's top-level address trunk to its farthest slice tap, then an
    inverter into the top-level slice's complement input (INV, AND3, enable
    AND2);
  - per further level, an enable trunk as long as the producing slice's span
    (the full height below one top-level slice; 64 rows at the last level of
    512 rows);
  - a two-stage driver (×8) and a full-height fold-back to the controller
    (`dec_track`).
- **Gate.** `dec_track`, settled for `TRACKING_DECODE_STAGES` (2), is
  `access_settled`; the setup chain is not built.

Floorplan, not built: a band holds exactly one 3-to-8 slice, so a dummy slice
inside the decoder would cost a chain column or an extra band. The dummy is
controller-local instead: its gates sit in the controller frame, and the launch
and fold-back trunks take two M5 slots (600 nm) in the decoder's left region,
with no band change. The layout contract rejects a flag-on deck
(`XDEC_TRACK_PATH` is an unexpected instance): **no layout, no post-layout run.**

Schematic results (FineSim, unchanged scorer, `XRAM-snap-t4c`, `outputs/v232/t4c`;
flag-off references in `outputs/v232/t4/dr_*`, except the 512×32 SS chain
`wl_en` from `outputs/v232/t5c/off_6T_512x32`; times from the access phase;
margin = `wl_en` − the last decoder output within 0.1 VDD, valid only with the
hold check; `t45_table.py`):

| Shape, corner, pattern | Scorer | Decoder settle, max (ps): chain → T4 | `wl_en` (ps): chain → T4 | Margin, min (ps): chain → T4 | All held |
| --- | --- | --- | --- | --- | --- |
| 6T 32×32, 19-case gate | 19/19 | — | — | T4 80–376 | yes |
| 6T 32×32, FF −40 °C, first read | pass | 99 → 102 | 150–263 → 182–261 | 51 → 81 | yes |
| 6T 32×32, SF −40 °C, first read | pass | 126 → 129 | 196–340 → 238–338 | 70 → 109 | yes |
| 6T 32×32, SS, mixed | pass | 310 → 322 | 600–1 032 → 697–1 026 | 291 → 376 | yes |
| 6T 512×32, FF −40 °C, first read | pass | 425 → 441 | 625–626 → 811–814 | 200 → 372 | yes |
| 6T 512×32, SF −40 °C, first read | pass | 527 → 543 | 807–808 → 1 030–1 032 | 281 → 487 | yes |
| 6T 512×32, SS, mixed | pass | no flag-off probe → 1 290 | 2 345–2 347 → 2 760–2 761 | — → 1 471 | yes |
| Negative control: dummy trunks removed (`dectrack_notrunk`), 512×32, FF −40 °C, first read | pass: **does not fail** | — → 441 | → 624–627 | → +185 | yes |
| Negative control: dummy bypassed from its launch pin (`dectrack_bypass`), same case | **FAIL** (460 checks: unselected wordlines on) | — | → 166–295 | → 0 (not valid: hold fails) | **no** (4 of 9) |

What these runs show:

- **Function.** With T4 every access holds and the 32×32 gate passes; `wl_en`
  follows the dummy, not a stage count.
- **Not faster in schematic.** At 512 rows T4 opens `wl_en` later than the
  chain: +186 ps (FF −40 °C), +223 ps (SF −40 °C) and +415 ps (SS). At 32
  rows only reads move (earliest `wl_en` 32–97 ps later); the writes' `wl_en`
  (SS 1 020–1 026 ps) is set by another input of the wordline gate, with or
  without T4. The dummy carries the layout's trunks (top-level enable trunks
  at full height, the fold-back), which the schematic decoder does not model:
  its inter-level enables are bare nodes. So the schematic cannot rank T4
  against the chain. Post-layout the chain's `access_settled` comes at
  1 203 ps at FF (decoder 317 ps); whether the dummy is faster there is
  untested.
- **Tracking is loose.** Without its trunks the dummy still lags the decoder by
  185 ps at FF −40 °C. On every access of that trace `dec_track` rises 572 ps
  after the phase (the decoder settled at 441 ps), `access_settled` 11 ps later
  and `wl_en` 42 ps after that: `access_settled` binds. The dummy's own launch
  inverter and return driver sit on top of the decoder's slices. Trunk removal
  is therefore not a discriminating control. Bypassing the decode levels
  (`dectrack_bypass`, `wl_en` at 166–295 ps) fails the scorer: unselected
  wordlines open on 4 of 9 accesses. So the dummy path is what holds `wl_en`
  back, with 185 ps of fixed overhead plus its trunks above the decoder.
  The margin column is valid only with the hold check: `decoder_reserve.py`
  caps the settle time at the `wl_en` rise, and an output that starts moving
  only after `wl_en` rises counts as settled. The bypass shows +20 to +146 ps
  margins on accesses that fail the hold check.
- **Criterion untested.** Decision 15's criterion (post-layout, every corner)
  needs the dummy's layout.

### 2.9 T5: write tracking column (`tracking_write=True`, decision 16; netlist only)

- **Tracking column**: a data-column bitline pair (WTBL/WTBLB) in the tracking
  pair's second slot. It holds passive loads and one functional tracker cell of
  the array's cell type in the top row, the far end from the periphery.
- **Reset**: while its wordline is low, a minimum inverter turns on a reset NMOS
  (pull-down width) that holds Q at 0. A replica write driver (the data
  column's, with the same precharge and mux loads) writes 1 on every write, so
  every write sets Q. Q rising is the slower edge: Q carries the observer and
  reset loads.
- **Wordline**: a row driver gives the tracker AND(`wl_en` at its row's tap,
  tracking riser). With the riser alone, a row-511 data cell flipped 12 ps (SF
  −40 °C) and 22 ps (FF −40 °C) after the tracker on the 6T 512×32 schematic,
  because the riser misses the `wl_en` spine.
- **Return**: a minimum inverter observes Q, and a line driver returns Q down the
  column. The driver is the observer widths × ceil(rows / 32): sizing policy
  kept in `write_tracking.py` for this prototype. With the minimum observer
  alone, the 512-row return took 358–695 ps at SS.
- **Completion**: `write_resolved` = the tracking wordline (arming) AND the
  returned Q, settled for `TRACKING_WRITE_STAGES` (2). It replaces
  `write_completion_stages`.

A first version without a reset toggled the tracker through a target register
and an XOR. Its lead depended on the flip direction (9 against 29 ps at SS
32×32), it needed three more gates, and decision 16 names a reset. Flag-off
decks are identical (6T 16×4, 32×32, 64×132, 512×32; 10T 32×32, 128×256).
Flag-on decks build on 6T 32×32, 64×132 (split), 512×32 and 10T 32×32. The
layout contract rejects a flag-on deck (`XWTRACK_*` instances): **no layout,
no post-layout run.**

Schematic results (FineSim, unchanged scorer, `XRAM-snap-t5c`,
`outputs/v232/t5c`; lead = tracker Q at mid-rail minus the last data cell's
flip; `dev/v232/wtrack_lead.py`, `t45_table.py`):

| Shape (clock, ns) | Cases | Tracker after every data cell (min lead, ps) | Latest `write_resolved` from CLK, fixed chain → T5 (ps) | Write-check margin, fixed → T5 (ps) |
| --- | --- | --- | --- | --- |
| 6T 32×32 (6.45) | 19/19 | yes (19.6 FF −40 °C … 75.6 SS) | SS 1 519 → 1 715, SF 511 → 578, FF 399 → 449 | SS 411 → 602, FF 111 → 159 |
| 10T 32×32 (6.50) | 5/5 mixed corners | yes (19.9 FF … 76.3 SS) | SS 1 701 → 1 929, SF 576 → 652, FF 449 → 506 | SS 337 → 563, FF 92 → 150 |
| 6T 512×32 (14.70) | SS, SF −40 °C, FF −40 °C mixed: 3/3 | SS yes (107); **SF −40 °C no (−4.1), FF −40 °C no (−7.3)**, both on row-511 writes | SS 3 550 → 3 414; SF 1 210, FF 952 (no flag-off run) | SS 1 086 → 948; SF 337, FF 274 |
| 6T 32×32, replica driver writes 0 (`wtrack_stuck`) | SS, FF mixed: **fail** | the tracker never sets | none: the write wordline stays on into the next cycle; the next write lands in two rows | — |
| 6T 512×32, tracker in row 0 (`--wtrack-near`, negative control) | FF −40 °C mixed: scorer pass | **no (−38.1 on row-511 writes)**, as required | FF 891 | FF 212 |

What these runs show:

- **Cost.** At 32 rows T5 completes writes later than the fixed chain: by
  50–196 ps on 6T (SS worst) and 57–228 ps on 10T. The fixed chain was sized
  per class for these shapes; the tracker flip plus its return and two settle
  stages take longer. At 512 rows T5 is 136 ps earlier at SS (3 550 → 3 414 ps, the only
  512-row corner with a flag-off run), with a smaller write-check margin
  (1 086 → 948 ps).
- **What protects the data.** At 32 rows the data margin comes from the fixed
  return-and-guard path after the tracker, not from the tracker lead (20–76 ps).
- **512 rows.** The far tracker sets 4 ps (SF −40 °C) and 7 ps (FF −40 °C)
  before the last row-511 data cell; on row-0 writes it is 72 ps later (FF).
  Its wordline has the far `wl_en` but not the data row's own RC out to its far
  column, so "the tracker is later than every data cell" fails at 512 rows.
  Moved to row 0, the tracker sets 38 ps early (FF −40 °C): the far position
  recovers 31 of those 38 ps. The scorer passes even then, because the return
  and settle stages after the tracker cover the gap, so the scorer alone cannot
  see a misplaced tracker.
- **No fallback.** A tracker that never sets holds the write wordline into the
  next cycle (the stuck control). T5 is safe only while its tracker always
  flips.
- **Coverage.** Lead is measured only on 32-column shapes.

### 2.10 T6: restore tail per class at FF −40 °C (decision 17)

No circuit change and no lookup change this round. Restore margin (`recovered`
rising minus the last far bitline or RBL reaching 0.96 VDD after far PRE turns
on; `dev/v232/restore_stage.py`) on the unsplit post-layout traces at FF
−40 °C (`outputs/v232/pl6`, `XRAM-snap-u2`, table clocks, FFc mixed):

| Class (trace) | `restore_stages` | Margin (ps) | Tail it asks for | Cost at SS 125 °C |
| --- | --- | --- | --- | --- |
| 6T 32-row (6T 32×32, 6.45 ns) | 2 | +83 … +153 | none | — |
| 10T 32-row (10T 32×32, 6.50 ns) | 2 | −30 … +37 (write cycles −20 … −30, BLB0/1) | +3 stages | ≈ +0.1 ns |
| 6T 512-row (6T 512×32, 14.70 ns) | 16 | −635 … −674 | +57 stages | ≈ +2.0 ns |
| every other class | — | no FF −40 °C post-layout trace | not measured | — |

The stage costs come from the guard on the same traces: about 12 ps per stage
at FF −40 °C and 36 ps at SS 125 °C. At 512×32 every bitline, the RBL
included, crawls from 0.83 to 0.96 VDD together for about 1.1 ns at FF
(1.5 ns at SS): the tail is supply- and RC-limited and barely moves with the
corner, so a fixed gate chain has to cover it where gates are fastest.

**Conflict, open for a user decision:** 57 more stages cost about 2.0 ns at SS,
where 6T 512×32 already reaches `recovered` at 13.98 ns of its 14.70 ns entry.
Sizing the 512-row tail (decision 17) therefore changes the 512-row clock,
which decision 12 holds this round. The lookup stays unchanged and the
512-row shortfall is recorded beside the 512-column supply sag (6). The 10T
32-row step (+3 stages) is small, but it changes the controller netlist and
so its layout, and its shape already needs 7.00 ns against the 6.50 ns entry
(4.1): it waits for the 10T clock round, which verifies both post-layout.

## 3. Decisions (user)

1. Per half: each half gets its own folded tracking wordline and its own
   control-bar observation; the controller waits for the slower half.
2. T1–T3 first, then T4–T6, each gated on its own hazard case.
3. K active tracking-bitline cells fixed per row class by the schematic screen;
   no programming straps.
4. Tracking row next to the IO (TSMC style), not at the top edge.
5. One tracking column, on the right beside the decoder, gated by the later of
   both folded tracking wordlines.
6. The placement went into netlist and layout before the RC calibration.
7. No receiver circuit (simplicity first): mid-rail observers and today's
   settle chains stay; no stage table is removed this round.
8. Ground truth is post-layout: no estimated parasitics decide anything; the
   calibrated profile stays an opt-in for the next round.
9. The restore guard may not assume the replica at the far end of PRE.
10. Commit once, when the round is complete.
11. T1–T3 layout now; then (2026-12-03) restructure the 32×32 frame rather than
    defer it.
12. The tracking variant's 0.2–0.3 ns cycle cost at SS stays an open item: no
    tracking clock entry this round; commit after the final-tree reruns.
13. (2026-12-04) Split only arrays with rows, cols ≥ 64 and rows ≤ cols; tall,
    narrow, short and small arrays keep the decoder at the left edge, unsplit
    (simplicity first, SRAM function kept). T1/T3 stay per half and so only on
    split arrays; the 32×32 T1+T3 frames recorded in 2.7 were removed.
14. (2026-12-04) T2 this round: one replica K per row class from the schematic
    screen (3); the tracking-column changes of T2 wait for T4–T6.
15. (2026-12-05) T4 is a dummy decode path that matches the real worst-case
    path, plus a fixed 2-stage chain, gating `wl_en`. Pass criterion: every
    decoder output settles (within 0.1 VDD of its final level) before `wl_en`
    rises, at every corner post-layout, and unselected wordlines stay below
    0.1 VDD. The V2.3.0 1.5× reserve rule is not the criterion.
16. (2026-12-05) T5 is built: a tracking cell at the far end of the tracking
    column that flips on every write, a replica write driver and a reset;
    write completion fires when the cell flips. Schematic with its hazard case
    and negative control first, then layout and post-layout; opt-in.
17. (2026-12-05) T6 adds no circuit: the restore tail is sized per class at
    FF −40 °C from post-layout traces; the 512-column supply sag stays a
    power-grid item.

## 4. Post-layout evidence (Calibre R+C+CC, FineSim, unchanged scorer)

### 4.1 Unsplit macros (the default floorplan below 64 rows or when rows > cols)

Macros under `outputs/v232/layout4` (6T 32×32 and 16×4 from the final tree;
the 6T 32×32 build of the run tree is GDS-identical to it; 6T 32×256, 32×512 and
10T 32×128 from the tree before the last via-enclosure check in
`power_grid.Grid.stitch`, DRC clean). Runs under `outputs/v232/pl6`, snapshot
`XRAM-snap-u2`, table clocks unless marked. PNG previews checked for every
macro.

| Macro | Area µm² (split, change) | DRC / LVS | Post-layout |
| --- | --- | --- | --- |
| 6T 16×4 | 1 178.8 | 0 / CORRECT | not simulated |
| 6T 32×32 | 2 597.8 (2 516.3 placement-only, +3.2 %) | 0 / CORRECT | **19/19** at 6.45 / 4.15 ns |
| 10T 32×32 | 6 288.9 (5 555.3, +13.2 %: generic frame search) | 0 / CORRECT | **16/19** at the 6.50 / 4.30 ns entry: SS hold, masked and stopped fail `recovered` at an idle admit; **3/3 at 7.00 / 4.65 ns** |
| 6T 512×32 | 21 085.1 (20 783 split T1+T3) | 0 / CORRECT | **2/2** (SS mixed, FF −40 °C mixed) at 14.70 / 11.15 ns |
| 6T 32×256 | 13 751.1 | 0 / CORRECT | not simulated |
| 6T 32×512 | 25 458.5 (25 377 placement-only, +0.3 %) | 0 / CORRECT | not simulated |
| 10T 32×128 | 17 295.2 | 0 / CORRECT | not simulated |

Worst margins against the split placement-only macro (`pl4`, same clock):

| Macro | select | local drv | read compl | WL off→sense | enable off→PRE | iso→enable | write compl | hold mV | sense V |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 6T 32×32 | 344.3 (+2.3) | 177.7 (−2.4) | 49.2 (−2.4) | 97.5 (+8.0) | 144.3 (+4.5) | 119.7 (−2.4) | 211.4 (+2.2) | 73.6 (+1.0) | 0.8 |
| 10T 32×32 (all 19 cases) | 421.0 (+6.1) | 180.4 (−9.5) | 63.7 (−5.8) | 124.4 (+46.5) | 147.5 (+9.0) | 155.2 (+35.6) | 168.7 (+4.8) | 70.4 (−0.8) | 0.7 |
| 6T 512×32 (no split reference at this clock) | 432.5 | 815.6 | 147.1 | −28.4 | 415.9 | 147.1 | 635.8 | 89.1 | 0.6 |

The 10T 32×32 cost is recovery, not function: at SS a read reaches
`access_done` at CLK + 4.49–4.50 ns (split 4.29), `far_enables_off` 4.78
(4.59), `pre_on_settled` 6.37–6.38 (6.02–6.03) and `recovered` 6.72–6.73 ns
(6.36), so recovery ends after the 6.50 ns period. Every control bar now runs
the full width from the left end, twice the half-width it ran from the centre.
The other unsplit 10T classes (32×64, 32×128, 64×32, 128×32, 128×64) and the
unsplit 6T classes other than 32×32 and 512×32 are not re-verified; the clock
round of V2.3.2 measures them on unsplit layouts.

### 4.2 T1+T3 macros (split floorplan of the time; record)

Snapshot `XRAM-snap-t13`; runs under `outputs/v232/pl5`; macros under
`outputs/v232/layout3`. Test clocks are relaxed unless marked published.

| Macro (T1+T3) | Frame, area | DRC / LVS | Clock (ns) | Cases | Result |
| --- | --- | --- | --- | --- | --- |
| 6T 512×32 | 40.5 × 46.9 µm, 20 783 µm² | 0 / CORRECT | 16 / 11 | SS mixed, FFc mixed | 2/2 pass, 61 258 checks each |
| 6T 32×512 | 141 × 31.4 µm, 26 548 µm² (+4.6 %) | 0 / CORRECT | 20 / 13.6 | SS mixed, FFc mixed | 2/2 pass, 155 098 checks; SS stationary (reads `access_done` 10.80–11.18 ns, `recovered` 16.19–16.93) |
| 6T 512×32, 2 pF on the left far PRE end | — | — | 16 / 11 | negative control | **FFc fails 40**: `pre_exclusion` on left column 1 every cycle, `restore_once` on right columns 16–31 in write cycles (the slow left end delays both halves' recovery); SS passes |
| 6T 32×32 | 25.8 × 31.3 µm, 2 598 µm² (+3.2 %) | 0 / CORRECT | 6.45 / 4.15 (published) | 19 | **16/19**: SS hold, masked and stopped fail only `recovered` at an idle admit (see below); placement-only macro 19/19 |
| 6T 32×32, 2 pF on the left far PRE end | — | — | 6.45 / 4.15 | negative control | **fails at both corners**: FFc 40 (`pre_exclusion`, continuous, columns 0–7), SS 28 (`recovery_state_low`, `pre_exclusion`, read outputs) |
| 6T 32×32, the three failing cases | — | — | 6.70 / 4.30 | 3 | **3/3 pass** (the failure is the clock margin, see below) |
| 10T 32×32 | 25.8 × 32.8 µm, 5 699 µm² (+2.6 %) | 0 / CORRECT | 6.50 / 4.30 (published) | 19 | **16/19**: the same three cases fail `recovered` (and the PRE-on settle output) at an idle admit; placement-only 19/19 |
| 10T 32×32, the three failing cases | — | — | 6.75 / 4.55; 7.10 / 4.70 | 3 | 0/3 at 6.75 (`recovered` still late); **3/3 at 7.10** |

Worst margins (ps; mV / V for the last two), worst case in brackets:

| Macro | select | local drv | read compl | WL off→sense | enable off→PRE | iso→enable | write compl | hold mV | sense V |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 6T 512×32 (16 ns) | 423.1 (FFc) | 835.0 | 140.8 | −46.6 | 429.2 | 136.0 | 689.5 | 89.4 | 0.6 |
| 6T 32×512 (20 ns) | 1231.8 (FFc) | 968.2 | 311.5 | 764.1 | 738.4 | 750.5 | 487.9 | 88.3 | 0.9 |
| 6T 32×32 (6.45 ns), change against placement-only | 350.4 (FFc, +8.4) | 207.4 (+27.3) | 42.2 (−9.4) | 92.7 (+3.2) | 193.4 (+53.6) | 124.1 (+2.1) | 247.2 (+37.9) | 88.8 (+16.1) | 0.8 (0.0) |
| 10T 32×32 (6.50 ns), change against placement-only | 431.6 (FFc, +16.7) | 197.0 (+7.1) | 68.1 (−1.4) | 80.3 (+2.5) | 195.0 (+56.5) | 121.7 (+2.1) | 193.2 (+29.3) | 83.7 (+12.5) | 0.8 (+0.1) |

WL off→sense is informational for the self-timed controller, which senses on a
live wordline. The 512×32 case ran at a relaxed clock because the replica path
lacks the `wl_en` spine (2.2); CLK→`access_done` was 10.05 ns and
CLK→`recovered` 14.18 ns at SS.

**Cycle cost at the published 32×32 clock (SS 0.9 V 125 °C, post-layout, `SS_hold`
trace).** A read cycle now reaches `access_done` at CLK + 4.31 ns (placement-only
4.07), `far_enables_off` 4.68 (4.24), `pre_on_settled` 5.90 (5.60), `restore_ready`
6.18 (5.94) and `recovered` **6.45–6.47 ns (6.26)**; a write recovers at 5.96 (5.64).
T1+T3 therefore cost 0.21–0.32 ns per cycle at SS, and a read's recovery lands
about 20 ps past the 6.45 ns period. Access cycles are self-timed and wait
(worst CLK→`access_done` 3.97 ns at SS, +0.20 ns), but at an idle admit the scorer
requires `recovered` high, so the hold, masked-write and stopped-clock cases fail
that one check. With +0.25 ns (6.70/4.30 ns) the three cases pass. 10T 32×32
costs more: reads recover at CLK + 6.86–6.87 ns (placement-only 6.36) and writes
at 6.47–6.49 (5.87), `access_done` 4.63/5.15 against 4.29/4.57 ns, so +0.5–0.6 ns
per cycle at SS; +0.25 ns (6.75 ns) still fails the same `recovered` checks and
+0.6 ns (7.10/4.70 ns) passes all three. The 32×32 clock entries were derived for the V2.3.1
controller; the tracking controller needs either that time at SS or the
guard-table time back. Decision 12 leaves this open: the clock tables are
unchanged this round, the stage tables stay (decision 7), and the next round's
guard removal is expected to return the time.

**Restore** (margin = `recovered` rising minus the last far data bitline reaching
0.96 VDD after far PRE turns on; clock-independent, `dev/v232/restore_cov.py`):

| Trace | Replica | `restore_stages` | Margin (ps) |
| --- | --- | --- | --- |
| 6T 32×32 FF −40 °C (placement-only, 6.45 ns) | near end | 2 | +112 … +214 |
| 6T 32×32 FF −40 °C (T1+T3, 6.45 ns) | near end | 2 | +96 … +153 |
| 10T 32×32 FF −40 °C (placement-only, 6.50 ns) | near end | 2 | +84 … +133 |
| 10T 32×32 FF −40 °C (T1+T3, 6.50 ns) | near end | 2 | +77 … +134 |
| 6T 32×512 FF −40 °C (placement-only, 12 ns) | near end | 16 | −224 … −346 |
| 6T 32×512 FF −40 °C (T1+T3, 20 ns) | near end | 16 | −352 … −422 |
| 6T 512×32 FF −40 °C (T1+T3, 16 ns) | near end | 16 | −395 … −441 |
| 6T 512×32 FF −40 °C (V2.3.1, far edge, 14.7 ns) | far edge | 16 | −316 … −353 |
| 6T 32×512 SS 125 °C (placement-only, not stationary) | near end | 16 | +1190 … +1550 |

The placement is not what limits restore: at 512 columns the near-end replica
reaches 0.96 VDD within 2–7 ps of the last data bitline, and the 1.1–1.2 ns
restore is set by the supply (local VDD−VSS sags to 0.71 V at every sense group
while about 1000 bitlines charge; the source is ideal, so the sag is on-chip). At
512 rows the replica bitline leads the last data bitline by 139 ps (V2.3.1:
147 ps) and the near-end placement costs about one PRE flight (80 ps). The
shortfall is the mid-rail observer plus fixed tail chain at FF −40 °C, where the
restore is wire- and supply-limited; at SS the chain has a large surplus. Remedy
under decision 7: keep the chain, size the restore tail at FF −40 °C per class
from post-layout, report the SS cost, and treat the 512-column sag as a supply
grid item. The 512-class lookup is unchanged until the sag is addressed;
`ReplicaRestoreGuard`'s docstring states the near-end premise.

## 5. What the schematic prototypes showed (history, not evidence: decision 8)

- **Before-reference** (cleaned tree, FineSim V-2023.12-SP1 on the translated
  deck, V2.3.1 clocks, 19 cases per shape): 6T/10T 16×4 and 32×32 all 19/19;
  FineSim agrees with Xyce 7.4 within 4 ps on every ordering margin and is the
  pessimistic one at FF −40 °C; the V2.3.1 negative controls reproduce (135/172
  and 68 failing checks). With the tracking placement: 76/76 cases within
  ±2.5 ps (`outputs/v232/gate2b`).
- **Calibrated RC profile** (`interconnect_freepdk45_v232_calibrated.yaml`,
  `outputs/v232/gate3`): per-route R per µm, measured wire C per extracted shape,
  per-half access tables and switching factors on C fitted to 5–20 ps
  driver-to-far edges (mean error 1.4–1.5 ps). It moves exactly the margins the
  tracking circuits cover (WL off→sense −31 to −39 ps at 32×32, enable off→PRE
  −10 to −15 ps, 6T 16×4 select on the 100 ps floor). The factors do not
  transfer to 512 columns (PRE 1.6–3.9× too slow; the left select probe sits on
  the column-mux bar, not the fitted write-driver bar).
- **Logic runs about 2× faster in the schematic than post-layout** (6T 32×32
  FF −40 °C: `wl_en` 241 against 531 ps after CLK, `s_en` 499 against 994 ps).
  Junction geometry (end diffusion 0.14 µm) brings the ratio to 0.53–0.63 and
  the extracted controller wire C (458 of 472 fF lumped) to 0.78–0.84; the rest
  (top-level nets, in-controller wire R, supply drop) is untested. The compiler
  models none of this yet (decision 8).
- **T3a** on 6T 32×32: 19/19 with margins within 3.1 ps of the reference; the
  left 5 kΩ PRE hazard passes at SS (80 failures before) and keeps 208
  `pre_exclusion`/`restore_once` failures at FF −40 °C because mid-rail
  observers plus a fixed 6-stage chain cannot follow an RC tail. Tying the left
  ports to the right ends fails at both corners, so the observed half decides.
  On 32×128 (T1+T3): three corners pass; the hazard drops from 1345 to 576
  failures at SS and 3204 to 1601 at FF −40 °C.
- **Near-rail receivers rejected**: static ratioed NAND/NOR receivers reach the
  scorer's 0.8/0.2 VDD only when hot (0.72/0.27 at −40 °C), and the high-Vt
  sizing that gets there costs 1.4–1.6 ns per step at SS 125 °C (every case
  breaks at 6.45 ns). Threshold and delay come from the same skew (0.65 VDD cold
  ≈ 200 ps at SS). Patch kept in
  `outputs/v232/patches/v232_t1t3_with_receivers_2026-12-01.patch`.
- **T1 negative control** (`twl_half`) does not fail at 32 or 128 columns: the
  last wordline far end falls below 0.2 VDD at least 115–120 ps before the first
  far PRE end drops below 0.8 VDD, and the half-length row moves that by 5 ps;
  PRE also waits for sensing to release. T1's hazard needs the 512-column class.
- **Cycle cost** (worst CLK→`access_done` / CLK→`recovered`, schematic): 32×32
  FF −40 °C 0.65/0.85 ns before, 0.69/0.87 with T1+T3; SS 125 °C 2.38/3.12 →
  2.56/3.27; 32×128 SS 2.93/3.91 → 3.07/4.00. T1 costs about 0.15 ns at SS.

Status against the plan's rule (a guard goes only when its hazard passes and its
negative control fails): T3's negative control fails post-layout (4) and its
hazard passes only at SS, so no stage table has earned removal; T1's negative
control has not failed at the widths tested.

## 6. Open items

- T5 (2.9): layout of the write-tracking column (its own separation slot, the
  reset and observer devices plus the line driver at the top edge, the Q return
  track, the wordline gate on the top band's `wl_en`) and post-layout runs. Give
  the tracker's wordline the data row's RC (on the 512×32 schematic it sets
  4 ps early at SF −40 °C and 7 ps early at FF −40 °C). Decide whether a write
  timeout is needed (none today). Move the line-driver sizing out of the
  topology file.
- T4 (2.8): layout of the controller-local dummy (gates in the controller
  frame, two M5 trunk slots in the decoder's left region) and decision 15's
  post-layout criterion at every corner. The dummy's fixed overhead (185 ps
  above the decoder at FF −40 °C, schematic) and the return driver's sizing
  (`RETURN_SCALE`, kept in `decoder.py` for this prototype). T6 (decision 17):
  the open conflict in 2.10.
- 10T 32×32 unsplit needs 7.00 ns against its 6.50 ns entry; the other unsplit
  10T classes and most unsplit 6T classes are unverified (4.1). Clock tables
  unchanged until the V2.3.2 clock round.
- 10T 32×32 unsplit area +13.2 % (generic controller frame search): record a
  routed frame for the unsplit bank in the density pass.
- Parasitic calibration round: junction geometry, controller wire C, top-level
  nets, supply drop; then the calibrated profile becomes evidence.
- Restore tail (2.10): the 512-row class needs about 57 more stages at FF
  −40 °C, about +2.0 ns at SS, against decision 12; the 10T 32-row class +3
  stages with its clock round; the classes without an FF −40 °C post-layout
  trace are unmeasured. The 512-column supply sag (straps/shunts); `wl_en`
  return for a published 512-row clock.
- Tracking-variant cycle cost at SS 125 °C post-layout: 6T 32×32 +0.2–0.3 ns,
  10T 32×32 +0.5–0.6 ns (mostly the write path: write `access_done` +0.6 ns).
  Clock tables unchanged (decision 12); the guard-table removal of T4–T6 should
  return the time, else the tracking variant needs its own clock entries.
- Mux 4:1 and 8:1: the netlist decodes the low address bits 1-of-N (schematic
  gates pass); the layout still accepts only 2:1.
- Split tracking controllers take the generic frame search; the routed 32×32
  frames were removed with decision 13.
- Area: separation slot, trunk distance and the left return column, for the
  density pass.

Checks on the final tree: the local unittest (494 tests) reports 35 failures and
2 586 errors (before this round: 35 and 2 590). No test fails that passed before;
the remaining failures come from the committed cleanup of legacy modes and lookup
files, none from tracking or layout code. Two `test_distributed_defaults` tests
on 2×3 arrays no longer error because small arrays are unsplit again. Split
shapes keep their decks and layouts (GDS XOR, 2.1). With T4 and T5 in the tree
(`XRAM-snap-t4c`) the unittest reports the same 35 failures and 2 586 errors,
with the same failing test IDs.

## 7. Tools (local, under `dev/v232/`)

`source.py` (source deck with `--tracking --tracking-wordline`),
`postlayout_run.py` and `pl_queue.sh` (post-layout cases on a verified macro,
sequential queue), `pl_table.py` (before/after margins), `restore_cov.py` (restore
margin from a trace), `tap_check.py` (which end each observation taps),
`frame_dump.py` (controller frame pins and obstacles without routing),
`edges_compare.py` / `calibrate_profile.py` (RC profile fit), `schematic_fs.py`
(FineSim on the schematic deck with patches; `--tracking-write`, `--wtrack-near`,
`--tracking-decode`, `--decoder-reserve`, `--patch wtrack_stuck`,
`dectrack_notrunk`, `dectrack_bypass`), `wtrack_lead.py` (T5 tracker lead per write),
`restore_stage.py` (restore guard and margin per cycle), `t45_table.py` (T4/T5
result rows), `decoder_reserve.py` / `setup_path.py` (decoder settle against
`wl_en`, setup-path edges).
