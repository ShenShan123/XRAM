"""Loaded FreePDK45 peripheral diagnostics. Usage: python -m checks.peripherals LAYOUT VERIFY OUT."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import shutil

import numpy as np

from sram_compiler.layout.freepdk45.export import parse_file
from sram_compiler.layout.freepdk45.reduce_rc import sha256
from utils.finesim import run_finesim

ROOT = Path(__file__).resolve().parents[1]
CORNERS = {'TT': (1., 25), 'SS': (.9, 125), 'FF': (1.1, -40)}


def route_loads(dspf: Path, cols: int, mux: int) -> dict[str, float]:
    """Worst reported wire capacitance on each side. No distributed RC timing credit."""
    nets = {}
    with dspf.open() as f:
        for line in f:
            if line.startswith('*|NET '):
                _, name, cap = line.split()[:3]
                name = name.upper().removeprefix('XBANK/')
                if re.fullmatch(r'(?:BLB?|SA_INB?|SA_QB?)\d+|RBLB?', name):
                    if name in nets or not math.isfinite(float(cap)) or float(cap) <= 0:
                        raise ValueError(f'Ambiguous or invalid route load {name}')
                    nets[name] = float(cap)
    loads = {k: nets[k] for k in ('RBL', 'RBLB')}
    for key in ('BL', 'BLB', 'SA_IN', 'SA_INB', 'SA_Q', 'SA_QB'):
        n = cols if key.startswith('BL') else cols // mux
        loads[key] = max(nets[key+str(i)] for i in range(n))
    return loads


def stimulus(source: Path, primary: str, rows: int, mux: int, loads: dict[str, float],
             corner: str) -> str:
    tree = parse_file(source)
    bank = next(t[-1] for t in tree.children[primary].lines if t[0] == 'XBANK')
    cells = {t[0]: t[1:] for t in tree.children[bank].lines if t[0].startswith('X')}
    pre = cells['XPRECHARGE_0'][-1]
    driver = cells['XWRITEDRIVER_SEL_0'][-1]
    switch = cells[f'XCOLUMNMUX{mux}_0'][-1]
    sense = cells['XSENSEAMP_0'][-1]
    replica = cells[f'Xsram_{rows}x1_replica_column']
    wl = replica[4:-1]
    if len(wl) != rows or set(wl) != {'VSS', 'RWL'}:
        raise ValueError('Unsupported replica wordlines')
    v, temp = CORNERS[corner]
    lines = ['Peripheral screen', f'.include "{ROOT}/tran_models/models_{corner}.spice"',
             f'.include "{source.resolve()}"', f'.temp {temp}', f'Vdd vdd 0 {v}',
             f'Vpre pre 0 PWL(0 {v} .3n {v} .33n 0 1.4n 0 1.43n {v})',
             f'Vwl rwl 0 PWL(0 0 1.8n 0 1.83n {v})',
             f'Vwrite we 0 PWL(0 0 1.8n 0 1.83n {v})',
             f'Vlow low 0 PWL(0 {v} .4n {v} .5n {v*.5})',
             f'Viso iso 0 PWL(0 0 1.1n 0 1.13n {v})',
             f'Ven en 0 PWL(0 0 1.4n 0 1.43n {v})']
    nodes = []

    def load(node: str, key: str, initial: int = 1) -> None:
        lines.extend([f'C{node} {node} 0 {loads[key]}', f'.ic V({node})={v*initial}'])
        nodes.append(node)

    for i, (a, b) in enumerate(((0, 1), (1, 0), (0, 0))):
        lines.append(f'Xp{i} vdd pre p{i} pb{i} {pre}')
        load(f'p{i}', 'BL', a)
        load(f'pb{i}', 'BLB', b)
    lines.extend([f'Xrp vdd pre rbl rblb {pre}',
                  'Xrep vdd 0 rbl rblb ' + ' '.join('0' if x == 'VSS' else 'rwl' for x in wl)
                  + ' ' + replica[-1]])
    load('rbl', 'RBL')
    load('rblb', 'RBLB')
    for bit in (0, 1):
        # XRAM writes through per-column gated drivers, bypassing the read mux.
        for enabled in (0, 1):
            w = f'w{bit}_{enabled}'
            lines.append(f'X{w} vdd 0 we {("0","vdd")[enabled]} {("0","vdd")[bit]} {w} {w}b {driver}')
            load(w, 'BL')
            load(w+'b', 'BLB')
        for select in range(mux):
            k = f'{bit}_{select}'
            sel = ['vdd' if j == select else '0' for j in range(mux)]
            bl = ['vdd' if (j == select) == bool(bit) else 'low' for j in range(mux)]
            blb = ['low' if x == 'vdd' else 'vdd' for x in bl]
            lines.append(f'Xm{k} vdd 0 a{k} b{k} ' + ' '.join(sel + bl + blb) + ' ' + switch)
            lines.append(f'Xs{k} vdd 0 en iso a{k} b{k} q{k} qb{k} {sense}')
            for prefix, key in zip(('a', 'b', 'q', 'qb'), ('SA_IN', 'SA_INB', 'SA_Q', 'SA_QB')):
                load(prefix+k, key)
    # Hold the bitline initial conditions during the DC operating point.
    # Skipping it pulses the internal enable before WE ever rises.
    lines.extend(['.tran 2p 4n', '.meas tran end_v FIND V(rbl) AT=3.99n',
                  '.print tran ' + ' '.join(f'V({n})' for n in nodes), '.end'])
    return '\n'.join(lines) + '\n'


def score(path: Path, mux: int, vdd: float) -> dict:
    with path.open() as f:
        header = f.readline().upper().split()
        data = np.loadtxt(f).T
    if (data.ndim != 2 or len(data) != len(header) or header[0] != 'TIME'
            or not np.all(np.isfinite(data)) or len(set(header)) != len(header)):
        raise ValueError('Malformed waveform')
    t = data[0] * 1e9
    if t[0] > .01 or t[-1] < 3.999 or np.min(np.diff(t)) <= 0 or np.max(np.diff(t)) > .0021:
        raise ValueError('Incomplete time grid')
    signals = dict(zip(header, data))

    def at(node: str, ns: float) -> float:
        return float(np.interp(ns, t, signals[f'V({node.upper()})'])) / vdd

    checks = {}
    for i, initial in enumerate(((0, 1), (1, 0), (0, 0))):
        pair = (f'p{i}', f'pb{i}')
        checks[f'off_{i}'] = all(abs(at(n, .25)-v) < .1 for n, v in zip(pair, initial))
        for ns in (1.35, 3.95):
            a, b = (at(n, ns) for n in pair)
            checks[f'restore_{i}_{ns}'] = min(a, b) >= .96 and abs(a-b) <= .01
    checks['replica_idle'] = min(at('rbl', 1.75), at('rblb', 1.75)) >= .96
    checks['replica_active'] = at('rbl', 3.95) < .5 and at('rblb', 3.95) > .9
    margins = []
    inhibited = []
    for bit in (0, 1):
        for side, expected in [('', bit), ('b', 1-bit)]:
            checks[f'write_{bit}{side}'] = abs(at(f'w{bit}_1{side}', 3.95)-expected) < .1
            low = float(np.min(signals[f'V(W{bit}_0{side.upper()})'])) / vdd
            inhibited.append(low)
            checks[f'inhibit_{bit}{side}'] = low > .9
        for select in range(mux):
            k = f'{bit}_{select}'
            diff = (2*bit-1) * (at('a'+k, 1.08) - at('b'+k, 1.08))
            margins.append(diff*vdd)
            checks['mux_'+k] = diff >= .42
            checks['sense_'+k] = abs(at('q'+k, 3.95)-bit) < .1 and abs(at('qb'+k, 3.95)-(1-bit)) < .1
    failed = [k for k, ok in checks.items() if not ok]
    return dict(passed=not failed, checks=len(checks), failures=failed, min_mux_differential_v=min(margins),
                min_inhibited_vdd=min(inhibited), replica_low_v=at('rbl', 3.95)*vdd)


def run(layout: Path, verify: Path, out: Path, corners: list[str]) -> dict:
    if not corners or set(corners) - CORNERS.keys() or len(corners) != len(set(corners)):
        raise ValueError('Choose one or more distinct TT, SS or FF corners')
    meta = json.loads((layout/'layout.json').read_text())
    receipt = json.loads((verify/'receipt.json').read_text())
    source, dspf = layout/'source.sp', verify/'xrc/full_macro.dspf'
    if (receipt['status'], receipt['lvs'], receipt['drc_violations']) != ('extracted', 'CORRECT', 0):
        raise ValueError('Expected a verified extraction')
    for key, file in [('source_sha256', source), ('layout_sha256', layout/'full_macro.gds'),
                      ('dspf_sha256', dspf)]:
        if sha256(file) != receipt[key] or (file != dspf and meta[key] != receipt[key]):
            raise ValueError(f'Stale peripheral input {file.name}')
    mux = meta['column_mux']
    caps = route_loads(dspf, meta['cols'], mux)
    binary = shutil.which('finesim')
    if not binary:
        raise FileNotFoundError('FineSim required')
    results = {}
    out.mkdir(parents=True)
    for corner in corners:
        folder = out/corner
        folder.mkdir()
        deck = folder/'peripheral.sp'
        deck.write_text(stimulus(source, meta['primary'], meta['rows'], mux, caps, corner))
        run_finesim(deck, binary)
        results[corner] = dict(score(folder/'peripheral.sp.prn', mux, CORNERS[corner][0]),
                               deck_sha256=sha256(deck), model_sha256=sha256(ROOT/f'tran_models/models_{corner}.spice'))
    record = dict(scope='schematic peripherals with DSPF lumped wire loads', clock_qualified=False,
                  solver='FineSim spicexd', source_sha256=receipt['source_sha256'],
                  dspf_sha256=receipt['dspf_sha256'], checker_sha256=sha256(Path(__file__)),
                  solver_sha256=sha256(Path(binary)), receipt_sha256=sha256(verify/'receipt.json'),
                  capacitance_f=caps, corners=results, passed=all(v['passed'] for v in results.values()))
    (out/'result.json').write_text(json.dumps(record, indent=2, allow_nan=False)+'\n')
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('layout', 'verify', 'out'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--corners', nargs='+', choices=CORNERS, default=list(CORNERS))
    args = parser.parse_args()
    result = run(args.layout, args.verify, args.out, args.corners)
    print(result['corners'])
    raise SystemExit(int(not result['passed']))
