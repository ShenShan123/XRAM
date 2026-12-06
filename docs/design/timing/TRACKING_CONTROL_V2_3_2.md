# Tracking row, tracking column and a simpler TIME_CONTROL — V2.3.2

Compacted 2026-12-05 (section and decision numbers kept); the full text, with
the routing, frame-bisect and calibration detail, is at
`git show 6d29ec5:docs/design/timing/TRACKING_CONTROL_V2_3_2.md`.

**Status (2026-12-05)**

- Floorplan (2.1, decision 13): arrays with 64 ≤ rows ≤ cols split their
  columns around a centre decoder; every other array keeps one column span
  right of a left-edge decoder and the plain controller.
- Tracking placement (2.2), T3 (2.3) and T1 (2.4) are in netlist and layout,
  opt-in (`tracking`, `tracking_wordline`), split arrays only. Their
  post-layout evidence (4.2) is on 32×32, 512×32 and 32×512, now unsplit: a
  record of T1/T3, not of a shipped floorplan.
- T2 is done: one replica K per row class in the lookup (2.6).
- T4 (2.8) and T5 (2.9) are opt-in netlists with schematic evidence only; the
  layout contract rejects them.
- T6 is measured (2.10); its 512-row result conflicts with decision 12 (open).
- Split shapes keep their decks and layouts except where K changed. Unsplit
  shapes keep their clock entries; 4.1 lists the re-verified ones (10T 32×32
  fails its 6.50 ns entry).

## 1. Goal and reference

V2.3.2 replaces the per-class delay-stage tables of TIME_CONTROL with circuits
that measure the slow paths of the macro they sit in, in the style of the TSMC
28 nm reference macros (`LP_SRAM/sram_6t/layout/ts1n28hpc{p,h}vtb512x32m4s*`:
128 rows, 4:1 mux, split columns, centre decoder): a full-length tracking
wordline next to the IO and a tracking bitline column beside the decoder, both
returning to the centre controller. The reference evidence is cell placement
and same-layer metal only (no LVS net trace): `TRKBL` (M2) spans the array
height in the `TRKNORX2` column between decoder and right array; `TKBL_TRKPRE`,
`TRKBL` and `TRKWL` labels sit in the centre strap row next to the controller;
`WL_TK[0/1]` and `TRK_VHI/VLO` suggest a selectable number of tracking cells.

## 2. What V2.3.2 implements

### 2.1 Floorplan: split only large arrays that are not tall (decision 13)

`interconnect.column_split(rows, cols)` (64 ≤ rows ≤ cols, `SPLIT_MIN = 64`)
sets the floorplan for netlist and layout; the bank records `column_split` and
the macro fails on a disagreement.

- **Split** arrays are the V2.3.1 centre-decoder bank plus the tracking
  placement (2.2). Their decks (6T 64×64, 64×132, 128×128, 256×256; 10T
  128×128, 128×256) and layouts (6T 64×132, 10T 128×256 GDS XOR) are unchanged
  against the pre-change tree, until T2 changed K on some shapes (2.6).
- **Unsplit** arrays (fewer than 64 rows or columns, or taller than wide) run,
  from the left edge: a 3.75 µm supply column (M4 VSS at 2.7 µm, VDD at
  3.2 µm), the decoder and wordline drivers, the tracking column and its
  separation slot, the data columns and the supply-trunk slot; the controller
  below the decoder, the periphery under the array. Wordlines, the RWL load
  row, control bars, select lines and the data-register clock are driven from
  the left end over all columns (`add_split_line(split=False)`, ending at
  `_far`; no `_far_left`). Only the plain controller is built
  (`tracking`/`tracking_wordline` raise), with the generic frame search.
- Unsplit clock entries were measured on split layouts (6T 16×4,
  32×{32…256}, 64×32, 128×{32,64}, 256×{32…128}, 512×{32…256}; 10T
  32×{32…128}, 64×32, 128×{32,64}) and stay in the tables (4.1).
- Negative controls (6T 32×32 schematic, bars now full width from one end):
  2 pF on both select far ends fails 1 004 (SS) and 1 049 (FF −40 °C) checks on
  the mixed cases; the ungated write control fails 112 at both corners. The
  `_seq` cases never switch the select line, so it moves no margin there.

### 2.2 Tracking placement (netlist and layout)

