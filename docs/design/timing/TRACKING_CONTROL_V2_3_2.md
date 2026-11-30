# Tracking row, tracking column and a simpler TIME_CONTROL — V2.3.2 proposal

Status: **proposal, nothing implemented yet**. The user decisions are recorded in the last section.

## Goal

V2.3.2 replaces the per-class delay chains of TIME_CONTROL with circuits that
measure the slow paths of the macro they sit in. The user chose
reference-style tracking: a full-length tracking wordline and a tracking
bitline column that end near the centre controller. This follows the TSMC 28
nm macros in `LP_SRAM/sram_6t/layout/`. It does not put the replicas at the
outer boundary. (AGENTS.md line 25 still says "far-edge" and should be
updated to match.)

## What the reference shows

The evidence below comes from `ts1n28hpc{p,h}vtb512x32m4s*`: 128 rows, a 4:1
mux, split columns and a centre decoder. It rests on klayout cell placement
and a same-layer metal trace only. No LVS-level net trace was done.

| Item | Evidence | Confidence |
|---|---|---|
| Tracking bitline | `TRKBL` (M2 text). The M2 run spans the full array height (about 36 µm) at the decoder edge, inside the `TRKNORX2` column (64 cells × 2 rows) between the decoder and the right array. | traced (same layer) |
| Tracking-bitline end | `TKBL_TRKPRE` (tracking precharge) and the `TRKBL`/`BLTRKWLDRV` labels sit in the centre, in the strap row between the IO and the array, next to the controller (`CNT_DIO`). | placement |
| Tracking wordline | The `TRKWL` label and an M1 stub are in the centre strap row. `TRKWL_BLK_L/R` spans both halves in that row. Not yet known: the layer of the long run, and whether it folds back. | placement only |
| Number of pull-down cells | `WL_TK[0]`/`WL_TK[1]` (64 labels each) and `TRK_VHI`/`TRK_VLO` suggest a selectable count of tracking cells. | inference from names |

The reference therefore tracks distance by length. The tracking wordline
crosses a full row, and the tracking bitline crosses the full column height.
Both signals then return to the controller in the centre.

## Today's controller (V2.3.1 FakeRAM macro, cleaned tree)

- **Replica column.** It sits at the right edge of the right half. Its K
  active cells are the top rows. RWL runs from the decoder's top band over a
  dummy load row to the edge.
- **Far-end observations.** The right half's far end feeds five signals back
  to the centre controller over M7/M9: `pre_far`, `iso_far`, `sen_far`,
  `wen_far` and `rbl` (plus `rwl`). The left half has no observation point;
  V2.3.1's left-half-only PRE failures came from the channel crossing.
- **Fixed digital delays.** `fakeram_sizing_lookup.json` holds 21
  overlapped-recovery reference classes. Each has up to nine stage counts:
  setup, precharge-off, isolation, wordline-off, write-drive, enables-off,
  read and write completion, and restore. Some also carry per-cell overrides.
  Ranges over 32–512 rows and columns:
  - setup: 2–118 stages (the decoder settling before `wl_en`)
  - guard family: 2–64 stages (precharge-off, isolation, write-drive,
    enables-off, wordline-off)
  - read completion: 6–12
  - write completion: 4–42
  - restore: 2–16

  Every new array class, mux ratio or cell needs these counts re-measured.
  This is the complexity V2.3.2 should remove.

## Proposed tracking circuits and what each replaces

Each row below names the observation or delay chain it replaces. It also
names the scorer check that must still catch the hazard once the old guard
is gone, and the negative control that proves the check can fail. A guard is
deleted only after its hazard case passes with the tracking circuit and its
negative control fails.

| # | Tracking circuit | Replaces | Hazard still covered by (scorer) | Negative control |
|---|---|---|---|---|
| T1 | **Tracking wordline per half.** A centre driver in the decoder band runs a dummy row the full half width, folds back on the adjacent track, and ends at a level receiver beside the controller. | RWL load row, edge riser and its M7/M9 return; `wordline_off_stages`; the write-timer start | WL fully off before PRE or enable release (`pre_exclusion`, `capture_recovery_ready`) | Shorten the tracking row to half length: PRE overlap must fail. |
| T2 | **Tracking bitline column beside the decoder.** Full height, K active cells at the far (top) end gated by T1's folded end, tracking precharge at the centre. | Right-edge replica column and its `rbl` return; replica delay chain N; `read_completion_stages` | Read completion margin, sense timing, `read_output_hold` | Halve K's pull-down: early `s_en` must fail read data. |
| T3 | **Tracking control bars per half.** The far end of each half's PRE, `sa_iso`, `s_en` and `w_en` bars returns to a settled-level receiver (threshold near the rail, not 50 %). | `pre_far`/`iso_far`/`sen_far`/`wen_far` (right half only today); `precharge_off`, `isolation`, `write_drive` and `enables_off` stage tables | `pre_exclusion`, `local_driver_covers_wl`, `restore_once`, `capture_recovery_ready`, on **both** halves | 2 pF on the left half's far PRE end must fail `pre_exclusion` on the left only. |
| T4 | **Tracking decoder.** One dummy predecode → decode → driver-input path from the address register, gating `wl_en`. | `setup_stages` (2–118) | First-read decoder setup reserve (`decoder_setup_1_5`), unselected-WL level | Remove one predecode stage's load: the setup reserve must fail. |
| T5 | **Write tracking.** A replica write driver writes a tracking cell at the far end of T2; completion fires when that cell flips. | `write_completion_stages` (4–42) | Write retention and selected-cell write checks at SS and SF −40 °C | Weaken the replica driver: the selected-cell write check must fail. |
| T6 | **Restore detection** on T2 (exists today as `rbl_delay_bar`). | `restore_stages` (2–16) | `restore_*`, `replica_reset` | Delay T2's precharge: `replica_reset` must fail. |

