"""Column-pair slots at the compact pitch: 2250 nm, columns c (L) and c+1 (U).

Odd columns mirror, so the pair's bitlines sit at 172.5 (BL c), 952.5
(BLB c), 1297.5 (BLB c+1) and 2077.5 nm (BL c+1). Precharge uses two
mirrored diffusion islands in one row; registers reuse the dense_slots
builder with mirror-symmetric track tables.
The sense slot is new: one 2:1 column mux and the sense amplifier of
its group, folded into three dense_rows rows:

* SEL inverters (SEL0 -> SELB0, SEL1 -> SELB1);
* isolated BL and BLB transmission-gate islands sharing select buses;
* the amplifier: P strip IN Q VDD QB INB, N strip Q net1 VSS net1 QB, with
  the tail device folded into two fingers.

The write slot puts data buffers and input inverters in one row of four
diffusion islands, followed by one row containing both BL and BLB tristates
(one full-width finger per device). Both columns share the source EN net.

The replica slots keep the replica column in the U position; its mux input
1, select inputs and DIN are tied to the rails as in the source.

A 4:1 or 8:1 mux (V2.3.2) spans N/2 pair slots: each slot holds two of the
group's mux inputs, and only the group's first slot its sense amplifier (the
others keep the amplifier row's wells, rails and taps). A metal-only select
row under the SEL inverters carries the N select bars at SELECT_PITCH and
the M2 joins of the group's mux outputs; the write slot's select NAND row
grows to hold N select landings, and an M4 join carries the word bit to the
group's other slots. The tracking periphery widens the same way.
"""
from collections import defaultdict

from math import ceil

from .dense_rows import make_row, Gate, RowView
from .dense_rows import X0, PITCH, LEVEL
from .dense_slots import _Slot, SlotView, _devices, _named, _even
from .lib import Builder, new_layout, pya, u
from .components import Component

WIDTH = 2250.
_L = dict(BL=172.5, BLB=952.5, DIN=312.5, DINB=452.5, ENB=592.5, EN=732.5)
TRACKS = {'L': _L, 'U': {k: WIDTH - x for k, x in _L.items()}}
BUFFER = dict(A_L=872.5, X_L=140., A_U=WIDTH - 872.5, X_U=WIDTH - 140.)
# Register tracks: the 1410 nm searched set with Q moved to the wider buffer
# inputs; a conflict-repair loop then moved L.z5 and four U tracks (7730 nm).
REGISTER = {
    'CLK': 140.,
    'L': dict(CLKB=280., z2=700., D=140., Q=BUFFER['A_L'], D_b=420., z1=1050., z3=1225.,
              z4=1190., z5=560., QB=420.),
    'U': dict(CLKB=280., z2=1120., D=1680., Q=BUFFER['A_U'], D_b=700., z1=1260., z3=420.,
              z4=560., z5=1855., QB=2030.),
}
GEOMETRY = dict(width=WIDTH, tracks=TRACKS, buffer=BUFFER, pre_tap=WIDTH / 2, supply_x=0.,
                register=REGISTER, buffer_swap=True, buffer_pitch=300.)
# Sense-slot M3 tracks (left half for group input 0 / SA_IN, right half mirrored).
SENSE = dict(SEL0=312.5, SELB0=452.5, SA_IN=592.5, Q=732.5,
             SEL1=WIDTH - 312.5, SELB1=WIDTH - 452.5, SA_INB=WIDTH - 592.5, QB=WIDTH - 732.5,
             EN=WIDTH / 2, ISO=WIDTH / 2)
# N > 2 (V2.3.2): select M4 bars at this pitch in both bands, so their M6
# channel crossings and the controller's drive pins keep their spacing.
SELECT_PITCH = 300.
# Mux-output joins (M2) in the select row, between the select bars.
JOIN_Y = dict(SA_IN=SELECT_PITCH / 2, SA_INB=1.5 * SELECT_PITCH)


def mux_fan_in(mux: Component) -> int:
    """N of a COLUMNMUX{N} source component (one SEL inverter per input)."""
    return sum(1 for n in _devices(mux) if n.startswith('MInvp_'))


def select_row(ratio: int) -> float:
    """Height of the sense slot's metal-only select row (none at 2:1)."""
    return SELECT_PITCH * ratio if ratio > 2 else 0.


def _empty_row(layout: pya.Layout, name: str, like: RowView) -> RowView:
    """``like``'s wells, rails and well taps without devices: a sense slot
    without its group's amplifier keeps the band's rows, rails and wells."""
    b = Builder(layout, name)
    for layer in ('nwell', 'pwell', 'vtg'):
        region = pya.Region(like.builder.cell.begin_shapes_rec(like.builder.li(layer))).merged()
        b.cell.shapes(b.li(layer)).insert(region)
    for net, y in like.rails.items():
        b.rect('m1', -70, y - 35, WIDTH + 70, y + 35)
        b.rect('active', X0 - 45, y - 45, X0 + 45, y + 45)
        b.rect('pplus' if net == 'VSS' else 'nplus', X0 - 60, y - 60, X0 + 60, y + 60)
        b.cont(X0, y)
    return RowView(b, WIDTH, like.height, {}, {}, [], dict(like.rails))


def _row(layout, name, columns, p_sd, n_sd, levels, reach, min_region=None, pitch=PITCH):
    return make_row(layout, name, columns, p_sd, n_sd, levels, reach, width=WIDTH, min_region=min_region, pitch=pitch)