- **Tracking column**: the right half's first slot beside the decoder, then an
  empty separation slot (a neighbour would share its column-edge WL poly pads).
  Its periphery pair is the right periphery's first, mirrored. The K active
  cells are the top rows.
- **Tracking row**: the RWL load row, mirrored under the bottom well strap next
  to the IO (10T: one 6T dummy per 10T column under its own strap).
- **RWL driver**: bottom centre, fed by `wl_en` from row 0's tap (no corridor
  for a return from the spine top), so tall arrays lose the `wl_en` spine in
  the replica path until T4: on the calibrated 6T 512×32 schematic (SS) the
  tracking wordline rises 239 ps before the top row's (324 against 562 ps from
  the `wl_en` driver; row 0: 170 ps). At 32 rows the spine is 6–7 ps
  post-layout.
- **Netlist**: `add_split_line(lead=2)` models the two tracking slots; RWL
  carries `RWL_return` (fold-back) and `RWL_riser`.
- **Area**: +1 pitch (separation slot) and +1 pitch of supply-trunk distance
  (6T: +2.25 µm width), +250 nm on the left for the T3 return column.

### 2.3 T3: per-half observation (`TIME_CONTROL(tracking=True)`)

Each half's PRE, `sa_iso`, `s_en` and `w_en` far end returns to the controller
over a fold-back track. A ready signal asserts on the slower half and drops on
the faster one; the observers stay the mid-rail gates with today's settle
chains (decision 7). With tracking off the netlist is unchanged (6T 32×32, 10T
32×32, 6T 16×8 4:1 decks diffed).

| Output | V2.3.1 | T3 |
| --- | --- | --- |
| `pre_off_ready` (access admitted) | far PRE high, settled | both halves high (NAND), same chain |
| `pre_on_settled` (recovery) | same chain, low side | both halves low (NOR), own chain |
| `iso_ready` / `iso_released` | far ISO high / `!iso_ready` | both high / both low |
| `write_drive_ready`, `read_resolved`, `read_fired` | far end high | both halves high |
| `sense_released`, `far_enables_off` | far `s_en` / `w_en` low | all far ends low |

### 2.4 T1: folded tracking wordline per half (`tracking_wordline=True`)

Both halves' load rows fold back (`RWL_return`, `RWL_returnL`) to a gate at the
foot of the tracking column (`XTWL_GATE`, the row-driver cell, A = left fold,
B = right fold) that raises the riser to the K cells, so they fire after the
later half. The controller reads both folds (`rwl_fold`, `rwl_fold_left`);
wordline-off means both folds and the riser top low; the write timer starts at
the riser top. Negative control `twl_half` taps the folds at mid-half.

### 2.5 Layout (6T and 10T, same scheme)

- `XTWL_GATE` sits where `XRWL` sat (`XRWL` one cell left). The folds return on
  M4/M6 (the left one hops the left supply-trunk slot on M7); the riser
  (`RWL_track`) runs on M5, because on M4 its area against only the K gates
  failed `Antenna.metal5` at 512 rows.
