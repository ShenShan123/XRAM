"""Array, tracking (replica) column and RWL loads at the compact point-symmetric pitch.

Odd columns and odd rows mirror, so neighbours share frame-edge contacts and
WL poly pads. Every array edge is a cell row's y=0 edge and meets a well-strap
row. V2.3.2 tracking placement (TSMC-style): the right half's first slot,
beside the centre decoder, holds the tracking column, then an empty
separation slot (a cell would share its WL poly pads), then the data columns
and the empty supply-trunk slot. The RWL load row sits mirrored below the
bottom well strap, next to the IO, over both halves. The right half's load
row continues on M3 to its last data slot and folds back on M4 to a riser in
the separation slot, which feeds the active (top) tracking cells; passive
tracking wordlines tie to the row-edge VSS rails there.

With the tracking-wordline gate (T1, `XTWL_GATE` in the source) both rows
fold back to the gate below the decoder: the right fold ends in the
separation slot and drops to an M6 track below the load row, the left row
returns on M6 along its own load row, and the riser becomes the gate's
output net, fed over an M6 track along the right load row. The RWL driver's
crossing then moves up into the bottom strap row (compact_bank).
"""
from __future__ import annotations

from .components import Component, Instance, CellView
from .cell_flow import leaves
from .compact_core import make_cell, draw_strap, bitline_x, W, H, HS, Y_WL
from .full_source import FullSource, column_mux
from .lib import Builder, pya

VSS_TRUNK = 300.      # M4 trunk x offsets inside the empty column slot
VDD_TRUNK = 800.
TRACKING_SLOTS = 2    # tracking column + separation slot before the right half's data
PASSIVE_TIE = 300.    # passive tracking WL -> VSS rail stub, x inside the separation slot
RISER = 750.          # RWL M4 riser x inside the separation slot
LIFT_Y = 147.5        # bitline M2->M5 lift above the bottom strap's lower edge (horizontal M3 landing)
FOLD_END = 300.       # T1: right fold's end (M4 -> M5 drop) x inside the separation slot
FOLD_Y = -92.5        # T1: right fold's M6 track below the load row (load-row local y)
CROSS_DY = 92.5       # T1: RWL driver crossing above the bottom strap's lower edge
FOLD_TRUNK_CLEAR = 300.  # T1: left fold's M6 end before the left supply trunks (their M6 drops' pads)


def tracking_wordline(source: FullSource) -> bool:
    """V2.3.2 T1: a gate at the foot of the tracking column (XTWL_GATE) drives the riser."""
    return 'XTWL_GATE' in source.instances


def riser_net(source: FullSource) -> str:
    """Net of the active tracking cells' wordlines: RWL, or the T1 gate's output."""
    return source.instances['XTWL_GATE']['pins']['Z'] if tracking_wordline(source) else 'RWL'


def active_replica_rows(source: FullSource) -> tuple[int, ...]:
    """Use the source's contiguous active tail, preserving passive load cells."""
    pins = source.instances[f'Xsram_{source.rows}x1_replica_column']['pins']
    riser = riser_net(source)
    active = tuple(r for r in range(source.rows) if pins[f'WL{r}'] == riser)
    if (not active or len(active) > source.cols
            or active != tuple(range(source.rows - len(active), source.rows))
            or any(pins[f'WL{r}'] != (riser if r in active else 'VSS') for r in range(source.rows))):
        raise ValueError('Replica requires a contiguous active tail and grounded passive rows')
    return active


def tracking_slots(source: FullSource) -> int:
    """Column pitches before the right half's data: the tracking column and its
    separation slot, and at N:1 (N > 2) N - 2 more over the tracking periphery's
    further N/2 - 1 pair slots (decision 27)."""
    return max(TRACKING_SLOTS, column_mux(source.instances))


