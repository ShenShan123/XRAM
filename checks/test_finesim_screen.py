from __future__ import annotations

import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, call

from checks.finesim_screen import initial_mode, run_case
from checks.verify_models import configurations

ROOT = Path(__file__).resolve().parents[1]


def stimulus(**changes: object) -> dict:
    case = dict(rows=256, cols=32, cell='SRAM_10T_CELL', mux_ratio=8,
                variation='nominal', corner='SS', vdd=.9, temperature=125)
    return {**case, **changes}


def passing() -> dict:
    return dict(passed=True, checks=100, strict=dict(passed=True),
                solver=dict(concluded=True, returncode=0),
                review=dict(campaign_passed=True, held=True, accesses=5, decoder_ps=500.,
                            guard_ps=120., pre_ps=150., below_floors=[]))


class FineSimScreenTests(unittest.TestCase):
    def test_qualification_always_uses_the_reference_across_the_grid(self) -> None:
        for cell, rows, cols, mux in configurations():
            case = stimulus(cell=f'SRAM_{cell}_CELL', rows=rows, cols=cols, mux_ratio=mux)
            attempt = Mock(return_value=passing())
            run_case(case, attempt)
            attempt.assert_called_once_with('spicexd')

    def test_only_large_nominal_ss_diagnostics_can_use_proxd(self) -> None:
        for changes in (dict(rows=64, cols=64), dict(corner='SF'), dict(corner='FF'),
                        dict(corner='FS'), dict(temperature=25), dict(vdd=1.), dict(variation='per-device')):
            self.assertEqual(initial_mode(stimulus(**changes), exploratory=True), 'spicexd')
        for rows, cols in [(128, 32), (32, 128), (256, 32), (512, 512)]:
            attempt = Mock(return_value=passing())
            result = run_case(stimulus(rows=rows, cols=cols), attempt, exploratory=True)
            self.assertTrue(result['passed'])
            attempt.assert_called_once_with('proxd')

    def test_bypass_exact_nonconvergent_benchmarks(self) -> None:
        report = json.loads((ROOT / 'docs/data/FINESIM_MODES_V2_3_2.json').read_text())
        for trial in report['records'].values():
            if trial['trials'].get('proxd', {}).get('status') == 'solver_error':
                case = stimulus(cell='SRAM_' + trial['cell'] + '_CELL', mux_ratio=trial['mux'],
                                rows=trial['rows'], cols=trial['cols'], corner=trial['corner'])
                self.assertEqual(initial_mode(case, exploratory=True), 'spicexd')
        # The 2:1 failures do not establish a failure of a different mux.
        self.assertEqual(initial_mode(stimulus(cell='SRAM_6T_CELL', rows=512, mux_ratio=4),
                                      exploratory=True), 'proxd')

    def test_a_suspect_fast_pass_cannot_override_reference_failure(self) -> None:
        good = passing()
        for change in (dict(solver=dict(concluded=False, returncode=255)), dict(passed=False),
                       dict(checks=0), dict(strict=dict(passed=False)), dict(review={}),
                       *(dict(review={**good['review'], **update}) for update in
                         [dict(held=False), dict(decoder_ps=0.), dict(pre_ps=-.1), dict(guard_ps=float('nan')),
                          dict(below_floors=['min_read_completion_margin_ps'])])):
            with self.subTest(change=change):
                fast = {**good, **change}
                attempt = Mock(side_effect=[fast, dict(passed=False)])
                result = run_case(stimulus(), attempt, exploratory=True)
                self.assertEqual(attempt.call_args_list, [call('proxd'), call('spicexd')])
                self.assertFalse(result['passed'])
                self.assertEqual(result['proxd_attempt'], fast)
                self.assertTrue(result['retry_reason'])

    def test_retry_solver_error_once_and_surface_reference_errors(self) -> None:
        attempt = Mock(side_effect=[subprocess.TimeoutExpired('finesim', 10), passing()])
        result = run_case(stimulus(), attempt, exploratory=True)
        self.assertTrue(result['passed'])
        self.assertIn('TimeoutExpired', result['proxd_attempt']['error'])
        attempt = Mock(side_effect=[ValueError('missing trace'), RuntimeError('reference failed')])
        with self.assertRaisesRegex(RuntimeError, 'reference failed'):
            run_case(stimulus(), attempt, exploratory=True)
        self.assertEqual(attempt.call_count, 2)
