# V2.3.0 measured guard sizing for the shared 6T/10T controller

V2.3.0 raises the clock of the compact 6T and 10T macros without adding
control logic and without growing the macro. The overlapped-recovery
TIME_CONTROL of V2.2.9 keeps its topology. Only the lengths of its settling
guards, completion timers and setup chains change, per size class. Compact
10T banks now use the same controller generator as 6T, with a physical 6T
replica column. Every trimmed controller has 40–460 fewer transistors than its
V2.2.9 counterpart. Every 6T macro is the same size or smaller. The 10T
macros keep the footprints of the earlier V2.3.0 10T layouts. The 32×32 10T
macro is 4.0% larger than the V2.2.9 completion-controlled 10T reference.

| 6T shape | V2.2.9 clock | V2.3.0 clock | Gain |
|---|---:|---:|---:|
| 16×4 (exact) | 6.60 ns | **5.40 ns** | +22.2% |
| 32×32 | 6.60 ns | **6.45 ns** | +2.3% |
| 64×64 | 7.80 ns | **7.20 ns** | +8.3% |
| 128×128 (exact) | 10.05 ns | **8.90 ns** | +12.9% |
| 256×256 | 16.90 ns | 16.90 ns (V2.2.9 controller kept) | — |

| 10T shape | V2.2.9 compact default | Earlier measured | V2.3.0 clock |
|---|---:|---:|---:|
| 32×32 | 10.0 ns (legacy) | 6.50 ns (shared controller, V2.3.0 development) | **6.50 ns** |
| 64×64 | 12.0 ns (legacy) | 8.40 ns (shared controller screen), 8.65 ns (270 nm mux) | **7.45 ns** |
| 128×128 | 22.0 ns (legacy) | no passing clock | **9.25 ns** |

The V2.2.9 compact 10T clocks came from the legacy timing table and were
never measured post-layout. The earlier measured 10T 32×32 clock used the
untrimmed shared controller, so at 32×32 the release equals it: the guard
sizing gives back there what the 10T decoder reserve takes (below). All
results are nominal-device FineSim simulations of complete extracted macros
at a finite set of PVT corners. They are not a yield qualification.

## Where the cycle went

On the shipped 32×32 6T macro (SS, 0.9 V, 125 °C) a read spends 3.6 ns
from CLK to OUT and 5.7 ns from admission to `recovered`. Bitline physics is
a small part of that. The rest is a chain of fixed delay guards and timers:

| Segment (32×32 SS read) | Time | Set by |
|---|---:|---|
| far PRE off → `pre_off_ready` | 427 ps | observer + 6-stage PRE-off guard |
| `read_done` → `s_en` | 726 ps | ISO buffer, far-ISO observer + 4-stage guard, SEN buffer |
| `s_en` → `read_resolved` | 531 ps | 12-stage read-completion timer |
| PRE on → `recovered` | ≈ 800 ps | replica restore observer + 8-stage restore guard |

Every corner sensed with 0.80–1.03 V of bitline difference, far above the
0.22–0.30 V offset bar. The guard counts came from pre-layout coupons and the
V2.2.8 column-class rule. The extracted macros show most of them oversized.
At 256 columns the PRE-off and ISO guards are 44 stages (1.6–1.7 ns at SS)
against measured far-end tails of 0.20–0.37 ns. The 256-column classes
nevertheless keep these counts in V2.3.0 (see 6T 256×256 below).

## Method

For each class the extracted confirmation traces give, per corner:

* the far-end tails of PRE, ISO and W_EN (last tap at the 0.8 VDD device-off
  level) and how long after them the next consumer starts (W_EN, the
  wordline, `s_en`);
