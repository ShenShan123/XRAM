"""TIME_CONTROL below the shared decoder of a compact bank.

The bank is column-split around a centre decoder when 64 <= rows <= cols
and keeps one column span right of a left-edge decoder otherwise (V2.3.2,
`column_split`); the controller sits below the decoder in both.

Data registers stay under their own half-arrays with their bottom edges
aligned to the controller; by default they abut the write band on its VSS
rail. Large controllers use spare lower decoder rows, widened by a decoder
left pad rather than a gap beside the decoder; generate() picks the register
gap and pad with the smallest estimated macro area. The replica (tracking)
wordline driver sits below the decoder beside the right core, at the RWL
load row next to the IO (V2.3.2), and takes wl_en from the decoder's bottom band.
The bank uses M1-M6; controller routing and macro input escapes reach M10.
"""
from __future__ import annotations
from math import ceil, floor
from pathlib import Path
from typing import Optional, Sequence, Union
import hashlib, json, re, shutil

from .components import Component, Instance, CellView, read_component
from .full_source import flatten, column_mux
from .dense_views import write_view, expand
from .dense_aux import make_aux
from .dense_slots import make_register_latch_slot
from .compact_slots import GEOMETRY, WIDTH as SLOT_W
from .compact_bank import SELECT_CROSSING, build as build_bank, excluded_instances
from .compact_array import FOLD_TRUNK_CLEAR
from .lib import Builder, new_layout, pya, u
from .time_control import make_control, units, centre_lanes_used, _centre_policy, _area_frame, SLICE_CAP
from . import macro_control
from .macro_control import Planner, bank_conductor, snap, GRID
from .power_grid import add_grid
from .router import RoutingError
from sram_compiler.interconnect import column_split
from sram_compiler.subcircuits.decoder import decode_tracking_trunks

MIN_COLUMN_FRAME = 20600.          # smallest routed controller frame; larger sources use the fit search
OVERLAP_MIN_FRAME = 24500.         # ... for overlapped-recovery controllers: their ~215 band units at
                                   # 16-32 rows took 150-250+ rip-ups (or none converged) in 22-23.6 um
                                   # frames and route in under 60 at 24.5 um
MUX_FRAME_EXTRA = {2: 0., 4: 1800., 8: 3600.}   # N:1 minimum-frame widening (more select trunks and
                                   # units): 32x32 4:1 at 24.5 um (0.28 units/um2) did not route in 3 h and
                                   # routes at 26.3 um (2:1's 0.26); 8:1 (+16 units) gets 28.1 um (6T 32x64
                                   # routes in 28 rip-ups; 6T 32x32 stays congested, an open item)
COLUMN_CONTROL_DROP = 0.           # align controller and data-register bottom edges


TRUNK_GAP = 600.
TOP_GAP = 1000.
REG_GAP = 0.                       # register band abuts the write band on their shared VSS rail
# Taller controller bands considered by generate(): below 280 nm the two VSS
# M4 bars would sit closer than their spacing without merging.
REG_GAPS = (0.,) + tuple(300. + 100. * k for k in range(21))
FRAME_X = 35.
RETURN_SPACE = 800.
SLICE_CAP_MIN_COLS = 257         # V2.3.1: slice the FakeRAM controller's widest gates (time_control.SLICE_CAP)
                                 # in the 512-column class (257-512 columns share its controller drivers)
LANE_SAVING = 1000.                # least width the decoder lanes must save to be used
ROUTE_SLACK = 400.                 # band height a minimum-width frame keeps beyond its placement fit
FRAME_ATTEMPTS = 4                 # frame candidates tried, by estimated area, before a routing failure is final
DRIVE_SPACE = 300.
ROUTER_LAYERS = ('m4', 'm5', 'm6', 'm7', 'm8', 'm9')
M10_HALF, M10_SPACE = 402.5, 800.
# V2.3.2 T4 (decision 15): the dummy decode path's trunks are M5 hairpins in
# the decoder's left pad at its trunk pitch; their wire models stay apart.
T4_PATH = 'DECODE_TRACKING_PATH_'
T4_WIRE = re.compile(r'^Rwire_(?:LAUNCH_line|EN\d+_line|TRACK)_', re.I)
T4_PITCH = 300.


def _imported(ly: pya.Layout, directory: Path, m: dict) -> Builder:
    src = new_layout(); src.read(str(directory / 'full_macro.gds'))
    cell = Builder(ly, m['primary']); cell.cell.copy_tree(src.cell(m['primary']))
    return cell


def _dummy_wire(definition: str, element: str) -> bool:
    """T4: a dummy decode path trunk, drawn as a hairpin between its ends."""
    return definition.upper().startswith(T4_PATH) and bool(T4_WIRE.match(element))


def _read_controller(deck: Union[str, Path]) -> Component:
    return read_component(deck, 'XTIME_CONTROL', allow_passives=True, keep_wire=_dummy_wire)


def _dummy_trunks(tc: Component, rows: int) -> list[tuple[str, str, str, float, float]]:
    """(trunk, driver net, receiver net, rows to the receiver, rows past it) of
    the T4 dummy decode path inside TIME_CONTROL; empty without one."""
    found = [i for i in tc.children if i.component.name.upper().startswith(T4_PATH)]
    if not found:
        return []
    if len(found) > 1:
        raise ValueError('TIME_CONTROL holds more than one dummy decode path')
    inst = found[0]
    ports = dict(zip(inst.component.ports, inst.nodes))
    net = lambda n: ports.get(n, f'{inst.name}/{n}')
    return [(name, net(d), net(r), to, past) for name, (d, r, to, past) in decode_tracking_trunks(rows).items()]


def _dummy_pad(trunks: list) -> float:
    """Decoder left pad that holds the T4 hairpin tracks (two per trunk, one
    more for a line that runs past its receiver)."""
    return T4_PITCH * (1 + sum(2 + (past > 0) for *_, past in trunks)) if trunks else 0.


def _dummy_hairpins(P: Planner, bank: Builder, bm: dict, trunks: list, foot_y: float,
                    frame_x: float) -> tuple[dict, dict, list]:
    """Draw the T4 trunks as M5 hairpins in the decoder's left pad.

    Each trunk rises from its driver's foot to half its driver-to-receiver
    length, turns and returns to its receiver's foot; a line that runs past
    its receiver (LAUNCH) continues from that foot up a third track. Tracks
    sit at the decoder's 300 nm trunk pitch on the router grid, leftward from
    the first decoder trunk. Returns the feet {net: (x, y)}, receiver aliases
    {receiver: driver} and link records.
    """
    pitch = bm['core_pitch_nm']['row']
    dx0, _, dx1, top = bm['decoder_bbox_nm']
    window = pya.Box(u(dx0), u(foot_y - 300.), u(dx1), u(top))
    nm = bank.cell.layout().dbu * 1000
    m5 = ((pya.Region(bank.cell.begin_shapes_rec_overlapping(bank.li('m5'), window)) + P.drawn['m5'])
          & pya.Region(window)).merged()
    if m5.is_empty():
        raise ValueError('T4: no decoder M5 trunk above the controller')
    # The first trunk's riser may snap 50 nm left: the nearest foot keeps 300 nm to it.
    first = min(pg.bbox().left for pg in m5.each()) * nm + 72.5
    x = frame_x + floor((first - T4_PITCH - GRID - frame_x) / GRID) * GRID
    feet, alias, links = {}, {}, []
    for name, driver, receiver, to, past in trunks:
        leg, stub = to * pitch / 2, past * pitch
        tracks = [x - T4_PITCH * k for k in range(2 + (past > 0))]
        x = tracks[-1] - T4_PITCH
        high = foot_y + max(leg, stub)
        if high > top - 300.:
            raise ValueError(f'T4 trunk {name} ({to * pitch:.0f} nm) exceeds the decoder height')
        for tx in tracks:
            strip = pya.Region(pya.Box(u(tx - 212.5), u(foot_y - 212.5), u(tx + 212.5), u(high + 212.5)))
            if tx - 212.5 < dx0 or not (strip & m5).is_empty():
                raise ValueError(f'T4 trunk {name}: no clear M5 track at x = {tx:.0f} (decoder pad too narrow)')
        xd, xr = tracks[0], tracks[1]
        P.wire(driver, 'm5', [(xd, foot_y), (xd, foot_y + leg), (xr, foot_y + leg), (xr, foot_y)])
        if past > 0:
            P.wire(driver, 'm5', [(xr, foot_y), (tracks[2], foot_y), (tracks[2], foot_y + stub)])
        feet[driver], feet[receiver] = (xd, foot_y), (xr, foot_y)
        alias[receiver] = driver
        links.append(dict(dummy_trunk=name, driver=driver, receiver=receiver, x_nm=tracks,
                          route=f'M5 hairpin {to * pitch:.0f} nm' + (f' + {stub:.0f} nm past the receiver' if past else '')))
    return feet, alias, links


def _register_slot(layout, deck):
    tc = _read_controller(deck)
    registers = [(p, c, m) for p, c, m in units(tc) if p.startswith('Xdff_buf_data/')]
    latch = read_component(deck, 'XD_LATCH_0')
    buffer = read_component(deck, 'XRD_BUF_0')
    return tc, registers, make_register_latch_slot(layout, 'CMP_REGISTER_LATCH_SLOT', registers[0][1], latch,
                                                   buffer, geometry=GEOMETRY)


