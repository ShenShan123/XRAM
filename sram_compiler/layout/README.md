# FreePDK45 compact bank, component and TIME_CONTROL layouts

`layout bank` defaults to the compact **1125 nm column / 395 nm row** 6T
cell, with two full-row column halves beside one shared decoder and a 2:1
column mux (4:1 or 8:1 from a `--mux-ratio` source deck, V2.3.2). This is the only bank floorplan. The validated sizing, timing and simulation
RC profiles remain fixed across comparisons; physical checks do not establish waveform
correctness or release qualification.

The separate [`layout array-10t` candidate](../../docs/design/layout/COMPACT_10T_V2_2_8.md)
adds a 2010×940 nm 10T cell and two nearly square 128×64 half-arrays. It uses
an explicitly selected 287.5 nm PD source, with released sizing unchanged.
This path exports the array and bitcell; decoder and periphery remain external.
The 128×128 array and exported half pass DRC/LVS, and the 8×4 screen has R+C+CC
extraction. The subsequent [multi-size/parasitic study](../../docs/design/layout/COMPACT_10T_MULTISIZE_V2_2_8.md)
adds two-edge VDD feeds and central wordline access, with separate physical,
conditional rail-load, and externally driven waveform evidence.

`layout bank --with-controller` now also accepts a native **10T** mode-0
2:1-mux source deck with the explicit 287.5 nm PD candidate. It uses the
2010×940 nm data pitch, a shared decoder, staggered bitline fanout, and the
existing source-owned column peripherals, registers, TIME_CONTROL, replica
wordline driver and output latch. The source's 6T replica now sits beside
the data, with a separately strapped dummy-load row above it. The
[V2.2.9 density and complete-access campaign](../../docs/design/layout/TEN_T_DENSITY_ACCESS_V2_2_9.md)
records the first completion-controlled macros. The
[V2.3.0 FineSim study](../../docs/design/timing/OVERLAPPED_RECOVERY_V2_3_0.md)
compares their areas with the shared overlapped-recovery design and reports access results by size.
Timing/sizing promotion requires completed extracted simulations for each
requested size. The [first integration record](../../docs/design/layout/COMPACT_10T_BANK_V2_2_8.md)
preserves the earlier upper-band floorplan and its verification limits.

In V2.3.0 a compact muxed 10T source selects the shared overlapped-recovery
controller and its 6T replica by default. Its clocks for the nine measured
32–128-row, 32–128-column shapes are in the [guard-sizing record](../../docs/design/timing/GUARD_TRIM_V2_3_0.md).
The bank generator first tries the routed 10T frames recorded for 32×32,
64×64 and 256×256, then the generic frame search. A 10T bank of 128 or more
columns without a measured supply recipe draws peripheral VDD/VSS feeds over
both halves wherever the tracks are free. The supply-grid report lists
any skipped tap under `peripheral_supply_skipped`.

The [requested square-array campaign](../../docs/design/layout/COMPACT_10T_SQUARE_V2_2_8.md)
covers 32×32, 64×64, 128×128 and 256×256, with separate physical,
conditional DC IR-drop and passive coupling diagnostics. Its passive
transients omit MOS and package dynamics and do not qualify SRAM operation.

## Compact column-split bank

Arrays with 64 <= rows <= cols split their columns around a centre decoder;
every other array keeps one column span right of a decoder at the left edge
(V2.3.2, `interconnect.column_split`, shared by netlist and layout).

Use the project's `openyield` Conda environment. Generate a nominal mode-0
source deck, then set `DECK` to its `deck.sp`:

```bash
python main_sram.py simulate --rows 128 --cols 128 --operation 'read&write' \
  --variation-mode nominal --real-cell-mode 0 --period 30e-9 --no-run-xyce \
  --no-w-rc --output-dir outputs/layout/compact/source_128x128
python main_sram.py layout bank --deck "$DECK" \
  --output-dir outputs/layout/compact/bank_128x128
python main_sram.py layout bank --with-controller --deck "$DECK" \
  --output-dir outputs/layout/compact/macro_128x128
python main_sram.py layout verify-full --layout-dir outputs/layout/compact/macro_128x128 \
  --pdk-dir "$PDK_DIR" --output-dir outputs/layout/compact/macro_128x128_verify
python main_sram.py layout preview --layout-dir outputs/layout/compact/macro_128x128
```

