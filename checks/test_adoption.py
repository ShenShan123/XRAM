from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import klayout.db as db
import numpy as np

from checks.layout_study import pack, same_arrays
from checks.peripherals import route_loads, score, stimulus
from checks.reference import bind, CLOCKS
from checks.strict_evidence import capture
from sram_compiler.views.verilog import write_verilog


class PeripheralTests(unittest.TestCase):
    def test_write_inhibit_starts_with_settled_driver_enables(self) -> None:
        # UIC left EN_loc pulsing even with we and select tied low.
        with TemporaryDirectory() as directory:
            source = Path(directory)/'source.sp'
            source.write_text('.subckt TEST VDD VSS\nXBANK VDD VSS BANK\n.ends TEST\n'
                              '.subckt BANK VDD VSS\nXPRECHARGE_0 VDD PRE\n'
                              'XWRITEDRIVER_SEL_0 VDD WRITE\nXCOLUMNMUX2_0 VDD MUX\n'
                              'XSENSEAMP_0 VDD SENSE\nXsram_2x1_replica_column VDD VSS A B VSS RWL REP\n'
                              '.ends BANK\n')
            caps = dict.fromkeys('BL BLB RBL RBLB SA_IN SA_INB SA_Q SA_QB'.split(), 1e-14)
            text = stimulus(source, 'TEST', 2, 2, caps, 'FF')
            self.assertIn('.ic V(w1_0b)=1.1', text)
            self.assertNotIn('uic', next(line.lower().split() for line in text.splitlines()
                                         if line.lower().startswith('.tran ')))

    def test_loads_include_the_farthest_wire_and_require_both_polarities(self) -> None:
        with TemporaryDirectory() as folder:
            path = Path(folder)/'example.dspf'
            names = ['SA_IN0', 'SA_INB0', 'SA_Q0', 'SA_QB0', 'RBL', 'RBLB', 'BL0', 'BLB0', 'BL1', 'BLB1']
            path.write_text(''.join(f'*|NET XBANK/{n} {i+1}e-15\n' for i, n in enumerate(names)))
            self.assertEqual(route_loads(path, 2, 2)['BL'], 9e-15)
            path.write_text(path.read_text().replace('BLB1', 'OTHER'))
            with self.assertRaisesRegex(KeyError, 'BLB1'):
                route_loads(path, 2, 2)

    def test_inhibited_write_and_wrong_mux_polarity_are_independent_failures(self) -> None:
        t = np.arange(2001)*.002
        waves = {'RBL': t < 2, 'RBLB': t >= 0}
        for i in range(3):
            waves[f'P{i}'] = (t > .3) | (i == 1)
            waves[f'PB{i}'] = (t > .3) | (i == 0)
        for bit in range(2):
            for index in range(2):
                for prefix, value in [('A', bit), ('B', 1-bit), ('Q', bit), ('QB', 1-bit)]:
                    waves[f'{prefix}{bit}_{index}'] = (t < .5) | bool(value)
                for side, value in [('', bit), ('B', 1-bit)]:
                    waves[f'W{bit}_{index}{side}'] = (t < 2) | bool(value) | (index == 0)
        with TemporaryDirectory() as folder:
            path = Path(folder)/'test.prn'
            def run() -> dict:
                np.savetxt(path, np.column_stack([t*1e-9, *waves.values()]), comments='',
                           header='TIME '+' '.join(f'V({n})' for n in waves))
                return score(path, 2, 1.)
            self.assertTrue(run()['passed'])
            # A transient discharge can recover by the final sample.
            waves['W1_0B'][1100] = 0
            self.assertEqual(run()['failures'], ['inhibit_1b'])
            waves['W1_0B'] = t < 2
            waves['A1_1'] = t < .5
            self.assertCountEqual(run()['failures'], ['inhibit_1b', 'mux_1_1'])
            t[-1] = 3.5
            with self.assertRaisesRegex(ValueError, 'time grid'):
                run()

    def test_strict_only_failure_keeps_controls_without_changing_verdict(self) -> None:
        with TemporaryDirectory() as folder:
            case = Path(folder)/'SS'
            case.mkdir()
            nodes = {k: {'0': v} for k, v in dict(sen='S_EN', iso='SA_ISO', pre='PRE', wen='W_EN',
                                                  sense=['A','B'], select=['SEL']).items()}
            meta = dict(cols=1, nodes=nodes, solver=dict(options=['-mode','spicexd'], hspice_deck_sha256='abc'),
                        post_layout=dict(dspf_sha256='def'), case=dict(name='SS'), vdd=1.,
                        sample_interval=1e-9, analysis_stop=4e-9)
            result = dict(strict=dict(passed=False), passed=True, metadata=meta, scorer_sha256='xyz')
            (case/'result.json').write_text(json.dumps(result))
            names = 'CLK CE_IN WE_IN RBL RBL_DELAY S_EN SA_ISO W_EN PRE XTIME_CONTROL:ACCESS_ADMIT XTIME_CONTROL:RECOVERED A B SEL'.split()
            data = np.ones((5, len(names)+1))
            data[:, 0] = np.arange(5)*1e-9
            data[:, names.index('XTIME_CONTROL:ACCESS_ADMIT')+1] = [0,1,0,1,0]
            data[2, names.index('SA_ISO')+1] = .8
            np.savetxt(case/'deck.sp.prn', data, comments='', header='TIME '+' '.join(f'V({k})' for k in names))
            dest = capture(case, Path(folder)/'archive')
            report = json.loads((dest/'report.json').read_text())
            self.assertTrue(report['standard_passed'])
            self.assertEqual(report['metrics']['far_overlap_samples'], 1)
            self.assertEqual(report['metrics']['subsequent_admissions'], 1)
            self.assertTrue((dest/'controls.npz').exists())
            result['strict']['passed'] = True
            (case/'result.json').write_text(json.dumps(result))
            self.assertIsNone(capture(case, Path(folder)/'archive'))


