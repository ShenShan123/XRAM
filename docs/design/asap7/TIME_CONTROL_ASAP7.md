# ASAP7 TIME_CONTROL and replica column (FreePDK45 → ASAP7 transfer, stage 5)

Stage 5 adds the self-timed access controller and the replica bit line it times from. The user chose the
compiler's V2.2.9 self-timed structure (an access completes on its own; recovery finishes before the next
capture; no overlapped recovery), input registration of cs/we/address/DIN (the output register is the slot's
DFF from stage 3b), and — for this stage — the controller as a verified library-cell netlist simulated on the
extracted core block, not yet as a layout. The replica row, the replica word-line slot in the decoder and the
32 × 32 core block (array, slots, decoder, replica, control-line risers) are laid out and verified.

It builds on the [column periphery](PERIPHERY_LAYOUT_ASAP7.md) and the [row decoder](ROW_DECODER_ASAP7.md).

## Replica row

A fixed-state 122 cell cannot be made by metal changes alone: between the cell's BL and VDD M1 lines there is
a 46.5 nm window (an 18 nm pad plus two 18 nm spacings needs 54), the two storage LISDs sit at the 27 nm
tip-to-tip limit, and any horizontal LIG tie contacts the second inverter gate. The replica is therefore a
periphery row (the 270 nm standard template, as the driver strip and the column slot) placed above the array
(`sram_compiler/layout/asap7/replica.py`), one 108 nm cell per word line:

| | |
|---|---|
| Cell | VSS (x = 0) · gate 27 · MID (x = 54) · gate 81 = G · RBL (x = 108): a 2-fin pull-down in series with a 2-fin pass device on RBL, the read path of a 122 cell storing 0 (the compiler's replica cell). Odd cells are x-mirrored so RBL and VSS columns are shared and the active is continuous. |
| Active / passive | the pull-down gate is tied to VDD (active, the K rightmost cells = the far end of RBL) or to VSS (passive: an off stack, the leakage of an unselected cell storing 0) |
| RWL | an M2 line on T3 over **every** cell's pass gate, so it carries a real word line's gate load; fed at x = 108 n + 54 from a 33rd driver slot through the right tap column, observed at its far (left) end at x = −60, where an M3 stub rises to the controller |
| RBL / RBLB | RBL on the low M2 track (EXIT_M2, 39–57 nm; the BL track would collide with the gate pad), RBLB on the BLB track; at the row's left end RBL jogs onto the BL track inside a filler and a 6-fin precharge cell (the column slot's) precharges both |
| Row | bottom rail at array y + 67.5 (fins stay on the 27 nm grid), one-row end cells with taps, the array's VSS M2 lines landing on its rail, rail GCUTs joined and gate lines filled across the array band |

The 32-cell row over a 32 × 2 array passes flat DRC 0 / LVS CORRECT and extracts: RBL 1.5 fF, RWL 3.2 fF
(32 pass-gate loads). Lessons: the device order in a series stack must match the CDL (LVS flagged the swapped
order as 56- against 64-fin property errors); M2 tips need 31 nm; a one-row strip takes a one-row end cell.

## Replica word-line slot

`rowperi.place_strip(replica=True)` adds a 33rd driver slot after the last word line and
`make_decoder(replica=True)` its NAND3x1 with A and B tied to the VDD rail (T4 jogs into a filler on the right
and the 54 nm gap on the left, M1 verticals flush with the rail; TIEHIx1 cells carry their own M2 and a T3 jog
crosses the Y pad on T2, so neither works). The 32-row block with the replica slot passes flat DRC 0 / LVS
CORRECT.

## Controller

`sram_compiler/layout/asap7/control.py` emits the controller as asap7sc7p5t_28 library-cell instances (CDL);
`ControlConfig` holds the delay-chain stage counts, which are the tuning parameters.