* the scorer's slacks: ISO before `s_en`, write drive before the wordline,
  enables off before PRE, and the read and write completion margins (both
  already include the scorer's 1.5× resolution reserve). The first-read
  decoder margin, which also carries a 1.5× setup reserve, is checked too;
* the delay of one guard stage: 11–13 ps at FF −40 °C and 36–45 ps at SS
  125 °C on 6T. The 10T SS cost per added PRE-off stage was 53–78 ps,
  because that chain also gates `recovered`.

A guard loses stages only while every worst-corner margin stays above a floor:
**≥ 40 ps** for margins that already carry the 1.5× reserve (two solver
steps), **≥ 100 ps** for plain ordering slacks. Each stage removed costs
≈ 12 ps of FF-cold margin and saves ≈ 40 ps at SS, which sets the cycle.
On the first 32×32 candidates the predicted FF-cold margins matched the
measurements within 10 ps. The floors apply to every 10T margin, because no
10T stage count shipped before V2.3.0. For 6T they apply to the trimmed
guards. The untrimmed 16×4 guards are reported against the shipped 16×4
controller and carry written waivers in the timing table: decoder reserve
8.9 ps (shipped 10.7 ps), ISO before `s_en` 92.4 ps (96.3 ps), enables off
before PRE 94.6 ps (98.7 ps), all at FF −40 °C.

Several guards cannot be trimmed, or need more stages on 10T:

* **At ≤ 64 rows the PRE-off guard is the decoder setup time.** The
  wordline starts at `access_settled AND access_request`. At 32 rows the
  request (PRE-off guard) is the later input at every corner (by 340–690 ps
  on the 32×64 and 32×128 first reads).
  Cutting the 32×32 guard to 4 stages left the 16×4 first read at −18 ps of
  decoder reserve (the shipped controller had +10.7 ps). The 32×32 class
  keeps its 6 stages. The 32×64 and 32×128 classes trimmed theirs because
  their reserve was 149 and 389 ps.
* **10T rows settle the decoder later.** On the shared controller with the
  6T stage counts, the 10T first read had 31, 10 and −0.2 ps of decoder
  reserve at 32×32, 64×32 and 64×64. Ten stages at 64×64 still gave only
  31–34 ps. The 10T banks take 8, 8 and 12 PRE-off stages there, which gives
  58, 45 and 68 ps. 10T 128×128 takes four more wordline setup stages (58)
  than 6T, which gives 68 ps. These are per-cell `cell_overrides` in the
  sizing lookup. The circuit topology is unchanged. They cost 0.25–0.30 ns at
  32×32, 64×32 and 64×64.
* **ISO** stays at 4 stages at 32 and 64 columns, where 2 stages left
  69–97 ps of ISO-before-`s_en` slack.
* **6T 64×128 keeps its V2.2.9 stage counts.** Two trimmed candidates left
  37–42 ps between the far W_EN and the wordline at FF −40 °C, against 91 ps
  on the shipped controller and a 100 ps floor.

The read-completion timer (12 → 6–8 stages) and the replica restore guard
(8–12 → 2–6 stages) carry most of the gain. At 128 rows the replica fires
from two cells (K = 2), which shortens the sense wait. The FS-hot sense
differential stays at 0.70 V against a 0.424 V bar. Stalled read streams on
every class show that `recovered` still implies restored bitlines. A stall
run clocks six reads below the sustained cycle on purpose. Its failures are
per-window counts and orderings: one restore, sense and access phase per
window, admission before the next capture, and register resets at capture.
Missed read deadlines also appear. No stall run lost data or retention,
lifted an unselected wordline or overlapped `W_EN` with `s_en`. Bitline
restore levels failed only at 6T 256×256 (not released) and on the right half of 10T
64×128. There the clock is held to the measured restore spacing, as in
V2.2.9.

## Clock rule

Unchanged from V2.2.9, with one bound made explicit:

* stream bound — SS read/write occupancy plus the stalled recovered → admit
  delay (only admissions whose capture-to-admit lag grows count as stalled),
  or the measured 0.96 VDD far-restore spacing, with one 10% margin,
  rounded up to 50 ps;
* **idle bound** — the waveform contract requires `recovered` at the 0.8 VDD
  device-off level by the next capture when the next cycle is idle or the
  clock is parked high. The period is therefore at least the longest
  capture → `recovered` time plus 100 ps. This is a contract bound, not an
  access hazard (a following access is simply admitted later), so it carries
  no extra margin. It sets the 32×64 and 32×128 clocks of both cells;
* read deadline — worst CLK → OUT with one 10% margin, rounded up to 50 ps.

A class clock is published only when the budget recomputed from its own
confirmation and stalled stream does not exceed the tested clock, every
case of its set passes there, and every margin clears its floor or carries
a written waiver (`dev/v230s/anchors.py`). Where the budget is below the
tested clock, the tested clock is published. The joint grid stays monotone
in both dimensions. A shape whose own anchor is faster than its covering
class is listed in `exact_shapes`.

The confirmation sets are 17 cases for 32×32 and 64×64 (both cells), 6T 16×4
and 6T 128×128, and 9 cases otherwise. 10T 128×128 (and the unreleased 6T
256×256) use the 9-case set because one case takes about 5 (and 12–16)
FineSim hours on the shared host. The 10T 128×128 cases ran with a 6.35 ns read deadline; its
access budget is 6.45 ns. The deadline only places the scorer's output and
hold windows, so the same waveforms were rescored at 6.45 ns
(`dev/v230s/rescore.py`; all nine pass, strict verdict included).

## Results

Clock / read deadline in ns. The previous 6T clock is the V2.2.9
overlapped-recovery class clock. The previous 10T clock is the V2.2.9
compact default (legacy controller, timing table). Areas compare with the
V2.2.9 size sweep (6T) and the V2.2.9 completion-controlled 10T macros.
Controller MOS counts every transistor under TIME_CONTROL in the source
netlist, before (V2.2.9 sizing lookup) and after.

### 6T

| Shape | Clock / deadline | Previous | Gain | Bound by | Cases | Area (µm²) | Area change | Controller MOS |
|---|---|---|---:|---|---:|---:|---:|---:|
| 16×4 (exact) | **5.40** / 3.55 | 6.60 / 4.15 | +22.2% | stream | 17 | 1,010.57 | 0.0% | 772 → 724 |
| 32×32 | **6.45** / 4.15 | 6.60 / 4.15 | +2.3% | stream | 17 | 2,295.25 | 0.0% | 1,434 → 1,386 |
| 32×64 | **6.75** / 4.40 | 7.40 / 4.80 | +9.6% | idle | 9 | 3,623.16 | −8.4% | 2,562 → 2,282 |
| 64×32 | **6.75** / 4.60 | 7.15 / 4.75 | +5.9% | stream | 9 | 3,590.93 | −2.9% | 2,004 → 1,844 |
| 64×64 | **7.20** / 4.80 | 7.80 / 5.00 | +8.3% | stream | 17 | 5,039.53 | −0.8% | 2,332 → 2,244 |
| 32×128 | **7.80** / 5.15 | 8.70 / 5.75 | +11.5% | idle | 9 | 6,542.89 | −2.1% | 4,310 → 3,850 |
| 128×32 | **8.00** / 5.60 | 8.90 / 6.20 | +11.3% | stream | 9 | 5,899.45 | −1.8% | 2,458 → 2,358 |
| 128×64 | **8.30** / 5.75 | 9.20 / 6.45 | +10.8% | stream | 9 | 8,971.18 | −3.7% | 3,282 → 3,062 |
| 128×128 (exact) | **8.90** / 6.10 | 10.05 / 7.15 | +12.9% | stream | 17 | 13,918.41 | −1.7% | 4,058 → 3,874 |

"Stream" is read occupancy plus readmission; "restore" is the far-bitline
restore spacing. The joint grid with these anchors is:

| Rows \ Cols | 32 | 64 | 128 | 256 |
|---|---|---|---|---|
| 32 | 6.45 / 4.15 | 6.75 / 4.40 | 7.80 / 5.15 | 14.75 / 9.95 |
| 64 | 6.75 / 4.60 | 7.20 / 4.80 | 9.70 / 6.65 | 14.75 / 9.95 |
| 128 | 8.00 / 5.60 | 8.30 / 5.75 | 9.70 / 6.65 | 14.75 / 10.30 |
| 256 | 11.15 / 7.85 | 11.80 / 8.20 | 13.00 / 9.20 | 16.90 / 12.15 |
| 512 | 14.70 / 11.15 | 16.05 / 11.70 | 19.50 / 13.45 | 25.20 / 16.20 |

The 128×128 class is raised to 64×128 (9.70 ns, unchanged hardware), so
128×128 keeps its own anchor as an exact shape, as do 16×4 and 128×256
(14.00 ns). 64×128 and every class with 256 rows or 256 columns keep their
V2.2.9 controllers and clocks.

**6T 256×256 was trimmed and confirmed but is not released.** With setup
56, PRE-off/ISO/write drive 12 and read completion 8, its 9 cases passed
at 14.10 / 8.75 ns (restore-bound budget 14.05 ns, decoder reserve
101 ps). On the 256×256 anchor the PRE-off request starts the wordline,
197–265 ps after the setup chain. The narrowest class member, 6T 256×132,
releases its PRE line 280 ps earlier. There the shortened setup chain starts
the wordline, and the first read failed the decoder gate: −178.6 ps at FF
−40 °C and +34.5 ps at SF −40 °C. The class keeps its V2.2.9 stage counts and 16.90 ns clock.
A 256-row candidate needs its setup chain sized for the narrowest member,
measured with it.

### 10T

| Shape | Clock / deadline | Previous | Bound by | Cases | Area (µm²) | Area vs V2.2.9 10T | Controller MOS |
|---|---|---:|---|---:|---:|---:|---:|
| 32×32 | **6.50** / 4.30 | 10.0 | stream | 17 | 5,366.77 | +4.0% | 1,434 → 1,394 |
| 32×64 | **6.70** / 4.50 | 11.0 | idle | 9 | 9,398.29 | — | 2,562 → 2,282 |
| 32×128 | **8.00** / 5.35 | 13.0 | idle | 9 | 16,489.26 | — | 4,310 → 3,850 |
| 64×32 | **7.15** / 5.00 | 12.0 | stream | 9 | 9,510.13 | — | 2,004 → 1,884 |
| 64×64 | **7.45** / 5.20 | 12.0 | stream | 17 | 14,543.79 | 0.0% | 2,332 → 2,260 |
| 64×128 | **9.10** / 6.10 | 14.0 | restore | 9 | 26,720.13 | — | 4,576 → 4,176 |
| 128×32 | **8.10** / 5.75 | 19.0 | stream | 9 | 16,491.47 | — | 2,458 → 2,358 |
| 128×64 | **8.45** / 5.95 | 20.0 | stream | 9 | 26,309.25 | — | 3,282 → 3,062 |
| 128×128 | **9.25** / 6.45 | 22.0 | stream | 9 | 44,204.47 | −0.1% | 4,058 → 3,890 |

The 10T clocks apply to these nine shapes only. Inside a class the narrowest
member has the thinnest first-read decoder reserve, because its PRE line
releases earlier while the per-class decoder drivers settle no faster. A
10T 32×36 macro on the 32×64 controller kept 30–35 ps, against 122–127 ps
at 32×64 itself. Other 10T shapes, and other 10T cells, need fixed
diagnostic timing or `sizing.access_speedup: false` (the legacy
controller and clocks).

The same effect bounds the 6T classes. Where the setup chain starts the
wordline (6T 128-row classes, later by 99–280 ps), a narrower member cannot
start it sooner. Where the PRE-off request starts it, the narrowest member
was measured. On the 32×64 controller, 6T 16×36 and 32×36 kept 88–103 and 75–83 ps of decoder reserve (FF and SF −40 °C). On the 32×128 controller, 32×68 kept 149–152 ps. On the 64×64 controller, 40×36 kept 74–101 ps (68–79 ps at 64×64 itself). Its FF-cold read stream passed with ISO before `s_en` at 114 ps and read completion at 75 ps. The trimmed 256×256 controller failed at 256×132, as described above.

## Scope

Only shapes up to 128×128 change. Overlapped-recovery references pick the
smallest covering class, so the sizing lookup lists every 32–128-row,
32–128-column class explicitly. 64×128 keeps its V2.2.9 stage counts for 6T
in that list. Every class with 256 rows or 256 columns, and every 512-row
class, resolves to its V2.2.9 entry (`dev/v230s/scope.py`), and their
published clocks keep their original evidence. Regenerating the 18 released
measured source decks under the final lookup reproduces every netlist, with
the experiment's explicit options and with the release defaults
(`dev/v230s/identity.py`); the unreleased 6T 256×256 deck now differs, as
intended. Default compact 6T sources of 64×128, 32×256, 128×256, 256×128,
256×256 and 512×256 generate the same netlists as before V2.3.0 (branch base
`b653d64`, its own lookup). The V2.2.9 recovery-before-capture controller
and the legacy controller are untouched: their decks are identical under
both lookups, and their clocks rebind to the new sizing lookup.

Trim floors are verified on the confirmation anchors. The narrow-member
probes ran first reads, and 40×36 also an FF-cold read stream. Their ordering
slacks (ISO before `s_en` 113–169 ps, write drive before the wordline
183–228 ps, enables off before PRE 160–467 ps) stay above the floors.

## 6T and 10T share one controller

A compact 10T bank selects the overlapped-recovery TIME_CONTROL by default
when the sizing lookup carries overlap references. It also gets a physical
6T replica column. Both cells use one generator, one layout implementation
and one lookup. At 32×64, 32×128, 128×32 and 128×64 the 6T and 10T
controller netlists are identical. Elsewhere they differ only in the
delay-chain lengths set by the per-cell overrides. 6T 64×128 keeps the V2.2.9
counts while 10T 64×128 uses trimmed ones. The 10T clocks live in their own
`overlapped_recovery_10t` block. That block binds the cell widths and replica
type it was measured with. V2.3.0 sets the YAML 10T pull-down to the layout
cell's 287.5 nm (previously 287 nm).

At 128 columns the compact 10T write-data supply needs the distributed
peripheral feeds that V2.3.0 first drew for one 128×128 macro. Without them
DIN_BUF0 sagged to 0.71 VDD at FF −40 °C on a 32×128 bank. A left-only feed
still left 0.86 VDD in the right half. Unmeasured 10T frames of 128 or more
columns now draw the feeds on both halves wherever the tracks are free, and
the layout report lists any skipped tap (16 at 32×128, 32 at 64×128). The
10T frame search first tries the routed frames recorded for 32×32, 64×64 and
256×256, which keeps a changed controller in the measured footprint.

## Evidence and reproduction

The [evidence record](../../data/GUARD_TRIM_V2_3_0.json) holds, per class,
the physical receipt (Calibre DRC 0, LVS CORRECT, R+C+CC extraction), the
controller stage counts and MOS, the recomputed budget, the worst margins
against their floors, the stalled-stream failure classes, and every
confirmation case with its verdict, check count, strict verdict and the
model, deck, DSPF and solver hashes. The 18 released classes have 210
confirmation cases with 3.24 million waveform checks. All pass. The record also keeps the
unreleased 256×256 class and the narrow-member probes. FineSim V-2023.12-SP1 ran
in `spicexd` mode with a 20 ps maximum step, nominal devices, kit via
resistances and every macro supply pin fed. The case protocol is
[`v230_guard_trim_cases.json`](../../../tests/spice/v230_guard_trim_cases.json).
The local tools are described in [DEVELOPMENT.md](../../DEVELOPMENT.md).

## Limits

* Nominal devices with a finite PVT corner set. Local mismatch and yield are
  outside this record.
* 10T clocks cover the nine measured shapes. 10T 256×256 and larger have no
  published clocks; see the [256×256 record](ACCESS_10T_256_V2_3_0.md).
* Automatic clocks stop at 512×256. Extending them to 512 columns (32–512 ×
  512 6T classes) is the next round.
* The idle bound is a waveform-contract bound without margin. A sustained
  stream needs only the stream bound.
