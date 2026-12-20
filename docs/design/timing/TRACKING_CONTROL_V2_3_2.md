# Tracking row, tracking column and a simpler TIME_CONTROL — V2.3.2

Compacted 2026-12-05 (section and decision numbers kept); the full text, with
the routing, frame-bisect and calibration detail, is at
`git show 6d29ec5:docs/design/timing/TRACKING_CONTROL_V2_3_2.md`.

**Status (2026-12-19)**

- Floorplan (2.1, decision 13): arrays with 64 ≤ rows ≤ cols split their
  columns around a centre decoder; every other array keeps one column span
  right of a left-edge decoder and the plain controller.
- Tracking placement (2.2), T3 (2.3) and T1 (2.4) are in netlist and layout,
  opt-in (`tracking`, `tracking_wordline`), split arrays only. Their
  post-layout evidence (4.2) is on 32×32, 512×32 and 32×512, now unsplit: a
  record of T1/T3, not of a shipped floorplan.
- T2 is done: one replica K per row class in the lookup (2.6).
- T4 (2.8) has a layout and post-layout evidence on 6T 512×32 (6.2) and,
  from round 10, 6T 32×32 (8.5). It holds
  every access at all five corners and opens `wl_en` 0.54–2.3 ns earlier than
  the setup chain, but its bypass control does not fail at any corner (7.1):
  the precharge-off guard alone covers the decoder. T4 stays opt-in; the
  setup chain is two stages for every row class instead (decision 29, 7.2).
- T5 (2.9) is deleted (decisions 24 and 26): the TSMC 28 nm reference has no
  write tracking (1).
- T6 (2.10) and the supply (2.11, decision 18): a precharge VDD feed cuts the
  supply resistance to the precharge devices 5–9×. Post-layout at FF −40 °C
  and the existing stage counts:
  - 6T 512-row restore margin: −635 … −674 → +240 … +261 ps (16 stages), so
    the 57-stage conflict with decision 12 does not arise;
  - 10T 32-row restore margin: −30 … +37 → +229 … +293 ps (2 stages).
- Round 7 closed on 2026-12-06 (decision 25). Round 8 (6, decision 28)
  closed 4:1/8:1 mux layout, density and calibration (the profile stays
  opt-in). Its clock round published six exact FakeRAM clocks, all confirmed
  post-layout: 6T and 10T 32×32 at 2:1 and 4:1, and 32×64 at 8:1 (6.5).
  Open items are listed in 6.7.
- Round 9 (7, decisions 29–31): two setup stages for every row class, judged
  by decision 15 (1.0× and held) at every corner post-layout, verified on
  seven two-stage macros at five corners and three narrow ones at the cold
  corners. Below 32 columns the margin is only the `wl_en` buffer (+31 ps at
  6T 128×8; 7.2, 7.6). The 6T 512×32 macro is 12.7 % smaller. The 19 larger
  shapes built this round are DRC/LVS-clean, three after a layout fix; an
  unbuilt shape may need one too (7.6). Both 32×32 8:1 macros now
  build and publish clocks, and the 10T 32×32 2:1 clock is 6.50 ns. T4 at
  32×32 did not route (fixed in round 10). PRE's release and the admission race in
  parallel; the recorded frames keep the order on the verified shapes (7.6).
- Round 10 (8, decisions 32–37): the envelope starts at 32 columns. The
  256×32 and 512×32 classes run on 2 / 2 / 6 / 4 wordline-off, enable-off,
  read- and write-completion stages instead of 22 / 22 / 12 / 30 (10T: 256×32
  only), verified post-layout at five corners on 6T 256×32, 512×32 and 10T
  256×32. From 256 rows the decoder folds its root predecode slice: 6T
  256×32 is 10.1 % smaller, 6T 512×32 7.6 %, and the decoder settles
  3–107 ps later (decision-15 margin still ≥ 142 ps on 6T, but only +10 ps
  on 10T 512×32, accepted by decision 37). T4 routes at
  6T 32×32 and
  stays opt-in. The 256-column chain trim is rejected as tested, and the
  logic that only a change of every deck can remove is a proposal (8.6).
  PRE's release still races the admission (decision 33, 8.8).
- Split shapes keep their decks and layouts except where K changed and, from
  round 9, the setup chain of shapes with 64 rows or more. Shapes without a
  published clock need `--period` (6.5, 7.4).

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

**No write tracking in the reference (checked 2026-12-06).** Sources: the
CDL `LP_SRAM/sram_6t/cdl_and_sim/cdl/compiler/ts1n28hpcphvtb512x32m4swbaso_120a.spi`
and the GDS cell names of the matching layout.

- **Read-only tracking cell.** In `TKBL_BCELL_SD` the storage node is tied
  through `TIEH`, so the cell can only discharge `BL_TK` through its `WL_TK`
  pass gate. Nothing writes it.
- **One tracking bitline.** `TRACKING_SB` has 64 `TRKNORX2` pairs, one per
  two data rows' wordlines. `WL_TK` drives 8 of them (`XTRKNORX2_0`–`7`,
  16 cells); the other 56 tie it to `TIEL`. `TKBL_TRKPRE` precharges `TRKBL`.
- **Reset and sense.** In `RESETD_884_M4_SB`:
  - the controller-delayed `RTKB` fires the tracking wordline driver
    (`BLTRKWLDRV`);
  - SAE (`WLP_SAE`) needs `TRKBL` falling, `RTKB` and the latched
    write-enable pin `WEBXL3A` together in one NMOS stack, so it is
    mode-gated. That pin's polarity was not traced;
  - the clock reset `RSTCK` is `TRKBL` falling AND its copy delayed by
    `RESETD_WTSEL_SB_NEW`, where pins `WTSEL[1:0]` select the delay.
    `WTSEL[2]` selects a shorter path from `RTKB`.
  - Nothing in `RSTCK` is gated by WEB. The write's extra time is a
    pin-selected delay after the read tracking bitline, not a sensed write.
- **No other candidates.** The only other `*WT*` block is `AWTD_M4_SB`, a
  two-inverter buffer of the `AWT` input pin. The GDS tracking cells are all
  bitline, wordline or precharge cells: `TKBL_*`, `MCB_TKBL*`,
  `HALF_TRKBL_SB_SD`, `TRKNOR*`, `TRKWL_BLK_L/R`, `TKBL_TRKPRE_*` and
  `YEDGE_TK`.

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

### 2.8 T4: dummy decode path (`TIME_CONTROL(tracking_decode=True)`, decision 15; layout and post-layout in 6.2)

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
- **Floorplan (built in round 8, 6.2).** A decoder band holds exactly one
  3-to-8 slice, so the dummy is controller-local: gates in the controller
  frame, launch and fold-back trunks as M5 hairpins in the decoder's left pad.
- **Identity.** Flag-off decks are identical (6T 16×4, 32×32, 64×132, 512×32;
  10T 32×32, 128×256). Flag-on decks build on 6T 16×4, 32×32, 64×132 (split),
  512×32 and 10T 32×32, T4+T5 on 6T 32×32. Since round 8 the dummy path is an
  instance inside TIME_CONTROL, and the 6T 512×32 flag-on macro builds (6.2).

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
- **Criterion**: measured post-layout in round 8 (6.2).

### 2.9 T5: write tracking column (deleted, decisions 24 and 26; history)

T5 (decision 16) was an opt-in netlist (`TIME_CONTROL(tracking_write=True)`,
committed in 2383770). The column was a data-column bitline pair in the tracking
pair's second slot with one self-resetting tracker cell in the top row. A
replica write driver wrote 1 into it on every write. Its wordline was
AND(`wl_en` at its row, tracking riser), and its Q returned through a line
driver; settled for two stages, it replaced `write_completion_stages`. The
design text is at `git show a01f980:docs/design/timing/TRACKING_CONTROL_V2_3_2.md`.

The TSMC reference has no write tracking (1), so T5 left the round. The code
was then deleted: `write_tracking.py`, the testbench, MC-testbench, factory
and TIME_CONTROL hooks, and the local `schematic_fs` options. Decks without
the flag are byte-identical before and after the deletion: 6T 16×4, 32×32,
64×132 and 512×32; 10T 32×32 and 128×256; the T4 deck on 6T 32×32; and 6T
32×32 at 4:1 (`outputs/v232/t5del`).

Why it was dropped: the lead (tracker Q at mid-rail minus the last data cell's
flip) went negative on tall and wide shapes. Runs used a FineSim schematic and
the unchanged scorer; `t5c`, `t5d` and `t5e` are under `outputs/v232/`.

| Shape (clock, ns) | Corner | Min lead, no load (ps) | Row-matched load ×1.25 | ×2.0 |
| --- | --- | --- | --- | --- |
| 6T 32×32 (6.45), 19 cases | all | +19.6 … +75.6 | — | — |
| 6T 512×32 (14.70) | FF / SF −40 °C | **−7.3 / −4.1** (SS +107) | — | not run |
| 6T 256×128 (13.00) | FF / SF −40 °C | **−13.7 / −14.8** | −0.5 / +1.5 | +5.9 / +9.4 |
| 6T 512×128 (19.50) | FF / SF −40 °C | **−24.9** / — | — | **−2.0** / +6.6 |
| 6T 256×128, calibrated RC | FF −40 °C | — | — | **−44.4**, scorer fails 12 checks |

- **Calibrated run.** The same calibrated case without T5
  (`outputs/v232/cal/off_6T_256x128`) passes. The 12 failures were T5's:
  driver release after the wordline was −59 ps with T5 against −6.5 without.
- **Predictions missed.** The ×2.0 predictions were 512×128 FFc +10 … +18
  and calibrated 0 … +4. The slower tracker wordline also slows the tracker's
  own flip.
- **Never built.** The 3.0× scale the user chose on 2026-12-06 was never built.
- **Patch.** The load change is at
  `outputs/v232/t5e/t5_row_load_decision22.patch`.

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

**The 512-row conflict (resolved by the supply).**

- 57 more stages would cost about 2.0 ns at SS. 6T 512×32 already reaches
  `recovered` at 13.98 ns of its 14.70 ns entry, so that sizing would change a
  clock that decision 12 holds.
- Decision 18 put the supply first, and the measurement showed the tail is
  supply. With ideal VDD/VSS the margin is +280 … +306 ps at 16 stages, and
  with the precharge VDD feed (2.11) it is +240 … +261 ps.
- The 6T 512-row class keeps its 16 stages, and the lookup is unchanged.
- The 10T 32-row margin turns positive too: +234 … +297 ps with an ideal
  supply and +229 … +293 ps with the feed. Its +3 stages are not needed.

### 2.11 Precharge VDD feed (`power_grid.precharge_vdd_feed`, decision 18)

**Diagnosis** (`outputs/v232/pl6`, 6T 512×32, FF −40 °C):

- The restore tail is the local VDD, not the bitline RC. The sense-group VDD
  sags to 0.82 V about 100 ps after PRE turns on and recovers with
  τ ≈ 540 ps, and every bitline follows it within millivolts.
- R_eff is the resistance from the supply pins to the precharge sources
  (`XPRECHARGE_*:s`), solved on the DSPF supply net with
  `dev/v232/supply_r.py`. It is 36.8 Ω on 6T 512×32 (unsplit 6T 32×32 34.4,
  split 18.9; unsplit 10T 32×32 55.0, spread 24.8–71.7). Each slot pair's
  70 nm M1 rail reaches its M4 bar through one via1 + via2 (2 × 88 Ω), and the
  bar runs alone to the right root trunk.

**Ceiling.** `postlayout_run --ideal-supply` ties every VDD/VSS extraction
node to the ideal source on the unchanged layout4 macros:

- 6T 512×32 FFc: the margin goes from −635 … −674 to +280 … +306 ps. The
  bitlines reach 0.96 VDD about 150 ps after far PRE turns on (was about
  1.14 ns).
- 10T 32×32 FFc: the margin goes from −30 … +37 to +234 … +297 ps.
- 10T 32×32 SS hold at 6.50 ns **still fails** with ideal supply: the idle
  admit in cycle 3 is still late. Its 7.00 ns need (4.1) is controller timing,
  not supply. (That was the generic 35.6 µm frame. The recorded 26.9 µm frame
  with the feed passes the full gate at 6.50 ns, 7.3.)

