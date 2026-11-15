# V2.3.0 integration: 10T overlapped recovery

Status: diagnostic implementation in progress; not released or qualified.

## Branch review

The initial `feat/overlapped-recovery` worktree was based on `ccd45b4`, with
uncommitted controller, sizing, routing, supply-grid and evidence changes.
Snapshot `89640ed` preserves that work. Snapshot `92a247d` preserves the
existing 10T work from main. Integration is isolated in `feat/v230-integration`
while the original worktrees' simulation campaigns continue.

The inherited 6T record reports passing overlap matrices through 256×256.
Its production lookup does not yet enable overlap by default. The inherited
512-row simulation campaigns are still running; physical receipts alone do
not qualify their clocks. The earlier 10T complete-macro work uses completion
control with recovery before capture, not the new overlap strategy.

## 10T control and layout strategy

The Schmitt-trigger 10T data cell retains the shared differential bitlines
and wordline interface. Reuse the completion controller's `access_phase`
capture and `access_admit` recovery interlock. Decode the next request while
previous bitlines recover; admit it only after replica restoration, PRE
settling and isolation release. Complete writes after physical wordline
release; begin read recovery only after sense release. Hold completion events
in latches so short sense pulses cannot be lost while wordline release waits.

The first physical candidate retains PD/PG/FD/PU widths of
287.5/135/135/90 nm and L=50 nm. It explicitly uses the existing physical 6T
replica. That replica must be checked against the slowest 10T data bitline;
its restoration is not assumed conservative. The initial 12/4/8-stage
read/write/restore settings are diagnostic starting values, not 10T timing
evidence. Driver sizes remain fixed during PVT comparisons.

The new controller is fitted against the actual 10T bank dimensions. Unknown
10T controller identities cannot borrow 6T floorplan recipes. Old 10T
geometry is not a preservation constraint: routing, replica placement and
supply distribution may change to satisfy the new controller. Historical
receipts remain bound to their historical layouts.

## Timing promotion contract

Clock approximately equals sustained access occupancy, not merely the first
CLK-to-output crossing. Measure read and write occupancy, recovery admission
lag and data-valid delay separately. Use read streams to reject clocks that
accumulate recovery stalls. Include first reads, alternating operations,
address changes, mux changes, masked writes and idle requests.

Use FineSim `spicexd` for the new extracted evaluation. Require clean DRC,
LVS CORRECT, unchanged-deck R+C+CC extraction, all physical supply pins fed,
and source/layout/model/solver/RC identities in each result. Check controller
inputs and outputs, far wordlines, PRE, write enables, isolation, sense nodes,
data stability and retention. Preserve failed traces. A schematic pass cannot
qualify an extracted clock; a passing measure cannot replace waveform checks.

Characterize 32×32, 64×64, 128×128, 256×256 and 512×256 within the supported
envelope. Keep fixed diagnostic clocks until corresponding 10T evidence
supports production budgets; never copy 6T clock budgets into 10T entries.
Clock margin and rounding must be applied once to measured sustained bounds.
Larger unsupported geometries need separately declared coverage.

## Current work and remaining gates

- Integrated the existing 10T physical implementation and overlap controller.
- Preserved replica identity and the fixed-clock guard on unqualified 10T.
- Generated a 32×32 diagnostic deck at 20 ns and started a FineSim schematic
  run plus a new complete-macro layout build under ignored `outputs/v230/`.
- Pending: schematic waveform scoring, new macro DRC/LVS/PEX, FineSim extracted
  waveform validation, sustained-clock characterization and PVT confirmation.
- Pending: production timing/sizing table promotion, release/version updates,
  final diff and regressions, integration into `feat/overlapped-recovery`,
  and merge into main. No V2.3.0 release or merge is claimed yet.

Local helpers: `dev/v230/prepare.py`, `dev/v230/schematic.py`.

## Integration checkpoint

