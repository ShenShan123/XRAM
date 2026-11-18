# Compact 10T: requested square arrays

This campaign extends the existing compact 10T implementation to fresh
32×32, 64×64, 128×128 and 256×256 physical checks and extracted-wire
screening. The cell remains 2010×940 nm (1.8894 µm²), with two full-row
column halves, central wordline access and two-edge VDD feeds. Device
sizes, released timing tables and simulation RC profiles are unchanged.
The separate 287.5 nm PD physical candidate remains unqualified.

The [case protocol](../../../tests/spice/v228_compact_10t_square_cases.json)
defines the diagnostics. The new evidence record preserves the earlier
[multi-size study](COMPACT_10T_MULTISIZE_V2_2_8.md) as a separate snapshot.

<!-- RESULTS -->
## Completed checks

[Hashed evidence](../../data/COMPACT_10T_SQUARE_V2_2_8.json) binds each GDS, source, extraction and diagnostic result.

| Array | Bounds (µm) | MOS / gates | DRC | LVS | Extraction |
| --- | --- | ---: | ---: | --- | --- |
| 32×32 | 67.300 × 31.000 | 10,240 | 0 | CORRECT | R+C+CC |
| 64×64 | 131.620 × 61.080 | 40,960 | 0 | CORRECT | R+C+CC |
| 128×128 | 260.260 × 121.240 | 163,840 | 0 | CORRECT | R+C+CC |
| 256×256 | 517.540 × 241.560 | 655,360 | 0 | CORRECT | R+C+CC |

| Array | DC VDD drop (mV) | DC VSS rise (mV) |
| --- | ---: | ---: |
| 32×32 | 8.443 | 16.535 |
| 64×64 | 25.663 | 52.890 |
| 128×128 | 89.133 | 195.967 |
| 256×256 | 332.424 | 752.669 |

DC values use 10 µA per selected-row cell and 1 nA elsewhere, sweeping first/middle/last rows.

| Array | Passive VDD − / + (mV) | Passive VSS − / + (mV) | Inactive WL ± (mV) |
| --- | ---: | ---: | ---: |
| 32×32 | -10.496 / 2.504 | -5.289 / 20.357 | 1.330 |
| 64×64 | -31.954 / 7.783 | -16.051 / 66.688 | 2.696 |
| 128×128 | -55.006 / 11.995 | -13.593 / 196.236 | 7.618 |
| 256×256 | -31.406 / 13.574 | -33.427 / 686.237 | 16.923 |

Passive values use the prescribed pulse and boundary conditions below; MOS and package effects are absent.

The largest remaining rail deviation at 20 ns is 0.627584 mV.

Halving the wordline timestep changes its peak by at most 0.667%. All 30 local regressions pass with no skips. `git diff --check` passes.

Local figure for Conditional wire-screen comparison is stored at `outputs/layout/compact_10t/requested_sizes/comparison.png`.
<!-- /RESULTS -->

## Power-delivery finding

The current single-port grid scales poorly under the imposed active-row
load. At 256×256, 2.62528 mA per rail produces a worst VDD drop of
332.42 mV and VSS rise of 752.67 mV. These occur at different cells,
(128,255) and (128,0), respectively; their sum is not a measured local
supply loss. Even the hypothetical 1 nA-per-cell hold load gives
8.246 mV VDD loss and 2.515 mV VSS rise at this size.

These large losses make power delivery a priority before qualifying the
large array. More distributed supply access and stronger ground straps
should be evaluated against measured integrated-array currents, keeping
cell sizing frozen. The imposed-current linear solution does not model
current collapse or transistor behavior as rails move, and cannot prove
functional failure or success. DRC/LVS/PEX cleanliness alone does not
establish an acceptable operating envelope.

The passive VDD pulse droop is not monotonic with array size: the short
pulse, distributed wire capacitance and ideal driven BL coupling change
the response. A smaller short-pulse droop at 256×256 does not establish
better sustained-load delivery. Its VDD deviation is still 0.628 mV at
20 ns; this is the observed window endpoint, not a proven settling bound.

## Physical and electrical scope

Every requested size is built from the native full-cell source. Physical
checks compare exact gate counts, GDS/source hashes, Calibre DRC and LVS,
and distributed R+C+CC extraction. Extraction logs retain the obsolete
`PEX RESISTANCE LUMPED` rule warnings; the parsed networks retain
distributed resistors and coupling capacitors. Array peripherals and TIME_CONTROL are
outside this physical implementation. The 256×256 GDS preview (`outputs/layout/compact_10t/requested_sizes/256x256/layout.png`)
was visually inspected: two regularly tiled halves occupy the array, with
a narrow central routing channel and edge straps. This view does not
establish a minimum-area optimum.

