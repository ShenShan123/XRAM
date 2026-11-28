# Compact 10T transistor post-simulation

This study follows the [four-size physical and passive campaign](COMPACT_10T_SQUARE_V2_2_8.md).
It uses the extracted 10T MOS, resistors and coupling capacitors, with the
separate 287.5 nm PD candidate and frozen released clock/sizing tables.
The passive study's imposed currents are not used as transistor loads.

<!-- STATUS -->
## Campaign status — extended reruns active

Snapshot: 2026-11-01 18:27 UTC. Of 34 required primary cases, 29 have
completed and been checked; five remain incomplete. Completed includes
intentional short-pulse failure controls and strict rail failures, so this
is not a count of passing cases.

The original large runs stopped at their six-hour limits. On November 2,
fresh 128×128 and 256×256 array-port and clocked reruns were launched with
**72 hours per simulator invocation**, preserving all previous artifacts.
Unfinished entries are not verified, and no release or complete-macro
timing qualification is claimed.

| Array-port TT case | Clock | Functional contract | Strict rail screen |
| --- | ---: | --- | --- |
| 32×32 | 10 ns | PASS | FAILED |
| 64×64 | 12 ns | PASS | FAILED |
| 128×128 | 22 ns | Rerun active | Rerun active |
| 256×256 | 30 ns | Rerun active | Rerun active |

The 32×32 unreduced reference confirms the transient rail-limit violation
seen with HPA/CX. Stored polarity, readback and post-access settling pass;
the strict failure remains recorded separately. The 64×64 array-port
screen has the same distinction.

| Clocked mixed case | Functional result | Checks |
| --- | --- | ---: |
| `mixed_8x4_tt` | PASS | 1462 |
| `mixed_8x4_pattern_tt` | PASS | 1452 |
| `mixed_8x4_ss` | PASS | 1462 |
| `mixed_8x4_sf` | PASS | 1462 |
| `mixed_8x4_fs` | PASS | 1462 |
| `mixed_8x4_ff_write_inhibit` | PASS | 1452 |
| `mixed_8x4_mux_ff_col0` | PASS | 1446 |
| `mixed_8x4_mux_ss_dynamic` | PASS | 369 |
| `mixed_32x32_pattern_tt` | PASS | 22856 |
| `mixed_64x64_pattern_tt` | Timed out | — |
| `mixed_128x128_pattern_tt` | Timed out; new rerun active | — |
| `mixed_256x256_pattern_tt` | Timed out; new rerun active | — |
| `mixed_32x32_adaptive_optimized` | PASS | 22856 |
| `mixed_64x64_adaptive_optimized` | PASS | 20584 |

The tightest completed small-array control ordering margin is 53.8 ps
(fast-cold FF wordline-off before sense-enable). At 32×32 TT, the mixed
bench passes 22,856 checks; its read-output margin is 3.806 ns and its
wordline-off-before-sense margin is 119.3 ps. These are mixed-bench
results with schematic peripherals, not fully extracted macro margins.

The optimized 32×32 comparison completed in 27 minutes and differs from
the primary timing margins by at most 1.25 ps. The optimized 64×64 case
completed in 79 minutes with a 124.75 ps wordline-off-to-sense margin and
4.646 ns read-output margin. Its conservative two-crossing sampling bound
is 10.50 ps. These comparisons use the separate numerical settings below;
they do not convert the original timed-out cases into completed runs.

The 72-hour array reruns use byte-identical source decks: CX with eight
threads at 128×128, and HPA with 32 threads at 256×256. The clocked reruns
use the optimized `++APS`/HPA settings with 16 threads each, native adaptive
output, effective `reltol=1e-4` and a 100 ps maximum step. Electrical
circuits, sizing, clocks, stimuli and acceptance limits are preserved.
Complete waveform checks run automatically after successful simulation;
the clocked cases also require their own sampling-resolution assessment.
The launch manifest is
`outputs/layout/compact_10t/postsim/rerun_72h_20261102.json`; each new case
has `run_started.json`, and receives `execution.json` on termination.
The separate tracked [rerun protocol](../../../tests/spice/v228_compact_10t_postsim_rerun_cases.json)
preserves the original protocol and its evidence hash.
The local status command is `python -m dev.compact_10t.postsim_status`.
<!-- /STATUS -->