The focused integration suite passed 18 tests with no skips, and the additional
post-layout overlap-evidence contract test passed. Python compilation and
`git diff --check` passed. The broader sizing/timing/reference suite was still
running at this checkpoint; no overall pass is claimed.

The post-layout reference loader now distinguishes overlap from legacy
completion control. In addition to the existing nominal-PVT and back-to-back
proof, overlap records require `sustained_reads_passed` and
`recovery_before_admission_passed`. These are required producer evidence, not
flags that a timing estimate may set without waveform results.

The first schematic FineSim attempt used HSPICE `delmax`, which FineSim
ignored. It was stopped, marked invalid and retained as
`outputs/v230/source32/finesim_ignored_delmax/`. Its replacement uses
`finesim_delmax=20 ps`; the native simulator log confirms the setting. A
16×4 diagnostic also runs with the corrected setting. Neither incomplete
trace is qualification evidence.

`dev/v230/continue_pilot.py` waits for a complete 32×32 trace, scores it, then
waits for the new layout. Only after both succeed does it invoke
`dev/v230/postlayout.py` for DRC/LVS/PEX and FineSim extracted evaluation.
It records its stage in `outputs/v230/pilot_status.json` and stops on failure.
The continuation does not publish timing tables or merge branches.

The tracked protocol is
[`v230_10t_overlapped_recovery_cases.json`](../../../tests/spice/v230_10t_overlapped_recovery_cases.json).

## Completed 32×32 pilot and characterization follow-up

The new 32×32 complete macro passes DRC with zero violations, LVS CORRECT,
and R+C+CC extraction. FineSim `spicexd` at TT, 1.0 V, 25 °C and the fixed
20 ns diagnostic clock passes 24,751 waveform checks, including the strict
verdict. The source and extraction retain 13,814 base MOS devices (14,307
extracted fingers). Observed maximum CLK-to-data is 1.738 ns; capture-to-
recovered is 2.932 ns; admit-to-recovered occupancy is 2.587 ns. The FineSim
transient took 2,085 seconds. These measurements at a relaxed clock do not
establish a sustained clock or PVT qualification. The scoped record is
[OVERLAPPED_RECOVERY_10T_V2_3_0.json](../../data/OVERLAPPED_RECOVERY_10T_V2_3_0.json).

The original 90-test run finished with one failure and five errors. The
failure expected the retired 6T-frame fallback; the errors referenced local
fixtures absent from the new worktree. Restoring the fixtures exposed two
old-source comparisons that predated the read-completion latch. The local
software-contract fixtures now compare generated overlap hardware with the
newly extracted source; their fabricated qualification flags remain confined
to temporary software tests. All 20 affected reference/layout/clock-contract
tests pass, with no skips. Three additional stream-check tests pass, including
a growing-lag negative control.

Next, `dev/v230/characterize32.py` runs the same physical macro and sizing at
TT and FF-cold with 3.0 ns read streams, and SS-hot with 10 ns sequential and
read-stream cases. Two FineSim jobs run concurrently, four threads each.
All candidate clocks are diagnostic. `dev/v230/stream_check.py` compares
admission lag at the same alternating-row phase; growth above 40 ps (two
20 ps maximum-step crossings) fails. This is a finite six-read check, not a
claim about arbitrary stream length.

A separate 64×64 diagnostic source/layout is in progress. It keeps the
287.5/135/135/90 nm device widths, uses read/write/restore stages 12/4/10,
and retains the existing geometry-dependent guard policy. The ten restore
stages are a starting candidate requiring waveform validation. Its lookup
is separate from the immutable 32×32 candidate.

The smaller 16×4 TT schematic diagnostic also completed and passed 3,039
waveform checks at 10 ns. It does not qualify a physical macro.
`dev/v230/finish_characterization.py` records independent stream verdicts in
`outputs/v230/characterize32/checked_results.json`; it does not convert a
waveform pass into a sustained-clock pass if admission lag grows.
`dev/v230/continue64.py` waits for the 64×64 layout and then performs physical
verification, extraction and the TT FineSim diagnostic, stopping on failure.
All candidate widths, source identities and extracted RC remain frozen within
each campaign.

