# V2.3.0 exact-geometry 6T clocks

**Superseded in part.** This record measured exact shapes on the unchanged
V2.2.9 controller. The released V2.3.0 guard sizing
([record](GUARD_TRIM_V2_3_0.md)) runs 16×4 at 5.40 ns and the default 32×32
at 6.45 ns on the same footprints. It also drops the six-stage 32×32 restore
profile described below. The exact-shape rule and the 128×256 clock
(14.00 ns, unchanged controller) remain current.

The compact 16×4 macro runs at **5.75 ns, 173.91 MHz**, up from 151.52 MHz at its V2.2.9 covering-class clock. Its absolute read deadline remains 4.15 ns. The new clock uses the same bitcell, replica, buffers, recovery interlock and transistor widths. Rebuilding the macro and subtracting one layout from the other in both directions gave zero polygon differences on all 28 GDS layers. Both bounding boxes measure 35.9475 × 28.1125 µm (1,010.5741 µm²).

## Clock selection

V2.2.9 admits each access after replica restore and guard settlement. Its measured 6T joint classes round dimensions upward and enforce monotonic budgets. That covers unmeasured shapes but makes a 16×4 macro inherit the cycle of a 32×32 macro. V2.3.0 permits a shape in the compact timing lookup's `exact_shapes` list to use its own extracted anchor. The resolver checks the default margin and 50 ps rounding against the confirmed period and read deadline. The existing PDK, sizing, replica and RC identity checks apply. Dimensions must match exactly. For example, 16×8 still uses 6.60 ns.

The 128×256 macro also uses its own measured budget. Its clock increases from 67.80 to 71.43 MHz (+5.36%) with the same 10.30 ns read deadline. A 120×252 macro still uses the 14.75 ns covering-class clock.

The V2.2.9 controller and full joint-class screen are documented in the [overlapped-recovery report](OVERLAPPED_RECOVERY_V2_2_9.md). The raw measurements, GDS and DSPF identities, model, solver, case verdicts and strict checks for this comparison are in the [V2.3.0 exact-clock record](../../data/EXACT_6T_CLOCKS_V2_3_0.json).

## 16×4 measurements

FineSim V-2023.12-SP1 ran `spicexd` with four threads and a 20 ps maximum step on the Calibre R+C+CC extraction. LVS matched and DRC reported zero violations. The runs used nominal devices, the original via and contact resistances, every physical supply pin, and all 1,886 source MOS devices (2,077 extracted fingers). The schematic DC operating point initialized the extracted transient.

At the 5.20 ns diagnostic clock, the SS 0.9 V 125 °C alternating read stream showed 4,860.204 ps worst read occupancy and up to 348.483 ps from previous recovery to stalled admission. Same-row admission lag grew by at most 0.736 ps over six reads. Across pilot and confirmation cases, the slowest far bitline or replica crossed 0.96 VDD within 4,024 ps of admission, and write occupancy stayed below 4,455 ps. Rounding the limiting sum upward gives 5,209 ps. One 10% margin followed by 50 ps clock rounding gives 5.75 ns. The existing 4.15 ns read deadline covers the observed 3.232 ns CLK-to-data delay.

At 5.75 ns all 14 standard cases passed both the strict and device-off-level waveform checks. Sequential and mixed read/write patterns ran at SS-hot, FS-hot, FF-hot, FF-cold and SF-cold. FF-cold and SF-cold cold-start reads passed the 1.5× decoder-setup check. SS-hot and FF-cold six-read streams passed the same-row admission-lag check. These are nominal-device corner screens. Device mismatch and yield were outside this comparison.

The SS-hot deselected-hold run with a parked selector passed 3,020 checks. An active-low write request while CSB was high attempted to overwrite the unselected row with its complement and passed 3,039 checks. Holding the clock high after four accesses passed 1,686 checks, including completion, bitline restore and parked enables. A separate run switched the external mux selection on the idle clock edge. The scorer reported eight select-settlement failures because it expects the new select value at the beginning of an idle cycle. The stimulus deliberately started the transition on that edge. An independent inspection found CSB high at both captures. All 16 wordlines, the replica wordline, write and sense enables, access phase and admission stayed below 0.0183 VDD. Output excursion stayed below 0.00031 VDD and all 64 stored cells stayed within 0.00087 VDD of their expected rails. The following selected reads passed. Both original and supplemental verdicts are recorded.

## Optional 32×32 six-stage restore delay

The compact 32×32 macro can run at **6.50 ns (153.85 MHz)** with a six-stage restore delay. The default eight-stage macro runs at 6.60 ns (151.52 MHz). Removing two inverter stages and their dummy loads removes eight MOS devices, taking the complete circuit from 9,702 to 9,694. Four devices reconnect within the shortened delay chain. The rest of the flattened circuit matches the original, including every transistor width.

