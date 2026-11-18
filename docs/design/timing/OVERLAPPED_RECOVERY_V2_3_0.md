# V2.3.0 compact SRAM access timing

## 6T baseline and exact clocks

On `main` at `0282153`, V2.2.9 captures and decodes the next request while the previous access restores its bitlines. The shared TIME_CONTROL holds admission until the replica, PRE and isolation signals permit a new access. The read-completion latch preserves a short far-end sense pulse while the wordline finishes releasing. Compact layouts select this controller by default. The recovery-before-capture implementation remains available through `sizing.recovery_overlap: false`. The original record covers every joint class through 512×256, with nominal transistor corners, extracted supply impedances and a single 10% timing margin. [V2.2.9 circuit, timing and waveform record](OVERLAPPED_RECOVERY_V2_2_9.md)

V2.3.0 keeps those class clocks for uncharacterized shapes. An exact geometry can use its own confirmed clock. At 16×4, **5.75 ns (173.91 MHz)** replaces the 6.60 ns covering-class period. The absolute read deadline is 4.15 ns. The source transistor inventory, footprint and polygons on all 28 GDS layers match the extracted baseline. [Exact 6T clocks, waveforms and larger-array results](EXACT_6T_CLOCKS_V2_3_0.md)

At 32×32, selecting `--compact-control --restore-stages 6` removes two delay stages (eight MOS). Seventeen extracted FineSim cases passed at **6.50 ns (153.85 MHz)** with a 4.20 ns read deadline. The 2,312.25 µm² layout is 0.74% larger than the 2,295.25 µm² eight-stage layout. Omitting the option keeps its 6.60 ns period and 4.15 ns deadline. [6T measurements and normal CLI reproduction](EXACT_6T_CLOCKS_V2_3_0.md)

## Shared control on 10T

The compact 10T bank uses a Schmitt-trigger data cell (PD/PG/FD/PU widths of 287.5/135/135/90 nm, length 50 nm), a physical 6T replica, differential bitlines and a 2:1 read mux. Both cell types use the same TIME_CONTROL circuit generator and layout implementation. Cell type, replica, periphery and extracted wiring remain part of the hardware identity. The default schematic 10T profile keeps its existing controller. For fixed-clock 10T experiments, `access_speedup: true` selects completion control and `recovery_overlap: true` explicitly enables overlap.

V2.2.9's earlier 32×32 10T completion-controlled macro passed nine nominal PVT points and three access patterns in Spectre at a 7.30 ns period with a 4.15 ns read deadline. Its 5,159.37 µm² GDS and 13,728 source MOS provide a historical area reference. The first 32×32 overlap layout measures 5,927.90 µm² (+14.9%) and contains 13,814 source MOS, including the same physical data cells. A rerouted 32×32 candidate fits that same controller in 5,393.75 µm² (+4.54% against the historical macro) and passes DRC, LVS and extraction. That compact layout passed all ten FineSim access cases at **6.50 ns (153.85 MHz)** with a 4.20 ns absolute read deadline. Both the strict waveform contract and the control device-off contract passed. The 5,876 ps measured cycle bound pairs each prior access's occupancy with its recovery-to-admission delay over all four read/write transitions. The 3,805 ps read bound is independent. Adding 10% and rounding each upward to 50 ps gives the confirmed settings. The original 6.65 ns confirmation also passed. Frequency comparisons on the same extracted macro preserve its actual area and devices. [Historical 10T completion-controlled macro](../layout/TEN_T_DENSITY_ACCESS_V2_2_9.md) · [Complete macro areas and controller MOS counts](../layout/V2_3_0_PHYSICAL_COMPARISON.md)

The archived 64×64 recovery-before-capture macro subsequently passed nine Spectre corner confirmations and three functional patterns at 8.95 ns, with a 5.20 ns read deadline. Its 14,543.79 µm² outline matches the first 64×64 overlap layout. The V2.3.0 overlap screen uses FineSim on its own extraction. [64×64 comparison and confirmation receipts](../../data/ACCESS_10T_64_V2_3_0.json)

## Column-mux recovery experiment

On the 32×32 recovery-before-capture macro, the last signal to recharge after each access was a sense node. Widening the existing mux devices reduces the resistance between that node and the precharged bitline. Both variants use the same TIME_CONTROL, bitcell, replica and number of source transistors. Each variant has its own routed GDS, clean DRC, LVS CORRECT and distributed RC extraction.

| 32×32 10T mux width | Area (µm²) | Total source MOS | Worst CLK to full restore | Worst read access |
|---|---:|---:|---:|---:|
| 135 nm | 5,927.90 | 13,736 | 6.799 ns | 3.796 ns |
| 270 nm | 5,957.57 | 13,736 | 6.472 ns | 3.748 ns |

The comparison used eight consecutive accesses at the same 8 ns period, SS 0.9 V and 125 °C. The last sense node had to reach 0.98 VDD. The 327 ps reduction in worst recovery cost 0.50% in macro area. The 270 nm variant then passed 13 FineSim corner and function cases at 7.15 ns, including full recovery, masked write and stopped-high hold. All 13 also passed when the absolute read deadline was rescored at 4.15 ns on the same waveforms. Both FineSim traces passed the corrected native-stimulus checker. The original checker misidentified the final partial write as a read. Its original verdict, the external pin levels and the rescored result are retained. [Matched mux waveforms and physical identities](../../data/MUX_RECOVERY_10T_V2_3_0.json)

