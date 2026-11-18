"""Exact 10T reference sizes and clocks backed by complete post-layout records.

These are nominal PVT reference budgets, not local-mismatch qualification.
Uncharacterized shapes and changed implementations fail rather than interpolate.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SIZING = Path(__file__).with_name('layout_10t_sizing_lookup.json')


def implementation_digest() -> str:
    """Bind a published reference to the compiler implementation it supports."""
    digest = hashlib.sha256()
    for path in sorted((ROOT / 'sram_compiler').rglob('*.py')):
        digest.update(str(path.relative_to(ROOT)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _read_json(path: Path, kind: str) -> tuple[dict, str]:
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        raise ValueError(f'Post-layout reference is not published: {path}') from exc
    value = json.loads(raw)
    if (not isinstance(value, dict) or value.get('schema') != 1 or value.get('kind') != kind
            or value.get('status') != 'complete_nominal_postlayout'):
        raise ValueError(f'Incomplete or unsupported post-layout reference: {path}')
    return value, hashlib.sha256(raw).hexdigest()


def _profile(config: Any, cell_type: str, mux: bool,
             sizing_options: dict | None = None) -> tuple[dict, dict, Path, str]:
    from .driver_sizing import _mapping

    options = dict(_mapping(config.global_config.sizing) if sizing_options is None else sizing_options)
    if options.get('mode') != 'postlayout' or options.keys() - {'mode', 'lookup'}:
        raise ValueError('Post-layout sizing accepts only mode and an optional lookup path; its recipe is frozen')
    if cell_type != 'SRAM_10T_CELL' or mux is not True:
        raise ValueError('The post-layout reference requires a 2:1-mux 10T array')
    selected = options.get('lookup')
    path = DEFAULT_SIZING if selected is None else Path(selected)
    if not path.is_absolute():
        path = ROOT / path
    table, digest = _read_json(path, '10t-postlayout-sizing')
    if table.get('implementation_sha256') != implementation_digest():
        raise ValueError('Post-layout reference belongs to a different compiler implementation')
    evidence_path = ROOT / table['evidence']['path']
    evidence, evidence_digest = _read_json(evidence_path, '10t-postlayout-evidence')
    if evidence_digest != table['evidence']['sha256']:
        raise ValueError('Post-layout evidence changed')
    key = f'{config.global_config.num_rows}x{config.global_config.num_cols}'
    record = table.get('records', {}).get(key)
    proof = evidence.get('records', {}).get(key)
    if (record is None or proof is None or proof.get('complete') is not True
            or proof.get('nominal_pvt_passed') is not True
            or proof.get('back_to_back_passed') is not True):
        raise ValueError(f'No complete post-layout reference for {key}; use fixed diagnostic timing')
    if record.get('driver_sizes') != proof.get('driver_sizes'):
        raise ValueError('Sizing vector differs from its post-layout evidence')
    if 'layout_area_reference_sha256' in proof:
        area_file = ROOT / 'sram_compiler/layout/freepdk45/assets/openram/area_reference.json'
        if (not area_file.is_file()
                or hashlib.sha256(area_file.read_bytes()).hexdigest() != proof['layout_area_reference_sha256']):
            raise ValueError('Post-layout reference belongs to different FreePDK45 layout area ceilings')
    return table, proof, path, digest


def load_driver(config: Any, cell_type: str, mux: bool, context: dict,
                sizing_options: dict | None = None) -> Any:
    """Restore the measured reference vector without re-fitting it to a cell candidate."""
    from .driver_sizing import (
        DriverLoads, DriverSizes, SELF_TIMED_CONTROL_ARCHITECTURE, OVERLAP_CONTROL_ARCHITECTURE,
        _digest, _peripheral_inputs, _pdk_inputs,
    )

    _, proof, _, digest = _profile(config, cell_type, mux, sizing_options)
    vector = deepcopy(proof['driver_sizes'])
    overlap = vector.get('recovery_overlap', False)
    if type(overlap) is not bool:
        raise ValueError('Post-layout recovery_overlap must be boolean')
    architecture = OVERLAP_CONTROL_ARCHITECTURE if overlap else SELF_TIMED_CONTROL_ARCHITECTURE
    if overlap and (proof.get('sustained_reads_passed') is not True
                    or proof.get('recovery_before_admission_passed') is not True):
        raise ValueError('Overlapped clocks require sustained reads and recovery before admission')
    expected = (config.global_config.num_rows, config.global_config.num_cols, cell_type, mux)
    if tuple(vector.get(key) for key in ('rows', 'cols', 'cell_type', 'mux')) != expected:
        raise ValueError('Post-layout sizing record has a different array architecture')
    if (vector.get('compact_control') is not True or vector.get('access_speedup') is not True
            or vector.get('replica_cell_type') != 'SRAM_6T_CELL'
            or vector.get('control_architecture') != architecture + ':compact'):
        raise ValueError('Post-layout sizing record has a different controller/reference topology')
    if (vector['peripheral_key'] != _digest(_peripheral_inputs(config))
            or vector['pdk_key'] != _digest(_pdk_inputs(config.global_config))):
        raise ValueError('Post-layout sizing requires its measured peripheral configuration and PDK')
    if vector['physical_key'] != _digest(context):
        raise ValueError('Post-layout sizing requires its measured full-mode source/RC interface')
    reference_key = vector['key']
    vector.update(source='postlayout', lookup_sha256=digest, qualified_context_key='',
                  key=_digest({'reference_driver_key': reference_key, 'sizing_lookup_sha256': digest}))
    vector['loads'] = DriverLoads(**vector['loads'])
    for key in ('replica_nmos_models', 'replica_nmos_widths'):
        vector[key] = tuple(vector[key])
    return DriverSizes(**vector)


def validate_driver(sizes: Any, config: Any, cell_type: str, mux: bool,
                    context: dict | None) -> None:
    from .table import physical_context
    from sram_compiler.interconnect import resolve_interconnect

    physical = (physical_context(interconnect=getattr(config.global_config, 'interconnect', None))
                if context is None else dict(context))
    physical['interconnect'] = resolve_interconnect(physical.get('interconnect')).to_dict()
    reference = load_driver(config, cell_type, mux, physical)
    if sizes.to_dict() != reference.to_dict():
        raise ValueError('Frozen post-layout driver vector changed')


def load_timing(config: Any, sizes: Any, options: dict) -> Any:
    from .timing import ArrayTiming, _completion_time, _options_key

    table, proof, path, digest = _profile(config, sizes.cell_type, sizes.mux)
    selected = options.get('lookup')
    timing_path = path.parent / table['timing_lookup'] if selected is None else Path(selected)
    if not timing_path.is_absolute():
        timing_path = ROOT / timing_path
    clocks, clock_digest = _read_json(timing_path, '10t-postlayout-timing')
    if (clocks.get('sizing_lookup_sha256') != digest
            or clocks.get('evidence') != table['evidence']):
        raise ValueError('Post-layout clocks belong to different sizing or evidence')
    key = f'{sizes.rows}x{sizes.cols}'
    entry = clocks.get('records', {}).get(key)
    if entry is None or entry.get('driver_key') != sizes.key:
        raise ValueError('Post-layout clocks require the exact frozen driver vector')
    measured = {key: value for key, value in entry.items() if key != 'driver_key'}
    if measured != proof.get('timing'):
        raise ValueError('Timing record differs from its completed post-layout confirmation')
    fields = ('access_ps', 'cycle_ps', 'period_ps', 'access_time_ps')
    if any(type(entry.get(field)) is not int or entry[field] <= 0 for field in fields):
        raise ValueError('Post-layout timing budgets must be positive integer picoseconds')
    if entry['access_ps'] > entry['cycle_ps'] or entry.get('margin') != .1:
        raise ValueError('Post-layout clocks require a cycle budget covering access and one 10% margin')
    if options.get('margin', .1) != .1:
        raise ValueError('A different post-layout margin requires fixed diagnostic timing')
    period = _completion_time(entry['cycle_ps'], .1)
    access = _completion_time(entry['access_ps'], .1)
    if (round(period * 1e12) != entry['period_ps']
            or round(access * 1e12) != entry['access_time_ps']):
        raise ValueError('Post-layout confirmation does not match the single-margin clock budget')
    return ArrayTiming(period, 0, 0, 0, margin=.1, source='post-layout-lookup',
                       cycle_budget=entry['cycle_ps'] * 1e-12, access_time=access,
                       driver_key=sizes.key, options_key=_options_key(options),
                       table_sha256=clock_digest, table_version=clocks['lookup_version'],
                       size_class=key, extrapolated=False, qualified=False,
                       budget='SRAM_10T_CELL/mux/postlayout')
