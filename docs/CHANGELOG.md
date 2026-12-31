# Unreleased

FineSim now runs nominal SRAM transients by default. Sampling and SNM retain Xyce. The default 32×32 array uses the published RC profile. A fixed period enables local RC by default.

Repaired the replica sense connection with local RC and the generated Verilog clock path. Check the last self-timed access, recovery and precharge at write start. Overlapped recovery permits the write driver to release after the wordline falls.

View export now checks the verification receipt, physical files, complete buses and GDS labels. The Liberty model uses separate measurements for each array and mux. Its load range is limited by the read-completion screen. Input constraints still use the standalone register model.

The standard waveform screen passed 172 of 172 saved cases and 24 of 24 new loaded cases. The stricter 0.1/0.9 VDD control screen passed 149 and 21 respectively. The Liberty load limits are 1 fF for four-bit outputs and 2 fF for wider outputs. Larger mixed loads failed the read-completion margin in eight trials. These limits apply to the characterized macros only.