- Fold observations reach right-edge and top-edge M7 pins (the left fold at the
  frame's top-left, `FOLD_TAP_X`, 2.7). The four T3 left returns continue on
  M4 past column 0 to a return column and run on M7 to the controller's left
  edge; the columns are planned before routing, so infeasibility fails fast.
  An overflowing controller falls through to the next frame candidate (T1/T3
  add about 16 controller units).
- LVS sees both far ends, and both folds, as one net. `dev/v232/tap_check.py`
  (`outputs/v232/layout3/tap_check_*.txt`) shows from the DSPF that every
  per-half observation has one input near each end (PRE 804/711 and 692/785 Ω
  on 6T 32×32; likewise on 512×32 and 32×512) and that the fold observer taps
  different folds (906 Ω apart on 32×32, 4004 Ω on 32×512). The left fold is
  tapped before gate input A, so wordline-off also requires the riser top low.

### 2.6 T2: one replica K per row class (decision 3)

The lookup sets K by row class only: 32 rows K = 2, 64: 1, 128: 2, 256: 1,
512: 1 (`fakeram_sizing_lookup.json`, per-shape overrides removed). K changes on
30 of 330 shape-and-cell points: 6T and 10T arrays of 65–128 rows and more than
128 columns go from 1 to 2, 6T arrays of 129–256 rows and 129–256 columns from 2
to 1. Screen (FineSim schematic, 19-case set, unchanged scorer, illustrative RC):

| Shape (clock, ns) | K | Cases | worst sense V | worst read completion (ps) |
| --- | --- | --- | --- | --- |
| 6T 128×256 (14.0 / 10.3) | 1 → 2 | 19/19 at both | 0.84 → 0.68 | 50.4 → 47.6 |
| 6T 256×256 (16.9 / 12.15) | 2 → 1 | 19/19 at both | 0.41 → 0.67 | 15.8 → 30.6 |
| 10T 128×256 (17.0 / 12.5, relaxed) | 1 → 2 | base SF −40 °C `_seq` 1/1; candidate SF −40 °C and SS `_seq`, FF −40 °C mixed 3/3 | 0.81 → 0.63 (SF −40 °C `_seq`) | 66.1 → 57.0 (same case; 50.2 FF −40 °C mixed) |

Other margins move by less than 1 ps, except WL off→sense on 6T 256×256
(1.1 → −2.7 ps, informational). The 10T table has no clock above 128 columns,
hence the relaxed clock (sensing is self-timed). Decks of shapes whose K stays
are identical. K reaches the layout through the deck's active rows
(`compact_array.active_replica_rows`); no K-changed macro was rebuilt, but both
K values are verified on split banks (K = 2: 6T 32×32 in `outputs/v232/layout2`
and `layout3`; K = 1: 6T 64×132, 10T 128×256).

### 2.7 The 32×32 controller frame (history)

With T1 or T3 the 32×32 frame first saturated the router's 400 rip-ups (about
2 h per attempt). Placing the gates fed by far-end pins last and moving the
`rwl_fold_left` tap to the top-left (`FOLD_TAP_X` 3500 nm) routed it in 182
rip-ups, DRC 0, LVS CORRECT (`outputs/v232/frame32`); non-tracking controllers
are unaffected (GDS XOR-identical). Since 32×32 is unsplit (decision 13) both
recorded frames were removed; the placement rule and `FOLD_TAP_X` stay for
split arrays. T1+T3 macro area was 6T 2 597.7 µm² against 2 516.3
placement-only (+3.2 %), 10T 5 699.2 against 5 555.3 (+2.6 %); the generic
search's 35.6 µm 10T frame routes but costs +10.6 %.

### 2.8 T4: dummy decode path (`TIME_CONTROL(tracking_decode=True)`, decision 15; netlist only)

Without T4, `access_settled` is the access phase delayed by
`wordline_setup_stages` (2 at 32 rows, 118 at 512 rows), and post-layout that
chain, not the decoder, sets `wl_en`. Decision 15's margin is `wl_en` minus the
last decoder output within 0.1 VDD, valid only with the hold check (selected
≥ 0.5 VDD, others ≤ 0.1 VDD while `wl_en` is high; `dev/v232/decoder_reserve.py`
caps the settle time at the `wl_en` rise, so a hold failure can show a positive
margin). On the 6T 512×32 macro (Calibre R+C+CC, FineSim, first-read pattern,
7.0 ns diagnostic period, `outputs/v232/t4/pl_6T_512x32_p7`):

| Corner | Decoder settles (ps after the phase) | `access_settled` | `wl_en` | Margin | Held |
| --- | --- | --- | --- | --- | --- |
| FF −40 °C | 211–317 | 1 203 | 1 285 | +968 | every access |
| SF −40 °C | 271–391 | 1 505 | 1 609 | +1 219 | every access |

The chain meets the criterion by about 1 ns at the only two corners run, so T4
is a speed item this round (decision 12 keeps the clocks). The slowest output is
an unselected row next to the selected one: its top-level complement arrives
last and decays through the enable ANDs.

- **Circuit.** `dec_track_reg` copies the access-phase register (`access_phase`
  itself cannot launch: `A_dff` trails it by 20–47 ps post-layout) and drives
  `dec_launch` through the row address buffer into `DecodeTrackingPath`
  (`decoder.py`): the decoder's own slices and widths on trunks of the layout's
  lengths (top-level address trunk, complement inverter, AND3, enable AND2, one
  enable trunk per further level), a two-stage ×8 driver and a full-height
  fold-back (`dec_track`). `dec_track`, settled for `TRACKING_DECODE_STAGES`
  (2), is `access_settled`; the setup chain is not built.
