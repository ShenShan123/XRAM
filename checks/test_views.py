from __future__ import annotations

from hashlib import sha256
import json
import math
from pathlib import Path
import tempfile
import unittest

import klayout.db as db

from sram_compiler.layout.freepdk45.lib import LAYERS
from sram_compiler.layout.freepdk45.views import class_reference, generate, macro_name, pin_capacitance, write_gds
from sram_compiler.views.characterize import anchor_for, fit_pvt, load_model, pvt_view
from sram_compiler.views.lef import Abstract
from sram_compiler.views.liberty import write_lib

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = json.loads((ROOT / 'docs/data/FAKERAM_CLOCKS_V2_3_2.json').read_text())['entries']


class ViewTests(unittest.TestCase):
    def test_combining_macros_preserves_internal_masters_and_pins(self) -> None:
        # Different bitcell pitches use the same bank and decoder names internally.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = db.Layout()
            layer = LAYERS['m4']
            for name, width in [('six', 120), ('ten', 270)]:
                layout = db.Layout()
                top = layout.create_cell('BANK')
                child = layout.create_cell('DECODER')
                metal = child.shapes(layout.layer(*layer))
                metal.insert(db.Box(0, 0, width, 50))
                metal.insert(db.Text('clk', db.Trans(10, 10)))
                top.insert(db.CellInstArray(child.cell_index(), db.Trans(0, 0)))
                layout.write(str(root / 'full_macro.gds'))
                path = root / f'{name}.gds'
                write_gds(root, path, name)
                library.read(str(path))
            self.assertEqual({c.name for c in library.top_cells()}, {'six', 'ten'})
            for name, width in [('six', 120), ('ten', 270)]:
                top = library.cell(name)
                self.assertEqual(top.bbox(), db.Box(0, 0, width, 50))
                child, = top.called_cells()
                labels = [s.text.string for s in library.cell(child).shapes(library.layer(*layer)).each()
                          if s.is_text()]
                self.assertEqual(labels, ['clk'])

    def test_bit_skew_cannot_make_a_heavier_load_look_faster(self) -> None:
        # Three separate bits. The slowest route happens to have the smallest load.
        bits = {str(k): dict(load_pf=.001 * (k + 1), delay_ns=1. - .01*k,
                             transition_ns=.12 - .01*k, rise=True) for k in range(3)}
        cycles = [dict(op='read', clk_slew_ns=s, clk_to_clkbuf_ns=.03, clk_buf_slew_ns=.04,
                       energy_pj=1., bits={k: dict(b, rise=edge) for k, b in bits.items()})
                  for s, edge in ((.02, True), (.1, False))]
        cycles += [dict(op='write', energy_pj=1.), dict(op='idle', energy_pj=.1, deselected_current_ua=1.)]
        trace = dict(cycles=cycles, corner='TT', vdd=1., temperature=25, period_ns=6., pvt='tt',
                     occupancy_ps=1., admit_ps=1., access_ps=1., recovered_ps=1.)
        fit = fit_pvt(trace, {'0.1_0.1_1': {'clk_to_q_ns': .03}}, [.02, .1])
        self.assertEqual(fit['tr_rise'], [.12, 0.])
        self.assertEqual(fit['r_fall_ns_per_pf'], 0.)

    def test_lef_cannot_claim_another_ports_metal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            layout = db.Layout()
            top = layout.create_cell('test')
            metal = top.shapes(layout.layer(*LAYERS['m3']))
            metal.insert(db.Box(0, 0, 100, 200))
            metal.insert(db.Text('we_in', db.Trans(50, 50)))
            layout.write(str(Path(tmp) / 'full_macro.gds'))
            (Path(tmp) / 'layout.json').write_text('{}')
            abstract = Abstract(Path(tmp))
            pin = dict(port='we_in', layer='m3', side='bottom', x_nm=50, y_nm=50)
            self.assertFalse(abstract.pin_shape(pin, False).is_empty())
            with self.assertRaisesRegex(ValueError, 'missing GDS label'):
                abstract.pin_shape(dict(pin, port='clk'), False)

    def test_published_package_inventory_matches_the_confirmations(self) -> None:
        report = json.loads((ROOT / 'docs/data/FREEPDK45_RELEASE.json').read_text())
        receipts = ROOT / 'docs/data/FAKERAM_CLOCKS_V2_3_2.json'
        self.assertEqual(report['clock_receipts_sha256'], sha256(receipts.read_bytes()).hexdigest())
        self.assertEqual(report['qualified'], len(ENTRIES))
        self.assertEqual(report['clock_cases'], sum(e['passed'] for e in ENTRIES))
        self.assertEqual(report['strict_passed'], sum(e['strict_passed'] for e in ENTRIES))
        self.assertEqual(report['checks'], sum(c['checks'] for e in ENTRIES for c in e['cases']))
        self.assertCountEqual(report['macros'], load_model()['cells'])
        self.assertRegex(report['archive_sha256'], r'^[a-f0-9]{64}$')
        checker = sha256((ROOT / 'checks/peripherals.py').read_bytes()).hexdigest()
        for name, record in report['macros'].items():
            with self.subTest(macro=name):
                self.assertEqual(record['peripheral_checker_sha256'], checker)
                self.assertGreater(record['min_inhibited_vdd'], .9)
                files = {record['macro'] + s for s in ('.v', '.bb.v', '.gds', '.lef')}
                files.update(f"{record['macro']}_{pvt}.lib" for pvt in record['libraries'])
                self.assertEqual(files, set(record['file_sha256']))
                for digest in record['file_sha256'].values():
                    self.assertRegex(digest, r'^[a-f0-9]{64}$')

    def test_exact_liberty_models_cover_published_hardware(self) -> None:
        model = load_model()
        rebuilt = json.loads((ROOT / 'docs/data/FREEPDK45_RELEASE.json').read_text())['macros']
        names = set()
        for e in ENTRIES:
            cell, mux = e['cell'], e['mux_ratio']
            r, c = map(int, e['shape'].split('x'))
            name = macro_name(cell, r, c, mux)
            self.assertNotIn(name, names)
            names.add(name)
            anchor = anchor_for(model, cell, r, c, mux)
            evidence = rebuilt[f"{cell}_{e['shape']}_m{mux}"]
            self.assertEqual(evidence['rebuilt_geometry_sha256'], anchor['anchor']['geometry_sha256'])
            self.assertEqual((evidence['drc_violations'], evidence['lvs'], evidence['xrc']),
                             (0, 'CORRECT', 'extracted'))
            self.assertEqual(set(evidence['libraries']), {'ss_0p90v_125c', 'tt_1p00v_25c', 'ff_1p10v_m40c'})
            self.assertEqual(set(evidence['libraries']), set(anchor['pvts']))
            for key in ('layout_sha256', 'dspf_sha256'):
                self.assertEqual(anchor['anchor'][key], e['macro'][key])
            self.assertEqual(set(anchor['pvts']), set(anchor['measurements']))
            self.assertIn(model['reference_pvt'], anchor['pvts'])
            for pvt, run in anchor['measurements'].items():
                with self.subTest(name=name, pvt=pvt):
                    lib = evidence['libraries'][pvt]
                    self.assertGreater(lib['delay_headroom_ps'], 0)
                    self.assertEqual(lib['transitions'], 4 * c // mux)
                    self.assertGreaterEqual(lib['min_period_ns'], e['confirmed_period_ns'])
                    for side in ('data', 'read'):
                        for direction in ('min', 'max'):
                            self.assertGreater(lib['sta'][f'{side}_{direction}_slack_ns'], 0)
                    self.assertGreater(run['checks'], 0)
                    self.assertGreaterEqual(run['min_read_completion_margin_ps'], 0)
                    ref = class_reference(cell, r, c, mux=mux)
                    view = pvt_view(model, cell, pvt, r, c, ref, {}, e['macro']['area_um2'], name, mux)
                    self.assertEqual((view['depth'], view['width']), (r * mux, c // mux))
                    self.assertEqual(view['addr_width'], (r * mux - 1).bit_length())
                    self.assertGreaterEqual(view['clk']['min_period_ns'], e['confirmed_period_ns'])
                    self.assertGreater(view['leakage_uw'], 0)
                    # CE and WE reach an inverter before the register, unlike address and data.
                    inputs = view['inputs']
                    self.assertEqual(inputs['ce_in']['hold_rise'], inputs['addr_in']['hold_fall'])
                    self.assertEqual(inputs['we_in']['hold_fall'], inputs['wd_in']['hold_rise'])
                    loads = view['loads_pf']
                    self.assertEqual(loads, sorted(set(loads)))
                    self.assertEqual(max(loads), view['rd_out']['max_capacitance_pf'])
                    for edge in ('rise', 'fall'):
                        data = view['rd_out']['cell_' + edge]
                        self.assertEqual(len(data), len(view['slews_ns']))
                        for row in data + [view['rd_out'][edge + '_transition']]:
                            self.assertEqual(len(row), len(loads))
                            self.assertTrue(all(math.isfinite(v) and v > 0 for v in row))
                            self.assertEqual(row, sorted(row))
                    with tempfile.TemporaryDirectory() as tmp:
                        text = write_lib(Path(tmp) / 'test.lib', view).read_text()
                    self.assertIn(f'word_width : {c // mux};', text)
                    self.assertIn(f'address_width : {(r * mux - 1).bit_length()};', text)
                    self.assertIn('enable : "ce_in & we_in";', text)
                    self.assertEqual(text.count('timing_type : setup_rising'), 4)
                    self.assertEqual(text.count('timing_type : hold_rising'), 4)
        with self.assertRaisesRegex(ValueError, 'characterization'):
            anchor_for(model, '6T', 32, 48, 4)

    def test_stale_extraction_or_incomplete_bus_cannot_publish_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            layout = Path(tmp)
            out = layout / 'out'
            ports = ['clk', 'we_in', 'ce_in', 'VDD', 'VSS']
            for prefix, count in [('addr_in', 6), ('wd_in', 16), ('rd_out', 16)]:
                ports.extend(f'{prefix}[{i}]' for i in range(count))
            meta = dict(primary='test', rows=32, cols=32, source_sha256='old', source_deck_sha256='old',
                        layout_sha256='old', macro_pins=[dict(port=p) for p in ports])
            receipt = dict(meta, status='extracted', drc_violations=0, lvs='CORRECT')
            (layout / 'receipt.json').write_text(json.dumps(receipt))
            (layout / 'full_macro.gds').write_bytes(b'changed')
            for reason in ('full_macro.gds', 'port mismatch'):
                (layout / 'layout.json').write_text(json.dumps(meta))
                with self.assertRaisesRegex(ValueError, reason):
                    generate(layout, out, layout)
                self.assertFalse(out.exists())
                meta['macro_pins'].pop()

    def test_gate_and_wire_capacitance_use_the_worst_connected_bit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            verify = Path(tmp)
            (verify / 'xrc').mkdir()
            (verify / 'xrc/full_macro.dspf').write_text(
                '*|NET WD_IN[0] 2e-15\n*|I (Xreg/M1:g\n*|NET WD_IN[1] 1e-15\n'
                'MXreg/M1 d g s b NMOS\n+ W=3e-7\n')
            caps = pin_capacitance(verify, ['wd_in[0]', 'wd_in[1]'])
            self.assertAlmostEqual(caps['wd_in'], .0023)
            with self.assertRaisesRegex(ValueError, 'clk'):
                pin_capacitance(verify, ['clk'])
