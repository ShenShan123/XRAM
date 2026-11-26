"""Layout helpers for the ASAP7 (7 nm FinFET) SRAM layouts (klayout.db).

Coordinates are nanometres. ASAP7 OA/GDS data is drawn 1:1 with a 0.25 nm
database unit; the SRAM rules need a 0.5 nm grid (cell boundaries centred on a
fin), so every coordinate must be a multiple of 0.5 nm.
"""
from __future__ import annotations

import os
from pathlib import Path

try:
    import pya
except ImportError:  # pragma: no cover - plain Python with the klayout module
    import klayout.db as pya

DBU_UM = 0.00025
GRID = 0.5

# GDS layer/datatype from the PDK layer map (cdslib/asap7_TechLib_10/asap7_TechLib.layermap).
LAYERS = {
    'well': (1, 0), 'fin': (2, 0), 'gate': (7, 0), 'dummy': (8, 0), 'gcut': (10, 0),
    'active': (11, 0), 'nselect': (12, 0), 'pselect': (13, 0), 'lig': (16, 0), 'lisd': (17, 0),
    'v0': (18, 0), 'm1': (19, 0), 'v1': (21, 0), 'm2': (20, 0), 'v2': (25, 0), 'm3': (30, 0),
    'v3': (35, 0), 'm4': (40, 0), 'v4': (45, 0), 'm5': (50, 0), 'v5': (55, 0), 'm6': (60, 0),
    'v6': (65, 0), 'm7': (70, 0), 'v7': (75, 0), 'm8': (80, 0), 'v8': (85, 0), 'm9': (90, 0),
    'sdt': (88, 0), 'slvt': (97, 0), 'lvt': (98, 0), 'sramdrc': (99, 0), 'boundary': (100, 0),
    'sramvt': (110, 0),
    # pin (text) layers recognised by the LVS deck
    'well_pin': (1, 251), 'psub_pin': (3, 251), 'm1_pin': (19, 251), 'm2_pin': (20, 251),
    'm3_pin': (30, 251), 'm4_pin': (40, 251),
}

# Fixed process pitches (DRM): fin pitch, contacted gate pitch, gate width.
FIN_PITCH = 27.0
FIN_W = 7.0
CPP = 54.0
GATE_W = 20.0


def u(v: float) -> int:
    """nm -> database units; refuses values off the 0.5 nm grid."""
    r = round(v / GRID)
    if abs(v / GRID - r) > 1e-6:
        raise ValueError(f'off-grid coordinate {v!r} nm')
    return int(r) * 2


class Builder:
    """A pya.Cell taking nm coordinates."""

    def __init__(self, layout, name: str, cell=None):
        self.ly = layout
        self.cell = cell if cell is not None else layout.create_cell(name)
        self.name = name

    def li(self, layer: str) -> int:
        return self.ly.layer(*LAYERS[layer])

    def rect(self, layer: str, x1: float, y1: float, x2: float, y2: float) -> None:
        xa, xb = sorted((x1, x2))
        ya, yb = sorted((y1, y2))
        if xa == xb or ya == yb:
            raise ValueError(f'degenerate {layer} rect in {self.name}')
        self.cell.shapes(self.li(layer)).insert(pya.Box(u(xa), u(ya), u(xb), u(yb)))

    def polygon(self, layer: str, pts) -> None:
        self.cell.shapes(self.li(layer)).insert(pya.Polygon([pya.Point(u(x), u(y)) for x, y in pts]))

    def label(self, layer: str, text: str, x: float, y: float) -> None:
        self.cell.shapes(self.li(layer)).insert(pya.Text(text, pya.Trans(u(x), u(y))))

    def place(self, child: 'Builder', x: float = 0.0, y: float = 0.0, mx: bool = False, my: bool = False) -> None:
        """Instance `child`; mx mirrors x (x -> -x), my mirrors y; both = 180 degree rotation."""
        if mx and my:
            t = pya.Trans(pya.Trans.R180, u(x), u(y))
        elif mx:
            t = pya.Trans(pya.Trans.M90, u(x), u(y))
        elif my:
            t = pya.Trans(pya.Trans.M0, u(x), u(y))
        else:
            t = pya.Trans(pya.Trans.R0, u(x), u(y))
        self.cell.insert(pya.CellInstArray(child.cell.cell_index(), t))


class Twin:
    """Draws a shape and its 180-degree twin about the centre of a W x H frame."""

    def __init__(self, b: Builder, w: float, h: float):
        self.b, self.w, self.h = b, w, h

    def rect(self, layer: str, x1: float, y1: float, x2: float, y2: float, twin: bool = True) -> None:
        self.b.rect(layer, x1, y1, x2, y2)
        if twin:
            self.b.rect(layer, self.w - x1, self.h - y1, self.w - x2, self.h - y2)

    def polygon(self, layer: str, pts, twin: bool = True) -> None:
        self.b.polygon(layer, pts)
        if twin:
            self.b.polygon(layer, [(self.w - x, self.h - y) for x, y in pts])


def stdcell_gds(pdk_dir, flavour: str = 'R') -> Path:
    """GDS of the asap7sc7p5t_28 library (the ASAP7 repository's submodule next to the PDK, or
    $ASAP7_STDCELL_DIR)."""
    root = Path(os.environ.get('ASAP7_STDCELL_DIR') or Path(pdk_dir).resolve().parent / 'asap7sc7p5t_28')
    path = root / 'GDS' / f'asap7sc7p5t_28_{flavour}_220121a.gds'
    if not path.is_file():
        raise FileNotFoundError(f'{path}: asap7sc7p5t_28 standard-cell GDS not found (set ASAP7_STDCELL_DIR)')
    return path


def import_cell(ly, gds, name: str) -> Builder:
    """Copy library cell `name` (and its hierarchy) from `gds` into `ly`; reuses an earlier copy."""
    have = ly.cell(name)
    if have is not None:
        return Builder(ly, name, have)
    src = pya.Layout()
    src.read(str(gds))
    cell = src.cell(name)
    if cell is None:
        raise KeyError(f'{name} not in {gds}')
    dst = ly.create_cell(name)
    dst.copy_tree(cell)
    return Builder(ly, name, dst)


def new_layout():
    ly = pya.Layout()
    ly.dbu = DBU_UM
    return ly


def lef_macro(pdk_dir, name: str, flavour: str = 'R') -> dict:
    """Size (nm) and pin rectangles (nm, by layer) of an asap7sc7p5t_28 macro from the library's 1x LEF."""
    import re
    root = stdcell_gds(pdk_dir, flavour).parents[1]
    lef = next((root / 'LEF').glob(f'asap7sc7p5t_28_{flavour}_1x_*.lef'))
    text = lef.read_text()
    m = re.search(rf'^MACRO {re.escape(name)}\n(.*?)^END {re.escape(name)}', text, re.M | re.S)
    if not m:
        raise KeyError(f'{name} not in {lef}')
    body = m.group(1)
    size = re.search(r'SIZE ([\d.]+) BY ([\d.]+)', body)
    pins = {}
    for pm in re.finditer(r'PIN (\S+)\n(.*?)END \1', body, re.S):
        rects, layer = [], None
        for line in pm.group(2).split('\n'):
            t = line.split()
            if len(t) >= 2 and t[0] == 'LAYER':
                layer = t[1]
            elif len(t) >= 5 and t[0] == 'RECT':
                rects.append((layer, *(round(float(v) * 1000, 1) for v in t[1:5])))
        pins[pm.group(1)] = rects
    return dict(size=(round(float(size[1]) * 1000, 1), round(float(size[2]) * 1000, 1)), pins=pins)
