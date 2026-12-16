"""Compact bank with one decoder and an N:1 mux (2, 4, 8), column-split when large and not tall.

An array with 64 rows and columns or more and no more rows than columns
(`column_split`) splits into two full-row half-arrays beside one centre
decoder, each with its own 2250 nm column-pair periphery below it. Any other
array keeps one column span right of the decoder, which then sits at the
left edge behind a supply column (V2.3.2). The right (only) span owns the tracking (replica)
column in its first slot beside the decoder, with the replica periphery pair
mirrored under it. Wordlines cross the decoder (left half) and the tracking
slots (right) on M6; bitlines drop locally on M5. TIME_CONTROL, the RWL
driver and output latch remain external until compact_center integrates them.

At N:1 a column group spans N/2 pair slots (one sense amplifier, word bit
and output latch per group) and the tracking periphery N/2 slots (decision
27): the replica's full COLUMNMUX{N} with its mux output joined across them,
over N tracking-column pitches in the core.
"""
from collections import defaultdict
from pathlib import Path
from typing import Optional, Union

from .cell_flow import leaves
from .components import Component, Instance, CellView, read_component
from .compact_array import active_replica_rows, riser_net, tracking_wordline
from .compact_decoder import make_decoder
from .compact_slots import WIDTH as SLOT_W, make_sense_slot, make_precharge_slot, make_gated_write_slot
from .dense_views import write_view
from .full_source import FullSource, flatten, column_mux
from .lib import Builder, new_layout, pya
from sram_compiler.interconnect import column_split

CONTROLS = ('PRE', 'w_en', 's_en', 'sa_iso', 'SEL0', 'SEL1')
TRUNK_PITCH = 300.             # control trunks: M6 at cx - 150 - TRUNK_PITCH * i
SELECT_CROSSING = 1000.        # N > 2, unsplit: M6 select crossings stop this far left of the channel's right edge


def controls(ratio: int = 2) -> tuple:
    """Control trunks of an N:1 bank, in trunk order from the core edge."""
    return CONTROLS[:4] + tuple(f'SEL{i}' for i in range(ratio))


def channel_right(cx: float, ratio: int = 2) -> float:
    """Right edge of the controller channel: one trunk pitch past the last
    control trunk (cx - 2100 nm at 2:1)."""
    return cx - TRUNK_PITCH * (len(controls(ratio)) + 1)


def write_driver_prefix(inst) -> str:
    """The FakeRAM macro's select-gated write drivers."""
    if 'XWRITEDRIVER_SEL_0' not in inst:
        raise ValueError('The bank needs a FakeRAM source (select-gated write drivers XWRITEDRIVER_SEL_k)')
    return 'XWRITEDRIVER_SEL'


def excluded_instances(inst) -> tuple:
    """Instances the centre integration places: TIME_CONTROL, the RWL driver
    (and the V2.3.2 T1 tracking-wordline gate XTWL_GATE) and the per-bit
    output latches XD_LATCH_k with their buffers XRD_BUF_k."""
    bits = sorted((n for n in inst if n.startswith('XD_LATCH_') and '/' not in n), key=lambda n: int(n.rsplit('_', 1)[1]))
    gate = ('XTWL_GATE',) if 'XTWL_GATE' in inst else ()
    return ('XTIME_CONTROL', 'XRWL') + gate + tuple(bits) + tuple(f'XRD_BUF_{n.rsplit("_", 1)[1]}' for n in bits)
DECODER_GAP = 225.             # FreePDK45 opposite-well spacing at array edges
# The mirrored tracking pair keeps the sense slot's L-edge mux ties (other
# nets) 60 nm from the first data slot's; 20 nm toward the centre clears
# M2 spacing. The tracking bitline lifts shift with it.
REPLICA_SLOT_SHIFT = 20.
# Unsplit bank (V2.3.2): a supply column left of the decoder stands in for the
# left half's trunk slot, at the same distance from the decoder (VSS trunk
# 1050 nm and VDD trunk 550 nm left of it, as in the split bank), so the supply
# grid's left strap pair (2700 .. 800 nm left of the VSS trunk) starts at x = 0.
SUPPLY_COLUMN = dict(VSS=2700., VDD=3200., decoder_x=3750.)


def replica_contract(source: FullSource, specs: dict[str, Component], rows: int, cols: int) -> None:
    name = f'Xsram_{rows}x1_replica_column'
    column = specs[name]
    pins = source.instances[name]['pins']
    active = active_replica_rows(source)
    riser = riser_net(source)
    expected_pins = dict(VDD='VDD',VSS='VSS',RBL='RBL',RBLB='RBLB',
                         **{f'WL{r}': riser if r in active else 'VSS' for r in range(rows)})
    if pins != expected_pins:
        raise ValueError('Unsupported replica-column boundary mapping')
    widths = {'MPGL':135,'MPGR':135,'MPDL':205,'MPDR':205,'MPUL':90,'MPUR':90}
    def check(cell, kind):
        nodes = {'MPGL':('RBL','WL','Q','VSS'), 'MPGR':('RBLB','WL','VDD','VSS'),
                 'MPDL':('Q','VDD','VSS','VSS'), 'MPDR':('VDD','Q','VSS','VSS'),
                 'MPUL':('Q','VDD','VDD','VDD'), 'MPUR':('VDD','Q','VDD','VDD')}
        if kind=='passive':
            nodes.update({n:(v[0],'VSS',v[2],v[3]) for n,v in nodes.items() if n not in ('MPGL','MPGR')})
        if kind=='dummy':
            nodes['MPGL']=('bl_node_noconnect','WL','Q','VSS')
            nodes['MPGR']=('blb_node_noconnect','WL','VDD','VSS')
        if {d.name for d in cell.devices} != set(widths):
            raise ValueError('Replica/dummy device inventory differs from dense view')
        for d in cell.devices:
            model = 'PMOS_VTG' if d.name.startswith('MPU') else 'NMOS_VTG'
            if (d.nodes!=nodes[d.name] or d.model!=model or d.fingers!=1 or
                    abs(d.width_m*1e9-widths[d.name])>1e-6 or abs(d.length_m*1e9-50)>1e-6):
                raise ValueError('Replica/dummy topology or W/L/NF differs from dense view')
    children=list(leaves(column))
    if len(children)!=rows:
        raise ValueError('Replica column must retain every source cell')
    for r,(path,cell,mapping) in enumerate(children):
        kind='replica' if r in active else 'passive'
        expected_name='Replica_CELL' if kind=='replica' else 'Replica_CELL_PASSIVE'
        if (path!=f'XReplica_CELL_{r}' or cell.name!=expected_name or
                mapping!=dict(VDD='VDD',VSS='VSS',RBL='RBL',RBLB='RBLB',WL=f'WL{r}')):
            raise ValueError('Replica cell placement differs from dense view')
        check(cell,kind)
    for c in range(cols-len(active)):
        name=f'XRWL_LOAD_{c}'
        if source.instances[name]['pins']!=dict(VDD='VDD',VSS='VSS',BL='VDD',BLB='VDD',WL='RWL'):
            raise ValueError('Dummy load boundary differs from dense view')
        check(specs[name],'dummy')


