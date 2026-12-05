# FakeRAM macro interface — V2.3.1

V2.3.1 turns the compact 2:1-mux 6T and 10T macros into word-wide 1RW RAMs
with the FakeRAM2.0 pin set, so that their Liberty, LEF and Verilog views
([views record](../views/LIBERTY_LEF_V2_3_1.md)) describe a block a digital
flow can place and time. The interface is selected with
`sizing.interface: fakeram`. The V2.3.0 interface stays available as
`legacy`, and every legacy deck and layout is unchanged.

## Why the macro changed

Up to V2.3.0 the macro was a characterization vehicle. Only one bit was
latched (`OUT`/`OUT_B`, from the last column pair). The per-column sense
outputs `SA_Q` returned to VDD during recovery, before the next clock edge
(32×128 SS: `SA_QB63` back high at 17.35 ns, next edge at 18.2 ns), so they
could not be a clocked `rd_out`. Writes drove every column (`w_en` was not
gated by the column select), while reads returned one column of each pair
through `SEL0`/`SEL1`, which were external, unregistered inputs. `csb` and
`web` were active low.

## Interface

| Pin | Width | Meaning |
|---|---|---|
| `clk` | 1 | rising-edge capture |
| `ce_in` | 1 | chip enable, active high |
| `we_in` | 1 | write enable, active high |
| `addr_in` | log2(rows) + 1 | `addr_in[0]` selects the column of each pair, `addr_in[i+1]` is row bit i |
| `wd_in` | cols / 2 | write word |
| `rd_out` | cols / 2 | read word, held until the next read |

Depth is 2 × rows words. A rows count that is not a power of two leaves
unused addresses. Unlike FakeRAM's behavioral model, `rd_out` holds through
writes and deselected cycles (only a read updates it).

## Circuit

- **Inputs.** TIME_CONTROL inverts `ce_in`/`we_in` to its internal
  `csb`/`web`. Everything after its inputs is the V2.3.0 controller.
- **Column select.** `addr_in[0]` is registered with the row address and
  buffered onto `SEL0`/`SEL1` (one select buffer per line, sized for the
  mux and write-driver gate load). The select lines are now controller
  outputs.
- **Writes.** One data register per word bit feeds both columns' data
  buffers. Each column's write driver is gated by its own select:
  `ENB = NAND(w_en, SEL)`, `EN_loc = !ENB`. `w_en` and its far feedback to
  the controller are unchanged, so a write stores only the selected column.
- **Reads.** Every sense group drives its own D latch, enabled by `s_en`
  at that group's amplifier (as the single V2.3.0 latch was). An
  `OUTPUT_BUFFER` (a unit inverter and a 4× two-finger inverter) drives
  `rd_out[k]`. Without the buffer, a 0.1 pF load on the latch node kept it
  from swinging before its enable closed, and it fell back to the old value
  (extracted 6T 32×32, TT 1.0 V 25 °C).
- **Write teardown.** The overlapped-recovery controller reset its
  `write_done` latch from `access_admit_bar`. At the end of a write that
  re-raised `write_tail` while `access_request` and `pre_off_ready` were
  still falling, and `w_en` pulsed a second time with PRE already on: the
  gap grows with the request guard's load and was +56 ps on the extracted
  64×132 (a visible pulse), +26 ps on 32×512 and +10 ps on 10T 32×36, and
  negative on the measured V2.3.0 shapes (−83 ps at 16×4). FakeRAM
  controllers add `write_clear = !(access_admit | access_request)`
  (`WRITE_CLEAR_NOR`) as the reset term, so `write_done` clears only after
  both the admission and the request have dropped, in either order, and the
  write-drive a-term is off three gates before `write_tail` can re-rise.
  Schematic 16×4: `write_tail` re-rises 33 ps (FF −40 °C) to 115 ps (SS
  125 °C) after the request falls, one `w_en` pulse per write. The legacy
  controller keeps its reset, so V2.3.0 decks stay byte-identical.