## Requested large-square checks

The user explicitly added 512×512 to the 64×64, 128×128 and 256×256 checks.
The legacy 512-row × 256-column automatic timing envelope is unchanged.
The 512×512 experiment uses the existing 512-column sizing class with fixed
initial diagnostic timing; it needs its own source, layout, extraction and
waveform evidence before any exact post-layout timing entry is published.

At launch, 64×64 has DRC 0 and LVS CORRECT, with extraction in progress.
The new square candidates are:

| Shape | Initial diagnostic period | Read/write/restore stages |
| --- | ---: | --- |
| 64×64 | 20 ns | 12 / 4 / 10 |
| 128×128 | 30 ns | 12 / 4 / 12 |
| 256×256 | 60 ns | 12 / 30 / 16 |
| 512×512 | 100 ns | 12 / 30 / 16 |

These are starting configurations, not qualified clocks or a minimum-period
claim. The longer write timers on the two largest candidates are explicit;
no transistor widths change. Each geometry keeps its own frozen lookup.

`dev/v230/check_large.py` runs source generation, controller-inclusive layout,
DRC/LVS/PEX and a FineSim TT physical pilot for each new size. Status and
failure stage are retained under `outputs/v230/pilot{size}_status.json`.
`dev/v230/check_corners.py` waits for that pilot to pass, then screens SS-hot
sequential and read streams, FF-hot sequential, FS-hot mixed, FF-cold first
read and read streams, and SF-cold first read. Cases retain all MOS devices,
the same extracted RC and the same sizing. First-read and sequential stress
cases use four checked accesses; mixed and stream cases use eight.
A failure stops that size's screen and is retained for diagnosis. It does
not block independent sizes or publish timing tables. Finite stream verdicts
remain separate from the waveform verdicts.

The matrix software check passes for all four shapes, including preservation
of the 10T data-cell/6T-reference topology and fixed clock configuration.
This test is a software check only. Large-array physical and timing results
are pending, not inferred from the 32×32 pass.

## Persistent progress monitor

`dev/v230/monitor.py` runs detached and polls the 64, 128, 256 and 512-square
pipelines every 60 seconds. The current dashboard is
`outputs/v230/monitor/status.md`; machine-readable state and heartbeat are in
`status.json`, current alerts in `alerts.json`, and state/progress transitions
in the append-only `events.jsonl` in that directory. `pid.json` identifies
the monitor process. A file lock prevents duplicate monitor writers.

The monitor combines pipeline receipts, live parent/child processes, CPU
activity, bounded log tails and artifact size/mtime changes. It parses
FineSim's native simulation percentage, but never treats 100% as a waveform
pass. A 30-minute quiet period raises an inspection advisory, not a claim
that the solver is hung. Missing pipeline processes receive a two-minute
grace period. A live downstream waiter cannot hide a missing upstream
pilot. Partial JSON writes retain the last valid state and surface a read
error. Five focused monitor tests pass; duplicate-writer rejection and live
heartbeat updates were also checked. The monitor writes only its own status
files and does not signal, restart, or modify campaign jobs. It reports
locally; it does not send chat, email, or external notifications.

The initial scan detected source-integrity stops in 64×64 deck preparation
and 512×512 source generation: the protocol manifest had been edited while
those workers held imported source hashes. These were preparation failures,
not circuit or waveform failures. Failed artifacts, statuses and logs were
preserved under `outputs/v230/recovery_20261115T031055Z/`. A separate, explicit
recovery restarted 64×64 preparation using the existing verified extraction,
regenerated the incomplete 512×512 source, and refreshed the idle PVT
watchers. Corner workers now import the source-checking preparation module
after the TT pilot finishes. No source-integrity guard was bypassed, and no
transistor size, solver setting or RC value changed during recovery.