def compact_contract(deck: Union[str, Path]) -> tuple[FullSource, str, dict[str, Component], dict[str, str]]:
    """Bind the muxed source to the compact physical plan."""
    source = flatten(deck)
    rows, cols = source.rows, source.cols
    inst = source.instances
    ratio = column_mux(inst)
    step = max(4, 2 * ratio)
    if rows < 8 or rows % 8 or rows > 512 or cols < step or cols % step or cols > 512:
        raise ValueError(f'Compact {ratio}:1 bank supports 8-512 rows (multiples of 8) and {step}-512 columns '
                         f'(multiples of {step})')
    groups = cols // ratio
    mux = f'XCOLUMNMUX{ratio}'
    wd = write_driver_prefix(inst)
    core = next((n for n in inst if n in (f'XSRAM_6T_CORE_{rows}x{cols}', f'XSRAM_10T_CORE_{rows}x{cols}')), '')
    names = [core, f'Xsram_{rows}x1_replica_column'] + [f'XRWL_LOAD_{c}' for c in range(cols - len(active_replica_rows(source)))]
    names += ['XDECODER'] + [f'XWL_DRV_{r}' for r in range(rows)]
    names += [f'{p}_{c}' for c in range(cols) for p in ('XPRECHARGE', wd, 'XDIN_BUF')]
    names += [f'{p}_{g}' for g in range(groups) for p in (mux, 'XSENSEAMP')]
    names += ['XPRECHARGE_RBL', 'XREPLICA_WDRV_LOAD', 'XREPLICA_MUX', 'XREPLICA_SENSEAMP']
    missing = [n for n in names if n not in inst]
    if missing:
        raise ValueError(f'Compact bank requires a FakeRAM column-mux deck; missing {missing[:4]}')
    top = {n for n in inst if '/' not in n}
    if top - set(names) - set(excluded_instances(inst)):
        raise ValueError(f'Unexpected source instances: {sorted(top - set(names) - set(excluded_instances(inst)))[:4]}')
    specs = {n: read_component(deck, n) for n in names}
    for g in range(groups):
        m, sa = inst[f'{mux}_{g}']['pins'], inst[f'XSENSEAMP_{g}']['pins']
        want = dict(SA_IN=f'SA_IN{g}', SA_INB=f'SA_INB{g}')
        for i in range(ratio):
            want.update({f'BL{i}': f'BL{ratio * g + i}', f'BLB{i}': f'BLB{ratio * g + i}', f'SEL{i}': f'SEL{i}'})
        if any(m[k] != v for k, v in want.items()) or sa['IN'] != m['SA_IN'] or sa['INB'] != m['SA_INB']:
            raise ValueError(f'Column group {g} differs from the compact mux plan')
    rm, rs = inst['XREPLICA_MUX']['pins'], inst['XREPLICA_SENSEAMP']['pins']
    want = dict(BL0='RBL', BLB0='RBLB', SEL0='VDD', SA_IN='RBL_MUX', SA_INB='RBLB_MUX')
    want.update({f'{k}{i}': 'VDD' for i in range(1, ratio) for k in ('BL', 'BLB')})
    want.update({f'SEL{i}': 'VSS' for i in range(1, ratio)})
    if any(rm[k] != v for k, v in want.items()) or (rs['IN'], rs['INB']) != ('RBL_MUX', 'RBLB_MUX'):
        raise ValueError('Replica mux differs from the compact plan')
    for c in range(cols):
        for p in ('XPRECHARGE', wd):
            pins = inst[f'{p}_{c}']['pins']
            if (pins['BL'], pins['BLB']) != (f'BL{c}', f'BLB{c}'):
                raise ValueError(f'{p}_{c} is not on its own column')
    for name, master in [('XPRECHARGE_RBL', 'XPRECHARGE_0'), ('XREPLICA_WDRV_LOAD', f'{wd}_0'),
                         ('XREPLICA_MUX', f'{mux}_0'), ('XREPLICA_SENSEAMP', 'XSENSEAMP_0')]:
        if specs[name].identity != specs[master].identity:
            raise ValueError(f'{name} differs from its column physical master')
    if wd != 'XWRITEDRIVER':
        for c in range(cols):
            if inst[f'{wd}_{c}']['pins']['SEL'] != f'SEL{c % ratio}':
                raise ValueError(f'{wd}_{c} is not gated by its column select SEL{c % ratio}')
        if inst['XREPLICA_WDRV_LOAD']['pins']['SEL'] != 'VDD':
            raise ValueError('The replica write load must be selected (SEL = VDD)')
    for kind in ('XPRECHARGE', wd, 'XDIN_BUF', mux, 'XSENSEAMP'):
        ids = {specs[n].identity for n in specs if n.startswith(kind + '_')}
        if len(ids) != 1:
            raise ValueError(f'{kind} instances differ physically')
    replica_contract(source, specs, rows, cols)
    nets = dict(PRE=inst['XPRECHARGE_0']['pins']['ENB'], w_en=inst[f'{wd}_0']['pins']['EN'],
                s_en=inst['XSENSEAMP_0']['pins']['EN'], sa_iso=inst['XSENSEAMP_0']['pins']['ISO'],
                **{f'SEL{i}': f'SEL{i}' for i in range(ratio)})
    return source, core, specs, nets


