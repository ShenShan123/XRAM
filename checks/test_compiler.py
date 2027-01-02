from __future__ import annotations

import csv
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from checks.qualification import PROTOCOL, check_cases, driver_signature
from checks.verify_models import configurations
from sram_compiler.config_yaml.loader import load_config
from sram_compiler.experiments.simulation import generate_deck, parse_args
from sram_compiler.interconnect import column_split
from sram_compiler.layout.freepdk45.views import class_reference
from sram_compiler.sizing import load_timing_lookup, resolve_driver_sizes, resolve_timing
from sram_compiler.sizing.table import physical_context
from sram_compiler.sizing.timing import fakeram_block, require_envelope
from sram_compiler.testbenches.parameter_factor import Sram6TCellFactory
from sram_compiler.testbenches.sram_6t_core_MC_testbench import Sram6TCoreMcTestbench, full_device_coverage

ROOT = Path(__file__).resolve().parents[1]


class ClockTests(unittest.TestCase):
    def test_finesim_trials_distinguish_nonconvergence_from_electrical_failure(self) -> None:
        report = json.loads((ROOT / 'docs/data/FINESIM_MODES_V2_3_2.json').read_text())
        grid = configurations()
        self.assertEqual(report['matrix']['digital_models'], len(grid))
        self.assertEqual(report['matrix']['word_addresses'], sum(r * m for _, r, _, m in grid))
        for case in report['records'].values():
            self.assertIn((case['cell'], case['rows'], case['cols'], case['mux']), grid)
            for mode, trial in case['trials'].items():
                with self.subTest(mode=mode, reference=case['reference']):
                    if trial['status'] == 'solver_error':
                        self.assertNotIn('solver_speedup', trial)
                        self.assertNotIn('waveform_passed', trial)
                        self.assertTrue(trial['evidence'])
                        continue
                    self.assertEqual(trial['status'], 'scored')
                    self.assertAlmostEqual(trial['solver_speedup'],
                                           case['reference_s'] / trial['elapsed_s'], places=6)
                    if trial['waveform_passed']:
                        self.assertTrue(trial['startup'])
                        self.assertEqual(trial['failure_count'], 0)
        # Matching a known failing layout tests sensitivity, not just successful solver exit.
        negative = report['records']['6T_128x32_negative']
        self.assertFalse(negative['reference_passed'])
        for mode in ('prohd', 'promd', 'proxd'):
            trial = negative['trials'][mode]
            self.assertTrue(trial['same_failures'])
            self.assertIn('cycle1_write_recovery_state_low_PRE', trial['first_failures'])

    def test_grid_membership_cannot_qualify_an_unmeasured_clock(self) -> None:
        sizes = {1 << n for n in range(5, 10)}
        self.assertCountEqual(configurations(), [
            (cell, r, c, m) for cell in ('6T', '10T') for m in (2, 4, 8)
            for r in sizes for c in sizes])
        receipts = json.loads((ROOT / 'docs/data/FAKERAM_CLOCKS_V2_3_2.json').read_text())
        measured = {(e['cell'], e['shape'], e['mux_ratio']) for e in receipts['entries']}
        config = load_config(32, 32, 'TT')
        settings = config.global_config
        context = physical_context(interconnect=settings.interconnect)
        settings.timing = dict(mode='fixed', t_period=50e-9)
        for cell, rows, cols, mux in configurations():
            with self.subTest(cell=cell, rows=rows, cols=cols, mux=mux):
                settings.num_rows, settings.num_cols = rows, cols
                settings.sram_cell_type = f'SRAM_{cell}_CELL'
                drivers = resolve_driver_sizes(config, physical_context=context, mux_ratio=mux)
                clock = resolve_timing(config, drivers, context)
                self.assertEqual((drivers.rows, drivers.cols, drivers.mux_ratio), (rows, cols, mux))
                self.assertEqual((clock.source, clock.t_period), ('fixed', 50e-9))
                if (cell, f'{rows}x{cols}', mux) not in measured:
                    with self.assertRaises(ValueError):
                        class_reference(cell, rows, cols, mux=mux)

    def test_published_clocks_match_extracted_receipts(self) -> None:
        receipts = json.loads((ROOT / 'docs/data/FAKERAM_CLOCKS_V2_3_2.json').read_text())
        self.assertTrue(receipts['entries'])
        self.assertEqual(receipts['protocol_sha256'], sha256(PROTOCOL.read_bytes()).hexdigest())
        self.assertIn('spicexd', receipts['solver']['options'])
        self.assertTrue(receipts['rc'])
        self.assertEqual(receipts['equivalent_mode'], 0)
        lookup = load_timing_lookup()
        published = [(key, shape) for key, block in lookup.items()
                     if key.startswith('overlapped_recovery_fakeram') for shape in block['exact_shapes']]
        self.assertCountEqual(published, [
            (fakeram_block(f"SRAM_{e['cell']}_CELL", e['mux_ratio']), e['shape'])
            for e in receipts['entries']])
        for entry in receipts['entries']:
            cell, mux = entry['cell'], entry['mux_ratio']
            rows, cols = map(int, entry['shape'].split('x'))
            with self.subTest(cell=cell, mux=mux, shape=entry['shape']):
                config = load_config(rows, cols, 'TT')
                config.global_config.sram_cell_type = f'SRAM_{cell}_CELL'
                context = physical_context(interconnect=config.global_config.interconnect)
                sizes = resolve_driver_sizes(config, physical_context=context, mux_ratio=mux)
                timing = resolve_timing(config, sizes, context)
                view = class_reference(cell, rows, cols, mux=mux)
                self.assertEqual(view['clock_ns'], entry['confirmed_period_ns'])
                self.assertAlmostEqual(timing.t_period * 1e9, view['clock_ns'])
                self.assertAlmostEqual(timing.access_time * 1e9, entry['confirmed_deadline_ns'])
                self.assertIn('measured_bounds_ns', entry)
                check_cases(entry)
                self.assertEqual(driver_signature(asdict(sizes)), entry['drivers_sha256'])
                for case in entry['cases']:
                    self.assertTrue(case['passed'] and case['model_sha256'])
                    self.assertEqual(case['period_ns'], view['clock_ns'])

    def test_row_511_first_read_waits_for_the_narrow_10t_decoder(self) -> None:
        # The last 10T row settled after WL_EN on the narrow 512-row mux4 bank.
        # A slower external clock cannot repair that in-cycle ordering.
        for cell, rows, cols, count in [('10T', 512, 32, 12), ('6T', 512, 32, 4),
                                         ('10T', 256, 32, 4), ('10T', 512, 64, 8)]:
            config = load_config(rows, cols, 'TT')
            config.global_config.sram_cell_type = f'SRAM_{cell}_CELL'
            for mux in (2, 4, 8):
                with self.subTest(cell=cell, rows=rows, cols=cols, mux=mux):
                    drivers = resolve_driver_sizes(config, mux_ratio=mux)
                    self.assertEqual(drivers.precharge_off_guard_stages, count)

    def test_wide_precharge_guard_does_not_slow_the_other_cell(self) -> None:
        config = load_config(32, 256, 'TT')
        for cell, count in [('6T', 88), ('10T', 44)]:
            config.global_config.sram_cell_type = f'SRAM_{cell}_CELL'
            drivers = resolve_driver_sizes(config, mux_ratio=2)
            self.assertEqual(drivers.precharge_off_guard_stages, count)

    def test_physical_floor_precedes_exact_shape_and_coverage(self) -> None:
        # The normal narrow array also misses the exact list. Raise the floor
        # over a published anchor to detect either path skipping the guard.
        config = load_config(32, 32, 'TT')
        sizes = resolve_driver_sizes(config)
        table = load_timing_lookup()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'lookup.json'
            config.global_config.timing = dict(mode='lookup', lookup=str(path))
            table['supported_envelope']['min_cols'] = 40
            path.write_text(json.dumps(table))
            for measured in (True, False):
                if not measured:
                    del table['overlapped_recovery_fakeram']['envelope']
                    path.write_text(json.dumps(table))
                with self.subTest(measured=measured):
                    with self.assertRaisesRegex(ValueError, '40 columns'):
                        resolve_timing(config, sizes)
                    with self.assertRaisesRegex(ValueError, '40 columns'):
                        class_reference('6T', 32, 32, path)
            self.assertEqual(class_reference('6T', 32, 64, path, mux=8)['size_class'], 'exact 32x64')
            for key, value in [('max_cols', None), ('max_rows', '512'), ('min_cols', True),
                               ('min_cols', 0), ('min_cols', 513)]:
                invalid = dict(table['supported_envelope'], **{key: value})
                path.write_text(json.dumps(dict(table, supported_envelope=invalid)))
                with self.subTest(bounds=invalid), self.assertRaises(ValueError):
                    load_timing_lookup(path)

    def test_block_limits_and_diagnostic_cap(self) -> None:
        block = load_timing_lookup()['overlapped_recovery_fakeram']['envelope']
        # A measured rectangle expands each axis only to its own block maximum.
        for rows, cols in [(32, 16), (block['max_rows'] + 1, 32), (32, block['max_cols'] + 2)]:
            with self.subTest(rows=rows, cols=cols):
                config = load_config(rows, cols, 'TT')
                with self.assertRaisesRegex(ValueError, 'supported array envelope'):
                    resolve_timing(config, resolve_driver_sizes(config))
                with self.assertRaisesRegex(ValueError, 'supported array envelope'):
                    class_reference('6T', rows, cols)
        require_envelope(512, 512, fixed_diagnostic=True)
        for rows, cols in [(513, 32), (32, 513)]:
            with self.assertRaises(ValueError):
                require_envelope(rows, cols, fixed_diagnostic=True)

    def test_frozen_baseline_allows_candidates_but_rejects_changed_hardware(self) -> None:
        config = load_config(32, 32, 'TT')
        settings = config.global_config
        context = physical_context(interconnect=settings.interconnect)
        sizes = resolve_driver_sizes(config, physical_context=context)
        clock = resolve_timing(config, sizes, context)
        settings.corner, settings.vdd, settings.temperature = 'SS', .9, 125
        config.sram_6t_cell.nmos_width.value[0] *= 1.01
        sizes.validate_for(config, sizes.cell_type, True, context)
        clock.validate_for(config, sizes)
        with self.assertRaisesRegex(ValueError, 'mux ratio'):
            sizes.validate_for(config, sizes.cell_type, True, context, mux_ratio=4)
        with self.assertRaisesRegex(ValueError, 'physical'):
            sizes.validate_for(config, sizes.cell_type, True, dict(context, w_rc=True))
        original = settings.pdk_path_TT
        settings.pdk_path_TT = settings.pdk_path_SS
        with self.assertRaisesRegex(ValueError, 'PDK'):
            sizes.validate_for(config, sizes.cell_type, True, context)
        settings.pdk_path_TT = original
        config.precharge.pmos_width.value *= 2
        with self.assertRaisesRegex(ValueError, 'peripheral'):
            sizes.validate_for(config, sizes.cell_type, True, context)


