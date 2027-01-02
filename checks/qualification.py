"""Recheck full-cell clock evidence before adding a macro to the release."""
from __future__ import annotations

import hashlib
import json
from math import isclose, isfinite
from pathlib import Path

from sram_compiler.layout.freepdk45.reduce_rc import sha256
from sram_compiler.sizing.timing import _completion_time

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / 'tests/spice/v232_large_10t_cases.json'
PLAN = json.loads(PROTOCOL.read_text())
TIMES = ('done_ps', 'recovered_ps', 'occupancy_ps', 'admit_ps', 'access_ps')


def driver_signature(sizes: dict) -> str:
    """Bind the resolved circuit even when the lookup adds other size classes."""
    settings = {k: v for k, v in sizes.items() if k not in ('key', 'lookup_sha256')}
    return hashlib.sha256(json.dumps(settings, sort_keys=True, allow_nan=False).encode()).hexdigest()


def case_names(mux: int) -> list[str]:
    return PLAN['cases'] + PLAN['select_walks'][str(mux)]


def bounds(records: list[dict]) -> tuple[float, float]:
    """Allow the longest occupancy to follow the slowest admission, even across cases."""
    if not records or any(type(r.get(k)) not in (int, float) or not isfinite(r[k]) or r[k] <= 0
                          for r in records for k in TIMES):
        raise ValueError('Missing or invalid completion measurement')
    worst = {k: max(r[k] for r in records) for k in TIMES}
    cycle = max(worst['done_ps'], worst['recovered_ps'], worst['occupancy_ps'] + worst['admit_ps'])
    if worst['access_ps'] > cycle:
        raise ValueError('Read access exceeds cycle')
    return tuple(round(_completion_time(ps, .1) * 1e9, 3) for ps in (cycle, worst['access_ps']))


def check_windows(case: dict, cycles: list[dict], decoder: list[dict], leads: list[float]) -> dict:
    """Idle and stopped clocks do not consume the next access's timing measurements."""
    count = case['cycles']
    ops = ([p['op'] for p in case['pattern'][:count]] if 'pattern' in case else
           ['write' if i % 2 == 0 else 'read' for i in range(count)])
    if (len(ops) != count or [c['cycle'] for c in cycles] != list(range(count))
            or [c['kind'] for c in cycles] != ops):
        raise ValueError('Incomplete capture sequence')
    active = []
    for cycle in cycles:
        if cycle['kind'] == 'idle':
            if any(cycle.get(k) is not None for k in TIMES):
                raise ValueError('Idle cycle borrowed a later admission')
            continue
        data = 'access_ps' if cycle['kind'] == 'read' else 'write_data_ps'
        # A write of the retained polarity can already be settled at capture.
        if not (0 < cycle['admit_ps'] < cycle['done_ps'] < cycle['recovered_ps']
                and 0 <= cycle[data] <= cycle['done_ps'] < case['period'] * 1e12
                and isclose(cycle['occupancy_ps'], cycle['recovered_ps'] - cycle['admit_ps'], abs_tol=.01)):
            raise ValueError('Unordered or incomplete access')
        active.append(cycle)
    # The overlapped trace includes a final partial access unless the clock is stopped.
    windows = len(active) + int('stop_clock_after' not in case)
    if (not active or len(decoder) != windows or len(leads) != windows
            or any(not d['held'] or not isfinite(d['margin_1_0_ps']) or d['margin_1_0_ps'] <= 0
                   for d in decoder) or any(not isfinite(v) or v < 0 for v in leads)):
        raise ValueError('Decoder setup, hold or precharge failed')
    for cycle, decoded in zip(active, decoder):
        row = (case['pattern'][cycle['cycle']]['row'] if 'pattern' in case
               else case.get('row', case['rows'] - 1))
        if decoded['selected_row'] != row:
            raise ValueError('Decoder settled on the wrong row')
    if windows > len(active) and decoder[-1]['selected_row'] != decoder[-2]['selected_row']:
        raise ValueError('Decoder changed rows after the final stimulus')
    return {key: max(c[key] for c in active if key in c) for key in TIMES}


def check_cases(entry: dict) -> None:
    records = entry['cases']
    period, deadline = entry['confirmed_period_ns'], entry['confirmed_deadline_ns']
    names = case_names(entry['mux_ratio'])
    if (sorted(c['case'] for c in records) != sorted(names) or entry['passed'] != len(names)
            or len({c['translated_deck_sha256'] for c in records}) != len(names)
            or sum(c['strict_passed'] for c in records) != entry['strict_passed']
            or not 0 < deadline <= period or not isfinite(period)
            or any(not c['passed'] or c['checks'] <= 0 or c['period_ns'] != period
                   or c['failures'] or [c['corner'], c['vdd'], c['celsius']] != PLAN['corners'][c['case'].split('_')[0]]
                   for c in records)):
        raise ValueError('Incomplete or mixed-clock evidence')
    if 'measured_bounds_ns' in entry or any('deadline_ns' in c for c in records):
        limits = bounds(records)
        if (tuple(entry.get('measured_bounds_ns', ())) != limits or period < limits[0] or deadline < limits[1]
                or any(c['deadline_ns'] != deadline or c['decoder_windows'] <= 0
                       or c['strict_passed'] != (c['strict_failures'] == 0)
                       or not 0 < c['decoder_setup_ps'] < period * 1000
                       or not 0 <= c['pre_after_admission_ps'] < period * 1000 for c in records)):
            raise ValueError('Clock lacks measured setup or recovery margin')


