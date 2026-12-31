"""Select a solver for extracted diagnostics. Qualification always uses spicexd."""
from __future__ import annotations

import math
import subprocess
from typing import Callable


def initial_mode(case: dict, *, exploratory: bool = False) -> str:
    if (not exploratory or case.get('variation') != 'nominal'
            or (case.get('corner'), case.get('vdd'), case.get('temperature')) != ('SS', .9, 125)):
        return 'spicexd'
    rows, cols = case['rows'], case['cols']
    if max(rows, cols) < 128:
        return 'spicexd'
    # Both 6T mux-2 geometries diverged even after cache and convergence retries.
    if (case.get('cell', 'SRAM_6T_CELL') == 'SRAM_6T_CELL' and case['mux_ratio'] == 2
            and (rows, cols) in ((32, 256), (512, 32))):
        return 'spicexd'
    return 'proxd'


def retry_reason(result: dict) -> str | None:
    solver = result.get('solver', {})
    if not solver.get('concluded') or solver.get('returncode') != 0:
        return 'solver'
    if not result.get('passed') or not result.get('checks') or not result.get('strict', {}).get('passed'):
        return 'waveform'
    review = result.get('review', {})
    if not (review.get('campaign_passed') and review.get('held') and review.get('accesses')):
        return 'incomplete review'
    if review.get('below_floors') != []:
        return 'margin'
    for key in ('decoder_ps', 'guard_ps', 'pre_ps'):
        value = review.get(key, math.nan)
        if not math.isfinite(value) or value <= 0:
            return key
    return None


def run_case(case: dict, attempt: Callable[[str], dict], *, exploratory: bool = False) -> dict:
    """Run the same prepared case once more in reference mode if the screen is suspect."""
    if initial_mode(case, exploratory=exploratory) == 'spicexd':
        return attempt('spicexd')
    try:
        screen = attempt('proxd')
        reason = retry_reason(screen)
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError, KeyError, TypeError,
            ArithmeticError) as exc:
        screen = dict(passed=False, error=f'{type(exc).__name__}: {exc}')
        reason = 'incomplete attempt'
    if reason is None:
        return screen
    reference = attempt('spicexd')
    return dict(reference, retry_reason=reason, proxd_attempt=screen)
