# V2.3.2 verification plan

Verify the Cartesian product of 32, 64, 128, 256 and 512 physical rows and columns for both cells and all three mux ratios. The 150 Verilog models passed. Keep the eight published clocks separate from the 142 fixed-period diagnostic macros.

Compare FineSim Pro modes on the same extracted circuit, initial state, stimuli and probes as the spicexd reference. Require a complete trace before counting a speedup. Compare read, write, retention, far-end isolation, precharge, decoder and recovery checks, including a known failing layout. Keep spicexd for clock qualification.

Review far-end isolation on 10T 32×64 at 8:1 and idle recovery on 6T 32×32 at 8:1 before any tighter timing claim.