- **Floorplan (not built).** A decoder band holds exactly one 3-to-8 slice, so
  the dummy is controller-local: gates in the controller frame, launch and
  fold-back trunks in two M5 slots (600 nm) in the decoder's left region.
- **Identity.** Flag-off decks are identical (6T 16×4, 32×32, 64×132, 512×32;
  10T 32×32, 128×256). Flag-on decks build on 6T 16×4, 32×32, 64×132 (split),
  512×32 and 10T 32×32, T4+T5 on 6T 32×32. The layout contract rejects
  `XDEC_TRACK_PATH`.

Schematic (FineSim, unchanged scorer, `XRAM-snap-t4c`, `outputs/v232/t4c`;
flag-off references `outputs/v232/t4/dr_*` and, for 512×32 SS,
`outputs/v232/t5c/off_6T_512x32`; times from the access phase; `t45_table.py`):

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

- **Function.** Every access holds and the 32×32 gate passes; the bypass fails
  (unselected wordlines open on 4 of 9 accesses), so the dummy is what holds
  `wl_en` back.
- **Not faster in schematic.** At 512 rows T4 opens `wl_en` 186 ps (FF −40 °C),
  223 ps (SF −40 °C) and 415 ps (SS) later than the chain; at 32 rows only
  reads move (32–97 ps). The dummy carries the layout's trunks, which the
  schematic decoder lacks, so the schematic cannot rank T4 against the chain;
  post-layout is untested.
- **Loose tracking.** Without trunks the dummy still lags the decoder by 185 ps
  (FF −40 °C): its launch inverter and return driver sit on top of the
  decoder's slices, so trunk removal is not a discriminating control.
- **Criterion untested**: decision 15 needs the dummy's layout.

### 2.9 T5: write tracking column (`tracking_write=True`, decision 16; netlist only)

- **Column**: a data-column bitline pair (WTBL/WTBLB) in the tracking pair's
  second slot, passive loads and one tracker cell of the array's cell type in
  the top row (far from the periphery).
- **Reset and write**: while its wordline is low, a minimum inverter turns on a
  reset NMOS that holds Q at 0; a replica write driver (the data column's, same
  precharge and mux loads) writes 1 on every write, so Q always rises, the
  slower edge. A first version without reset (target register + XOR) had a
  direction-dependent lead (9 against 29 ps at SS 32×32).
- **Wordline**: a row driver gives AND(`wl_en` at the tracker row's tap,
  tracking riser). The riser alone was 12 ps (SF −40 °C) and 22 ps
  (FF −40 °C) early on 6T 512×32: it misses the `wl_en` spine.
- **Return and completion**: a minimum inverter observes Q and a line driver
  (observer widths × ceil(rows / 32), sizing kept in `write_tracking.py`)
  returns it down the column; the minimum observer alone took 358–695 ps at SS
  over 512 rows. `write_resolved` = tracking wordline AND returned Q, settled
  for `TRACKING_WRITE_STAGES` (2), replacing `write_completion_stages`.
- **Identity.** Flag-off decks are identical (6T 16×4, 32×32, 64×132, 512×32;
  10T 32×32, 128×256); flag-on decks build on 6T 32×32, 64×132 (split), 512×32
  and 10T 32×32. The layout contract rejects `XWTRACK_*`.

Schematic (FineSim, unchanged scorer, `XRAM-snap-t5c`, `outputs/v232/t5c`; lead =
tracker Q at mid-rail minus the last data cell's flip; `dev/v232/wtrack_lead.py`,
`t45_table.py`):