**Feed.**

- An M2 strip over the precharge VDD rail takes via1 cuts along its length.
  Via2/via3 cuts reach the M4 bar wherever M3 is free.
- At each array VDD stack site (every fourth column), an M6 drop joins the bar
  to the M8 strap's M6 pad. Where the M6 PRE strap crosses the band (256+
  columns), the drop is an M5 line instead.
- Spans without an array VDD strap (10T banks) get their own M8 bus between
  the precharge band and the core. The bus spans the periphery and the half's
  vertical M8 VDD strap and joins that strap, with one drop per four columns.
- A bus takes the lowest clear M8/M7 track where at least 3/4 of its windows
  can drop. The first r7g build took the lowest clear track only, and on 10T
  128×256 that left the left-half bus over M6 where no drop fits: 0 of 32
  drops. The global "half the sites" check let it pass.
- The feed runs after the write VSS buses and the PRE straps, so their tracks
  are unchanged.
- Too few cuts, or drops at fewer than 3/4 of any one span's sites, raises an
  error.

Macro builds and trees:

- The measured 6T macros were built from `XRAM-snap-r7e`, and 6T 64×132 and
  32×256 from `r7f`. Rebuilt from `XRAM-snap-r7g` (the final feed code), all
  four 6T shapes are XOR 0, so their evidence carries over.
- The 10T macros come from `r7g`. 10T 128×256 is rebuilt from `r7h` (bus
  height fix) and verified separately (see the table).

| Macro (feed) | DRC / LVS | R_eff Ω: before → feed | Restore margin FF −40 °C (ps): before → feed | Scorer |
| --- | --- | --- | --- | --- |
| 6T 32×32 (6.45 ns) | 0 / CORRECT | 34.4 → 3.9 | +83 … +153 → +191 … +279 | FFc pass |
| 6T 512×32 (14.70 ns) | 0 / CORRECT | 36.8 → 6.8 | −635 … −674 → **+240 … +261** | FFc pass (61 242 checks) |
| 10T 32×32 (6.50 ns) | 0 / CORRECT | 55.0 → 6.07 (3.2–7.7) | −30 … +37 → +229 … +293 | FFc pass (26 842 checks) |
| 10T 128×256 (`r7h`, 64 M5 drops) | 0 / CORRECT | `r7g` (left bus without drops) 5.79 → 4.49 (1.2–6.6); left half 6.75 → 4.13, right 4.83 | not simulated | — |
| 6T 64×132 (split), 6T 32×256 (64 M5 drops) | 0 / CORRECT | not extracted | not simulated | — |

Predictions were written before each run (`outputs/v232/sup/predictions.md`):

- 512×32 came in at +240 … +261 against a predicted +100 … +250, just above
  the top.
- 32×32 grew about 100 ps, where the prediction said "slightly".
- 10T 32×32 came in at +229 … +293 against a predicted +150 … +280.
- On 10T 128×256 the undropped `r7g` left bus cost the left half 2.6 Ω, not
  the predicted 15 Ω or more; the path that still fed it was not traced. In
  each half the resistance falls toward the half's right edge. The `r7h`
  mean, 4.49 Ω, is below the predicted 5 … 9 Ω.

Peak supply compression in the scorer is 0.062 V (512×32; it was 0.074),
0.064 V (6T 32×32) and 0.110 V (10T 32×32; it was 0.133).

**6T 512×32 SS 125 °C mixed** on the feed macro (14.70 / 11.15 ns, compared
with `pl6` by `pl_table.py`):

- The scorer passes all 61 242 checks.
- Every ordering margin is within 2 ps of before.
- The sense margin (0.6 V) and hold (89 mV) are unchanged, and the access
  time is 9 979 ps (+4).
- `recovered` arrives 240 ps earlier: 13 739 against 13 979 ps.
- The restore margin is +948 … +1 300 ps (was +188 … +383).

This matches the prediction (positive at 16 stages, read deadline and sense
margin within 5 %). Decision 17 therefore needs no extra 512-row stages.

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
16. (2026-12-05; superseded by 24 and 26) T5 is built: a tracking cell at the far end of the tracking
    column that flips on every write, a replica write driver and a reset;
    write completion fires when the cell flips. Schematic with its hazard case
    and negative control first, then layout and post-layout; opt-in.
17. (2026-12-05) T6 adds no circuit: the restore tail is sized per class at
    FF −40 °C from post-layout traces; the 512-column supply sag stays a
    power-grid item.
18. (2026-12-05) The 512-row restore tail against decision 12: fix the supply
    first (power grid), then re-measure the tail post-layout before sizing
    anything.
19. (2026-12-05; narrowed by 25) Round scope: every open item (T5 then T4 with layout and
    post-layout, the clock round with the tables decision 12 froze, mux 4:1
    and 8:1 layout, density and parasitic calibration).
20. (2026-12-05; lapsed with 24) T5 has no write timeout: it relies on the
    tracker always flipping (2.9, `wtrack_stuck`).
21. (2026-12-05) Merge the round's branch into main and push when the round
    is verified and committed.
22. (2026-12-05; lapsed with 24) The T5 tracker's wordline gets a row-matched
    dummy load (MOS capacitors beside the tracker; no row, no column, reads
    unchanged), not a dummy wordline row, a far tracker column, a `wl_en`
    return for the RWL or a criterion relaxed to the observed flip.
23. (2026-12-06) T4 layout is deferred. The survey and its blockers (6) are
    the next round's plan.
24. (2026-12-06) "Check does the reference layout (TSMC28nm SRAM) have the
    write tracking circuits? If it doesn't, remove T5 from this plan." It does
    not (1). T5 leaves the round, together with the 3.0× load scale chosen the
    same day, which was never built.
25. (2026-12-06) Close the round now: commit the feed, the T5 closure and the
    docs, merge to main and push. The next round takes mux 4:1/8:1 layout,
    density, parasitic calibration and then the clock round.
26. (2026-12-06) Delete the T5 opt-in code; decks without the flag must stay
    byte-identical (2.9).
27. (2026-12-06) 4:1/8:1 layout keeps the replica's full `COLUMNMUXN` netlist
    and widens the tracking periphery: +1 slot at 4:1, +3 slots at 8:1.
28. (2026-12-16) Next round: 4:1/8:1 mux layout, the T4 layout blockers,
    density, calibration, then the clock round; close every item left in the
    plan, then delete the other worktrees, merge into `main` and push (6).
29. (2026-12-18) Test whether the precharge-off guard alone covers the decoder
    (the T4 bypass at the other corners) and shorten the setup chain instead
    of adopting T4: two stages for every row class, judged by decision 15
    (1.0× and held, every corner, post-layout). The V2.3.0 1.5× reserve becomes
    informational. Verify on several array sizes (7).
30. (2026-12-18) Fix the 32×32 items: the two 32×32 8:1 macros that did not
    build, T4 at 32×32 and the 10T 32×32 class clock (7.3).
31. (2026-12-18) When the round is done, merge into `main`, commit and push.
32. (2026-12-18) Narrow arrays are accepted as they are: the minimum is 32
    columns (8.1).
33. (2026-12-18) The PRE release / admission race is accepted and stays in
    the docs. PRE is not gated on `access_admit`: that changes every deck,
    the published ones included (8.6, 8.8).
34. (2026-12-18) T4 stays opt-in; fix its 32×32 routing (8.5).
35. (2026-12-18) Rerun the 6T 256×32 FS hot corner and debug the hang (8.2).
36. (2026-12-18) Priorities: first simpler control logic and guards, then a
    more compact layout for 6T and 10T, larger arrays first; then merge into
    `main` and push (8.3, 8.4).
37. (2026-12-19) 10T 512×32 stays as shipped: old chain counts, generic
    frame, folded decoder, decision-15 margin +10 ps at SF −40 °C. No unfold
    and no extra precharge-off stages; 10T has no measured clock from 256
    rows, so the shape is not qualified (8.4, 8.8).

## 4. Post-layout evidence (Calibre R+C+CC, FineSim, unchanged scorer)

### 4.1 Unsplit macros (the default floorplan below 64 rows or when rows > cols)

Macros under `outputs/v232/layout4`. 6T 32×32 and 16×4 come from the tree of
the time; 6T 32×256, 32×512 and 10T 32×128 come from the tree before the last
via-enclosure check in `power_grid.Grid.stitch`. All are DRC clean. They
predate the precharge VDD feed (2.11), and the reruns on feed macros are
listed there; the 19/19 and 16/19 results here are pre-feed. Runs are under
`outputs/v232/pl6` (`XRAM-snap-u2`), at table clocks unless marked. PNG
previews were checked for every macro.

