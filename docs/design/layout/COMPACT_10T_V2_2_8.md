# FreePDK45 10T array candidate

This is the initial candidate snapshot. The subsequent
[multi-size and parasitic study](COMPACT_10T_MULTISIZE_V2_2_8.md) records the
current two-edge VDD feed, central wordline access, and electrical diagnostics.
The geometry receipts and limitations below describe the earlier snapshot.

The new `layout array-10t` path implements OpenYield's native 10T topology in
a **2010 nm column × 940 nm row** cell. A 128×128 array is split into two
full-row 128×64 halves, each with a data-frame aspect ratio of **1.069**.
It is an array-only candidate with external wordline and bitline access.
The existing 6T `layout bank` path is unchanged; decoder, replica, column
periphery and controller integration are not part of this 10T result.

## Geometry and visual review

| View | Measured dimensions | Area or aspect |
| --- | --- | --- |
| 10T abutment frame | 2.010 × 0.940 µm | 1.8894 µm² |
| 128×64 data frame | 128.640 × 120.320 µm | width/height 1.06915 |
| Half including straps and supply trunk | 129.110 × 121.240 µm | width/height 1.06491 |
| Complete 128×128 array bounds | 259.760 × 121.240 µm | two halves and 2.010 µm routing channel |

The generated [bitcell PNG](../../../outputs/layout/compact_10t/final/bitcell.png),
[half-array PNG](../../../outputs/layout/compact_10t/final/half_array.png) and
[array PNG](../../../outputs/layout/compact_10t/final/array.png) were reviewed
at equal x/y scale. These generated files live in ignored `outputs/`.

The design follows the existing 6T style: point symmetry, alternating row
and column mirrors, shared boundary contacts, a central n-well, vertical M2
bitlines and horizontal M3 wordlines. Each side shares one diffusion strip
across access/PD1/PD2. Both serial pull-downs remain separate transistors;
each feedback transistor retains its own storage-node gate connection.
M4 local routes carry those feedback connections without crossing storage
nodes on the same conductor.

The halves look nearly square and have no empty padding rows or gaps between
data cells. Straps occupy only the top and bottom edges. The central channel
contains wordline and supply connections, not a placeholder decoder. The
external supply trunks and edge overhangs are included in the measured GDS
bounds, rather than hidden by the frame dimensions.

This meets the requested shape and regular-tiling target; minimum possible
cell area is not established. There was no prior 10T physical generator to
measure a reduction against. This candidate is about 4.25 times the area of
the existing 1125×395 nm 6T frame, with four additional devices, wider serial
pull-downs and more local routing. It must not be described as smaller than
the 6T cell or as a qualified density optimum.

## Source and reference

The user-supplied TSMC28 GDS was inspected locally with KLayout. Its SHA-256
is `4e3d8f429769859e34e3e4f6582d32e761619d851e4c43845bf952a0f1ef4c03`;
the top is `TSDN28HPCPA512X32M4MWBASO`, with bounds 64.485×240.600 µm.
The repeated `SDMWBASO200W20_032_MG_DP_d389_v1d0_half` view and hierarchy
informed the shared-diffusion and repeated-cell organization. No TSMC shapes,
rules, connectivity extraction or process qualification are imported into
OpenYield. The local inspection is under
`outputs/layout/compact_10t/reference/`.

The released 10T PD width is 287 nm, which cannot be drawn exactly on the
FreePDK45 2.5 nm grid. The user authorized **287.5 nm (+0.1742%) in a separate
physical candidate**. PU remains 90 nm; PG and FD remain 135 nm; L remains
50 nm; all MOS use one finger and their native VTG models. Released YAML,
sizing tables, timing tables, and simulation RC profiles are unchanged.
The generator rejects a 287 nm source instead of silently rounding it.

`compact_10t.py` checks the ten native device names, all terminal nets,
model, W/L and finger count before drawing. `array_10t.py` checks the full
array's ordered ports and every cell's row/column mapping. Missing,
duplicated, nonuniform, equivalent-mode or rewired cells fail explicitly.
The source netlist is emitted from the selected native core component.

## Physical evidence and limits

The [case protocol](../../../tests/spice/v228_compact_10t_cases.json) and
[evidence record](../../data/COMPACT_10T_V2_2_8.json) bind sources, GDS files,
Calibre receipts and PNGs by hash.

| Scope | MOS count | DRC | LVS | Extraction |
| --- | ---: | --- | --- | --- |
| Mirrored development 2×2 coupon | 40 | 0 | CORRECT | not run |
| 8×4 split array | 320 | 0 | CORRECT | distributed R+C+CC |
| 128×64 exported half | 81,920 | 0 | CORRECT | not run |
| 128×128 split array | 163,840 | 0 | CORRECT | not run |

The bare bitcell depends on parent well straps; it is verified in the
mirrored coupon and arrays, not claimed as an independently body-tied cell.
Exact gate-region dimensions and counts are checked separately from LVS's
property tolerance. The 20 runnable local checks pass with no skips,
including eight 10T tests, the existing 6T cell tests, bank CLI compatibility,
and a fresh asymmetric 6T bank build. An initial broader run encountered two
unavailable historical fixture checks (`CompactBankArtifactTests`' saved
bank GDS and `CompactColumnTests`' saved column-split directory); these are
recorded as unavailable, not passes. Their fixtures were not reconstructed
or historical evidence overwritten.

No Xyce waveform, read/write/hold/sense/recovery, PVT, timing, yield or IR/EM
validation was performed. Full-array extraction was not run. The additional
M4 routes and changed diffusion require electrical revalidation; the small
extraction does not qualify a simulation RC profile or the PD-width change.

## Reproduce

Use the project's `openyield` environment. This example creates an explicit
physical candidate through the native source factory; it does not edit the
released configuration:

```python
from pathlib import Path
from sram_compiler.subcircuits.sram_10t_core import Sram10TCore

core = Sram10TCore(
    128, 128, 'NMOS_VTG', 'PMOS_VTG', 'NMOS_VTG', 'NMOS_VTG',
    pd_width=287.5e-9, pu_width=90e-9, pg_width=135e-9,
    fd_width=135e-9, length=50e-9, w_rc=False, real_cell_mode=0,
)
path = Path('outputs/10t_candidate.sp')
path.parent.mkdir(parents=True, exist_ok=True)
with path.open('x') as stream:
    stream.write('* Unqualified 287.5 nm PD physical candidate\n' + str(core))
    stream.write('\nXcore ' + ' '.join(core.NODES) + ' ' + core.name + '\n.end\n')
```

```bash
python main_sram.py layout array-10t --deck outputs/10t_candidate.sp \
  --instance Xcore --output-dir outputs/layout/10t_candidate
python main_sram.py layout preview --layout-dir outputs/layout/10t_candidate/bitcell
python main_sram.py layout preview --layout-dir outputs/layout/10t_candidate/half_array
python main_sram.py layout preview --layout-dir outputs/layout/10t_candidate
python main_sram.py layout verify-full --layout-dir outputs/layout/10t_candidate \
  --pdk-dir "$PDK_DIR" --output-dir outputs/layout/10t_candidate_verify
```

The final command requests full extraction as well as DRC/LVS; the recorded
128×128 result above used DRC/LVS only. Output directories must be new.
The command exports `full_macro.gds`, `source.sp`, `layout.json`, and separate
`bitcell/` and `half_array/` bundles. `preview` renders native geometry;
local `dev/compact_10t/figures.py` adds the reviewed dimensioned figures.