class ReferenceTests(unittest.TestCase):
    def test_historical_strict_flags_survive_the_standard_pass(self) -> None:
        measurements = json.loads(CLOCKS.with_name('OPENSRAM_ADOPTION.json').read_text())
        refs = measurements['reference_macros']
        exceptions = measurements['sampled_strict_exceptions']
        entries = json.loads(CLOCKS.with_name('FAKERAM_CLOCKS_V2_3_2_BASELINE.json').read_text())['entries']
        self.assertEqual(len(entries), len(refs))
        for entry in entries:
            tag = f"{entry['cell']}_{entry['shape']}_m{entry['mux_ratio']}"
            with self.subTest(tag=tag):
                self.assertEqual(refs[tag]['dspf_sha256'], entry['macro']['dspf_sha256'])
                self.assertEqual(set(refs[tag]['corners']), {'TT', 'SS', 'FF'})
                flags = [c['case'] for c in entry['cases'] if c['passed'] and not c['strict_passed']]
                self.assertCountEqual([m['case'] for m in exceptions.get(tag, [])], flags)

    def test_matching_shape_is_insufficient_to_reuse_a_clock(self) -> None:
        entry = json.loads(CLOCKS.read_text())['entries'][0]
        rows, cols = map(int, entry['shape'].split('x'))
        meta = dict(cell_type=entry['cell'], rows=rows, cols=cols, column_mux=entry['mux_ratio'])
        macro = entry['macro']
        receipt = dict(macro, source_sha256=macro['schematic_source_sha256'])
        bind(entry, receipt, meta)
        with self.assertRaisesRegex(ValueError, 'dspf'):
            bind(entry, dict(receipt, dspf_sha256='b'), meta)
        with self.assertRaisesRegex(ValueError, 'mixed-clock'):
            bind(dict(entry, confirmed_period_ns=entry['confirmed_period_ns'] + .1), receipt, meta)

    def test_intervals_need_via_clearance_and_reuse_disjoint_tracks(self) -> None:
        tracks = pack([(310., 450., 'c'), (0., 100., 'a'), (309., 500., 'b')], 210.)
        self.assertEqual(tracks['a'], tracks['c'])
        self.assertNotEqual(tracks['a'], tracks['b'])

    def test_controller_layers_can_change_but_the_array_cannot(self) -> None:
        a, b = db.Layout(), db.Layout()
        for ly in (a,b):
            top = ly.create_cell('top')
            child = ly.create_cell('ARRAY_10T_C0_8')
            child.shapes(ly.layer(13,0)).insert(db.Box(0,0,100,100))
            top.insert(db.CellInstArray(child.cell_index(), db.Trans()))
        b.top_cell().shapes(b.layer(29,0)).insert(db.Box(0,0,100,100))
        self.assertEqual(same_arrays(a,b), 1)
        b.cell('ARRAY_10T_C0_8').shapes(b.layer(13,0)).clear()
        with self.assertRaisesRegex(ValueError, 'geometry'):
            same_arrays(a,b)

    def test_mask_prototype_cannot_replace_the_characterized_interface(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            original = write_verilog(root, 'ram', 16, 64, 6)
            before = [f.read_bytes() for f in original]
            self.assertEqual(original, write_verilog(root, 'ram', 16, 64, 6, write_size=16))
            for f in write_verilog(root, 'ram', 16, 64, 6, write_size=8):
                self.assertIn('module ram_wm8', f.read_text())
                self.assertIn('wmask_in', f.read_text())
            self.assertEqual(before, [f.read_bytes() for f in original])
            for size in (0, 3, -2, True):
                with self.assertRaises(ValueError):
                    write_verilog(root, 'ram', 16, 64, 6, write_size=size)