| Macro | Area µm² (split, change) | DRC / LVS | Post-layout |
| --- | --- | --- | --- |
| 6T 16×4 | 1 178.8 | 0 / CORRECT | not simulated |
| 6T 32×32 | 2 597.8 (2 516.3 placement-only, +3.2 %) | 0 / CORRECT | **19/19** at 6.45 / 4.15 ns |
| 10T 32×32 | 6 288.9 (5 555.3, +13.2 %: generic frame search); recorded frame 5 799.7 (+4.4 %, 6.3) | 0 / CORRECT | **16/19** at the 6.50 / 4.30 ns entry: SS hold, masked and stopped fail `recovered` at an idle admit; **3/3 at 7.00 / 4.65 ns**; recorded frame **19/19 at 7.00 / 4.65 ns** (6.5) and **19/19 at 6.50 / 4.30 ns** (7.3) |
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
6.50 ns period. The ideal-supply ceiling (2.11) confirms that this need is
control timing: the SS hold case still fails at 6.50 ns with ideal VDD/VSS. The other unsplit 10T classes (32×64, 32×128, 64×32, 128×32,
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

## 6. Round 8 (2026-12-16, decision 28)

The open-item list this round closes (survey detail of 2026-12-06) is at
`git show 54289a4:docs/design/timing/TRACKING_CONTROL_V2_3_2.md` (section 6).

Closure criteria for this round (written 2026-12-16 before the work):

- **Mux 4:1 / 8:1 layout**: 2:1 decks byte-identical and 2:1 macros GDS XOR 0
  against the feed builds; 4:1 and 8:1 macros DRC 0, LVS CORRECT and PNG
  checked on split and unsplit, 6T and 10T, including one 256-column shape
  and one 32-data-bit shape; post-layout cases that switch every select pass
  the unchanged scorer, and a select negative control fails.
- **T4 layout**: the dummy decode path inside TIME_CONTROL with flag-off
  identity; decision 15 measured post-layout at every corner on 6T 512×32
  with `held` true and the bypass control failing. If infeasible or slower,
  the numbers go to the user (not closed by a doc edit).
- **Density**: a routed unsplit 10T 32×32 frame recorded, with the area
  change; separation slot, trunk distance and left return column measured.
- **Calibration**: a named opt-in profile with acceptance numbers written
  before the runs, including a 512-class shape.
- **Clocks**: the tables carry a mux-ratio dimension; every published clock
  is confirmed post-layout on the frozen tree (decision 4: every ratio).

Calibration acceptance (written 2026-12-16 08:50, before any calibration run).
The named opt-in profile `freepdk45_v232_calibrated` adds device terms to its
route models: MOS junction geometry (0.14 µm end diffusion) and a per-terminal
capacitance on TIME_CONTROL's internal nets, fitted on the extractions of the
route fit set (6T 32×32, 64×132, 32×512; 10T 32×32). Held out: 6T 512×32 (the
512-row class) and 6T 64×128 4:1. On every held-out case with a post-layout
trace (512×32 SS and FF −40 °C mixed, post-feed macro; 64×128 4:1 SS and
FF −40 °C walks):

- (a) the 50 % edge times after CLK of `wl_en`, `s_en`, `sa_iso`, PRE and
  `w_en` at the controller, rising and falling, in the first read and the
  first write cycle: calibrated schematic over post-layout within 0.85–1.15
  for every edge, median 0.95–1.05;
- (b) the scorer verdict equals the post-layout verdict on every case;
- (c) the default (uncalibrated) schematic's ratios are reported beside them.

If (a) or (b) fails, the profile stays opt-in and is not evidence; the numbers
are reported.

### 6.1 Mux 4:1 and 8:1 layout (closed)

The bank and controller take N:1 (decision 27): N/2 pair slots per group (one
SA, SA_IN/SA_INB joined across slots), N select bars per band at distinct
heights, control trunks for 4 + N nets, the replica `COLUMNMUXN` over N/2 slot
widths (its further sense slots tied off), N:1 ports and macro views (width,
depth, name), and `max(2, N)` tracking leads in the netlist. Fixes found by the
builds:

- **Select crossings (unsplit).** An unsplit bank gives every control bar an M6
  crossing over the whole controller channel, and the planner lands every
  drive pin at the frame's right edge. At 8:1 the 16 select crossings formed
  two 2.4 µm M6 walls over the controller; on 10T 32×32 the `rbl` and
  `wl_en_bar` pins below a wall shared one M4/M5 exit and ripped each other up
  without end at every frame width tried (exit analysis:
  `dev/v232r8/pp_exits.py`). At N > 2 a select crossing now stops 1 µm left of
  the channel's right edge (`SELECT_CROSSING`), and the bar's owner is
  identified inside that stub. The unsplit 4:1 macros were rebuilt with it.
- **10T tracking sense slots** start 20 nm further right (two slot-left M2 ends
  faced 60 nm apart, Metal2.2).
- **Sense-band rails.** An N:1 sense slot starts with its select row; the
  supply-bus roles take the band's lowest VSS rail as the slot's bottom rail
  (10T 64×128 8:1 raised "Unexpected … supply rails").
- **Frame width.** N > 2 controllers get a wider minimum frame
  (`MUX_FRAME_EXTRA`: +1.8 µm at 4:1, +3.6 µm at 8:1).

Macros (Calibre DRC/LVS, R+C+CC extracted, PNG checked; built from the round's
tree and rebuilt from the final tree with GDS XOR 0, 6.6, except 10T 64×128 4:1,
which was built from the final tree):

| Macro | Floorplan, data bits | Area µm² (2:1 of the same shape) | Frame µm | DRC / LVS | Post-layout |
| --- | --- | --- | --- | --- | --- |
| 6T 32×32 4:1 | unsplit, 8 | 2 820.0 (2 597.8) | 26.3 | 0 / CORRECT | **21/21 at 6.45 / 4.15 ns** (the 2:1 class clock) |
| 6T 512×32 4:1 | unsplit, 8 | 21 864.4 (21 085.1) | 40.0 | 0 / CORRECT | — |
| 6T 32×256 4:1 | unsplit, 64 | 14 034.2 (13 751.1) | 79.2 | 0 / CORRECT | R_eff 3.76 Ω |
| 6T 64×128 4:1 | split, 32 | 10 489.8 | 42.5 | 0 / CORRECT | SS and FF −40 °C walks pass (41 402 checks each, 9.70 / 6.65 ns); SEL2 tied low fails 846 checks, every cell failure at input 2 |
| 10T 32×32 4:1 | unsplit, 8 | 6 707.6 (5 799.7) | 37.4 | 0 / CORRECT | **21/21 at 7.00 / 4.65 ns** |
| 10T 64×128 4:1 | split, 32 | 27 848.5 | 38.3 | 0 / CORRECT | not simulated (built from the final tree) |
| 6T 32×64 8:1 | unsplit, 8 | 4 708.3 | 28.1 | 0 / CORRECT | **23/23 at 6.75 / 4.40 ns** (the 2:1 class clock) |
| 6T 512×32 8:1 | unsplit, 4 | 23 489.2 (21 085.1) | 40.3 | 0 / CORRECT | — |
| 6T 64×128 8:1 | split, 16 | 10 985.1 | 40.5 | 0 / CORRECT | — |
| 10T 32×64 8:1 | unsplit, 8 | 11 294.8 | 39.2 | 0 / CORRECT | **23/23 at 7.20 / 4.85 ns** |
| 10T 64×128 8:1 | split, 16 | 29 011.5 | 39.2 | 0 / CORRECT | SS and FF −40 °C walks pass (two each, 40 938 checks each, 9.10 / 6.10 ns); SEL2 tied low fails 507 checks, all at input 2 |

Shapes that do not build (open, 6.7):

- **10T 32×32 8:1** routes since the select stubs (39 rip-ups) but keeps two
  Metal9.2 errors: a same-net diagonal notch (corners 0.70 µm apart) in one
  controller M9 net, which the notch fill does not close and a bounding-box
  fill cannot (foreign M9 within 0.8 µm).
- **6T 32×256 8:1**: on all three frame candidates (71.8–74.2 µm) a `clk_buf`
  same-net gap at an M9 terminal survives the heal rounds. 6T 32×256 4:1
  (79.2 µm) builds.
- **6T 32×32 8:1** (four data bits): TIME_CONTROL's own router does not
  converge on the 28.1 µm frame (236 units): 400 rip-ups per attempt among
  many nets, no two-net deadlock; stopped after 3.5 h (633 rip-ups).
- **6T 64×256 8:1** (split, 32 data bits): the same on a 44.3 µm frame (715
  units); stopped after 7 h (832 rip-ups). This build started on the round's
  early tree; split banks do not use the select stubs.

R_eff on the 256-column N:1 extraction (6T 32×256 4:1, `dev/v232/supply_r.py`,
VDD from the supply pins to the 512 precharge sources): 3.76 Ω (3.28–3.77), in
line with the 2:1 feed macros (2.11): the precharge VDD feed holds at N:1.

### 6.2 T4 layout (decision 15; built, the control does not fail: the user's decision)

The dummy decode path now has a layout inside TIME_CONTROL (71d09fc). Its
gates sit in the controller frame. The launch and fold-back trunks run as M5
hairpins in the decoder's left pad (`decode_tracking_trunks`, `_dummy_hairpins`).
The kept trunk wires are read as one union in the LVS source. Rows of
decoder-sized dummy gates needed the controller's tie-off and output-jog rules
(63f32d4). Flag-off decks and macros are unchanged (6.6). The 6T 512×32 2:1
flag-on macro is DRC 0 / LVS CORRECT at 19 048.4 µm² against 21 085.1 µm²
flag-off (−9.7 %: the 118-stage setup chain is gone). This is the only T4
layout verified. A 6T 32×32 build on the round's early tree was stopped while
routing, and a split bank raises (`compact_center`: the dummy is laid out
beside a left-edge decoder only).

Post-layout, flag-on against flag-off (both macros at 14.70 / 11.15 ns, every
`DEC_WL` probed; `outputs/v232/r8/t4pl`, `dev/v232r8/t4_compare.py`; ps after
the access phase). Margin 1.0× is decision 15's: `wl_en` minus the last decoder
output within 0.1 VDD, valid with `held`. Margin 1.5× is the V2.3.0 reserve the
scorer reports as `decoder_setup_reserve` (not a pass condition). Predictions
were written first (`t4pl/predictions.md`).

| Corner, pattern | Scorer (and strict): chain → T4 | Decoder settle, max | `wl_en` | Margin 1.0×, min | Margin 1.5×, min | Held |
| --- | --- | --- | --- | --- | --- | --- |
| SS 125 °C, mixed | pass → pass | 766 → 835 | 3 986–4 007 → 1 712–2 264 | 3 220 → 877 | 2 837 → 459 | 9/9 → 9/9 |
| SF −40 °C, first read | pass → pass | 391 → 417 | 1 608–1 611 → 628–905 | 1 219 → 211 | 1 024 → 2 | 9/9 → 9/9 |
| FS 125 °C, mixed | pass → pass | 633 → 699 | 3 470–3 474 → 1 474–1 959 | 2 837 → 775 | 2 520 → 426 | 9/9 → 9/9 |
| FF −40 °C, first read | pass → pass | 317 → 333 | 1 284–1 287 → 488–743 | 968 → 155 | 809 → −12 | 9/9 → 9/9 |
| FF 125 °C, mixed | pass → pass | 480 → 526 | 2 552–2 565 → 1 061–1 442 | 2 072 → 535 | 1 832 → 272 | 9/9 → 9/9 |
| Bypass control (T4 macro, `dec_track` shorted to `dec_launch`), FF −40 °C, first read | pass | 334 | 466–743 | 133 | −34 | 9/9 |

- **Decision 15 holds at every corner.** Every access holds, and the scorer
  passes at all five corners, strict pass included (the bypass too).
- **T4 is faster.** It opens `wl_en` 0.54–2.3 ns earlier than the chain: 0.80 ns
  for reads at FF −40 °C, 0.98 ns at SF −40 °C, about 2.2 ns at SS. Whether a
  shorter clock follows was not run (decision 12 keeps the clocks).
- **The reserve is tight.** The 1.5× reserve falls to −12 ps at FF −40 °C
  (chain +809 ps) and +2 ps at SF −40 °C. The decoder settles 16–69 ps later with
  T4 because the dummy's launch also loads the row address buffer.
- **The bypass control does not fail.** It shorts `dec_track` to `dec_launch`
  (1 Ω; `dec_track` then follows `dec_launch`, and `access_settled` rises at
  81–89 ps). At FF −40 °C every access still holds: `wl_en` opens at 466 ps for
  reads, 22 ps before T4's 488 ps. The precharge-off guard holds it:
  `pre_on_settled` falls at 334 ps, when the last decoder output settles, and
  the logic after it adds about 130 ps. Margins are +133 ps (1.0×) and −34 ps
  (1.5×; `decoder_setup_reserve_passed` false). So at FF −40 °C the dummy adds
  about 22 ps over the guard. This one case does not show whether the guard
  alone covers the decoder elsewhere: at SF −40 °C and SS, `pre_on_settled`
  falls 23–33 ps before the last decoder output settles.

Against the closure criterion (held at every corner and a failing bypass),
T4 is not closed. It is built and faster, and it holds at every corner, but
its control does not discriminate at FF −40 °C. `tracking_decode` stays
opt-in. Whether to adopt it, or to shorten the setup chain instead, is the
user's decision (6.7).

### 6.3 Density (closed)

- **Recorded unsplit 10T frame.** The generic frame search widens every 10T
  controller frame to 35.6 µm. A routed 26.9 µm frame (decoder pad 500 nm,
  channel extra 6.2 µm) is DRC 0 / LVS CORRECT at 5 799.7 µm² against
  6 288.9 µm² (−7.8 %; the unsplit cost against the split placement-only
  estimate falls from +13.2 % to +4.4 %). A 28.7 µm frame (5 900.9 µm²) also
  passes; 25.1 µm (5 698.5 µm²) left one Metal6.5 error in the controller
  routing. `generate()` tries the recorded frame first for unsplit 2:1 10T
  32×32 (`_10T_UNSPLIT_FRAMES`) and reproduces the verified build (GDS XOR 0,
  `outputs/v232/r8/dens`). It passes the 19-case gate at 7.00 / 4.65 ns (6.5).
- **Separation slot and trunk distance.** Each is one column pitch through the
  bank. As a share of macro area (arithmetic from `layout.json`: pitch × bank
  height over macro area): 6T 32×32 1.23 %, 512×32 1.19 %, 64×132 0.46 %,
  32×256 0.23 %. A 10T bank holds its 6T-pitch tracking column and separation
  slot (with the supply trunks and the RWL riser) in 2 250 nm plus a 400 nm
  gap: 1.2 % at 32×32, 0.25 % at 128×256. Both stay: the separation slot keeps
  a cell from sharing the tracking column's WL poly pads, and the trunk slot
  carries the supply drops.
- **Left return column.** It exists only with T3 (`pre_far_left`), whose four
  M5 returns use the space left of column 0. Default decks have no T3, so a
  default build pays nothing for it; the +250 nm in 2.2 applied to the T3
  floorplan of the time.

### 6.4 Calibration (closed: the profile stays opt-in)

The named profile `freepdk45_v232_calibrated` gained a `devices` block
(`sram_compiler/calibration.py`): MOS junction geometry with a 0.14 µm end
diffusion, and capacitance to ground on TIME_CONTROL's nets per gate pin
(53.6 aF), per diffusion pin (58.1 aF on a signal net, 160.8 aF on a stack
node) and per local signal net (1.121 fF), least-squares on the controller
nets of the route fit set. Edge ratio schematic / post-layout
(`dev/v232r8/cal_compare.py`, `outputs/v232/r8/cal`):

| Held-out case | Default: min / median / max | Calibrated: min / median / max | Verdicts (calibrated = post-layout) |
| --- | --- | --- | --- |
| 6T 512×32, SS mixed | 0.46 / 0.56 / 0.58 | 0.66 / 0.78 / 0.88 | pass = pass |
| 6T 512×32, FF −40 °C mixed | 0.38 / 0.48 / 0.50 | 0.52 / 0.69 / 0.81 | pass = pass |
| 6T 64×128 4:1, SS walk | 0.41 / 0.48 / 0.50 | 0.56 / 0.73 / 0.77 | pass = pass |
| 6T 64×128 4:1, FF −40 °C walk | 0.23 / 0.33 / 0.37 | 0.30 / 0.55 / 0.63 | pass = pass |

(b) holds and (a) fails on every case: the device terms recover about half of
the gap; the rest is wiring the profile does not model (top-level nets,
cell-internal R, supply drop). The profile stays opt-in and is not evidence.
The calibrated runs tripped `check_sources` (a worktree edit mid-run) and were
re-scored from their traces (noted in each `result.json`).

A `devices` field first entered `InterconnectConfig.to_dict()` as `None` and
changed every default physical key, so lookup-mode clocks refused their frozen
baselines; `to_dict()` now drops it when unset (4c29ec4).

### 6.5 Clocks (closed: confirmed entries published)

The FakeRAM timing lookup now has a mux-ratio dimension: one block per cell
and ratio, `overlapped_recovery_fakeram[_10t][_m4|_m8]` (6891fca). A block with
`coverage: exact` resolves only the shapes it lists (03a3035); every other
shape, ratio or cell raises and needs `--period`. Each published entry passed
the full gate post-layout on a macro the final tree reproduces (GDS XOR 0, 6.6): 19 cases at 2:1,
plus the select walks at N:1 (21 at 4:1, 23 at 8:1), FineSim, unchanged
scorer. Its anchor budget is the clock over 1.1, so the compiler returns
exactly the confirmed clock.

`dev/v232r8/fakeram_blocks.py` writes the blocks, and they resolve through
the compiler (`fakeram_check.py`) and the CLI. The receipts are in
`docs/data/FAKERAM_CLOCKS_V2_3_2.json` (`fakeram_evidence.py`). The clocks
apply to decks without the local series RC (`--no-w-rc`, `W_RC = False`),
the configuration the macros were extracted from. The default `W_RC = True`
deck has a different physical key, and the lookup refuses it.

| Cell, ratio | Shape | Clock / read deadline (ns) | Macro (`outputs/v232/…`) | Cases | Worst margin (ps): select / read compl / WL off→sense / write compl; hold mV | Decoder reserve 1.5×, first read (ps) |
| --- | --- | --- | --- | --- | --- | --- |
| 6T 2:1 | 32×32 | 6.45 / 4.15 | `sup/mac_6T_32x32` (feed macro) | 19/19 | 345.2 / 50.2 / 97.5 / 211.7; 73.6 | 109 / 133 |
| 10T 2:1 | 32×32 | 7.00 / 4.65 | `r8/dens/f10T_32x32_e6200` (recorded frame) | 19/19 | 408.4 / 64.2 / 83.1 / 162.1; 70.2 | 156 / 188 |
| 6T 4:1 | 32×32 | 6.45 / 4.15 | `r8/t4l/mac_6T_32x32_m4s` | 21/21 | 293.6 / 36.7 / 72.2 / 215.2; 81.3 | 90 / 106 |
| 10T 4:1 | 32×32 | 7.00 / 4.65 | `r8/t4l/mac_10T_32x32_m4s` | 21/21 | 391.2 / 59.8 / 60.6 / 157.9; 78.9 | 182 / 220 |
| 6T 8:1 | 32×64 | 6.75 / 4.40 | `r8/t4l/mac_6T_32x64_m8` | 23/23 | 368.6 / 68.9 / 61.5 / 247.7; 85.8 | 203 / 215 |
| 10T 8:1 | 32×64 | 7.20 / 4.85 | `r8/t4l/mac_10T_32x64_m8` | 23/23 | 364.9 / 88.2 / 76.8 / 206.4; 80.6 | 188 / 187 |

Decoder reserve columns: FF −40 °C / SF −40 °C. The 6T 2:1 and 4:1 32×32 and
the 6T 8:1 32×64 entries run at the frozen 2:1 class clock of their shape
(`overlapped_recovery`). The 10T entries are published 0.5 ns above the 10T
2:1 class (6.50 ns at 32×32, 6.70 ns at 32×64). 10T 32×32 2:1 fails its class
clock (16/19, 4.1: unsplit 10T recovery); the 10T 4:1 and 8:1 macros were not
tried at the class clock. (Round 9: the 16/19 was the generic-frame macro; the
recorded-frame macro passes at 6.50 ns and the entry is now 6.50 ns, 7.4.)

The verdict is the scorer's, whose control checks use the device-off level
(0.2 VDD). Its strict 0.1/0.9 VDD pass is recorded per case in the receipts.
Five entries pass it in every case. 10T 32×64 8:1 fails it in 20 of 23 cases,
on columns 32–63 (the half away from the controller): 160–808 checks per case
of `sa_iso` and PRE overlapping an active enable, plus `s_en` lifting above
0.1 VDD during writes. V2.3.0 published clocks with strict failures in some
cases (12 of 219 in `GUARD_TRIM_V2_3_0.json`, 4 of 53 in
`EXACT_6T_CLOCKS_V2_3_0.json`), but never this widespread.

Not published: every other shape, ratio and cell. 6T 512×32 2:1 passed the five
flag-off corners of 6.2 at 14.70 / 11.15 ns, and the 64×128 N:1 macros passed
their select walks at diagnostic clocks. Neither ran the full gate, and a
512-row gate case costs 4–5 h. An exact block's envelope is its largest
listed shape, so an unpublished shape inside the 512×256 class envelope can
be refused as "outside the supported array envelope of 32 rows by 32
columns"; that, too, means "use `--period`". The `overlapped_recovery`
class tables stay as the frozen V2.3.0 record; FakeRAM decks do not use them.

### 6.6 Checks on the final tree

- **2:1 identity.** The decks of 11 configurations (6T 16×4, 32×32, 32×512,
  512×32, 64×132; 10T 32×32, 64×36, 128×256; three `main_sram.py` CLI decks)
  are byte-identical between the round's start (54289a4) and the final tree
  (`dev/v232r8/deck_identity.sh`, `outputs/v232/r8/gate/ident_start.out`).
  The 2:1 macros 6T 32×32, 512×32, 64×132 and 10T 32×32, rebuilt at 85c9b98,
  are GDS XOR 0 against the post-feed builds and the recorded 10T frame
  (`gate/xor21.out`); 322e0d7 adds 0 at 2:1 (`MUX_FRAME_EXTRA[2]`).
- **N:1 and T4.** The ten earlier macros of 6.1 and the T4 macro of 6.2,
  rebuilt from the final tree, are GDS XOR 0 against their verified builds
  (`gate/xorN.out`, `gate/xorN2.out`), and their source decks equal fresh
  generations.
- **Unit tests** (local suite on a copy of the final tree with the published
  clocks, `XRAM-snap-r8b`): 494 tests, 35 failures and 2 559 errors. All 2 570
  failing IDs are among the 2 597 of round 7's end (one ID's text differs only
  because the `InterconnectConfig` repr now shows `devices=None`). The 27 that
  now pass are 32×32 screen-manifest cases, which resolve through the new
  FakeRAM clocks. Nothing that passed before fails.

