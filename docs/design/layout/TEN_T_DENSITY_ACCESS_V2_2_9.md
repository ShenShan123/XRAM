# 10T bank density and complete-access timing

## Results recovered on 2026-11-18

The 64×64 recovery-before-capture macro passed all nine Spectre PVT confirmations and three functional patterns at an 8.95 ns period and 5.20 ns read deadline. [Archived 64×64 reference results](../../data/ACCESS_10T_64_V2_3_0.json)

At 256×256, the four 60 ns Spectre stress runs all completed. Each failed write-data stability on the first write, so this campaign did not establish a working clock for that shape. The 256×256 timing note identifies the old GDS and records the later supply-feed experiments on the shared controller. [256×256 evidence and timing](../timing/ACCESS_10T_256_V2_3_0.md)

## Status recorded on 2026-11-08

The five-size post-layout campaign is **in progress**. The requested sizes are
32×32, 64×64, 128×128, 256×256 and 512×512. Timing and sizing entries must come from
completed simulations of each complete extracted macro. Array-only results,
schematic peripherals and estimates do not qualify entries. No new 10T clock
or sizing values have been promoted yet.

Per the revised user scope, 32×32 and 64×64 retain all nine PVT points. The
larger arrays use SS/hot, FF/cold, FF/hot and SF/hot stress cases, selected from
the measured latency, control-ordering, retention and sense-margin limits of
the smaller arrays. The existing 128×128 TT run is retained as a reference.
One nominal TT RC extraction is reused unchanged for each layout's transistor
PVT simulations. Large-array coverage is a selected stress subset, not an
exhaustive nine-point envelope. The 512×512 candidate needs its own layout and
validation; it is outside the existing class-based 256-column timing envelope.

The protocol is [v229_10t_density_access_cases.json](../../../tests/spice/v229_10t_density_access_cases.json).
Generated files and local runners are under
`outputs/layout/compact_10t/density_access/` and
`dev/compact_10t/density_access/`.

## Layout change

The former 10T bank placed the entire native-pitch 6T replica/load assembly
above the data array. The revised bank places the replica column beside the
data and only the dummy-load row above it. Both retain their own well straps.
The inward wordline contacts and opposite wells have explicit clearance.
The 2010×940 nm 10T bitcell and its source transistor dimensions are unchanged:
PD 287.5 nm, PG/FD 135 nm, PU 90 nm, L 50 nm. The 287.5 nm PD remains an explicit
physical candidate, rather than silently rounding the released 287 nm width.

Matched-source bank comparisons, excluding the controller:

| Shape | Before (µm²) | After (µm²) | Reduction |
| --- | ---: | ---: | ---: |
| 16×4 pilot | 1,482.7092 | 1,242.6989 | 16.19% |
| 128×128 | 57,691.9943 | 42,284.9426 | 26.71% |

Areas use actual GDS bounds, including metal/well overhangs, rather than the
smaller logical frames in the bank manifests. These comparisons retain
identical source decks and device inventories. Both
revised banks pass Calibre DRC, LVS and distributed R+C+coupling extraction.
A separate same-source 6T comparison has zero polygon XOR on every GDS layer.
These are physical results, not waveform qualification of the new macros.

All four complete macros have been generated and pass DRC and LVS. The 64×64
controller uses a frame fitted to the 10T bank; the 256×256 controller uses an
8 µm wider routing channel. These placements preserve the source device sizes.
Extraction is complete through 256×256; the 512×512 layout and extraction are pending.
Complete-macro simulation remains
separate from the matched-source bank area comparison above.

| Complete macro | Actual GDS area (µm²) | Post-layout timing status |
| --- | ---: | --- |
| 32×32 | 5,159.3664 | Nine PVT confirmations and three functional patterns passed |
| 64×64 | 14,543.7853 | Final-period corner confirmation in progress |
| 128×128 | 44,240.1883 | TT first-write data-stability failure under investigation; stress corners running |
| 256×256 | 156,803.6127 | Extracted; selected stress-corner simulations running |
| 512×512 | — | Source/layout preparation in progress; no area or timing claim |

The completed 32×32 runs give worst data-valid and full-recovery bounds of
3.763 ns and 6.606 ns, rounded upward to 1 ps. One 10% reserve and upward 50 ps rounding give
a 4.15 ns data deadline and a 7.30 ns repeat period. All nine corners and
three functional patterns pass at that common clock with resolved timing
margins. The five-size table publication remains pending the larger arrays.

