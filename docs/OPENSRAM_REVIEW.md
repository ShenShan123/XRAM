# OpenSRAM review for XRAM

Keep the XRAM circuit, self-timed control and extracted clock qualification. Adopt the physical checks and peripheral experiments first. This review compares XRAM `2813e35` with [OpenSRAM a79f5d3](https://github.com/ted-team/OpenSRAM/tree/a79f5d3f0a5b526f1729d511221fd835ad631c43).

## What transfers

| Priority | Work | Evidence needed |
| --- | --- | --- |
| P0 | Check Calibre coverage, identities and counts | Reject missing and duplicated rules, wrong cells and inconsistent reductions even on clean summaries |
| P0 | Read back GDS and inject opens in memory | Detect defects in mirrored arrays, then tracking rails, mux joins, decoder crossings and control returns |
| P0 | Test precharge, mux, sense and replica circuits independently | Use physical loads, both data polarities, every select and unselected disturbance checks |
| P1 | Stage verification and package reference evidence | Bind each result to the same circuit, PDK, extraction, stimulus and tools. Retain strict failures |
| P1 | Test routing reuse and folded placement | Preserve device connectivity, array geometry, pin access, power and timing margins |
| P2 | Add write masks and separate process rules | Preserve the whole-word interface by default. Validate each new interface and process independently |

OpenSRAM builds single-port 6T memories on seven synthetic processes, with 1, 2, 4 or 8 columns per word bit and configurable write granularity. Of 29 [references](https://github.com/ted-team/OpenSRAM/blob/a79f5d3/srams/README.md), 15 use physical verification, seven quick and seven full. The compiler's full mode simulates schematic macros and extracts selected leaf cells. Its Liberty estimates, fixed delay settings, device dimensions and tool dependencies should stay outside XRAM. XRAM covers 6T and 10T, uses transmission gates, observes far-end controls during overlapped recovery and characterizes specific extracted macros.

All 188 bundled file digests matched. All 19 upstream tests passed with [OpenPDK e1d7db8](https://github.com/ted-team/openpdk/tree/e1d7db8). Four mock40 evidence checks rejected the changed PDK hash on 2c11976. No macros were rebuilt for this comparison. The project uses MIT terms and includes separate OpenRAM BSD notices.

## Offline experiments before implementation

The [report checks](https://github.com/ted-team/OpenSRAM/blob/a79f5d3/sdk/sram/verify.py) motivated a comparison of eight published and twelve diagnostic XRAM reports. Each covered all 167 FreePDK45 rules, matched both primary names and port counts, and had equal reduced instance counts. Raw instance counts differed on all 20. Removing a rule, replacing one with a duplicate or altering the executed total left the violation count at zero. Coverage checks rejected all three.

Following the [array checks](https://github.com/ted-team/OpenSRAM/blob/a79f5d3/sdk/sram/dense_check.py), the eight published GDS files passed BL, BLB, WL, VDD and VSS metal coverage. All 40 representative in-memory cuts were detected. This checked array conductors only.

| Published mux8 macro | Traces | Subsequent admissions | Lowest SA input / VDD | Largest differential at admission | Strict exceptions | Far sense and isolation overlap at 0.1/0.9 VDD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 6T 32×32 | 23 | 156 | 0.99677 | 2.82 mV | 3 | 0 |
| 10T 32×64 | 23 | 156 | 0.99364 | 6.30 mV | 20 | 20 |

The sample instant was the rising 50% access-admit crossing after the first access. The overlap counts use recorded samples. The 6T flags were idle recovery checks. The 10T flags correlated with sense and isolation overlap. This does not establish causality. Defer OpenSRAM's [NMOS mux receiver precharge](https://github.com/ted-team/OpenSRAM/blob/a79f5d3/sdk/sram/pnr.py) pending evidence of inadequate restoration.

## Layout experiment

OpenSRAM's [folded peripheral placement](https://github.com/ted-team/OpenSRAM/blob/a79f5d3/sdk/sram/folded.py) reduced its mock28 1024×8 mux8 PnR footprint from 302.43 × 475.20 µm to 194.99 × 286.20 µm, a 61.2% reduction specific to that pair. XRAM already uses mirrored arrays, pitch-matched periphery and a central decoder for selected shapes.

## XRAM results

The [measurements](data/OPENSRAM_ADOPTION.json) cover eight published reference packages and four layout benchmarks. The peripheral screens passed 984 checks across 24 nominal runs. The read test drives the unselected mux inputs with opposite data. The write test uses XRAM's separate gated column drivers.

Across the 20 strict 10T traces, all 748 sampled overlaps at the last sense group occurred while isolation was rising. Sense enable peaked at 0.111 VDD there and stayed below 0.075 VDD at the source during those samples. On 6T, the recovered signal reached 0.9 VDD about 17 ps after the idle check in SS_hold, 19 ps in SS_masked and 7 ps in SS_stopped. These are interpolated crossings from 5 ps samples.

Both cell types passed DRC and LVS at 64×128 mux4 and 128×64 mux8. Their differential mux joins already shared two M2 tracks, the interval minimum. The layout PNGs showed a center decoder on the wide banks and a left decoder on the tall banks. All retained the register and latch slots under the corresponding column groups.

Keep the 6T 64×128 mux4 baseline. Reducing decoder padding from 9 to 5.6 µm and increasing the register gap by 1.4 µm made the controller more square. Its dimensions changed from 39.6 × 25.0 to 36.2 × 26.4 µm. The schematic and array masters matched and the trial passed DRC and LVS. However, macro area grew by 89.54 µm² (0.87%) and the combined return, decoder address and sense output routes grew by 44.8 µm. No clock was qualified on these layouts.

## Running the checks

Use the project environment from the repository root. Choose a new output directory for each build. The reference command needs the published layouts and Calibre files identified in the clock records, KLayout and Icarus Verilog. Peripheral runs also require FineSim.

```sh
python -m checks.reference OUT --pdk-dir "$FREEPDK45" --level corners --macro 6T_32x32_m8
python -m checks.peripherals LAYOUT VERIFY OUT --corners TT SS FF
python -m checks.strict_evidence ARCHIVE CASE_DIR
python -m checks.layout_study CANDIDATE --baseline ORIGINAL
python -m checks.verify_models --diagnostics
```

The physical stage rechecks saved reports, reads GDS, regenerates views and simulates the behavioral model. Quick adds TT. Corners adds SS and FF. The peripheral bench uses the generated subcircuits with lumped DSPF capacitances. It cannot qualify a clock. Reference ZIPs include the original clock evidence and the selected stage's results.

For an active grid, replace `CASE_DIR` with `--watch CAMPAIGN` to collect new strict exceptions while scratch files exist. The observer exits when the scheduler releases its lock. It preserves sampled controls and receiver inputs, with separate records by case, mode and deck. Original scores remain authoritative.

`write_verilog(..., write_size=8)` on a wider word produces an eight-bit-lane prototype suffixed `_wm8`. A high `wmask_in[0]` selects the least significant lane. Physical writes, layout pins and characterized timing still use the whole word.
