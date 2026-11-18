# V2.3.0 exact-geometry 6T clocks

The compact 16×4 macro runs at **5.75 ns, 173.91 MHz**, up from 151.52 MHz at its V2.2.9 covering-class clock. Its absolute read deadline remains 4.15 ns. The new clock uses the same bitcell, replica, buffers, recovery interlock and transistor widths. Rebuilding the macro and subtracting one layout from the other in both directions gave zero polygon differences on all 28 GDS layers. Both bounding boxes measure 35.9475 × 28.1125 µm (1,010.5741 µm²).

## Clock selection

V2.2.9 admits each access after replica restore and guard settlement. Its measured 6T joint classes round dimensions upward and enforce monotonic budgets. That covers unmeasured shapes but makes a 16×4 macro inherit the cycle of a 32×32 macro. V2.3.0 permits a shape in the compact timing lookup's `exact_shapes` list to use its own extracted anchor. The resolver checks the default margin and 50 ps rounding against the confirmed period and read deadline. The existing PDK, sizing, replica and RC identity checks apply. Dimensions must match exactly. For example, 16×8 still uses 6.60 ns.

The V2.2.9 controller and full joint-class screen are documented in the [overlapped-recovery report](OVERLAPPED_RECOVERY_V2_2_9.md). The raw measurements, GDS and DSPF identities, model, solver, case verdicts and strict checks for this comparison are in the [V2.3.0 exact-clock record](../../data/EXACT_6T_CLOCKS_V2_3_0.json).

## 16×4 measurements

FineSim V-2023.12-SP1 ran `spicexd` with four threads and a 20 ps maximum step on the Calibre R+C+CC extraction. LVS matched and DRC reported zero violations. The runs used nominal devices, the original via and contact resistances, every physical supply pin, and all 1,886 source MOS devices (2,077 extracted fingers). The schematic DC operating point initialized the extracted transient.

At the 5.20 ns diagnostic clock, the SS 0.9 V 125 °C alternating read stream showed 4,860.204 ps worst read occupancy and up to 348.483 ps from previous recovery to stalled admission. Same-row admission lag grew by at most 0.736 ps over six reads. Across pilot and confirmation cases, the slowest far bitline or replica crossed 0.96 VDD within 4,024 ps of admission, and write occupancy stayed below 4,455 ps. Rounding the limiting sum upward gives 5,209 ps. One 10% margin followed by 50 ps clock rounding gives 5.75 ns. The existing 4.15 ns read deadline covers the observed 3.232 ns CLK-to-data delay.

At 5.75 ns all 14 standard cases passed both the strict and device-off-level waveform checks. Sequential and mixed read/write patterns ran at SS-hot, FS-hot, FF-hot, FF-cold and SF-cold. FF-cold and SF-cold cold-start reads passed the 1.5× decoder-setup check. SS-hot and FF-cold six-read streams passed the same-row admission-lag check. These are nominal-device corner screens. Device mismatch and yield were outside this comparison.

The SS-hot deselected-hold run with a parked selector passed 3,020 checks. An active-low write request while CSB was high attempted to overwrite the unselected row with its complement and passed 3,039 checks. Holding the clock high after four accesses passed 1,686 checks, including completion, bitline restore and parked enables. A separate run switched the external mux selection on the idle clock edge. The scorer reported eight select-settlement failures because it expects the new select value at the beginning of an idle cycle. The stimulus deliberately started the transition on that edge. An independent inspection found CSB high at both captures. All 16 wordlines, the replica wordline, write and sense enables, access phase and admission stayed below 0.0183 VDD. Output excursion stayed below 0.00031 VDD and all 64 stored cells stayed within 0.00087 VDD of their expected rails. The following selected reads passed. Both original and supplemental verdicts are recorded.

## Larger macros

The 64×256 extraction passed its historical 13.05 ns five-case screen. Its measured worst write occupancy was 11.630 ns, compared with 11.492 ns for reads. Adding the observed 0.345 ns readmission allowance to the write and applying the 10% margin exceeds 13.05 ns. The 64×256 clock therefore stays at 14.75 ns. The generated V2.3.0 source matches the archived layout source on the model, connectivity, W/L and fingers of all 116,274 MOS devices.

The 128×256 archived exact-clock screen passed at 14.00 ns with a 10.30 ns read deadline. The five cases cover sequential read/write at SS-hot, FS-hot, FF-hot and FF-cold plus an SS-hot read stream alternating rows and mux inputs. The current source matches the archived physical circuit on all 216,700 MOS devices. The case-by-case results are in the [V2.2.9 extraction record](../../data/OVERLAPPED_RECOVERY_V2_2_9.json).
