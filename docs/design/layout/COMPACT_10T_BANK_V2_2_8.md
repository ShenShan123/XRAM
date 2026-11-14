# 10T SRAM with full peripherals

The bank flow accepts a native 10T full-mode source alongside its existing
6T source. The physical candidate uses the previously approved 287.5 nm PD
width; released sizing, timing tables, and simulation RC profiles are unchanged.

Two full-row data halves use the 2010 nm column and 940 nm row pitch. One
shared decoder uses eight-row bands at that pitch. Existing 2250 nm column-pair
peripherals retain their device geometry and sit at 4020 nm pair intervals.
Four staggered M4 tracks connect each pair to the array through M5. The array
lifts sit below the bottom strap to clear its full-width M3 VDD feed.

The complete macro includes the decoder, every wordline driver, precharge,
write drivers, input buffers, 2:1 column muxes, sense amplifiers, replica
column and loads, data registers, TIME_CONTROL, replica wordline driver,
and output latch. `SEL0` and `SEL1` remain external inputs as in the source.

The replica and dummy loads retain their native 6T topology and frozen sizes.
They occupy a separate upper band with their own well straps. This avoids
stretching 6T geometry onto the 10T grid, but adds height and routing. The
controller channel is also deliberately wider for the first integration.
This is not a density optimum or a timing-matched replica qualification.

## Generated 128×128 macro

The [GDS](../../../outputs/layout/compact_10t/full_peripherals/128x128/final/full_macro.gds),
[native preview](../../../outputs/layout/compact_10t/full_peripherals/128x128/final/layout.png),
[placement preview](../../../outputs/layout/compact_10t/full_peripherals/128x128/final/placement.png),
and [controller detail](../../../outputs/layout/compact_10t/full_peripherals/128x128/final/time_control.png)
are under ignored `outputs/`. The tracked
[evidence record](../../data/COMPACT_10T_BANK_V2_2_8.json) binds these artifacts by hash.

| Property | Result |
| --- | --- |
| Array | 128 rows × 128 columns; two 128×64 halves |
| Bounds | 303.0275 × 198.2 µm |
| Area | 60,060.0505 µm² |
| Source MOS | 176,100, including 163,840 data-cell MOS |
| Physical gate fingers | 181,839; source total W/L conserved |
| Controller | Included; no excluded source instances |
| Local metal width/spacing screen | Zero M1–M10 minimum-width or inter-polygon spacing violations |

The complete generator passed its controller-to-bank conductor check and
source-to-physical gate and terminal-inventory checks. A source-matched routed
controller was reused after checking identical interface/placement inputs
and exact fixed-obstacle XOR inside its frame. Bank access fixes lie outside
that frame; the complete assembly was rechecked and exported afterwards.
Both array interiors were retained during the final controller-boundary
conductor check. This does not make that check transistor-level LVS.

## Build

Use the `openyield` Conda environment and a nominal native 10T mode-0 source
with a 2:1 column mux. Its PD width must explicitly be 287.5 nm: the generator
rejects the released 287 nm cell rather than rounding it. The source must
contain the complete compiler peripheral hierarchy, not just `Xcore`.

```bash
python main_sram.py layout bank --with-controller \
  --deck outputs/layout/compact_10t/full_peripherals/128x128/candidate.sp \
  --output-dir outputs/layout/10t_complete_new
python main_sram.py layout preview --layout-dir outputs/layout/10t_complete_new
```

Output directories must be new. `full_macro.gds`, `source.sp`, and
`layout.json` bind the physical implementation to its source. The complete
manifest has `controller_layout: true` and no excluded source instances.
Without `--with-controller`, the bank interface leaves TIME_CONTROL, the
replica driver, and output latch external, exactly as for 6T.

The local source-generation scripts instantiate `Sram10TCore` with the
approved candidate sizes and bind it to the original nominal 6T macro's
peripheral connections. These are physical integration decks, not validated
simulation decks: old testbench probes and timing do not qualify the new core.
The exported layout `source.sp` contains the actual integrated hierarchy.

## Verification limits

The 16×4 bank's complete source inventory is conserved. Its MOS terminals
represented by metal pass a local conductor short/open screen, including the
bitline-to-supply strap regression. Diffusion-only terminals are outside this
screen. A separate M1–M6 minimum-width and inter-polygon spacing screen finds
zero violations on the revised 16×4 and 128×128 banks. The final complete
128×128 macro also passes the same scoped check through M10. This is a scoped
check, not full DRC. Every export checks physical gate count and summed gate area against
source W/L and checks that every MOS finger has its terminal records.

Seventeen existing focused 6T/10T tests and three new bank tests passed. An
initial broader 20-test invocation had one error because its historical
`bank_32x32/full_macro.gds` fixture is absent; that invocation did not pass.
A fresh 16×4 6T bank has zero polygon XOR against the pre-change generator on
every GDS layer.

Calibre DRC was attempted but could not acquire a DRC license. No DRC result
was produced, and LVS/extraction did not run. Earlier array-only DRC/LVS
receipts do not apply to this new bank. Full-macro read, write, hold, sense,
recovery, PVT, IR/EM, yield, and extracted timing validation have not run.
The candidate is not release-qualified.

The tracked case protocol is
[`v228_compact_10t_bank_cases.json`](../../../tests/spice/v228_compact_10t_bank_cases.json).
Local Python regression runners remain ignored under `tests/`; generated
layouts, previews, logs, and verification attempts remain under `outputs/`.