def make_core(layout: pya.Layout, source: FullSource, specs: dict[str, Component], core_name: str,
              column_span: tuple[int, int], auxiliary_load_y: float | None = None) -> CellView:
    """Build one full-row column half; only the right owns the tracking column.

    Both halves expose WL toward the shared centre decoder (the right one at
    its first data slot, past the tracking column) and RWL at the centre edge
    of their load rows. Local y=0 is the load row's lower edge; the bottom
    well strap starts at y=H. ``auxiliary_load_y`` (10T aux) instead places
    the load row unmirrored on its own strap at that height.
    """
    rows, cols = source.rows, source.cols
    c0, c1 = column_span
    if not 0 <= c0 < c1 <= cols or c0 % 2 or c1 % 2:
        raise ValueError('Column halves need whole column pairs, all rows and a valid column span')
    nc = c1 - c0
    has_replica = c1 == cols
    if rows < 8 or rows % 8:
        raise ValueError('Compact core needs full eight-row decoder bands')
    replica = f'Xsram_{rows}x1_replica_column'
    active = active_replica_rows(source)
    loads = [f'XRWL_LOAD_{c}' for c in range(c0, min(c1, cols - len(active)))]
    names = [core_name] + ([replica] if has_replica else []) + loads
    suffix = f'_C{c0}_{c1}'
    t1 = tracking_wordline(source) and auxiliary_load_y is None
    if tracking_wordline(source) and auxiliary_load_y is not None:
        raise ValueError('The tracking-wordline gate (T1) is implemented for the bottom load row only')
    riser_ports = [riser_net(source)] if t1 and has_replica else []
    component = Component(
        f'COMPACT_CORE_{rows}X{cols}' + suffix,
        tuple(['VDD', 'VSS'] + (['RBL', 'RBLB'] if has_replica else []) + ['RWL'] + riser_ports +
              [f'WL{r}' for r in range(rows)] + [f'{p}{c}' for c in range(c0, c1) for p in ('BL', 'BLB')]), (),
        tuple(Instance(n, tuple(source.instances[n]['pins'][p] for p in specs[n].ports), specs[n]) for n in names))
    if auxiliary_load_y is not None and specs[core_name].children:
        raise ValueError('Separated replica/load placement requires an empty data core')
    b = Builder(layout, component.name)
    n = rows
    off = tracking_slots(source) if has_replica else 0      # first data slot
    ts = off + nc                                   # supply-trunk slot
    bottom = auxiliary_load_y is None
    ys = H if bottom else 0.                        # bottom strap
    ya = ys + HS                                    # first array row
    yt = ya + n * H                                 # top strap
    yd = 0. if bottom else auxiliary_load_y         # load row
    if not bottom and yd < yt + HS:
        raise ValueError('Replica loads must clear the replica top strap')
    top = yt + HS if bottom else yd + H
    xe = (ts + 1) * W
    yl = yd + Y_WL                                  # RWL track (Y_WL = H / 2 in either mirroring)
    cache, terminals, placements, fingers = {}, {}, [], []

    def put(path, c, kind, slot, y, my):
        if kind not in cache:
            cache[kind] = make_cell(layout, c, kind)
        v = cache[kind]
        if v.component.identity != c.identity:
            raise ValueError('Mixed core cell definitions')
        mx = bool(slot % 2)
        x = (slot + 1) * W if mx else slot * W
        oy = y + H if my else y
        b.place(v.builder, x, oy, mx=mx, my=my)
        terminals.update({path + '/' + k: (x - px if mx else x + px, oy - py if my else oy + py, l)
                          for k, (px, py, l) in v.device_pins.items()})
        placements.append(dict(instance=path, x_nm=x, y_nm=oy, mirror_x=mx, mirror_y=my))
        fingers.extend(dict(device=path + '/' + d.name, finger=i, width_nm=d.width_m * 1e9 / d.fingers,
                            length_nm=d.length_m * 1e9, model=d.model, nodes=d.nodes)
                       for d in c.devices for i in range(d.fingers))

    row_y = lambda r: ya + r * H
    for path, c, m in leaves(specs[core_name], path=core_name):
        mapped = source.instances[path]['pins']
        row, col = int(mapped['WL'][2:]), int(mapped['BL'][2:])
        if 0 <= row < rows and c0 <= col < c1:
            put(path, c, 'cell', off + col - c0, row_y(row), bool(row % 2))
    if has_replica:
        for r, (path, c, m) in enumerate(leaves(specs[replica], path=replica)):
            if 0 <= r < rows:
                put(path, c, 'replica' if r in active else 'passive', 0, row_y(r), bool(r % 2))
    for k, name in enumerate(loads):
        # Mirrored below the bottom strap, so its y=0 edge meets the strap.
        put(name, specs[name], 'dummy', off + k, yd, bottom)

    # Straps: one per array edge, across data, tracking column and the empty slots.
    strap = Builder(layout, 'CMP_STRAP')
    draw_strap(strap)
    channel = Builder(layout, 'CMP_STRAP_CHANNEL')
    draw_strap(channel, channel=True)
    empty_slots = [ts] + (list(range(1, off)) if has_replica else [])
    for y0 in (ys, yt):
        data_slots = list(range(off, ts)) if auxiliary_load_y is None else []
        for slot in data_slots + ([0] if has_replica else []):
            mx = bool(slot % 2)
            b.place(strap, (slot + 1) * W if mx else slot * W, y0, mx=mx)
        for slot in empty_slots:
            b.place(channel, slot * W, y0)
        for x0 in (-100., xe):
            b.rect('pwell', x0, y0, x0 + 100, y0 + HS)
            b.rect('pplus', x0, y0 + 92.5, x0 + 100, y0 + HS - 92.5)
    if auxiliary_load_y is not None:
        # The dummy-load row sits above the taller 10T array; its own strap
        # supplies body taps without filling the empty data frame below it.
        for k in range(len(loads)):
            slot = off + k
            b.place(strap, (slot + slot % 2) * W, yd - HS, mx=bool(slot % 2))
        b.place(channel, ts * W, yd - HS)
        for x0 in (off * W - 100., xe):
            b.rect('pwell', x0, yd - HS, x0 + 100, yd)
            b.rect('pplus', x0, yd - HS + 92.5, x0 + 100, yd - 92.5)
    # Empty slots: p-well under the array rows; the trunk slot also under the load row.
    for slot in empty_slots:
        b.rect('pwell', slot * W, ya, (slot + 1) * W, yt)
    b.rect('pwell', ts * W, yd, xe, yd + H)
    edges = [ya + k * H for k in range(n + 1)]
    load_edges = [yd, yd + H]
    vss = [y + HS - 165 for y in (ys, yt)] + edges + load_edges
    if auxiliary_load_y is not None:
        vss.append(yd - 165)
    load_edge = (off + min(nc - 1, len(loads))) * W
    for y in vss:
        # From the last load column, so the RWL load row's rails reach too.
        left = ts * W if auxiliary_load_y is not None and y < yd - HS and y not in load_edges else load_edge
        b.rect('m3', left, y - 35, xe, y + 35)
    if has_replica:
        # Row-edge VSS rails continue across the separation slot (and the
        # further tracking pitches at N > 2).
        for y in edges + [y + HS - 165 for y in (ys, yt)]:
            b.rect('m3', W, y - 35, off * W, y + 35)
    vx, dx = ts * W + VSS_TRUNK, ts * W + VDD_TRUNK
    b.rect('m4', vx - 70, 0, vx + 70, top + 70)
    b.rect('m4', dx - 70, 0, dx + 70, top + 70)
    for y in vss:
        b.sq('v3', vx, y, 65)
    for y0 in ((ys, yt) if auxiliary_load_y is None else (0., yt, yd - HS)):
        # Strap VDD rail -> M4: via1 on the rail, M2 stub down to a via2 that
        # clears the strap's VSS M3 rail and the array-edge VSS rail.
        b.sq('v1', dx, y0 + 165, 65)
        b.rect('m2', dx - 35, y0 + 77.5, dx + 35, y0 + 232.5)
        b.sq('v2', dx, y0 + 145, 65)
        b.rect('m3', dx - 67.5, y0 + 110, dx + 67.5, y0 + 180)
        b.sq('v3', dx, y0 + 145, 65)
    riser = None
    if has_replica:
        # Passive tracking wordlines: M3 to a stub down onto the row's lower VSS rail.
        tie, rx = W + PASSIVE_TIE, W + RISER
        for r in range(rows):
            y = row_y(r)
            if r not in active:
                b.rect('m3', W, y + Y_WL - 35, tie + 35, y + Y_WL + 35)
                b.rect('m3', tie - 35, y, tie + 35, y + Y_WL + 35)
            else:
                b.rect('m3', W, y + Y_WL - 35, rx + 70, y + Y_WL + 35)
                b.sq('v3', rx, y + Y_WL, 65)
                if t1:
                    # T1: the riser is M5 (Antenna.metal5: its own net carries only the K gates).
                    b.sq('m4', rx, y + Y_WL, 140); b.via(4, rx, y + Y_WL); b.sq('m5', rx, y + Y_WL, 145)
        # The load row runs on M3 from the centre edge to the last data slot,
        # folds back on M4 to the riser, which climbs past the top active row
        # into the top strap (the controller's observation tap).
        xf = (ts - 1) * W + W / 2
        b.rect('m3', 0., yl - 35, xf + 70, yl + 35)
        b.sq('v3', xf, yl, 65)
        tap_y = yt + HS / 2
        if t1:
            # T1: the fold ends in the separation slot and drops on M5 to the
            # gate's M6 track below the load row. The riser is its own net, on
            # M5 from the load row (where the gate output arrives on M6 along
            # the load row) to the top strap: on M4, its area against only the
            # K tracking gates fails Antenna.metal5 at 512 rows.
            xa = W + FOLD_END
            b.rect('m4', xa - 70, yl - 70, xf + 70, yl + 70)
            b.via(4, xa, yl); b.sq('m5', xa, yl, 145)
            b.rect('m5', xa - 72.5, yd + FOLD_Y - 72.5, xa + 72.5, yl + 72.5)
            b.via(5, xa, yd + FOLD_Y); b.sq('m6', xa, yd + FOLD_Y, 145)
            b.rect('m6', 0., yd + FOLD_Y - 72.5, xa + 72.5, yd + FOLD_Y + 72.5)
            b.rect('m6', 0., yl - 72.5, rx + 72.5, yl + 72.5)
            b.via(5, rx, yl)
            b.rect('m5', rx - 72.5, yl - 72.5, rx + 72.5, tap_y + 72.5)
        else:
            b.rect('m4', rx - 70, yl - 70, xf + 70, yl + 70)
            b.rect('m4', rx - 70, yl - 70, rx + 70, tap_y + 70)
        riser = (rx, tap_y)
    else:
        b.rect('m3', load_edge, yl - 35, xe + 70, yl + 35)
        if t1:
            # T1: the left row folds back on M6 along its own load row, from
            # column 0 to before the supply-trunk slot, whose M6 supply drops
            # land at the load row in the macro; the macro hops it on M7.
            x0, xl = W / 2, ts * W + VSS_TRUNK - FOLD_TRUNK_CLEAR
            b.via(3, x0, yl); b.sq('m4', x0, yl, 140)
            b.via(4, x0, yl); b.sq('m5', x0, yl, 145)
            b.via(5, x0, yl)
            b.rect('m6', x0 - 72.5, yl - 72.5, xl + 72.5, yl + 72.5)

    # Bitlines and supplies face the periphery below each array; bitline pins
    # sit at their lift height in the bottom strap.
    lift = ys + LIFT_Y
    pins = {'VDD': (dx, 0., 'm4'), 'VSS': (vx, 0., 'm4')}
    if has_replica:
        rbl, rblb = bitline_x(0)
        pins.update({'RBL': (rbl, lift, 'm2'), 'RBLB': (rblb, lift, 'm2')})
    wl_x = off * W if has_replica else nc * W
    # The right half's RWL lift sits mid tracking column, between the
    # tracking bitlines' M5 drops (which pass the load row there).
    pins['RWL'] = (W / 2 if has_replica else xe, yl, 'm3')
    if riser_ports:
        pins[riser_ports[0]] = (*riser, 'm5')
    pins.update({f'WL{r}': (wl_x, row_y(r) + Y_WL, 'm3') for r in range(rows)})
    for c in range(c0, c1):
        xbl, xblb = bitline_x(c)
        x0 = (off + c - c0) * W
        pins.update({f'BL{c}': (x0 + xbl, lift, 'm2'), f'BLB{c}': (x0 + xblb, lift, 'm2')})
    for net, (x, y, l) in pins.items():
        b.label(l, net, x, y)
    v = CellView(component, b, xe, top, pins, terminals, [], [], [])
    v.placements = placements
    v.array_y = (ya, yt)
    v.strap_y = ys
    v.data_x = off * W
    v.rwl_riser = riser
    # T1 track ends at the core's centre edge (local): the right fold and the
    # gate output (right core), the left fold (left core); None without T1.
    v.tracking_wordline = (dict(fold_right=(0., yd + FOLD_Y), gate_out=(0., yl), crossing_y=ys + CROSS_DY)
                           if t1 and has_replica else
                           dict(fold_left=(ts * W + VSS_TRUNK - FOLD_TRUNK_CLEAR, yl), crossing_y=ys + CROSS_DY,
                                trunks_x=(ts * W + VSS_TRUNK, ts * W + VDD_TRUNK)) if t1 else None)
    v.physical_fingers = fingers
    return v
