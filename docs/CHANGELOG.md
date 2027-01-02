# Unreleased

Each GDS export names its internal cells after the macro. Importing a second memory into the same library previously merged unrelated banks and decoders that shared cell names.

Clock review checks the complete mux-specific case list, corner conditions, decoder setup and hold, and precharge timing. It recomputes the period and read deadline from the active accesses. Reference packages are staged until the requested checks pass.

FreePDK45 verification checks the metal map, rule coverage, cell identity, device counts and array rail continuity. Refingered devices can change the raw LVS totals. Physical and schematic counts are checked separately before reduction.

The [OpenSRAM follow-up](OPENSRAM_REVIEW.md) adds standalone peripheral diagnostics, strict waveform capture, reference packages and a floorplan comparison. The optional masked Verilog model uses a distinct name. Published macro interfaces and clock periods are unchanged.

The post-layout campaign now screens nominal SS (0.9 V, 125 °C) cases in proxd when either physical dimension is at least 128. The 6T 2:1 arrays at 32×256 and 512×32 go directly to spicexd after repeated convergence failures. A solver error, incomplete review, failed strict check or low margin triggers one reference replay. The reference result takes precedence. Other corners and all clock qualification stay on spicexd.

The verification campaign now covers the five power-of-two sizes from 32 to 512 independently on each axis. This includes rectangles. The earlier 28,224-model sweep remains historical evidence.

FineSim now runs nominal SRAM transients by default. Sampling and SNM retain Xyce. The default 32×32 array uses the published RC profile. A fixed period enables local RC by default.

Repaired the replica sense connection with local RC and the generated Verilog clock path. Check the last self-timed access, recovery and precharge at write start. Overlapped recovery permits the write driver to release after the wordline falls.

View export now checks the verification receipt, physical files, complete buses and GDS labels. The Liberty model uses separate measurements for each array and mux. Its load range is limited by the read-completion screen. Input constraints still use the standalone register model.

The standard waveform screen passed 172 of 172 saved cases and 24 of 24 new loaded cases. The stricter 0.1/0.9 VDD control screen passed 149 and 21 respectively. The Liberty load limits are 1 fF for four-bit outputs and 2 fF for wider outputs. Larger mixed loads failed the read-completion margin in eight trials. These limits apply to the characterized macros only.

On extracted 256×32 SS cases, FineSim proxd passed the existing checks and reduced solver time by factors of 8.50 for 6T mixed accesses and 9.47 for a 10T sequence. It predicted recovery 46–62 ps earlier than the archived spicexd runs. It diverged on the 10T 256×32 fast corner and the 6T 32×256 and 512×32 slow corner cases. Promd ran 3.54 times faster on the 6T 256×32 case but also diverged on 6T 32×256. The cache and convergence retries did not resolve the proxd failures. The [mode comparison](data/FINESIM_MODES_V2_3_2.json) records solver errors separately from waveform failures.
