# Liberty, LEF and Verilog views — V2.3.1

`python main_sram.py layout views` writes FakeRAM2.0-format views of a
verified FakeRAM-interface macro ([interface](../compiler/FAKERAM_INTERFACE_V2_3_1.md)):

| File | Content |
|---|---|
| `<name>.lef` | LEF 5.7 abstract: `CLASS BLOCK`, `FOREIGN`, `SYMMETRY X Y R90`, `PROPERTYDEFINITIONS` width/depth/banks, signal and supply pins, per-layer `OBS` |
| `<name>_<pvt>.lib` | one Liberty library per PVT (27): FakeRAM2.0 templates, bus types and `memory()` group, characterized tables |
| `<name>.v`, `<name>.bb.v` | behavioural model and blackbox with FakeRAM2.0's module shape |
| `<name>.gds` | the macro GDS with its top cell renamed to `<name>` |
| `views.json` | sources, hashes, class reference, pin capacitances, PVTs |

`<name>` is `openyield_sram6t_<depth>x<width>` (or `sram10t`), with depth
2 × rows and width cols / 2. The views need a DRC-clean, LVS-correct,
extracted macro (`layout verify-full`).

## LEF

Pins are real metal: each pin shape is the GDS metal within 1 µm of the
macro edge on the pin's labelled layer (supplies: the whole labelled
polygon), snapped inward to the 5 nm manufacturing grid. `OBS` covers every
routing layer the macro uses, except a spacing-wide clearance around each
pin. Layer names follow the NanGate45 technology LEF (`metal1`–`metal10`).
FakeRAM2.0 places synthetic pins on the left edge; here data pins sit on
the bottom edge (M3) and controller inputs on M10 at the left, bottom and
top edges, where the layout puts them.

## Liberty

FakeRAM2.0 fills every table with one constant. Here the tables come from
extracted FineSim runs, and the method is chosen so that no number is
optimistic for a macro the compiler builds:

1. **Anchors.** The 6T and 10T 32×32 macros run the eight-access
   characterization pattern at all 27 PVTs (SS/TT/FF × 0.9/1.0/1.1 V ×
   −40/25/125 °C). Each clock edge has its own transition (0.02–0.4 ns)
   and each `rd_out` bit its own load (1–100 fF). A 10 mΩ resistor in the
   supply measures per-access energy and the deselected current. The
   waveform scorer judges every run; a failing PVT gets no library.
2. **Input flip-flop.** Setup, hold and clk→Q of the frozen transmission-gate
   DFF come from standalone Xyce bisection over clock and data slews at
   each PVT (push-out criterion: clk→Q 10 % or 15 ps above its relaxed
   value).
3. **Delay.** `rd_out` delay = (zero-load anchor delay × the class's
   reference access ratio + clock-slew term) × 1.1 + load slope × load.
   The class ratio is the macro's published read budget over the anchor's
   measured access at the reference PVT (SS 0.9 V 125 °C), so a larger
   macro inherits its clock's read budget.
4. **min_period** is the class clock (tested at the reference PVT) times the
   anchor's larger PVT ratio of the stream bound (read occupancy plus
   admission) and the idle bound (capture → recovered).
5. **Setup/hold at the pins** = flip-flop constraint at the internal clock
   slew, shifted by the clock insertion (clk → clk_buf at the pin slew),
   plus one 10 % clk→Q guard. Hold adds the far data registers' clock-line
   delay for macros wider than the anchor and takes no credit for the
   `ce_in`/`we_in` input inverter; setup adds a full clk→Q for it.
6. **Energy and leakage** scale linearly with the bit count between the
   32×32 anchor and a second anchor.

<!-- RESULTS: anchors, model numbers, verification tables -->

## Verilog

`rd_out` follows this macro, not FakeRAM's model: a read latches
`mem[addr_in]`, and writes and deselected cycles keep `rd_out`.
`addr_in[0]` is the column bit. VCS compiles both files, and a testbench
checks that reads latch, writes and deselect hold, and a later read
updates.

## Limits

Nominal devices; no Monte Carlo or yield. Sizes other than the anchors are
scaled from them (the requested approximation for large arrays); the
verification runs below bound the error where they were measured.