### 6.7 Open items (next round)

Round 9 (7) settled the T4 question (decision 29), built both 32×32 8:1
shapes and republished the 10T 32×32 2:1 clock; what remains is in 7.6.

- **T4 (user decision).** T4 is built, holds at every corner and opens `wl_en`
  0.54–2.3 ns earlier. Its bypass control does not fail at FF −40 °C, and its
  1.5× reserve is −12 ps there (6.2). Options: adopt `tracking_decode` at 512
  rows, keep it opt-in, or test whether the precharge-off guard alone covers
  the decoder and shorten the 118-stage setup chain instead (bypass at
  SF −40 °C and SS first).
- **N:1 shapes that do not build** (6.1). Each ratio is covered by another
  shape:
  - 10T 32×32 8:1: `generate()` writes a macro, but it fails DRC with two
    Metal9.2 same-net notches.
  - 6T 32×256 8:1: `generate()` raises `RoutingError` at a `clk_buf` M9
    terminal.
  - 6T 32×32 8:1 and 6T 64×256 8:1: TIME_CONTROL routing did not converge in
    3.5 h and 7 h; the runs were stopped.
- **Clocks**: only the six exact shapes of 6.5 are published, and only for
  `--no-w-rc` decks. Other shapes need `--period`, or their own full gate on a
  final-tree macro (512-row cases cost 4–5 h each). A published 512-row clock
  also needs a `wl_en` return for the RWL driver (2.2). The 10T 32×64 8:1
  entry passes the verdict but not the strict pass on its far half (6.5); its
  far-end control edges deserve a look.
- **Calibration** (6.4): the device terms recover about half of the
  schematic-to-post-layout gap. Top-level nets, cell-internal R and supply drop
  remain unmodelled, so the calibrated profile is not evidence.
- **Unit tests**: the 2 570 failing local IDs predate this round (6.6).

## 7. Round 9 (2026-12-18, decisions 29–31)

Scope (user, 2026-12-18): test whether the precharge-off guard alone covers the
decoder at the corners round 8 did not run (the T4 bypass at SF −40 °C and
SS), and shorten the setup chain instead of adopting T4; verify on several
array sizes; fix the 32×32 items. The user chose the rule (decision 29): two
setup stages for every row class, judged by decision 15 at every corner
post-layout. All runs: Calibre R+C+CC extraction, FineSim, nominal devices,
unchanged scorer, five corners (SS mixed, SF −40 °C first read, FS hot mixed,
FF −40 °C first read, FF hot mixed) unless stated. Runs are under
`outputs/v232/r9`; predictions were written before the bypass runs
(`bypass/predictions.md`).

### 7.1 The precharge-off guard covers the decoder

`wordline_request` is AND(`access_request`, `access_settled`, `write_live`).
`access_request` is the precharge-off guard's output: far PRE observed off and
settled for `precharge_off_stages`. `access_settled` is the setup chain,
which starts at the raw access phase. On the round-8 flag-off 6T 512×32
traces the guard already rises after the last decoder output settles, at
every corner (`dev/v232r9/guard_edges.py`; ps after the access phase):

| Corner | Last decoder output settled (max) | `access_request` (max) | Guard after settle (min) | `access_request` → `wl_en` |
| --- | --- | --- | --- | --- |
| SS mixed | 766 | 1 170 | +386 | 295–297 |
| SF −40 °C first read | 391 | 493 | +100 | 104–105 |
| FS hot mixed | 633 | 1 013 | +374 | 249–250 |
| FF −40 °C first read | 317 | 418 | +100 | 82 |
| FF hot mixed | 480 | 766 | +277 | 176–177 |

The guard tracks PRE, not the decoder, so this lead is a property of the
macro, not of the circuit: on the T4 macro (a different controller frame)
it is only +47 ps at FF −40 °C and +27 ps at SF −40 °C.

**Bypass at the other corners.** The T4 macro with `dec_track` shorted to
`dec_launch` (`--patch decbypass`, 14.70 / 11.15 ns) has no decode delay
left in `access_settled` (it rises 113–282 ps after the phase), so only the
guard holds `wl_en`. Predictions came from the guard edges of the round-8 T4
traces (`bypass/predictions.md`, written before the runs); every measured
value is within 3 ps of them (ps after the phase; `wl_en`: reads–writes):

