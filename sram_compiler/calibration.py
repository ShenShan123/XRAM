"""Device terms of a calibrated interconnect profile (V2.3.2, opt-in).

A profile's ``devices`` mapping adjusts the emitted deck, after the route
models, toward the extracted layout:

- ``junction_extension_um``: MOS drain/source junction geometry (AD/AS/PD/PS)
  with every diffusion strip this far past the gate; strips shared between
  fingers count as end strips.
- ``controller_net_c``: capacitance to ground on TIME_CONTROL's nets, fitted
  per terminal on extracted controllers. Each gate pin adds ``gate_f``; each
  diffusion pin adds ``signal_diffusion_f`` on a signal net (one that reaches
  a gate or another cell) and ``internal_diffusion_f`` on a stack node (local
  diffusion pins only); each signal net local to a definition adds
  ``signal_fixed_f`` once. Supplies are skipped; nets of TIME_CONTROL's ports
  take only their pin terms (top-level wiring is not modelled).
"""
from __future__ import annotations

from collections import defaultdict
import re
from typing import Mapping

JUNCTION_KEYS = ('junction_extension_um',)
CONTROLLER_KEYS = ('gate_f', 'signal_diffusion_f', 'internal_diffusion_f', 'signal_fixed_f')
SUPPLIES = {'0', 'VDD', 'VSS', 'GND'}
_NUMBER = re.compile(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$')


def validate(devices: Mapping) -> dict:
    """The profile's device terms, checked: positive finite numbers only."""
    values = dict(devices)
    unknown = values.keys() - {'junction_extension_um', 'controller_net_c'}
    if unknown:
        raise ValueError(f'Unknown calibrated device terms: {sorted(unknown)}')
    out: dict = {}
    if 'junction_extension_um' in values:
        out['junction_extension_um'] = _positive('junction_extension_um', values['junction_extension_um'])
    if 'controller_net_c' in values:
        terms = dict(values['controller_net_c'])
        if set(terms) != set(CONTROLLER_KEYS):
            raise ValueError(f'controller_net_c needs exactly {CONTROLLER_KEYS}')
        out['controller_net_c'] = {k: _positive(f'controller_net_c.{k}', terms[k]) for k in CONTROLLER_KEYS}
    if not out:
        raise ValueError('A devices mapping needs junction_extension_um or controller_net_c')
    return out


def _positive(name: str, value) -> float:
    number = float(value)
    if not number > 0 or number == float('inf'):
        raise ValueError(f'{name} must be a positive finite number')
    return number


def apply_device_terms(text: str, devices: Mapping) -> str:
    """The deck with the profile's device terms (see the module docstring)."""
    devices = validate(devices)
    lines = text.split('\n')
    if 'junction_extension_um' in devices:
        extension = devices['junction_extension_um'] * 1e-6
        lines = [_junction(line, extension) for line in lines]
    if 'controller_net_c' in devices:
        lines = _controller_caps(lines, devices['controller_net_c'])
    return '\n'.join(lines)


def _params(tokens: list[str]) -> dict[str, str]:
    return {k.lower(): v for k, v in (t.split('=', 1) for t in tokens if '=' in t)}


def _junction(line: str, extension: float) -> str:
    if not line[:1] in ('M', 'm'):
        return line
    tokens = line.split()
    params = _params(tokens[6:])
    if 'ad' in params or 'w' not in params or not _NUMBER.match(params['w']):
        return line
    nf = params.get('nf', '1')
    if not _NUMBER.match(nf):
        return line
    w, nf = float(params['w']), int(float(nf))
    wf = w / nf
    drains, sources = (nf + 1) // 2, nf // 2 + 1        # strips of nf fingers: S D S D ...
    ad, pd = drains * wf * extension, drains * 2 * (wf + extension)
    as_, ps = sources * wf * extension, sources * 2 * (wf + extension)
    return f'{line} ad={ad:.4g} as={as_:.4g} pd={pd:.4g} ps={ps:.4g}'


def _controller_caps(lines: list[str], terms: Mapping[str, float]) -> list[str]:
    instance = next((l.split() for l in lines if l.split()[:1] == ['XTIME_CONTROL']), None)
    if instance is None:
        raise ValueError('controller_net_c needs an XTIME_CONTROL instance')
    top = instance[-1].upper()
    # Definition blocks inside TIME_CONTROL's own (top-scope) definition.
    depth, start, end = 0, None, None
    for i, line in enumerate(lines):
        low = line.strip().lower()
        if low.startswith('.subckt'):
            if depth == 0 and line.split()[1].upper() == top:
                start = i
            depth += 1
        elif low.startswith('.ends'):
            depth -= 1
            if depth == 0 and start is not None and end is None and i > start:
                end = i
    if start is None or end is None:
        raise ValueError(f'No top-scope definition of {top}')
    inserts: dict[int, list[str]] = {}
    stack: list[dict] = []
    for i in range(start, end + 1):
        line = lines[i]
        low = line.strip().lower()
        if low.startswith('.subckt'):
            stack.append(dict(ports={n.upper() for n in line.split()[2:]}, gates=defaultdict(int),
                              diffusion=defaultdict(int), linked=set()))
        elif low.startswith('.ends'):
            scope = stack.pop()
            inserts[i] = _scope_caps(scope, terms)
        elif stack and line[:1] in ('M', 'm'):
            d, g, s = (n.upper() for n in line.split()[1:4])
            stack[-1]['gates'][g] += 1
            stack[-1]['diffusion'][d] += 1
            stack[-1]['diffusion'][s] += 1
        elif stack and line[:1] in ('X', 'x'):
            stack[-1]['linked'].update(n.upper() for n in line.split()[1:-1])
    out = []
    for i, line in enumerate(lines):
        out.extend(inserts.get(i, ()))
        out.append(line)
    return out


def _scope_caps(scope: dict, terms: Mapping[str, float]) -> list[str]:
    caps = []
    nodes = (set(scope['gates']) | set(scope['diffusion']) | scope['linked']) - SUPPLIES
    for k, node in enumerate(sorted(nodes)):
        signal = node in scope['ports'] or scope['gates'][node] > 0 or node in scope['linked']
        value = (terms['gate_f'] * scope['gates'][node]
                 + (terms['signal_diffusion_f'] if signal else terms['internal_diffusion_f']) * scope['diffusion'][node]
                 + (terms['signal_fixed_f'] if signal and node not in scope['ports'] else 0.))
        if value > 0:
            caps.append(f'Ccal_{k} {node} 0 {value:.6g}')
    return caps