The completed 128×128 TT trace fails the first-write data-stability check on
columns 0–23. DIN_BUF0 reaches 0.8824 V while the selected wordline is active
at a 1.0 V supply; the required lower bound is 0.9 V. Its readback and other
functional checks pass, but this trace cannot qualify a timing entry. A short
replay with local supply-terminal probes is being used to diagnose the dip.
A separate candidate adds distributed supply straps to the left periphery.
It passes DRC and LVS with the same source devices and macro outline; its
new RC extraction and transient verification remain pending. It has not been
adopted as the characterized layout.

## Source and reference topology

The existing physical 10T bank has a native 10T data array and a 6T reference
column and dummy loads. The normal schematic 10T testbench instead creates a
10T reference column. Those circuits must not share a qualification record.
The diagnostic source now explicitly selects `replica.cell_type: SRAM_6T_CELL`.
This choice is included in the frozen driver identity and cannot change when
reusing that identity. It requires compact control and fixed diagnostic timing.
Automatic 10T completion clocks remain disabled until post-layout qualification.

The data, reference, controller, decoder, write/precharge/sense circuits,
2:1 mux, registers, latch and supply grid are all included in the extracted
simulation. Every MOS remains present. There are no frozen cells or schematic
peripheral replacements.

## Timing contract

Read-data availability and readiness for another access are measured separately.
A cycle ends only after the control and enable nets reset, every sampled stored
cell reaches its expected logic rails, array and replica bitlines restore, and
both sense nodes recharge. Bitline and sense-node restoration use 0.98–1.02 VDD;
stored data and logic controls use their existing 0.1 VDD rail-error bounds.
A short repeat period must pass back-to-back accesses; an earlier output-valid
edge alone is not a cycle-time result.

The local legacy waveform checker samples sense nodes at a fixed half-cycle
related deadline. That contract is unsuitable after completion control has
already reset those nodes. The campaign uses the existing V2.2.9 completion
checker, which samples them at completion and separately checks subsequent
recovery. Its source hash and adaptations are recorded in
`checker_provenance.json`. The 10T sense floor remains 0.28 VDD, with the
checker's 1.5× nominal reserve; no 6T offset or supply-margin credit is transferred.

The 16×4 TT pilot passes 1,459 checks over four accesses. With a 20 ns diagnostic
clock, standard-accuracy and faster Spectre settings give read access of
1.4231/1.4251 ns and complete recovery of 2.6282/2.6317 ns. The full-recovery
measurement includes sense-node recharge; the earlier control/bitline-only
2.55 ns observation is not used as the final recovery budget.

Eight back-to-back pilot accesses pass at 2.85 ns with a 1.6 ns read deadline.
That deadline is the measured read time with a single 10% reserve and upward
50 ps rounding. The numerical crossing bound remains below the checked timing
margins. A separate 1.5 ns repeat-period control fails capture/recovery checks.
These pilot results do not establish the clocks of the requested larger sizes.

## Solver and supply handling

The input is Calibre R+C+CC extraction using the unchanged FreePDK45 cut/contact
resistances. Nominal PVT cases use the named model corner, supply and temperature;
wire extraction remains at its nominal RC corner. No mismatch or yield claim is
made. Spectre HPA reduction is recorded explicitly and keeps all transistors.
The pilot compares conservative standard accuracy against native adaptive output
with faster numerical settings. Each accepted adaptive run also checks the
accepted-step count, endpoints, maximum step and crossing-resolution bound.

Every macro supply pin has a physical GDS label. Calibre maps the same-named
supply terminals to native VDD/VSS ports with their extracted lead branches.
Those branches are retained. The harness does not bypass pin leads by shorting
nearby internal RC nodes; it records the physical labels and native port
resistors. Source, layout, extraction, model, deck, waveform and solver identities
must accompany promoted results.

Failed, interrupted and invalid attempts remain in the output tree. Early
Spectre conversion attempts merged case-variant probe aliases and are explicitly
marked invalid; they are not physical failure evidence. Slow incomplete Xyce runs
are recorded as stopped and do not count as passing simulations.

## Software checks

Twenty focused post-layout API, fresh-layout, reference-selection and replay-graph
tests passed with no skips. An additional 512×512 API-boundary test passed: the
exact profile can exceed the legacy 256-column envelope without extending legacy
lookup support. These are software-contract fixtures, not simulated 512×512 data.
The checks include frozen diagnostic-clock rejection, explicit
paired-table injection, source-hardware equivalence, and a newly generated bank's
device inventory, conductor connectivity, decoder alignment and reduced area.
The earlier eighteen layout/reference/replay checks also passed.
The broader historical 61-test timing/sizing invocation reports 140 failures and
one error, including obsolete V2.2.3 table versions and legacy 6T expectations.
A representative replica K/N failure is reproduced with the unmodified HEAD
driver implementation. That invocation is not reported as passing.