- **Sizing.** The interface enters the sizing policy key with a topology
  revision (`fakeram-v2.3.1-write-clear`). The write-enable load is the
  gated NAND inputs, the sense-enable load includes the latch enables, and a
  select-line load sizes the select buffers. FakeRAM macros take their
  stage counts from `fakeram_sizing_lookup.json`, so FakeRAM-only overrides
  never change the legacy lookup or its timing baselines.

## Layout

- **Write slot.** A select NAND row sits below the data buffers. The former
  EN inverter becomes the local `ENB → EN_loc` inverter, and the tristate
  NMOS gates take `EN_loc` on the old EN track. `SEL0`/`SEL1` land on their
  own M4 bars, 280 nm clear of the row's supply bars, and `w_en` lands in the
  front row so the controller's drive access stays clear of the select
  crossings. An M2 jumper joins the pair's two buffer inputs. The slot's top
  rail is now VDD, so 425 nm separate it from the sense slot.
- **Write-slot ground feed.** The slot's two VSS rails (the select NAND
  row's at y = 0, shared with the abutting register band, and the tristate
  row's) carry the select discharge and the selected drivers' bitline
  current. As 70 nm M1 rails joined to their 140 nm M4 bars by one
  via1/via2 stack per slot (two 88 Ω cuts in the kit xRC deck, which charges
  only via1 and via2), with the bars fed from one end of each half, the
  tristate rail rose 0.19–0.22 V on 64×64 at FF −40 °C when the selected
  drivers switched, the unselected columns' `EN_loc` followed it, and on
  64×68 the output buffers on the shared bottom rail rose 0.12 V at the
  `w_en` edge (`local_driver_gated`, `rd_out held` failures). Each rail now
  carries an M2 strip with via1 cuts at 150 nm pitch along the slot and, on
  the tristate rail, via2/via3 cuts to an M4 strip wherever M3 is free
  (`compact_slots._rail_feed`; `write_vss_feeds` in the bank's
  `layout.json`). The supply grid then runs a 1.4 µm M9 bus per half and
  rail from the far end to the half's M9 VSS strap, stacked to the bar every
  eighth column (`power_grid.write_vss_bus`, `write_vss_buses` in the macro's
  `layout.json`). The controller's M7 far-end returns cross the right half
  at frame-dependent heights, so a bus takes the nearest height (the rail
  first, then ±100 nm steps within 3.5 µm) whose M7–M9 pads clear at three
  quarters of its tap sites, and its taps jog on M6 from the rail; at 64×64
  the right tristate bus sits 100 nm above its rail. A bus keeps the M9
  spacing from every other M9 run, so two buses never merge past the 1.5 µm
  wide-metal class; where an existing M9 VSS run already spans the half
  within reach (the 10T peripheral buses at 128 columns and more), the taps
  join that run instead (`shared_run`). Four-column arrays, whose halves are
  one slot wide, keep the trunk-end feed; a half with at most three tap
  groups (the 36-column class probes) takes the bus height with the most
  clear sites and accepts a single tap (`relaxed`), or keeps its trunk-end
  feed when no height clears one (recorded as skipped). Legacy 6T
  and 10T 32×32 macros rebuild XOR-identical to V2.3.0. A DC solve of the extracted 64×64 net
  predicted about 20 mV of rail rise after the feed; probes on the extracted
  macros at FF −40 °C show at most 28 mV (64×64), 48 mV (64×132) and 61 mV
  (32×512) on the tristate rails and 15–54 mV on the output-buffer rail.
- **Register band.** Each pair slot holds the word's data register (the
  V2.3.0 L rows) and its latch and buffer in two rows that keep the source
  topology. The latch takes the pair's sense output and `s_en` on M5 risers
  (x = 562.5 and 1687.5 nm in the slot, 390 nm from the bitline stacks).
  `wd_in[k]` and `rd_out[k]` land on M3 at the band's bottom edge. The slot
  is 7315 nm tall (two DFFs: 7730 nm).
- **Pins.** All pins are on macro edges: data on the bottom edge (M3),
  controller inputs on M10 at the left, bottom and top, supplies as before.
