# Compact 10T array: size sweep and parasitics

The subsequent [requested square-array campaign](COMPACT_10T_SQUARE_V2_2_8.md)
adds fresh 32×32, 64×64, 128×128 and 256×256 checks. The results and
limitations below remain the historical snapshot of this earlier campaign.

This continuation keeps the **2010 × 940 nm (1.8894 µm²) cell**, its native
10-transistor topology, and the separate 287.5 nm PD candidate. It changes
array wiring: each half now has separate 140 nm-wide M4 VDD/VSS trunks,
VDD connects to every column at both strap edges, and external wordlines
enter the central channel. The two full-row halves follow the 6T floorplan.
Released device sizes, timing tables and simulation RC profiles are unchanged.
The channel remains 2.010 µm wide; the added outer VDD trunk extends the
array bounding box by 0.500 µm. This is a supply/access improvement, not a
claim of further bitcell area reduction.

The earlier [physical snapshot](COMPACT_10T_V2_2_8.md) and its evidence are
preserved. The new tracked [case protocol](../../../tests/spice/v228_compact_10t_multisize_cases.json)
separates physical verification, conditional DC loading and transistor-level
waveform checks. The [evidence record](../../data/COMPACT_10T_MULTISIZE_V2_2_8.json)
binds generated artifacts and results by SHA-256.

## Physical size sweep

| Rows × columns | Bounds (µm) | MOS / physical gates | DRC | LVS | R+C+CC |
| --- | --- | ---: | ---: | --- | --- |
| 8×4 | 11.020 × 8.440 | 320 | 0 | CORRECT | extracted |
| 16×8 | 19.060 × 15.960 | 1,280 | 0 | CORRECT | extracted |
| 8×32 | 67.300 × 8.440 | 2,560 | 0 | CORRECT | extracted |
| 64×64 | 131.620 × 61.080 | 40,960 | 0 | CORRECT | extracted |
| 128×128 | 260.260 × 121.240 | 163,840 | 0 | CORRECT | not run |
| 512×256 | 517.540 × 482.200 | 1,310,720 | 0 | CORRECT | not run |

All six cases preserve exactly ten physical gates per source cell. The
512×256 result contains 1,310,720 MOS. The larger two cases deliberately
stop after DRC/LVS; their receipts do not claim extraction. The current
128×128 array remains two tightly tiled 128×64 data frames, each with
width/height ratio 1.069. Its full bounding box includes both power trunks.

Local figure for 128×128 layout is stored at `outputs/layout/compact_10t/multisize_v2/128x128/layout.png`.

Calibre extraction reports zero xRC errors. Its two rule warnings concern
the existing obsolete `PEX RESISTANCE LUMPED` directive; these are preserved
in the logs. The extracted files retain distributed resistors and coupling
capacitors, as verified by the parsed inventories and the transistor benches.

## Supply and coupling findings

Under the same 8×4 full-RCC transistor stimulus, the supply change reduces
sampled VDD droop by **70%**, while the VSS excursion is almost unchanged.
The lower-impedance feed supplies a larger instantaneous current pulse;
lower droop does not mean a lower peak current.

| 8×4 measurement | Previous supply | Two-edge supply |
| --- | ---: | ---: |
| Maximum sampled VDD droop | 31.063 mV | 9.319 mV |
| Maximum sampled VDD overshoot | 27.396 mV | 10.744 mV |
| Maximum sampled ground rise | 14.889 mV | 14.904 mV |
| Peak current drawn from array VDD | 197.33 µA | 233.82 µA |
| Array VDD energy, 0–13 ns | 68.670 fJ | 66.453 fJ |

The revised 8×4 comparison isolates wire effects while retaining the same
extracted device geometry:

| Wire treatment | Inactive-WL bump | Array VDD energy | Worst 50 mV read crossing from WL input start |
| --- | ---: | ---: | ---: |
| Ideal wires | 3.756 mV | 46.894 fJ | 25.46 ps |
| R + ground C, coupling omitted | 7.516 mV | 49.173 fJ | 25.81 ps |
| Full R+C+CC | 9.272 mV | 66.453 fJ | 27.69 ps |

