from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from checks.qualification import bounds, check_cases, check_includes, check_windows, driver_signature
from checks.reference import CLOCKS


class QualificationTests(unittest.TestCase):
    def test_an_unrelated_lookup_edit_cannot_hide_a_guard_change(self) -> None:
        original = dict(key='a', lookup_sha256='old', precharge_off_guard_stages=4)
        rebased = dict(original, key='b', lookup_sha256='new')
        self.assertEqual(driver_signature(original), driver_signature(rebased))
        self.assertNotEqual(driver_signature(original),
                            driver_signature(dict(rebased, precharge_off_guard_stages=12)))

    def test_copied_deck_cannot_run_an_earlier_extraction(self) -> None:
        with TemporaryDirectory() as tmp:
            deck = Path(tmp) / 'deck.sp'
            deck.write_text('.INCLUDE initial_state.sp\n.include macro.sp\n')
            check_includes(deck)
            deck.write_text(f'.INCLUDE initial_state.sp\n.include {tmp}/old/macro.sp\n')
            with self.assertRaisesRegex(ValueError, 'stale'):
                check_includes(deck)

    def test_one_clock_must_cover_every_corner_and_select(self) -> None:
        entry = next(e for e in json.loads(CLOCKS.read_text())['entries'] if e['mux_ratio'] == 8)
        check_cases(entry)
        for defect in ('missing', 'duplicate', 'replay', 'pvt', 'mixed'):
            damaged = deepcopy(entry)
            cases = damaged['cases']
            walk = next(c for c in cases if c['case'] == 'FFc_walk1')
            if defect == 'missing':
                # Even self-consistent counters cannot replace a lost mux test.
                cases.remove(walk)
                damaged['passed'] -= 1
                damaged['strict_passed'] -= int(walk['strict_passed'])
            elif defect == 'duplicate':
                walk['case'] = 'FFc_walk0'
            elif defect == 'replay':
                old = next(c for c in cases if c['case'] == 'FFc_walk0')
                walk['translated_deck_sha256'] = old['translated_deck_sha256']
            elif defect == 'pvt':
                walk['celsius'] = 125
            else:
                walk['period_ns'] += .05
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                check_cases(damaged)

    def test_all_passes_at_an_unmargined_period_do_not_qualify(self) -> None:
        entry = json.loads(CLOCKS.read_text())['entries'][0]
        entry.update(confirmed_period_ns=6., confirmed_deadline_ns=4.)
        for case in entry['cases']:
            case.update(period_ns=6., deadline_ns=4., decoder_windows=4, decoder_setup_ps=110.,
                        strict_failures=int(not case['strict_passed']),
                        pre_after_admission_ps=90., done_ps=4400., recovered_ps=5400.,
                        occupancy_ps=4800., admit_ps=600., access_ps=3600.)
        entry['measured_bounds_ns'] = bounds(entry['cases'])
        check_cases(entry)
        entry['cases'][0].update(recovered_ps=5500., occupancy_ps=4900.)
        entry['measured_bounds_ns'] = bounds(entry['cases'])
        with self.assertRaisesRegex(ValueError, 'margin'):
            check_cases(entry)
        del entry['measured_bounds_ns']
        with self.assertRaisesRegex(ValueError, 'margin'):
            check_cases(entry)

    def test_stream_can_follow_another_cases_slowest_admission(self) -> None:
        slow = dict(done_ps=4000, recovered_ps=6000, occupancy_ps=5800, admit_ps=200, access_ps=3210)
        late = dict(slow, recovered_ps=5500, occupancy_ps=4500, admit_ps=1000)
        self.assertEqual(bounds([slow, late]), (7.5, 3.55))
        for invalid in (0, float('inf'), float('nan')):
            with self.assertRaises(ValueError):
                bounds([slow, dict(late, recovered_ps=invalid)])

    def test_recovery_and_setup_are_required_in_each_window(self) -> None:
        case = dict(cycles=3, pattern=[dict(op=op, row=31) for op in ('write', 'idle', 'read')], period=7e-9)
        access = dict(done_ps=4000, recovered_ps=6000, occupancy_ps=5700, admit_ps=300)
        cycles = [dict(access, cycle=0, kind='write', write_data_ps=0.),
                  dict(cycle=1, kind='idle', admit_ps=None),
                  dict(access, cycle=2, kind='read', access_ps=3600)]
        decoder = [dict(selected_row=31, held=True, margin_1_0_ps=120.) for _ in range(3)]
        leads = [23., 25., 27.]
        self.assertEqual(check_windows(case, cycles, decoder, leads)['admit_ps'], 300.)
        with self.assertRaisesRegex(ValueError, 'Idle'):
            check_windows(case, [cycles[0], dict(cycles[1], admit_ps=7300.), cycles[2]], decoder, leads)
        with self.assertRaisesRegex(ValueError, 'Decoder'):
            check_windows(case, cycles, decoder[:-1], leads[:-1])
        for defect in (dict(margin_1_0_ps=0.), dict(held=False), dict(selected_row=30)):
            with self.assertRaisesRegex(ValueError, 'Decoder'):
                check_windows(case, cycles, [decoder[0], dict(decoder[1], **defect), decoder[2]], leads)
        with self.assertRaisesRegex(ValueError, 'final stimulus'):
            check_windows(case, cycles, decoder[:2] + [dict(decoder[2], selected_row=30)], leads)
        with self.assertRaisesRegex(ValueError, 'Decoder'):
            check_windows(case, cycles, decoder, [23., -1., 27.])
        with self.assertRaisesRegex(ValueError, 'incomplete'):
            check_windows(case, cycles[:2] + [dict(cycles[2], recovered_ps=3200.)], decoder, leads)