- **512 columns.** The corner controller sliced a gate only when it was
  wider than the frame, so the 32×512 PRE final stage (312 µm PMOS, 568
  fingers) was one 108 µm cell whose middle fingers took their gate through
  the cell's own poly/M1 comb: with the stage-4 output low at 7.5 ns, the
  middle gate was still 0.88 V at 8 ns and 0.50 V at 10 ns, the PRE-off
  edge took 6 ns, and the wordline rose while the bar was still charging
  (near ends 0.80–0.85 V, far ends 0.71–0.74 V after the bitline coupling
  dip, against the 0.88 V device-off level: `pre_exclusion` on every
  column). 512-column FakeRAM controllers now slice every gate wider than
  17 µm into parallel slices (`time_control.SLICE_CAP`; the ≤128×128,
  64×132 and 512×32 controllers have cells of at most 16.3 µm and are
  unchanged), and each half's 140 nm M4 PRE bar (288 µm, about 1 kΩ) gets
  an 800 nm M6 strap stitched down in every slot (`power_grid.CONTROL_STRAP`).
  On a 10T half the peripheral-tap M6 jogs cut the strap into 64 segments;
  the bare bar in those 63 gaps left a 142 mV gradient to the far end
  (0.888 V at FF −40 °C), so each gap is bridged by an M6 detour above the
  jogs (far end 0.979 V after). The left half reaches its M6 trunk beside
  the right half through the bank's 145 nm M6 channel crossing (132 µm,
  about 180 Ω), which held the whole strapped left half 116 mV below the
  controller pin; a 480 nm M6 strap over that crossing (800 nm collides with
  a neighbouring bus) lifts the left taps from 0.952 V to 0.991 V during the
  wordline (right half 1.011 V, pin 1.065 V). 256-column macros (128-column
  halves) need the same straps: with the bare bar the FakeRAM 32×256 FF
  −40 °C mixed case failed restore-once on all 206 left-half checks (the
  w_en-edge dip through the crossing), and the 10T 32×260 probe likewise;
  with the straps the case passes (restore before admission 8.4 ns, output
  hold margin 70 mV). Legacy macros keep their V2.3.0 layouts.
  Probe of the rebuilt 6T 32×512 (FF −40 °C first read, 0–20 ns, same
  19.2 ns clock): the middle finger's gate falls with the stage-4 output
  (0.29 V at 6.0 ns, 0.05 V at 6.5 ns), the PRE pin crosses 0.55 V at
  5.85 ns and reaches 1.05 V by 6.5 ns (before: 0.93 V at 12.75 ns), the
  far bar ends follow within 150 ps, the wordline rises at 7.0 ns (before
  12.8 ns), and during the wordline window the bar holds 0.95 V (left) and
  1.01 V (right) at every tap. Its FF −40 °C first-read case at the
  19.2 ns clock (154,234 checks) passes every precharge-exclusion and
  restore check; the one remaining failure is the decoder-setup 1.5×
  reserve gate, and not on its margin (+1.2 ns): the three decoder outputs
  of the selected row's group (rows 28–30 for row 31) rise to 0.118 V for
  about 100 ps, 180 ps after the wordline enable falls (a far row dips
  −24 mV at the same time), 8 mV over that gate's 0.1 VDD limit (32×32:
  0.016 V, 32×36: 0.076 V). The wordlines themselves stay off (the
  scorer's strict checks pass). A probe of the extracted run confirms the
  mechanism: the local VSS of the selected driver and its decoder group
  (rows 28–31) rises to +0.119 V and their VDD sags to 0.94 V as the
  512-column wordline discharges, while a far row's rail moves −20 mV; the
  decoder band's row-rail feed at 512 columns is the next physical item.
  <!-- 512 CAMPAIGN -->

<!-- AREA TABLE -->

## Verification

Lookup `v2.3.1-fakeram-2` (sha `97debf2a`): the 10T 32×32 class takes 16
PRE-off and 8 read-completion stages (was 8 / 6), the 10T 64×32 class 12
PRE-off stages (8) and the 10T 64×64 class 16 (12). Evidence on fed macros
(write-slot ground feed): 10T 32×16 first reads pass with the decoder margin
at 52.6 ps (2.5 ps before) and read completion at 59.1 ps (35.8); 10T 32×32
passes FFc_first_read / FSh_mixed / SS_mixed with read completion 66.9 ps
(the unfed anchor had 25.6 ps at FSh_mixed); 10T 64×16 45.5 ps and 64×36
60.4 ps decoder margin (10.2 / 15.2 before); 10T 32×36 (32×64 class,
unchanged) 52.2 ps. 6T source decks are byte-identical under the new lookup.
The 512-column classes keep the shared 512×512 reference: on 32×512 at FF
−40 °C the PRE line itself droops during a read (far ends 0.70–0.73 V, the
near-centre tap 0.79 V against the 0.88 V device-off level) because the
bitline discharge couples onto a 288 µm, about 1 kΩ half bar, and the
controller's PRE-chain stage-4 rail sags to 0.66 V; no stage count fixes
either, so 512-column shapes carry no clock until the bar and rail feeds
are reworked.

**Scorer contract.** For FakeRAM traces the waveform scorer decodes the row
and the column bit from `addr_in`. A write updates only the selected column,
so the unwritten neighbour's retention is checked. Every `rd_out` bit must
read correctly after the deadline and hold through writes, idles and parked
clocks. The select lines must be settled and exclusive whenever the access
uses them, from the first `WL_EN` (reads) or `W_EN` (writes) rise to
completion. Each written column's local enable must cover the WL, and the
others stay off. New metrics: `min_select_settled_before_use_ps`,
`min_local_driver_on_before_wl_ps` (100 ps ordering floors) and
`min_read_output_hold_margin_mv`. The FakeRAM case set adds a half-select
pattern (unwritten neighbours read back, `rd_out` toggling both ways),
complement-polarity cases (background 1 at FS 125 °C and FF −40 °C) and
read streams that store 1s beside unwritten 0s.

**Negative controls.** With every write driver's select tied high (ungated
writes), the scorer fails 68 checks, led by retention of the unselected
neighbours. With 2 pF on both select line ends, it fails 135 checks: select
settling and exclusivity, then cell corruption (select reserve −1143 ps).

