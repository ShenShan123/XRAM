"""10T data halves with a 6T-pitch tracking column and a load row next to the IO (V2.3.2).

Replica sizing and topology remain those of the compiler. Each half's RWL
load row sits below its 10T array, one 6T dummy cell per 10T column (the
two 135 nm access gates of a 10T wordline load), mirrored under its own 6T
well strap, 300 nm below the 10T bottom strap. The right half's first
2250 nm hold the 6T-pitch tracking column and its separation slot (VSS and
VDD trunks, the RWL riser); its load row runs on M3 to the last column and
folds back on M4 to the riser, which climbs to a tap between two 10T
wordline rows above the active (top) tracking cells. With the tracking-
wordline gate (T1) both rows fold back to the gate as in compact_array.
"""
from __future__ import annotations

from .array_10t import make_half, source_cells
from .compact_10t import W, H, make_cell
from .compact_array import active_replica_rows, tracking_wordline, riser_net, FOLD_END, FOLD_Y, CROSS_DY, FOLD_TRUNK_CLEAR
from .compact_core import make_cell as make_6t_cell, draw_strap, bitline_x as bitline_6t, W as W6, H as H6, Y_WL
from .cell_flow import leaves
from .components import CellView, Component, Instance
from .full_source import FullSource, column_mux
from .lib import Builder, pya

HS6 = 460.
GAP = 300.                       # 6T load-row strap to 10T bottom strap (opposite wells)
STRIP = H6 + HS6                 # load row + its strap
Y10 = STRIP + GAP                # 10T half origin
AUX_GAP = 400.                   # tracking separation slot to the first 10T column
AUX_W = 2 * W6
DATA_X = AUX_W + AUX_GAP


