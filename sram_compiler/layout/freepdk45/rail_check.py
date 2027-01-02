"""Measure metal coverage at compact array abutments, including redundant rails."""
from __future__ import annotations

from pathlib import Path

from . import compact_10t, compact_core
from .bank_core_10t import Y10
from .lib import pya, u
from .technology import DBU_UM, LAYERS, RAIL_WIDTH_NM


def require_metal(name: str, expected: pya.Region, actual: pya.Region) -> None:
    missing = expected - actual
    if expected.is_empty() or not missing.is_empty():
        raise ValueError(f'{name} missing array metal at {missing.bbox()} DBU')


def check_array(gds: Path, meta: dict) -> dict:
    """Check full rail widths in each instantiated half, with one cut per rail family."""
    ly = pya.Layout()
    ly.read(str(gds))
    if ly.dbu != DBU_UM or len(ly.top_cells()) != 1 or ly.top_cell().name != meta['primary']:
        raise ValueError('Wrong database unit or top cell for array check')
    rows, cols = meta['rows'], meta['cols']
    pitch = {'6T': compact_core, '10T': compact_10t}[meta['cell_type']]
    ten = pitch is compact_10t
    w, h = pitch.W, pitch.H
    span = cols // 2 if meta['column_split'] else cols
    invoked = set(ly.top_cell().called_cells())
    counts = {}

    def metal(cell: str, layer: str) -> pya.Region:
        master = ly.cell(cell)
        if master is None or master.cell_index() not in invoked:
            raise ValueError(f'Missing array instance {cell}')
        return pya.Region(master.begin_shapes_rec(ly.layer(*LAYERS[layer]))).merged()

    def probe(name: str, actual: pya.Region, tracks: list[float], start: float, end: float,
              seam: float, layer: str, vertical: bool) -> None:
        half = RAIL_WIDTH_NM[layer] / 2

        def strip(at: float, lo: float, hi: float) -> pya.Box:
            coords = (at-half, lo, at+half, hi) if vertical else (lo, at-half, hi, at+half)
            return pya.Box(*map(u, coords))

        expected = pya.Region()
        for at in tracks:
            expected.insert(strip(at, start, end))
        require_metal(name, expected, actual)
        # Remove a short section from a private region. A parallel feed can hide this in LVS.
        cut = pya.Region(strip(tracks[-1], seam - 15., seam + 15.))
        try:
            require_metal(name, expected, actual - cut)
        except ValueError:
            counts[name] = len(tracks)
        else:
            raise ValueError(f'Undetected artificial open on {name}')

    for first in range(0, cols, span):
        right = first + span == cols
        suffix = f'C{first}_{first + span}'
        cell = f'ARRAY_10T_{suffix}' if ten else f'COMPACT_CORE_{rows}X{cols}_{suffix}'
        x = 0. if ten or not right else max(2, meta['column_mux']) * w
        y = pitch.HS if ten else h + pitch.HS
        top = y + rows * h
        m2 = metal(cell, 'm2')
        for i, key in enumerate(('BL', 'BLB')):
            xs = [x + j*w + pitch.bitline_x(j)[i] for j in range(span)]
            probe(f'{suffix}/{key}', m2, xs, y, top, y+h, 'm2', True)
        offsets = (pitch.CX,) if ten else pitch.X_VDD
        xs = [x + j*w + dx for j in range(span) for dx in offsets]
        probe(f'{suffix}/VDD', m2, xs, y, top, y+h, 'm2', True)
        m3 = metal(cell, 'm3')
        for key, offset, count in [('WL', .5, rows), ('VSS', 0., rows+1)]:
            ys = [y + (i+offset)*h for i in range(count)]
            probe(f'{suffix}/{key}', m3, ys, x, x+span*w, x+w, 'm3', False)
        if right:
            if ten:
                m2 = metal(f'BANK_10T_{suffix}', 'm2')
            bottom = compact_core.HS + (Y10 if ten else compact_core.H)
            for key, dx in zip(('RBL', 'RBLB'), compact_core.bitline_x(0)):
                probe(key, m2, [dx], bottom, bottom + rows*compact_core.H,
                      bottom + compact_core.H, 'm2', True)
    return dict(rails=counts, opens_detected=len(counts))