def _register_origin(rs, gap: Optional[float] = None) -> tuple[float, float]:
    gap = REG_GAP if gap is None else gap
    c_rel = rs.pins['CLK'][0][1]
    if not gap:
        # Exact abutment: a grid-snapped clock bar would open a sub-rule
        # sliver between the two VSS rails.
        return -rs.height, c_rel - rs.height
    clock_y = ((-gap - rs.height + c_rel) // GRID) * GRID
    return clock_y - c_rel, clock_y


def _band_rows(bank: Builder, bm: dict) -> list[tuple]:
    """(y, first, conductors, scale) of every compact decoder band's lower
    gate row, from actual metal: the frame-local x of its first device or
    M2/M3 shape and its frame-local M4/M5 regions before that x.
    """
    dx, dy, right, top = bm['decoder_bbox_nm']
    frame_x = dx + FRAME_X
    scale = bank.ly.dbu * 1000
    bounds = pya.Box(u(frame_x + 300.), u(dy), u(right), u(top))
    layers = {layer: (pya.Region(bank.cell.begin_shapes_rec_overlapping(bank.li(layer), bounds)) & pya.Region(bounds)).merged()
              for layer in ('active', 'poly', 'm2', 'm3', 'm4', 'm5')}
    rows = []
    for band in range(bm['rows'] // 8):
        y = dy + band * bm.get('decoder_band_nm', 3160.)
        left = frame_x + 300.
        box = pya.Region(pya.Box(u(left), u(y + 210.), u(right), u(y + 1365.)))
        first = right
        for layer in ('active', 'poly', 'm2', 'm3'):
            hits = layers[layer] & box
            if not hits.is_empty():
                first = min(first, hits.bbox().left * scale)
        window = pya.Region(pya.Box(u(left), u(y), u(first), u(y + 1365.)))
        keep = {layer: (layers[layer] & window).moved(-u(frame_x), 0) for layer in ('m4', 'm5')}
        rows.append((y, first - frame_x, keep, scale))
    return rows


def _lanes(rows: Sequence[tuple], pad: float = 0.) -> list[tuple]:
    """Controller lanes of `_band_rows` after an extra decoder left pad.

    A pad shifts every decoder shape right, so each row's free stretch and
    its conductors move by the same amount. Lanes narrower than 2 um are
    left to the decoder.
    """
    lanes = []
    for y, first, regions, scale in rows:
        width = floor((first + pad - 500.) / GRID) * GRID
        if width < 2000.:
            continue
        window = pya.Region(pya.Box(u(300.), u(y), u(width), u(y + 1365.)))
        keep = [(layer, pg.bbox().left * scale, pg.bbox().right * scale)
                for layer in ('m4', 'm5') for pg in (regions[layer].moved(u(pad), 0) & window).each()]
        lanes.append((y, width, keep))
    return lanes


def _column_lanes(bank: Builder, bm: dict) -> list[tuple]:
    """Unoccupied bottom gate rows of compact decoder bands, from actual metal.

    Mirrored upper rows and rows crossed by lower-metal predecode buses are
    excluded. Controller accesses also avoid every M4/M5 decoder conductor.
    """
    return _lanes(_band_rows(bank, bm))


def _fits(tc: Component, width: float, band: tuple[float, float], compact_registers: bool = False,
          lanes: Sequence[tuple] = (), share_completion: bool = False, completion_source_order: bool = False) -> bool:
    try:
        used, _ = centre_lanes_used(tc, width, ('Xdff_buf_data/',), band, lanes, compact_registers,
                                    share_completion, completion_source_order)
        return used <= len(lanes)
    except ValueError:              # gates overflow the band and available decoder lanes
        return False


RWL_RIGHT_GAP = 100.               # tracking-row driver clearance before the decoder gap


def _bottom_rwl_x(bm: dict, width_nm: float) -> float:
    """Left edge of the tracking-row driver, right-aligned before the right core
    (outside the controller frame, which ends 2250 nm left of the core)."""
    return bm['array_origin_nm'][0] - 225. - RWL_RIGHT_GAP - width_nm


def _bottom_rwl(ly: pya.Layout, P: Planner, bank: Builder, bm: dict, deck: Union[str, Path], shift: float = 0.):
    """Tracking (replica) wordline driver below the decoder, beside the right core.

    Mirrored, so its VDD rail lies on the bank's decoder VDD bar (core origin
    - 600 nm) and its VSS rail, on top, drops on M2 to the VSS bar (- 300 nm).
    A ties to VDD; B rises on M3 to the decoder's bottom-band wl_en M2 line;
    Z rises on M3 to the RWL M6 crossing at the load row. B's M3 jogs below
    the decoder to the nearest x where its riser clears the decoder metal.
    Returns (view, origin, pins), origin being the mirrored placement point (x, top).
    ``shift`` moves it left (V2.3.2 T1: the tracking-wordline gate takes its place).
    """
    rwl_v = make_aux(ly, read_component(deck, 'XRWL'), False, compact=True)
    dx, ay, dright, dtop = bm['decoder_bbox_nm']
    cy = bm['core_geometry']['origin_y_nm']
    vdd_y, vss_y = cy - 600., cy - 300.
    top = vdd_y + rwl_v.pins['VDD'][1]
    line_y = ay + 105.                       # compact_decoder wlen_y(0, False)
    rwl_y = bm['rwl_pin_nm'][1]
    if top > ay - 100. or not top - rwl_v.height_nm < rwl_y < top:
        raise ValueError('Tracking-row driver does not fit below the decoder at the RWL row')

    def shapes(layer: str, b_: pya.Box) -> pya.Region:
        return (pya.Region(bank.cell.begin_shapes_rec_overlapping(bank.li(layer), b_)) & pya.Region(b_)).merged()

    def box(x0: float, y0: float, x1: float, y1: float) -> pya.Box:
        return pya.Box(u(min(x0, x1)), u(min(y0, y1)), u(max(x0, x1)), u(max(y0, y1)))
    x = _bottom_rwl_x(bm, rwl_v.width_nm) - shift
    pins = {n: (x + px, top - py, l) for n, (px, py, l) in rwl_v.pins.items()}
    bx, by, _ = pins['B']
    jog_y = ay - 120.                        # M3 jog below the decoder's bottom-edge risers

    def clear_riser(xr: float) -> bool:
        # The via2 needs the line around it, 35 nm beyond each side along it.
        span = box(xr - 67.5, line_y - 32.5, xr + 67.5, line_y + 32.5)
        line = shapes('m2', span)
        # M3 keeps 70 nm and the via2 85 nm (Via2.2) from the decoder's own risers.
        return (line.count() == 1 and (pya.Region(span) - line).is_empty()
                and shapes('m3', box(xr - 125., jog_y - 70., xr + 125., line_y + 105.)).is_empty()
                and shapes('v2', box(xr - 120., line_y - 120., xr + 120., line_y + 120.)).is_empty()
                and shapes('m2', box(xr - 105., line_y + 37.5, xr + 105., line_y + 105.)).is_empty()
                and shapes('m2', box(xr - 105., line_y - 105., xr + 105., line_y - 37.5)).is_empty())
    # Nearest clear site first; the T1 shift can put B left of a narrow bottom-band line.
    xr = next((c for c in (bx + sign * 5. * k for k in range(4000) for sign in (-1, 1)) if clear_riser(c)), None)
    if xr is None or not shapes('m3', box(min(bx, xr) - 105., jog_y - 70., max(bx, xr) + 105., jog_y + 70.)).is_empty():
        raise ValueError('No clear wl_en riser for the tracking-row driver below the decoder')
    b = P.b
    b.place(rwl_v.builder, x, top, my=True)
    # B: wl_en from the bottom band's M2 line (near end), on M3 with a jog below the decoder.
    P.wire('wl_en', 'm3', [(bx, by), (bx, jog_y), (xr, jog_y), (xr, line_y)])
    P.rect('v2', xr - 32.5, line_y - 32.5, xr + 32.5, line_y + 32.5)
    P.rect('m3', xr - 35., line_y - 70., xr + 35., line_y + 70.)
    # Z: up to the RWL crossing (T1: in the bottom strap row, above the fold tracks).
    zx, zy, _ = pins['Z']
    t1 = bm.get('tracking_wordline_nm')
    cross_y = t1['crossing_y'] if t1 else rwl_y
    P.wire('RWL', 'm3', [(zx, zy), (zx, cross_y)]); P.stack('RWL', zx, cross_y, 3, 6)
    if not bm['column_split']:
        # Unsplit bank: no left load row to cross to; M6 to the tracking column's RWL lift.
        P.wire('RWL', 'm6', [(zx, cross_y), (bm['rwl_pin_nm'][0], cross_y)])
    # A tied high; the VDD rail joins the decoder VDD bar below.
    ax, ay_, _ = pins['A']; vx, vy, _ = pins['VDD']
    P.wire('VDD', 'm3', [(ax, ay_), (ax, vy)]); P.stack('VDD', ax, vy, 1, 4)
    # VSS rail: extend left, drop on M2 to the VSS bar.
    sx, sy, _ = pins['VSS']
    tx = x - 230.
    P.rect('m1', tx - 70., sy - 35., sx, sy + 35.)
    P.stack('VSS', tx, sy, 1, 2)
    P.wire('VSS', 'm2', [(tx, sy), (tx, vss_y)]); P.stack('VSS', tx, vss_y, 2, 4)
    return rwl_v, (x, top), pins


TWL_GAP = 400.                     # T1: the RWL driver's right edge before the gate's VSS drop (x - 230 nm)
FOLD_DROP = 1745.                  # T1: right fold's M5 drop left of the right core: right of the controller
                                   # channel's M5 stacks (cx - 2100), left of the trunks' M6 (cx - 150 - 300 i)
FOLD_TAP_X = 3500.                 # T1: left fold's M7 tap, right of the frame's left edge. Beside the
                                   # right-edge return pins (frame right - 2700) the 32x32 frame did not route.
A_JOG = 300.                       # T1: gate input A's M3 jog left at the RWL height (clear of B's landing)


def _bottom_twl(ly: pya.Layout, P: Planner, bank: Builder, bm: dict, v: CellView):
    """V2.3.2 T1 tracking-wordline gate (XTWL_GATE) beside the right core, where
    the RWL driver sat (the driver moves left, `_bottom_rwl(shift=...)`).

    Same cell and mirroring as the RWL driver: VDD rail on the decoder VDD bar,
    VSS rail dropping on M2 to the VSS bar (both rails extended left, outside
    the cell). A takes the left fold (M6 along the RWL height from the left
    core), B the right fold (M6 below the load row from the separation slot,
    extended left to the fold's M5 drop outside the controller frame), and Z
    feeds the riser over the M6 track along the right load row. Both folds
    collapse into RWL for LVS, so the netlist's A/B order is free.
    Returns (origin, pins, drop_x).
    """
    t1 = bm['tracking_wordline_nm']
    dx, ay, _, _ = bm['decoder_bbox_nm']
    cy = bm['core_geometry']['origin_y_nm']
    vdd_y, vss_y = cy - 600., cy - 300.
    top = vdd_y + v.pins['VDD'][1]
    x = _bottom_rwl_x(bm, v.width_nm)
    pins = {n: (x + px, top - py, l) for n, (px, py, l) in v.pins.items()}
    (lx, ly_), (rx_, ry_), (gx, gy) = t1['fold_left'], t1['fold_right'], t1['gate_out']
    if x - 300. < lx or top > ay - 100.:
        raise ValueError('Tracking-wordline gate does not fit below the decoder')

    def clear(layer: str, x0: float, y0: float, x1: float, y1: float) -> bool:
        b_ = pya.Box(u(min(x0, x1)), u(min(y0, y1)), u(max(x0, x1)), u(max(y0, y1)))
        return (pya.Region(bank.cell.begin_shapes_rec_overlapping(bank.li(layer), b_)) & pya.Region(b_)).is_empty()
    for layer in ('m1', 'm2', 'm3', 'active', 'poly'):
        if not clear(layer, x - 300., top - v.height_nm - 100., x + v.width_nm + 100., top + 100.):
            raise ValueError(f'Tracking-wordline gate site overlaps bank {layer}')
    P.b.place(v.builder, x, top, my=True)
    # Rails: VDD and VSS extended left of the cell, each dropping onto its decoder bar.
    tx = x - 230.
    for net, rail_y, bar_y in (('VDD', pins['VDD'][1], vdd_y), ('VSS', pins['VSS'][1], vss_y)):
        P.rect('m1', tx - 70., rail_y - 35., pins[net][0], rail_y + 35.)
        if net == 'VDD':
            P.stack('VDD', tx, rail_y, 1, 4)
        else:
            P.stack('VSS', tx, rail_y, 1, 2)
            P.wire('VSS', 'm2', [(tx, rail_y), (tx, bar_y)]); P.stack('VSS', tx, bar_y, 2, 4)
    # A: left fold, B: right fold, Z: riser feed. The decoder supply bars (M4 at
    # core origin - 300/- 600) and the PRE bar below them leave M4 room for B's
    # landing only just above the VSS bar, at the fold track's top edge; A's M3
    # climbs to the RWL height and jogs left, clear of B's landing and of the
    # cell's own M3 (pins and the inverter input sit lower).
    (ax, ay_, _), (bx, by, _), (zx, zy, _) = pins['A'], pins['B'], pins['Z']
    a_land = ax - A_JOG
    P.wire('RWL', 'm3', [(ax, ay_), (ax, ly_), (a_land, ly_)]); P.stack('RWL', a_land, ly_, 3, 6)
    # The left fold hops the left supply trunks on M7: their M6 drops from the
    # periphery land on the core trunks at the load row's lower edge.
    hop = max(t1['left_trunks_x']) + FOLD_TRUNK_CLEAR
    P.stack('RWL', lx, ly_, 6, 7); P.wire('RWL', 'm7', [(lx, ly_), (hop, ly_)]); P.stack('RWL', hop, ly_, 6, 7)
    P.wire('RWL', 'm6', [(hop, ly_), (a_land, ly_)])
    # Cell M3 in macro coordinates (mirrored about its top); the wide drivers of
    # the 512-column class run A's M3 as a bus under B's pin.
    cell_m3 = pya.Region(v.builder.cell.begin_shapes_rec(v.builder.li('m3'))).transformed(
        pya.Trans(pya.Trans.M0, u(x), u(top)))
    def m3_clear(net_x: float, net_y: float, box: pya.Box) -> bool:
        own = cell_m3.interacting(pya.Region(pya.Box(u(net_x) - 1, u(net_y) - 1, u(net_x) + 1, u(net_y) + 1)))
        return (pya.Region(box).sized(u(70.)) & (cell_m3 - own)).is_empty()
    b_land = vss_y + 285.
    if not m3_clear(bx, by, pya.Box(u(bx - 35.), u(b_land - 70.), u(bx + 35.), u(b_land + 70.))):
        # B's own pin, then M6 down to the fold track (clear of A's landing and of
        # the RWL-height tracks, which end at A's landing and start at Z).
        b_land = by
    if b_land - 70. < vss_y + 70. + 140.:
        raise ValueError('Tracking-wordline gate B landing does not fit above the decoder VSS bar')
    if not m3_clear(ax, ay_, pya.Box(u(ax - 35.), u(min(ay_, ly_)), u(ax + 35.), u(max(ay_, ly_)))):
        raise ValueError("Tracking-wordline gate A riser crosses the cell's other M3")
    P.stack('RWL', bx, b_land, 3, 6)
    if b_land - 72.5 > ry_ + 72.5:
        P.wire('RWL', 'm6', [(bx, b_land), (bx, ry_)])
    drop_x = rx_ - FOLD_DROP
    P.wire('RWL', 'm6', [(min(bx, drop_x), ry_), (rx_, ry_)]); P.stack('RWL', drop_x, ry_, 5, 6)
    P.wire(t1['riser_net'], 'm3', [(zx, zy), (zx, gy)]); P.stack(t1['riser_net'], zx, gy, 3, 6)
    P.wire(t1['riser_net'], 'm6', [(zx, gy), (gx, gy)])
    return (x, top), pins, drop_x


def build(deck: Union[str, Path], output: Union[str, Path], bank_dir: Union[str, Path],
          reg_gap: Optional[float] = None) -> dict:
    """Integrate TIME_CONTROL, registers, RWL driver and latch with a bank.

    ``reg_gap`` (nm) separates the data registers from the write band;
    the default REG_GAP abuts them on their shared VSS rail.
    """
    reg_gap = REG_GAP if reg_gap is None else reg_gap
    source = flatten(deck); rows, cols = source.rows, source.cols
    macro_control._conductors.clear()
    ratio = column_mux(source.instances)       # N:1 column mux: one word bit per N columns
    groups = cols // ratio
    if 'XD_LATCH_0' not in source.instances:
        raise ValueError('The macro needs the FakeRAM source (one output latch per word bit)')
    # One output latch per word bit, each on its own group's sense output and enable.
    for k in range(groups):
        latch_k, sense_k = source.instances[f'XD_LATCH_{k}']['pins'], source.instances[f'XSENSEAMP_{k}']['pins']
        buffer_k = source.instances[f'XRD_BUF_{k}']['pins']
        if (latch_k['D'] != sense_k['Q'] or latch_k['EN'] != sense_k['EN']
                or buffer_k['A'] != latch_k['Q'] or buffer_k['Z'] != f'rd_out[{k}]'):
            raise ValueError(f'XD_LATCH_{k} must latch its own group sense output on its own enable '
                             f'and drive rd_out[{k}] through XRD_BUF_{k}')
    latch_c = read_component(deck, 'XD_LATCH_0')
    buffer_c = read_component(deck, 'XRD_BUF_0')
    bank_dir = Path(bank_dir)
    bm = json.loads((bank_dir / 'layout.json').read_text())
    if bm['source_deck_sha256'] != hashlib.sha256(Path(deck).read_bytes()).hexdigest():
        raise ValueError('Bank does not match the source deck')
    if hashlib.sha256((bank_dir / 'full_macro.gds').read_bytes()).hexdigest() != bm['layout_sha256']:
        raise ValueError('Bank GDS differs from its layout manifest')
    pair_pitch = bm.get('peripheral_pair_pitch_nm', SLOT_W)
    column_pitch = bm['core_pitch_nm']['column']
    split = bm.get('split')
    if (set(bm.get('excluded_instances', [])) != set(excluded_instances(source.instances))
            or not split or split.get('axis') not in ('columns', 'none') or 'controller_channel_nm' not in bm):
        raise ValueError('Controller integration requires a compact bank with a controller channel')
    # V2.3.2: one floorplan rule for netlist and layout (64 <= rows <= cols splits).
    halves = column_split(rows, cols)
    if bm.get('column_split', True) != halves or (split['axis'] == 'columns') != halves:
        raise ValueError(f'Bank floorplan (split axis {split["axis"]}) disagrees with the column-split rule for '
                         f'{rows}x{cols}')
    ly = new_layout(); b = Builder(ly, f'OPENYIELD_COMPACT_{rows}X{cols}'); P = Planner(b)
    bank = _imported(ly, bank_dir, bm); b.place(bank)
    bp = bm['external_pins']; cx, ay = bm['array_origin_nm']
    cy = bm['core_geometry']['origin_y_nm']   # core origin: the RWL load row's lower edge (V2.3.2)
    rdx = bm['right_data_origin_nm']          # right half's first data column, past the tracking slots
    right_groups = groups // 2 if halves else groups   # word bits right of the decoder
    right_cols = cols // 2 if halves else cols         # data columns right of the decoder
    if bm.get('column_mux', 2) != ratio:
        raise ValueError(f'Bank column mux {bm.get("column_mux", 2)}:1 differs from the {ratio}:1 source')
    frame_x = bm['decoder_bbox_nm'][0] + FRAME_X
    endpoints = {}; links = []
    def endpoint(net, point, alias=None):
        endpoints.setdefault(net, []).append((point, alias or net))

    # 1. Data registers folded into their column slots below the write band.
    tc, registers, rs = _register_slot(ly, deck)
    share_completion, completion_source_order, short_self_timed = _centre_policy(tc, rows, cols)
    by_q = {m['Q']: (p, c, m) for p, c, m in registers}
    if (len(registers) != groups
            or any(c.identity != registers[0][1].identity for _, c, _ in registers)):
        raise ValueError('Every word bit needs one identical source register')
    reg_y, clock_y = _register_origin(rs, reg_gap)
    if not reg_gap:
        (top_net, top_y), (low_net, low_y) = rs.supplies[-1], bm['write_supplies'][0]
        if (top_net, top_y, low_y) != (low_net, rs.height, 0.):
            raise ValueError('Abutting register and write bands need one shared supply rail')
    terminals, physical, reg_pins = {}, [], {}
    clock_xs = []
    risers = []
    for pair in range(groups):
        # Under the word's column group's first slot (N:1: the group spans N/2 slots).
        c = ratio * pair
        x = c * column_pitch if c < cols - right_cols else rdx + (c - cols + right_cols) * column_pitch
        b.place(rs.builder, x, reg_y)
        roles = {}
        # Word bit `pair`: its register (L) feeds both column buffers; its
        # output latch (U) takes the group's sense output and enable on M5
        # risers and drives rd_out[pair] at the band's bottom edge.
        q = f'DIN_dff{pair}'
        if bp[q][0] != x + rs.pins['L.Q'][0][0]:
            raise ValueError(f'{q}: register Q track is not under its buffer input')
        path, c, m = by_q[q]
        roles.update(L='XTIME_CONTROL/' + path, U=f'XD_LATCH_{pair}', B=f'XRD_BUF_{pair}')
        dx, dy, layer = rs.pins['L.D'][0]
        reg_pins[m['D']] = (x + dx, reg_y + dy, layer)
        ox, oy, olayer = rs.pins['B.Z'][0]
        reg_pins[f'rd_out[{pair}]'] = (x + ox, reg_y + oy, olayer)
        qx, qy, qlayer = rs.pins['L.Q'][0]
        if reg_y + qy + 70. < bp[q][1] - 70.:
            if qlayer != 'm3' or bp[q][2] != 'm3':
                raise ValueError(f'{q}: register bridge requires aligned M3 accesses')
            P.wire(q, 'm3', [(x + qx, reg_y + qy), tuple(bp[q][:2])])
        endpoint(q, (bp[q][0], reg_y + rs.height, 'm3')); endpoint(q, tuple(bp[q]))
        sa = f'SA_Q{pair}'
        sx, sy, _ = bp[sa]
        lx, ly_ = x + rs.pins['U.D'][0][0], reg_y + rs.pins['U.D'][0][1]
        ex, ey = x + rs.pins['U.EN'][0][0], reg_y + rs.pins['U.EN'][0][1]
        risers.append((pair, (sa, (sx, sy), (lx, ly_)), ('s_en', (ex, ey))))
        for key, (px, py, layer) in rs.terminals.items():
            role, rest = key.split('.', 1); terminals[roles[role] + '/' + rest] = (x + px, reg_y + py, layer)
        for f in rs.fingers:
            role, rest = f['device'].split('.', 1); gx, gy = f['gate_xy_nm']
            physical.append(dict(f, device=roles[role] + '/' + rest, gate_xy_nm=(x + gx, reg_y + gy)))
        clock_xs.append(x + rs.pins['CLK'][0][0])
    # Per word bit: the sense output leaves its slot's clear M4 window on
    # M4, then drops on M5 to the latch D landing; s_en drops on M5 from
    # its sense-slot bar to the latch enable (the schematic's EN tap).
    sen_bars = bm['control_bars_nm']['s_en']
    if len(sen_bars) != 1:
        raise ValueError('FakeRAM latches expect one s_en bar')
    sen_y = sen_bars[0]
    for pair, (sa, (sx, sy), (lx, ly_)), (_, (ex, ey)) in risers:
        P.stack(sa, sx, sy, 3, 4)
        P.wire(sa, 'm4', [(sx, sy), (lx, sy)], 140.)
        P.stack(sa, lx, sy, 4, 5)
        P.wire(sa, 'm5', [(lx, sy), (lx, ly_)])
        endpoint(sa, (sx, sy, 'm3')); endpoint(sa, (lx, ly_, 'm5'))
        bank_conductor(bank.cell, 'm4', ex, sen_y)
        P.stack('s_en', ex, sen_y, 4, 5)
        P.wire('s_en', 'm5', [(ex, sen_y), (ex, ey)])
        endpoint('s_en', (ex, sen_y, 'm4')); endpoint('s_en', (ex, ey, 'm5'))
        links.append(dict(word_bit=pair, route='M5 risers: sense output and s_en to the output latch'))
    trunks = dict(bm['supply_trunks_nm'])
    def register_bar(net: str, yy: float) -> None:
        tx = trunks[net]
        left, right = bm['controller_channel_nm']
        if bm.get('left_supply_trunks_nm'):
            lx = bm['left_supply_trunks_nm'][net]
            if halves:
                P.wire(net, 'm4', [(0., yy), (lx, yy)], 140.)
            P.stack(net, lx, yy, 4, 6)
            top = min(y for n, y in bm['write_supplies'] if n == net)
            P.wire(net, 'm6', [(lx, yy), (lx, top)])
            P.wire(net, 'm6', [(right - 1000., yy), (right, yy)])
            P.stack(net, right, yy, 4, 6)
        else:
            P.wire(net, 'm4', [(0., yy), (left, yy)], 140.)
            P.wire(net, 'm6', [(left, yy), (right, yy)])
            for sx in (left, right): P.stack(net, sx, yy, 4, 6)
        P.wire(net, 'm4', [(right, yy), (tx, yy)], 140.)
        P.stack(net, tx, yy, 4, 6)
    for net, y in rs.supplies:
        tx = trunks[net]; yy = reg_y + y
        register_bar(net, yy)
    for net, tx in trunks.items():
        x0, y0, x1, y1 = bank_conductor(bank.cell, 'm6', tx, bp[net][1])
        low = min(reg_y + y for n, y in rs.supplies if n == net)
        if low < y0 + 72.5: P.wire(net, 'm6', [(tx, y0 + 72.5), (tx, low)])
        endpoint(net, (tx, low, 'm6'))
    channel_sites = []
    left, right = bm['controller_channel_nm']
    middle = (left + right) / 2
    supply_site = right - 500. if bm.get('left_supply_trunks_nm') else middle
    # Unsplit N > 2: a select bar crosses only the channel's right end (compact_bank).
    select_site = right - SELECT_CROSSING / 2
    channel_sites = [(net, select_site if not halves and ratio > 2 and net.startswith('SEL') else middle, y)
                     for net, ys in bm['control_bars_nm'].items() for y in ys]
    channel_sites += [(net, supply_site, y) for net, y in bm['write_supplies']]
    channel_sites += [(net, supply_site, reg_y + y) for net, y in rs.supplies]
    channel_sites += [(net, supply_site, y) for net, ys in bm['supply_bars_nm'].items() for y in ys]
    # Unsplit: no register left of the controller; the clock M6 starts at the
    # controller's clk_buf pin (its frame's right edge, as planned below).
    clock_x0 = left if halves else frame_x + snap(min(bm['control_trunks_nm'].values()) - TRUNK_GAP - frame_x) - 100.
    P.wire('clk_buf', 'm6', [(clock_x0, clock_y), (min(bm['control_trunks_nm'].values()) - 300., clock_y)])
    channel_sites.append(('clk_buf', middle if halves else clock_x0, clock_y))
    channel_m6 = pya.Region(b.cell.begin_shapes_rec(ly.layer(21, 0))).merged()
    channel_sites = [(n, x, y) for n, x, y in channel_sites
                     if any(pg.inside(pya.Point(u(x), u(y))) for pg in channel_m6.each())]

    # 2. Interface heights from the bank conductors. Each control net has its
    #    own M6 trunk; return pins are spread at RETURN_SPACE on the block edge.
    ctl = bm['control_trunks_nm']
    def trunk(net):
        return bank_conductor(bank.cell, 'm6', ctl[net], bp[net][1])
    drives = {}
    DRIVES = ('PRE', 'w_en', 's_en', 'sa_iso') + tuple(f'SEL{i}' for i in range(ratio))
    for net in DRIVES:
        _, y0, _, y1 = trunk(net)
        middle = (y0 + y1) / 2
        if net.startswith('SEL'):
            # FakeRAM: TIME_CONTROL drives the selects at their sense-slot bars;
            # N > 2 at their write-band bars, which sit on the routing grid
            # (compact_slots.SELECT_PITCH): every bar's M6 channel crossing
            # leaves a pin only +-15 nm beside its own bar.
            drives[net] = snap((min if ratio > 2 else max)(bm['control_bars_nm'][net]))
            continue
        drives[net] = snap(min(bm['control_bars_nm'][net], key=lambda y: abs(y - middle)))
    drives['clk_buf'] = clock_y
    supply_y = {}
    for net, y in bm['write_supplies']:
        supply_y.setdefault(net, y)
    supply_y['VDD'] = max(y for net, y in bm['write_supplies'] if net == 'VDD')
    far = {'pre_far': 'PRE', 'wen_far': 'w_en', 'sen_far': 's_en', 'iso_far': 'sa_iso', 'rbl': 'RBL_MUX'}
    band_top = int((cy - TOP_GAP) // GRID) * GRID
    # The mux output returns straight at its track top. The bar returns
    # spread at RETURN_SPACE around it.
    mx, my, _ = bp['RBL_MUX']
    # V2.3.2: the tracking pair sits beside the decoder, under the control
    # bars that cross it toward the data pairs. Lift the mux output where
    # its M3 track is clear of every bank M4/M5/M6 shape.
    _, ty0, _, ty1 = bank_conductor(bank.cell, 'm3', mx, my)
    def stack_clear(y: float) -> bool:
        for layer, half in (('m4', 210.), ('m5', 215.), ('m6', 215.)):
            probe = pya.Box(u(mx - half), u(y - half), u(mx + half), u(y + half))
            if not (pya.Region(bank.cell.begin_shapes_rec_overlapping(bank.li(layer), probe)) & pya.Region(probe)).is_empty():
                return False
        return True
    my = next((y for y in (my + 2.5 * k * sign for k in range(4000) for sign in (-1, 1))
               if ty0 + 75. <= y <= ty1 - 75. and stack_clear(y)), None)
    if my is None:
        raise ValueError('RBL_MUX: no clear lift site on the tracking mux output')
    # Router accesses on M7 block a full RETURN_SPACE, so pins keep one grid
    # step more. The mux return jogs on M7 at the replica slot from its pin
    # height to the mux output, so the other returns keep clear of that span.
    lo_y, hi_y = reg_y + 1500., band_top - 400.
    def nearest(y, spans):
        for c in (snap(y) + GRID * k * sign for k in range(int((hi_y - lo_y) // GRID) + 1) for sign in (1, -1)):
            if lo_y <= c <= hi_y and all(c < a - RETURN_SPACE or c > b2 + RETURN_SPACE for a, b2 in spans):
                return c
        raise ValueError('Return pins do not fit the block edge')
    spans = []
    pin_y = {'rbl': nearest(my, spans)}
    spans.append((min(pin_y['rbl'], my), max(pin_y['rbl'], my)))
    for y, port in sorted((drives[far[p]], p) for p in far if p != 'rbl'):
        pin_y[port] = nearest(y, spans); spans.append((pin_y[port], pin_y[port]))
    # V2.3.2 T3: each left bar's far end returns to the controller's left edge
    # (per-half observation), at its own pin height there.
    far_left = {f'{p}_left': n for p, n in far.items() if p != 'rbl' and f'{p}_left' in tc.ports}
    if far_left and len(far_left) != 4:
        raise ValueError(f'Per-half tracking needs all four left far-end ports, got {sorted(far_left)}')
    spans_left = []
    for y, port in sorted((drives[n], p) for p, n in far_left.items()):
        pin_y[port] = nearest(y, spans_left); spans_left.append((pin_y[port], pin_y[port]))
    ys = sorted(list(drives.values()) + list(supply_y.values()))
    if any(b2 - a < DRIVE_SPACE for a, b2 in zip(ys, ys[1:])):
        raise ValueError(f'Centre drive pins closer than {DRIVE_SPACE} nm: {ys}')

    # 3. The controller block holds every gate outside the data-register slots.
    width = snap(min(ctl.values()) - TRUNK_GAP - frame_x)
    ends_by_net = ({n: {'upper': p} for n, p in bp.items() if n in tc.ports and p[2] == 'm5'})
    decoder_nets = {n: [('upper', *ends['upper'][:2])]
                    for n, ends in ends_by_net.items() if n in tc.ports}
    # V2.3.2 T4: the dummy decode path's trunks rise beside the decoder's own
    # (left-edge decoder only); both feet of each hairpin take decoder risers.
    dummy, dummy_alias = _dummy_trunks(tc, rows), {}
    if dummy:
        if halves:
            raise ValueError('The T4 dummy decode path is laid out beside a left-edge decoder only (unsplit arrays)')
        feet, dummy_alias, dummy_links = _dummy_hairpins(P, bank, bm, dummy, bp['A_dff0'][1], frame_x)
        decoder_nets.update({n: [('upper', x, y)] for n, (x, y) in feet.items()})
        links.extend(dummy_links)
    cell_drop = COLUMN_CONTROL_DROP
    if ratio > 2:
        # N > 2: the select drive pins sit on their write-band bars (plan()),
        # so the controller band takes the bars' 100 nm grid phase: it drops
        # by less than one grid step.
        cell_drop += (reg_y - cell_drop - min(bm['control_bars_nm']['SEL0'])) % GRID
    band_lo = reg_y - cell_drop
    # The controller placer already keeps its last cell 1 um below the
    # band ceiling. Reserving that margin twice drops a whole gate row
    # after peripheral compaction and needlessly widens large macros.
    band_hi = band_top - cell_drop
    lanes_abs = _column_lanes(bank, bm)
    used, _ = centre_lanes_used(tc, width, ('Xdff_buf_data/',), (band_lo, band_hi), lanes_abs, True,
                                share_completion, completion_source_order)
    if used > len(lanes_abs):
        raise ValueError('Controller gates exceed the block below the shared decoder')
    y0 = reg_y - cell_drop
    highest = max([band_top] + [y + 1365. for y, _, _ in lanes_abs[:used]])
    highest = max(highest, min(band_top + 10000., bm['upper_decoder_top_nm'] - 1000.))
    height = snap(highest - y0 + 50)
    local = lambda y: y - y0
    lanes = [(local(y), w, keep) for y, w, keep in lanes_abs]
    profile = [(0., height, width)]
    if used:
        # Above the peripheral band, only the spare decoder strip provides
        # access to lane pins. Avoid searching the occupied decoder body.
        neck = local(band_top) + 1000.
        lane_width = min(width, max(w for _, w, _ in lanes_abs[:used]) + 1000.)
        profile = [(0., neck, width), (neck, height, lane_width)]
    # The tracking-row driver goes in before routing, so the router sees its metal.
    t1 = bm.get('tracking_wordline_nm')
    twl_v = make_aux(ly, read_component(deck, 'XTWL_GATE'), False, compact=True) if t1 else None
    rwl_v, (rpx, rpy), rp_ = _bottom_rwl(ly, P, bank, bm, deck, shift=twl_v.width_nm + 230. + TWL_GAP if t1 else 0.)
    if rpy - rwl_v.height_nm < band_top:
        raise ValueError('Tracking-row driver reaches into the controller cell band')
    if t1:
        # V2.3.2 T1: the gate beside the right core; the controller observes the
        # right fold at a right-edge M7 pin (M5 drop outside the frame) and the
        # left fold through an M7 tap from the top edge.
        (tpx, tpy), tp_, drop_x = _bottom_twl(ly, P, bank, bm, twl_v)
        if tpy - twl_v.height_nm < band_top:
            raise ValueError('Tracking-wordline gate reaches into the controller cell band')
        if drop_x - 72.5 - 140. < frame_x + width:
            raise ValueError('Right fold drop falls inside the controller frame')
        fold_y = t1['fold_right'][1]
        pin_y['rwl_fold'] = nearest(hi_y, spans); spans.append((pin_y['rwl_fold'], pin_y['rwl_fold']))
        _, dy0, _, dy1 = (drop_x - 212.5, pin_y['rwl_fold'] - 212.5, drop_x + 212.5, fold_y + 212.5)
        drop_box = pya.Box(u(drop_x - 212.5), u(dy0), u(drop_x + 212.5), u(dy1))
        if not (pya.Region(b.cell.begin_shapes_rec_overlapping(b.li('m5'), drop_box)) & pya.Region(drop_box)
                - pya.Region(pya.Box(u(drop_x - 72.5), u(fold_y - 72.5), u(drop_x + 72.5), u(fold_y + 72.5)))).is_empty():
            raise ValueError('Right fold drop crosses foreign M5')
        P.wire('RWL', 'm5', [(drop_x, fold_y), (drop_x, pin_y['rwl_fold'])])
        P.stack('RWL', drop_x, pin_y['rwl_fold'], 5, 7)
        # On the left fold's own M6 span (it ends at A's landing; the gate output
        # continues right on the same height from Z), on the router grid, at
        # the frame's top-left: the top-right corner holds the rwl M8/M9 pin
        # and the right-edge returns.
        a_land = tp_['A'][0] - A_JOG
        tap_x = frame_x + FOLD_TAP_X
        if tap_x - 205. < frame_x or tap_x + 205. > a_land - 72.5 - 140. or tap_x < t1['fold_left'][0]:
            raise ValueError('Left fold tap does not fit the fold track inside the controller frame')
        fold_tap = (tap_x, t1['fold_left'][1])
    # V2.3.2 T3 left returns, planned before routing (all metal they must clear
    # is drawn by now). The four left bars continue on M4 past their far end to
    # a return column left of column 0, the left half's mirror of the right
    # returns' column past the last data pair: in the sense band the bitline
    # drops and the output-latch risers leave no room for a stack inside the
    # periphery. Each return climbs there on M5 to its pin height, then M7 runs
    # over the left periphery to the controller's left edge (drawn in 6b).
    left_returns = {}
    if far_left:
        m5_bank = pya.Region(bank.cell.begin_shapes_rec(bank.li('m5'))).merged()
        first = (m5_bank & pya.Region(pya.Box(u(-1000.), u(0.), u(pair_pitch), u(cy)))).bbox().left * ly.dbu * 1000
        columns = [first - 212.5 - 37.5 - 425. * k for k in range(4)]
        m4_all = pya.Region(b.cell.begin_shapes_rec(b.li('m4'))).merged()
        metal = pya.Region(b.cell.begin_shapes_rec(b.li('m5'))).merged()
        for port, net in far_left.items():
            ry = snap(local(pin_y[port])) + y0           # the planned pin height (plan())
            ybar, xstart = min(((y, bank_conductor(bank.cell, 'm4', bm['controller_channel_nm'][0] - 300., y)[0])
                                for y in bm['control_bars_nm'][net]), key=lambda t: t[1])
            span = lambda xx: pya.Region(pya.Box(u(xx - 72.5), u(min(ry, ybar) - 72.5), u(xx + 72.5), u(max(ry, ybar) + 72.5)))
            tx = next((c for c in columns if (metal & span(c).sized(u(140.))).is_empty()), None)
            if tx is None:
                raise ValueError(f'{port}: no clear M5 return column left of column 0')
            # The bar extension must not crowd other M4 at its height.
            ext = pya.Region(pya.Box(u(tx - 70.), u(ybar - 70.), u(xstart + 70.), u(ybar + 70.)))
            own = m4_all.interacting(pya.Region(pya.Box(u(xstart + 35.) - 1, u(ybar) - 1, u(xstart + 35.) + 1, u(ybar) + 1)))
            if not (ext.sized(u(140.)) & (m4_all - own)).is_empty():
                raise ValueError(f'{port}: left bar extension crowds foreign M4')
            metal = (metal + span(tx)).merged()
            left_returns[port] = (tx, ybar, xstart)
    # A wide driver (512-column class) extends over the frame's routing area
    # above the cell band; its M4-M6 stacks are drawn before routing and are
    # collected as router obstacles below.
    obstacles = []
    for layer in ROUTER_LAYERS:
        li = ly.layer(*{f'm{i}': (9 + 2 * i, 0) for i in range(4, 10)}[layer])
        box = pya.Box(u(frame_x - 1500), u(y0 - 1500), u(frame_x + width + 1500), u(y0 + height + 1500))
        region = pya.Region(b.cell.begin_shapes_rec_overlapping(li, box)) & pya.Region(box)
        for pg in region.merged().each():
            owners = {n for n, x, y in channel_sites if layer == 'm6' and pg.inside(pya.Point(u(x), u(y)))}
            if len(owners) > 1: raise ValueError(f'Controller channel shorts bank nets: {owners}, {pg.bbox()}')
            for trap in pg.decompose_trapezoids():
                bb = trap.bbox(); s = ly.dbu * 1000
                obstacles.append((layer, bb.left * s - frame_x, bb.bottom * s - y0,
                                  bb.right * s - frame_x, bb.top * s - y0, next(iter(owners), None)))
    if bm.get('left_supply_trunks_nm'):
        # The register supply bars' M6 jumpers (register_bar: right - 1000 to
        # right, on the frame's bottom row) are obstacles owned by their net,
        # so that net may approach them freely. A same-net route one grid
        # row above runs 55 nm from the jumper (Metal6.1 at ov12 32x32).
        # Keep the rows above the jumper's left part clear of every net; the
        # channel site at right - 500 stays reachable from above.
        right_edge = bm['controller_channel_nm'][1]
        for net, y in rs.supplies:
            yy = reg_y + y
            obstacles.append(('m6', right_edge - 1000. - frame_x, yy + 72.5 - y0,
                              right_edge - 712.5 - frame_x, yy + 72.5 + GRID - y0, None))
    edge_y = {'upper': next(y for y in (local(band_top) // GRID * GRID - 500. - GRID * k for k in range(30))
                           if all(abs(y + y0 - yy) >= 350. for _, _, yy in channel_sites))}
    grid_x = lambda x: min(snap(x - frame_x), width - 200.) + frame_x
    # Off-grid decoder trunks jog to the router grid. Neighbours 300 nm apart
    # jog the same way, so their stubs take heights 300 nm apart, the one on
    # the side the jog points away from nearest the block.
    jog_y = {}
    for half, base, step in (('upper', band_top + 500., 300.),):
        runs = []
        for x in sorted(x for points in decoder_nets.values() for h, x, _ in points if h == half):
            if runs and x - runs[-1][-1] <= 300. + 1e-6: runs[-1].append(x)
            else: runs.append([x])
        for run in runs:
            for k, x in enumerate(run if grid_x(run[0]) > run[0] else run[::-1]):
                jog_y[half, x] = base + step * k
    def riser(half, x, y):
        px = grid_x(x); py = edge_y[half] + y0
        if px == x: return [(px, py), (px, y)]
        jy = jog_y[half, x]
        if not min(py, y) + 300. < jy < max(py, y) - 300.: raise ValueError(f'{half} decoder riser at {x} has no jog room')
        return [(px, py), (px, jy), (x, jy), (x, y)]
    for half in ('upper',):
        xs = sorted(riser(half, x, y)[0][0] for points in decoder_nets.values() for h, x, y in points if h == half)
        if any(b2 - a < 300 for a, b2 in zip(xs, xs[1:])): raise ValueError(f'{half} decoder pins closer than 300 nm')
    shapes = {}
    for net, points in decoder_nets.items():
        for half, x, y in points:
            path = riser(half, x, y)
            for (ax, ay), (bx, by) in zip(path, path[1:]):
                shapes.setdefault(net, pya.Region()).insert(pya.Box(u(min(ax, bx) - 72.5), u(min(ay, by) - 72.5),
                                                                    u(max(ax, bx) + 72.5), u(max(ay, by) + 72.5)))
    names = sorted(shapes)
    for i, n in enumerate(names):
        grown = shapes[n].merged().sized(u(140.) - 1)
        if any(not (grown & shapes[m]).is_empty() for m in names[i + 1:]):
            raise ValueError(f'Decoder riser {n} violates M5 spacing to another riser')
    for net, points in decoder_nets.items():
        for half, x, y in points:
            path = riser(half, x, y)
            for (ax, ay), (bx, by) in zip(path, path[1:]):
                obstacles.append(('m5', min(ax, bx) - 72.5 - frame_x, min(ay, by) - 72.5 - y0,
                                  max(ax, bx) + 72.5 - frame_x, max(ay, by) + 72.5 - y0, net))
    def blocked(layer, x0, y0_, x1, y1_, half):
        obstacles.append((layer, min(x0, x1) - half - frame_x, min(y0_, y1_) - half - y0,
                          max(x0, x1) + half - frame_x, max(y0_, y1_) + half - y0, None))
    # Tracking riser top (the active replica cells' wordline, in the top
    # strap): M7 over the upper array, M9 down over the decoder into the block's top.
    rwl_tap = tuple(bm['rwl_tap_nm'])
    rwl_x = width - 1500.
    rwl_pin_y = edge_y['upper'] + y0
    # The M9 drop starts low enough for its landing to stay inside the bank:
    # the replica wordline row lies closer to the top edge than half an M9 pad.
    rwl_drop = min(rwl_tap[1], bank.cell.dbbox().top * 1000 - macro_control.LANDING[9] / 2)
    blocked('m9', rwl_x + frame_x, rwl_pin_y, rwl_x + frame_x, rwl_drop, 402.5)
    blocked('m9', rwl_x + frame_x, rwl_drop, rwl_x + frame_x, rwl_drop, 482.5)
    if t1:
        # T1 left fold observation: M7 from a top-edge pin up to the fold's M6 track.
        blocked('m7', fold_tap[0], rwl_pin_y, *fold_tap, 205.)
    def plan(h: float) -> dict:
        p = {n: (width - 100., snap(local(y)), 'm6') for n, y in drives.items()}
        off = [n for n in DRIVES if ratio > 2 and n.startswith('SEL')
               and abs(p[n][1] - local(min(bm['control_bars_nm'][n]))) > 15.]
        if off:
            raise ValueError(f'Select drive pins off their write-band bars (+-15 nm): {off}')
        p.update({n: (width - 300., snap(local(pin_y[n])), 'm7') for n in far})
        p.update({n: (300., snap(local(pin_y[n])), 'm7') for n in far_left})
        p['rwl'] = (rwl_x, edge_y['upper'], 'm8')
        if t1:
            p['rwl_fold'] = (width - 300., snap(local(pin_y['rwl_fold'])), 'm7')
            p['rwl_fold_left'] = (fold_tap[0] - frame_x, edge_y['upper'], 'm7')
        p.update({n: (width - 100., snap(local(y)), 'm6') for n, y in supply_y.items()})
        for net, points in decoder_nets.items():
            p[net] = [(riser(half, x, y)[0][0] - frame_x, edge_y[half], 'm5') for half, x, y in points]
        return p
    ports = [p for p in source.ports if p in tc.ports or p in ('VDD', 'VSS') or p in reg_pins or p in bp]
    if set(ports) != set(source.ports):
        raise ValueError(f'FakeRAM ports without a pin: {sorted(set(source.ports) - set(ports))[:4]}')
    inputs = [p for p in ports if p not in ('VDD', 'VSS') and p not in reg_pins and p not in bp]
    formal = source.instances['XTIME_CONTROL']['pins']
    if any(p not in tc.ports or formal[p] != p for p in inputs):
        raise ValueError('Macro inputs must be TIME_CONTROL ports of the same name')
    ctrl = make_control(ly, tc, width, exclude=('Xdff_buf_data/',), pin_plan=plan, corner=True,
                        min_height=height, band_span=(local(band_lo), local(band_hi)), lanes=lanes,
                        profile=profile, obstacles=obstacles, escapes=tuple(inputs), compact_registers=True,
                        share_completion=share_completion, completion_source_order=completion_source_order,
                        short_self_timed=short_self_timed,
                        slice_cap=SLICE_CAP if cols >= SLICE_CAP_MIN_COLS else None)
    if any(not 0 <= p['y_nm'] <= ctrl.height_nm - p['height_nm'] for p in ctrl.placements):
        raise ValueError('Controller gates were placed outside the routed frame')
    b.place(ctrl.builder, frame_x, y0)
    cp = {n: (x + frame_x, y + y0, l) for n, (x, y, l) in ctrl.pins.items()}
    terminals.update({'XTIME_CONTROL/' + n: (x + frame_x, y + y0, l) for n, (x, y, l) in ctrl.device_pins.items()})
    for f in ctrl.physical_fingers:
        f = dict(f, device='XTIME_CONTROL/' + f['device'])
        if 'gate_xy_nm' in f: f['gate_xy_nm'] = (f['gate_xy_nm'][0] + frame_x, f['gate_xy_nm'][1] + y0)
        physical.append(f)
    planned = plan(ctrl.height_nm)

    # 4. Drives: one M6 line into each control net's own trunk.
    for net in DRIVES:
        x, y, _ = cp[net]
        _, by0, _, by1 = trunk(net)
        endpoint(net, (x, y, 'm6'))
        endpoint(net, (ctl[net], (by0 + by1) / 2, 'm6'))
        links.append(dict(controller_port=net, route='existing M6 bank crossing', y_nm=y))
    x, y, _ = cp['clk_buf']
    if abs(y - clock_y) > GRID / 2: raise ValueError('Register clock pin is off its bar')
    left = bm['controller_channel_nm'][0]
    right = min(ctl.values()) - 300.
    for tx, end in ((left, min(clock_xs)), (right, max(clock_xs)))[0 if halves else 1:]:
        P.stack('clk_buf', tx, clock_y, 4, 6)
        P.wire('clk_buf', 'm4', [(tx, clock_y), (end, clock_y)], 140.)
    endpoint('clk_buf', (x, y, 'm6')); endpoint('clk_buf', (clock_xs[0], clock_y, 'm4'))
    links.append(dict(controller_port='clk_buf', route='M6 + M4 register clock bar', y_nm=y))
    for net, y in supply_y.items():
        x, py, _ = cp[net]
        endpoint(net, (x, py, 'm6')); endpoint(net, (cx, y, 'm4'))
        if net == 'VDD':
            # The native controller VDD rail ends on M4 at this access.
            # Join the bank landing instead of leaving two close pads.
            native = pya.Region(ctrl.builder.cell.begin_shapes_rec(ctrl.builder.li('v3')))
            probe = pya.Region(pya.Box(u(x - frame_x) - 1, u(py - y0) - 1,
                                       u(x - frame_x) + 1, u(py - y0) + 1))
            if not (native & probe).is_empty():
                P.rect('m4', x - 72.5, py - 72.5, bm['controller_channel_nm'][1] + 70., py + 72.5)
    # 5. Decoder nets rise on M5 from a block edge into one decoder half.
    for net, points in decoder_nets.items():
        for (half, tx, ty), (px, py, _) in zip(points, planned[net]):
            px += frame_x; py += y0
            P.wire(net, 'm5', riser(half, tx, ty))
            endpoint(net, (px, py, 'm5'), dummy_alias.get(net)); endpoint(net, (tx, ty, 'm5'), dummy_alias.get(net))
            links.append(dict(controller_port=net, half=half, route='M5 riser into the decoder', x_nm=px))
    # 6. Far-end returns: each bar's right end continues to a stack beside the
    #    VDD trunk, then M7 back; the mux output returns from the replica slot.
    tap = trunks['VDD'] - 300.
    replica_left = rdx + (right_cols - 2) * column_pitch     # search the last data pair and beyond
    bars = {}
    for port, net in far.items():
        x, ry, _ = cp[port]
        if net == 'RBL_MUX':
            P.stack('RBL_MUX', mx, my, 3, 7)
            P.wire('RETURN_rbl', 'm7', [(x, ry), (mx, ry)] + ([(mx, my)] if ry != my else []))
            endpoint('RETURN_rbl', (x, ry, 'm7'), net); endpoint('RETURN_rbl', (mx, my, 'm3'), net)
            links.append(dict(controller_port=port, bank_net=net, route='replica mux output + M7', y_nm=ry))
            continue
        # The bar of this net that reaches farthest right (its far end).
        ybar, xend = max(((y, bank_conductor(bank.cell, 'm4', ctl[net], y)[2]) for y in bm['control_bars_nm'][net]),
                         key=lambda t: t[1])
        bars[port] = (xend, ybar)
        # Each return owns its M5 climb. A shorter sense row can reverse
        # the order of bar and return heights; sharing one x would short
        # overlapping climbs even though the M7 return pins remain spaced.
        metal = pya.Region(b.cell.begin_shapes_rec(b.li('m5'))).merged()
        def clear_return(x: float) -> bool:
            box = pya.Box(u(x - 212.5), u(min(ry, ybar) - 212.5),
                          u(x + 212.5), u(max(ry, ybar) + 212.5))
            return (metal & pya.Region(box)).is_empty()
        tx = next((tap - GRID * k for k in range(int((tap - replica_left) // GRID) + 1)
                   if clear_return(tap - GRID * k)), None)
        if tx is None:
            raise ValueError(f'{port}: no clear M5 return column right of the last data pair')
        # Bars may sit closer than an M7 pad pitch (400 + 400 nm), so each
        # return climbs on M5 to its own pin height before lifting to M7.
        P.wire(net, 'm4', [(xend - 70, ybar), (tx, ybar)], 140.)
        if ry != ybar:
            P.stack(net, tx, ybar, 4, 5); P.wire(net, 'm5', [(tx, ybar), (tx, ry)]); P.stack(net, tx, ry, 5, 7)
        else:
            P.stack(net, tx, ybar, 4, 7)
        path = [(x, ry), (tx, ry)]
        if port == 'sen_far' and bm['cell_type'] == '10T' and ratio == 8 and not halves:
            # A long parallel M7 run lets the isolation edge pulse the idle
            # sense line. Keep both taps fixed and move only the data span.
            y = ry - 2 * RETURN_SPACE
            path[1:1] = [(rdx, ry), (rdx, y), (tx - 2000., y), (tx - 2000., ry)]
        P.wire('RETURN_' + port, 'm7', path)
        endpoint('RETURN_' + port, (x, ry, 'm7'), net); endpoint('RETURN_' + port, (xend - 100, ybar, 'm4'), net)
        links.append(dict(controller_port=port, bank_net=net, route='M4 bar end + M7', y_nm=ry))
    # 6b. T3 left returns (planned before routing, `left_returns`).
    for port, net in far_left.items():
        x, ry, _ = cp[port]
        tx, ybar, xstart = left_returns[port]
        if abs(ry - (snap(local(pin_y[port])) + y0)) > 1.:
            raise ValueError(f'{port}: left return pin moved off its planned height')
        P.wire(net, 'm4', [(tx, ybar), (xstart + 70., ybar)], 140.)
        if ry != ybar:
            P.stack(net, tx, ybar, 4, 5); P.wire(net, 'm5', [(tx, ybar), (tx, ry)]); P.stack(net, tx, ry, 5, 7)
        else:
            P.stack(net, tx, ybar, 4, 7)
        P.wire('RETURN_' + port, 'm7', [(tx, ry), (x, ry)])
        endpoint('RETURN_' + port, (x, ry, 'm7'), net); endpoint('RETURN_' + port, (xstart + 35., ybar, 'm4'), net)
        links.append(dict(controller_port=port, bank_net=net, y_nm=ry,
                          route='left bar end (M4, extended past column 0) + M5 climb + M7'))
    # 7. Replica wordline return.
    riser_layer = 5 if t1 else 4                 # T1: the gate's own net, an M5 riser
    bank_conductor(bank.cell, f'm{riser_layer}', *rwl_tap)
    x, ry, _ = cp['rwl']
    riser = t1['riser_net'] if t1 else 'RWL'
    P.stack(riser, *rwl_tap, riser_layer, 7)
    P.wire('RETURN_rwl', 'm7', [rwl_tap, (x, rwl_tap[1])] + ([(x, rwl_drop)] if rwl_drop != rwl_tap[1] else []))
    P.stack(riser, x, rwl_drop, 7, 9); P.wire('RETURN_rwl', 'm9', [(x, rwl_drop), (x, ry)]); P.stack(riser, x, ry, 8, 9)
    endpoint('RETURN_rwl', (x, ry, 'm8'), riser); endpoint('RETURN_rwl', (*rwl_tap, f'm{riser_layer}'), riser)
    links.append(dict(controller_port='rwl', bank_net=riser, route='tracking riser top: M7 above the array + M9 over the decoder'))

    # 7b. T1 fold observations: the right fold's drop on M7 to its right-edge pin,
    #     the left fold's M7 tap down to its top-edge pin.
    if t1:
        x, py, _ = cp['rwl_fold']
        P.wire('RETURN_rwl_fold', 'm7', [(x, py), (drop_x, py)])
        endpoint('RETURN_rwl_fold', (x, py, 'm7'), 'RWL'); endpoint('RETURN_rwl_fold', (drop_x, t1['fold_right'][1], 'm6'), 'RWL')
        links.append(dict(controller_port='rwl_fold', bank_net='RWL',
                          route='right fold M6 + M5 drop outside the frame + M7 to the right edge', y_nm=py))
        x, py, _ = cp['rwl_fold_left']
        if abs(x - fold_tap[0]) > 1.:
            raise ValueError('rwl_fold_left: tap pin moved off its track')
        P.stack('RWL', *fold_tap, 6, 7); P.wire('RETURN_rwl_fold_left', 'm7', [(x, py), fold_tap])
        endpoint('RETURN_rwl_fold_left', (x, py, 'm7'), 'RWL'); endpoint('RETURN_rwl_fold_left', (*fold_tap, 'm6'), 'RWL')
        links.append(dict(controller_port='rwl_fold_left', bank_net='RWL', route='M7 up to the left fold track'))

    # 8. Tracking-row driver below the decoder (placed before routing).
    auxiliaries, positions, apins, mirrored = {}, {}, {}, set()
    auxiliaries['XRWL'] = rwl_v; positions['XRWL'] = (rpx, rpy); apins['XRWL'] = rp_; mirrored.add('XRWL')
    rx_, ry_, _ = bp['RWL']
    if t1:
        # The driver joins the crossing in the bottom strap row (the bank's M5 climbs).
        endpoint('RWL_DRIVE', (rp_['Z'][0], t1['crossing_y'], 'm6'), 'RWL'); endpoint('RWL_DRIVE', (rx_, ry_, 'm3'), 'RWL')
        auxiliaries['XTWL_GATE'] = twl_v; positions['XTWL_GATE'] = (tpx, tpy); apins['XTWL_GATE'] = tp_
        mirrored.add('XTWL_GATE')
        endpoint('TWL_LEFT', (tp_['A'][0] - A_JOG, t1['fold_left'][1], 'm6'), 'RWL')
        endpoint('TWL_LEFT', (t1['fold_left'][0] - 100., t1['fold_left'][1], 'm6'), 'RWL')
        endpoint('TWL_RIGHT', (tp_['B'][0], t1['fold_right'][1], 'm6'), 'RWL')
        endpoint('TWL_RIGHT', (t1['fold_right'][0] + 100., t1['fold_right'][1], 'm6'), 'RWL')
        endpoint('TWL_OUT', (tp_['Z'][0], t1['gate_out'][1], 'm6'), t1['riser_net'])
        endpoint('TWL_OUT', (*bm['rwl_tap_nm'], 'm5'), t1['riser_net'])
        for net in ('VSS', 'VDD'):
            endpoint(net, (*tp_[net][:2], 'm1'))
    else:
        endpoint('RWL_DRIVE', (rp_['Z'][0], ry_, 'm6'), 'RWL'); endpoint('RWL_DRIVE', (rx_, ry_, 'm3'), 'RWL')
    endpoint('wl_en', (*rp_['B'][:2], 'm3'))
    for net in ('VSS', 'VDD'):
        endpoint(net, (*rp_[net][:2], 'm1'))

    # 9a. Macro edge pins: controller inputs escape on M10 to the left,
    #     bottom or top edge; the supply trunks continue on M6 to the top and
    #     bottom edges.
    extent = b.cell.dbbox()
    x_left, x_right, y_bottom, y_top = (v * 1000 for v in (extent.left, extent.right, extent.bottom, extent.top))
    macro_pins = {}
    pads = {n: (x + frame_x, y + y0) for n, (x, y) in ctrl.escapes.items()}
    def m10(path):
        r = pya.Region()
        for (ax_, ay_), (bx_, by_) in zip(path, path[1:]):
            r.insert(pya.Box(u(min(ax_, bx_) - M10_HALF), u(min(ay_, by_) - M10_HALF),
                             u(max(ax_, bx_) + M10_HALF), u(max(ay_, by_) + M10_HALF)))
        return r.merged()
    taken = pya.Region(b.cell.begin_shapes_rec(b.li('m10'))).merged()
    def free(net, path):
        return (m10(path).sized(u(M10_SPACE)) & (taken - m10([pads[net]] * 2))).is_empty()
    ends = {'left': lambda x, y: (x_left + M10_HALF, y), 'right': lambda x, y: (x_right - M10_HALF, y),
            'bottom': lambda x, y: (x, y_bottom + M10_HALF),
            'top': lambda x, y: (x, y_top - M10_HALF)}
    pad_ys = [y for _, y in pads.values()]; middle = (min(pad_ys) + max(pad_ys)) / 2
    vertical = lambda y: ('bottom', 'top') if y <= middle else ('top', 'bottom')
    escape = {}
    for net in sorted(pads, key=lambda n: pads[n]):
        x, y = pads[net]
        sides = ('left',) + vertical(y)
        for side in sides:
            path = [(x, y), ends[side](x, y)]
            if free(net, path): escape[net] = (side, path); taken = (taken + m10(path)).merged(); break
    escape_columns = [frame_x + GRID * i for i in range(ceil(M10_HALF / GRID), floor((width - M10_HALF) / GRID) + 1)]
    for net in sorted(set(pads) - set(escape), key=lambda n: pads[n]):
        x, y = pads[net]
        for side in vertical(y):
            path = next(([(x, y), (c, y), ends[side](c, y)] for c in sorted(escape_columns, key=lambda c: abs(c - x))
                         if free(net, [(x, y), (c, y), ends[side](c, y)])), None)
            if path: escape[net] = (side, path); taken = (taken + m10(path)).merged(); break
        else: raise ValueError(f'Macro input {net} has no M10 path to an edge')
    for net, (side, path) in escape.items():
        P.wire(net, 'm10', path)
        endpoint(net, (*pads[net], 'm10')); endpoint(net, (*path[-1], 'm10'))
        macro_pins[net] = [(side, *path[-1], 'm10')]
        links.append(dict(macro_port=net, side=side, route='M10 to the macro edge', path_nm=[list(pt) for pt in path]))
    for net, tx in trunks.items():
        _, ty0, _, ty1 = bank_conductor(bank.cell, 'm6', tx, bp[net][1])
        P.wire(net, 'm6', [(tx, y_bottom + 72.5), (tx, ty0 + 72.5)]); P.wire(net, 'm6', [(tx, ty1 - 72.5), (tx, y_top - 72.5)])
        endpoint(net, (tx, y_bottom + 72.5, 'm6')); endpoint(net, (tx, y_top - 72.5, 'm6'))
        macro_pins[net] = [('bottom', tx, y_bottom + 72.5, 'm6'), ('top', tx, y_top - 72.5, 'm6')]
    low = reg_y + max(y for net, y in rs.supplies if net == 'VSS')
    high = min(y for net, y in bm['write_supplies'] if net == 'VSS')
    if 0. < high - low < 400.:
        left, right = bm['controller_channel_nm']
        if bm.get('left_supply_trunks_nm'):left = right - 1000.
        P.rect('m6', left - 72.5, low - 72.5, right + 72.5, high + 72.5)
    # Controller routes are on a 100 nm grid; bank crossings are on the
    # device grid. Close sub-rule notches within their joined conductors.
    # Check foreign polygons before adding any metal.
    metal = pya.Region(b.cell.begin_shapes_rec(b.li('m6'))).merged()
    for net in DRIVES:
        px, py, _ = cp[net]
        probe = pya.Region(pya.Box(u(px) - 1, u(py) - 1, u(px) + 1, u(py) + 1))
        own = metal.interacting(probe)
        fill = own.sized(u(70.)).sized(-u(70.)) - own
        if not (fill.sized(u(140.)) & (metal - own)).is_empty():
            raise ValueError(f'{net}: crossing notch fill would crowd foreign M6')
        for polygon in fill.each():
            b.cell.shapes(b.li('m6')).insert(polygon)
            P.drawn['m6'].insert(polygon)
        metal = (metal + fill).merged()
    P.check(b.cell)
    if b.cell.dbbox() != extent: raise ValueError('Macro pins extend the macro boundary')
    from .conductor_ownership import port_conductors
    check_ports, check_aliases = {}, {}
    for net, points in endpoints.items():
        for i, (point, alias) in enumerate(points):
            key = f'{net}:{i}'; check_ports[key] = point; check_aliases[key] = alias.upper()
    ix0 = rdx + 2 * SLOT_W
    interior = ([] if bm.get('cell_type') == '10T' else
                ([(2 * SLOT_W, ay + 3160, (cols // 2 - 2) * 1125, ay + (rows - 8) * 395)] if halves else [])
                + [(ix0, ay + 3160, rdx + (right_cols - 2) * 1125, ay + (rows - 8) * 395)]
                if rows * cols > 4096 else None)
    port_conductors(b, check_ports, check_aliases, require_connected=True, exclude_bbox_nm=interior)
    # 8b. Upper-metal supply grid after all routing (power_grid.py).
    grid = add_grid(b, bm, bm['left_supply_trunks_nm'], trunks, (x_left, y_bottom, x_right, y_top),
                    (frame_x, y0, frame_x + width, y0 + height), controller_identity=tc.identity)
    if b.cell.dbbox() != extent: raise ValueError('Supply grid extends the macro boundary')
    for pin in grid.get('pins', []):
        macro_pins[pin['net']].append((pin['side'], pin['x_nm'], pin['y_nm'], pin['layer']))

    # 9. Macro ports and the complete source component.
    ports = tuple(ports); pins = {}
    # wd_in / rd_out land on M3 at the register band's bottom edge.
    for p, (px, py, layer) in reg_pins.items():
        if abs(py - y_bottom) > 140.:
            raise ValueError(f'{p}: data pin is not on the macro bottom edge')
        macro_pins.setdefault(p, []).insert(0, ('bottom', px, py, layer))
    for p in ports:
        if p in macro_pins: pins[p] = tuple(macro_pins[p][0][1:])
        elif p in reg_pins: pins[p] = reg_pins[p]
        elif p in bp: pins[p] = bp[p]
        else: raise ValueError(f'Macro port {p} has no pin')
        x, y, layer = pins[p]; b.label(layer, p, x, y)
        for _, x, y, layer in macro_pins.get(p, [])[1:]: b.label(layer, p, x, y)
    pin_records = ([dict(port=p, side=side, x_nm=x, y_nm=y, layer=layer) for p in ports for side, x, y, layer in macro_pins.get(p, [])]
                   + [dict(port=p, side='internal', x_nm=pins[p][0], y_nm=pins[p][1], layer=pins[p][2]) for p in ports if p not in macro_pins])
    bank_ports = tuple(bm['pins'])
    specs = {n: read_component(deck, n) for n in bm['included_instances']}
    # T4: tc leaves the dummy trunks' wire models open (their ends are
    # separate hairpin feet); the LVS source shorts them like every wire.
    lvs_tc = read_component(deck, 'XTIME_CONTROL', allow_passives=True) if dummy else tc
    bc = Component(bm['primary'], bank_ports, (), tuple(Instance(n, tuple(source.instances[n]['pins'][p] for p in c.ports), c)
                                                     for n, c in specs.items()))
    latches = [Instance(f'{kind}_{k}', tuple(source.instances[f'{kind}_{k}']['pins'][p] for p in comp.ports), comp)
               for k in range(groups) for kind, comp in (('XD_LATCH', latch_c), ('XRD_BUF', buffer_c))]
    component = Component(b.name, ports, (), (Instance('XBANK', bank_ports, bc),
        Instance('XTIME_CONTROL', tuple(formal[p] for p in tc.ports), lvs_tc),
        *(Instance(n, tuple(source.instances[n]['pins'][p] for p in v.component.ports), v.component)
          for n, v in auxiliaries.items()), *latches))
    bank_pins, bank_fingers = expand(bm)
    terminals.update({'XBANK/' + n: tuple(p) for n, p in bank_pins.items()})
    physical.extend(dict(f, device='XBANK/' + f['device']) for f in bank_fingers)
    for name, v in auxiliaries.items():
        dx_, dy_ = positions[name]
        ty = (lambda y, o=dy_: o - y) if name in mirrored else (lambda y, o=dy_: o + y)
        terminals.update({name + '/' + n: (x + dx_, ty(y), l) for n, (x, y, l) in v.device_pins.items()})
        for f in v.physical_fingers:
            f = dict(f, device=name + '/' + f['device'])
            if 'gate_xy_nm' in f: f['gate_xy_nm'] = (f['gate_xy_nm'][0] + dx_, ty(f['gate_xy_nm'][1]))
            physical.append(f)
    box = b.cell.dbbox()
    v = CellView(component, b, box.width() * 1000, box.height() * 1000, pins, terminals, [], P.segments, [])
    v.physical_fingers = physical
    bank_box = bank.cell.dbbox()
    block = [frame_x, y0, frame_x + width, band_top]
    metadata = dict(artifact_kind='bank', rows=rows, cols=cols, controller_layout=True,
        floorplan='column_split' if halves else 'decoder_left', column_split=halves,
        core_pitch_nm=bm['core_pitch_nm'], cell_type=bm.get('cell_type', '6T'), row_span=rows, column_span=cols, column_mux=ratio,
        included_instances=list(bm['included_instances']) + ['XTIME_CONTROL', 'XRWL'] + (['XTWL_GATE'] if t1 else [])
        + [f'{kind}_{k}' for k in range(groups) for kind in ('XD_LATCH', 'XRD_BUF')],
        excluded_instances=[],
        routing=('control logic: grid router below the shared decoder; interface: planned straight tracks'),
        split=split, controller_frame_nm=[frame_x, y0, frame_x + width, y0 + ctrl.height_nm],
        controller_block_nm=block, controller_block_area_um2=width * (band_top - y0) / 1e6,
        controller_cell_drop_nm=cell_drop,
        controller_layout_policy=dict(share_completion=share_completion, completion_source_order=completion_source_order,
                                      short_self_timed=short_self_timed, routing_order=ctrl.routing_policy,
                                      dff_row_grid='upward relative to band origin'),
        controller_decoder_lanes_nm=[[frame_x, y, frame_x + w, y + 1365.] for y, w, _ in lanes_abs[:used]],
        controller_placements=[dict(p, x_nm=p['x_nm'] + frame_x, y_nm=p['y_nm'] + y0) for p in ctrl.placements],
        register_band_nm=[rdx, reg_y, rdx + groups * SLOT_W, reg_y + rs.height],
        register_gap_nm=max(0., -(reg_y + rs.height)), decoder_pad_nm=bm.get('decoder_pad_nm', 0.),
        controller_standard_cells=ctrl.standard_cell_inventory, passive_locations=ctrl.passive_locations,
        controller_links=links, auxiliary_positions_nm=positions,
        auxiliary_mirrored_y=sorted(mirrored),
        array_origin_nm=bm['array_origin_nm'], decoder_bbox_nm=bm['decoder_bbox_nm'], core_geometry=bm['core_geometry'],
        bank_bbox_nm=[v_ * 1000 for v_ in (bank_box.left, bank_box.bottom, bank_box.right, bank_box.top)],
        source_devices=len(source.mos), source_passives=source.passives,
        source_artifacts={str(bank_dir): hashlib.sha256((bank_dir / 'full_macro.gds').read_bytes()).hexdigest()},
        controller_source_artifact=getattr(ctrl, 'source_artifact', None),
        guard_policy=('far-end feedback and fixed digital delays; no intentional RC guards'
                      if not source.passives else 'archived intentional RC; values require independent extraction'),
        interface_conductor_audit_excluded_bbox_nm=interior,
        macro_pins=pin_records,
        macro_pin_sides={side: [r['port'] for r in pin_records if r['side'] == side]
                         for side in ('left', 'bottom', 'top', 'right', 'internal')},
        output_latch=dict(per_word_bit=True, placement='U half of each register slot', bits=groups,
                          interface='FakeRAM: clk ce_in we_in addr_in wd_in rd_out'),
        power_grid=grid,
        waveform_validation='not run', defaults_promotable=False, external_pins=pins,
        compiler_provenance=bm.get('compiler_provenance'))
    metadata.update(register_band_nm=[0. if halves else rdx, reg_y, rdx + right_cols * column_pitch,
                                      reg_y + rs.height],
        left_supply_layers=bm.get('left_supply_layers', dict(VDD='m5', VSS='m5')),
        left_supply_trunks_nm=bm.get('left_supply_trunks_nm'),
        bank_incremental_routing=bm.get('incremental_routing_provenance'),
        register_bands_nm=([[0., reg_y, cols // 2 * column_pitch, reg_y + rs.height]] if halves else [])
        + [[rdx, reg_y, rdx + right_cols * column_pitch, reg_y + rs.height]],
        metal_policy=dict(bank_highest_routing_layer='m6', highest_routing_layer='m10',
                          upper_metals_used=True, purpose='TIME_CONTROL routing, feedback, macro input escapes '
                          'and the M7-M9 supply grid'))
    for key in ('candidate', 'release_qualified', 'sizing_exception', 'replica_placement'):
        if key in bm:
            metadata[key] = bm[key]
    return write_view(v, output, deck, f'complete compact {"column-split" if halves else "left-decoder"} bank with '
                      'TIME_CONTROL, RWL driver and output latch', metadata)


# Routed frames for the taller 10T array, keyed by the unchanged controller.
# The other characterized shapes retain their existing frame selection.
_10T_AREA_FRAMES = {
    (64, 64, '4d898ed926de436dde9f96f827f0e185d7e177547419b5fdef531092fcd23a37'): (3500., 0., 7000.),
    (64, 64, 'ba5baf1925516641013a1d434245e09ef174efa28be2f764a077ad066597e5d8'): (3200., 3000., 12600.),
    # Give we_in a shorter route to the M10 stack. Its lower metal exceeded
    # the 300:1 antenna limit in the minimum 64x256 mux4 frame.
    (64, 256, '8ea2afd58acca250a59885a9807711f6287d36e2183b311c342fbf1e2641551a'): (500., 0., 500.),
    (256, 256, '9b94196439c710a22fb52bf9457d4743c51591e77cc726b98324b2e7cbb34506'): (0., 4500., 8000.),
}


# At 32x32 both controller and peripheral geometry determine the narrow frame.
_10T_32_FRAMES = {
    ('6cc8553f5d6bcfdafabd667857fda8d43dcbe560035c569ff0e8d5d5197c091d',
     'e355abcbbf329bc62a07949b21ec038747bee54070f25a7eeabd09f748d44a9b'): (3400., 0., 2200.),
    ('4787c6a873c6191894df57605f06171df4292890a2b4aa0477e5787327f81618',
     '53923a22fde0ee8a397f09d43ae877b85965b75f53e18dc7ecced90ec2b15359'): (3400., 0., 1700.),
}


# Recorded routed 10T frames per shape, smallest first, tried for controllers
# without an exact entry above before the generic frame search.
_10T_SHAPE_FRAMES = {
    (32, 32): ((3400., 0., 1700.), (3400., 0., 2200.)),
    (64, 64): ((3500., 0., 7000.),),
    (256, 256): ((0., 4500., 8000.),),
}
# V2.3.2 round 8: routed unsplit (left-decoder) 2:1 10T frames, (pad, gap, extra).
# The generic search widens every 10T frame to 35.6 um (+13.2 % at 32x32);
# 32x32 routes DRC/LVS-clean at 26.9 um (5 799.7 um2, -7.8 %); 25.1 um left
# one Metal6.5 error in the controller routing (outputs/v232/r8/dens).
# V2.3.2 round 10: 10T 256x32 routes on a 26.9 um frame; the generic 35.6 um frame costs
# 7 % (30 323 -> 28 203.6 um2, outputs/v232/r10/wide and t10). 10T 512x32 keeps the generic frame:
# its controller (old chain counts) overflows a 26.9 um band.
_10T_UNSPLIT_FRAMES = {
    (32, 32): ((500., 0., 6200.),),
    (256, 32): ((2000., 2300., 1700.),),
}
# V2.3.2 round 9: routed 6T frames, (rows, cols, ratio) -> (pad, gap, extra), tried before the
# generic search by controllers without a characterized frame (time_control._AREA_FRAMES).
# - 32x32 8:1 did not converge on the generic 28.1 um frame (633 rip-ups in 3.5 h, round 8);
#   30.1 um routes in 109 (outputs/v232/r9/s32).
# - 128x32 with the two-stage setup chain: the generic 27.7 um frame routed access_admit_bar
#   (10.8 fF) beside two row-address trunks, so PRE was released before the admission in some
#   cycles; this frame gives it 2.6 fF (outputs/v232/r9/v2).
# - 128x128 (split) with the two-stage chain: every generic 37.0 um candidate left a clk_buf
#   same-net gap; 38.5 um routes (outputs/v232/r9/v2).
# - 128x16 with the two-stage chain: the generic first candidate (gap 400) left one Metal6.5,
#   a controller M6 route abutting a bank M6 bar 0.165 um from other controller M6; the next
#   candidate is DRC clean (outputs/v232/r9/narrow).
_6T_FRAMES = {
    (32, 32, 8): ((4800., 0., 7000.),),
    (64, 64, 8): ((3300., 3000., 7500.),),
    # Give write_done and its complement separate paths across the controller.
    (64, 256, 4): ((5400., 0., 500.),),
    (128, 16, 2): ((500., 500., 0.),),
    (128, 32, 2): ((3100., 400., 0.),),
    (128, 128, 2): ((2000., 0., 0.),),
    # The 28.1 um controller exhausted the first 400 rip-ups. Four more
    # tracks route mux8 in 58 and leave the bank and guard circuits intact.
    (256, 32, 8): ((5600., 300., 1600.),),
}


def _source_area_frame(component: Component, rows: int, cols: int, ten: bool,
                       bank_identity: str = '') -> Optional[tuple[float, float, float]]:
    if ten:
        # A new 10T controller must fit against its actual bank geometry.
        # The 6T recipe has different array pitch and replica clearance.
        if (rows, cols) == (32, 32):
            return _10T_32_FRAMES.get((component.identity, bank_identity))
        return _10T_AREA_FRAMES.get((rows, cols, component.identity))
    return _area_frame(component, rows, cols)


def _band_full(error: ValueError) -> bool:
    """The controller's gates overflowed the frame's cell band (placement, not routing)."""
    return 'band, which is full' in str(error) or 'Controller gates exceed' in str(error)


def generate(deck: Union[str, Path], output: Union[str, Path]) -> dict:
    """Bank plus controller with the smallest estimated macro area.

    Candidates combine a register gap (REG_GAPS) with the decoder pad that
    then fits the controller; the right channel only widens for the minimum
    frame. Estimates use the unpadded bank's actual bounds and decoder rows.
    """
    source = flatten(deck)
    minimum_frame = MIN_COLUMN_FRAME + (15000. if any(
        n.startswith('XSRAM_10T_CORE_') for n in source.instances) else 0.)
    if source.rows < 16:
        raise ValueError('The integrated controller needs at least 16 rows')
    output = Path(output); parts = output.with_name(output.name + '_parts')
    bank_dir = parts / 'bank'
    build_bank(deck, bank_dir, controller_channel=True)
    bm = json.loads((bank_dir / 'layout.json').read_text())
    tc = _read_controller(deck)
    dummy_pad = _dummy_pad(_dummy_trunks(tc, source.rows))
    share_completion, completion_source_order, _ = _centre_policy(tc, source.rows, source.cols)
    ten = bm.get('cell_type') == '10T'
    # Recorded frames were routed around column-split banks; an unsplit bank
    # (decoder at the left edge, V2.3.2) takes the generic frame search
    # unless _10T_UNSPLIT_FRAMES records its 2:1 shape.
    split = bm.get('column_split', True)
    recipe = _source_area_frame(tc, source.rows, source.cols, ten, bm['schematic_identity']) if split else None
    if recipe is not None:
        pad, gap, extra = recipe
        if pad or extra:
            shutil.rmtree(bank_dir)
            build_bank(deck, bank_dir, core_x=bm['array_origin_nm'][0]+pad+extra if extra else None,
                       controller_channel=True, decoder_pad=pad)
        return build(deck, output, bank_dir, gap)
    # Recorded frames were routed for controllers without per-half tracking (T3);
    # a tracking controller's extra gates and cross-frame pins take the generic search.
    recorded = (_10T_SHAPE_FRAMES.get((source.rows, source.cols), ())
                if ten and split and 'pre_far_left' not in tc.ports else
                _10T_UNSPLIT_FRAMES.get((source.rows, source.cols), ())
                if ten and not split and not dummy_pad and column_mux(source.instances) == 2 else
                _6T_FRAMES.get((source.rows, source.cols, column_mux(source.instances)), ())
                if not ten and not dummy_pad and 'pre_far_left' not in tc.ports else ())
    for pad, gap, extra in recorded:
        # A changed 10T (or recorded 6T) controller first tries the routed frames recorded for
        # its shape; the generic frame search remains the fallback.
        shutil.rmtree(bank_dir)
        build_bank(deck, bank_dir, core_x=bm['array_origin_nm'][0]+pad+extra if extra else None,
                   controller_channel=True, decoder_pad=pad)
        try:
            return build(deck, output, bank_dir, gap)
        except (RoutingError, ValueError) as error:
            # A controller that outgrew the recorded frame (V2.3.2 T1/T3 gates)
            # overflows its cell band; any other error is raised.
            if isinstance(error, ValueError) and not _band_full(error):
                raise
            print(f'MACRO recorded frame pad {pad:.0f} gap {gap:.0f} extra {extra:.0f} did not route ({error}); '
                  'generic frame search', flush=True)
        shutil.rmtree(bank_dir)
        build_bank(deck, bank_dir, controller_channel=True)
        bm = json.loads((bank_dir / 'layout.json').read_text())
    _, _, rs = _register_slot(new_layout(), deck)
    width = snap(min(bm['control_trunks_nm'].values()) - TRUNK_GAP - bm['decoder_bbox_nm'][0] - FRAME_X)
    ceiling = int((bm['core_geometry']['origin_y_nm'] - TOP_GAP) // GRID) * GRID
    unpadded = _imported(new_layout(), bank_dir, bm)
    rows = _band_rows(unpadded, bm)
    box = unpadded.cell.dbbox()
    bank_w, bank_top = box.width() * 1000, box.top * 1000
    # V2.3.2: the tracking-row driver sits below the decoder; it never pads or raises the macro.
    room, raised = float('inf'), 0.

    def smallest(fits, hi: Optional[float] = None) -> float:
        lo = 0.
        if hi is None or not fits(hi):
            lo, hi = (hi or 0.), max(GRID, 2 * (hi or 0.))
            while not fits(hi):
                if hi > 1e6: raise ValueError('Controller gates do not fit a 1 mm decoder pad')
                lo, hi = hi, 2 * hi
        while hi - lo > GRID:
            mid = snap((lo + hi) / 2)
            lo, hi = (lo, mid) if fits(mid) else (mid, hi)
        return hi

    def pad_for(band: tuple[float, float], hi: Optional[float]) -> float:
        """Use spare decoder rows before widening the channel. A decoder pad
        widens the block and every spare row over the full array height;
        lane gates route into the decoder, so they must save LANE_SAVING."""
        if _fits(tc, width, band, True, _lanes(rows), share_completion=share_completion, completion_source_order=completion_source_order):
            return 0.
        pad = smallest(lambda pad: _fits(tc, width + pad, band, True, _lanes(rows, pad), share_completion=share_completion, completion_source_order=completion_source_order), hi) + GRID
        if _fits(tc, width + pad + LANE_SAVING - GRID, band, True, share_completion=share_completion, completion_source_order=completion_source_order):
            pad = smallest(lambda pad: _fits(tc, width + pad, band, True, share_completion=share_completion, completion_source_order=completion_source_order), pad + LANE_SAVING) + GRID
        return pad

    best, previous, candidates = None, None, []
    self_timed = any(child.name == 'Xaccess_phase' for child in tc.children)
    # Overlapped-recovery controllers keep the five escape tracks also where
    # they would fit without a decoder pad; their band spacing
    # (time_control.OVERLAP_CELL_SPACE) provides the routing room.
    overlap = any(child.name == 'Xrecovered_set' for child in tc.children)
    gaps = REG_GAPS + tuple(2800. + 500. * k for k in range(20)) if self_timed else REG_GAPS
    for gap in gaps:
        bottom = _register_origin(rs, gap)[0] - 140.
        if best and bank_w * (bank_top - bottom) >= best[0]:
            break
        band = (_register_origin(rs, gap)[0], ceiling)
        # Separate completion chains impose a minimum band height. Widening
        # cannot remove those row boundaries; try a taller register gap.
        if self_timed and not _fits(tc, width + 100000., band, True, _lanes(rows, 100000.), share_completion=share_completion, completion_source_order=completion_source_order):
            continue
        fit = pad_for(band, previous)
        previous = fit
        # Keep five routing-grid tracks beyond the placement minimum for escapes.
        pads = [fit + 5 * GRID if fit or overlap else 0.]
        if dummy_pad:
            # T4: the hairpin tracks need their own strip of the decoder pad.
            pads = [max(fit + 5 * GRID, dummy_pad)]
        if room + pads[0] < 0:
            # A wider pad also gives the replica wordline driver its decoder row.
            pads.append(max(ceil(-room / GRID) * GRID, fit + 5 * GRID))
        min_frame = (max(OVERLAP_MIN_FRAME, minimum_frame) if overlap else minimum_frame) + (
            MUX_FRAME_EXTRA[column_mux(source.instances)])
        for pad in pads:
            extra = max(0. if pad else 5 * GRID, min_frame - width - pad)
            if width + pad + extra <= min_frame and not _fits(tc, width + pad + extra - 5 * GRID,
                                              (_register_origin(rs, gap)[0], ceiling - ROUTE_SLACK), True, _lanes(rows, pad), share_completion=share_completion, completion_source_order=completion_source_order):
                # A minimum-width frame is routing-limited: a band that only just
                # holds its last controller row did not route at 32 rows.
                print(f'MACRO candidate gap {gap:.0f} pad {pad:.0f} skipped: minimum frame without routing slack', flush=True)
                continue
            area = (bank_w + pad + extra) * (bank_top + (raised if room + pad < 0 else 0.) - bottom)
            print(f'MACRO candidate gap {gap:.0f} pad {pad:.0f} extra {extra:.0f} '
                  f"area {area / 1e6:.1f} um2", flush=True)
            if best is None or area < best[0] - 1e-6:
                best = (area, gap, pad, extra)
            candidates.append((area, gap, pad, extra))
    if best is None:
        raise ValueError('Controller does not fit the supported frame candidates')
    # The smallest candidate first; a frame whose controller does not route
    # falls back to the next larger candidate (overlap 256x64: a clk_buf
    # same-net gap that the heal rounds could not close).
    order = [best] + sorted((c for c in candidates if c != best), key=lambda c: c[0])
    for attempt, (_, gap, pad, extra) in enumerate(order[:FRAME_ATTEMPTS]):
        band = (_register_origin(rs, gap)[0], ceiling)
        if attempt and not (pad or extra):
            shutil.rmtree(bank_dir)
            build_bank(deck, bank_dir, controller_channel=True)
        while pad or extra:
            shutil.rmtree(bank_dir)
            build_bank(deck, bank_dir, core_x=bm['array_origin_nm'][0] + pad + extra if extra else None,
                       controller_channel=True, decoder_pad=pad)
            if not pad:
                break
            # The pad estimate shifts the unpadded decoder rows; confirm the fit
            # on the rebuilt metal.
            padded = json.loads((bank_dir / 'layout.json').read_text())
            if _fits(tc, width + pad + extra, band, True, _column_lanes(_imported(new_layout(), bank_dir, padded), padded), share_completion=share_completion, completion_source_order=completion_source_order):
                break
            pad += GRID
        try:
            return build(deck, output, bank_dir, gap)
        except (RoutingError, ValueError) as error:
            # The frame estimate does not slice wide 512-column gates (SLICE_CAP), so a
            # controller near the limit (V2.3.2 T1/T3 gates) can overflow its cell band.
            if isinstance(error, ValueError) and not _band_full(error):
                raise
            if attempt + 1 == min(FRAME_ATTEMPTS, len(order)):
                raise
            print(f'MACRO candidate gap {gap:.0f} pad {pad:.0f} did not route ({error}); next candidate', flush=True)
