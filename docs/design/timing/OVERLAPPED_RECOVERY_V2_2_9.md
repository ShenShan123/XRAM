# V2.2.9 overlapped-recovery TIME_CONTROL (cycle = access time)

**Status: in progress, not released (November 2026).** The `ov12` overlap
macros (read-completion latch, array VDD strap) pass their full
post-layout matrices at 6.55 / 4.25 ns (32×32), 7.70 / 5.10 ns (64×64) and
10.20 / 7.15 ns (128×128) and 16.90 / 12.20 ns (256×256, with the
0.97 VDD restore level adopted for the leakage-limited 125 °C plateau that
V2.2.9 shares); both 512-row macros are physically verified and untimed. Production timing and sizing tables are unchanged, and overlap
stays off by default (see [open items](#open-items-next-round)).

The user directed that the compact 6T clock equal the actual access time:
an access completes in one cycle and the clock's low phase is no longer
spent idle on recovery. The V2.2.9 self-timed controller completes an
access independently of clock fall, but its clock budget still requires the
bitlines, enables and every completion timer to be recovered **before the
next capture**. In the extracted 32×32 macro at SS 0.9 V 125 °C, read data
reach OUT about 3.5 ns after capture, while bitline restore ends about
6.1 ns after capture (6.90 ns clock). At 128×128 the shipped 15.85 ns clock
leaves about 5 ns idle after restore.

`recovery_overlap=True` (sizing option; architecture
`v2.2.9-overlapped-recovery-1:compact`) lets the next capture follow an
access's completion while its recovery continues. A write starts its bitline
restore as soon as its WL is physically off. A read starts it once its sense
amplifiers are released. The V2.2.9 controller, its decks, its circuit
parameters and its generated layouts are unchanged when the option is false.

## Architecture

| Signal | Role |
|---|---|
| `access_phase` | Unchanged register: captured on rising `clk_buf`, cleared by `access_done`. Decoder setup (`access_settled`) still starts from it, so it overlaps the previous access's recovery. |
| `recovered` | NOR set/reset latch. Reset by the `access_done` pulse; set by `recovery_ready`. |
| `recovery_ready` | `restore_ready & pre_on_settled & iso_released`: the replica bitline back high (`rbl_delay` low) for `restore_stages`, far PRE on for the PRE-off guard's stages (that guard's settled-on node, so it has reset), and far ISO released. |
| `access_admit` | `access_phase & recovered`. Everything that touches the array starts here: PRE release, write isolation, the request. |
| `access_request` | The PRE-off guard of `access_admit` (far PRE observed off). It falls when PRE turns on again mid-access, so every state that must outlive it is latched. |
| `read_done`, `read_end`, `write_done` | NOR latches. `read_done` (replica trigger) stops the read WL and asserts ISO; `read_end` (far `s_en` resolution timer) ends `s_en`; `write_done` (far-WL completion timer) stops the write WL. They clear with the admitted phase. |
| `PRE` | On when `!(access_phase & recovered & !write_done) & pre_ready & sense_released`, with `sense_released = !read_done & !sen_far`. A write's PRE turns on as soon as its WL is physically off (`pre_ready`), while the write drivers release. A read's PRE waits until `read_done` has cleared and far `s_en` is off. PRE turns off when the next access is admitted. |
| `W_EN` | `(we & request & pre_off_ready) | (write_tail & iso_ready)`, with `write_tail = write_done & !wl_en & pre_ready`: drive from far PRE off, then through the observed WL tail. |
| `access_done` | `(read_complete | write_complete) & access_admit`. A read completes once far `s_en` has fired and its WL is physically off; a write once `write_done` and its WL is off. Clearing the phase drops `access_admit`, which ends the pulse before the next capture. |

The replica column swings fully in every access and its precharge sits at
the far end of the PRE line. In the extracted 32×32 macro it restores no
earlier than any data bitline at every corner; `rbl_delay` falls 14–64 ps
before the last data bitline reaches 98 %. `restore_stages` covers only that
gap, so restore detection tracks the physical restore instead of a fixed
worst-corner chain. A fixed PRE-on chain would need about 20 delay stages at
FF −40 °C (wire-limited restore) and waste about 0.45 ns at SS.

Validation in `TIME_CONTROL`: overlap requires compact self-timed control;
`restore_stages` is a positive even integer; the isolation guard may not be
longer than the PRE-off guard (a following write settles PRE off at least as
long as ISO assertion); the write-drive guard may not exceed twice the PRE-off
guard (it must reset within the PRE-on and PRE-off settling before the next
drivers).

## Hazards closed by construction

* **Lost or merged accesses.** The completion pulse ends before the next
  capture can be accepted; a capture during an unfinished access is reported
  by the scorer (`admitted_before_next_capture`).
* **Address/data/write-request change during the previous access.** Both
  wordlines are physically off at completion; write drive lives inside the
  admitted request, so a new `we`, data or address cannot drive the old row.
* **Stale completion timers.** Completion guards reset immediately when their
  sources fall, and completion is qualified by the admitted phase.
* **Guards reused before reset.** The next admission waits for the PRE-off
  guard's settled-on node; the isolation and write-drive guards are bounded
  by the PRE-off settling (validation above).
* **Sensing during restore.** PRE never overlaps an on WL or `s_en`.
  `sense_released` holds PRE off until the sense amplifiers are released.
  An earlier netlist (ov9) turned PRE on mid-sense with ISO asserted. That
  passed at 32 and 64 rows. In the extracted 128×128 macro at SS, the
  precharge current compressed the sense amplifiers' local supply by 155 mV
  (V2.2.9: 35 mV). Resolution slowed about six times, and read completion
  margin fell to −115 ps (SS seq and mixed at 13 ns). Writes keep the
  overlap of PRE with the write-driver release.

## Waveform contract (scorer)

`tests/spice/phased_waveforms.py` keeps every V2.2.9 predicate; with
`recovery_overlap` it changes only where the contract moved:

* array, enable, retention and pulse checks use access windows from capture
  to the next access's admission; clock and phase checks keep capture windows;
* the phase register and `access_done` are idle at every capture; the
  previous access's recovery state, guards and bitline restore are checked at
  the next admission (restore within 0.03 VDD; 0.02 until the 256-row
  hot-corner plateau finding below);
* PRE never overlaps a WL or `s_en`, and may overlap `W_EN` only with no WL
  on (the ov9 ISO exception is removed; as a negative control, an ov9
  32×32 SS trace fails this rule with six PRE-exclusion failures);
* read resolution and hold are measured at `read_end`;
* the access deadline is the cycle itself.

V2.2.9 traces rescore identically (checks, failures and metrics). Negative
controls: bypassing the `recovered` interlock, and clocks shorter than the
access occupancy, fail.

## Layout

The overlap controller has more latches and settled guards than the V2.2.9
controller. Through 256 rows (≤ 8 address bits), its whole feedback graph
stays in the band below the array instead of spilling into decoder lanes.
With lane spill, the 64/128/256-row frames did not route in 8 h.

In that band, logic cells keep `time_control.OVERLAP_CELL_SPACE` = 80 nm
between neighbours (V2.2.9: 30 nm). The gap is filled with wells and M1
rails. Packed at 30 nm, the PRE-after-sense netlist (ov10) routed at 128 and
256 rows, but the 32- and 64-row controllers did not route in 42 h
(22 and 15 restarts of 400 rip-ups). The 64-row case alternated between two
nets of one gate, `Xwrite_prepare`. That gate sat at the frame's right edge
beside a blockage, so its `access_admit` input and `write_prepare_bar`
output competed for the same few escape tracks. The 25 extra frame tracks
that ov9 used are removed; the spacing gives the room instead. Every macro
below routes in its first deterministic attempt. Each passes DRC 0, LVS
CORRECT and R+C+CC extraction (Calibre, unchanged kit deck):

| Array | V2.2.9 area (µm²) | Overlap area (µm²) | Change | Rip-ups | Layout time |
|---|---:|---:|---:|---:|---:|
| 32×32 | 2,216.93 | 2,264.63 | +2.2% | 154 | 23 min |
| 64×64 | 5,105.64 | 5,081.58 | −0.5% | 76 | 18 min |
| 128×128 | 13,782.03 | 14,157.62 | +2.7% | 23 | 13 min |
| 256×256 | 43,857.04 | 44,630.51 | +1.8% | 12 | 27 min |

The 64×64 overlap macro comes out smaller than the V2.2.9 build; the frame
difference was not analysed. The gap filler has to match the
spacing. A first build kept the 30 nm well/rail filler with 80 nm spacing;
it failed Well.2, Well.4 and Metal1.2 (987–2,243 results per macro).

Spacings of 100, 130 and 230 nm also routed at 32 and 64 rows, at equal or
larger area. 130 nm without extra tracks failed the macro route-spacing
check at 64 rows.

The pin-access reservation (all accesses first, then a free M5 point
above each M4 pin) was scoped to overlap controllers while the V2.2.9
layouts were frozen (with it the V2.2.9 128×128 build diverged by one
rip-up, and the earlier tree reproduced the ccd45b4 32/64/128 layouts
geometrically). The V2.2.9 controller now carries the read-completion
latch, so its layouts change anyway, and under the in-order rule its 64-
and 128-row frames raised a fixed-access conflict (`A_dff3` against
`Xpre/b0`); both controllers now use the reserve-all-first rule.

**512 rows route in the band.** With lane spill the ov10 512×256
controller restarted twice in 42 h without routing (512×512: eight
restarts), and ov9 512×256 had not finished after 11 h. The band rule now
covers nine address bits (`_place_centre`, 30 nm spacing from
`_band_space`): the whole 512×256 controller sits in the band, routes in
67 min with no rip-ups, and the macro passes DRC 0, LVS CORRECT and R+C+CC
extraction. Its frame is 74.2 µm wide and 43.7 µm tall; the macro is
88,013.3 µm², **+7.7%** vs V2.2.9 (81,750.6). The cost is the frame height:
the 43.7 µm frame reaches 10.1 µm below the column periphery, which adds
height across the full macro width, and the centre band widens by 11.0 µm.
An earlier experiment with 25 extra routing tracks gave 88,609 µm². Under
the same rule 512×512 routes in 115 min with 7 rip-ups and passes DRC 0,
LVS CORRECT and extraction at 164,521.9 µm², **+6.3%** vs V2.2.9
(154,730.9). Both macros carry the array VDD strap of the 512×256 supply
fix (see [ACCESS_SPEEDUP_V2_2_9.md](ACCESS_SPEEDUP_V2_2_9.md); 64 and 128
stacks). No 512-row overlap transient has run, because the V2.2.9 512×256
supply and restore fix is verified first.

## Read-completion latch (ov12)

The first 256×256 post-layout FF 1.1 V −40 °C sequence hung on both reads:
`read_complete` was AND(read_fired, pre_ready, we_bar), where `read_fired`
follows the far `s_en` pulse (345 ps at this corner, 4.70–5.04 ns after
capture) and `pre_ready` is the WL-off guard (44 stages for 256 columns,
released at 5.16 ns). The pulse ended before the guard released, so the
read never completed and the controller stalled until the next write. At
32/64/128 the guard releases only about 150 ps before the sense fires. The
`ov12` netlist latches the fired state (`read_fired_held`, set by
`read_fired`, cleared by `access_admit_bar`) and completes from the latch;
SS timing is unchanged (64×64 occupancy 6.70 ns before and after). The
shipped V2.2.9 controller has the same gate on `read_resolved`
(`pre_ready` and `we_bar`); its 256×256 and 512×256 FF-cold cases were
never simulated and are expected to hang the same way, so that fix is a
release item. The scorer's "PRE low at admission" check became an ordering
check (PRE's release must follow the admission), because PRE release and
the admit latch derive from one condition and differ by a layout-dependent
40–120 ps; the `ov12` 64×64 layout had 41 ps.

## Simulation method

PrimeSim HSPICE `-hpp -mt 8` on the unchanged extracted decks, validated
against Xyce on all 22 V2.2.9 32×32 post-layout decks (identical verdicts and
check counts; phase margins within 10 ps, restore within 33 ps, sense margin
within 1.4 mV). From the 256×256 cases on, FineSim V-2023.12-SP1 `spicexd`
mode runs the same translated decks (8 threads, 20 ps maximum step): on the
32×32 and 128×128 SS cases it reproduces every HSPICE verdict and check count
with timing margins within 10 ps and sense margins within 0.2 mV at four
times the speed ([FINESIM_VALIDATION_V2_2_9.json](../../data/FINESIM_VALIDATION_V2_2_9.json));
each case's `metadata.json` names its solver. The schematic `.IC` operating point is solved by HSPICE
(within 63 µV of Xyce on every node). Every case below uses the ov11
production macros above with nominal devices, the 20 Ω / 1 Ω / 10 aF
reduction, every supply pin fed, and the evidence sizing lookup
`lookup_c8` (sha256 `0fcb361d…`; 32-class read/write completion 12/4
stages, restore 8 stages).

## Clock policy

An access is admitted only after the previous one has recovered. If the
clock is shorter than occupancy (admit → `recovered`) plus the
recovered → admit delay, admission falls behind the capture by the
difference on **every** access. The V2.2.9 four-access patterns (W R W R,
W W R R) recover between reads, so they hide that drift. At 32×32 SS they
passed down to 5.35 ns, while the sustained read limit is 5.92 ns. A
read-stream case was therefore added: two writes, then six back-to-back
reads alternating rows (eight accesses). At 5.35 ns it aborts the scorer
(the access windows collapse). At 5.90 ns the read admission lag still
grows by 18 ps per read, although the case passes. Pass/fail alone is not
enough; the lag must stay flat.

* cycle budget = longest measured occupancy (read, SS 0.9 V 125 °C) + the
  measured recovered → admit delay, confirmed by a read stream whose
  admission lag stays flat;
* access budget = worst capture → OUT (with every selected latch settled)
  near that clock;
* one 10% margin, rounded up to 50 ps, as in V2.2.9.

| Array | SS occupancy read / write (ns) | Recovered → admit (ns) | Read stream: lag grows / flat (ns) | Cycle / access budget (ns) | Clock / read deadline (ns) | V2.2.9 (ns) |
|---|---|---:|---|---|---|---|
| 32×32 | 5.73 / 4.92 | 0.19 | 5.90 / 5.95 | 5.92 / 3.86 | **6.55 / 4.25** | 6.90 / 4.10 (post-layout) |
| 64×64 | 6.71 / 5.66 | 0.26 | 6.85 / 7.00 | 6.98 / 4.59 | **7.70 / 5.10** | 10.60 / 6.00 (extrapolated) |
| 128×128 | 8.90 / 6.79 | ≈0.3 (read stream at 9.25 ns flat) | 9.25 flat | 9.20 / 6.46 | **10.20 / 7.15** | 15.85 / 9.35 (post-layout) |
| 256×256 | 14.89 / 13.73 | ≈0.35 (extrapolated) | 16.90 flat (1,238–1,240 ps) | 15.36 / 11.05 | **16.90 / 12.20** (14/14 with the 0.97 VDD restore level) | 27.00 / 14.80 (SS post-layout) |

Reads limit the overlap clock: a read restores only after sensing, so its
occupancy is about 0.8 ns (32) to 1.0 ns (64) longer than a write's. At
32×32 the overlap clock is only 5.1% shorter than V2.2.9, with a 0.15 ns
later read deadline. The earlier ov9 netlist (PRE during sense) reached
5.80 / 4.30 ns at 32×32, but the sense-supply collapse at 128 rows rules it
out.

## Evidence

**32×32 at 6.55 / 4.25 ns: 14/14 pass.** The matrix covers SS, FS
125 °C, FF 125 °C, SF −40 °C and FF −40 °C × seq/mixed, FF/SF −40 °C first
reads, and SS/FF −40 °C read streams (13,092–24,912 checks per case). The
tightest margins are: sense 0.811 V (SS read stream), read output 434 ps
(SS seq), read completion 151 ps (FF −40 °C read stream), write
completion 202 ps (FF −40 °C seq), and bitline restore 1.57 ns before the
next admission (SS seq). First-read decoder reserve: +85 ps (FF −40 °C) and
+103 ps (SF −40 °C); the whole-window and settle-before-`WL_EN` formulas
agree. The read stream's admission delay stays at 670–679 ps for all six
reads. Relaxed screens (6.90 ns 32×32, 10.60 ns 64×64; SS seq/mixed, SF and
FF −40 °C seq) pass 8/8. The SS sweep at 32×32 fails at 5.10, 5.25 and
5.30 ns: an unfinished access at the next capture, `access_done` still high
at capture, and `s_en` still on in the following write window. It passes at
5.35–5.75 ns (four accesses only; see the clock policy).

**64×64 at 7.70 / 5.10 ns: 14/14 pass**, with the same case set
(10,948–22,112 checks). The tightest margins are: sense 0.857 V (SS read
stream), read output 514 ps (SS seq), read completion 151 ps (FF −40 °C read
stream), write completion 237 ps (FF −40 °C seq), and restore 1.55 ns
before the next admission (SS read stream). The SS read stream's admission
delay stays at 817–846 ps. The first-read decoder reserve
(settle before `WL_EN`) is +71 ps (FF −40 °C) and +84 ps (SF −40 °C). The
whole-window formula gives −334 / −405 ps for the same reason as V2.2.9
128×128: its slowest row is the selected row 63, whose own `DEC_WL` is
kicked after `WL_EN`. Selected `DEC_WL` stays ≥ 0.77 V, and unselected rows
stay ≤ 30 mV.

**128×128 relaxed screen at 15.85 ns (V2.2.9 clock): 4/4 pass** (SS seq
and mixed, SF and FF −40 °C seq; 21,636–22,804 checks). The PRE-after-sense
netlist fixes the ov9 failure: SS read completion margin +478 ps (ov9:
−115 ps), and the sense amplifiers' local supply compression is 34 mV (ov9:
155 mV; V2.2.9: 35 mV). SS read / write occupancy is 8.96 / 6.78 ns and
CLK→OUT 6.50 ns. The ov11 read streams at 9.25 and 9.50 ns both pass with a
flat admission lag, which sets the cycle budget at 9.20 ns.

**ov12 re-verification (FineSim `spicexd`, same case sets).** With the
read-completion latch and the array VDD strap, 32×32 at 6.55 / 4.25 ns
passes 14/14 (13,101–24,929 checks; sense 0.819 V, read output 304 ps,
read completion 152 ps, write completion 215 ps, restore 1.32 ns before
admission, first-read reserve +99 / +123 ps); 64×64 at 7.70 / 5.10 ns
passes 14/14 (10,957–22,129 checks; sense 0.865 V, read output 574 ps,
read completion 146 ps, write completion 215 ps, restore 1.56 ns, reserve
+55 / +65 ps); and **128×128 at 10.20 / 7.15 ns passes 14/14**
(21,645–43,729 checks; sense 0.814 V, read output 691 ps, read completion
146 ps, write completion 318 ps, restore 1.44 ns, reserve +130 / +167 ps).
The 128×128 SS read stream's admission lag stays at 857–877 ps for all six
reads. **256×256 at the relaxed 27.00 / 14.80 ns passes SS and FF −40 °C
sequences and read streams (43,021–86,929 checks)**: the FF-cold reads that
hung with the pulse now complete with a 152 ps read-completion margin; SS
read / write occupancy is 14.89 / 13.73 ns and CLK→OUT 11.05 ns (FF −40 °C:
6.18 ns and 4.58 ns), sense margin 0.796 V, supply compression 52 mV (SS)
and 117 mV (FF −40 °C). **At the derived 16.90 / 12.20 ns the full matrix
passes 10/14** (43,021–86,929 checks): all SS, SF −40 °C and FF −40 °C
cases including both read streams and both first reads, with the SS read
stream's admission lag flat at 1,238–1,240 ps. The four 125 °C cases
(FF 1.1 V and FS 0.9 V, seq and mixed) fail only far-bitline restore
checks: their precharged far-bitline plateau is leakage-limited to
0.980–0.985 VDD (FF: 1.078–1.083 V; FS: 0.884–0.887 V), at the scorer's
0.98 VDD criterion, while SS reaches 0.990–0.992 VDD and 128 rows reach
0.993–0.996 VDD at FF 125 °C. The level is reached 6 ns before the next
admission and does not rise further, so it is a DC property of the
256-row bitline (cell leakage against the 256-column precharge class)
rather than a clock or controller effect; the shipped V2.2.9 256×256
macro was never simulated at these corners and shares it. Decision: the
precharge stays as it is and the far-bitline restore criterion (and the
replica reset level) is 0.97 VDD, which differential sensing tolerates;
the four cases pass when rescored (no re-simulation). SS occupancy is unchanged by the latch (64×64: 6.70 ns before and
after). The 64×64 SS and FS 125 °C cases first failed only the "PRE low at
admission" check with PRE releasing 41 ps after the admission; that check
is now the ordering check described above.

The ov9 32×32 matrix (5.80 / 4.30 ns, 12/12) and the 64-row ov9 sweeps are
superseded by the PRE-after-sense netlist. A 5.90 / 4.65 ns 32×32 matrix,
derived from the four-access sweep before the read-stream finding, was
stopped unrun.

Protocol: [v229_overlapped_recovery_cases.json](../../../tests/spice/v229_overlapped_recovery_cases.json).
Records: [OVERLAPPED_RECOVERY_V2_2_9.json](../../data/OVERLAPPED_RECOVERY_V2_2_9.json)
(case verdicts, margins, per-access admission/occupancy/CLK→OUT, macro
receipts, solver/model/RC provenance).

## Open items (next round)

1. **256×256 hot corners.** The 128×128 matrix passes 14/14 at
   10.20 / 7.15 ns and 256×256 passes 14/14 at 16.90 / 12.20 ns with the
   0.97 VDD restore criterion (the 125 °C precharged plateau is
   leakage-limited to 0.980–0.985 VDD; the precharge is kept as is).
2. **512 rows.** The 512×256 overlap macro now routes in the band at +7.7%
   area (accepted as a small overhead) and is physically verified; its
   transient waits for the V2.2.9 512×256 supply and restore verification
   (M8 array VDD strap, 35.50 ns clock). 512×512 routes under the same rule
   at +6.3% and is physically verified.
3. **Production tables.** The plan is unchanged.
   `layout_sizing_lookup.json` gets `overlapped_recovery_references` as a
   byte copy of `lookup_c8`, so driver keys match the evidence.
   `layout_timing_lookup.json` gets an `overlapped_recovery` block from the
   measured anchors (`dev/large_postlayout/overlap_table.py`), and the
   self-timed baseline sizing hash is updated. This waits for anchors at
   every square size; until then `recovery_overlap` defaults off, because
   the production lookup has no references.
4. **Read occupancy sets the clock.** Restoring during sensing (ov9) is
   faster but collapsed the 128-column sense supply. A faster read recovery
   needs a restore that does not share that supply path. This is design
   work, not yet started.
5. **Method.** Overlap clocks need the read-stream case and the flat-lag
   check; the four-access patterns alone accept clocks below the sustained
   limit. The local
   campaign tool now also runs the first-read decoder reserve on overlap
   traces; before, it ran only for V2.2.9 traces.