| Corner | Scorer (strict) | Decoder settle, max | `access_request`, max | `wl_en` | Margin 1.0×, min (predicted) | Margin 1.5×, min | Held |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SS mixed | pass (pass) | 835 | 1 005 | 1 302–2 266 | +470 (+467) | +52 | 9/9 |
| SF −40 °C first read | pass (pass) | 417 | 445 | 554–906 | +137 (+135) | −72 | 9/9 |
| FS hot mixed | pass (pass) | 698 | 882 | 1 133–1 960 | +438 (+435) | +88 | 9/9 |
| FF −40 °C first read (round 8) | pass (pass) | 334 | 381 | 466–743 | +133 | −34 | 9/9 |
| FF hot mixed | pass (pass) | 526 | 670 | 848–1 443 | +323 (+323) | +60 | 9/9 |

The guard alone covers the decoder at all five corners under decision 15.
The 1.5× reserve is negative at both cold corners, which is why the user
moved it to informational (decision 29). On this macro the thinnest guard
lead is at SF −40 °C: `access_request` 27 ps after the last decoder output
settles, and the `wl_en` buffer adds about 110 ps on top of that.

### 7.2 Two-stage setup chain (decision 29)

`fakeram_sizing_lookup.json` sets `setup_stages` to 2 for every row class
(the self-timed chains were 26 / 56 / 74 / 118 stages at 64 / 128 / 256 /
512 rows, 10T overrides 58 and 74); `stage_rule` states the new rule. Decks
of 32-row shapes and the CLI decks are byte-identical to the round's start
(c93b025); the 64-row-and-larger decks differ only in the
`WordlineSetupDelay` `Xwinv`/`Xwload` lines (`dev/v232r8/deck_identity.sh`,
`gate/ident_final.out`).

**Measure.** `dev/v232/decoder_reserve.py` now takes the `wl_en` rise as the
0.1 VDD crossing that leads to its 0.5 VDD rise. An earlier crossing that
falls back is a coupling bump at the phase edge, reported as `wl_en bump`.
The 10T 128×32 FF −40 °C trace has a 0.127 V bump on the accesses after a
row 127 → 0 change; the old rule took it as the enable and reported 3 of 9
accesses not held. The round-8 6T 512×32 bumps were 0.109–0.110 V, within
1 mV of the 0.11 V threshold, and their results do not change. The tool
also reports the highest physical wordline (every driver output `WL{r}` and
far end `WL{r}_FAR`) between the phase and the enable: at most 46 mV on
every case below.

**Verification.** Two-stage macros built from the round's tree (DRC 0, LVS
CORRECT, R+C+CC extracted, PNG checked), five corners each at the frozen
2:1 class clock of the shape (`dev/v232r9/pipeline.sh`; tables
`dev/v232r9/v2_table.py` and `v2_summary.py`). Margins in ps, minimum over
the five corners; 45 accesses per macro. "PRE after admission" is PRE's
release minus `access_admit` per admission (`admit_pre.py`); the scorer's
`recovery_state_low_PRE` fails it below zero. "Guard after settle" is
`access_request` minus the last decoder output's settle (`guard_edges.py`).

| Macro, clock (ns) | Area µm² (118-/56-stage) | Scorer / strict | Held | 1.0× (corner) | 1.5× | PRE after admission | Guard after settle | WL before enable, mV |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 6T 64×32, 6.75 / 4.60 | 3 695.9 | 5/5 / 5/5 | 45/45 | +182 (FF −40 °C) | +96 … +487 | +25 | +124 | 34 |
| 6T 128×32, 8.00 / 5.60, recorded frame | 5 948.8 (6 457.2) | 5/5 / 5/5 | 45/45 | +106 (FF −40 °C) | −53 … +56 | +57 | +22 | 46 |
| 6T 128×32 generic frame (not shipped) | 5 794.8 | **1/5** / 1/5 | 45/45 | +103 (FF −40 °C) | −56 … +57 | **−62** | +40 | 44 |
| 6T 128×32, 56 stages (control) | 6 457.2 | 5/5 / 5/5 | 45/45 | +370 (FF −40 °C) | +235 … +847 | +54 | +40 | 44 |
| 6T 256×32, 11.15 / 7.85 (FS hot rerun¹) | 10 500.8 | 5/5 / 5/5 | 45/45 | +182 (FF −40 °C) | +5 … +165 | +116 | +100 | 40 |
| 6T 512×32, 14.70 / 11.15 | 18 398.6 (21 085.1) | 5/5 / 5/5 | 45/45 | +168 (FF −40 °C) | −24 … +225 | +115 | +70 | 44 |
| 6T 128×128 (split), 9.70 / 6.65, recorded frame | 13 959.2 | 5/5 / 5/5 | 45/45 | +179 (FF −40 °C) | −25 … +51 | +138 | +79 | 45 |
| 10T 64×32, 7.15 / 5.00 | 10 016.2 | 5/5 / 5/5 | 45/45 | +265 (FF −40 °C) | +171 … +694 | +68 | +207 | 34 |
| 10T 128×32, 8.10 / 5.75 | 16 748.0 | 5/5 / 5/5 | 45/45 | +99 (FF −40 °C) | −79 … −31 | +46 | +30 | 37 |

¹ The first FS hot run hung in FineSim's DC initialisation (5.7 h, under
2 min of CPU) behind a stalled `host` lookup; the rerun on the same tree,
macro and clock is `pl_6T_256x32_fsh`.

Width coverage: six of the seven macros are 32 columns wide and one is
128×128. A narrower array has a shorter PRE line, so its guard rises earlier
against the same decoder; shapes below 32 columns fall in the 32-column
class and are probed below (narrow arrays).

Decision 15 holds on every macro at every corner; the 1.0× margin is
smallest at FF −40 °C (+99 ps, 10T 128×32). The 1.5× reserve goes negative
on the 128- and 512-row macros (informational, decision 29). The setup
chain no longer sets the macro size: 6T 512×32 shrinks 12.7 % and 6T 128×32
7.9 %. The runs launched before the local campaign switched to decision 15
(snapshots `XRAM-snap-r9a`/`r9b`: the bypass and every row above except the
two recorded frames) still mark a first-read case `passed` false when its
1.5× reserve is negative (`results.json`); the table reports the scorer
verdict (`waveform_passed`) and decision 15.

**Narrow arrays.** Below 32 columns the PRE line is shorter and lighter, so
the guard rises earlier against the same decoder. Probe (`r9/narrow`, final
code, first read at SF −40 °C and FF −40 °C at the class clock; predictions
written first, `narrow/predictions.md`); all pass the scorer and the strict
pass and hold every access:

| Macro | Area µm² | Margin 1.0× SF / FF −40 °C | Guard after settle, SF / FF | PRE after admission, min | WL before enable, mV |
| --- | --- | --- | --- | --- | --- |
| 6T 128×32 (recorded frame, above) | 5 948.8 | +123 / +106 | +22 / +29 | +57 | 46 |
| 6T 128×16 (recorded frame²) | 4 368.1 | +57 / +47 | **−24 / −14** | +38 | 46 |
| 6T 128×8 | 3 669.3 | +40 / +31 | **−40 / −30** | +31 | 48 |
| 6T 512×32 (above) | 18 398.6 | +176 / +168 | +70 / +85 | +115 | 44 |
| 6T 512×16 | 13 978.9 | +74 / +65 | **−35 / −21** | +42 | 45 |

² The generic first frame candidate of 6T 128×16 left one Metal6.5 error
(a controller M6 route abutting a bank M6 bar, 0.165 µm from other
controller M6), which the 56-stage chain's frame did not have (4 894.9 µm²,
DRC 0). The next candidate is clean and is recorded in `_6T_FRAMES`;
`generate()` reproduces it (XOR 0).

At 16 columns and below, `access_request` rises 14–40 ps **before** the last
decoder output settles; only the `wl_en` buffer after it keeps decision 15.
The margin falls with width: at FF −40 °C it is +106 / +47 / +31 ps at
32 / 16 / 8 columns (128 rows), and +168 / +65 ps at 32 / 16 columns
(512 rows). Shapes narrower than 8 columns were not probed, nor were the
hot corners on the narrow shapes or any 10T shape below 32 columns (10T
128×32 already has the thinnest 32-column margin, +99 ps, guard +30 ps). The lookup's `stage_rule` says the
guard rises after the last decoder output settles; that holds at 32 columns
and wider, not on these narrow shapes. The text stays as it is, because any
lookup edit changes the hash every published clock binds (7.4).

**PRE release against the admission.** On the generic two-stage 6T 128×32
frame the scorer fails 4 of 5 corners, only in `recovery_state_low_PRE`: PRE
is released up to 62 ps before the next access is admitted. Decision 15
holds there. PRE is not early; the admission is late
(`dev/v232r9/race_edges.py`, SS, ps after the phase):

| Macro | `access_admit_bar` falls | `access_admit` rises | PRE rises | `access_admit_bar` / `access_admit` net, fF |
| --- | --- | --- | --- | --- |
| 56 stages | 192–201 | 313–328 | 460–471 | 4.89 / 6.08 |
| Two stages, generic frame | 209–328 | 399–514 | 447–453 | 10.76 / 10.20 |
| Two stages, recorded frame | 159–172 | 269–281 | 420–424 | 2.57 / 5.83 |

The smaller controller routes the admission nets longer, `access_admit_bar`
beside the decoder's row-address trunks (1.56 fF to A6, 0.70 fF to A1), so
the admission varies with the address pattern by about 120 ps. The two paths
start from the same gate inputs and run in parallel: `precharge_gate`
(NAND3 of `access_phase`, `recovered`, `write_done_bar`) drives PRE's
release, `AccessAdmitNand` (`access_phase`, `recovered`) the admission.
Nothing orders them by construction, so the margin depends on the layout:
the smallest lead per shipped macro runs from +25 ps (6T 64×32) to +138 ps
(6T 128×128), and −62 ps on the generic 128×32 frame. The recorded 128×32 frame
(`compact_center._6T_FRAMES`) keeps both nets short; `generate()`
reproduces it (XOR 0). A PRE release gated by `access_admit` would order
them by construction, but it changes every deck, including the published
32-row ones, and is the user's decision (7.6). In the failing traces the
wordline still waits for PRE observed off at the far end (`access_request`),
and decision 15 holds, but no check beyond the scorer was run on the early
release, and the scorer fails it.

**Builds of the other changed shapes.** Every shape whose deck the lookup
changed and that has a verified macro from an earlier round was rebuilt
(`r9/fin`, build only). None of these was simulated with two stages: their
post-layout results in 4, 6.1 and 6.2 are on longer-chain macros, and their
decision-15 and PRE-after-admission margins are unknown. Nine were built
from `XRAM-snap-r9f`, which differs from the final tree only in the
`_bridge_owned` exception type below and the 6T 128×16 frame entry (neither
changes a frame that builds, or another shape); 6T 64×128 4:1 was built
from `XRAM-snap-r9g`.

| Macro | Area µm² (before) | DRC / LVS |
| --- | --- | --- |
| 6T 64×132 (split) | 9 814.2 (9 852.8) | 0 / CORRECT |
| 6T 128×128 (split), recorded frame | 13 959.2 | 0 / CORRECT |
| 6T 512×32 4:1 | 19 028.1 (21 864.4) | 0 / CORRECT |
| 6T 512×32 8:1 | 20 480.4 (23 489.2) | 0 / CORRECT |
| 6T 64×128 4:1 (split) | 10 336.6 (10 489.8) | 0 / CORRECT |
| 6T 64×128 8:1 (split) | 10 805.9 (10 985.1) | 0 / CORRECT |
| 10T 64×36 | 10 282.5 | 0 / CORRECT |
| 10T 64×128 4:1 (split) | 27 767.2 (27 848.5) | 0 / CORRECT |
| 10T 64×128 8:1 (split) | 29 011.5 (29 011.5) | 0 / CORRECT |
| 10T 128×256 (split) | 84 162.8 (84 542.6) | 0 / CORRECT |

Two shapes needed a fix (a third, 6T 128×16, is under narrow arrays):

