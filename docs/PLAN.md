# Verification plan

Finish the 142 fixed-period post-layout diagnostics separately from the eight published clocks. Keep the frozen V2.3.2 sweep running. The independent strict trace observer can only capture cases while the waveform still exists.

Use proxd for exploratory large-array SS checks. Recheck suspect screens on the same extracted circuit in spicexd and use that verdict. Keep clock qualification on spicexd. Preserve earlier measurements and finish any in-flight reference run before switching modes.

The [OpenSRAM experiments](OPENSRAM_REVIEW.md) point to the far-end sense-enable excursion during isolation on 10T 32×64 mux8. Compare coupled and grounded parasitics on that path. Replay the three 6T 32×32 mux8 idle cases at a finer time step before changing recovery policy. Recover the five earlier 10T 256×32 mux8 strict traces by reference replay when resources permit.

Keep the existing controller placement. Next compare the loaded peripheral screens with extracted blocks. Mask support still needs a physical write path, retention checks on inhibited lanes and matched views. A second PDK requires independent device and layout validation.