Including coupling increases the measured array-supply energy by 35% over
the no-coupling control, and increases the inactive-WL bump by 23%.
The full-RCC signal screen sees a maximum 17.30 mV overshoot and 22.52 mV
undershoot on the observed bitlines/wordlines. These are waveform excursions,
not added DC rail losses. Both writes, both reads, continuous retention and
bitline recovery pass in this case.

Local figure for 8×4 extracted waveforms is stored at `outputs/layout/compact_10t/electrical_v2/8x4_waveforms.png`.

The conditional DC rail loads show the scaling concern directly:

| Array | Worst VDD drop | Worst VSS rise |
| --- | ---: | ---: |
| 8×4 | 1.826 mV | 2.518 mV |
| 16×8 | 2.359 mV | 3.610 mV |
| 8×32 | 7.331 mV | 13.932 mV |
| 64×64 | 25.663 mV | 52.890 mV |

These values impose 10 µA on each active-row cell and 1 nA on every other
cell, screening first/middle/last rows. VDD and VSS maxima can occur at
different cells and must not be summed as a measured local supply loss.
At 64×64, the largest VDD drop occurs at cell (32,63), and the largest VSS
rise at (32,0), both with row 32 active. Ground delivery deserves the next
power-grid iteration if measured integrated-bank currents approach this
load. Additional/wider supply feeds must be evaluated with actual activity;
this screen establishes neither an EM limit nor a release operating current.

The **16×8 full-RCC** transistor screen also passes both writes/reads,
continuous retention and recovery. Sampled VDD droop is 11.836 mV, VDD
overshoot 33.247 mV, ground rise 37.987 mV, and inactive-WL bump 14.430 mV.
The worst 50 mV read crossing is 32.37 ps after the external WL input starts
rising. Array VDD energy is 186.54 fJ over 13 ns; peak drawn current is
431.69 µA, with a 1.930 mA peak returned-current pulse. The ideal supply can
absorb this charge; an integrated/package supply needs separate validation.

Local figure for 16×8 extracted waveform envelopes is stored at `outputs/layout/compact_10t/electrical_v2/16x8_waveforms.png`.

The **8×32 R-plus-ground-C control** passes the same functional checks,
with 32.778 mV sampled VDD droop, 60.778 mV VDD overshoot, 59.268 mV ground
rise and a 42.242 mV inactive-WL bump. Peak drawn VDD current is 1.494 mA;
array-supply energy is 407.31 fJ. This control omits coupling, so these
numbers are neither a full-RCC prediction nor upper bounds on the real
layout's excursions. They reinforce the need to validate power delivery
with integrated drivers before calling this a qualified SRAM macro.

## What the electrical screen means

The waveform bench uses the complete extracted MOS network, at TT, 1 V and
25 °C, without mismatch or equivalent-cell reduction. Extracted transistor
W/L and junction geometry are identical in the ideal-wire, R+C without
coupling, and full R+C+CC comparisons. The ideal-wire control collapses wire
nodes only; it does not remove the MOS model's intrinsic capacitances.
The no-coupling control omits inter-node capacitors and retains ground
capacitors and all resistors. It is a sensitivity experiment.

External wordline drivers have 100 Ω source resistance. Bitline write and
precharge switches have 200 Ω on resistance and 1 TΩ off resistance. Control
edges are 50 ps. The 13 ns sequence writes an alternating column pattern,
reads it, writes its complement, reads that, and recovers the bitlines.
The last row is selected; all other rows must retain their initial states.
All cell Q/QB values are checked continuously during hold/read, including
unselected cells during writes. Logic limits are 0.2/0.8 V. Read acceptance
requires signed far-end bitline differential ≥50 mV, and recovery requires
both bitlines ≥0.95 V. DC initial conditions are released for transient;
UIC and forced storage-node sources are not used.