def _strip_levels(kind, nets, reach):
    """Interval colouring of a strip's bars; only the strip's own rail
    supply straps without a bar (a replica's tied-high N contact needs one)."""
    rail = 'VDD' if kind == 'p' else 'VSS'
    sites = defaultdict(list)
    for i, net in enumerate(nets):
        if net != rail:
            sites[net].append(X0 + PITCH * i)
    levels, ends = {}, []
    for lo, hi, net in sorted((min(v + reach.get(n, [])) - 70, max(v + reach.get(n, [])) + 70, n)
                              for n, v in sites.items()):
        level = next((k for k, e in enumerate(ends) if lo - e >= 70), len(ends))
        if level == len(ends):
            ends.append(hi)
        else:
            ends[level] = hi
        levels[(kind, net)] = level
    return levels


def make_sense_slot(layout: pya.Layout, name: str, mux: Component, sa: Component,
                    replica: bool = False, inputs: tuple[int, int] = (0, 1), amp: bool = True) -> SlotView:
    """mux: COLUMNMUX{N} source component, sa: SENSEAMP component.

    Device names keep the M./A. role prefix (mux / amplifier). ``inputs``
    are the group's mux inputs in the L and U positions; ``amp`` places the
    group's amplifier (its first slot). replica maps mux input 0 to the
    replica bitlines in the U position and ties every other input and every
    select to the rails, as the source does.
    """
    s = _Slot(layout, name)
    md = {n: _named(d, 'M.', n) for n, d in _devices(mux).items()}
    ad = {n: _named(d, 'A.', n) for n, d in _devices(sa).items()}
    ratio = mux_fan_in(mux)
    a, b = inputs
    if (ratio not in (2, 4, 8) or set(md) != {f'{k}_{i}' for k in ('MInvp', 'MInvn', 'MMuxn_BL', 'MMuxp_BL',
                                                                   'MMuxn_BLB', 'MMuxp_BLB') for i in range(ratio)}
            or set(ad) != {f'M{i}' for i in range(1, 8)}):
        raise ValueError('Compact sense slot requires the source COLUMNMUX{N} (N = 2, 4, 8) and SENSEAMP')
    if not (0 <= a < b < ratio and b == a + 1 and a % 2 == 0) or amp != (a == 0):
        raise ValueError(f'Sense slot inputs {inputs}: one input pair per slot, the amplifier in the first')
    spacer = select_row(ratio)
    s.y = spacer
    # Row nets. Normal: inputs are the pair's bitlines; replica: RBL/RBLB in
    # the U position, every other input at VDD, SEL0 at VDD and the others at VSS.
    sel = lambda i: ('VDD' if i == 0 else 'VSS') if replica else f'SEL{i}'
    if replica:
        net = dict(BL0='RBL' if a == 0 else 'VDD', BL1='VDD', BLB0='RBLB' if a == 0 else 'VDD', BLB1='VDD',
                   SEL0=sel(a), SEL1=sel(b), SELB0='M.SELB0', SELB1='M.SELB1', SA_IN='RBL_MUX', SA_INB='RBLB_MUX')
        bl_x = dict(BL0=TRACKS['U']['BL'], BLB0=TRACKS['U']['BLB']) if a == 0 else {}
    else:
        net = dict(BL0='L.BL', BL1='U.BL', BLB0='L.BLB', BLB1='U.BLB', SEL0=sel(a), SEL1=sel(b),
                   SELB0='M.SELB0', SELB1='M.SELB1', SA_IN='SA_IN', SA_INB='SA_INB')
        bl_x = dict(BL0=TRACKS['L']['BL'], BL1=TRACKS['U']['BL'], BLB0=TRACKS['L']['BLB'], BLB1=TRACKS['U']['BLB'])
    supply = {'VDD', 'VSS'}
    # Supply-held nets with bars meet a rail tie track: the select taps for
    # the selects, the unused L-position bitline x for VDD-held inputs when
    # no select is at VDD (the tracking group's further slots).
    ties = defaultdict(list)
    if replica:
        ties[net['SEL0']].append(SENSE['SEL0'])
        ties[net['SEL1']].append(SENSE['SEL1'])
        if 'VDD' not in ties:
            ties['VDD'].append(TRACKS['L']['BL'])
    mux_map = {'VDD': 'VDD', 'VSS': 'VSS', 'SA_IN': net['SA_IN'], 'SA_INB': net['SA_INB'],
               f'SEL{a}': net['SEL0'], f'SEL{b}': net['SEL1'], f'BL{a}': net['BL0'], f'BL{b}': net['BL1'],
               f'BLB{a}': net['BLB0'], f'BLB{b}': net['BLB1'], f'SELB{a}': net['SELB0'], f'SELB{b}': net['SELB1']}
    track = lambda key: [SENSE[key]]
    def reach_of(nets):
        out = {}
        for key, n in nets.items():
            if n in supply:
                out[n] = ties[n]
                continue
            out[n] = [bl_x[key]] if key in bl_x else track(key) if key in SENSE else []
        return out
    g = lambda d, f, w, m: Gate(d, f, w, m)
    w135 = lambda d: d.width_m * 1e9
    dev = lambda k, i: md[f'{k}_{(a, b)[i]}']
    # 1: SEL inverters
    inv = [(g(dev('MInvp', 0), 0, w135(dev('MInvp', 0)), mux_map), g(dev('MInvn', 0), 0, w135(dev('MInvn', 0)), mux_map)),
           (g(dev('MInvp', 1), 0, w135(dev('MInvp', 1)), mux_map), g(dev('MInvn', 1), 0, w135(dev('MInvn', 1)), mux_map))]
    keys = dict(SEL0=net['SEL0'], SEL1=net['SEL1'], SELB0=net['SELB0'], SELB1=net['SELB1'])
    reach = reach_of(keys)
    p_sd = [net['SELB0'], 'VDD', net['SELB1']]
    n_sd = [net['SELB0'], 'VSS', net['SELB1']]
    # Fixed levels keep normal and replica rows the same height.
    levels = {('g', net['SEL0']): 0, ('g', net['SEL1']): 0}
    for k in ('p', 'n'):
        levels.update({(k, net['SELB0']): 0, (k, net['SELB1']): 0})
    # Two gates need little of the slot width. Spreading them lets both
    # select gates and their disjoint output bars share one level.
    rows = [('inv', _row(layout, f'{name}_SEL', inv, p_sd, n_sd, levels, reach, pitch=400.))]
    # One switch row: separate BL/BLB diffusion islands share the rails,
    # wells and select buses. Each island still contains both source TGs.
    switch = []
    for tag, out in (('BL', 'SA_IN'), ('BLB', 'SA_INB')):
        cols = [(g(dev(f'MMuxp_{tag}', 0), 0, w135(dev(f'MMuxp_{tag}', 0)), mux_map),
                 g(dev(f'MMuxn_{tag}', 0), 0, w135(dev(f'MMuxn_{tag}', 0)), mux_map)),
                (g(dev(f'MMuxp_{tag}', 1), 0, w135(dev(f'MMuxp_{tag}', 1)), mux_map),
                 g(dev(f'MMuxn_{tag}', 1), 0, w135(dev(f'MMuxn_{tag}', 1)), mux_map))]
        sd = [net[tag + '0'], net[out], net[tag + '1']]
        keys = {tag + '0': net[tag + '0'], tag + '1': net[tag + '1'], out: net[out],
                'SEL0': net['SEL0'], 'SEL1': net['SEL1'], 'SELB0': net['SELB0'], 'SELB1': net['SELB1']}
        reach = reach_of(keys)
        levels = {('g', net['SEL0']): 0, ('g', net['SEL1']): 1, ('g', net['SELB0']): 2, ('g', net['SELB1']): 3}
        # Bitline bars stay off strip level 0: their M4 landings must clear
        # the column-edge supply stacks 172.5 nm away.
        for k in ('p', 'n'):
            rail = 'VDD' if k == 'p' else 'VSS'
            levels.update({(k, n): v for n, v in ((net[out], 0), (sd[0], 3 if replica and tag == 'BLB' else 1),
                                                 (sd[2], 2 if replica or tag == 'BL' else 3)) if n != rail})
        # The replica's tied-high P contact needs no bar; keep both slots'
        # four-level regions so their rails abut.
        switch.append(make_row(layout, f'{name}_{tag}', cols, sd, sd, levels, reach,
                               width=WIDTH, x0=100. if tag == 'BL' else 1225.,
                               min_region={'p': 495., 'n': 495.}, pitch=400.))
    rows.append(('mux', _merge_rows(layout, name + '_MUX', switch)))
    # Amplifier
    amap = {'VDD': 'VDD', 'VSS': 'VSS', 'EN': 'A.EN', 'ISO': 'A.ISO', 'IN': net['SA_IN'], 'INB': net['SA_INB'],
            'Q': 'A.Q', 'QB': 'A.QB', 'net1': 'A.net1'}
    m7 = _even(w135(ad['M7']), 2)
    cols = [(g(ad['M5'], 0, w135(ad['M5']), amap), g(ad['M1'], 0, w135(ad['M1']), amap)),
            (g(ad['M2'], 0, w135(ad['M2']), amap), g(ad['M7'], 0, m7, amap)),
            (g(ad['M4'], 0, w135(ad['M4']), amap), g(ad['M7'], 1, m7, amap)),
            (g(ad['M6'], 0, w135(ad['M6']), amap), g(ad['M3'], 0, w135(ad['M3']), amap))]
    p_sd = [amap['IN'], 'A.Q', 'VDD', 'A.QB', amap['INB']]
    n_sd = ['A.Q', 'A.net1', 'VSS', 'A.net1', 'A.QB']
    reach = {amap['IN']: track('SA_IN'), amap['INB']: track('SA_INB'), 'A.Q': track('Q'), 'A.QB': track('QB'),
             'A.EN': track('EN'), 'A.ISO': track('ISO'), 'A.net1': []}
    levels = {('g', 'A.EN'): 0, ('g', 'A.QB'): 1, ('g', 'A.Q'): 2, ('g', 'A.ISO'): 3}
    for k, sd in (('p', p_sd), ('n', n_sd)):
        levels.update(_strip_levels(k, sd, reach))
    amp_row = _row(layout if amp else new_layout(), f'{name}_AMP', cols, p_sd, n_sd, levels, reach)
    # Without the amplifier the slot still lies under the band's s_en and
    # sa_iso bars (their heights bound the output windows below).
    amp_y = s.y + sum(row.height for _, row in rows)
    amp_bars = {key[0]: amp_y + y for key, (y, x0, x1) in amp_row.bars.items() if key[0] in ('A.EN', 'A.ISO')}
    rows.append(('amp', amp_row if amp else _empty_row(layout, f'{name}_NOAMP', amp_row)))
    for i, (tag, row) in enumerate(rows):
        s.add(row, i % 2 == 1, None)
    pins = defaultdict(list)
    # Bitline stacks onto the column M5 lines.
    for key, x in bl_x.items():
        n = net[key]
        ys = s.stack(n, x)
        pins[n].append((x, min(ys), 'm5'))
    # Local tracks, and rail ties for nets the replica holds at a supply.
    spans = {}
    for key in ('SELB0', 'SELB1', 'SA_IN', 'SA_INB'):
        lo, hi = s.track(net[key], SENSE[key])
        if key.startswith('SA_'):
            spans[net[key]] = (SENSE[key], lo, hi)
    if amp:
        for key in ('Q', 'QB'):
            lo, hi = s.track('A.' + key, SENSE[key])
            spans['A.' + key] = (SENSE[key], lo, hi)
    for key in ('SEL0', 'SEL1'):
        n = net[key]
        if n in supply:
            _tie(s, n, SENSE[key])
            continue
        if spacer:
            # N > 2: every select lands in the select row at its own height.
            y = SELECT_PITCH * int(n[3:])
            s.track(n, SENSE[key], extra=(y,))
        else:
            s.track(n, SENSE[key])
            # Distinct select levels keep their M4 bars clear of bitline stacks.
            ys = [y for y, x0, x1 in s.bars[n]]
            y = min(ys) if key == 'SEL0' else max(ys)
        s.b.via(3, SENSE[key], y); s.b.sq('m4', SENSE[key], y, 140)
        pins[n].append((SENSE[key], y, 'm4'))
    if replica and 'VDD' not in (net['SEL0'], net['SEL1']):
        # The tracking group's further slots: no select tie reaches VDD, so
        # the VDD-held inputs take their own tie on the free L bitline track.
        _tie(s, 'VDD', TRACKS['L']['BL'])
    if spacer:
        # The group's mux outputs leave on M2 in the select row; the bank
        # joins each group's slots there.
        for key in ('SA_IN', 'SA_INB'):
            x, y = SENSE[key], JOIN_Y[key]
            s.track(net[key], x, extra=(y,))
            s.b.via(2, x, y); s.rect('m2', x - 70., y - 35., x + 70., y + 35.)
            pins[net[key] + ':join'].append((x, y, 'm2'))
    if amp:
        for key in ('EN', 'ISO'):
            (y, x0, x1), = s.bars['A.' + key]
            s.b.via(2, SENSE[key], y); s.via(3, SENSE[key], y)
            s.m3.append(('A.' + key, SENSE[key], y - 70, y + 70))
            pins['A.' + key].append((SENSE[key], y, 'm4'))
    supplies = s.supplies(0.)
    # Mux outputs and amplifier outputs are taken where an M4 landing clears
    # every bank-wide M4 bar crossing the slot (rails and control pins).
    bars = sorted([y for _, y in supplies] + [p[1] for k in (net['SEL0'], net['SEL1']) for p in pins.get(k, [])]
                  + [amp_bars[k] for k in ('A.EN', 'A.ISO')])
    for n, (x, lo, hi) in spans.items():
        pins[n].append((x, _window(lo + 70., hi - 70., bars), 'm3'))
    s.audit()
    s.b.rect('bnd', 0, 0, WIDTH, s.y)
    return SlotView(s.b, WIDTH, s.y, s.terminals, s.fingers, dict(pins), supplies, s.m3, s.rows)


