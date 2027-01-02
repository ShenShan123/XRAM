"""Keep control probes and strict failures from a scored FineSim case before scratch cleanup."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time

import numpy as np

from sram_compiler.layout.freepdk45.reduce_rc import sha256


def capture(case: Path, output: Path) -> Path | None:
    result = json.loads((case/'result.json').read_text())
    if result['strict']['passed']:
        return None
    meta = result['metadata']
    solver = meta['solver']
    dest = output / case.name / solver['options'][1] / solver['hspice_deck_sha256']
    if (dest/'report.json').exists():
        return dest
    nodes = meta['nodes']
    col = str(meta['cols']-1)
    sense = sorted(set(map(tuple, nodes['sense'].values())))
    required = {'CLK', 'CE_IN', 'WE_IN', 'RBL', 'RBL_DELAY', 'S_EN', 'SA_ISO', 'W_EN', 'PRE',
                'XTIME_CONTROL:ACCESS_ADMIT', 'XTIME_CONTROL:RECOVERED'}
    for role in ('sen', 'iso', 'wen', 'pre', 'sense', 'select'):
        for value in nodes[role].values():
            required.update(n.upper() for n in (value if isinstance(value, list) else [value]))
    with (case/'deck.sp.prn').open() as trace:
        header = trace.readline().upper().split()
        probes = {'V('+n+')' for n in required}
        probes.update(n for n in header if n.startswith('V(XTIME_CONTROL:'))
        names = ['TIME', *sorted(probes)]
        indexes = [header.index(n) for n in names]
        data = np.loadtxt(trace, comments='End', usecols=indexes, ndmin=2).T
    t = data[0]
    if (not np.isfinite(data).all() or not len(t) or abs(t[-1]-meta['analysis_stop']) > 1e-14
            or np.max(np.abs(t-np.arange(len(t))*meta['sample_interval'])) > .01*meta['sample_interval']):
        raise ValueError(f'Incomplete waveform in {case}')
    vdd = meta['vdd']
    signals = dict(zip(names, data))

    def v(node: str) -> np.ndarray:
        return signals[f'V({node.upper()})'] / vdd

    admit = v('XTIME_CONTROL:ACCESS_ADMIT')
    i = np.flatnonzero((admit[:-1] < .5) & (admit[1:] >= .5))[1:]
    times = t[i] + (.5-admit[i])*(t[i+1]-t[i])/(admit[i+1]-admit[i])
    sen, iso, pre = (v(nodes[k][col]) for k in ('sen', 'iso', 'pre'))
    active = (t > 1e-9) & (sen > .1)
    overlap = active & (iso < .9)
    metrics = dict(subsequent_admissions=len(i), far_overlap_samples=int(overlap.sum()),
                   far_pre_overlap_samples=int((active & (pre < .9)).sum()),
                   peak_sen_during_overlap_vdd=float(sen[overlap].max(initial=0.)))
    if len(i):
        pairs = np.array([[np.interp(times, t, v(n)) for n in pair] for pair in sense])
        metrics.update(min_input_vdd=float(pairs.min()),
                       max_residual_mv=float(np.abs(pairs[:, 0]-pairs[:, 1]).max()*vdd*1000))
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)
        np.savez_compressed(stage/'controls.npz', time_s=t, probes=names[1:], volts=data[1:])
        report = dict(standard_passed=result['passed'], strict=result['strict'], metrics=metrics,
                      dspf_sha256=meta['post_layout']['dspf_sha256'], vdd=vdd, solver=solver,
                      case=meta['case']['name'], far_column=int(col), scorer_sha256=result['scorer_sha256'],
                      controls_sha256=sha256(stage/'controls.npz'))
        (stage/'report.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n')
        stage.rename(dest)
    return dest


def watch(campaign: Path, output: Path) -> None:
    """Observe the existing grid without changing its frozen solver or scorer."""
    import fcntl
    seen = set()
    with (campaign/'screen.lock').open() as lock:
        while True:
            for path in (campaign/'work').glob('*/tmp*/*/result.json'):
                try:
                    marker = (path, path.stat().st_mtime_ns)
                    if marker in seen:
                        continue
                    tag = '_'.join(path.parents[2].name.split('_')[:3])
                    dest = capture(path.parent, output/tag)
                    seen.add(marker)
                    if dest:
                        print('Captured', dest, flush=True)
                except (FileNotFoundError, json.JSONDecodeError) as exc:
                    print('Scratch changed during capture', path, exc, flush=True)
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                time.sleep(2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('cases', type=Path, nargs='*')
    parser.add_argument('--watch', type=Path, help='live diagnostic campaign root')
    args = parser.parse_args()
    if bool(args.cases) == bool(args.watch):
        parser.error('Provide case directories or --watch CAMPAIGN')
    if args.watch:
        watch(args.watch, args.output)
    for directory in args.cases:
        print(directory, capture(directory, args.output) or 'strict pass', flush=True)