## Supply disturbance and timing controls

These are transistor-loaded extracted-RC transient results. VDD droop and
VSS rise are separate maxima and must not be added as if simultaneous.
They include switching and coupling effects; they are not static IR-drop
measurements or package-bump simulations.

| TT array | Engine | Peak VDD droop | Peak VSS rise | Inactive WL peak |
| --- | --- | ---: | ---: | ---: |
| 32×32 | UPA, unreduced | 89.33 mV | 97.14 mV | 33.79 mV |
| 32×32 | HPA | 86.43 mV | 94.46 mV | 31.93 mV |
| 64×64 | HPA | 148.57 mV | 156.30 mV | 60.67 mV |

The worst 32×32 HPA low storage node reaches 0.2152 V during the uniform-word
read after the masked write. All stored polarities remain correct, and
readback and post-access settling pass. The minimum polarity margins from
the 0.5 V screen are 0.2848 V at 32×32 and 0.1968 V at 64×64. The strict
0.2 V low-node bound still fails in both sizes. The observed inactive-WL
bumps remain below their 0.2 V limit. No sizing or clock changes were made
to hide these violations.

At 8×4 TT, a 60 ps wordline pulse fails the functional contract; 120 ps
passes that contract but fails end-of-access rail settling; 240 ps passes
both. At SS, 120 ps fails strict settling while 240 and 480 ps pass both
contracts. Repeating TT 60/120 ps and SS 120 ps with a 5 ps maximum step
preserves these classifications. This brackets the tested strict settling
threshold between 120 and 240 ps, without establishing an exact minimum.

The [machine-readable snapshot](../../data/COMPACT_10T_POSTSIM_V2_2_8.json)
records each completed result, required incomplete case, source/deck/waveform
hashes and numerical comparison. `complete=false` and
`release_qualified=false` are intentional. Failure counts count sampled
violations, not failed bits or statistically independent failures.

## Verification scope

Two benches answer different questions:

- **Array-port bench:** the complete extracted array, finite external WL,
  write and precharge drivers, and every cell's Q/QB waveform. First,
  middle and last rows receive both complementary word patterns, reads,
  a column half-select diagnostic, a WL-low inhibited write, and hold with
  changing inputs. Address changes occur at the external row-drive boundary.
- **Mixed clocked bench:** the extracted data array replaces only the native
  data-core subcircuit in the existing SRAM testbench. Decoder, replica,
  TIME_CONTROL, write/precharge/sense circuits and output latch retain their
  schematic devices and reference/illustrative wiring. The existing phased
  waveform checker observes clock, CS/WE, WL, replica, PRE, isolation,
  enables, sense states, OUT, stored data and recovery. A separate pattern
  adds changing addresses and an idle cycle. Small additional cases exercise
  an active write request during disabled chip select, mux-input-0
  write/read, and dynamic mux-input selection. The large mixed cases are
  unmuxed; mux peripherals remain schematic.

The physical implementation remains an array. Thus the mixed bench is not
fully extracted macro timing. It cannot qualify physical peripheral routes,
package RLC, clock input setup/hold minima, mismatch, yield or EM. The row
coverage is representative, not an exhaustive address march. The external
column-mask stimulus tests half-select retention; it adds no mask interface
to the production SRAM controller.

## Timing and acceptance

The frozen 10T lookup gives periods of 10, 12, 22 and 30 ns at 32×32,
64×64, 128×128 and 256×256. These are design budgets, not prior qualification
of this extracted layout. In the array bench, WL rises at 0.1 of the high
half-cycle and begins falling at 0.8. Write drivers release at 0.9; precharge
starts in the recovery half-cycle. The array-bench relay control is active
high; the native controller's `PRE` is active low. These are distinct
interfaces. Edges are 50 ps. WL source resistance is
100 Ω; external bitline switches use 200 Ω on and 1 TΩ off resistance.