| Shape (clock, ns) | Cases | Tracker after every data cell (min lead, ps) | Latest `write_resolved` from CLK, fixed chain → T5 (ps) | Write-check margin, fixed → T5 (ps) |
| --- | --- | --- | --- | --- |
| 6T 32×32 (6.45) | 19/19 | yes (19.6 FF −40 °C … 75.6 SS) | SS 1 519 → 1 715, SF 511 → 578, FF 399 → 449 | SS 411 → 602, FF 111 → 159 |
| 10T 32×32 (6.50) | 5/5 mixed corners | yes (19.9 FF … 76.3 SS) | SS 1 701 → 1 929, SF 576 → 652, FF 449 → 506 | SS 337 → 563, FF 92 → 150 |
| 6T 512×32 (14.70) | SS, SF −40 °C, FF −40 °C mixed: 3/3 | SS yes (107); **SF −40 °C no (−4.1), FF −40 °C no (−7.3)**, both on row-511 writes | SS 3 550 → 3 414; SF 1 210, FF 952 (no flag-off run) | SS 1 086 → 948; SF 337, FF 274 |
| 6T 32×32, replica driver writes 0 (`wtrack_stuck`) | SS, FF mixed: **fail** | the tracker never sets | none: the write wordline stays on into the next cycle; the next write lands in two rows | — |
| 6T 512×32, tracker in row 0 (`--wtrack-near`, negative control) | FF −40 °C mixed: scorer pass | **no (−38.1 on row-511 writes)**, as required | FF 891 | FF 212 |

- **Cost.** At 32 rows T5 completes writes 50–196 ps (6T) and 57–228 ps (10T)
  later than the per-class fixed chain; the data margin there comes from the
  fixed return-and-guard path, not from the 20–76 ps tracker lead. At 512 rows
  T5 is 136 ps earlier at SS, with less write-check margin (1 086 → 948 ps).
- **512 rows.** The far tracker sets 4 ps (SF −40 °C) and 7 ps (FF −40 °C)
  before the last row-511 data cell (72 ps after it on row-0 writes): its
  wordline has the far `wl_en` but not the data row's RC to its far column. In
  row 0 it is 38 ps early, so the far position recovers 31 ps. The scorer
  passes even then: it cannot see a misplaced tracker.
- **No fallback.** A tracker that never sets holds the write wordline into the
  next cycle.
- **Coverage.** Lead is measured only on 32-column shapes.

### 2.10 T6: restore tail per class at FF −40 °C (decision 17)

No circuit or lookup change this round. Restore margin (`recovered` rising minus
the last far bitline or RBL reaching 0.96 VDD after far PRE turns on;
`dev/v232/restore_stage.py`) on the unsplit post-layout traces at FF −40 °C
(`outputs/v232/pl6`, `XRAM-snap-u2`, table clocks, FFc mixed):

| Class (trace) | `restore_stages` | Margin (ps) | Tail it asks for | Cost at SS 125 °C |
| --- | --- | --- | --- | --- |
| 6T 32-row (6T 32×32, 6.45 ns) | 2 | +83 … +153 | none | — |
| 10T 32-row (10T 32×32, 6.50 ns) | 2 | −30 … +37 (write cycles −20 … −30, BLB0/1) | +3 stages | ≈ +0.1 ns |
| 6T 512-row (6T 512×32, 14.70 ns) | 16 | −635 … −674 | +57 stages | ≈ +2.0 ns |
| every other class | — | no FF −40 °C post-layout trace | not measured | — |

A guard stage costs about 12 ps at FF −40 °C and 36 ps at SS 125 °C. At 512×32
every bitline, the RBL included, crawls from 0.83 to 0.96 VDD together for
about 1.1 ns at FF (1.5 ns at SS): a supply- and RC-limited tail that a fixed
chain must cover where gates are fastest.

**Conflict, open for a user decision:** 57 more stages cost about 2.0 ns at SS,
where 6T 512×32 already reaches `recovered` at 13.98 ns of its 14.70 ns entry,
so sizing the 512-row tail (decision 17) changes the 512-row clock, which
decision 12 holds. The lookup stays unchanged; the shortfall is recorded beside
the 512-column supply sag (6). The 10T 32-row step (+3 stages) changes the
controller netlist and layout, and that shape already needs 7.00 ns against
6.50 ns (4.1): it waits for the 10T clock round.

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

Macros under `outputs/v232/layout4` (6T 32×32 and 16×4 from the final tree; 6T
32×256, 32×512 and 10T 32×128 from the tree before the last via-enclosure check
in `power_grid.Grid.stitch`, DRC clean). Runs under `outputs/v232/pl6`,
`XRAM-snap-u2`, table clocks unless marked. PNG previews checked for every macro.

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

The 10T 32×32 cost is recovery, not function: every control bar now runs the
full width from the left end, so at SS a read reaches `access_done` at CLK +
4.49–4.50 ns (split 4.29) and `recovered` at 6.72–6.73 ns (6.36), after the
6.50 ns period. The other unsplit 10T classes (32×64, 32×128, 64×32, 128×32,
128×64) and unsplit 6T classes other than 32×32 and 512×32 are not re-verified.