- **6T 128×128**: every generic 37.0 µm candidate left a `clk_buf` same-net
  gap at an M9 terminal. A recorded frame (38.5 µm, `_6T_FRAMES`) routes.
- **6T 64×128 4:1**: the first generic candidate raised "VSS: m6 notch at a
  bank conductor crowds foreign metal" (`time_control._bridge_owned`), which
  stopped the frame search. That notch is now a `RoutingError`, so
  `generate()` tries the next candidate (pad 9.0 µm, gap 0.3 µm), which
  routes. The rebuild is XOR 0 against a fixed-frame build of the same
  candidate.

`_6T_FRAMES` is keyed by shape and mux ratio: any 6T controller of that
shape without per-half tracking or T4 tries the recorded frame first, and
falls back to the generic search if the frame does not route or place.

### 7.3 The 32×32 items (decision 30)

- **10T 32×32 8:1** (Metal9.2): the controller's M7–M10 repair now cuts
  same-net corner-to-corner notches (`time_control._cut_corner_notches`): a
  square, sized to the spacing rule and snapped to the grid, removed from
  one corner, accepted only if the polygon count stays, width and spacing
  errors do not grow and the notch count falls. The macro (7 437.1 µm²) is
  DRC 0 / LVS CORRECT; against the round-8 build it differs by one
  137.5 nm M9 square. Full gate at 7.00 / 4.65 ns: 23/23, strict 23/23.
- **6T 32×32 8:1** (router non-convergence on the generic 28.1 µm frame):
  a recorded frame (`compact_center._6T_FRAMES`, pad 4.8 µm, extra 7.0 µm,
  30.1 µm) routes with 109 rip-ups: 3 376.2 µm², DRC 0 / LVS CORRECT, and
  `generate()` reproduces it (XOR 0). Full gate at the 2:1 class clock
  6.45 / 4.15 ns: 23/23; strict 20/23. SS hold, masked and stopped fail only
  the strict level of the idle `recovered` checks (2–3 of 14 217–26 342
  checks; `recovered` rises at 6.365 ns against the 6.45 ns period, 4:1:
  6.027 ns).
- **10T 32×32 2:1 class clock**: the recorded-frame feed macro
  (`r8/dens/f10T_32x32_e6200`) passes the full gate at the class clock
  6.50 / 4.30 ns: 19/19, strict 19/19; SS reads recover at 6.37–6.38 ns. The
  16/19 of 4.1 and the ideal-supply failure of 2.11 were on the generic
  35.6 µm frame before the feed (`recovered` 6.72–6.73 ns). No circuit
  change. The 4:1 macro recovers at 6.51 ns and stays at 7.00 ns.
- **T4 at 32×32: not fixed.** The generic 24.7 µm frame was stopped at 303
  rip-ups; on fixed frames, pad 4.6 µm / gap 2.2 µm / extra 4.0 µm overflows
  the cell band, and extra 2.0 µm with gap 2.2 or 3.3 µm stopped at the
  2.5 h limit (525 and 480 rip-ups). The rip-ups spread over the dummy
  decode nets (`Xdec_track_path/*`, `dec_launch` against `A_dff0`); no
  two-net deadlock. T4 stays opt-in and is not adopted (decision 29).

### 7.4 Clocks

Every FakeRAM block binds the SHA-256 of `fakeram_sizing_lookup.json`, so
the lookup edit made all six published clocks refuse.
`dev/v232r9/fakeram_rebind.py` regenerated each anchor's source deck on the
final tree, required it byte-identical (tree roots aside) to the recorded
one and every other baseline key unchanged, and moved the blocks to the new
hash with a `rebound` record. All eight anchors (below) regenerate
identically. Published now (8 exact entries, `docs/data/FAKERAM_CLOCKS_V2_3_2.json`;
the round-8 entries are unchanged):

| Cell, ratio | Shape | Clock / read deadline (ns) | Macro (`outputs/v232/…`) | Cases (strict) |
| --- | --- | --- | --- | --- |
| 10T 2:1 | 32×32 | **6.50 / 4.30** (was 7.00 / 4.65) | `r8/dens/f10T_32x32_e6200` | 19/19 (19) |
| 6T 8:1 | 32×32 | 6.45 / 4.15 (new) | `r9/s32/f6T_32x32_m8_p4800_g0_e7000` | 23/23 (20) |
| 10T 8:1 | 32×32 | 7.00 / 4.65 (new) | `r9/s32/mac_10T_32x32_m8` | 23/23 (23) |

The 10T 2:1 entry's 7.00 ns receipt (round 8, `r8/clk/c_10T_32x32_m2`,
19/19) is superseded and no longer in the tracked receipts; the run stays
under `outputs`. Every entry resolves through the compiler
(`fakeram_check.py`, `r9/clk/check.out`; again on the final tree,
`check_head.out`); other shapes still need `--period`. The three new or
changed entries also pass the V2.3.0 1.5× reserve on every first read
(+110 / +173 / +156 ps minimum), so they meet both the round-8 and the
decision-29 rule. The clocks still apply only to `--no-w-rc` decks.

### 7.5 Checks on the final tree

- **Identity.** 32-row and CLI decks byte-identical to the round's start;
  larger decks differ only in the setup chain (7.2, `gate/ident_final.out`).
- **GDS XOR.** 16 macros rebuilt from `XRAM-snap-r9g` (the final tree but
  for the 6T 128×16 entry of `_6T_FRAMES`, a key no other shape uses) from
  their recorded source decks are XOR 0 against the builds behind the
  evidence: the 8 published 32-row clocks, 6T 32×256 4:1, and the
  two-stage 6T 64×32, 128×32 (recorded frame), 256×32, 512×32, 128×128
  (recorded frame) and 10T 64×32, 128×32 (`gate/xor_final.out`).
- **Unit tests** (local suite on `XRAM-snap-r9g`, the final tree with the
  clocks but for the 6T 128×16 frame entry, `r9/unittest_r9g.log`): 508 tests, 35 failures and
  2 569 errors. The failing IDs under `tests/` are the same
  2 570 as round 8. The run also collected the local `dev/tests` (a link
  into the OpenYield checkout, 14 tests); 10 of them fail on the local
  qualification-manifest check, which round 8's tree fails the same way.

### 7.6 Open items

- **Narrow arrays (user decision).** Decision 15 holds on the probed narrow
  shapes, but at 16 columns and below the guard rises before the decoder
  settles and the margin is only the `wl_en` buffer: +31 ps at 6T 128×8,
  FF −40 °C (7.2). 10T below 32 columns, hot corners and widths under 8
  columns are unprobed. A column floor, or more setup stages for narrow shapes,
  would restore a guard lead; either changes the lookup, so every published
  clock must be rebound again.
- **Layout robustness.** Of the 19 larger shapes the two-stage chain
  touched that were built this round, three needed a layout fix (recorded
  frames for 6T 128×128 and 128×16, the frame-search fallback for 6T
  64×128 4:1) and one a frame for the PRE order (6T 128×32). The
  frame search has no DRC or timing feedback, so an unbuilt shape can need
  the same.
- **PRE release ordering (user decision).** The admission and PRE's release
  race in parallel (7.2). Recorded frames keep the margin positive on the
  verified shapes; a shape whose frame routes the admission nets long can
  fail `recovery_state_low_PRE`. Gating PRE's release on `access_admit`
  fixes the order by construction at the cost of new decks and a new clock
  round.
- **T4 at 32×32** does not route (7.3); T4 stays opt-in.
- **10T PRE-off overrides** (16 / 12 / 16 stages at 32×32 / 64×32 / 64×64,
  6f42b9e) were sized for the 1.5× reserve; under decision 29 they may
  shrink. Not tried: it changes the published 10T decks.
- **Clocks**: 8 exact shapes, `--no-w-rc` only; every other shape needs
  `--period`. No two-stage macro of 64 rows or more has a published clock.
- From round 8, still open: 6T 32×256 8:1 and 6T 64×256 8:1 do not build;
  10T 32×64 8:1 fails the strict pass on its far half (6.5); calibration
  stays opt-in (6.4).

## 8. Round 10 (2026-12-19, decisions 32–37)

Decisions 32–35 close four open items of 7.6; decision 36 sets the round's
priorities: first simpler control logic and guards, then a more compact
layout for 6T and 10T, larger arrays first. Decision 37 accepts the thin
10T 512×32 decoder margin found at the end of the round.

| Item | Result | Section |
| --- | --- | --- |
| Column floor (decision 32) | the envelope starts at 32 columns | 8.1 |
| 6T 256×32 FS hot corner (decision 35) | FineSim waits on a host lookup with no timeout; local runner fixed; rerun matches round 9 | 8.2 |
| Guards (decision 36) | 256×32 and 512×32 classes: 20 + 20 + 6 + 26 chain stages removed (10T: 256×32 only); 256-column trim rejected; logic that needs every deck to change is a proposal | 8.3, 8.6 |
| Layout (decision 36) | decoder root slice folded from 256 rows; a recorded 10T 256×32 frame; the router rejects a Metal6.5 spacing error | 8.4 |
| T4 at 32×32 (decision 34) | builds, DRC/LVS clean, two corners pass; still opt-in | 8.5 |
| PRE release ordering (decision 33) | accepted; stays an open item | 8.8 |

### 8.1 Column floor (decision 32)