Reported rail extrema sample MPL-source VDD and MNL2-source VSS in every
cell after 0.4 ns. These are sampled terminals, not a claim that every
extracted rail node was observed. Inactive wordline bumps sample both
outer columns in every unselected row. Array power is measured at the VDD
port: energy covers 0–13 ns, while current peaks exclude startup before
0.4 ns. External bitline-driver and precharge energy is excluded. Negative
VDD current means charge returned to the ideal supply. No package/bump
inductance is included, so these are on-chip RC/coupling effects, not
package resonance or an L·di/dt qualification.

The separate DC screen solves the actual extracted resistor mesh with
parallel paths intact. Its loads are explicitly hypothetical: 1 nA per
cell in hold, or 10 µA per cell in the selected row and 1 nA elsewhere.
First, middle and last selected rows are screened. The load terminal is
MPL source on VDD and MNL2 source on VSS. Results scale linearly with these
imposed currents; they are not predictions of device leakage or activity.

## Numerical controls and incomplete attempts

The 8×4 full-RCC result was repeated with AMD ordering, with exact elimination
of resistor-only internal nodes (all capacitor/port/MOS terminals retained),
and with a relaxed adaptive-step diagnostic. The relaxed diagnostic used
100 ps maximum step and relative tolerance 0.001; the primary runs used
10 ps and 0.0001. The 8×4 relaxed run passed the same functional checks,
but its peak metrics differ from the primary run and are not substituted
for the reported reference values.

The wide 8×32 full-RCC attempts were stopped incomplete after sustained
solver runtime; alternative ordering/reduction/solver attempts did not
establish a completed result. They are explicitly excluded from waveform
validation. Its ideal-wire and R-plus-ground-C controls cannot establish
full coupled behavior. Large-array electrical signoff remains open despite
successful physical verification and the conditional DC rail screens.

Twenty-five local regressions pass with no skips: 10T geometry/source/rail
access, 6T compatibility, DSPF parsing, stage-limited receipt semantics and
simultaneous-current mesh loading. Unrelated historical artifact-dependent
suites were not rerun. `git diff --check` passes.

## Reproduction and limits

Use the `openyield` Conda environment and native source recipe in the
[initial record](COMPACT_10T_V2_2_8.md#reproduce), choosing the desired rows
and columns. All output directories must be new:

```bash
python main_sram.py layout array-10t --deck outputs/10t_candidate.sp \
  --instance Xcore --output-dir outputs/layout/10t_candidate
python main_sram.py layout verify-full --layout-dir outputs/layout/10t_candidate \
  --pdk-dir "$PDK_DIR" --output-dir outputs/layout/10t_candidate_verify \
  --extraction-workers 4
```

For a deliberately DRC/LVS-only run, append `--lvs-only`. Its receipt says
`status=lvs_passed` and `extraction=not run`; it never implies PEX success.
It cannot be combined with `--drc-only`.

Local `dev/compact_10t/multisize.py`, `electrical.py`, `rail_loads.py` and
`plots.py` implement the tracked protocol. Generated decks, logs, waveforms,
GDS, PNGs and Calibre receipts stay under ignored `outputs/layout/compact_10t/`.
Per repository convention those Python diagnostic runners are local and do
not ship in a fresh clone. The protocol and hashed evidence do ship.

The implementation remains an **array**, with decoder, replica column,
TIME_CONTROL, column mux, write/precharge/sense circuitry and controller
outside its physical scope. Thus `clk`, `clk_buf`, `cs`, `we`, `wl_en`,
`rbl`, `rbl_delay`, `s_en`, `w_en`, `PRE` and `sa_iso` are not present in this
bench. The external WL/write/precharge sequence was inspected instead;
no integrated sense or controller timing correctness is claimed. PVT,
Monte Carlo yield, electromigration, package parasitics and release
qualification remain open. A physical pass at a large size cannot be used
as evidence of its electrical correctness.