### 4.2 T1+T3 macros (split floorplan of the time; record)

Snapshot `XRAM-snap-t13`; runs under `outputs/v232/pl5`; macros under
`outputs/v232/layout3`. Test clocks are relaxed unless marked published.

| Macro (T1+T3) | Frame, area | DRC / LVS | Clock (ns) | Cases | Result |
| --- | --- | --- | --- | --- | --- |
| 6T 512×32 | 40.5 × 46.9 µm, 20 783 µm² | 0 / CORRECT | 16 / 11 | SS mixed, FFc mixed | 2/2 pass, 61 258 checks each |
| 6T 32×512 | 141 × 31.4 µm, 26 548 µm² (+4.6 %) | 0 / CORRECT | 20 / 13.6 | SS mixed, FFc mixed | 2/2 pass, 155 098 checks; SS stationary (reads `access_done` 10.80–11.18 ns, `recovered` 16.19–16.93) |
| 6T 512×32, 2 pF on the left far PRE end | — | — | 16 / 11 | negative control | **FFc fails 40**: `pre_exclusion` on left column 1 every cycle, `restore_once` on right columns 16–31 in write cycles (the slow left end delays both halves' recovery); SS passes |
| 6T 32×32 | 25.8 × 31.3 µm, 2 598 µm² (+3.2 %) | 0 / CORRECT | 6.45 / 4.15 (published) | 19 | **16/19**: SS hold, masked and stopped fail only `recovered` at an idle admit; placement-only macro 19/19 |
| 6T 32×32, 2 pF on the left far PRE end | — | — | 6.45 / 4.15 | negative control | **fails at both corners**: FFc 40 (`pre_exclusion`, continuous, columns 0–7), SS 28 (`recovery_state_low`, `pre_exclusion`, read outputs) |
| 6T 32×32, the three failing cases | — | — | 6.70 / 4.30 | 3 | **3/3 pass** (the failure is the clock margin) |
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
live wordline. 512×32 ran relaxed because the replica path lacks the `wl_en`
spine (2.2); at SS CLK→`access_done` was 10.05 ns, CLK→`recovered` 14.18 ns.

**Cycle cost at the published 32×32 clocks (SS 125 °C).** T1+T3 cost 6T
0.21–0.32 ns per cycle (reads recover at CLK + 6.45–6.47 ns against 6.26
placement-only, just past the period) and 10T 0.5–0.6 ns (6.86–6.87 against
6.36). Access cycles are self-timed and wait, but an idle admit requires
`recovered` high, so the hold, masked-write and stopped-clock cases fail that
one check until 6.70 ns (6T) or 7.10 ns (10T).

**Restore** (margin = `recovered` rising minus the last far data bitline
reaching 0.96 VDD after far PRE turns on; clock-independent,
`dev/v232/restore_cov.py`):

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

Placement does not limit restore. At 512 columns the near-end replica reaches
0.96 VDD within 2–7 ps of the last data bitline and the 1.1–1.2 ns restore is
set by the supply (local VDD−VSS sags to 0.71 V at every sense group while about
1000 bitlines charge; ideal source, so the sag is on-chip). At 512 rows the
replica bitline leads the last data bitline by 139 ps (V2.3.1: 147 ps), about
one PRE flight (80 ps) of it from the near-end placement. The shortfall is the
mid-rail observer plus fixed chain at FF −40 °C; at SS the chain has a large
surplus. `ReplicaRestoreGuard`'s docstring states the near-end premise.

## 5. What the schematic prototypes showed (history, not evidence: decision 8)

- **Before-reference**: 6T/10T 16×4 and 32×32 all 19/19 at V2.3.1 clocks;
  FineSim agrees with Xyce 7.4 within 4 ps on every ordering margin
  (pessimistic at FF −40 °C); the V2.3.1 negative controls reproduce. With the
  tracking placement: 76/76 within ±2.5 ps (`outputs/v232/gate2b`).
- **Calibrated RC profile** (`interconnect_freepdk45_v232_calibrated.yaml`,
  `outputs/v232/gate3`; edge error 1.4–1.5 ps at 32×32) moves exactly the
  margins the tracking circuits cover (WL off→sense −31 to −39 ps, enable
  off→PRE −10 to −15 ps); its factors do not transfer to 512 columns.
- **Schematic logic is about 2× fast** (6T 32×32 FF −40 °C: `wl_en` 241
  against 531 ps after CLK). Junction geometry brings the ratio to 0.53–0.63,
  the extracted controller wire C to 0.78–0.84; the rest is unmodelled.
- **T3a** (6T 32×32): the left 5 kΩ PRE hazard passes at SS but keeps 208
  failures at FF −40 °C (mid-rail observers plus a fixed chain cannot follow an
  RC tail); on 32×128 (T1+T3) it drops from 1345 to 576 failures at SS and 3204
  to 1601 at FF −40 °C.
- **Near-rail receivers rejected**: static receivers reach 0.8/0.2 VDD only hot,
  and the high-Vt sizing that gets there costs 1.4–1.6 ns per step at SS
  (`outputs/v232/patches/v232_t1t3_with_receivers_2026-12-01.patch`).
- **T1 negative control** (`twl_half`) does not fail at 32 or 128 columns (the
  wordline is off 115–120 ps before PRE turns on; the half row moves that by
  5 ps); T1's hazard needs the 512-column class.
- **Cycle cost** (worst CLK→`recovered`, SS): 32×32 3.12 → 3.27 ns with T1+T3,
  32×128 3.91 → 4.00; T1 costs about 0.15 ns.

No stage table has earned removal (a guard goes only when its hazard passes and
its negative control fails): T3's hazard passes only at SS, and T1's negative
control has not failed at the widths tested.

## 6. Open items

- **T6 conflict** (2.10): the 512-row class needs about 57 more restore stages
  at FF −40 °C (≈ +2.0 ns at SS) against decision 12; the 10T 32-row class +3
  stages waits for its clock round; classes without an FF −40 °C post-layout
  trace are unmeasured.
- **T5** (2.9): give the tracker's wordline the data row's RC and measure the
  lead on wider shapes; layout (separation slot, reset and observer devices and
  line driver at the top edge, Q return track, wordline gate on the top band's
  `wl_en`) and post-layout; whether a write timeout is needed; move the
  line-driver sizing out of the topology file.
- **T4** (2.8): layout of the controller-local dummy and decision 15's
  post-layout criterion at every corner; its 185 ps fixed overhead and the
  return driver's sizing (`RETURN_SCALE` in `decoder.py`).
- **Clocks** (decision 12: tables unchanged until the V2.3.2 clock round): 10T
  32×32 unsplit needs 7.00 ns against 6.50 ns, other unsplit classes are
  unverified (4.1); the tracking variant costs 0.2–0.3 ns (6T) and 0.5–0.6 ns
  (10T) per cycle at SS (4.2); a published 512-row clock needs a `wl_en` return.
- **Supply**: the 512-column sag (straps, shunts).
- **Mux 4:1 and 8:1**: netlist decodes the low address bits 1-of-N (schematic
  gates pass); the layout accepts only 2:1.
- **Density**: 10T 32×32 unsplit +13.2 % (record a routed unsplit frame); the
  separation slot, trunk distance and left return column (2.2).
- **Parasitic calibration**: junction geometry, controller wire C, top-level
  nets, supply drop; then the calibrated profile becomes evidence.

Checks on the final tree: the local unittest (494 tests) reports 35 failures and
2 586 errors (before this round 35 and 2 590), the same failing IDs with T4 and
T5 (`XRAM-snap-t4c`); none fails that passed before.

## 7. Tools (local, under `dev/v232/`)

`source.py` (source deck), `postlayout_run.py` and `pl_queue.sh` (post-layout
cases, sequential queue), `pl_table.py` (before/after margins), `restore_cov.py`
and `restore_stage.py` (restore margin and guard per cycle), `tap_check.py`
(which end each observation taps), `frame_dump.py` (controller frame without
routing), `edges_compare.py` / `calibrate_profile.py` (RC profile fit),
`schematic_fs.py` (FineSim on the schematic deck; `--tracking-write`,
`--wtrack-near`, `--tracking-decode`, `--decoder-reserve`, patches
`wtrack_stuck`, `dectrack_notrunk`, `dectrack_bypass`), `wtrack_lead.py` (T5
lead per write), `t45_table.py` (T4/T5 rows), `decoder_reserve.py` /
`setup_path.py` (decoder settle against `wl_en`).