**Schematic (Xyce, nominal, five corners, 16×4 and 32×32, 6T and 10T).**
16×4 6T and 10T pass 17/17; 32×32: <!-- GATE2 32 -->. The tightest
reserves are at FF −40 °C (select 123–141 ps, gated driver 95–97 ps before
WL). In the first pass the select window began at admission. The
registered select can still be switching there, during the previous
access's restore (about 20 ps after admission at FF/SF), so the window now
starts at first use.

**Extracted macro (FineSim, R+C+CC).** The first FakeRAM 6T 32×32 macro
(without the output buffer) passed DRC 0, LVS CORRECT and all 17 post-layout
cases at the V2.3.0 clock (6.45 / 4.15 ns), with every floor met: select
334 ps, gated driver 181 ps, read completion 64.8 ps, decoder setup 86.9 ps.
Against the V2.3.0 32×32 confirmation, SS access was 52 ps faster and read
occupancy 235 ps shorter. <!-- BUFFERED GATE -->

**Write teardown.** On the extracted 64×132 (the shape with the visible
second `w_en` pulse, +56 ps), FF −40 °C mixed and SS 125 °C mixed pass at
14.75 ns with one `w_en` rise per write; `write_tail` re-rises 81 ps (FF)
and 283 ps (SS) after `access_request` falls. The extracted 10T 32×36
(+10 ps before) passes FF −40 °C mixed at 6.70 ns (read completion margin
75 ps). Schematic 16×4 passes SS mixed, FF −40 °C mixed and first read.

**Legacy identity.** Legacy decks are byte-identical to V2.3.0 (6T 16×4 and
64×64, 10T 32×32). Legacy 6T and 10T 32×32 macros built by the V2.3.0 tree
and by this release XOR to zero on all 28 layers, with identical labels. The
local test suite gives the V2.3.0 result (485 tests, the same historical
failures).

## Limits

Nominal devices at a finite set of corners; no yield qualification. FakeRAM
clocks are published only where the FakeRAM macro was measured
([clock record](../timing/FAKERAM_CLOCKS_V2_3_1.md)).