def data_x(source: FullSource) -> float:
    """First 10T data column of the right half: at N:1 (N > 2) the tracking
    periphery's further N/2 - 1 pair slots precede it too (decision 27)."""
    return DATA_X + (max(2, column_mux(source.instances)) // 2 - 1) * AUX_W
VSS_TRUNK6, VDD_TRUNK6, RISER6 = W6 + 250., W6 + 600., W6 + 950.


def _load_row(b: Builder, layout, source: FullSource, specs, names, x0: float, cache: dict,
              terminals: dict, placements: list, fingers: list) -> None:
    """One mirrored 6T dummy cell per 10T column from x0, each under its own 6T strap."""
    strap = Builder(layout, 'CMP_STRAP')
    if strap.cell.is_empty():
        draw_strap(strap)
    for k, name in enumerate(names):
        c = specs[name]
        if 'dummy' not in cache:
            cache['dummy'] = make_6t_cell(layout, c, 'dummy')
        v = cache['dummy']
        if v.component.identity != c.identity:
            raise ValueError('Mixed load-row cell definitions')
        x = x0 + k * W + (W - W6) / 2
        b.place(v.builder, x, H6, my=True)
        terminals.update({name + '/' + key: (x + px, H6 - py, l) for key, (px, py, l) in v.device_pins.items()})
        placements.append(dict(instance=name, x_nm=x, y_nm=H6, mirror_x=False, mirror_y=True))
        fingers.extend(dict(device=name + '/' + d.name, finger=i, width_nm=d.width_m * 1e9 / d.fingers,
                            length_nm=d.length_m * 1e9, model=d.model, nodes=d.nodes)
                       for d in c.devices for i in range(d.fingers))
        b.place(strap, x, H6)
        for xe in (x - 100., x + W6):
            b.rect('pwell', xe, H6, xe + 100., STRIP)
            b.rect('pplus', xe, H6 + 92.5, xe + 100., STRIP - 92.5)


def _strip_supplies(b: Builder, x0: float, x1: float, vss_x: float, vdd_x: float) -> None:
    """Load-row VSS rails (both cell edges, strap rail) and strap VDD rail onto the half's M4 trunks."""
    for y in (0., H6, H6 + HS6 - 165.):
        b.rect('m3', x0, y - 35., vss_x + 70., y + 35.)
        b.sq('v3', vss_x, y, 65)
    b.rect('m1', x0, H6 + 132.5, vdd_x + 70., H6 + 197.5)
    b.sq('v1', vdd_x, H6 + 165., 65)
    b.rect('m2', vdd_x - 35, H6 + 77.5, vdd_x + 35, H6 + 232.5)
    b.sq('v2', vdd_x, H6 + 145., 65)
    b.rect('m3', vdd_x - 67.5, H6 + 110., vdd_x + 67.5, H6 + 180.)
    b.sq('v3', vdd_x, H6 + 145., 65)


def _tracking_block(b: Builder, layout, source: FullSource, specs, rows: int, active: tuple, y0: float,
                    tap_y: float, cache: dict, terminals: dict, placements: list, fingers: list,
                    m5_riser: bool = False) -> dict:
    """6T tracking column (slot 0) and separation slot (trunks, ties, riser) from (0, y0)."""
    replica = f'Xsram_{rows}x1_replica_column'
    strap = Builder(layout, 'CMP_STRAP')
    if strap.cell.is_empty():
        draw_strap(strap)
    channel = Builder(layout, 'CMP_STRAP_CHANNEL')
    if channel.cell.is_empty():
        draw_strap(channel, channel=True)
    ya, yt = y0 + HS6, y0 + HS6 + rows * H6
    for r, (path, c, m) in enumerate(leaves(specs[replica], path=replica)):
        kind = 'replica' if r in active else 'passive'
        if kind not in cache:
            cache[kind] = make_6t_cell(layout, c, kind)
        v = cache[kind]
        my = bool(r % 2)
        oy = ya + r * H6 + (H6 if my else 0.)
        b.place(v.builder, 0., oy, my=my)
        terminals.update({path + '/' + k: (px, oy - py if my else oy + py, l) for k, (px, py, l) in v.device_pins.items()})
        placements.append(dict(instance=path, x_nm=0., y_nm=oy, mirror_x=False, mirror_y=my))
        fingers.extend(dict(device=path + '/' + d.name, finger=i, width_nm=d.width_m * 1e9 / d.fingers,
                            length_nm=d.length_m * 1e9, model=d.model, nodes=d.nodes)
                       for d in c.devices for i in range(d.fingers))
    for ys in (y0, yt):
        b.place(strap, 0., ys)
        b.place(channel, W6, ys)
        for xe in (-100., AUX_W):
            b.rect('pwell', xe, ys, xe + 100., ys + HS6)
            b.rect('pplus', xe, ys + 92.5, xe + 100., ys + HS6 - 92.5)
    b.rect('pwell', W6, ya, AUX_W, yt)
    edges = [ya + k * H6 for k in range(rows + 1)] + [ys + HS6 - 165. for ys in (y0, yt)]
    for y in edges:
        b.rect('m3', W6, y - 35., AUX_W, y + 35.)
        b.sq('v3', VSS_TRUNK6, y, 65)
    top = max(yt + HS6, tap_y + 70.)
    b.rect('m4', VSS_TRUNK6 - 70., y0, VSS_TRUNK6 + 70., top)
    b.rect('m4', VDD_TRUNK6 - 70., y0, VDD_TRUNK6 + 70., top)
    for ys in (y0, yt):
        b.sq('v1', VDD_TRUNK6, ys + 165., 65)
        b.rect('m2', VDD_TRUNK6 - 35, ys + 77.5, VDD_TRUNK6 + 35, ys + 232.5)
        b.sq('v2', VDD_TRUNK6, ys + 145., 65)
        b.rect('m3', VDD_TRUNK6 - 67.5, ys + 110., VDD_TRUNK6 + 67.5, ys + 180.)
        b.sq('v3', VDD_TRUNK6, ys + 145., 65)
    for r in range(rows):
        y = ya + r * H6 + Y_WL
        if r in active:
            b.rect('m3', W6, y - 35., RISER6 + 70., y + 35.)
            b.sq('v3', RISER6, y, 65)
            if m5_riser:
                b.sq('m4', RISER6, y, 140); b.via(4, RISER6, y); b.sq('m5', RISER6, y, 145)
        else:
            b.rect('m3', W6, y - 35., VSS_TRUNK6 + 70., y + 35.)
            b.sq('v3', VSS_TRUNK6, y, 65)
    return dict(top=top, bitline_bottom=y0, vss_x=VSS_TRUNK6, vdd_x=VDD_TRUNK6)


def make_core(layout: pya.Layout, source: FullSource, specs: dict[str, Component],
              core_name: str, column_span: tuple[int, int]) -> CellView:
    rows, cols, cells = source_cells(specs[core_name])
    start, stop = column_span
    nc = stop - start
    right = stop == cols
    t1 = tracking_wordline(source)
    active = active_replica_rows(source)
    data = make_half(layout, make_cell(layout, cells[0, 0].component), rows, start, stop, cells)
    dx = data_x(source) if right else 0.
    b = Builder(layout, f'BANK_10T_C{start}_{stop}')
    b.place(data.builder, dx, Y10)
    terminals = {core_name + '/' + k: (x + dx, y + Y10, l) for k, (x, y, l) in data.device_pins.items()}
    placements = [dict(p, x_nm=p['x_nm'] + dx, y_nm=p['y_nm'] + Y10) for p in data.placements]
    fingers = [dict(device=core_name + '/' + path + '/' + d.name, finger=i, width_nm=d.width_m * 1e9 / d.fingers,
                    length_nm=d.length_m * 1e9, model=d.model, nodes=d.nodes)
               for path, cell, _ in leaves(data.component) for d in cell.devices for i in range(d.fingers)]
    cache = {}
    pins = {k: (x + dx, y + Y10, l) for k, (x, y, l) in data.pins.items()}
    # The 10T half's M4 supply trunks continue down over the load row.
    vss_x, vdd_x = pins['VSS'][0], pins['VDD'][0]
    for x in (vss_x, vdd_x):
        b.rect('m4', x - 70., 0., x + 70., Y10 + 70.)
    pins['VSS'] = (vss_x, 0., 'm4'); pins['VDD'] = (vdd_x, 0., 'm4')
    loads = [f'XRWL_LOAD_{c}' for c in range(start, min(stop, cols - len(active)))]
    _load_row(b, layout, source, specs, loads, dx, cache, terminals, placements, fingers)
    _strip_supplies(b, dx - 100., dx + len(loads) * W, vss_x, vdd_x)
    yl = Y_WL                                     # mirrored dummy row's wordline
    replica = f'Xsram_{rows}x1_replica_column'
    names = [core_name] + ([replica] if right else []) + loads
    if right:
        # Tap between two 10T wordline rows above the top active tracking row.
        top_row = Y10 + 460. + rows * H6
        k = max(0, int((top_row - Y10 - 460.) // H) + 1)
        tap_y = Y10 + 460. + k * H
        aux = _tracking_block(b, layout, source, specs, rows, active, Y10, tap_y, cache, terminals, placements, fingers,
                              m5_riser=t1)
        xf = dx + (nc - .5) * W
        b.rect('m3', W6 / 2, yl - 35., xf + 70., yl + 35.)
        b.sq('v3', xf, yl, 65)
        if t1:
            # T1 (as compact_array): the fold ends in the separation slot and
            # drops to the M6 track below the load row; the gate output reaches
            # the riser on M6 along the load row and an M5 jog into the strap.
            xa = W6 + FOLD_END
            b.rect('m4', xa - 70., yl - 70., xf + 70., yl + 70.)
            b.via(4, xa, yl); b.sq('m5', xa, yl, 145)
            b.rect('m5', xa - 72.5, FOLD_Y - 72.5, xa + 72.5, yl + 72.5)
            b.via(5, xa, FOLD_Y); b.sq('m6', xa, FOLD_Y, 145)
            b.rect('m6', 0., FOLD_Y - 72.5, xa + 72.5, FOLD_Y + 72.5)
            b.rect('m6', 0., yl - 72.5, RISER6 + 72.5, yl + 72.5)
            b.via(5, RISER6, yl)
            b.rect('m5', RISER6 - 72.5, yl - 72.5, RISER6 + 72.5, tap_y + 72.5)   # M5 riser (antenna)
            pins[riser_net(source)] = (RISER6, tap_y, 'm5')
        else:
            b.rect('m4', RISER6 - 70., yl - 70., xf + 70., yl + 70.)
            b.rect('m4', RISER6 - 70., yl - 70., RISER6 + 70., tap_y + 70.)
        rbl, rblb = bitline_6t(0)
        for name, x in (('RBL', rbl), ('RBLB', rblb)):
            # Down from the column's bottom strap into the gap: the bank lifts there.
            b.rect('m2', x - 35., Y10 - 90., x + 35., Y10 + 70.)
            pins[name] = (x, Y10 - 20., 'm2')
        # Tracking trunks join the half's trunks above the 10T array on M5.
        for i, (net, ax) in enumerate((('VDD', aux['vdd_x']), ('VSS', aux['vss_x']))):
            x = pins[net][0]
            y = Y10 + data.height_nm + 300. + 350. * i
            b.rect('m4', x - 70., Y10, x + 70., y + 70.)
            b.rect('m4', ax - 70., Y10, ax + 70., y + 70.)
            for vx in (x, ax):
                b.via(4, vx, y)
                b.sq('m5', vx, y, 145)
            b.rect('m5', min(x, ax) - 72.5, y - 72.5, max(x, ax) + 72.5, y + 72.5)
        pins['RWL'] = (W6 / 2, yl, 'm3')
        # Wordlines lift in the gap before the first 10T column: the 10T
        # cell's own M4 feedback routes sit at its edge.
        wl_x = dx - AUX_GAP / 2
        for r in range(rows):
            _, y, layer = pins[f'WL{r}']
            b.rect('m3', wl_x - 35., y - 35., dx + 67.5, y + 35.)
            pins[f'WL{r}'] = (wl_x, y, layer)
        riser = (RISER6, tap_y)
        height = max(Y10 + data.height_nm + 1100., aux['top'])
    else:
        # The left half's RWL runs to its centre edge past the trunks.
        xe = nc * W + 1100.
        b.rect('m3', dx, yl - 35., xe + 70., yl + 35.)
        pins['RWL'] = (xe, yl, 'm3')
        if t1:
            # T1: the left row folds back on M6 from column 0's dummy to before
            # the half's supply trunks (the macro hops them on M7).
            x0, xl = dx + W / 2, min(vss_x, vdd_x) - FOLD_TRUNK_CLEAR
            b.via(3, x0, yl); b.sq('m4', x0, yl, 140)
            b.via(4, x0, yl); b.sq('m5', x0, yl, 145)
            b.via(5, x0, yl)
            b.rect('m6', x0 - 72.5, yl - 72.5, xl + 72.5, yl + 72.5)
        for r in range(rows):
            _, y, layer = pins[f'WL{r}']
            b.rect('m3', nc * W - 67.5, y - 35, xe + 70, y + 35)
            pins[f'WL{r}'] = (xe, y, layer)
        riser = None
        height = Y10 + data.height_nm
    for net in [n for n in pins if n.startswith(('BL', 'BLB'))]:
        x, y, layer = pins[net]
        pins[net] = (x, Y10, layer)
    component = Component(b.name, tuple(pins), (), tuple(
        Instance(n, tuple(source.instances[n]['pins'][p] for p in specs[n].ports), specs[n]) for n in names))
    # The left half's trunks face the controller channel: keep its M6 bridge
    # vias (channel edge, 200 nm inside the decoder gap) clear of the trunks.
    width = max(dx + data.width_nm, AUX_W) + (100. if right else 600.)
    view = CellView(component, b, width, height, pins, terminals, [], [], [])
    view.physical_fingers = fingers
    view.placements = placements
    view.array_y = (Y10 + 460., Y10 + 460. + rows * H)
    view.strap_y = Y10
    view.data_x = dx
    view.rwl_riser = riser
    view.tracking_wordline = (None if not t1 else
                              dict(fold_right=(0., FOLD_Y), gate_out=(0., yl), crossing_y=H6 + CROSS_DY) if right
                              else dict(fold_left=(min(vss_x, vdd_x) - FOLD_TRUNK_CLEAR, yl), crossing_y=H6 + CROSS_DY,
                                        trunks_x=(vss_x, vdd_x)))
    return view
