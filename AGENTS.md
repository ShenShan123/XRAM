# XRAM working conventions

XRAM is an open-source SRAM compiler for transistor-level 6T and 10T arrays providing full LEF and LIB (The LIB should compatible with FrakRAM and Synopsys DC) files for SRAM IP like a commercial SRAM Compiler, such as MC2 and ARM Artisan. It continues the SRAM compiler of OpenYield from V2.2.7; the sizing optimizers and yield estimators stay in OpenYield. The compiler version is **V2.3.0**. The [root tutorial](README.md) and subdirectory READMEs explain usage, and [docs/CHANGELOG.md](docs/CHANGELOG.md) carries release details. Code and scripts used during developing new features are described in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

The [FreePDK45 workflow](sram_compiler/layout/README.md) covers component layouts, TIME_CONTROL and the default compact-cell, column-split bank.

The reference design is produced by MC2 with TSMC28nm. Its netlist is available at `/proj/workarea/user5/LP_SRAM/sram_6t/cdl_and_sim/cdl/compiler/ts1n28hpcphvtb512x32m4swbaso_120a.spi` and layout is at `/proj/workarea/user5/LP_SRAM/sram_6t/layout/ts1n28hpcphvtb512x32m4swbaso_120a.gds`.

## Architecture

YAML under `sram_compiler/config_yaml/` loads through `SRAM_CONFIG` in `config.py`. Factories in `sram_compiler/testbenches/parameter_factor.py` build subcircuits, then `Sram6TCoreTestbench` assembles the array, replica column, decoder, TIME_CONTROL, wires, and periphery. `Sram6TCoreMcTestbench` adds variation, stimuli, measurements, Xyce execution, and result parsing. `main_sram.py` is the unified experiment entrance. `config_yaml/loader.py` loads experiment configurations, `variation/` specializes independent local model cards, and `experiments/` dispatches simulation, layout, equivalent comparisons and sizing workflows.

The supported timing envelope is 512 rows by 512 columns; `timing_lookup.json` and `sizing_lookup.json` set frozen clock and critical driver classes.

## Editing rules

- Establish read, write, hold, sense, and recovery correctness before changing driver sizes, transistor optimization, or yield logic. A deck or passing measures alone does not prove waveform correctness.
- Run commands from the repository root. Resolve data paths from source locations; avoid machine-local paths. Put generated decks and results under ignored `outputs/` or a temporary directory.
- Preserve positional factory and testbench arguments; append optional ones. Keep topology separate from sizing and timing policy, and resolve loads from actual layout implementation.
- YAML widths and lengths are SI metres; circuits use PySpice units, and sweeps substitute SPICE expression strings. Check numeric and sweep paths when either changes.
- Freeze baseline sizing and timing across cell candidates and PVT samples. Changed architecture, periphery, model, or physical RC must not silently reuse a stale baseline.
- Default Monte Carlo to per-device `vth0/u0/voff` mismatch. `mc=True` means per-device, so `mc_runs=1` without a seed is random.
- Inspect TIME_CONTROL pulse inputs and outputs first when debugging: `clk`, `clk_buf`, `cs`, `we`, `wl_en`, `rbl`, `rbl_delay`, `s_en`, `w_en`, `PRE`, and `sa_iso`. Check physical far-end crossings and data retention, then state exactly which waveform validation ran.
- Preserve supplied evidence, including `docs/data/*.csv` and `docs/qualification/*.json`. Record solver, model, seed, RC, and equivalent-mode provenance with results.
- Keep ad hoc scripts under ignored `dev/`; regression and waveform Python scripts under ignored `tests/` stay local. The `tests/spice/*.json` case manifests remain tracked. A fresh clone does not include the local Python test runner.
- Commit with Conventional Commits, run `git diff --check`, and review the final diff.
- Designing SRAM layout starts from bitcell first, then readout/write peripherals, next row decoder/WL drivers, the last timing controller. We prefer a symmetry-like column split with the decoder/WL driver centered when 64 <= rows <= cols (V2.3.2; other arrays keep one column span right of a left-edge decoder), squared controller right next to decoder and readout/write peripheral, pessimistic replica row/column to track the worst-case critical path.
- Check the PNG format layout everytime we change the layout implementation to better understand  floorplan/placement/routing from the layout generator.

## Environment

`environment.yml` defines the Python 3.9, PySpice 1.5, Xyce 7.4 environment. To speedup the simulation, it's better use FineSim on this machine.

Xyce reports failed measures as `FAILED` (`MEASFAIL=1`); the runner has one tighter-step retry for "Time step too small".

The local development tools and validation history are indexed in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
