"""Liberty characterization model for FakeRAM-interface macros (V2.3.1).

Inputs (``liberty_characterization.json``, written by the local
characterization flow from extracted FineSim runs):

* per cell type, an anchor macro characterized at every PVT: zero-load
  clk->rd_out (worst bit, reference clock slew), the output stage's
  delay-per-load and transition fits, clk->clk_buf against clock slew,
  read occupancy and admission, per-access energies and deselected current;
* per PVT, setup/hold/clk->Q of the input flip-flop over clock and data
  slews (standalone transistor-level runs of the frozen TG DFF);
* the reference PVT (the timing table's SS 0.9 V 125 C screen corner).

A macro of another size scales access and cycle by its class budgets in
the reference PVT (the compiler's timing table, as for its clock) times
the anchor's PVT ratio; energies and leakage scale with the bit count.
This extrapolation is the documented "large array" approximation; the
characterization record lists which sizes were measured.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

MODEL = Path(__file__).with_name('liberty_characterization.json')
SLEWS = (0.02, 0.05, 0.1, 0.2, 0.4)       # ns (20-80 %)
LOADS = (0.001, 0.005, 0.02, 0.05, 0.1)    # pF


def load_model(path: Path | None = None) -> dict:
    return json.loads(Path(path or MODEL).read_text())


def _interp2(xs: list[float], ys: list[float], table: list[list[float]], x: float, y: float) -> float:
    """Bilinear interpolation, clamped extrapolation at the grid edge."""
    xs, ys, t = np.asarray(xs), np.asarray(ys), np.asarray(table, dtype=float)
    row = np.array([np.interp(y, ys, t[i]) for i in range(len(xs))])
    return float(np.interp(x, xs, row))


def pvt_view(model: dict, cell: str, pvt: str, rows: int, cols: int, reference: dict[str, float],
             pins: dict[str, float], area_um2: float, name: str, mux: int = 2) -> dict[str, Any]:
    """Liberty view dict (liberty.write_lib) for one macro at one PVT.

    reference: the macro class's access_ps / cycle_ps at the reference PVT
    (unmargined budgets), its tested clock_ns and the timing margin; pins:
    input capacitances (pF).
    """
    if mux != 2:
        raise ValueError(f'{cell} Liberty anchors are characterized at 2:1, not {mux}:1')
    anchors = model['cells'][cell]
    ref_pvt = model['reference_pvt']
    if pvt not in anchors['pvts']:
        raise ValueError(f'{cell} {pvt}: no passing characterization run')
    a, r = anchors['pvts'][pvt], anchors['pvts'][ref_pvt]
    width, depth = cols // mux, mux * rows
    addr_width = max(1, math.ceil(math.log2(depth)))
    margin = reference.get('margin', 0.1)
    # Access: the class's reference access scaled by this PVT's anchor ratio,
    # one margin, then the output stage and clock-slew terms.
    scale_access = reference['access_ps'] / anchors['anchor']['access_ps']
    cell_rise, cell_fall = [], []
    for slew in SLEWS:
        d_clk = np.polyval(a['clk_to_clkbuf_poly'], slew) - np.polyval(a['clk_to_clkbuf_poly'], a['reference_slew_ns'])
        cell_rise.append([(a['t0_rise_ns'] * scale_access + d_clk) * (1 + margin) + a['r_rise_ns_per_pf'] * c
                          for c in LOADS])
        cell_fall.append([(a['t0_fall_ns'] * scale_access + d_clk) * (1 + margin) + a['r_fall_ns_per_pf'] * c
                          for c in LOADS])
    rise_tr = [a['tr_rise'][0] + a['tr_rise'][1] * c for c in LOADS]
    fall_tr = [a['tr_fall'][0] + a['tr_fall'][1] * c for c in LOADS]
    # Minimum period: the class clock (tested at the reference PVT) scaled
    # by the larger of this PVT's anchor ratios for the stream bound (read
    # occupancy plus admission) and the idle bound (capture -> recovered).
    occ = lambda p: p['occupancy_ps'] + p['admit_ps']
    ratio = max(occ(a) / occ(r), a['recovered_ps'] / r['recovered_ps'])
    min_period = reference['clock_ns'] * ratio
    # Setup/hold at the pins: flip-flop constraint at the internal clock
    # edge, shifted by the clock insertion (clk -> clk_buf) at the pin slew.
    dff = model['dff'][pvt]
    internal = a['internal_clock_slew_ns']
    # Hold: the data registers at the ends of the tapped register clock line
    # see a later clock than clk_buf; the line delay grows with the columns
    # beyond the anchor's (measured on wide macros, scaled by this PVT's
    # clk_buf insertion).
    line = anchors.get('register_line', {})
    far = max(0., line.get('ns_per_column_ref', 0.) * (cols - anchors['anchor']['shape'][1])
              * np.polyval(a['clk_to_clkbuf_poly'], a['reference_slew_ns'])
              / max(1e-12, np.polyval(r['clk_to_clkbuf_poly'], r['reference_slew_ns'])))

    def constraint(kind: str, rise: bool, extra: float) -> list[list[float]]:
        key = 'setup_ns' if kind == 'setup' else 'hold_ns'
        grid = model['dff_slews_ns']
        table = [[dff[f'{sc}_{sd}_{int(rise)}'][key] for sd in grid] for sc in grid]
        # Additive guard (a multiplicative margin would relax a negative hold).
        q = [[dff[f'{sc}_{sd}_{int(rise)}']['clk_to_q_ns'] for sd in grid] for sc in grid]
        guard = margin * _interp2(grid, grid, q, internal, grid[1])
        out = []
        for slew in SLEWS:
            insertion = np.polyval(a['clk_to_clkbuf_poly'], slew)
            row = []
            for d_slew in SLEWS:
                base = _interp2(grid, grid, table, internal, d_slew)
                # The ce_in/we_in inverter delays the data: it adds to setup,
                # and its help to hold is not taken (an estimate, not measured).
                value = base - insertion + extra if kind == 'setup' else base + insertion + far
                row.append(value + guard)
            out.append(row)
        return out

    inputs = {}
    for pin, extra in (('addr_in', 0.), ('wd_in', 0.), ('ce_in', a['input_inverter_ns']), ('we_in', a['input_inverter_ns'])):
        inputs[pin] = dict(capacitance_pf=pins.get(pin, 0.002),
                           setup_rise=constraint('setup', True, extra), setup_fall=constraint('setup', False, extra),
                           hold_rise=constraint('hold', True, extra), hold_fall=constraint('hold', False, extra),
                           energy_pj=a['input_energy_pj'])
    bits = rows * cols
    ratio = bits / anchors['anchor']['bits']
    energy = lambda key: a[key] * (anchors['energy_fixed_fraction'] + (1 - anchors['energy_fixed_fraction']) * ratio)
    leakage = a['leakage_uw'] * (anchors['leakage_fixed_fraction'] + (1 - anchors['leakage_fixed_fraction']) * ratio)
    corner, vdd, temp = a['corner'], a['vdd'], a['temperature']
    return dict(
        name=name, depth=depth, width=width, addr_width=addr_width, area_um2=area_um2,
        comment=f'OpenYield {cell} {rows}x{cols} FakeRAM interface; {pvt}; '
                f"{'measured anchor' if (rows, cols) == tuple(anchors['anchor']['shape']) else 'scaled from the measured anchor'}",
        pvt=dict(name=pvt, process=1.0, voltage=vdd, temperature=temp),
        slews_ns=list(SLEWS), loads_pf=list(LOADS),
        clk=dict(capacitance_pf=pins.get('clk', 0.005), min_period_ns=min_period,
                 energy_read_pj=energy('energy_read_pj'), energy_write_pj=energy('energy_write_pj'),
                 energy_idle_pj=energy('energy_idle_pj')),
        rd_out=dict(cell_rise=cell_rise, cell_fall=cell_fall, rise_transition=rise_tr, fall_transition=fall_tr,
                    max_capacitance_pf=max(LOADS)),
        inputs=inputs, leakage_uw=leakage)


# ---------------------------------------------------------------------------
# Fitting the model from characterization runs (dev/v231s/char.py records).
# ---------------------------------------------------------------------------
REFERENCE_SLEW_NS = 0.05


def fit_pvt(char: dict, dff_table: dict, dff_slews: list[float]) -> dict:
    """One PVT of an anchor: least-squares output-stage and clock-slew fits."""
    cycles = char['cycles']
    slews = np.array([c['clk_slew_ns'] for c in cycles if c.get('clk_to_clkbuf_ns') is not None])
    insertion = np.array([c['clk_to_clkbuf_ns'] for c in cycles if c.get('clk_to_clkbuf_ns') is not None])
    poly = np.polyfit(slews, insertion, 2 if len(set(np.round(slews, 3))) > 2 else 1).tolist()
    shift = lambda s: np.polyval(poly, s) - np.polyval(poly, REFERENCE_SLEW_NS)
    fits = {}
    for rise in (True, False):
        points = [(b['load_pf'], b['delay_ns'] - shift(c['clk_slew_ns']), b['transition_ns'])
                  for c in cycles if c['op'] == 'read' for b in c.get('bits', {}).values() if b['rise'] == rise]
        if len(points) < 3:
            raise ValueError(f"{char['pvt']}: too few {'rising' if rise else 'falling'} rd_out samples")
        c_, d_, tr_ = (np.array(v, dtype=float) for v in zip(*points))
        slope = float(np.polyfit(c_, d_, 1)[0])
        t0 = float(np.max(d_ - slope * c_))
        good = np.isfinite(tr_)
        tr = np.polyfit(c_[good], tr_[good], 1)
        fits[rise] = (t0, slope, [float(tr[1]), float(tr[0])])
    energies = {op: [c['energy_pj'] for c in cycles if c['op'] == op] for op in ('read', 'write', 'idle')}
    idle = [c['deselected_current_ua'] for c in cycles if c['op'] == 'idle']
    q = dff_table[f'{dff_slews[1]}_{dff_slews[1]}_1']['clk_to_q_ns']
    return dict(corner=char['corner'], vdd=char['vdd'], temperature=char['temperature'],
                t0_rise_ns=fits[True][0], r_rise_ns_per_pf=fits[True][1], tr_rise=fits[True][2],
                t0_fall_ns=fits[False][0], r_fall_ns_per_pf=fits[False][1], tr_fall=fits[False][2],
                clk_to_clkbuf_poly=poly, reference_slew_ns=REFERENCE_SLEW_NS,
                internal_clock_slew_ns=float(np.median([c['clk_buf_slew_ns'] for c in cycles
                                                        if c.get('clk_buf_slew_ns')])),
                occupancy_ps=char['occupancy_ps'], admit_ps=char['admit_ps'], access_ps=char['access_ps'],
                recovered_ps=char['recovered_ps'],
                energy_read_pj=float(np.mean(energies['read'])), energy_write_pj=float(np.mean(energies['write'])),
                energy_idle_pj=float(np.mean(energies['idle'])), leakage_uw=float(np.mean(idle)) * char['vdd'],
                # The ce_in/we_in input inverter: bounded by the flip-flop's
                # clk->Q (two inverter stages) for setup.
                input_inverter_ns=q, input_energy_pj=0.0, period_ns=char['period_ns'])


def build_model(anchors: dict[str, dict], dff: dict, reference_pvt: str = 'ss_0p90v_125c') -> dict:
    """anchors: cell -> dict(shape=(rows, cols), chars={pvt: char.json}, second=optional same for a
    larger anchor used for the bit-count scaling of energy and leakage)."""
    model = dict(schema=1, version='V2.3.1', reference_pvt=reference_pvt, dff_slews_ns=dff['slews_ns'],
                 dff={p: r['table'] for p, r in dff['results'].items()}, cells={})
    for cell, a in anchors.items():
        pvts = {p: fit_pvt(c, model['dff'][p], dff['slews_ns']) for p, c in a['chars'].items()}
        if reference_pvt not in pvts:
            raise ValueError(f'{cell}: the reference PVT {reference_pvt} has no passing run')
        rows, cols = a['shape']
        entry = dict(anchor=dict(shape=[rows, cols], bits=rows * cols, access_ps=pvts[reference_pvt]['access_ps']),
                     pvts=pvts, energy_fixed_fraction=1.0, leakage_fixed_fraction=1.0,
                     scaling='single anchor: energy and leakage are not scaled with size')
        second = a.get('second')
        if second:
            r2, c2 = second['shape']
            fixed_e, fixed_l = [], []
            for p, char in second['chars'].items():
                if p not in pvts:
                    continue
                big = fit_pvt(char, model['dff'][p], dff['slews_ns'])
                n1, n2 = rows * cols, r2 * c2
                for key, sink in (('energy_read_pj', fixed_e), ('leakage_uw', fixed_l)):
                    slope = (big[key] - pvts[p][key]) / (n2 - n1)
                    sink.append(max(0., min(1., (pvts[p][key] - slope * n1) / pvts[p][key])))
            entry.update(energy_fixed_fraction=float(np.median(fixed_e)), leakage_fixed_fraction=float(np.median(fixed_l)),
                         scaling=f'linear in bits between {rows}x{cols} and {r2}x{c2} (median over PVTs)')
        model['cells'][cell] = entry
    return model
