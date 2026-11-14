"""Generate a source-bound 10T bitcell and two full-row column half-arrays.

This is an array-only physical candidate, with external WL/BL/BLB access.
Decoder, replica, column periphery and controller are outside its scope.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
from typing import Optional, Sequence

from .compact_10t import CX, H, HS, W, bitline_x, contract, make_cell, strap
from .components import CellView, Component, Instance, read_component
from .dense_views import write_view
from .lib import Builder, new_layout, pya

CHANNEL = 2010.
VSS_TRUNK = 300.
VDD_TRUNK = 800.


def source_cells(core: Component) -> tuple[int, int, dict[tuple[int, int], Instance]]:
    """Require every native cell exactly once, with its original net mapping."""
    match = re.fullmatch(r'SRAM_10T_CORE_(\d+)x(\d+)', core.name)
    if not match or core.devices or core.passives:
        raise ValueError('Select a native full-mode SRAM_10T_CORE instance')
    rows, cols = map(int, match.groups())
    if not (2 <= rows <= 512 and rows % 2 == 0 and 4 <= cols <= 512 and cols % 4 == 0):
        raise ValueError('10T array requires 2–512 even rows and 4–512 columns divisible by four')
    ports = ('VDD', 'VSS', *[f'BL{c}' for c in range(cols)],
             *[f'BLB{c}' for c in range(cols)], *[f'WL{r}' for r in range(rows)])
    if core.ports != ports:
        raise ValueError('10T source array ports differ from the native interface')
    cells = {}
    identities = set()
    names = set()
    for child in core.children:
        contract(child.component)
        identities.add(child.component.identity)
        mapping = dict(zip(child.component.ports, child.nodes))
        row = re.fullmatch(r'WL(\d+)', mapping['WL'])
        col = re.fullmatch(r'BL(\d+)', mapping['BL'])
        if not row or not col or child.name in names:
            raise ValueError('Invalid or duplicate 10T array cell')
        r, c = int(row[1]), int(col[1])
        expected = ('VDD', 'VSS', f'BL{c}', f'BLB{c}', f'WL{r}')
        if child.nodes != expected or (r, c) in cells or not (r < rows and c < cols):
            raise ValueError('10T cell mapping differs from the physical row/column plan')
        cells[r, c] = child
        names.add(child.name)
    if len(cells) != rows * cols or len(identities) != 1:
        raise ValueError('10T layout requires every source cell and one uniform candidate definition')
    return rows, cols, cells


def make_half(layout: pya.Layout, cell: CellView, rows: int, start: int, stop: int,
              cells: dict[tuple[int, int], Instance]) -> CellView:
    columns = stop - start
    width, height = columns * W, 2 * HS + rows * H
    b = Builder(layout, f'ARRAY_10T_C{start}_{stop}')
    terminals, placements, children = {}, [], []
    for r in range(rows):
        for c in range(start, stop):
            local = c - start
            mx, my = bool(local % 2), bool(r % 2)
            x = (local + int(mx)) * W
            y = HS + (r + int(my)) * H
            child = cells[r, c]
            b.place(cell.builder, x, y, mx=mx, my=my)
            children.append(child)
            terminals.update({child.name + '/' + key:
                              (x-px if mx else x+px, y-py if my else y+py, layer)
                              for key, (px, py, layer) in cell.device_pins.items()})
            placements.append(dict(instance=child.name, row=r, column=c,
                                   x_nm=x, y_nm=y, mirror_x=mx, mirror_y=my))
    tap = Builder(layout, 'STRAP_10T')
    if tap.cell.is_empty():
        strap(tap)
    for y in (0., HS + rows * H):
        for c in range(columns):
            b.place(tap, (c + c % 2) * W, y, mx=bool(c % 2))
        for x in (-100., width):
            b.rect('pwell', x, y, x+100, y+HS)
            b.rect('pplus', x, y+92.5, x+100, y+HS-92.5)
    trunk = width + VSS_TRUNK
    ground_rows = [295., HS + rows * H + 295] + [HS + r * H for r in range(rows+1)]
    for y in ground_rows:
        b.rect('m3', width-100, y-35, trunk+70, y+35)
        b.sq('v3', trunk, y, 65)
    b.rect('m4', trunk-70, 0, trunk+70, height)
    # As in the 6T core, feed both strap edges from a separate M4 trunk.
    # A pin on a cell rail would force the entire array current up that rail.
    supply = width + VDD_TRUNK
    b.rect('m4', supply-70, 0, supply+70, height)
    for vy in (HS-315, height-315):
        for c in range(columns):
            x = c * W + CX
            b.sq('v2', x, vy, 65)
            b.rect('m2', x-35, vy-67.5, x+35, vy+67.5)
        b.rect('m3', CX-67.5, vy-35, supply+70, vy+35)
        b.sq('v3', supply, vy, 65)
    pins = {'VDD': (supply, 0., 'm4'), 'VSS': (trunk, 0., 'm4')}
    for c in range(start, stop):
        for net, offset in zip(('BL', 'BLB'), bitline_x(c)):
            pins[f'{net}{c}'] = ((c-start)*W+offset, 0., 'm2')
    pins.update({f'WL{r}': (0., HS+(r+.5)*H, 'm3') for r in range(rows)})
    component = Component(b.name, tuple(pins), (), tuple(children))
    view = CellView(component, b, supply+70, height, pins, terminals, [], [], [])
    view.placements = placements
    return view


def generate(deck: Path, instance: str, output: Path) -> dict:
    if output.exists():
        raise FileExistsError(f'Output directory must be new: {output}')
    core = read_component(deck, instance)
    rows, cols, cells = source_cells(core)
    layout = new_layout()
    cell = make_cell(layout, cells[0, 0].component)
    left = make_half(layout, cell, rows, 0, cols//2, cells)
    right = make_half(layout, cell, rows, cols//2, cols, cells)
    b = Builder(layout, f'COMPACT_10T_ARRAY_{rows}X{cols}')
    offset = cols//2 * W + CHANNEL
    b.place(left.builder)
    b.place(right.builder, offset)
    # Join identical row nets across the central routing channel. The channel
    # contains no placeholder decoder or unimplemented peripheral devices.
    edge = cols//2 * W
    for y in [295., HS+rows*H+295] + [HS+r*H for r in range(rows+1)]:
        b.rect('m3', edge-100, y-35, offset+100, y+35)
    for r in range(rows):
        y = HS+(r+.5)*H
        b.rect('m3', edge-67.5, y-35, offset+67.5, y+35)
    for vy in (HS-315, left.height_nm-315):
        b.rect('m3', edge-CX, vy-35, offset+CX, vy+35)
    terminals = dict(left.device_pins)
    terminals.update({key: (x+offset, y, layer) for key, (x, y, layer) in right.device_pins.items()})
    pins = dict(left.pins)
    # External row drivers enter at the centre, matching the 6T split floorplan.
    pins.update({f'WL{r}': (edge+CHANNEL/2, HS+(r+.5)*H, 'm3') for r in range(rows)})
    pins.update({net: (x+offset, y, layer) for net, (x, y, layer) in right.pins.items()
                 if net.startswith('BL')})
    for net, (x, y, layer) in pins.items():
        b.label(layer, net, x, y)
    view = CellView(core, b, offset+right.width_nm, left.height_nm, pins, terminals, [], [], [])
    view.placements = left.placements + [dict(p, x_nm=p['x_nm']+offset) for p in right.placements]
    metadata = dict(core_pitch_nm=dict(row=H, column=W), row_span=rows, column_span=cols,
                    rows=rows, cols=cols, controller_layout=False,
                    candidate='10T_PD287p5', release_qualified=False,
                    sizing_exception=dict(device='PD', released_width_nm=287., candidate_width_nm=287.5),
                    source_instance=instance, channel_width_nm=CHANNEL,
                    supply_topology='M4 VDD/VSS trunks; VDD straps at both array edges',
                    wordline_access='central channel',
                    half_array_frame_nm=[cols//2*W, rows*H],
                    half_array_aspect_ratio=cols//2*W/(rows*H),
                    excluded_circuits=['decoder', 'replica', 'column periphery', 'controller'],
                    refingering_policy='one physical finger per source MOS; no refingering')
    result = write_view(view, output, deck, '10T column-split array only; externally driven wordlines and bitlines', metadata)
    for subview, name, scope in ((cell, 'bitcell', '10T bitcell; body taps supplied by parent array'),
                                 (left, 'half_array', '10T left half-array including well straps and supply trunk')):
        for net, (x, y, layer) in subview.pins.items():
            subview.builder.label(layer, net, x, y)
        submeta = dict(metadata, row_span=1 if name == 'bitcell' else rows,
                       column_span=1 if name == 'bitcell' else cols//2,
                       rows=1 if name == 'bitcell' else rows,
                       cols=1 if name == 'bitcell' else cols//2)
        write_view(subview, output/name, deck, scope, submeta)
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--deck', type=Path, required=True)
    parser.add_argument('--instance', required=True, help='native SRAM_10T_CORE instance in the source deck')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    generate(args.deck, args.instance, args.output_dir)
    print(args.output_dir/'full_macro.gds')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