To reproduce the V2.2.9 32×32 10T column-mux experiment, check out commit
4393cfa (V2.3.2 removed its `layout_sizing_lookup.json` and legacy interface),
generate its source with the compiler API. This example selects the 270 nm
mux and the recovery-before-capture controller at the 8 ns comparison clock.
It reproduced all 13,736 MOS device records in the extracted layout source.
The compiler selects the physically verified compact frame for this mux and
controller pair. The resulting 5,393.63 µm² macro passed 7.15 ns access tests.

```python
from sram_compiler.config_yaml.loader import load_config
from sram_compiler.experiments.simulation import build_testbench, write_deck

cfg = load_config(32, 32, 'TT')
cfg.global_config.sram_cell_type = 'SRAM_10T_CELL'
cfg.global_config.choose_columnmux = True
cfg.global_config.sizing = dict(
    mode='lookup', lookup='sram_compiler/sizing/layout_sizing_lookup.json',
    compact_control=True, access_speedup=True, recovery_overlap=False,
    replica=dict(cell_type='SRAM_6T_CELL'))
cfg.global_config.timing = dict(mode='fixed', t_period=8e-9)
cfg.sram_10t_cell.nmos_width.value = [287.5e-9, 135e-9, 135e-9]
cfg.column_mux.nmos_width.value = 270e-9
cfg.column_mux.pmos_width.value = 270e-9
bench = build_testbench(cfg, 'outputs/layout/compact/10t_mux32', variation_mode='nominal',
                        real_cell_mode=0, w_rc=False)
deck = write_deck(bench, 'read&write', 31, 31, 1, None)
```

Pass the resulting `outputs/layout/compact/10t_mux32/deck.sp` to
`layout bank --with-controller`, then `layout verify-full` as above.
The [matched-macro results](../../docs/design/timing/OVERLAPPED_RECOVERY_V2_3_0.md)
give the tested period and access conditions.

Output directories must be new. Generation requires KLayout; verification
requires installed Calibre and an external FreePDK45 kit at `PDK_DIR`.
Banks accept 8–512 rows in multiples of eight and 4–512 columns in multiples
of four (of 2N at N:1). Controller integration requires at least 16 rows. Automatic timing
retains the 512×256 envelope with at least 32 columns; 512×512 and narrower banks need an explicit diagnostic period.

Each half has its own 2250 nm column-pair periphery below it: three-row
write and read/mux/sense cells, followed by one-row mirrored precharge.
The right half owns the replica column; all RWL loads and source devices
are retained. The external-control bank uses M1–M6 and excludes TIME_CONTROL,
the RWL driver and output latch. `SEL0`/`SEL1` are bank inputs.

An N:1 source deck (`simulate --mux-ratio 4` or `8`) gives each data bit N
columns: N/2 column-pair slots share one sense amplifier, the bars
`SEL0`…`SEL<N-1>` run at distinct heights in each band, and the replica keeps
its full `COLUMNMUXN`. On an unsplit bank an N > 2 select bar crosses only the
last 1 µm of the controller channel (`SELECT_CROSSING`), and N > 2 controllers
start from a wider minimum frame. The built shapes, and those that do not route
yet, are in the [tracking-control record](../../docs/design/timing/TRACKING_CONTROL_V2_3_2.md)
(section 6.1). An opt-in `tracking_decode` (T4) source on an unsplit bank
draws its dummy decode trunks as M5 hairpins in the decoder's left pad; only
the 6T 512×32 and 32×32 macros are verified, and split banks raise (sections
6.2 and 8.5).