The six-stage macro uses a 25.0 µm controller frame. The 24.5 µm route was stopped after more than 230 rip-ups. The wider frame passed DRC with zero violations and LVS CORRECT, and Calibre extracted distributed R+C+CC. Macro area grew from 2,295.2472 to 2,312.2547 µm² (+0.74%). CLK-to-data changed from a 4.15 ns deadline to 4.20 ns. The candidate delivers a 1.54% frequency increase. The production generator reproduced the measured GDS on all 28 polygon layers and all 8,257 text labels.

The SS-hot read stream showed 5,646.362 ps worst occupancy. At a diagnostic 5.55 ns clock, the observed stalled recovery-to-admission delay reached 227.621 ps. Admission lag accumulated and cycle eight had no admission before the following capture. The complete FineSim trace was retained. Its checker stopped on an empty select-settlement interval. At 6.50 ns the stream passed, and the worst restore crossing at 0.96 VDD was 4,869.843 ps across the confirmation matrix. The measured period and access budgets are 5,874 ps and 3,785 ps. Both include one 10% margin when converted to published times, rounded upward to 50 ps.

All 17 FineSim cases passed both the strict and device-off waveform criteria at the new clock, totaling 269,673 checks. They cover the 14-case corner and stream matrix above plus an SS-hot deselected hold, deselected write and clock parked high. The same frozen sizing, source devices, GDS and extracted RC were used throughout.

Generate the exact macro source from the repository root with the normal simulator entry point. The faster profile is opt-in. The compact sizing lookup and its SHA remain identical to V2.2.9.

```sh
python main_sram.py simulate --operation 'read&write' --rows 32 --cols 32 \
  --compact-control --restore-stages 6 --real-cell-mode 0 --no-w-rc \
  --variation-mode nominal --no-run-xyce --output-dir outputs/restore6
```

Use the emitted deck with `layout bank --with-controller`. In Python or YAML, set `sizing.restore_stages` to 6 with the standard compact 6T lookups and the same physical context. The automatic timing record binds the exact array shape, sizing lookup, complete driver key and restore depth. Other depths and physical contexts require fixed diagnostic timing. Omitting the override selects the original eight stages and 6.60 ns clock for 32×32.

## Larger macros

The 64×256 extraction passed its historical 13.05 ns five-case screen. Its measured worst write occupancy was 11.630 ns, compared with 11.492 ns for reads. Adding the observed 0.345 ns readmission allowance to the write and applying the 10% margin exceeds 13.05 ns. The 64×256 clock therefore stays at 14.75 ns. The generated V2.3.0 source matches the archived layout source on the model, connectivity, W/L and fingers of all 116,274 MOS devices.

The 128×256 archived exact-clock screen passed at 14.00 ns with a 10.30 ns read deadline. The five cases cover sequential read/write at SS-hot, FS-hot, FF-hot and FF-cold plus an SS-hot read stream alternating rows and mux inputs. Four of the five also passed the strict 0.1/0.9 VDD scorer. The FF-cold sequence passed the device-off control contract and recorded 108 strict failures, including repeated isolation-threshold crossings. The current source matches the archived physical circuit on all 216,700 MOS devices. The regenerated GDS matches all 28 physical layers and all 175,112 hierarchical labels. It occupies 25,681.4330 µm². The case-by-case results are in the [V2.2.9 extraction record](../../data/OVERLAPPED_RECOVERY_V2_2_9.json).


Four additional FineSim cases ran at the exact 14.00 ns / 10.30 ns setting. FF-cold first-read passed 42,654 device-off checks with a 615 ps decoder setup reserve. The strict control check recorded 316 failures, including repeated ISO crossings. The SS-hot parked-clock and masked-write cases passed all 42,802 and 77,831 checks respectively, including the strict scorer. The SS-hot toggle-idle case repeated the eight idle-edge select-settlement flags described above. All other checks passed. Two independent audits verified inactive access controls below 0.047 VDD, all 128 wordlines quiet, hold of all 1,792 probed cells, and subsequent data correctness. The independent masked-write audit also passed.

Across these four additional cases the largest read occupancy was 12.345 ns and write occupancy was 11.845 ns. With the archived 0.245 ns stalled readmission allowance both fit within the 12.686 ns cycle budget. The largest 0.96 VDD restore time was 12.159 ns and the largest CLK-to-data delay was 9.278 ns, below the 9.321 ns access budget. One 10% margin and 50 ps rounding preserve the confirmed period and deadline. The V2.3.0 lookup selects this anchor only for the exact 128×256 shape.