def check_includes(deck: Path) -> None:
    """Copying a deck does not rebind its absolute extraction and startup includes."""
    local = {'macro.sp', 'initial_state.sp'}
    paths = []
    for line in deck.read_text().splitlines():
        words = line.split(maxsplit=1)
        if words and words[0].lower() == '.include':
            path = Path(words[1].strip('" '))
            if path.name in local:
                paths.append((deck.parent / path).resolve())
    if sorted(paths) != sorted((deck.parent / name).resolve() for name in local):
        raise ValueError(f'{deck}: stale or missing macro or initial state include')


def verified_run(directory: Path, receipt: dict, policy: dict, drivers_sha256: str) -> tuple[dict, dict]:
    """Check a full-cell transient before using its clock or loaded outputs."""
    def read(name: str) -> dict:
        return json.loads((directory / (name + '.json')).read_text())

    summary, result, meta = read('execution_summary'), read('result'), read('metadata')
    case = read('case')
    if (case['name'] != directory.name
            or meta['case'] != {k: v for k, v in case.items() if k != 'first_read'}
            or meta != result['metadata'] or 'scoring_deadline_override' in result
            or meta['sample_interval'] != 5e-12 or meta['period'] != case['period']
            or meta['timing']['access_time'] != case['access_time']):
        raise ValueError(f'{directory}: wrong stimulus, probes or clock')
    for deck in (directory / 'deck.sp', directory / 'hspice/deck.sp'):
        check_includes(deck)
    solver, post = meta['solver'], meta['post_layout']
    if (not solver['concluded'] or solver['returncode'] != 0
            or any(solver[k] != v for k, v in policy['solver'].items())
            or solver['hspice_deck_sha256'] != sha256(directory / 'hspice/deck.sp')
            or meta['model_sha256'] != sha256(ROOT / f"tran_models/models_{meta['corner']}.spice")
            or result['scorer_sha256'] != policy['scorer_sha256']):
        raise ValueError(f'{directory}: solver, model or scoring mismatch')
    if (any(meta[k] != case[k] for k in ('rows', 'cols', 'vdd', 'corner', 'temperature'))
            or driver_signature(meta['driver_sizes']) != drivers_sha256
            or meta['driver_sizes']['cell_type'] != case.get('cell', 'SRAM_6T_CELL')
            or meta['driver_sizes']['mux_ratio'] != case['mux_ratio']
            or post['deck_sha256'] != sha256(directory / 'deck.sp')
            or any(post[k] != receipt[k] for k in ('layout_sha256', 'source_sha256', 'dspf_sha256'))
            or any(post[k] != v for k, v in policy['rc'].items())
            or post['ideal_supply'] or not post['startup_state_holds_ic'] or meta['campaign']['frozen_cells']
            or meta['variation']['calibrated_rc']['applied'] or case['w_rc'] or case['variation'] != 'nominal'
            or post['identity']['source_devices'] != post['identity']['extracted_base_mos']):
        raise ValueError(f'{directory}: wrong extraction, supply or device population')
    if (not result['passed'] or not summary['passed'] or summary['failures'] or result['failures']
            or summary['checks'] != result['checks'] or any(k.endswith('_error') for k in summary)):
        raise ValueError(f'{directory}: incomplete or failing waveform checks')
    return summary, result


def read_case(directory: Path, stimulus: dict, receipt: dict, policy: dict,
              drivers_sha256: str) -> dict:
    """Derive one receipt from the scorer and independent per-access measurements."""
    def read(name: str) -> dict:
        return json.loads((directory / (name + '.json')).read_text())

    summary, result = verified_run(directory, receipt, policy, drivers_sha256)
    meta = result['metadata']
    solver = meta['solver']
    case = read('case')
    if case != stimulus or not case['first_read'] or not read('first_read')['decoder_setup_passed']:
        raise ValueError(f'{directory}: wrong clock stimulus or failed first read')
    decoder = read('decoder_reserve')['accesses']
    guards = read('guard_edges')['accesses']
    leads = read('admit_pre')['leads_ps']
    completion = read('completion')
    times = check_windows(case, completion['cycles'], decoder, leads)
    if (len(guards) != len(decoder)
            or any(d['selected_row'] != g['selected'] or d['cycle_phase_ns'] != g['phase_ns']
                   for d, g in zip(decoder, guards))
            or any(summary[key] != value or completion[key] != value for key, value in times.items())):
        raise ValueError(f'{directory}: inconsistent measurement windows')
    return dict(case=directory.name, period_ns=round(meta['period'] * 1e9, 6),
                deadline_ns=round(case['access_time'] * 1e9, 6), corner=meta['corner'], vdd=meta['vdd'],
                celsius=meta['temperature'], passed=result['passed'], strict_passed=result['strict']['passed'],
                strict_failures=result['strict']['failure_count'], checks=result['checks'], failures=result['failures'],
                model_sha256=meta['model_sha256'], translated_deck_sha256=solver['hspice_deck_sha256'],
                scorer_sha256=result['scorer_sha256'], translated_by=solver['translator_sha256'],
                decoder_windows=len(decoder), decoder_setup_ps=min(d['margin_1_0_ps'] for d in decoder),
                pre_after_admission_ps=min(leads), guard_lead_ps=min(g['guard_lead'] for g in guards),
                **times)