What stays outside tracking:
- **`write_clear` and `read_fired_held`.** These logic races are not RC
  distances, so a tracking line does not remove them.
- **Rail and PRE droop.** The V2.3.1 512-column findings were supply and bar
  resistance, not timing. They stay physical fixes (straps, shunts) with
  their own probes.
- **The select path.** It now needs a 1-of-N decode for 4:1 and 8:1.

## Risks

- **Return-wire skew.** T1 and T3 fold back, so the observed edge lags the
  real far end by the return wire. That is conservative but costs access
  time. The folded track's RC must match its data line, so it is drawn with
  the line's layer and width.
- **Left/right asymmetry.** The left half reaches its trunks through the bank
  channel crossing. T3 therefore needs one receiver per half; a single shared
  receiver would let the left half pass on the right half's evidence.
- **Level receivers.** A receiver near the rail is slower and more sensitive
  to PVT. Each needs its own corner screen, FF −40 °C to SS 125 °C.
- **RC model.** The default distributed RC (1 Ω / 0.1 fF per pitch) is
  illustrative. Tracking conclusions transfer only once the schematic RC is
  calibrated from the extracted V2.3.1 macros, including the left-half
  channel crossing.
- **Mux 4:1 and 8:1.** The select reserve is already 123–141 ps against a
  100 ps floor (V2.3.1, FF −40 °C). A 1-of-4 or 1-of-8 decode adds a stage
  and more lines, so the mux decode goes into the schematic prototype, not
  after it.

## Before-reference (cleaned tree, FineSim schematic)

The cleaned tree (commit 486b0e1) runs the V2.3.1 FakeRAM schematic case set:
19 cases per shape (5 corners × sequential/mixed, FF/SF −40 °C first reads,
read streams, complement polarity, SS hold/masked/stopped). Settings: nominal
devices, no local RC, the V2.3.1 clocks, FineSim V-2023.12-SP1 on the deck
translated by `dev/postlayout/hspice_deck.translate_schematic`, and the
unchanged scorer `tests/spice/phased_waveforms.py`. Each cell gives the
worst margin over the 19 cases and, in brackets, its corner (FFc = FF 1.1 V
−40 °C, SFc = SF 0.9 V −40 °C).

| Shape (clock) | Cases | select | local drv | read compl | WL off→sense | enable off→PRE | iso→enable | write compl | hold mV | sense V |
|---|---|---|---|---|---|---|---|---|---|---|
| 6T 16x4 (5.40/3.55 ns) | 19/19 | 119.2 (FFc) | 92.3 (FFc) | 13.6 (SFc) | 22.6 (FFc) | 44.1 (FFc) | 45.4 (FFc) | 102.3 (FFc) | 89.95 | 0.82 |
| 10T 16x4 (5.40/3.55 ns) | 19/19 | 168.7 (FFc) | 92.3 (FFc) | 22.5 (FFc) | 22.2 (FFc) | 44.1 (FFc) | 45.1 (FFc) | 83.2 (FFc) | 89.95 | 0.76 |
| 6T 32x32 (6.45/4.15 ns) | 19/19 | 137.5 (FFc) | 94.8 (FFc) | 18.0 (FFc) | 38.6 (FFc) | 51.3 (FFc) | 63.1 (FFc) | 105.2 (FFc) | 89.95 | 0.84 |
| 10T 32x32 (6.50/4.30 ns) | 19/19 | 186.9 (FFc) | 94.8 (FFc) | 27.7 (FFc) | 38.9 (FFc) | 51.4 (FFc) | 63.2 (FFc) | 87.6 (FFc) | 89.95 | 0.79 |

FineSim was checked against Xyce 7.4 on the same 6T 16×4 decks (FFc and SFc
first read, FFc and SS mixed). The check counts (3164–3170) and verdicts are
identical. Every ordering margin agrees within 4 ps, and FineSim is the
smaller (pessimistic) one at FF −40 °C; for example, select settling is
119.5 ps on FineSim and 123.1 ps on Xyce. One FineSim case takes 22–215 s;
one Xyce 16×4 case takes 826–1084 s.

The V2.3.1 negative controls reproduce on FineSim (SS 0.9 V 125 °C mixed,
6T 16×4). With 2 pF on both select-line far ends, 135 checks fail (172 at
FF −40 °C). With every write driver's select tied to VDD (ungated writes), 68
checks fail. Both counts equal the V2.3.1 Xyce records.

Every T1–T6 prototype is judged against this table: the same cases, clocks
and solver, with margins that are no worse.

## Decisions (user, 2026-11-30)

1. **Per half.** Each half gets its own folded tracking wordline (T1) and its
   own control-bar receivers (T3). The controller waits for the slower half.
2. **T1–T3 first, then T4–T6.** The tracking wordline, tracking bitline
   column and control-bar receivers are built and qualified first, replacing
   the guard-stage tables and the right-edge replica. The tracking decoder,
   write tracking and restore detection follow in V2.3.2, each gated on its
   own hazard case.
3. **K fixed per row class.** The schematic screen chooses the number of
   active tracking-bitline cells per row class, and the lookup freezes it.
   There are no programming straps.