DC IR-drop uses the extracted resistor mesh with parallel paths intact:
1 nA per cell in hold, or 10 µA per selected-row cell plus 1 nA elsewhere.
First, middle and last selected rows are checked. VDD loads connect to MPL
sources and VSS loads to MNL2 sources. These imposed currents are sensitivity
conditions, not measured leakage or switching current. Rail maxima can
occur at different cells and must not be summed as a local supply loss.

The transient diagnostic solves one distributed victim net at a time:
VDD, VSS, or the middle inactive wordline. Every extracted resistor of the
victim and every incident extracted capacitor is retained. All BL nodes
(not BLB) are ideal prescribed aggressors rising 0→1 V in 50 ps, holding
500 ps, then falling in 50 ps. Other non-victim nodes remain at zero
perturbation. Rail cases additionally impose a synchronous 10 µA pulse per
middle-row cell. Rail ports are ideal sources; the inactive wordline has a
100 Ω pull-down at its port. Results are extrema over all victim nodes,
relative to their nominal rail/signal voltage.

This is a **conditional passive RC response**, not a whole-array transistor
transient or an upper bound. MOS intrinsic capacitances, nonlinear cell
currents, mutually responding aggressors and package RLC are absent. Its
bumps cannot be compared directly with the earlier transistor-level bump
values as if the benches were equivalent. It isolates wiring sensitivity;
it does not establish read/write/hold/sense/recovery correctness.

Backward Euler uses 2 ps steps through 1.2 ns and 20 ps steps thereafter
to 20 ns, with a 1 ps edge-window repeat for each wordline. The original
1.2 ns window left 27.41 mV on the 128×128 supply, so those short traces
were preserved and the runs extended to inspect settling. An independent
one-pole analytical ramp test and a zero-coupling control validate the diagnostic. KCL residuals and final residual voltage are
recorded. Rail timestep refinement has not been performed.

The original 128×128 DC solve was rejected by its strict residual check.
Float64 refinement and a componentwise roundoff allowance also failed
later cases; neither attempt is accepted as evidence. The final solver
assembles the sparse matrix in extended precision and evaluates residuals
and accumulates corrections in that precision, using a float64 SuperLU
factorization for the correction solves. Voltage refinement must converge
to within 1 nV as well as pass KCL. An intermediate run was stopped when
the new common-voltage analytical test exposed premature convergence.
The corrected solver passes that test. It retains the original current
tolerance: max of 1 pA and one part per million of the largest nodal load.
Residuals, precision and backward errors are recorded. An analytical
stiff-network test and an intentionally incorrect-solver test check
accuracy and rejection behavior. Earlier 32×32/64×64 results passed the
original check; their solver identity is preserved separately. Failed
numerical attempts remain in the local logs. The accepted 128×128 solve
has a maximum KCL residual of 0.0384 pA. The 256×256 launcher hands off
to the corrected solver only after its completed extraction receipt; the
handoff is recorded separately from physical verification.

## Reproduction and limits

Local tools run in the `openyield` Conda environment from the repository
root: `python -m dev.compact_10t.requested_sizes`, followed by
`python -m dev.compact_10t.passive_screen --size N` for each requested size,
and `python -m dev.compact_10t.collect_square`. Output directories must be
new. The local runner uses this machine's PDK path; the public layout CLI
accepts `--pdk-dir` as described in the [layout tutorial](../../../sram_compiler/layout/README.md).
Python diagnostic runners and generated artifacts remain ignored under
`dev/`, `tests/` and `outputs/`; the protocol and evidence ship in the repo.

The initial 32×32 attempt could not acquire a Calibre DRC license. It is
preserved under `requested_sizes_license_failed/`; the fresh campaign
uses the existing local license-server settings. A license failure is not
a DRC violation or a passing physical check. The initial serial launcher
completed 32×32 and 64×64; after the two larger cases were dispatched
independently, its overwrite guard refused their existing source. That
launcher exit does not invalidate completed per-case receipts. Separate
128×128 and 256×256 logs record their physical and rail runs.

Large-array transistor waveforms, integrated decoder/replica/controller and
sense behavior, PVT, mismatch, yield, electromigration and package bump RLC
remain unvalidated. No release qualification is implied by this campaign.
