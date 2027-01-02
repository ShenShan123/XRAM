# FreePDK45 timing and publication

The [first release](https://github.com/ShenShan123/XRAM/releases/tag/freepdk45-20270102) covers **11 of 150** whole-word configurations. All 233 extracted clock cases passed both waveform screens. The [inventory](data/FREEPDK45_RELEASE.json) identifies the released files. Physical write masks and a second process are deferred.

## Timing closure

Use the cases and timing rule from the [extracted clock protocol](../tests/spice/v232_large_10t_cases.json) across both cells. Confirm one period and read deadline per shape and mux after applying 10% margin and rounding up to 50 ps. Check every active decoder window, far-end controls, data retention and recovery. The [clock records](data/FAKERAM_CLOCKS_V2_3_2.json) include the worst margins and independent strict scores.

Keep the old 50 ns diagnostic queue paused and retain the in-flight run. The [OpenSRAM review](OPENSRAM_REVIEW.md) describes the earlier baseline.

* Confirm both newly routed 64×64 mux8 macros independently. They passed DRC, LVS and extraction.
* The 10T 512×32 mux4 guard restored positive decoder setup on all nine windows of the cold first-read trace. Confirm the margin-adjusted period across corners.
* Check the far precharge excursion at 6T 32×128 mux2 and the latch supply at 6T 32×256 mux2. Keep each out of the release until it passes the full clock protocol.

## Release

Use one Liberty corner and one Verilog view per macro. The output tables use extracted loaded reads. Input setup and hold constraints come from a standalone register model. Respect the load and slew limits in each library. This is a finite corner screen on nominal devices.

PrimeTime checked isolated macros at the maximum characterized load with half-cycle input delays and zero external output delay. At the exact minimum period, falling-edge subtraction can round to a negative slack below 1 fs. The integration test allows 1 ps above the specified period. The extracted clock and Liberty limits are unchanged by this test.

To rebuild the archive on a host with the recorded extractions and waveforms, run these commands in the project environment.

```sh
python -m checks.reference OUT --pdk-dir "$FREEPDK45" --level corners
python -m checks.release OUT XRAM-FreePDK45.zip
```
