# V2.3.0 macro area and controller comparison

The 6T comparison uses the original V2.2.9 completion macros and the measured
overlap controller on `main`. The 10T comparison uses the historical
completion-controlled layout and the V2.3.0 diagnostic overlap layout at each
size. Both 10T layouts use a 287.5 nm pull-down, a 6T replica column, a 2:1
column mux and native 10T data cells. The controller is the same Python
generator for both bitcells. Its decoder-register count depends on the address
width. Its delay-chain lengths depend on the frozen sizing profile.

| Cell | Shape | Completion area (µm²) | Overlap area (µm²) | Change | Completion controller MOS | Overlap controller MOS |
|---|---|---:|---:|---:|---:|---:|
| 6T | 32×32 | 2,216.93 | 2,295.25 | +3.53% | 1,364 | 1,434 |
| 6T | 64×64 | 5,105.64 | 5,081.58 | −0.47% | 2,270 | 2,332 |
| 6T | 128×128 | 13,782.03 | 14,157.62 | +2.73% | 4,044 | 4,058 |
| 6T | 256×256 | 43,857.04 | 44,630.51 | +1.76% | 7,670 | 7,532 |
| 6T | 512×256 | 81,750.61 | 88,502.17 | +8.26% | 10,204 | 9,930 |
| 10T | 32×32 | 5,159.37 | 5,927.90 (initial wide frame) | +14.90% | 1,364 | 1,450 |
| 10T | 64×64 | 14,543.79 | 14,543.79 | 0.00% | 2,270 | 2,364 |
| 10T | 128×128 | 44,240.19 | 44,343.44 | +0.23% | 4,044 | 4,122 |
| 10T | 256×256 | 156,803.61 | 155,880.05 | −0.59% | 7,670 | 7,708 |
| 10T | 512×512 | 575,840.36 | 596,039.04 | +3.51% | 16,844 | 16,930 |

Each value includes both cell arrays, peripheral devices, decoder, controller,
registers and the supply grid. Calibre reports zero DRC violations, correct LVS
and distributed R+C+coupling extraction for all 20 macros. The audit reads
the full GDS bounding box, hashes the GDS and LVS source, and checks the
matching Calibre receipt. Controller MOS count is the number of distinct
source transistors under `XTIME_CONTROL` after expanding the physical
inventory. The machine-readable record also gives the total macro source MOS,
physical gate count, cell inventory and extraction identity. The archived
512×512 10T completion macro extends the historical four-size area table.
The 512×512 pair is an archived physical comparison. The largest active 10T
transient target is 512×256.
[Physical comparison receipt](../../data/V2_3_0_PHYSICAL_COMPARISON.json)

The overlap implementation uses 17 NAND2, 23 NOR2 and 11 NAND3 cells in
each of the 6T and 10T layouts above. The completion implementation for 10T
uses 15 NAND2, 12 NOR2 and 6 NAND3 cells. DFF counts match across the two
controllers at each shape. Sharing the overlap controller adds no
bitcell-specific logic. Selecting it in place of completion changes the gate
graph and increases 10T controller MOS count by 38–94. The wide 32×32
diagnostic is also the largest relative area increase. A speed claim needs an
extracted access test at the proposed period on the same geometry.
[6T overlap measurements](../timing/OVERLAPPED_RECOVERY_V2_2_9.md) ·
[10T timing evaluation](../timing/OVERLAPPED_RECOVERY_V2_3_0.md)

## Bitcell VDD feed experiment

The wide-frame 10T macros draw two M8 VDD straps across the data arrays.
The stack locations inherited from the 6T cell use two M2 lines offset by
92.5 nm from the column centre. The 10T cell has one central M2 VDD line
and a horizontal M3 feed 145 nm above the bottom of its well strap.
Calibre manifests for all five 10T sizes record zero cell-to-M8 stacks.
Their original VDD trunk connections still supply the arrays.

A 32×32 metal-only trial connected that M3 rail to M8 every fourth column.
The eight added stacks preserve the 5,927.90 µm² outline and source MOS
inventory. The new extraction passes DRC and LVS. With the physical VDD pins
fed, DC driving-point resistance at the left pull-up source of the middle-row,
column-zero cell fell from 242.67 Ω to 203.60 Ω. All twelve sampled endpoints
improved. Simultaneous writes also draw current from the separate DIN and
write-driver supply rails. Clock qualification uses
complete access waveforms on the selected layout.

## Smaller frame for the 32×32 10T overlap controller

With the same frozen source, reducing the controller frame from 35.6 to
25.7 µm wide reduces the full macro from 5,927.90 to **5,393.75 µm²**.
This is 4.54% above the historical 10T completion macro. The decoder pad is
3.4 µm, the register gap is zero, and the extra clearance beside the controller
is 2.2 µm. Both frames contain 13,814 source MOS and 14,307 physical gates.
Calibre DRC, LVS and distributed R+C+coupling extraction passed on the smaller
layout.