`--with-controller` includes those circuits and one data register per
physical column. TIME_CONTROL sits below the decoder, aligned with the
register-band bottoms. Large controllers use spare decoder rows; generation
widens them with a decoder left pad rather than a gap beside the decoder,
and picks the register gap and pad with the smallest estimated macro area
(registers abut the write band's VSS rail by default). The replica wordline
driver uses the decoder's empty top-band row when it fits. Controller
routing and input escapes reach M10; OUT/OUT_B leave right on M4 and supply
trunks reach top/bottom on M6, with extra supply pins from the grid (below). See the
[macro-density record](../../docs/design/layout/MACRO_DENSITY_V2_2_8.md).

Compact decoder leaves abut like implants; wide WL NAND drivers use fewer,
wider fingers at unchanged total W/L. From 256 rows the root predecode slice
shares the level-1 predecode column (4.12 µm narrower decoder). Minimum decoder-to-array well clearance
is 225 nm. The controller fit search uses the 100 nm routing grid, reserves
500 nm for escapes and keeps a 20.6 µm minimum frame (24.5 µm for the
overlapped-recovery controller, whose ~215 band cells at 16–32 rows did not
route in narrower frames). Integrated controllers
can require a larger right-side gap than the external-control bank. Self-timed
controllers keep their whole feedback graph in the band below the array (the
overlapped-recovery controller through 512 rows, the V2.2.9 controller
through 256 rows and at 512 rows up to 64 columns); spilled into the narrow
decoder lanes, their 64–256-row and narrow 512-row frames did not route.
Band logic cells keep 30 nm spacing, 80 nm in overlapped-recovery controllers
up to 256 rows and 130 nm at 16 rows. If a frame candidate still fails to
route, generation falls back to the next candidate by estimated area
(`FRAME_ATTEMPTS`).

Controller logic leaves are 55 nm narrower at unchanged source W/L and gate
pitch. Their compact DFFs shrink from 5.710 to 5.325 µm; data-column register
slots retain their geometry. Last-input escapes lift at the native pin
position before jogging onto the routing grid on M4. Smaller controller cells
do not necessarily reduce macro width when the decoder sets that width.

The [compact design record](../../docs/design/layout/COMPACT_CELL_V2_2_8.md)
contains cell rules, module responsibilities, current area measurements,
physical verification scope and limits. The five complete macros with the
supply grid pass DRC 0/LVS CORRECT with R+C+CC extraction at every size
(32–512). The post-layout record covers worst-PVT access
waveforms of the extracted macros without local mismatch; no operating point,
yield or release qualification is claimed.
A V2.2.9 size sweep builds and verifies 47 sizes per 6T controller (rows
16–512 by columns 4–512: every power-of-two class plus off-grid sizes such
as 24×12, 40×40, 136×68, 264×132 and 504×252). All 94 complete macros pass
DRC 0 / LVS CORRECT with R+C+CC extraction in their first routing attempt
([record](../../docs/data/LAYOUT_SIZE_SWEEP_V2_2_9.json)).

The latest [read/write periphery](../../docs/design/layout/PERIPHERY_HEIGHT_V2_2_8.md)
uses two write rows, one shared select-inverter output-bar level, and abutting
write/read VSS rails. Complete macros are 1.290 µm shorter. Controller frame
widening can offset the area saving; the linked record reports both bounds
and area. Decoder antenna taps are checked for well clearance before routing.

Alternative bank implementations and their CLI selectors have been removed:
`--data-path-only`, `--legacy-pitch`, `--controller-floorplan`,
`--controller-layout-dir`, and `layout controlled-bank`.

## Supply grid and post-layout verification

Complete macros end with an upper-metal supply grid
(`freepdk45/power_grid.py`), added after all routing: VDD straps on M8, VSS
straps on M9 (top VSS strap on M7) beside the right root trunks and the left
trunks and across the top, stacked onto the M6 trunks and both cores' M4
supply trunks; M3 ties from the decoder supply spines to the left core
trunks; direct bridges from every controller row rail to the left trunks;
extra via1/via2 cuts where decoder and controller rails meet their spines and
edge trunks; and two 480 nm M3 straps in the gap between the controller and
the right half, onto which every controller row rail exits through a via2
array. Supply pins sit at the bottom of the gap straps (M3) and at both ends
of the left straps (M8/M9). In the decoder, facing band VSS rails merge into
270 nm M1 buses, and the single rails at its top and bottom edges widen
under M2 buses joined to the VSS spine. Over each half-array an M4 VSS mesh
(a 140 nm strap at every fourth column centre, with a via3 on every M3 VSS
rail it crosses) ties the bitcell VSS rails together, which otherwise reach the
M4 trunk only at one end of the half-array; the straps stack to the top M7
VSS strap and, in the left half, to the left M9 VSS strap. Over each
half-array's bottom well-strap row a 500 nm M8 VDD strap, merged into the
half's vertical M8 VDD strap, stacks (M2–M8) onto the bitcells' VDD M2 lines
every fourth column: the strap row's 65 nm M1 VDD rail otherwise feeds the
whole half-array from its trunk end, and at 512×256 SS 0.9 V 125 °C the
far-end cells' supply sat at 0.79 V (`array_vdd_straps` in `layout.json`).
A 4-column array's halves are narrower than one stack pitch and keep the
trunk-end feed; there the left VSS strap moves inside the macro edge.
FakeRAM macros (V2.3.1) add a 1.4 µm M9 VSS bus per half over each
multi-cut VSS rail of the select-gated write slot (`write_vss_feeds` in the
bank's `layout.json`), stacked to the rail's M4 bar every eighth column; each
bus takes the nearest height whose M7–M9 pads clear the controller's M7
far-end returns at three quarters of its tap sites, keeps the M9 spacing
from every other M9 run, and its taps jog on M6 (`write_vss_buses`); where
an existing M9 VSS run spans the half within reach (the 10T peripheral
buses), the taps join it instead. Rails that already carry a 10T peripheral
bus are left out, and 4-column arrays keep the trunk-end feed. A bus that
cannot place three quarters of its taps is an error, not a skip; a half with
at most three tap groups (the 36-column class probes) takes the height with
the most clear sites and accepts one tap (`relaxed`), or keeps its trunk-end
feed when no height clears a site. 512-column FakeRAM
macros also strap each half's 140 nm M4 PRE bar with 800 nm of M6 stacked
down in every slot (`control_bar_straps`; where 10T peripheral-tap jogs cut
the strap, each gap is bridged by an M6 detour above the jogs; the left
half's 145 nm M6 channel crossing to the bar's trunk is strapped to 480 nm),
and their controller slices every
gate wider than 17 µm into parallel slices (`time_control.SLICE_CAP`): the
single 108 µm PRE final stage fed its middle fingers' gates through its own
comb and took 6 ns to turn the precharge off. The PRE straps also apply from
256 columns: the FakeRAM 32×256 FF −40 °C mixed case failed every left-half
restore with the bare bar (the w_en-edge dip through the channel crossing)
and passes with the straps; legacy macros are untouched. The slicing and the
decoder shunt below apply to the whole 512-column class (257–512 columns),
whose members share its controller drivers: the unshunted 32×260 member
already ran a 108 µm controller and 0.099 V on the unselected decoder outputs.
512-column FakeRAM macros also shunt every decoder band VSS rail across the
decoder's left pad (`decoder_vss_shunt`): the rails are M1 from the wordline
drivers at the decoder's right end to the spine at its left edge, and a
falling 512-column wordline lifted its band's rail through the 60 µm pad
(6T 32×512 FF −40 °C: unselected decoder outputs at 0.118 V after WL_EN,
first-read limit 0.1 VDD; extracted driver-to-gate transfer 55 Ω on the edge
rails, 111 Ω on the merged inner rails). M2 (inner rails; the edge rails keep
their bus), M3 and 800 nm M4 and M5 straps run over each rail across the pad,
stitched by rows of via1–via4, and each M5 strap crosses the left core VDD
trunk onto the left core M4 VSS trunk. A rail whose M5 strap misses the trunk
or covers less than three quarters of the pad is an error. With the shunt the
transfer falls to 13.5/20.4 Ω (6T) and 10.5/19.1 Ω (10T 32×512) and the same
6T first read holds the unselected outputs at 0.013 V. In the kit's
extracted netlist an NMOS bulk pin joins the rail nodes of its p-well through
sub-ohm resistors (57 µm apart in the decoder, up to 286 µm in the periphery
bands), so rail resistance inside a well is understated; the pad holds no
devices and extracts as metal.
FakeRAM macros (V2.3.2) feed the shared sense/precharge VDD rail from the M8
array VDD strap (`precharge_vdd_feed`). Without it, each slot pair's M1 rail
reached its M4 bar through one via1 + via2 (2 × 88 Ω). Post-layout, the
bitline restore then followed the sagging local VDD (6T 512×32 FF −40 °C:
0.82 V, τ ≈ 540 ps; pins to precharge sources 36.8 Ω).
- An M2 strip over the rail takes via1 cuts along it, and via2/via3 cuts up to
  the bar wherever M3 is free.
- At every array VDD stack site, an M6 drop joins the bar to the strap. Where
  the 256+-column M6 PRE strap crosses, the drop is an M5 line instead.
- 10T banks, which have no array VDD strap, get an M8 bus between the
  precharge band and the core. The bus spans the half's periphery and its
  vertical M8 VDD strap, with one drop per four columns.
- The feed runs after the write VSS buses and PRE straps. Too few cuts or
  drops is an error.

The pins-to-precharge resistance falls to 3.9 Ω (6T 32×32), 6.8 Ω (6T
512×32) and 6.07 Ω (10T 32×32). The 512×32 FF −40 °C restore margin goes from
−635 … −674 ps to +240 … +261 ps.
Rail and bus fills are drawn in 200 nm chunks; a remainder below 70 nm is drawn
only to extend a filled chunk (a lone remainder was a 5–65 nm sliver at
16×64–16×256).
Each shape is checked against existing metal and
cuts; blocked sites are skipped and counted in `layout.json` (`power_grid`).
The grid never moves the macro boundary. The controller keeps each enable
driver chain (`w_en`, `s_en`, `sa_iso`, precharge, `wl_en`) on its own band
rows, so no enable buffer shares a row rail with another.

Historical V2.2.8 post-layout transients at the worst global PVT corners
are recorded in the [post-layout record](../../docs/design/layout/POST_LAYOUT_V2_2_8.md).
The FreePDK45 xRC deck applies its via1/via2/contact resistance per cut area
(88–102 Ω per minimum cut) and has no resistance temperature coefficients;
that record states the resulting scope. Those runs use the layout clock
table `sram_compiler/sizing/layout_timing_lookup.json` (`--timing-lookup`;
64×64 at 12 ns) and feed every macro supply pin. 32×32 and 64×64 pass all
ten worst-PVT cases, and so does 128×128 with the array mesh; without it a
128×128 read at FF 1.1 V −40 °C flipped far-end cells. Those results apply to
the earlier controller. V2.2.9 uses the same extracted supply and cut-resistance
policy; its [area-constrained access record](../../docs/design/timing/ACCESS_SPEEDUP_AREA_V2_2_9.md)
contains the new 32×32 macro's waveform screen and labels larger-class clocks
as estimates. Its additional asynchronous-clear phase register is a physical
component; the five high-current groups retain separate rows. The characterized 32/64
controllers share low-current completion rows, and the 64×64 controller uses
locally wired M3/M4 delay chains with unchanged source devices. Identity-bound
frame recipes reproduce the four validated area envelopes; a changed controller
falls back to the general placement search.

## Small cells and component placement

The separate compact 10T array candidate has a
[transistor post-simulation record](../../docs/design/layout/COMPACT_10T_POSTSIM_V2_2_8.md)
covering access, control timing and extracted-RC supply disturbance. Completed
32×32 and 64×64 array cases preserve data but fail the strict transient
storage-voltage screen. Larger cases remain unqualified; the clocked bench
retains schematic peripherals.

`layout cells` is the first stage of the component-based FreePDK45 flow. It
reads a selected compiler subcircuit with its original ordered ports and
numeric W/L/NF, builds reusable small cells, then places and routes those cells
through their ports. Each small cell owns diffusion, body taps, contacts,
local M1/M2/M3 wiring and a physical pin/obstruction abstract. Adjacent fingers
share diffusion only when their geometry, body and connected terminal match.
No transistor is resized or refingered to meet a physical frame.

Column peripherals require the column axis and occupy exactly one **1365 nm**
core column. Precharge, sense and write-driver bitline access pins follow the
core's BL/BLB x coordinates; mirror their view with the corresponding array
column. Row logic uses a **three-row, 1200 nm** leaf frame, with explicit larger
row spans for component routing. Widths and origins use the core column grid;
row channels use the **400 nm** core row pitch. Wordline and decoder output
access points preserve the core wordline phase, `200 + row * 400` nm. The
electrical terminal map follows every physical transform.

Start with a small NAND2, then assemble its wordline driver from that NAND2
and an inverter using the same native nominal mode-0 `DECK`:

```bash
python main_sram.py layout cells --deck "$DECK" --axis row \
  --instance XWL_DRV_0/XPNAND2 --output-dir outputs/layout/cells/nand2
python main_sram.py layout cells --deck "$DECK" --axis row \
  --instance XWL_DRV_0 --output-dir outputs/layout/cells/wordline
python main_sram.py layout cells --deck "$DECK" --axis column \
  --instance XPRECHARGE_0 --output-dir outputs/layout/cells/precharge
python main_sram.py layout verify-full \
  --layout-dir outputs/layout/cells/wordline --pdk-dir "$PDK_DIR" \
  --output-dir outputs/layout/cells/wordline_verification
```

Other native column instances are `XSENSEAMP_0`, `XWRITEDRIVER_0` and
`XDIN_BUF_0`. Every output must be new. `cells/` contains independently
verifiable leaf GDS/schematic/abstract bundles; `library.json` catalogs them.
The root bundle contains the placed cell instances and their connections.
`attempt.json` preserves failed and interrupted builds. Geometry and library
entries stay `generated_unverified`; physical verification writes separate,
scope-specific receipts. Source, model/configuration provenance and generator
hashes are retained. Intentional passives and unsupported physical views fail
explicitly. A one-column composite reuses at most four upper-metal tracks;
disjoint vertical spans share a track while retaining mirrored edge clearance.

Standalone components have their own verification scope. Larger row spans
do not claim that cells abut a one-row array slice; bank and controller
integration are described below. Physical checks do not qualify a new RC/default
profile or establish waveform correctness. See the [compact bank record](../../docs/design/layout/COMPACT_CELL_V2_2_8.md)
for current bank geometry and verification limits.

## Standalone TIME_CONTROL and analysis tools

`layout time-control` generates the standalone source controller.
Every compiler-generated deck uses the compact FakeRAM controller and its
sizing lookup; explicit lookup and fixed-period arguments take precedence.
Direct component factories retain their legacy defaults.

`layout preview --layout-dir PATH` renders actual GDS routing, placement and
TIME_CONTROL views. `--region=X0,Y0,X1,Y1` (µm) and `--name FILE.png` select a
window. `layout driver-audit` measures metal loads and gate widths after
matching DRC/LVS/coupled-extraction receipts.

The retained `verify-full`, `reduce-rc`, `split-rc`, `compare-full`,
`compare-snm` and `waveform-metrics` commands support physical verification
and RC analysis. `layout --help` lists available commands. Compiler reference
RC under `config_yaml/rc_profiles/` retains its original scope and must not
be applied to newly generated compact geometry.