The compact 32×32 270 nm mux option measures **5,393.63 µm²** and passes the same 13 nominal corner/function cases at **7.15 ns** with the 4.15 ns deadline. The compiler reproduces all 28 GDS layers and 3,092 pin labels. At the same 7.15 ns SS-hot clock, full recovery measured 6.342 ns on that layout and 6.663 ns on the 135 nm comparison layout (5,366.77 µm²). Both contain 13,736 source MOS and the same 1,372-MOS completion controller. This option keeps the original controller topology; the separately measured 6.50 ns option uses the shared overlapped-recovery controller.

At 64×64, both layouts contain 47,328 source MOS and have identical controller circuit identities. At the same 10 ns SS-hot clock, widening the mux cut complete recovery from 7.995 ns to 7.818 ns and read access from 4.603 ns to 4.520 ns. The footprint grew from 14,543.79 to 14,590.82 µm² (+0.32%). The 270 nm mux then passed 13 FineSim cases at **8.65 ns** (115.61 MHz), including consecutive reads, cold first reads, write inhibit and stopped-high hold. Rescoring those same trace files at a 5.00 ns read deadline passed all 13 cases.

## Post-layout screens

FreePDK45 Calibre DRC, LVS and distributed R+C+CC extraction precede each candidate simulation. FineSim V-2023.12-SP1 runs in `spicexd` mode with a 20 ps maximum step. All source transistors and the physical supply feeds are present. The overlap campaign uses the V2.2.9 reduction policy (20 Ω series reduction, shorts below 1 Ω, coupling below 10 aF grounded). Device corners share one nominal RC extraction per layout. These are deterministic nominal-device measurements. The case receipts identify models, extracted deck, solver, reductions and waveform checker. [10T case receipts](../../data/OVERLAPPED_RECOVERY_10T_V2_3_0.json) · [Access protocol](../../../tests/spice/v230_10t_overlapped_recovery_cases.json)

| 10T overlap macro | Original waveform screen |
|---|---|
| 32×32 | TT 20 ns pilot passed 24,751 checks. TT 2.75 ns passed sequential access and six consecutive reads. At 6.65 ns the SF-cold first read returned correct data but missed the 1.5× decoder setup reserve by 1.42 ps. |
| 64×64 | TT at 20 ns passed. SS-hot sequential, FS-hot mixed and FF-hot sequential passed. FF-cold first read produced four select-settlement violations across the four-access sequence. At 8.40 ns with a 5.25 ns read deadline all seven planned PVT cases passed, including first reads and sustained reads at both applicable corners. TT idle with stable SEL, the SS deselected write and stopped-high clock passed. The original toggling-SEL idle trace failed four SEL-at-capture checks and separately passed the independent retention and next-access audit. |
| 128×128 | TT at 30 ns produced 96 write-data stability failures. A metal-only supply change then raised the first-write minimum from 0.851 V to 0.927 V on the same input sequence and footprint. The revised 30 ns TT replay passed all 40,943 checks. At 13 ns the SS-hot sustained reads passed 43,729 checks and FF-cold first read passed 23,134 checks with a +78.83 ps decoder reserve. The 0.96 VDD far-bitline restore time reached 10.139 ns after admission. |
| 256×256 | TT at 60 ns produced 2,587 failures, including retained data and sense polarity. During the first write at 1.0 V, DIN_BUF0 reached 0.434 V. After wordline release, cells that should have flipped still stored zero. |
| 512×256 | No 10T overlap access clock established. The 6T class clock applies to its own circuit. |
| 512×512 | DRC 0, LVS CORRECT and extraction completed. The transient was stopped for runtime before a final waveform verdict. The user excluded this geometry from the V2.3.0 release. |

A first read tests decoder setup and the far-end sense differential. Alternating writes and reads check both polarities, write drive through wordline release, unselected wordlines, stored data and output deadlines. Address and mux changes, deselected writes, idle cycles and stopped-high clocks exercise retention and autonomous recovery. The current interface writes every column of a selected row. A deselected write means CSB is high while WEB requests a write.

A sustained-clock measurement also checks restored data and replica bitlines at the next admission. Two writes followed by six alternating reads expose cumulative admission delay that a single access can hide. The maximum observed read/write occupancy, recovery-to-admission delay, far-bitline restore and absolute read deadline bound the reported clock. Each promoted budget receives one 10% reserve and rounds up to 50 ps.

## Local reproduction and progress

Start with the corresponding tracked protocol and the exact source and extraction IDs in its evidence. The local runners and raw traces live in ignored `dev/` and `outputs/` directories. An ordinary clone contains the case protocols, compiler and compact receipts. FineSim and Calibre require local installations and licenses.

- `dev/v230/monitor.py` reports the original 64–512-square physical and simulation campaigns in `outputs/v230/monitor/status.md`. Check the native solver log and waveform verdict for any reported failure.
- `dev/v230/watch_timing.py` writes the active exact-clock and mux-width dashboard to `outputs/v230/timing_watch.md`. Individual runs retain `metadata.json`, `result.json` and `execution_summary.json`. Stream cases additionally have a lag assessment.
- The original interrupted preparation attempts are preserved under `outputs/v230/recovery_20261115T031055Z/`. The 32×32 schematic trial using an ignored HSPICE `delmax` option is excluded. FineSim's own `finesim_delmax` is recorded in the replacement decks.
