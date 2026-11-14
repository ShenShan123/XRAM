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