| Signal | Cells | Function |
|---|---|---|
| CS, WE, AD0–4, DQ0–15 | DFFHQNx1 (QN = !D) + INVx1 | capture on the rising clock |
| SEL0 / SEL1 | DFFHQNx1 on A5, BUFx4 | column select (static per access) |
| PH | DFFASRHQNx1, D = CSB, SETn = !DONE | the access phase: opens at the capture of a selected cycle, closes asynchronously at completion |
| PREB | BUFx12f(PH) | precharge off during the phase (19 fF line) |
| REQ | AND2(PH, PRE_FAR delayed 2 × BUFx2) | the request waits for the far PRE observed off |
| WEN | AND3(WE, REQ, !WR_OFF) → BUFx6f | write drivers on from far PRE off until the write word line is observed off |
| WLEN | AND3(REQ, !WE ∨ WEN_FAR delayed 2, !(RD_HELD ∨ WR_HELD)) → BUFx2 | the word-line enable; a write's waits for the far WEN (the 30 ps lead) |
| RBL_DLY | INVx2(RBL) + 2 × BUFx2 | the sense trigger |
| RD_HELD | NOR2 latch: set AND3(RBL_DLY, REQ, !WE), reset !PH | ends the read word line, isolates (ISO = WE_ACC ∨ RD_HELD → BUFx6f) |
| SAEN | AND3(RD_HELD, RWL_OFF, !RD_END) → BUFx8 | fires after the far replica word line is observed off (the compiler's rule: no read word line with s_en) |
| RD_END | NOR2 latch: set SEN_FAR delayed 2 × BUFx2, reset !PH | ends SAEN (its width = the far SAEN observed plus two stages; one stage gave 33 ps at FF and the slot DFF missed the capture) |
| WR_HELD | NOR2 latch: set AND2(RWL_FAR delayed 4 × BUFx2, WE_ACC), reset !PH | the write timer, started at the far replica word line |
| WR_OFF | AND2(WR_HELD, RWL_OFF) | releases WEN once the word line is observed off |
| DONE | OR2(AND3(RD_END, !SEN_FAR settled, RWL_OFF), AND2(WR_OFF, !WEN_FAR settled)) → INVx1 → SETn | completion; the far SAEN / WEN observations settle through 2 × BUFx2 first |

100 cells (24 DFFHQNx1, 1 DFFASRHQNx1, 7 NOR2x1, 5 AND2x2, 5 AND3x1, 3 OR2x2, 18 BUFx2, 29 INVx1, 1 INVx2, the
output buffers BUFx12f / BUFx8 / 2 BUFx6f / 2 BUFx4, one TIEHIx1 for the phase flop's RESETn). The replica detector is an INVx2 on RBL; the active cell count
K and the RBL chain length set the trigger.

### Simulation harness

`dev/asap7/ctrlsim.py` drives the controller netlist (library CDL) against an extracted block, FineSim, seven
PVT points. Sequence (one access per clock): idle, W0(31), R(31), R(30), W1(31), R(31), R(31), idle; the far
cell of word line 31 in column 0 is weakened by 3σ; inputs change on the falling edge. Pass rules: every
write flips the cell within its cycle; every read's rd0 holds the data 50–120 ps after the next rising edge;
every bit line of pair 0 is ≥ 0.95 VDD at every rising edge; PRE turns on only when the far word line, far
SAEN and far WEN are below 0.1 VDD; SAEN never overlaps WEN; unselected word lines < 0.1 VDD; every other cell
keeps its state. The far-end observers are the extracted nets at slot 15 and the leftmost replica cell, exposed
as ports of the extracted block (a hierarchical node cannot be a source terminal in FineSim).

### Results on the extracted column stack (array + 16 slots; schematic decoder and replica with extracted wire C)

All seven PVT points pass at an 800 ps clock with the final stage counts (PRE-off 2, WEN lead 2, RBL 2, SAEN 1,
write 4, RWL-off 1, far-off 2, SAEN 1 at the time of this run; the final SAEN 2 adds about 12 ps to the SAEN
width and the access). Two earlier settings failed only the strict PRE-on ordering at FF/−40 °C on the far WEN
tail (by 20 mV with no settle stage, by 2 mV with one). Times are from the rising clock edge (ps);
the read row is R(31) = 0, the write row W(31) = 0:

| PVT | PRE off | read WL far 50 % | RBL trip | far SAEN | PRE on (read) | far WEN (write) | write WL far | PRE on (write) |
|---|---|---|---|---|---|---|---|---|
| TT/25/0.70 | 48 | 153–283 | 158 | 343–417 | 493 | 132–422 | 238–362 | 496 |
| SS/-40/0.63 | 62 | 199–366 | 207 | 433–532 | 633 | 165–536 | 303–462 | 633 |
| SS/125/0.63 | 69 | 217–404 | 227 | 482–580 | 688 | 183–590 | 332–508 | 694 |
| FF/-40/0.77 | 36 | 115–211 | 117 | 261–320 | 379 | 104–325 | 185–276 | 383 |
| FF/125/0.77 | 41 | 132–243 | 135 | 299–361 | 432 | 118–370 | 208–314 | 436 |
| SF/-40/0.63 | 55 | 176–321 | 184 | 382–473 | 562 | 146–477 | 273–410 | 564 |
| FS/125/0.63 | 63 | 193–360 | 198 | 438–522 | 619 | 166–528 | 296–454 | 622 |

The replica trips 5–10 ps after the far word line rises (K = 4 cells on a 1.5 fF line); the read word-line
width is the read_done → WLEN → far word line path. SAEN follows the far replica word line observed off
(≈ 60 ps after the word line falls). The split at the sense input when SAEN rises is 240–630 mV, well above the
100 mV rule, which says the read is longer than the bit line needs.

Minimum clock (the sweep passes every rule, 50 ps steps; the limit is the restore after PRE turns on):

| PVT | TT/25 | SS/−40 | SS/125 | FF/−40 | FF/125 | SF/−40 | FS/125 |
|---|---|---|---|---|---|---|---|
| min clock, ps | 550 | 700 | 800 | 450 | 500 | 650 | 700 |
| fails at | 500 not run | 650 | 760 | — | — | — | — |


### Results on the extracted core block

The same controller (final stage counts: PRE-off 2, WEN lead 2, RBL 2, SAEN 4, write 4, RWL-off 1, far-off 2)
on the extracted core block (array, slots, decoder with the replica slot, replica row, risers), 900 ps clock;
SS/125 °C fails only the 0.95 VDD restore after a write there (0.590 V = 0.937 VDD with 127 ps of precharge) and
passes at 1000 ps. Times from the rising edge (ps); the read row is R(31) = 0, the write row W(31) = 0; the last
two columns are the sense-input split when SAEN rises and the worst bit-line level at the next edge after the
write:

| PVT | verdict | PRE off | read WL far | far SAEN | PRE on (read) | far WEN | write WL far | PRE on (write) | split, mV | restore, V |
|---|---|---|---|---|---|---|---|---|---|---|
| TT/25/0.70 | pass | 46 | 189–375 | 415–483 | 562 | 107–472 | 253–426 | 550 | 625 | 0.700 |
| SS/−40/0.63 | pass | 59 | 245–484 | 538–630 | 733 | 142–614 | 333–553 | 717 | 390 | 0.627 |
| SS/125/0.63 | fail: restore | 66 | 260–519 | 577–678 | 791 | 159–662 | 355–595 | 773 | 452 | 0.590 |
| FF/−40/0.77 | pass | 34 | 146–290 | 320–370 | 430 | 79–362 | 193–328 | 421 | 760 | 0.770 |
| FF/125/0.77 | pass | 39 | 163–325 | 359–417 | 486 | 91–407 | 215–368 | 478 | 731 | 0.770 |
| SF/−40/0.63 | pass | 53 | 217–428 | 476–558 | 651 | 124–542 | 294–488 | 633 | 343 | 0.630 |
| FS/125/0.63 | pass | 60 | 233–465 | 517–603 | 704 | 140–591 | 314–530 | 690 | 590 | 0.628 |
| SS/125/0.63 at 1000 ps | pass | 67 | 262–521 | 579–679 | 793 | 159–663 | 355–595 | 773 | 452 | 0.628 |

Against the column-stack run the real decoder adds 35–45 ps to the word line (`WLEN` → `WLEN_BB` → `WLEN_B` →
NAND3 → driver → far cell), and every access is correspondingly later. The SAEN width took two iterations:
with one stage the far SAEN pulse was 33 ps and the slot's output DFF never captured at FF (its D needs the
sense amp resolved plus setup, about 45 ps inside the pulse); two stages gave 39 ps and still missed at
FF/−40 °C; four stages give 50 ps at FF/−40 °C, 68 ps at TT and 101 ps at SS/125 °C. The read access (far SAEN
fall) is 370–680 ps; the cycle floor is PRE-on plus the restore: about 620 ps at TT, 900 ps at SS/−40 °C and
between 900 and 1000 ps at SS/125 °C — 1.5–1.7× the stage-4 class budget, the cost of observing every far end
before the next step (word line off before SAEN, SAEN off before PRE, far enables settled) in a controller
whose own wires are not yet laid out.

## Core block

`sram_compiler/layout/asap7/core.py` assembles the 32 × 32 array, the 16 column slots with the bridge, the
driver strip and decoder with the replica slot, the replica row with its precharge, and M3 risers for every
control line (PREB ×3, SAEN, ISO, WEN, SEL0, SEL1, RWL far) up to `CTRL_Y`, where the controller rows will
sit. One fin grating covers the block (every sub-block's fins sit on the 27 nm grid); gate lines are filled
between the decoder's left extension and the slot column, across the bridge gap, and between the slot column
top and the replica precharge.

The block passes flat DRC 0 / LVS CORRECT (`VIRTUAL CONNECT VDD VSS PREB`) and extracts with xACT (R + C +
coupling). Extent: x −4752..3726 nm (slots to the decoder's right edge), y −4387.5 (decoder bottom) to 9517.5
(`CTRL_Y`, the controller rows' baseline); the array itself is 3456 × 8640 nm. What the first passes taught:
every sub-block's own fin grating is fine for its own check, but together they fail FIN.S.1 (fin ends must be
flush) until one grating covers the block; collinear gate pieces (a decoder row below, a slot or filler above)
must be joined by gate fill across the gap (GATE.AUX.2, GATE.S.1), including through the bit-line bridge gap;
the array's internal word-line and bit-line labels become ports of the layout, so the CDL lists them too.

## Deviations and limits

- The controller exists as a verified netlist; its placement, routing, the 16-bit data bus down the slot
  column, the address/WLEN bus to the decoder and the macro pins are a later stage (user decision).
- The replica cell is a periphery-row stack, not a modified array cell; its RWL has the gate load of a real
  word line but not its exact wire geometry (it runs through the right tap column).
- The replica trips within ~10 ps of the word-line rise (K = 4 cells on a 1.5 fF line); the read word-line
  width is set by the read_done → WLEN → far word line path (~100 ps), not by the replica. A smaller K and a
  shorter chain would be measured once the controller is laid out (its own wire delays then count).
- Pass rules are the strict 0.1 VDD levels; the compiler's contract pass uses the 0.2 VDD device-off level.
- Single 32 × 32 class; no address or data hold latches (the clock period covers recovery).

## Evidence

[ASAP7_TIME_CONTROL.json](../../data/ASAP7_TIME_CONTROL.json) (`dev/asap7/ctrl_evidence.py`). Tools:
`dev/asap7/{replprobe,coreprobe,ctrlsim}.py`; outputs under the ignored `outputs/asap7/control/`.