def build(deck: Union[str, Path], output: Union[str, Path], core_x: Optional[float] = None,
          controller_channel: bool = False, decoder_pad: float = 0.) -> dict:
    """Full-row half-arrays beside one shared decoder and muxed periphery.

    ``core_x`` widens the central channel for TIME_CONTROL. With
    ``controller_channel`` the central M4 bars cross on M6, leaving room
    for the controller and separate half-array supply feeds.
    ``decoder_pad`` widens the decoder's empty left region instead, so the
    spare lower decoder rows grow along with the channel.
    """
    source, core_name, specs, cnets = compact_contract(deck)
    inst = source.instances
    rows, cols = source.rows, source.cols
    ratio = column_mux(inst)
    mux = f'XCOLUMNMUX{ratio}'
    half = ratio // 2                           # pair slots per column group (and in the tracking periphery)
    trunk_nets = controls(ratio)
    # V2.3.2: only a large array (rows, cols >= 64) no taller than wide splits around a centre decoder.
    split = column_split(rows, cols)
    span = cols // 2 if split else cols        # data columns right of the decoder
    ten = core_name.startswith('XSRAM_10T_')
    if ten:
        from .bank_core_10t import make_core
        from .compact_10t import W, H, HS
    else:
        from .compact_array import make_core
        from .compact_core import W, H, HS
    ly = new_layout()
    b = Builder(ly, f'COMPACT_BANK_{rows}X{cols}')
    row_specs = {n: specs[n] for n in ['XDECODER'] + [f'XWL_DRV_{r}' for r in range(rows)]}
    decoder = make_decoder(ly, source, row_specs, pad=decoder_pad, row_pitch=H)
    core = make_core(ly, source, specs, core_name, column_span=(cols - span, cols))
    core_left = make_core(ly, source, specs, core_name, column_span=(0, cols // 2)) if split else None
    wd = write_driver_prefix(inst)
    write_slot = make_gated_write_slot
    # One slot type per input pair of a column group (k): selects 2k and 2k + 1;
    # the group's first slot holds its amplifier and takes its word bit.
    suffix = lambda k: f'_{k}' if k else ''
    wslots = [write_slot(ly, 'CMP_WRITE_SLOT' + suffix(k), {'L': specs[f'{wd}_{2 * k}'], 'U': specs[f'{wd}_{2 * k + 1}']},
                         {'L': specs[f'XDIN_BUF_{2 * k}'], 'U': specs[f'XDIN_BUF_{2 * k + 1}']},
                         selects=(f'SEL{2 * k}', f'SEL{2 * k + 1}'), ratio=ratio, first=k == 0) for k in range(half)]
    wrep = write_slot(ly, 'CMP_WRITE_SLOT_RBL', {'U': specs['XREPLICA_WDRV_LOAD']},
                      {'U': specs['XDIN_BUF_0']}, replica=True, ratio=ratio)
    sslots = [make_sense_slot(ly, 'CMP_SENSE_SLOT' + suffix(k), specs[f'{mux}_0'], specs['XSENSEAMP_0'],
                              inputs=(2 * k, 2 * k + 1), amp=k == 0) for k in range(half)]
    sreps = [make_sense_slot(ly, 'CMP_SENSE_SLOT_RBL' + suffix(j), specs['XREPLICA_MUX'], specs['XREPLICA_SENSEAMP'],
                             replica=True, inputs=(2 * j, 2 * j + 1), amp=j == 0) for j in range(half)]
    wslot, sslot, srep = wslots[0], sslots[0], sreps[0]
    if any(v.height != wslot.height for v in wslots + [wrep]) or any(v.height != sslot.height for v in sslots + sreps):
        raise ValueError('Periphery slot types of one band differ in height')
    pslot = make_precharge_slot(ly, 'CMP_PRECHARGE_SLOT', {'L': specs['XPRECHARGE_0'], 'U': specs['XPRECHARGE_1']})
    prep = make_precharge_slot(ly, 'CMP_PRECHARGE_SLOT_RBL', {'U': specs['XPRECHARGE_RBL']}, replica=True)
    # Bands abut where facing rails share a net. Otherwise 425 nm keeps the
    # facing wells (each overhangs 100 nm) 225 nm apart and the two rails'
    # full-width M4 supply bars clear of each other.
    def gap(lower, upper):
        top = max(lower.supplies, key=lambda t: t[1]) if lower.supplies else None
        bottom = min(upper.supplies, key=lambda t: t[1]) if upper.supplies else None
        if top and bottom and top[0] == bottom[0] and abs(top[1] - lower.height) < 1e-6 and abs(bottom[1]) < 1e-6:
            return 0.
        return 425.
    sa_y = wslot.height + gap(wslot, sslot)
    pc_y = sa_y + sslot.height + gap(sslot, pslot)
    cy = pc_y + pslot.height + (2500. if ten else 1000.)
    ay = cy + core.array_y[0]          # first array row (the load row and bottom strap lie below)
    dec_w = decoder.width_nm
    # The control trunks only span the periphery band, so they sit below the
    # decoder's right edge. Opposite wells set the minimum array clearance.
    dx = core_left.width_nm + DECODER_GAP if split else SUPPLY_COLUMN['decoder_x']
    # 10T: the 6T-pitch tracking column's strap edge taps meet the decoder's
    # mid-band n-well (rows no longer align), so it keeps 100 nm more.
    right_gap = DECODER_GAP + (100. if ten else 0.)
    cx = dx + dec_w + right_gap if core_x is None else max(dx + dec_w + right_gap, core_x)
    rdx = cx + core.data_x             # right half's first data column, past the tracking slots
    # 6T: the mirrored tracking pair abuts the first data pair (REPLICA_SLOT_SHIFT);
    # 10T data pairs start 400 nm past the tracking slots, so no shift.
    rshift = 0. if ten else REPLICA_SLOT_SHIFT
    # N > 2, 10T: the further tracking sense slots start 20 nm past the
    # unshifted mirrored pair, so two slot-left M2 ends never face 60 nm apart.
    tshift = REPLICA_SLOT_SHIFT if ten and half > 1 else 0.
    def column_x(column: int) -> float:
        return column * W if column < cols - span else rdx + (column - cols + span) * W
    terminals, fingers, placed, pins = {}, [], [], {}

    def wire(layer, x, y, xx, yy, w=None):
        if controller_channel and layer == 'm4' and y == yy and y < cy:
            left, right = dx - 200., channel_right(cx, ratio)
            if min(x, xx) < left and max(x, xx) > right:
                wire('m4', min(x, xx), y, left, y, w)
                wire('m4', right, y, max(x, xx), y, w)
                for sx in (left, right):
                    via(4, sx, y); via(5, sx, y)
                wire('m6', left, y, right, y)
                return
        w = w or (70 if int(layer[1:]) < 4 else 140 if layer == 'm4' else 145)
        b.rect(layer, min(x, xx) - w / 2, min(y, yy) - w / 2, max(x, xx) + w / 2, max(y, yy) + w / 2)

    def via(n, x, y):
        b.via(n, x, y)
        for k in (n, n + 1):
            if k < 4:
                b.rect(f'm{k}', x - 35, y - 70, x + 35, y + 70)
            else:
                b.sq(f'm{k}', x, y, 140 if k == 4 else 145)

    def lift(point, upper=4):
        x, y, l = point
        for n in range(int(l[1:]), upper):
            via(n, x, y)
        return x, y

    def add(v, x, y, prefix=''):
        b.place(v.builder, x, y)
        terminals.update({'/'.join(filter(None, (prefix, n))): (x + px, y + py, l) for n, (px, py, l) in v.device_pins.items()})
        fs = getattr(v, 'physical_fingers', None)
        if fs is None:
            fs = [dict(device='/'.join(filter(None, (p, d.name))), finger=i, width_nm=d.width_m * 1e9 / d.fingers,
                       length_nm=d.length_m * 1e9, model=d.model, nodes=d.nodes)
                  for p, c, _ in leaves(v.component) for d in c.devices for i in range(d.fingers)]
        for f in fs:
            f = dict(f, device='/'.join(filter(None, (prefix, f['device']))))
            if 'gate_xy_nm' in f:
                f['gate_xy_nm'] = (x + f['gate_xy_nm'][0], y + f['gate_xy_nm'][1])
            fingers.append(f)
        placed.append(dict(instance=prefix or v.component.name, x_nm=x, y_nm=y, width_nm=v.width_nm, height_nm=v.height_nm))
        return {p: (x + px, y + py, l) for p, (px, py, l) in v.pins.items()}

    def place_slot(view, x, y, roles, mirror=False):
        """Place a slot view at x; `mirror` flips it about its vertical axis
        within the same footprint (the tracking pair: U role on the left)."""
        tx = (lambda px: x + view.width - px) if mirror else (lambda px: x + px)
        b.place(view.builder, x + view.width if mirror else x, y, mx=mirror)
        for key, (px, py, l) in view.terminals.items():
            pre, rest = key.split('.', 1)
            terminals[roles[pre] + '/' + rest] = (tx(px), y + py, l)
        for f in view.fingers:
            pre, rest = f['device'].split('.', 1)
            gx, gy = f['gate_xy_nm']
            fingers.append(dict(f, device=roles[pre] + '/' + rest, gate_xy_nm=(tx(gx), y + gy)))
        for name in dict.fromkeys(roles.values()):
            placed.append(dict(instance=name, cell=view.builder.name, x_nm=x, y_nm=y,
                               width_nm=view.width, height_nm=view.height, mirror_x=mirror))
        return {k: [(tx(px), y + py, l) for px, py, l in v] for k, v in view.pins.items()}

    cp = add(core, cx, cy)
    dp = add(decoder, dx, ay)
    left_supply_layers = {}
    if split:
        cp_left = add(core_left, 0., cy)
    else:
        # Supply column: the left half's trunk slot without the half. M4 trunks
        # over the core height (the decoder feed below joins them) and, with a
        # controller channel, M6 drops to the periphery rails (as the left half).
        cp_left = {net: (SUPPLY_COLUMN[net], cy, 'm4') for net in ('VDD', 'VSS')}
        for net in ('VDD', 'VSS'):
            b.rect('m4', SUPPLY_COLUMN[net] - 70., cy, SUPPLY_COLUMN[net] + 70., cy + core.height_nm + 70.)
        # The bank (and so the macro) starts at x = 0: the supply grid's left
        # strap pair lies left of the trunks (power_grid: VSS at 0-800 nm,
        # VDD at 1400-1900 nm), where a split bank has its left half.
        b.rect('bnd', 0., cy, SUPPLY_COLUMN['VSS'] - 70., cy + core.height_nm)
    wl_pins, core_pins = dp, cp
    for r in range(rows):
        # Both halves on M6: across the decoder (left) and across the
        # tracking column and its separation slot (right).
        a, zr = dp[f'WL{r}'], cp[f'WL{r}']
        lift(a, 6); lift(zr, 6)
        if split:
            z = cp_left[f'WL{r}']
            lift(z, 6)
            wire('m6', *a[:2], *z[:2])
        wire('m6', *a[:2], *zr[:2])
    a = cp['RWL']
    t1 = getattr(core, 'tracking_wordline', None)
    if not split:
        # The RWL driver below the decoder joins this lift on M6 (compact_center).
        lift(a, 6)
    elif t1:
        z = cp_left['RWL']
        # T1: both load rows carry M6 fold tracks on the RWL height, so the
        # driver's crossing climbs on M5 into the bottom strap row.
        y_cross = cy + t1['crossing_y']
        for point in (a, z):
            lift(point, 5)
            wire('m5', point[0], point[1], point[0], y_cross)
            via(5, point[0], y_cross)
        wire('m6', a[0], y_cross, z[0], y_cross)
    else:
        z = cp_left['RWL']
        lift(a, 6); lift(z, 6)
        wire('m6', *a[:2], *z[:2])
    # Column periphery: pair p holds columns 2p (L) and 2p+1 (U); the
    # tracking pair (U role mirrored onto the left) is the right half's first.
    bars = defaultdict(set)          # net -> {(x, y)} M4 bar pins
    supply = defaultdict(lambda: defaultdict(list))
    stacks = defaultdict(list)       # bitline x -> slot pin ys
    pairs = cols // 2
    m2_joins, m4_joins = defaultdict(list), defaultdict(list)    # N > 2: per group (tracking group 'R')
    for p in range(pairs + 1):
        last = p == pairs
        x = cx - rshift if last else column_x(2 * p)
        c = 2 * p
        k, g = (c % ratio) // 2, c // ratio
        if last:
            w = place_slot(wrep, x, 0., {'U': 'XREPLICA_WDRV_LOAD', 'L': 'XREPLICA_WDRV_LOAD'}, mirror=True)
            s = place_slot(srep, x, sa_y, {'M': 'XREPLICA_MUX', 'A': 'XREPLICA_SENSEAMP'}, mirror=True)
            q = place_slot(prep, x, pc_y, {'U': 'XPRECHARGE_RBL', 'L': 'XPRECHARGE_RBL'}, mirror=True)
            views = ((wrep, 0.), (srep, sa_y), (prep, pc_y))
            pins['RBL_MUX'] = s['RBL_MUX'][0]      # TIME_CONTROL's replica sense input
            group = 'R'
        else:
            w = place_slot(wslots[k], x, 0., {'L': f'{wd}_{c}', 'U': f'{wd}_{c + 1}',
                                              'LB': f'XDIN_BUF_{c}', 'UB': f'XDIN_BUF_{c + 1}'})
            s = place_slot(sslots[k], x, sa_y, {'M': f'{mux}_{g}', 'A': f'XSENSEAMP_{g}'} if k == 0
                           else {'M': f'{mux}_{g}'})
            q = place_slot(pslot, x, pc_y, {'L': f'XPRECHARGE_{c}', 'U': f'XPRECHARGE_{c + 1}'})
            views = ((wslots[k], 0.), (sslots[k], sa_y), (pslot, pc_y))
            group = g
            if k == 0:
                # One word bit: the U input is jumpered to the L input in the slot.
                pins[inst[f'XDIN_BUF_{c}']['pins']['A']] = w['LB.A'][0]
                pins[inst[f'XSENSEAMP_{g}']['pins']['Q']] = s['A.Q'][0]
                pins[inst[f'XSENSEAMP_{g}']['pins']['QB']] = s['A.QB'][0]
            for net in (f'SEL{c % ratio}', f'SEL{c % ratio + 1}'):
                bars[net].add(s[net][0][:2])
                if net in w:
                    # FakeRAM: the gated write drivers take the same selects.
                    bars[net].add(w[net][0][:2])
            if 'LB.A:join' in w:
                m4_joins[g].append(w['LB.A:join'][0])
        for key in [kk for kk in s if kk.endswith(':join')]:
            m2_joins[group, key].append(s[key][0])
        for view, y0 in views:
            # The shifted tracking pair leaves a gap before the first data
            # pair (N > 2: before the tracking group's next sense slot):
            # continue the slot's well bands across it.
            if (last and (rshift or tshift) and abs(x + view.width - (cx + SLOT_W - rshift)) < 1.
                    and (half == 1 or view is srep)):
                for layer in ('nwell', 'pwell'):
                    for pg in pya.Region(view.builder.cell.begin_shapes_rec(view.builder.li(layer))).merged().each():
                        bb = pg.bbox()
                        y_lo, y_hi = bb.bottom * ly.dbu * 1000 + y0, bb.top * ly.dbu * 1000 + y0
                        b.rect(layer, cx + SLOT_W - rshift - 2.5, y_lo, cx + SLOT_W + tshift + 2.5, y_hi)
            for net, y in view.supplies:
                supply[net][y0 + y].append(x)
        for role in (('U',) if last else ('L', 'U')):
            for net in ('BL', 'BLB'):
                for slot_pins in (w, q):
                    px, py, _ = slot_pins[f'{role}.{net}'][0]
                    stacks[px].append(py)
            bars['w_en'].add(w['EN'][0][:2])
            bars['PRE'].add(q[role + '.ENB'][0][:2])
        keys = ('RBL', 'RBLB') if last else ('L.BL', 'L.BLB', 'U.BL', 'U.BLB')
        for key in keys:
            px, py, _ = s[key][0]
            stacks[px].append(py)
        if 'A.EN' in s:
            bars['s_en'].add(s['A.EN'][0][:2])
            bars['sa_iso'].add(s['A.ISO'][0][:2])
    # N > 2: the tracking periphery's further sense slots (replica mux inputs
    # 2 .. N - 1, tied off) sit under the further tracking pitches.
    for j in range(1, half):
        x = cx + j * SLOT_W + tshift
        s = place_slot(sreps[j], x, sa_y, {'M': 'XREPLICA_MUX'})
        for net, y in sreps[j].supplies:
            supply[net][sa_y + y].append(x)
        for key in [kk for kk in s if kk.endswith(':join')]:
            m2_joins['R', key].append(s[key][0])
    # N > 2: each group's mux outputs join on M2 in the select row, its word
    # bit on M4 in the write slots' front row.
    for (group, key), points in m2_joins.items():
        if len(points) != half or len({y for _, y, _ in points}) != 1:
            raise ValueError(f'Group {group}: {key} joins {len(points)} of {half} slots')
        xs = [x for x, _, _ in points]
        wire('m2', min(xs), points[0][1], max(xs), points[0][1])
    for group, points in m4_joins.items():
        if len(points) != half or len({y for _, y, _ in points}) != 1:
            raise ValueError(f'Group {group}: the word bit joins {len(points)} of {half} slots')
        xs = [x for x, _, _ in points]
        wire('m4', min(xs), points[0][1], max(xs), points[0][1])
    # Bitlines: one M5 line per column from the lowest slot stack to a lift
    # in the 6T bottom strap. 10T uses staggered M4 fanout below its strap
    # so the M3 lift enclosures cannot touch its full-width VDD feed.
    from .compact_core import bitline_x as slot_bitline_x
    def stack_x(c, k):
        # The tracking pair's U role is mirrored onto the pair's left column.
        if c == cols + 1:
            return cx - rshift + 2 * 1125. - (1125. + slot_bitline_x(1)[k])
        return column_x(c - c % 2) + (c % 2) * 1125. + slot_bitline_x(c)[k]
    expected = {stack_x(c, k) for c in list(range(cols)) + [cols + 1] for k in (0, 1)}
    if set(stacks) != expected:
        raise ValueError('Slot bitline stacks do not match the source columns')
    for c in list(range(cols)) + [cols + 1]:
        for k in (0, 1):
            x = stack_x(c, k)
            target_pin = (cp if c >= cols - span else cp_left)[
                ('RBL' if k == 0 else 'RBLB') if c == cols + 1 else f'{"BL" if k == 0 else "BLB"}{c}']
            # 6T lifts on the bitline in the bottom strap (the tracking lift
            # shifts with its slot); 10T lifts 20 nm below its bottom strap and
            # jogs from the slot stack on M4.
            target = target_pin[0] - (rshift if c == cols + 1 else 0.)
            top = cy + core.strap_y - 20. if ten else target_pin[1]
            if ten:
                wire('m2', target, top, target, cy + core.strap_y + 70.)
                # End U drops first: L.BLB's 1492.5 nm riser is only
                # 195 nm from the old U.BLB drop at 1297.5 nm.
                jog = cy - 2200. + (2 * (1 - c % 2) + k) * 350.
                wire('m5', x, min(stacks[x]), x, jog)
                via(4, x, jog)
                wire('m4', x, jog, target, jog)
                via(4, target, jog)
                wire('m5', target, jog, target, top)
            else:
                if abs(target - x) > 1e-6:
                    raise ValueError('6T core bitline pin off its slot stack')
                wire('m5', x, min(stacks[x]), x, top)
            if ten:
                # A horizontal M3 landing clears the strap above while
                # the M4 landing clears the VSS feed below.
                for cut in (2, 3, 4):
                    b.via(cut, target, top)
                b.rect('m2', target - 35, top - 70, target + 35, top + 70)
                b.rect('m3', target - 70, top - 35, target + 70, top + 35)
                b.sq('m4', target, top, 140)
                b.sq('m5', target, top, 145)
            else:
                # In the bottom strap, between the load row's top-edge VSS
                # rail and the strap's own VSS rail: horizontal M3 landing.
                b.via(2, target, top)
                if c == cols + 1:
                    # Off the bitline centre by the slot shift: a horizontal
                    # landing keeps clear of the strap's column-edge M2 pad.
                    b.rect('m2', target - 70, top - 35, target + 70, top + 35)
                else:
                    b.rect('m2', target - 35, top - 70, target + 35, top + 70)
                b.rect('m3', target - 70, top - 35, target + 70, top + 35)
                b.via(3, target, top); b.sq('m4', target, top, 140)
                b.via(4, target, top); b.sq('m5', target, top, 145)
    # Control bars: M4 from each slot pin to the net's own M6 trunk.
    trunk_x = {net: cx - 150. - TRUNK_PITCH * i for i, net in enumerate(trunk_nets)}
    trunk_y = defaultdict(list)
    # Bars span the whole last data pair (the output latches tap s_en there;
    # before V2.3.2 the far-right tracking pair carried them that far).
    bar_end = rdx + span * W - 300.
    for net, sites in bars.items():
        for y in sorted({y for x, y in sites}):
            xs = [x for x, yy in sites if yy == y]
            tx = trunk_x[net]
            if controller_channel and not split:
                # TIME_CONTROL's drive pins land on each bar's M6 channel
                # crossing, which a split bank's left-half bar provides.
                left, right = dx - 200., channel_right(cx, ratio)
                if ratio > 2 and net.startswith('SEL'):
                    # N > 2: every select pin lands at the frame's right edge
                    # (compact_center.plan), so only that end of its crossing
                    # is drawn; 2N full crossings would wall off M6 over the
                    # controller (8:1: two 2.4 um walls, which deadlocked
                    # pins below them).
                    left = right - SELECT_CROSSING
                wire('m6', left, y, right, y)
                via(4, right, y); via(5, right, y)
                xs = xs + [right]
            wire('m4', min([tx] + xs), y, max([tx, bar_end] + xs), y)
            via(4, tx, y); via(5, tx, y)
            trunk_y[net].append(y)
    for net, ys in trunk_y.items():
        wire('m6', trunk_x[net], min(ys), trunk_x[net], max(ys))
        pins[cnets[net]] = (trunk_x[net], min(ys), 'm6')
    # Supplies: M4 bars on every slot boundary rail, M6 trunks right of the core.
    # The supply grid's right straps (M9 VSS on the core VSS trunk, M8 VDD
    # beside it) need the V2.3.1 trunk-to-root distance; with the tracking
    # column beside the decoder the trunk slot is the core's last slot.
    root_vdd = max(cx + core.width_nm + 600., cp['VSS'][0] + 2550.)
    root = {'VDD': root_vdd, 'VSS': root_vdd + 300.}
    left_root = {net: cp_left[net][0] for net in ('VDD', 'VSS')} if controller_channel else {}
    rail_y = defaultdict(list)
    for net, levels in supply.items():
        for y, xs in levels.items():
            if controller_channel:
                # Each half feeds its own rails. Repeated M6 power bridges
                # through the controller would consume its signal lift sites.
                # (Unsplit: no slot left of the controller; the supply column's
                # M6 drop below serves the controller rails and the grid.)
                lx = left_root[net]
                if split:
                    wire('m4', min(xs), y, lx, y)
                    via(4, lx, y); via(5, lx, y)
                right = channel_right(cx, ratio)
                wire('m4', right, y, root[net], y)
                via(4, right, y); via(5, right, y)
                wire('m6', right - 1000., y, right, y)
            else:
                wire('m4', min(xs), y, root[net], y)
            via(4, root[net], y); via(5, root[net], y)
            rail_y[net].append(y)
    for net, lx in left_root.items():
        # The left core already joins the decoder supply feed. End below
        # its first M6 wordline crossing and lift onto its existing M4 trunk.
        wire('m6', lx, min(supply[net]), lx, cy)
        via(4, lx, cy); via(5, lx, cy)
    # Core trunks run right one row inside each array: VDD on M6 to the
    # nearer root, VSS on M5 under the VDD root trunk to its own.
    for pins_, base in ((cp, ay + 1700.),):
        for net in ('VDD', 'VSS'):
            x, y, _ = pins_[net]
            yy = base + (300. if net == 'VSS' else 0.)
            layer = 'm6' if net == 'VDD' else 'm5'
            wire('m4', x, y, x, yy)
            via(4, x, yy)
            if net == 'VDD':
                via(5, x, yy)
            wire(layer, x, yy, root[net], yy)
            via(5, root[net], yy)
            rail_y[net].append(yy)
    for net, yy in (('VDD', cy - 600.), ('VSS', cy - 300.)):
        x, y, _ = cp_left[net]
        target = dp[net][0]
        # A fully used three-bit predecode has an input spine only
        # 150 nm from VSS. Its controller riser crosses this feed, so
        # use the clear M3 channel below the core instead of M5.
        layer = ('m3' if controller_channel and net == 'VSS' and any(
            l == 'm5' and abs(px - target) < 285. for px, _, l in dp.values()) else 'm5')
        left_supply_layers[net] = layer
        wire('m4', x, y, x, yy)
        cut = 3 if layer == 'm3' else 4
        via(cut, x, yy)
        wire(layer, x, yy, target, yy)
        via(cut, target, yy)
    # Decoder M2 rails leave each half on its band side, then M4 bars run right.
    halves = [(dp, (('VDD', cy - 600.), ('VSS', cy - 300.)))]
    for pins_, levels in halves:
        for net, yy in levels:
            x, y, _ = pins_[net]
            wire('m2', x, y, x, yy)
            lift((x, yy, 'm2'))
            wire('m4', x, yy, root[net], yy)
            via(4, root[net], yy); via(5, root[net], yy)
            rail_y[net].append(yy)
    for net, ys in rail_y.items():
        wire('m6', root[net], min(ys), root[net], max(ys))
        pins[net] = (root[net], min(ys), 'm6')
    # Bank boundary: nets shared with excluded instances or driven at the top.
    excluded = set()
    for n in excluded_instances(inst):
        excluded |= set(inst[n]['pins'].values())
    included = set()
    for n in specs:
        included |= set(inst[n]['pins'].values())
    ports = sorted((included & excluded) | {'VDD', 'VSS'} | {f'SEL{i}' for i in range(ratio)} | set(pins))
    for p in ports:
        if p not in pins:
            if p in wl_pins:
                pins[p] = wl_pins[p]
            elif p in core_pins:
                pins[p] = core_pins[p]
            else:
                raise ValueError(f'No physical access for bank port {p}')
    pins = {p: pins[p] for p in ports}
    for p, (x, y, l) in pins.items():
        b.label(l, p, x, y)
    comp = Component(b.name, tuple(ports), (), tuple(
        Instance(n, tuple(inst[n]['pins'][p] for p in c.ports), c) for n, c in specs.items()))
    v = CellView(comp, b, root['VSS'] + 100., cy + core.height_nm, pins, terminals, [], [], [])
    v.physical_fingers = fingers
    v.placements = placed
    metadata = dict(schema=1, artifact_kind='bank', rows=rows, cols=cols, controller_layout=False,
                    core_pitch_nm=dict(row=H, column=W), cell_type="10T" if ten else "6T",
                    decoder_band_nm=8*H, peripheral_pair_pitch_nm=2*W, row_span=rows, column_span=cols,
                    column_mux=ratio, included_instances=list(specs), excluded_instances=list(excluded_instances(inst)),
                    array_origin_nm=[cx, ay], decoder_bbox_nm=[dx, ay, dx + decoder.width_nm, ay + decoder.height_nm],
                    decoder_clearance_nm=dict(left=DECODER_GAP if split else dx - SUPPLY_COLUMN['VDD'] - 70.,
                                              right=cx-dx-dec_w,
                                              minimum=DECODER_GAP),
                    decoder_pad_nm=decoder_pad,
                    periphery_bands_nm=dict(write=[0, wslot.height], sense=[sa_y, sa_y + sslot.height],
                                            precharge=[pc_y, pc_y + pslot.height], slot_pitch=SLOT_W, slots=pairs + half),
                    core_geometry=dict(width_nm=core.width_nm, height_nm=core.height_nm,
                                       replica_x_nm=0., data_x_nm=core.data_x,
                                       origin_y_nm=cy, strap_y_nm=cy + core.strap_y),
                    right_data_origin_nm=rdx, column_split=split,
                    # Data column spans: [first column's x, columns] per half (one when unsplit).
                    array_spans_nm=[[0., cols // 2], [rdx, cols // 2]] if split else [[rdx, cols]],
                    supply_trunks_nm=root, control_trunks_nm={cnets[n]: trunk_x[n] for n in trunk_nets},
                    control_bars_nm={cnets[n]: ys for n, ys in trunk_y.items()},
                    write_supplies=[list(t) for t in wslot.supplies],
                    external_pins=pins, waveform_validation='not run', defaults_promotable=False)
    if wslot.vss_feeds:
        # V2.3.1 FakeRAM: the supply grid adds an M9 bus over these rails' bars.
        metadata['write_vss_feeds'] = wslot.vss_feeds
    if ten:
        metadata.update(candidate='10T_PD287p5', release_qualified=False,
                        replica_placement='side column and upper load row with native 6T well straps and frozen source devices')
    rx, ry = core.rwl_riser
    tracks = decoder.wlen_tracks
    first = min(tracks)
    # rwl_tap: the top of the tracking riser (controller observation);
    # rwl_pin: the RWL M6 crossing over the decoder at the load row.
    metadata.update(rwl_tap_nm=[cx + rx, cy + ry], rwl_pin_nm=list(cp['RWL']),
                    wl_en_spine_nm=[dx + first, ay + tracks[first][1]],
                    upper_decoder_top_nm=ay + decoder.height_nm,
                    tracking=dict(placement='TSMC-style: column beside the decoder (right half slot 0), '
                                  'separation slot 1, load row below the bottom strap next to the IO',
                                  column_x_nm=cx, load_row_y_nm=[cy, cy + H], riser_x_nm=cx + rx,
                                  fold_back='M3 load row to the last data slot, M4 back to the riser'))
    if t1:
        if not split:
            raise ValueError('The tracking-wordline gate (T1) needs a column-split bank')
        # V2.3.2 T1 track ends for the centre integration (gate XTWL_GATE below the decoder).
        right, left = core.tracking_wordline, core_left.tracking_wordline
        metadata['tracking_wordline_nm'] = dict(
            fold_right=[cx + right['fold_right'][0], cy + right['fold_right'][1]],
            gate_out=[cx + right['gate_out'][0], cy + right['gate_out'][1]],
            fold_left=[left['fold_left'][0], cy + left['fold_left'][1]],
            left_trunks_x=list(left['trunks_x']),
            crossing_y=cy + right['crossing_y'], riser_net=riser_net(source))
        metadata['tracking']['fold_back'] = ('both rows fold back to the gate below the decoder (M6); '
                                             'the gate output feeds the riser')
    half_width, half_height = span * W, rows * H
    if split:
        metadata['split'] = dict(axis='columns', column=cols // 2,
            left_columns=[0, cols // 2], right_columns=[cols // 2, cols], rows=[0, rows],
            left_array_origin_nm=[0., ay], right_array_origin_nm=[rdx, ay],
            periphery_origins_nm=[0., cx],
            bitcell_half_array_nm=[half_width, half_height], half_array_aspect_ratio=half_width / half_height,
            decoder='one shared decoder and one source wordline driver per logical row',
            wordlines='M3 within both arrays, M6 crossing the centre decoder',
            bitlines='M2 in each array, local M5 drops to its own column-pair periphery')
    else:
        metadata['split'] = dict(axis='none', rule='columns split when 64 <= rows <= cols (V2.3.2)',
            right_columns=[0, cols], rows=[0, rows], right_array_origin_nm=[rdx, ay], periphery_origins_nm=[cx],
            bitcell_array_nm=[half_width, half_height], array_aspect_ratio=half_width / half_height,
            supply_column_nm=dict(SUPPLY_COLUMN),
            decoder='one decoder at the left edge (behind the supply column) and one source wordline driver '
                    'per logical row',
            wordlines='M3 within the array, M6 from the decoder over the tracking slots',
            bitlines='M2 in the array, local M5 drops to the column-pair periphery')
    metadata['metal_policy'] = dict(highest_routing_layer='m6',
        core_bitlines='m2', core_wordlines='m3', periphery_bars='m4', bitline_drops='m5',
        decoder_crossings_and_control_supply_trunks='m6', upper_metals_used=False)
    metadata['left_supply_layers'] = left_supply_layers
    if controller_channel:
        metadata['controller_channel_nm'] = [dx - 200., channel_right(cx, ratio)]
        metadata['supply_bars_nm'] = dict(rail_y)
        metadata['left_supply_trunks_nm'] = left_root
    summary = Path(deck).with_name('summary.json')
    if summary.is_file():
        import hashlib
        import json
        data = json.loads(summary.read_text())
        metadata['compiler_provenance'] = {k: data.get(k) for k in ('compiler_version', 'corner', 'vdd', 'temperature',
            'variation_mode', 'real_cell_mode', 'seed', 'model_sha256', 'interconnect', 'timing', 'driver_sizes')}
        metadata['compiler_summary_sha256'] = hashlib.sha256(summary.read_bytes()).hexdigest()
    return write_view(v, output, deck, 'compact bank: array, decoder and muxed column periphery; '
                      'TIME_CONTROL, RWL driver and output latch external', metadata)