class DeckTests(unittest.TestCase):
    def test_cell_dimensions_reach_spice_in_metres_or_as_sweep_names(self) -> None:
        cell = load_config(8, 4, 'TT').sram_6t_cell
        pd_width, pg_width = cell.nmos_width.value
        args = ('n', 'p', 'n', pd_width, cell.pmos_width.value, pg_width, cell.length.value)
        numeric = str(Sram6TCellFactory(*args).create())
        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp) / 'choices'
            models.write_text('pmos_model_pu nmos_model_pd nmos_model_pg\n0 0 0\n')
            sweep = str(Sram6TCellFactory(*args, sweep=True, param_model_file=models,
                                          nmos_choices=['n'], pmos_choices=['p']).create())
        for model, width, param in [('MPGL', 135e-9, 'nmos_width_pg'), ('MPDL', 205e-9, 'nmos_width_pd'),
                                    ('MPUL', 90e-9, 'pmos_width_pu')]:
            line = next(line for line in numeric.splitlines() if line.startswith(model + ' '))
            self.assertIn(f'l=5e-08 w={width}', line)
            self.assertIn(f'l=length w={param}', next(line for line in sweep.splitlines()
                                                     if line.startswith(model + ' ')))

    def test_equivalent_arrays_cannot_claim_full_local_mismatch(self) -> None:
        config = load_config(8, 4, 'TT')
        config.global_config.timing = dict(mode='fixed', t_period=1e-8)
        with tempfile.TemporaryDirectory() as tmp:
            bench = Sram6TCoreMcTestbench(config, mc=True, sim_path=tmp)
        self.assertEqual(bench.variation_mode, 'per-device')
        for mode in range(5):
            self.assertEqual(full_device_coverage(bench.variation_mode, mode, 'read'), mode == 0)
        self.assertFalse(full_device_coverage('per-device', 0, 'read_snm'))

    def test_single_unseeded_sample_still_draws_independent_devices(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            args = parse_args(['--rows', '8', '--cols', '4', '--period', '1e-8', '--mc-runs', '1',
                               '--seed', 'random', '--output-dir', tmp, '--no-run-xyce'])
            path, summary = generate_deck(args)
            deck = path.read_text()
            self.assertTrue(path.is_relative_to(tmp))
            self.assertEqual(summary['timing']['source'], 'fixed')
            self.assertEqual(summary['variation_mode'], 'per-device')
            self.assertTrue(summary['full_device_coverage'])
            self.assertIsNone(summary['seed'])
            self.assertEqual(summary['real_cell_mode'], 0)
            self.assertTrue(summary['local_rc']['enabled'])
            self.assertEqual(summary['model_sha256'], sha256(Path(summary['base_model_file']).read_bytes()).hexdigest())
            self.assertIn('.OPTIONS MEASURE MEASFAIL=1', deck)
            self.assertIn('.SAMPLING useExpr=true', deck)
            self.assertIn('.options samples numsamples=1\n', deck)
            with Path(summary['audit_file']).open() as stream:
                names = [row['model_name'] for row in csv.DictReader(stream)]
            self.assertGreaterEqual(len(names), 8 * 4 * 6)
            self.assertEqual(len(set(names)), len(names))
            models = Path(summary['mc_model_file']).read_text()
            for param in ('vth0', 'u0', 'voff'):
                self.assertEqual(models.count(f'{param} = {{AGAUSS('), len(names))

    def test_split_adds_a_second_physical_precharge_check(self) -> None:
        for rows, cols, split in [(32, 512, False), (64, 64, True), (64, 128, True), (128, 64, False)]:
            self.assertEqual(column_split(rows, cols), split)
        validate = Sram6TCoreMcTestbench.validate_distributed_precharge
        values = pd.DataFrame([{f'VWL_PRE_{point}_{cycle}': 0.
                                for cycle in (0, 1) for point in ('FAR', 'LOCAL', 'PEAK')}])
        validate(values, 'read', 1., self_timed=True, split=False)
        values['VWL_PRE_FAR_LEFT_1'] = 0.
        for left in (float('nan'), .11):
            with self.assertRaises(RuntimeError):
                validate(values.assign(VWL_PRE_FAR_LEFT_0=left), 'read', 1., self_timed=True, split=True)
        validate(values.assign(VWL_PRE_FAR_LEFT_0=.09), 'read', 1., self_timed=True, split=True)

    def test_negative_controls_require_electrical_failures_not_solver_errors(self) -> None:
        receipt = json.loads((ROOT / 'docs/data/V2_2_5_NEGATIVE_CONTROLS.json').read_text())
        raw = (ROOT / receipt['manifest']).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), receipt['manifest_sha256'])
        manifest = {case['name']: case for case in json.loads(raw)}
        self.assertCountEqual(manifest, [case['name'] for case in receipt['cases']])
        for case in receipt['cases']:
            with self.subTest(case=case['name']):
                self.assertEqual(case['xyce_returncode'], 0)
                self.assertGreater(case['failed_checks'], 0)
                self.assertEqual(case['expected_failure_checks'],
                                 manifest[case['name']].get('expected_failure_checks', []))
                self.assertTrue(case['expected_checks_observed'])