At SF, 0.9 V and −40 °C, the large frame missed the 1.5× decoder-setup
reserve by 1.42 ps at a 6.65 ns period. The compact frame passes all 13,198
functional waveform checks and has 50.98 ps of reserve at that same period and
4.20 ns read deadline. The decoder settles after 281.56 ps on the compact
layout, down from 297.73 ps on the large one.

At SS, 0.9 V and 125 °C, the compact frame passes 24,929 checks at 6.65 ns
with the same 4.20 ns read deadline. Two writes followed by six alternating
reads passed the independent same-row admission-lag check. The compiler
selects this frame by the generated 32×32 overlap-controller identity. The
normal layout command regenerated the same source, pins and all 28 GDS layers
with zero polygon XOR. The nominal eight-access 20 ns pilot also passed.

## Distributed supplies for the 128×128 10T write periphery

On the original 128×128 overlap macro, concurrent writes pulled DIN buffer
outputs below the 0.9 V limit at columns 0–31. The minimum was 0.85139 V at
column 1. Six peripheral supply buses now connect the three left-hand M4
VDD rails and three M4 VSS rails to their upper-metal supply spines. Each
rail has one tap per four columns, for 96 stacks total. The controller,
bitcell supply grid and 44,343.44 µm² macro outline match the original.

With all physical supply pins fed, the extracted resistance at the column-zero
DIN output inverter drops from 376.16 to 199.79 Ω at its VDD source and from
373.85 to 185.37 Ω at its VSS source. The new Calibre run reports DRC 0, LVS
CORRECT and distributed R+C+coupling extraction. In a matched TT, 1 V, 25 °C
FineSim replay at 30 ns, DIN0 remains at or above 0.98317 V while the first
write wordline conducts. The minimum across all 128 columns is 0.92698 V at
column 87 on the right half. The sampled conducting window runs from 9.240
to 9.935 ns. The full eight-access replay passed all 40,943 waveform checks.
At 13 ns the same extracted layout passed the SS-hot six-read stream
(43,729 checks and the admission-lag check) and FF-cold first read (23,134
checks and 78.83 ps of decoder-setup reserve).

The compiler applies these buses to the measured bank and controller
identities. Regeneration reproduced all polygons, labels and placements in
the 112 GDS hierarchy cells used for extraction. A freshly generated 6T
16×4 overlap macro retained all polygons,
labels and placements from the V2.2.9 layout on `main`.
[Physical identities and measured resistances](../../data/V2_3_0_PHYSICAL_COMPARISON.json)

At the shorter 11.20 ns clock, the SF-cold first-read sequence missed
the subsequent write’s 1.5× completion reserve by 60.70 ps. A new 128×128
trial moves two loaded inverter stages from the restore delay (12→10)
into the write delay (4→6). Both generated macros contain 4,122 controller
MOS and 181,191 physical gates overall. The eight devices added to the
write chain match the eight removed from restore in model, dimensions and
finger count. The 44,343.44 µm² outline, macro pins, decoder frame and six
peripheral supply buses also match. The rebuilt candidate passes DRC, LVS
and distributed R+C+coupling extraction. Its SF-cold first-read sequence
improved the write reserve to −52.92 ps, still below zero. A second
extracted trial transfers four stages (16 MOS) between the same guards.
The eight-stage write and restore delays retain the same device counts
and 44,343.44 µm² footprint.

A separate metal trial retains the original four write and twelve restore
stages. With only the left peripheral feeds, BLB1 was at 0.0354 V when
the far wordline reached 0.9 VDD at SF-cold. BLB65, its equivalent net in
the right half, was still at 0.4140 V. At the far bitcell terminal the
same two bitlines measured 0.0332 and 0.4296 V. The added 96 right-hand taps reduce
the column-65 write-driver M12 ground diffusion’s driving-point resistance
from 390.74 to 194.49 Ω. Under a uniform total pull-down current, its
ground drop per mA falls from 58.21 to 5.00 mV. Source, footprint, pins
and every left-side polygon match the original. The trial passed DRC,
LVS and distributed R+C+coupling extraction.
[Matched bitline and supply measurements](../../data/V2_3_0_PHYSICAL_COMPARISON.json)

## Faster 6T clocks

The 16×4 macro runs at 5.75 ns (173.91 MHz), up from 6.60 ns (151.52 MHz).
It uses the same 1,886 source transistors and 1,010.57 µm² outline.

The optional six-stage restore path runs at 6.50 ns (153.85 MHz), compared
with 6.60 ns (151.52 MHz) on the eight-stage `main` macro. It removes two
inverter stages and their loads. The controller drops from 1,434 source MOS
to 1,426, and the entire macro drops from 9,702 to 9,694. A 0.5 µm wider
controller frame keeps the design routable. Macro height stays at 34.015 µm
and the GDS area rises from 2,295.25 to 2,312.25 µm² (+0.74%). Calibre DRC,
LVS and distributed R+C+coupling extraction passed. All 17 extracted FineSim
cases passed at the proposed clock.