def _window(lo, hi, bars, clear=280.):
    """Grid point in [lo, hi] farthest from every bar centre (at least clear)."""
    best = max((min((abs(y - b) for b in bars), default=1e9), y)
               for y in (lo + 2.5 * k for k in range(int((hi - lo) // 2.5) + 1)))
    if best[0] < clear:
        raise ValueError('No M4 landing window on the track')
    return best[1]


def _merge_rows(layout: pya.Layout, name: str, rows: list[RowView]) -> RowView:
    """Co-planar diffusion islands with common rails and bar levels."""
    b = Builder(layout, name)
    bars, terminals, fingers = {}, {}, []
    height = rows[0].height
    for row in rows:
        if row.height != height or row.rails != rows[0].rails:
            raise ValueError('Merged islands require identical rail and well geometry')
        b.place(row.builder)
        for key, (y, lo, hi) in row.bars.items():
            if key in bars:
                old, a, z = bars[key]
                if old != y:
                    raise ValueError('Merged bars disagree on their level')
                lo, hi = min(lo, a), max(hi, z)
            bars[key] = (y, lo, hi)
        terminals.update(row.terminals)
        fingers.extend(row.fingers)
    # Same-net islands need one continuous bus; check every other bus on
    # that level before drawing the union (including its via enclosure).
    for key, (y, lo, hi) in bars.items():
        for other, (oy, a, z) in bars.items():
            if key[0] != other[0] and y == oy and max(lo, a) - min(hi, z) < 210.:
                raise ValueError(f'Merged bars {key[0]} and {other[0]} collide')
        b.rect('m2', lo - 70., y - 35., hi + 70., y + 35.)
    return RowView(b, WIDTH, height, bars, terminals, fingers, rows[0].rails)


def make_precharge_slot(layout: pya.Layout, name: str, precharges: dict[str, Component],
                        replica: bool = False) -> SlotView:
    """Pitch-aligned precharge pair sharing one PRE bus and one VDD rail.

    Each column keeps its own three-device diffusion island. The U island
    mirrors L about the pair centre, matching the mirrored array bitlines.
    Full-width fingers use the spare horizontal pitch to avoid a second
    row. VDD faces the sense slot so the two bands share their rail. The
    replica retains only U, at the same coordinates as a normal pair.
    """
    s = _Slot(layout, name)
    rows = []
    roles = ('U',) if replica else ('L', 'U')
    for role in roles:
        devs = {n: _named(d, role + '.', n) for n, d in _devices(precharges[role]).items()}
        if set(devs) != {'M1', 'M2', 'M3'}:
            raise ValueError('Compact precharge requires the source three-PMOS cell')
        nets = dict(VDD='VDD', ENB='PRE', BL=role + '.BL', BLB=role + '.BLB')
        order = ('M1', 'M2', 'M3') if role == 'L' else ('M3', 'M2', 'M1')
        sd = ('BL', 'VDD', 'BLB', 'BL') if role == 'L' else ('BL', 'BLB', 'VDD', 'BL')
        gates = [(Gate(devs[n], 0, devs[n].width_m * 1e9, nets), None) for n in order]
        levels = {('g', 'PRE'): 0, ('p', nets['BL']): 1, ('p', nets['BLB']): 2}
        reach = {nets[n]: [TRACKS[role][n]] for n in ('BL', 'BLB')}
        reach['PRE'] = [WIDTH / 2]
        # 115 nm leaves the outer implant/endcap margin; the opposite
        # island is its exact x mirror. Both bars clear the central gap.
        x0 = 115. if role == 'L' else WIDTH - 115. - 3 * PITCH
        rows.append(make_row(layout, name + '_' + role + '_PC', gates,
                             [nets[n] for n in sd], None, levels, reach,
                             width=WIDTH, x0=x0, min_region={'p': 465.}))
    s.add(_merge_rows(layout, name + '_ROW', rows), True, None)
    pins = defaultdict(list)
    for role in roles:
        for net in ('BL', 'BLB'):
            x = TRACKS[role][net]
            ys = s.stack(role + '.' + net, x)
            pins[role + '.' + net].append((x, min(ys), 'm5'))
    (y, _, _), = s.bars['PRE']
    tap = WIDTH / 2
    s.b.via(2, tap, y); s.via(3, tap, y)
    s.m3.append(('PRE', tap, y - 70, y + 70))
    for role in roles:
        pins[role + '.ENB'].append((tap, y, 'm4'))
    supplies = s.supplies(0.)
    s.audit()
    s.b.rect('bnd', 0, 0, WIDTH, s.y)
    return SlotView(s.b, WIDTH, s.y, s.terminals, s.fingers, dict(pins), supplies, s.m3, s.rows)


def _tie(s, net, x):
    """Join every bar of a supply-held net at x to the nearest rail of it."""
    ys = [y for y, x0, x1 in s.bars[net] if x0 - 1e-6 <= x <= x1 + 1e-6]
    rails = [y for n, y in s.boundaries if n == net]
    if not ys or not rails:
        raise ValueError(f'No {net} bar or rail at x={x}')
    rail = min(rails, key=lambda r: min(abs(r - y) for y in ys))
    s.track(net, x, extra=(rail,))
    s.b.via(1, x, rail); s.b.via(2, x, rail)
    s.rect('m2', x - 35, rail - 70, x + 35, rail + 70)


# ---------------------------------------------------------------------------
# V2.3.1 FakeRAM interface: select-gated write drivers (WRITEDRIVER_SEL).
# ---------------------------------------------------------------------------
GATED_EN_TRACK = WIDTH / 2          # shared w_en, NAND row only
SEL_TRACK = {'L': 312.5, 'U': WIDTH - 312.5}
CUT_PITCH = 150.                    # 70 nm cut + 80 nm via spacing


def _rail_feed(s: _Slot, y: float, rise: bool = True) -> dict:
    """Multi-cut feed of a 70 nm M1 VSS rail of the gated write slot.

    The selected drivers' bitline current (tristate rail) and the select
    NANDs' discharge (bottom rail) reached the bank's M4 bars through one
    via1/via2 stack per slot (2 x 88 ohm in the kit deck; via3 and up are
    0 ohm): on 64x64 at FF the drivers' local VSS rose 0.19-0.22 V, and on
    64x68 the output latches abutting the bottom rail rose 0.12 V. An M2
    strip over the rail takes via1 cuts along it; with `rise`, via2/via3
    cuts reach an M4 strip under the bank bar wherever M3 is free (not on
    the bottom rail, whose M3 neighbours below belong to the abutting
    register band).
    """
    def box(x0, y0, x1, y1):
        return pya.Region(pya.Box(u(x0), u(y0), u(x1), u(y1)))

    def region(layer):
        # Slots tile at WIDTH: the neighbours' shapes near each boundary
        # (their own boundary stacks) are obstructions too.
        r = pya.Region(s.b.cell.begin_shapes_rec(s.b.li(layer))).merged()
        edge = box(-400., -1e6, 400., 1e6)
        return (r + (r & edge).moved(u(WIDTH), 0) + (r & edge.moved(u(WIDTH), 0)).moved(-u(WIDTH), 0)).merged()

    m1, m2, m3, cont = region('m1'), region('m2'), region('m3'), region('cont')
    v1, v2, v3 = region('v1'), region('v2'), region('v3')
    strip = box(0., y - 35., WIDTH, y + 35.)
    # Only rail ties (M2 over a via1 on this rail) may meet the strip.
    ties = m2.interacting(v1 & strip)
    if not (m2.not_interacting(ties) & strip.sized(u(70.))).is_empty():
        raise ValueError(f'M2 next to the {y} nm VSS rail; no room for its strip')
    s.rect('m2', 0., y - 35., WIDTH, y + 35.)
    cuts = {1: [], 2: []}
    for x in [round(k * 2.5, 1) for k in range(14, int((WIDTH - 35.) / 2.5) + 1)]:
        cut = box(x - 35., y - 35., x + 35., y + 35.)
        if (not cuts[1] or x - cuts[1][-1] >= CUT_PITCH) and (box(x - 70., y - 35., x + 70., y + 35.) - m1).is_empty() \
                and (cut.sized(u(80.)) & v1).is_empty() and (cut & cont).is_empty():
            cuts[1].append(x)
        pad = box(x - 35., y - 70., x + 35., y + 70.)
        if rise and (not cuts[2] or x - cuts[2][-1] >= CUT_PITCH) \
                and (pad.sized(u(70.)) & m3).is_empty() \
                and (cut.sized(u(80.)) & (v2 + v3)).is_empty():
            cuts[2].append(x)
    for x in cuts[1]:
        s.b.via(1, x, y)
    for x in cuts[2]:
        s.b.via(2, x, y); s.b.via(3, x, y)
        s.rect('m3', x - 35., y - 70., x + 35., y + 70.)
        s.m3.append(('VSS', x, y - 70., y + 70.))
    if len(cuts[1]) < 4 or rise and len(cuts[2]) < 2:
        raise ValueError(f'VSS rail at {y} nm takes only {len(cuts[1])} via1 / {len(cuts[2])} via2 cuts')
    if cuts[2]:
        s.rect('m4', min(cuts[2]) - 70., y - 70., max(cuts[2]) + 70., y + 70.)
    return dict(rail_y_nm=y, via1=len(cuts[1]), via2=len(cuts[2]))


def _gated_nets(r: str, replica: bool, selects: tuple[str, str] = ('SEL0', 'SEL1')) -> dict[str, str]:
    n = {k: r + '.' + k for k in ('DIN', 'DINB', 'ENB', 'EN_loc', 'nsel', 'BL', 'BLB',
                                  'int1', 'int2', 'int3', 'int4')}
    n.update(VDD='VDD', VSS='VSS', EN='EN', SEL='VDD' if replica else (selects[0] if r == 'L' else selects[1]))
    if replica:
        n['DIN'] = 'VSS'
    return n


def _gated_front_row(layout: pya.Layout, name: str, devs: dict, buffers: dict[str, Component],
                     nets: dict, replica: bool) -> RowView:
    """The write front row: each inverter island holds the DIN inverter and
    the local enable inverter (ENB -> EN_loc) instead of the EN inverter."""
    gate_levels = {'LB.X': 0, 'L.DIN': 1, 'LB.A': 2, 'L.ENB': 0,
                   'U.DIN': 1, 'UB.A': 2, 'UB.X': 0, 'U.ENB': 0}
    strip_levels = {'L.DIN': 0, 'LB.X': 1, 'L.DINB': 2, 'L.EN_loc': 0,
                    'U.DINB': 1, 'U.EN_loc': 0, 'UB.X': 2, 'U.DIN': 0}
    reach = {}
    for role in ('L', 'U'):
        reach.update({role + 'B.A': [BUFFER['A_' + role]], role + 'B.X': [BUFFER['X_' + role]]})
        reach.update({role + '.' + n: [TRACKS[role][n]] for n in ('DIN', 'DINB', 'ENB')})
        reach[role + '.EN_loc'] = [TRACKS[role]['EN']]
    bd = {r: {n: _named(d, r + 'B.', n) for n, d in _devices(buffers[r]).items()} for r in ('L', 'U')}
    region = {kind: max(355., max(d.width_m * 1e9 for r in ('L', 'U')
                                for d in (*bd[r].values(), *(devs[r][f'M{i}'] for i in (1, 2, 15, 16)))
                                if d.model == model))
              for kind, model in (('p', 'PMOS_VTG'), ('n', 'NMOS_VTG'))}
    rows = []
    for index, (role, kind) in enumerate((('L', 'buf'), ('L', 'inv'), ('U', 'inv'), ('U', 'buf'))):
        if replica and (role == 'L' or kind == 'buf'):
            continue
        if kind == 'buf':
            cols = []
            for stage in ((1, 0) if role == 'L' else (0, 1)):
                inp = role + ('B.A' if stage == 0 else 'B.X')
                out = role + ('B.X' if stage == 0 else '.DIN')
                mapping = dict(A=inp, Z=out, VDD='VDD', VSS='VSS')
                cols.append(tuple(Gate(bd[role][f'Xinv{stage}/Mpinv_{k}'], 0,
                                       bd[role][f'Xinv{stage}/Mpinv_{k}'].width_m * 1e9, mapping)
                                  for k in ('pmos', 'nmos')))
            sd = [role + '.DIN', 'VDD', role + 'B.X'] if role == 'L' else [role + 'B.X', 'VDD', role + '.DIN']
        else:
            cols = [tuple(Gate(devs[role][f'M{i}'], 0, devs[role][f'M{i}'].width_m * 1e9, nets[role])
                          for i in pair) for pair in ((1, 2), (15, 16))]
            sd = [role + '.DINB', 'VDD', role + '.EN_loc']
        levels = {('g', 'VSS' if replica and n == 'U.DIN' else n): lv for n, lv in gate_levels.items()}
        levels.update({(k, n): lv for n, lv in strip_levels.items() for k in ('p', 'n')})
        n_sd = ['VSS' if n == 'VDD' else n for n in sd]
        if replica:
            reach['VSS'] = [TRACKS['U']['DIN']]
        rows.append(make_row(layout, f'{name}_{role}_{kind.upper()}', cols, sd, n_sd, levels, reach,
                             width=WIDTH, x0=100. + 535. * index, min_region=region, min_gate_level=2))
    return _merge_rows(layout, name + '_FRONT', rows)


def _gated_nand_row(layout: pya.Layout, name: str, devs: dict, nets: dict, roles, min_gate_level: int = 1) -> RowView:
    """ENB = NAND(SEL, EN): L island (SEL, EN) at the left edge, U mirrored.
    ``min_gate_level`` above 1 heightens the row (N > 2: select landings)."""
    rows = []
    region = {kind: max(355., max(devs[r][f'M{i}'].width_m * 1e9 for r in roles for i in (3, 4, 13, 14)
                                  if devs[r][f'M{i}'].model == model))
              for kind, model in (('p', 'PMOS_VTG'), ('n', 'NMOS_VTG'))}
    for r in ('L', 'U'):
        if r not in roles:
            continue
        n = nets[r]
        sel, en = (13, 14), (3, 4)
        order = (sel, en) if r == 'L' else (en, sel)
        cols = [tuple(Gate(devs[r][f'M{i}'], 0, devs[r][f'M{i}'].width_m * 1e9, n) for i in pair) for pair in order]
        p_sd = [n['ENB'], 'VDD', n['ENB']]
        n_sd = [n['VSS'], n['nsel'], n['ENB']] if r == 'L' else [n['ENB'], n['nsel'], n['VSS']]
        levels = {('g', 'EN'): 0, ('g', n['SEL']): 1, ('p', n['ENB']): 0, ('n', n['ENB']): 0, ('n', n['nsel']): 1}
        reach = {'EN': [GATED_EN_TRACK], n['ENB']: [TRACKS[r]['ENB']], n['SEL']: [SEL_TRACK[r]]}
        x0 = 100. if r == 'L' else WIDTH - 115. - 2 * PITCH
        rows.append(make_row(layout, f'{name}_{r}_NAND', cols, p_sd, n_sd, levels, reach,
                             width=WIDTH, x0=x0, min_region=region, min_gate_level=min_gate_level))
    return _merge_rows(layout, name + '_NAND', rows)


def make_gated_write_slot(layout: pya.Layout, name: str, writes: dict[str, Component],
                          buffers: dict[str, Component], replica: bool = False,
                          selects: tuple[str, str] = ('SEL0', 'SEL1'), ratio: int = 2,
                          first: bool = True) -> SlotView:
    """Write slot of select-gated drivers (WRITEDRIVER_SEL, V2.3.1).

    Rows, bottom to top: the select NAND row (ENB = NAND(SEL, EN); w_en on
    the slot-centre track, the slot's two selects on their own M4 bars), the
    data buffers with the DIN and local-enable inverters, then the BL/BLB
    tristates, whose NMOS stacks take EN_loc on the former EN track. The
    replica's select is tied to VDD and its data to VSS.

    N > 2 (``ratio``): the NAND row grows to hold all N select bars at
    SELECT_PITCH (select i at (i + 1) * SELECT_PITCH), and the word bit,
    which only the group's ``first`` slot takes from its register below,
    joins the group's other slots on M4 in the front row.
    """
    s = _Slot(layout, name)
    roles = ('U',) if replica else ('L', 'U')
    ref = writes['U']
    if {d.name for d in ref.devices} != {f'M{i}' for i in range(1, 17)}:
        raise ValueError('Gated write slot requires the WRITEDRIVER_SEL topology')
    if ratio not in (2, 4, 8) or (ratio == 2 and (selects != ('SEL0', 'SEL1') or not first)):
        raise ValueError(f'Write slot: {ratio}:1 with selects {selects}')
    devs = {r: {n: _named(d, r + '.', n) for n, d in _devices(writes.get(r, ref)).items()} for r in ('L', 'U')}
    nm = {r: _gated_nets(r, replica, selects) for r in ('L', 'U')}
    tri = []
    for index, r in enumerate(('L', 'U')):
        if r not in roles:
            continue
        n, t = nm[r], TRACKS[r]
        pairs = ((6, 7), (5, 8), (9, 12), (10, 11))
        cols = [tuple(Gate(devs[r][f'M{i}'], 0, devs[r][f'M{i}'].width_m * 1e9, n)
                      for i in pair) for pair in pairs]
        p_sd = [n['BL'], n['int1'], 'VDD', n['int3'], n['BLB']]
        n_sd = [n['BL'], n['int2'], 'VSS', n['int4'], n['BLB']]
        levels = {('g', n['EN_loc']): 0, ('g', n['DINB']): 1,
                  ('g', n['DIN']): 2, ('g', n['ENB']): 3}
        for kind, sd in (('p', p_sd), ('n', n_sd)):
            levels.update({(kind, net): 1 if net == n['BL'] else 2 if net == n['BLB'] else 0
                           for net in sd if net not in ('VDD', 'VSS')})
        reach = {n[key]: [t[key]] for key in ('BL', 'BLB', 'DIN', 'DINB', 'ENB')}
        reach[n['EN_loc']] = [t['EN']]
        tri.append(make_row(layout, f'{name}_{r}_TRI', cols, p_sd, n_sd, levels, reach,
                            width=WIDTH, x0=X0 + 1125. * index))
    tristates = _merge_rows(layout, name + '_TRI', tri)
    level = 1
    if ratio > 2:
        # Each extra gate level adds LEVEL; N select bars need (N + 1) pitches.
        probe = _gated_nand_row(new_layout(), name, devs, nm, roles).height
        level += max(0, ceil((SELECT_PITCH * (ratio + 1) - probe) / LEVEL))
    nand = _gated_nand_row(layout, name, devs, nm, roles, min_gate_level=level)
    front = _gated_front_row(layout, name, devs, buffers if not replica else {'U': buffers['U'], 'L': buffers['U']},
                             nm, replica)
    for i, row in enumerate([nand, front, tristates]):
        s.add(row, i % 2 == 1, None)
    pins = defaultdict(list)
    for r in roles:
        t, n = TRACKS[r], nm[r]
        for out in ('BL', 'BLB'):
            ys = s.stack(n[out], t[out])
            pins[r + '.' + out].append((t[out], min(ys), 'm5'))
        for key in ('DINB', 'ENB'):
            s.track(n[key], t[key])
        s.track(n['EN_loc'], t['EN'])
        if replica:
            _tie(s, 'VSS', t['DIN'])
            _tie(s, 'VDD', SEL_TRACK[r])
        else:
            s.track(n['DIN'], t['DIN'])
    # One M4 landing per shared control, 280 nm apart inside the NAND row
    # and 280 nm clear of the M4 supply bars the bank draws on its rails.
    en_y = min(y for y, x0, x1 in s.bars['EN'])
    # w_en lands in the front row (no M4 there): its channel crossing then
    # keeps the controller's drive access clear of the select crossings.
    land = nand.height + front.height / 2.
    land = round(land / 5.) * 5.
    s.track('EN', GATED_EN_TRACK, extra=(land,))
    s.b.via(3, GATED_EN_TRACK, land); s.b.sq('m4', GATED_EN_TRACK, land, 140)
    pins['EN'].append((GATED_EN_TRACK, land, 'm4'))
    if not replica:
        for k, r in enumerate(('L', 'U')):
            net = nm[r]['SEL']
            if ratio > 2:
                y = SELECT_PITCH * (int(net[3:]) + 1)
                if not SELECT_PITCH <= y <= nand.height - SELECT_PITCH:
                    raise ValueError(f'{net} landing is within {SELECT_PITCH} nm of a NAND-row supply bar')
            else:
                y = en_y + (280. if k else -280.)
                if not 280. <= y <= nand.height - 280.:
                    raise ValueError(f'{net} landing is within 280 nm of a NAND-row supply bar')
            s.track(net, SEL_TRACK[r], extra=(y,))
            s.b.via(3, SEL_TRACK[r], y); s.b.sq('m4', SEL_TRACK[r], y, 140)
            pins[net].append((SEL_TRACK[r], y, 'm4'))
        # One word bit feeds both columns' data buffers: join the two buffer
        # inputs on M2 at the select-gate level, clear between the islands.
        # Only the L input reaches below the slot to the word's register; the
        # U input stops at the jumper (the latch slot's tracks lie below).
        jy = s.bars[nm['L']['SEL']][0][0]
        for r in ('L', 'U'):
            s.track(r + 'B.X', BUFFER['X_' + r])
        if ratio > 2:
            # The word bit joins the group's slots on M4 a quarter into the
            # front row (clear of its rail bar and the w_en landing).
            din_y = round((nand.height + front.height / 4.) / 2.5) * 2.5
            s.track('LB.A', BUFFER['A_L'], extra=((-300.,) if first else (jy,)) + (din_y,))
            s.b.via(3, BUFFER['A_L'], din_y); s.b.sq('m4', BUFFER['A_L'], din_y, 140)
            pins['LB.A:join'].append((BUFFER['A_L'], din_y, 'm4'))
        else:
            s.track('LB.A', BUFFER['A_L'], extra=(-300.,))
        if first:
            pins['LB.A'].append((BUFFER['A_L'], -300., 'm3'))
        s.track('UB.A', BUFFER['A_U'], extra=(jy,))
        if any(abs(y - jy) < 140. and x1 > BUFFER['A_L'] - 140. and x0 < BUFFER['A_U'] + 140.
               for net, items in s.bars.items() for y, x0, x1 in items):
            raise ValueError('Data-input jumper crosses a NAND-row bar')
        s.rect('m2', BUFFER['A_L'] - 70., jy - 35., BUFFER['A_U'] + 70., jy + 35.)
        for x in (BUFFER['A_L'], BUFFER['A_U']):
            s.b.via(2, x, jy)
    supplies = s.supplies(0.)
    # The NAND row's bottom rail and the tristate row's bottom rail carry the
    # select and bitline pull-down currents.
    driver_rail = s.rows[2]['y_nm']
    if ('VSS', 0.) not in s.boundaries or ('VSS', driver_rail) not in s.boundaries:
        raise ValueError(f'Gated write slot lacks its VSS rails at 0 and {driver_rail} nm')
    feeds = [_rail_feed(s, 0., rise=False), _rail_feed(s, driver_rail)]
    s.audit()
    s.b.rect('bnd', 0, 0, WIDTH, s.y)
    return SlotView(s.b, WIDTH, s.y, s.terminals, s.fingers, dict(pins), supplies, s.m3, s.rows, vss_feeds=feeds)