Every saved storage node must remain within its expected 0.2/0.8 VDD logic
bounds. Only actively written cells are exempt during their transition;
unselected rows and masked columns remain checked. Written cells must reach
the logic bounds within the WL access window and retain the new state after
it. Reads report the early 50 mV crossing and must deliver at least 0.28 VDD
differential before the sample deadline, matching the existing sense-margin
screen. Precharge must restore both bitlines to at least 0.95 VDD with less
than 0.01 VDD imbalance before reading. Inactive sampled WL endpoints must
remain below 0.2 VDD.

The strict rail screen is preserved independently of a secondary functional
contract derived from the existing phased checker: continuous positive
polarity margin from 0.5 VDD, write flip before physical WL release, and
settled rail error no greater than 0.1 VDD after the compiler's 0.68-period
access deadline. Shared read, precharge and inactive-WL checks also remain
required. The secondary result does not erase strict failures. A fixed
0.5 VDD polarity bound is not the measured trip voltage or SNM of a 10T
Schmitt-trigger cell, so even its transient violation needs to be distinguished
from wrong readback or persistent data loss.

The array checker records every cell at every saved adaptive timestep,
rejects missing/nonfinite signals and incomplete traces, and enforces the
20 ps maximum sample gap. Timing measurements therefore retain a sampling
limit of up to 20 ps. The mixed checker uses native 5 ps strobe output and
its existing interpolated ordering and data checks. Storage polarity during
read and post-access rail settling follow that checker's distinct thresholds;
they are not silently equated with the array bench's stricter rail bounds.

Short-WL controls preserve the clock, device sizing, data setup and recovery
schedule. Their widths bracket the pilot's specified end-of-access settling
criterion. A failure to reach 0.8/0.2 before WL falls is a timing failure;
it must not automatically be described as a permanently lost stored bit.
These samples do not establish minimum functional pulse width, input
setup/hold minima, or larger-array limits.

## Solver and provenance

Spectre 24.1 is used because the earlier Xyce full-coupling attempts did not
complete the wide-array bench. A small compatibility pilot passes the prior
functional checker and reproduces its read delay closely. The new bench
uses only real extracted terminals for initial conditions, released for
transient without UIC.

UPA runs disable RC reduction; HPA runs use Spectre's high-precision RC
reduction; CX runs use Spectre X's most accurate CX preset and CX parasitic
optimization. `rabsshort=0` explicitly prevents the APS default 1 mΩ
shorting threshold. All MOS remain present. Reduced engines are compared
with UPA on small and 32×32 arrays; reduced results are numerical screening
evidence, not an assertion that every original internal RC node was solved
unchanged. Logs record actual reduction, effective tolerances and warnings.

The source uses `reltol=1e-5`, `vabstol=1e-6`, `iabstol=1e-12` and the
conservative transient preset; actual effective settings are taken from
each simulator log. Nominal runs have no mismatch sampling or seed. Each
PVT run selects its named model file, voltage and temperature while keeping
sizing and clock fixed. Extracted wire values remain the nominal extraction;
no separate RC process/temperature corner is implied.

Additional solver comparisons are kept separate from the required matrix.
FineSim exact-model runs reproduce the completed 32×32 functional result
and mixed-bench timing closely, but its array supply peaks differ materially
from Spectre even after matching sample times; they are not substituted for
the supply-noise evidence above. An experimental Spectre configuration uses
`++aps`, HPA, effective `reltol=1e-4`, and every native accepted timestep
with a 100 ps maximum step. The completed fast-cold 8×4 comparison passes
the same electrical checks, differs in timing margins by at most 2.02 ps,
and has a conservative two-crossing sampling bound of 4.97 ps against a
54.18 ps minimum margin. Larger comparisons require their own completion
and validation; a small-array match does not qualify them automatically.
The native-step checker rejects missing accepted points and does not
resample waveforms. The fixed-grid primary results above retain their
original settings and checker receipts.

Binary waveforms, solver logs, decks and mappings remain under ignored
`outputs/layout/compact_10t/postsim/`. Local runners are
`dev/compact_10t/postsim.py`, `postsim_check.py`, `postsim_mixed.py`,
`postsim_corners.py`, and `postsim_pulses.py`. The tracked protocol is
[`v228_compact_10t_postsim_cases.json`](../../../tests/spice/v228_compact_10t_postsim_cases.json).
The Python runners remain local by repository convention.
