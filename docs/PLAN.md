# V2.3.2 verification plan

All 150 Verilog models passed on the 32, 64, 128, 256 and 512 row and column grid. Finish the 142 fixed-period post-layout diagnostics separately from the eight published clocks.

Use proxd for exploratory large-array SS checks. Recheck suspect screens on the same extracted circuit in spicexd and use that verdict. Keep clock qualification on spicexd. Preserve earlier measurements and finish any in-flight reference run before switching modes.

Review far-end isolation on 10T 32×64 at 8:1 and idle recovery on 6T 32×32 at 8:1 before any tighter timing claim.
