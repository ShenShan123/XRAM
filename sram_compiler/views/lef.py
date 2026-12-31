"""FakeRAM2.0-format LEF abstract of a complete OpenYield macro (V2.3.1).

The file follows FakeRAM2.0 / bsg_fakeram LEF conventions: VERSION 5.7,
BUSBITCHARS "[]", PROPERTYDEFINITIONS width/depth/banks, CLASS BLOCK,
SYMMETRY X Y R90, edge signal pins with SHAPE ABUTMENT, VDD/VSS power pins,
and per-layer OBS rectangles that cover the macro except around its pins.
Unlike FakeRAM's synthetic left-edge pins, every pin shape here is real
metal taken from the GDS at the pin label recorded in ``layout.json``, so
the abstract matches the layout used for DRC/LVS. Layer names follow the
FreePDK45/NanGate45 technology LEF (metal1..metal10).

Coordinates: the LEF macro origin is the GDS bounding-box lower-left corner;
``FOREIGN <cell> x y`` places the GDS cell origin. Pin shapes snap inward
and the SIZE/OBS outward to the 5 nm manufacturing grid.
"""
from __future__ import annotations

import json
from math import ceil, floor
from pathlib import Path
from typing import Iterable

import klayout.db as db

from sram_compiler.layout.freepdk45.lib import LAYERS

GRID_NM = 5.0                       # NanGate45 tech LEF MANUFACTURINGGRID 0.0050
ROUTING = [f'm{i}' for i in range(1, 11)]
LEF_LAYER = {f'm{i}': f'metal{i}' for i in range(1, 11)}
SPACING_NM = {'m1': 65., 'm2': 70., 'm3': 70., 'm4': 140., 'm5': 140., 'm6': 140.,
              'm7': 400., 'm8': 400., 'm9': 800., 'm10': 800.}
PIN_DEPTH_NM = 1000.                # signal-pin shape: metal within 1 um of its macro edge


def _floor(v: float) -> float:
    return floor(v / GRID_NM + 1e-9) * GRID_NM


def _ceil(v: float) -> float:
    return ceil(v / GRID_NM - 1e-9) * GRID_NM


def _um(v: float) -> str:
    return f'{v / 1000.:.4f}'.rstrip('0').rstrip('.') if v else '0'


def _boxes(region: db.Region, dbu_nm: float) -> list[tuple[float, float, float, float]]:
    out = []
    for poly in region.merged().each():
        for box in db.Region(poly).decompose_convex():
            b = box.bbox()
            out.append((b.left * dbu_nm, b.bottom * dbu_nm, b.right * dbu_nm, b.top * dbu_nm))
    return out


