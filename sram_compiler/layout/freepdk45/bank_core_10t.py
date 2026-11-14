"""10T data halves with a side replica and a separate upper load row.

Replica sizing and topology remain those of the compiler. The auxiliary
column and load row have their own well straps and native 6T pitch.
"""
from __future__ import annotations

from .array_10t import make_half, source_cells
from .compact_10t import W, make_cell
from .compact_array import make_core as make_auxiliary
from .cell_flow import leaves
from .components import CellView, Component, Instance
from .full_source import FullSource
from .lib import Builder, pya


def make_core(layout: pya.Layout, source: FullSource, specs: dict[str, Component],
              core_name: str, column_span: tuple[int, int]) -> CellView:
    rows, cols, cells = source_cells(specs[core_name])
    start, stop = column_span
    nc = stop - start
    data = make_half(layout, make_cell(layout, cells[0, 0].component), rows, start, stop, cells)
    # Reuse the source-bound 6T replica/load implementation without any data
    # cells. This preserves its body ties and native replica topology.
    empty = Component(specs[core_name].name, specs[core_name].ports, (), ())
    aux = make_auxiliary(layout, source, dict(specs, **{core_name: empty}), core_name, column_span,
                         auxiliary_load_y=data.height_nm + 1000.)
    # Clear the left half's inward wordline landings and their via3 pads.
    ax = (nc + 1) * (W - 1125.) + 500.
    ay = 0.
    b = Builder(layout, f'BANK_10T_C{start}_{stop}')
    b.place(data.builder)
    b.place(aux.builder, ax, ay)
    terminals = {core_name + '/' + k: v for k, v in data.device_pins.items()}
    terminals.update({k: (x + ax, y + ay, l) for k, (x, y, l) in aux.device_pins.items()})
    pins = dict(data.pins)
    for name in ('RWL', 'RBL', 'RBLB'):
        if name in aux.pins:
            x, y, layer = aux.pins[name]
            pins[name] = (x + ax, y + ay, layer)
            if name.startswith('RBL'):
                b.rect('m2', x + ax - 35, 0, x + ax + 35, y + ay + 70)
                pins[name] = (x + ax, 0., layer)
    if stop != cols:
        for r in range(rows):
            _, y, layer = data.pins[f'WL{r}']
            x = nc * W + 1100.
            b.rect('m3', nc * W - 67.5, y - 35, x + 70, y + 35)
            pins[f'WL{r}'] = (x, y, layer)
    for i, net in enumerate(('VDD', 'VSS')):
        x, _, _ = pins[net]
        xx, yy, _ = aux.pins[net]
        xx += ax
        y = data.height_nm + 300. + 350. * i
        b.rect('m4', x - 70, 0, x + 70, y + 70)
        b.rect('m4', xx - 70, y - 70, xx + 70, yy + ay + 70)
        for vx in (x, xx):
            b.via(4, vx, y)
            b.sq('m5', vx, y, 145)
        b.rect('m5', min(x, xx) - 72.5, y - 72.5, max(x, xx) + 72.5, y + 72.5)
    children = (Instance(core_name, tuple(source.instances[core_name]['pins'][p]
                for p in data.component.ports), data.component),
                *(child for child in aux.component.children if child.name != core_name))
    component = Component(b.name, tuple(pins), (), children)
    view = CellView(component, b, ax + aux.width_nm + 100., ay + aux.height_nm,
                    pins, terminals, [], [], [])
    view.physical_fingers = [dict(device=core_name + '/' + path + '/' + d.name,
        finger=i, width_nm=d.width_m * 1e9 / d.fingers, length_nm=d.length_m * 1e9,
        model=d.model, nodes=d.nodes)
        for path, cell, _ in leaves(data.component) for d in cell.devices for i in range(d.fingers)] + aux.physical_fingers
    view.placements = data.placements + aux.placements
    view.rwl_riser = ((aux.rwl_riser[0] + ax, aux.rwl_riser[1] + ay)
                      if aux.rwl_riser else None)
    return view
