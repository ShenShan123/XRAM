# FreePDK45 timing and publication

Qualify the [150 whole-word configurations](../checks/verify_models.py) individually. Defer physical write masks and the second process. Keep the frozen 50 ns runs as diagnostics. Preserve their evidence and finish in-flight calculations. A changed layout, circuit or clock requires a new qualification.

## Before the grid

* Replay the three 6T 32×32 mux8 idle failures at finer resolution. Measure when recovery reaches 90% of VDD before selecting a clock.
* Separate sense-enable coupling from incomplete precharge on the 10T mux8 path. Compare the grounded diagnostic with the coupled 32×64 extraction and recover the five 256×32 fast-corner traces.
* Check the row 511 decode against wordline enable on 10T 512×32 mux4. Test any guard change on a new layout and extraction.
* Audit the publication checks for missing or mixed evidence. Keep the [OpenSRAM comparison](OPENSRAM_REVIEW.md) as the original baseline.

## Release

Use the [extracted clock protocol](../tests/spice/v232_large_10t_cases.json) for each new clock. Check every active decoder window, data retention and far-end controls. Keep strict failures visible. Publish GDS, LEF, Verilog and characterized Liberty together only for passing configurations. Import all published GDS files together and compare each hierarchy with its verified layout. Keep measurements for pending cases separate.