class Abstract:
    """Pin and obstruction shapes of one complete macro (nm, GDS coordinates)."""

    def __init__(self, layout_dir: Path):
        self.layout_dir = Path(layout_dir)
        self.meta = json.loads((self.layout_dir / 'layout.json').read_text())
        self.ly = db.Layout()
        self.ly.read(str(self.layout_dir / 'full_macro.gds'))
        self.top = self.ly.top_cell()
        self.dbu_nm = self.ly.dbu * 1000.
        box = self.top.dbbox()
        self.bbox = (box.left * 1000., box.bottom * 1000., box.right * 1000., box.top * 1000.)
        self.regions = {}

    def region(self, layer: str) -> db.Region:
        if layer not in self.regions:
            index = self.ly.find_layer(*LAYERS[layer])
            self.regions[layer] = (db.Region(self.top.begin_shapes_rec(index)).merged()
                                   if index is not None else db.Region())
        return self.regions[layer]

    def box(self, x0, y0, x1, y1) -> db.Box:
        s = 1. / self.dbu_nm
        return db.Box(round(x0 * s), round(y0 * s), round(x1 * s), round(y1 * s))

    def pin_shape(self, record: dict, power: bool) -> db.Region:
        """Metal of the pin's own conductor at its label; signal pins only near their edge."""
        layer, x, y = record['layer'], record['x_nm'], record['y_nm']
        box = self.box(x - 1, y - 1, x + 1, y + 1)
        probe = db.Region(box)
        touched = self.region(layer).interacting(probe)
        if touched.is_empty():
            raise ValueError(f"{record['port']}: no {layer} metal at its label ({x}, {y})")
        shapes = self.top.begin_shapes_rec_touching(self.ly.find_layer(*LAYERS[layer]), box)
        while not shapes.at_end():
            if shapes.shape().is_text() and shapes.shape().text_string == record['port']:
                break
            shapes.next()
        else:
            raise ValueError(f"{record['port']}: missing GDS label at ({x}, {y}) on {layer}")
        if power:
            return touched
        x0, y0, x1, y1 = self.bbox
        side = record['side']
        window = {'left': (x0, y0, x0 + PIN_DEPTH_NM, y1), 'right': (x1 - PIN_DEPTH_NM, y0, x1, y1),
                  'bottom': (x0, y0, x1, y0 + PIN_DEPTH_NM), 'top': (x0, y1 - PIN_DEPTH_NM, x1, y1)}.get(side)
        if window is None:
            raise ValueError(f"{record['port']}: pin is not on a macro edge ({side})")
        shape = touched & db.Region(self.box(*window))
        # Keep only the piece that contains the label (an edge escape).
        return shape.interacting(probe) or shape