At 128×256 the measured period falls from 14.75 to 14.00 ns (71.43 MHz,
+5.36%). Both layouts use the same 216,700 source transistors and occupy
25,681.43 µm². Regeneration matched all 28 polygon layers and all 175,112
labels.
[6T timing and waveform evidence](../timing/EXACT_6T_CLOCKS_V2_3_0.md)

## Both 256×256 10T peripheral supply feeds

The 256×256 complete macro uses six peripheral rail taps per group of four
columns in each half-array. The 384 stacks join M4 VDD/VSS rails to the
existing M8/M9 grid. Three right-hand buses use an M6 jog to clear M7 output
routes. The source retains all 679,390 MOS, and the macro still occupies
155,880.05 µm². Calibre DRC, LVS and distributed R+C+coupling extraction
passed on the two-sided candidate. The normal generator reproduced all
polygons, placements and labels in its 117 GDS hierarchy cells.

With all macro supply pins fed, the column-zero DIN output-inverter sources
measure 217.33 Ω to VDD and 190.07 Ω to VSS, compared with 568.94 Ω and
565.76 Ω before the change. The right-hand column 191 improves from
290.53/311.62 Ω to 203.18/198.81 Ω (VDD/VSS).

At TT, 1 V and 25 °C, the original 60 ns diagnostic clock produced a
first-write DIN minimum of 0.43405 V and missed the 1.5× write-completion
reserve by 917.78 ps. At 23.7 ns, 118 of the 256 written cells still held
the wrong polarity. With the two-sided
grid at 20 ns, the lowest DIN was 0.97811 V while either selected WL tap
exceeded 0.2 VDD. At 12.2 ns, after both wordlines had fallen, all 256 cells
held the requested one. The lowest Q was 0.97911 V and the highest QB was
0.00036 V. At 15.5 ns all 256 cells still met the same rail limits. The
last Q/QB to enter its rail band was column 1 Q at 10.10537 ns.
The resulting write-completion reserve was +1,765.13 ps. The timing record carries the full access-sequence and corner verdicts.
[Physical identities, raw-edge measurements and supply resistances](../../data/V2_3_0_PHYSICAL_COMPARISON.json)

The original TT first read returned 0.99998 V on the selected output, even
though 59 of the 128 sense groups missed the signed 0.42 V margin. With
the peripheral feeds, every sense group resolved its data. The minimum
signed differential was +0.87111 V and the worst 1.5× read-completion
reserve was +273.89 ps. OUT reached 0.99993 V at the 10 ns read deadline.

At FF, 1.1 V and 125 °C, the 22 ns first write reached every intended
polarity but missed its 1.5× rail-settlement reserve by 1,076.06 ps.
The minimum DIN during write was 1.073 V. At 14 ns, 151 of the 256 high
storage nodes on the written row still lay below 0.99 V. The five sampled
unselected rows also had 151–153 high nodes below that limit, with their
low nodes below 0.006 V. On quiet row 128, high storage voltage rose from
0.95864 V at column 0 to 1.09305 V at column 127, then from 0.96142 V at
column 128 to 1.09257 V at column 255. This gradient follows the two
end-fed cell-supply rails. All 510 unselected WL taps stayed below 0.0421 V
during the write. At 14 ns the quiet row 128 and written row 255 high levels
agreed within 2.07 mV across every column. A second trial connects the bitcell M3 VDD rail
to M8 every fourth column and retains the two-sided peripheral buses. Its
64 added stacks fit in the same 155,880.05 µm² outline with 679,390 source
MOS. The revised macro passed DRC, LVS and distributed R+C+coupling
extraction. In a DC network calculation with total current distributed
uniformly across the data-cell pull-ups, the row-128 voltage difference
between columns 0 and 127 fell from 113.96 to 9.62 mV per mA of total
cell current (−91.56%). The FF-hot transient replay measures the actual
cell rails at the same data pattern and clock.

## 512×256 10T combined supply-grid candidate

The rectangular macro uses the distributed peripheral supply buses together
with M3-to-M8 bitcell VDD taps. Its 384 peripheral taps cover both sides and
its 64 bitcell taps contact each half-array every fourth column. The upper
right VDD bus sits 2.60 µm above its M4 rail to clear the M7 output signals.
The upper right VSS bus uses a 3.235 µm Y coordinate.

The original and reinforced layouts have the same LVS source, 1,344,652
source MOS and a 312,326.19 µm² GDS outline. The combined layout passed
Calibre DRC, LVS and distributed R+C+coupling extraction. Reconstructing
the added metal against the original GDS matched all 119 hierarchy cells,
labels and placements in the extracted candidate. The transient campaign
uses this exact extraction.
[Physical receipt and contact locations](../../data/V2_3_0_PHYSICAL_COMPARISON.json)