`supported_envelope.min_cols = 32` in `layout_timing_lookup.json`. A
lookup-timed deck narrower than 32 columns now refuses ("outside the
supported array envelope: 32 columns and wider"). A deck with an explicit
`--period` still builds below the floor, as the 512×512 diagnostic does
above the envelope. Two consequences:

- The V2.3.0 exact clock of 6T 16×4 (5.40 ns) no longer resolves; its anchor
  stays in the table as a record.
- Every README command already passes `--period`, so none changes.

### 8.2 The FS hot corner hang (decision 35)

Root cause: at DC initialisation FineSim V-2023.12-SP1 runs the system
command `host -W 2 <own interface address>` and reads its pipe with no
timeout. BIND `host` 9.11 can deadlock while it shuts down (main thread in
`sigsuspend`, no signal pending); FineSim then waits for ever at 0 % CPU
(`outputs/v232/r10/fshang/host_stuck_evidence.txt`). The array, the corner
and the deck play no part.

Fix, in the local runner only (`dev/large_postlayout/campaign.py`; the
committed code stays simulator-neutral):

- a `host` wrapper first on `PATH` that ends the lookup after 5 s;
- a watchdog that stops a simulator whose process tree gains no CPU time for
  30 min (`OY_STALL_SECONDS`).

Rerun of 6T 256×32 at FS 125 °C on the round-9 macro
(`r10/fshang/pl_6T_256x32_fsh3`): 0.73 h, scorer and strict pass, 35 642
checks, every margin equal to round 9's rerun. The wrapper handled eight
lookups in that run.

### 8.3 Guard chains (decision 36)

**What a chain buys.** Every guard is a far-end observer, a delay chain and
a NOR. The observer switches near 0.5 VDD, so the far-end observation alone
leaves the line's tail uncovered: the chain's delay is the release margin.
Measured on the round-9 macros (`dev/v232r10/chain_delays.py`,
`order_margins.py`): about 75 ps of fixed delay plus, per stage at 256 and
512 rows × 32 columns,

| Corner | FF −40 °C | SF −40 °C | FF 125 °C | FS 125 °C | SS 125 °C |
| --- | --- | --- | --- | --- | --- |
| Delay per stage (ps) | 10.8 | 13.4 | 22.3 | 32.8 | 36.4 |

**Row-inflated counts.** From 256 rows the lookup held 22 wordline-off, 22
enable-off, 12 read-completion and 30 write-completion stages, against 8 / 8
/ 8 / 4 at 128 rows and 2 / 2 / 6 / 4 at 32 rows. No measurement backed the
jump: at 6T 512×32, FF −40 °C, the margins behind these chains ran from
129 ps (read completion) to 634 ps (write completion). The restore chain
(16 stages) is decision 17 and stays.

**Rule**, fixed before any run (`r10/t1/predictions.md`): scorer and strict
pass at five corners, decision 15 held on every access, and the V2.3.0
guard-trim floors (`GUARD_TRIM_V2_3_0.md`) at the worst corner: ordering
slacks (ISO before enable, write drive before the wordline, enables off
before PRE, driver release after the wordline) ≥ 100 ps, margins that carry
the 1.5× reserve (read and write completion) ≥ 40 ps.

**Screening** (round-9 layout, no fold; `r10/t1`). Variant B takes the
32-row counts 2 / 2 / 6 / 4; variant A the 128-row counts. The margins were
predicted from the removed stages × the per-stage delay; 6T 512×32,
FF −40 °C, predicted → measured for B: enables off before PRE 202 → 193 ps,
driver release after the wordline 165 → 152, write completion 353 → 357,
read completion 64 → 69. B meets the rule on 256×32 (five corners) and on
512×32 (the two −40 °C corners); A was simulated on 512×32 only (the same
two corners, rule met). B is adopted.

**Adopted** (`fakeram_sizing_lookup.json`, classes 256×32 and 512×32):
wordline-off 22 → 2, enable-off 22 → 2, read completion 12 → 6, write
completion 30 → 4. The 6T TIME_CONTROL drops from 2 224 to 1 504 transistors
at 256×32 and from 2 254 to 1 534 at 512×32 (−32 %). 10T inherits the 256×32
class and keeps the old counts on the 512×32 class (below). The classes
256×64, 256×128, 512×64 and 512×128 keep the old counts: no macro of theirs
was simulated.

**Confirmation** on the final layout (folded decoder, 8.4; snapshot
`XRAM-snap-r10g`, `r10/final`), Calibre R+C+CC, FineSim V-2023.12-SP1,
nominal devices, calibrated RC not applied, `w_rc` False. 6T runs at its
class clock; 10T has no measured clock from 256 rows, so its clocks are
explicit diagnostics (6T + 8 %). The 10T 512×32 rows are the trimmed deck on
its 26.9 µm frame, which the rule rejects; the shipped 10T 512×32 layout is
in 8.4.

| Macro (clock / deadline, ns) | Corner | Scorer / strict | ISO before enable | Write drive before WL | Enables off before PRE | Driver release after WL | Read / write completion | Decision 15: held, 1.0× margin | PRE after admission |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 6T 256×32 (11.15 / 7.85) | FF −40 °C | pass / pass | 150 | 271 | 216 | 174 | 73 / 308 | 9/9, 165 | +122 |
|  | SF −40 °C | pass / pass | 198 | 356 | 282 | 233 | 89 / 382 | 9/9, 168 | +123 |
|  | FF 125 °C | pass / pass | 344 | 595 | 404 | 387 | 140 / 620 | 9/9, 325 | +181 |
|  | FS 125 °C | pass / pass | 487 | 837 | 571 | 571 | 178 / 849 | 9/9, 463 | +216 |
|  | SS 125 °C | pass / pass | 570 | 992 | 658 | 661 | 211 / 975 | 9/9, 482 | +230 |
| 6T 512×32 (14.70 / 11.15) | FF −40 °C | pass / pass | 142 | 299 | 210 | 199 | 75 / 360 | 9/9, 145 | +123 |
|  | SF −40 °C | pass / pass | 188 | 382 | 293 | 284 | 92 / 438 | 9/9, 142 | +125 |
|  | FF 125 °C | pass / pass | 322 | 604 | 443 | 502 | 153 / 670 | 9/9, 359 | +178 |
|  | FS 125 °C | pass / pass | 453 | 839 | 643 | 751 | 204 / 920 | 9/9, 531 | +214 |
|  | SS 125 °C | pass / pass | 535 | 996 | 752 | 887 | 231 / 1045 | 9/9, 540 | +228 |
| 10T 256×32 (12.00 / 8.60, diagnostic) | FF −40 °C | pass / pass | 147 | 284 | 192 | 169 | 74 / 259 | 9/9, 147 | +122 |
|  | SF −40 °C | pass / pass | 194 | 373 | 262 | 237 | 92 / 321 | 9/9, 147 | +124 |
|  | FF 125 °C | pass / pass | 335 | 605 | 384 | 412 | 134 / 472 | 9/9, 316 | +184 |
|  | FS 125 °C | pass / pass | 474 | 849 | 559 | 624 | 149 / 667 | 9/9, 449 | +221 |
|  | SS 125 °C | pass / pass | 557 | 1010 | 647 | 731 | 177 / 773 | 9/9, 455 | +237 |
| 10T 512×32, trimmed (16.00 / 12.30, diagnostic) | FF −40 °C | pass / pass | 138 | 318 | 114 | **81** | 74 / 246 | 9/9, 38 | +117 |
|  | SF −40 °C | pass / pass | 184 | 406 | 185 | 146 | 93 / 311 | 9/9, 15 | +118 |

Margins in ps; the floors are 100 ps for the four ordering columns and 40 ps
for the completion columns (bold = below the floor). Scorer checks per case:
35 642–61 290.

- **6T 256×32, 6T 512×32 and 10T 256×32** meet the rule at all five corners.
  The worst ordering slack is 142 ps and the worst completion margin 73 ps,
  both at FF −40 °C. PRE releases 117 ps or more after the admission on every
  macro (7.2).
- **10T 512×32** (the two −40 °C corners only) passes the scorer and the
  strict pass, but its driver release after the wordline is 81 ps at
  FF −40 °C. The rule rejects it: 10T keeps 22 / 22 / 12 / 30 on the 512×32
  class through `cell_overrides`, so its deck is the round-9 deck. Its
  decision-15 margin is thin, +38 and +15 ps, and stays thin on the shipped
  layout (8.4).
- 6T 512×32 keeps a negative wordline-off-to-`s_en` reading at −40 °C (−40 ps
  here, −34 ps in round 9); the scorer does not judge it.

**256 columns: rejected as tested.** The classes 32×256, 64×256 and 128×256
hold 44 precharge-off, isolation and write-drive stages, 22 wordline-off and
enable-off and 30 write-completion stages; 256×256 already runs at 12 / 12 /
12 with 12 write-completion stages. Variant C sets all of them to 12
(`r10/t2`). 6T 32×256 (unsplit) with C passes the scorer at five corners and
removes the old tree's strict failures at SF −40 °C (1 405 → 0). At
FF −40 °C it trades them for new kinds on columns 164–255
(`dev/v232r10/strict_kinds.py`):

| 6T 32×256, FF −40 °C, strict failures | old counts | variant C |
| --- | --- | --- |
| Total | 1 530 | 585 |
| Kinds | PRE exclusion, restore-once | PRE exclusion, isolation, isolate-before-enable, `s_en` more than once, sense hold |

On those columns ISO is not yet off when the enables rise, and `s_en` pulses
twice in two read cycles. The isolation chain is the one C cut that guards
this order, and the code requires isolation ≤ precharge-off. C is not
adopted. The 128×256
simulations were stopped half-way to free the shared server, 64×256 was
built and verified but not simulated. Open (8.8): keep precharge-off and
isolation, trim only the write-drive, wordline-off, enable-off and
write-completion chains.

### 8.4 Layout (decision 36)

**Decoder root fold** (`compact_decoder.py`, `ROOT_FOLD_ROWS = 256`). A
three-level predecoder had one column per level. The root slice (level 0)
needs only 4 of the 8 bands of the level-1 column, so from 256 rows it sits
in bands 4–7 of that column and shares its trunk slots: the decoder narrows
by 4.12 µm (29.30 → 25.18 µm at 256 rows, 30.50 → 26.38 µm at 512 rows) and
the controller frame with it. Decoders below 256 rows are unchanged
(KLayout layout diff of the 6T 64×32, 128×32, 128×128 and 10T 128×32
decoders).

**10T tall frame.** An unsplit 10T array took the generic 35.6 µm
controller frame. 10T 256×32 routes on 26.9 µm, recorded in
`_10T_UNSPLIT_FRAMES` (2:1 only; a frame that does not route falls back to
the generic search). 10T 512×32 routes on 26.9 µm only with the trimmed
chains (53 231.3 µm²), which 8.3 rejects; with its old counts the controller
overflows that band, so it keeps the generic frame.

**Area** (µm², DRC 0 / LVS CORRECT / extracted):

| Macro | Round 9 | Round 10 | Change |
| --- | --- | --- | --- |
| 6T 256×32 | 10 500.8 | 9 439.2 | −10.1 % |
| 6T 512×32 | 18 398.6 | 17 009.3 | −7.6 % |
| 10T 256×32 | 30 323.3 (generic frame, this round; DRC only) | 28 203.6 | −7.0 % |
| 10T 512×32 | not built | 57 721.1 (generic frame) | — |

6T 512×32 by step: chains 18 398.6 → 17 710.6 (variant A), fold → 17 188.8,
variant B → 17 009.3. No round-9 10T macro of these shapes exists; the 10T
256×32 baseline is this round's build on the generic frame, fold included.

**The fold costs decoder settle time.** The folded root slice drives its
lines from bands 4–7 of the level-1 column, and the decoder settles later
on the same decks. Decision 15 (1.0×, held) still holds on every access,
but the margin moved by more than the ±30 ps predicted before the runs
(`r10/t1/predictions.md`). 6T, round 9 → round 10 (`decoder_reserve.json`):

| Corner | 256×32 settle (ps) | 256×32 1.0× margin (ps) | 512×32 settle (ps) | 512×32 1.0× margin (ps) |
| --- | --- | --- | --- | --- |
| FF −40 °C | 288 → 298 | 182 → 165 | 317 → 345 | 168 → 145 |
| SF −40 °C | 372 → 384 | 190 → 168 | 402 → 443 | 176 → 142 |
| FF 125 °C | 511 → 528 | 367 → 325 | 490 → 558 | 403 → 359 |
| FS 125 °C | 674 → 677 | 502 → 463 | 648 → 712 | 549 → 531 |
| SS 125 °C | 815 → 838 | 545 → 482 | 783 → 890 | 594 → 540 |

The margin also carries the frame's `wl_en` route: on the round-9 layout
with the trimmed chains (screening, no fold) 6T 256×32 read 243–753 ps. The
fold's own cost is the settle column: +3 … +23 ps at 256 rows, +28 … +107 ps
at 512 rows. The wider tall shapes of the coverage list below are not
simulated, so their margin with the fold is unknown.

**10T 512×32 is the thin case.** The shipped layout (round-9 deck, generic
frame, folded decoder; `r10/gate/pl_10T_512x32_k`, diagnostic clock 16.00 /
12.30 ns, the two −40 °C corners):

| 10T 512×32, shipped | Scorer / strict | Ordering slacks (ps) | Read / write completion (ps) | Decoder settle (ps) | Decision 15: held, 1.0× margin | PRE after admission |
| --- | --- | --- | --- | --- | --- | --- |
| FF −40 °C | pass / pass | 151 / 303 / 325 / 280 | 159 / 540 | 465 | 9/9, +37 ps | +93 ps |
| SF −40 °C | pass / pass | 200 / 387 / 455 / 406 | 202 / 664 | 589 | 9/9, +10 ps | +86 ps |

Decision 15 holds, with 10 ps to spare at SF −40 °C and nominal devices
only. The fold buys this shape no area: its 35.6 µm controller frame sets the
decoder width (36.9 µm with the pad), folded or not. No unfolded 10T 512×32
was simulated, so the fold's share of the thin margin is not measured (8.8).

**Wide metal** (`time_control._bridge_owned`). A controller route that runs
beside a bank conductor of its own net merges with it into metal wider than
0.27 µm; Metal4.5–6.5 then ask 0.27 µm between two such edges of 0.9 µm or
more. 6T 256×32 with variant A failed Calibre on one such pair (265 nm). The
router now applies the rule as the deck states it and rejects the frame, so
the search takes the next candidate. A first version (819c6ce) measured wide
metal against any neighbour and rejected frames Calibre passes, 6T 32×32
among them; the check was corrected before the merge. Verification:

- the same rule on a GDS (`dev/v232r10/wide_space.py`) reports Calibre's one
  marker on the failed macro and none on the rebuilt one;
- the failed frame is rejected and the next candidate is DRC 0
  (`r10/wide`);
- the generic 10T 256×32 search routes its first candidate, DRC 0.

**Build coverage.** The fold changes every decoder from 256 rows. Built on
`XRAM-snap-r10g`, Calibre DRC and LVS without extraction (`r10/cov`):

| Macro | DRC / LVS | Area (µm²) | Round 9 (µm²) |
| --- | --- | --- | --- |
| 6T 256×128 | 0 / CORRECT | 26 640.0 | not built |
| 6T 256×256 (split, centre decoder) | 0 / CORRECT | 43 423.8 | not built |
| 6T 512×128 | 0 / CORRECT | 46 839.5 | not built |
| 6T 512×256 | 0 / CORRECT | 86 953.2 | not built |
| 6T 512×32 4:1 | 0 / CORRECT | 17 970.9 | 19 028.1 (−5.6 %) |
| 6T 512×32 8:1 | 0 / CORRECT | 19 703.4 | 20 480.4 (−3.8 %) |

No frame was rejected in these builds. They are not extracted and not
simulated; the two N:1 macros use the trimmed 512×32 class.

### 8.5 T4 at 32×32 (decision 34)

The 32×32 T4 controller did not route because of placement, not frame size
(`r10/t4`). The dummy decode path sat in source order in the middle rows and
wrapped at the row ends; its six hairpin-foot nets crossed the band (21–34 µm
each) and each complement line spanned two rows. Net half-perimeter was 32 %
above the flag-off controller in a frame 2 % larger, and the dummy nets were
134 of 301 blocked nets in round 9's log.

Fix (`time_control._place_centre`, `_band_space`; T4 controllers only):

- the dummy path is placed last, in the top rows under its feet, one decoder
  slice per row (through 256 rows; the verified 512-row T4 frame keeps the
  source order);
- a 32-row T4 controller uses the 130 nm cell spacing of the 16-row class.

| 6T 32×32 2:1, T4 | Value |
| --- | --- |
| Routing | 87 rip-ups (round 9: not routed in 300–525) |
| Calibre | DRC 0, LVS CORRECT, extracted |
| Macro area | 2 749.8 µm² (flag off 2 597.8, +5.8 %) |
| FF −40 °C first read, 6.45 / 4.15 ns | scorer and strict pass; decision 15 held 9 of 9; 1.0× margin 163 ps |
| SS 125 °C mixed | scorer and strict pass; held 9 of 9; 1.0× margin 606 ps |

Flag-off placement is unchanged (placement dump byte-identical; GDS XOR in
8.7). T4 stays opt-in (decision 29). Not covered: 10T, 4:1 and 8:1, more
corners, and T4 from 64 to 256 rows (a 6T 64×32 probe routes in 122 rip-ups
and then fails the planned-route check on one Metal5 marker).

### 8.6 Proposal: logic that can go (not implemented)

Each item below changes every deck, the published 32-row ones included, so
the eight published clocks would need a new post-layout round (19–23 cases
each) and every macro a rebuild. Under decision 33's reasoning none is
implemented; they are listed for a later decision.

| Item | Evidence | Saving |
| --- | --- | --- |
| Gates nothing reads: `Xand2_gated_clk_bar`, `Xand2_gated_clk_buf`, `Xinv_clk_bar` and the request gates of the write-drive, isolation, read-completion, write-completion and restore guards | `dev/v232r10/tc_dead.py`: no gate and no port outside TIME_CONTROL reads their outputs | 44 transistors |
| Setup chain (decision 29) without T4 | in all 40 round-9 cases `access_settled` rises ≥ 27 ps before `access_admit` and ≥ 262 ps before `access_request`: the AND3 input never decides | the chain and one gate input |
| `write_drive_a`, the precharge-off-ready input | implied by its other inputs | NAND3 → NAND2 |
| PRE released from `access_admit` | orders the race of 7.2 by construction; recorded frames would no longer be needed for it | no devices; removes the frame dependence |
| `not access_speedup` branches and docstring | the constructor raises on that option | dead code only |

Area items with the same cost (they move every macro): the left supply
column (3.75 µm, 4.9 % of the 6T 512×32 width) and the right edge (3.22 µm,
4.2 %).

### 8.7 Checks on the final tree

- **Identity** (`r10/gate/final_k.out`, final tree against
  `XRAM-snap-r9g`). Byte-identical: 6T 16×4, 32×32, 64×132, 32×256, 128×128,
  256×64, 256×256, 512×64, 10T 32×32, 64×36, 128×256, 512×32 and the three
  CLI decks. 6T 256×32, 512×32 and 10T 256×32 differ (the trimmed chains)
  and equal the decks the confirmation simulated.
- **Clocks.** `fakeram_rebind.py` regenerated all eight anchors
  byte-identical and moved the blocks to the new lookup hash; every published
  clock resolves through the compiler (`gate/check_k.out`).
- **GDS XOR** (`gate/xor_final.out`, `final_m.out`): 19 macros rebuilt from
  their recorded source decks are XOR 0 against the verified builds: the 8
  published 32-row clocks, 6T 32×256 4:1, 6T 64×32, 128×32, 128×128, 10T
  64×32, 128×32, the four confirmation macros and the T4 32×32 macro. Run on
  `XRAM-snap-r10j`; the final tree differs from it only in the 10T override
  on the 512×32 class and the 10T 512×32 frame entry, and 10T 256×32 and
  512×32 were rebuilt and compared again on the final tree.
- **10T 512×32** with its final (round-9) deck: generic frame, DRC 0, LVS
  CORRECT, extracted (`gate/mac_10T_512x32_k`); post-layout at the two
  −40 °C corners in 8.4.
- **Unit tests** (local suite on `XRAM-snap-r10k`, the final tree but for
  the 10T 512×32 frame entry; `r10/unittest_r10k.log`): 508 tests, 35
  failures, 2 569 errors; the failing IDs are the same as round 9 (0 new,
  0 gone).

### 8.8 Open items

- **PRE release ordering (decision 33): accepted.** The admission and PRE's
  release race in parallel (7.2). A frame that routes the admission nets long
  can fail `recovery_state_low_PRE`; `admit_pre.py` and the scorer check it on
  every macro, and every new frame must be checked again. The by-construction
  fix is in 8.6.
- **Narrow arrays (decision 32): closed** by the 32-column floor (8.1).
- **256-column guards** (8.3): variant C fails strict at FF −40 °C on 6T
  32×256. Next: precharge-off and isolation kept at 44, the other chains
  trimmed; 64×256 and 128×256 need their own runs, and 10T inherits these
  classes.
- **Unverified tall classes**: 256×64, 256×128, 512×64, 512×128 keep the old
  chain counts; 4:1 and 8:1 macros of the trimmed classes were built (8.4)
  but not simulated.
- **10T from 256 rows** has no measured clock; this round's 10T runs use
  diagnostic clocks (8.3).
- **10T 512×32 decoder margin (decision 37): accepted as shipped.** +10 ps
  at SF −40 °C (8.4), hot corners not run; the shape is not qualified. If it
  is taken up later: no root fold where the controller frame already sets
  the decoder width (no area lost), or more precharge-off stages for 10T on
  this class. With wordline-off at 8 stages
  the trimmed controller would likely clear the driver-release floor
  (predicted 146 ps) and keep the 26.9 µm frame (53 231.3 µm², −7.8 %); not
  simulated.
- **T4**: opt-in; 32×32 2:1 6T only (8.5).
- **Proposal** (8.6) waits for a decision.
- From 7.6, unchanged: layout robustness of unbuilt shapes, the 10T PRE-off
  overrides, clocks for 8 exact shapes only, and the round-8 items.

## 9. Tools (local, under `dev/v232/`)

`source.py` (source deck; `--mux-ratio=N`), `postlayout_run.py` and
`pl_queue.sh` (post-layout cases, sequential queue), `pl_table.py`
(before/after margins), `restore_cov.py` and `restore_stage.py` (restore
margin and guard per cycle), `tap_check.py` (which end each observation taps),
`frame_dump.py` (controller frame without routing), `edges_compare.py` /
`calibrate_profile.py` (RC profile fit), `schematic_fs.py` (FineSim on the
schematic deck; `--tracking-decode`, `--decoder-reserve`, patches
`dectrack_notrunk`, `dectrack_bypass`), `t45_table.py` (T4 rows),
`decoder_reserve.py` / `setup_path.py` (decoder settle against `wl_en`).
The T5 tools `wtrack_lead.py` and `wtrack_arrivals.py` only read the
recorded T5 traces. For the supply:

- `restore_supply.py`: per-cycle local supply and the slowest bitline.
- `supply_r.py`: R_eff on a DSPF supply net; `reff_bins.py`: the same
  solve with the precharge loads grouped by column index.
- `supply_whatif.py`: DSPF resistance what-if.
- `short_locate.py`: traces a net on a clean GDS and lists the added shapes
  touching it, to locate an LVS short.
- `build_macro.sh` / `verify_macro.sh`: build a macro, then run
  DRC/LVS/extraction.
- `postlayout_run.py --ideal-supply` / `--prepare-only`: the ceiling run, and
  decks without simulation; `--patch decbypass` shorts T4's `dec_launch` to
  `dec_track` (1 Ω) for the bypass control.

Round 8 (`dev/v232r8/`):

- Router probes: `pp_dump.py` (router state at the first two-net deadlock),
  `pp_exits.py` (why a net cannot leave its terminal), `pp_build.py` /
  `pp_frames.py` (wider escape search; abandon a frame on a deadlock),
  `plan_dump.py` / `access_dump.py` (drive pins; SEL access reservations).
- Layout checks: `frame_try.py` (one macro on a fixed controller frame),
  `slot_drc.py` (every periphery slot variant as one GDS), `drc_where.py`
  (DRC result locations), `trace_net.py` (metal flood fill from a point),
  `deck_struct.py` / `deck_identity.sh` (deck identity).
- Calibration: `fit_ctrl_c.py` (per-terminal C from DSPFs), `cal_compare.py`
  (edge ratios against post-layout).
- Clocks: `fakeram_blocks.py` (confirmed clocks → exact-coverage FakeRAM
  blocks), `fakeram_check.py` (resolve them through the compiler),
  `fakeram_evidence.py` (the tracked receipts).
- T4: `t4_compare.py` (chain against T4 per corner, from `decoder_reserve.json`).

Round 9 (`dev/v232r9/`):

- Edges: `guard_edges.py` (guard, setup and `wl_en` edges per access),
  `admit_pre.py` (PRE release against the admission), `race_edges.py`
  (admission and PRE edges after the phase), `edges.py` (crossings per
  clock cycle), `net_coupling.py` (a net's ground and coupling capacitance in
  the extracted macro).
- Tables: `v2_table.py` (per corner), `v2_summary.py` (per macro).
- Flow: `pipeline.sh` (source, build, verify, five corners, post-processing),
  `build_verify.sh` (build plus Calibre), `wait_any.sh`.
- Clocks: `fakeram_rebind.py` (moves the blocks to a new lookup hash when
  every anchor deck regenerates byte-identical).
- `dev/v232/decoder_reserve.py` now skips a `wl_en` bump that falls back
  below 0.1 VDD, and reports the bump and the highest physical wordline
  before the enable (7.2).

Round 10 (`dev/v232r10/`):

- Controller content: `tc_inventory.py` (TIME_CONTROL instances, devices and
  width from a deck), `tc_dead.py` (devices whose outputs nothing reads).
- Chains: `chain_delays.py` (delay of every settle chain per access),
  `order_margins.py` (release order at the far ends), `margins.py` (the
  scorer margins of a campaign as a table), `strict_kinds.py` (all strict
  failures of a case, by kind).
- Layout: `decoder_only.py` (one decoder as a GDS), `drc_gds.sh` (Calibre
  DRC of one cell), `wide_space.py` (Metal4.5–6.5 on a GDS), `snap.sh`
  (tree snapshot).
- T4: `t4_probe.py`, `t4_rows.py`, `t4_rips.py` (placement dump, row fill,
  rip-up statistics), `t4_ref.py` / `t4_swap.py` (build with the old
  placement or the old bridge check).
- Runner: `dev/large_postlayout/campaign.py` puts `shim/host` first on
  `PATH` and stops a simulator with no CPU progress (8.2).