def write_lef(layout_dir: Path, output: Path, name: str | None = None, *,
              width_bits: int, depth: int, banks: int = 1,
              signal_directions: dict[str, str], skip_internal: bool = False) -> dict:
    """Write a FakeRAM2.0-format LEF; returns a summary (pins, layers, size)."""
    a = Abstract(layout_dir)
    meta = a.meta
    name = name or meta['cell']
    x0, y0, x1, y1 = a.bbox
    ox, oy = _floor(x0), _floor(y0)
    width, height = _ceil(x1) - ox, _ceil(y1) - oy
    records = meta['macro_pins']
    ports = {}
    for r in records:
        if r['side'] == 'internal':
            if skip_internal:
                continue
            raise ValueError(f"{r['port']}: internal pin; a FakeRAM abstract needs edge pins")
        ports.setdefault(r['port'], []).append(r)
    unknown = set(ports) - set(signal_directions) - {'VDD', 'VSS'}
    if unknown:
        raise ValueError(f'Pins without a direction: {sorted(unknown)[:6]}')
    shapes: dict[str, dict[str, list]] = {}
    pin_regions = {layer: db.Region() for layer in ROUTING}
    for port, items in ports.items():
        power = port in ('VDD', 'VSS')
        per_layer: dict[str, db.Region] = {}
        for r in items:
            region = a.pin_shape(r, power)
            per_layer.setdefault(r['layer'], db.Region()).insert(region)
        shapes[port] = {}
        for layer, region in per_layer.items():
            region = region.merged()
            pin_regions[layer].insert(region)
            rects = []
            for bx0, by0, bx1, by1 in _boxes(region, a.dbu_nm):
                # Inward to the manufacturing grid: a LEF pin never claims absent metal.
                r0, r1 = (_ceil(bx0) - ox, _ceil(by0) - oy), (_floor(bx1) - ox, _floor(by1) - oy)
                if r1[0] - r0[0] >= GRID_NM and r1[1] - r0[1] >= GRID_NM:
                    rects.append((*r0, *r1))
            if not rects:
                raise ValueError(f'{port}: {layer} pin shape vanishes on the {GRID_NM} nm grid')
            shapes[port][layer] = rects

    def bit_key(pin: str):
        base, _, rest = pin.partition('[')
        return (0 if pin in ('VDD', 'VSS') else 1, base, int(rest[:-1]) if rest else -1)

    lines = ['# Generated by OpenYield (FakeRAM2.0 LEF format)', 'VERSION 5.7 ;', 'BUSBITCHARS "[]" ;',
             'PROPERTYDEFINITIONS', '  MACRO width INTEGER ;', '  MACRO depth INTEGER ;',
             '  MACRO banks INTEGER ;', 'END PROPERTYDEFINITIONS', f'MACRO {name}',
             f'  PROPERTY width {width_bits} ;', f'  PROPERTY depth {depth} ;', f'  PROPERTY banks {banks} ;',
             f'  FOREIGN {name} {_um(-ox)} {_um(-oy)} ;', '  SYMMETRY X Y R90 ;',
             f'  SIZE {_um(width)} BY {_um(height)} ;', '  CLASS BLOCK ;']
    for port in sorted(shapes, key=bit_key):
        if port in ('VDD', 'VSS'):
            header = ['    DIRECTION INOUT ;', f"    USE {'POWER' if port == 'VDD' else 'GROUND'} ;"]
        else:
            header = [f'    DIRECTION {signal_directions[port]} ;', '    USE SIGNAL ;', '    SHAPE ABUTMENT ;']
        lines += [f'  PIN {port}', *header, '    PORT']
        for layer in sorted(shapes[port], key=ROUTING.index):
            lines.append(f'      LAYER {LEF_LAYER[layer]} ;')
            lines += [f'      RECT {_um(r[0])} {_um(r[1])} {_um(r[2])} {_um(r[3])} ;' for r in shapes[port][layer]]
        lines += ['    END', f'  END {port}']
    # Obstructions: the whole macro on every routing layer, notched by
    # each pin's shape plus that layer's minimum spacing.
    lines.append('  OBS')
    full = a.box(ox, oy, ox + width, oy + height)
    obs_rects = 0
    for layer in ROUTING:
        keep = db.Region(full) - pin_regions[layer].sized(round(SPACING_NM[layer] / a.dbu_nm))
        rects = []
        for bx0, by0, bx1, by1 in _boxes(keep, a.dbu_nm):
            r0, r1 = (max(0., _floor(bx0) - ox), max(0., _floor(by0) - oy)), (min(width, _ceil(bx1) - ox), min(height, _ceil(by1) - oy))
            if r1[0] > r0[0] and r1[1] > r0[1]:
                rects.append((*r0, *r1))
        if rects:
            lines.append(f'    LAYER {LEF_LAYER[layer]} ;')
            lines += [f'    RECT {_um(r[0])} {_um(r[1])} {_um(r[2])} {_um(r[3])} ;' for r in rects]
            obs_rects += len(rects)
    lines += ['  END', f'END {name}', '', 'END LIBRARY', '']
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n'.join(lines))
    return dict(macro=name, size_um=[width / 1000., height / 1000.], foreign_offset_um=[-ox / 1000., -oy / 1000.],
                pins=len(shapes), pin_layers={p: sorted(s) for p, s in shapes.items()}, obs_rects=obs_rects)


def pin_points(lef_path: Path) -> dict[str, list[tuple[str, tuple[float, float, float, float]]]]:
    """Parse PIN PORT rectangles back (microns, LEF coordinates) for checks."""
    pins, current, layer = {}, None, None
    for raw in Path(lef_path).read_text().splitlines():
        tokens = raw.split()
        if not tokens:
            continue
        if tokens[0] == 'PIN':
            current = tokens[1]; pins[current] = []
        elif tokens[0] == 'END' and current and len(tokens) > 1 and tokens[1] == current:
            current = None
        elif current and tokens[0] == 'LAYER':
            layer = tokens[1]
        elif current and tokens[0] == 'RECT':
            pins[current].append((layer, tuple(float(v) for v in tokens[1:5])))
    return pins


def iter_bus(prefix: str, count: int) -> Iterable[str]:
    return (f'{prefix}[{i}]' for i in range(count))
