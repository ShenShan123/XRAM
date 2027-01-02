from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sram_compiler.layout.freepdk45 import compact_core as cell
from sram_compiler.layout.freepdk45.components import Component, Mos
from sram_compiler.layout.freepdk45.control_cells import make_logic
from sram_compiler.layout.freepdk45.lib import Builder, new_layout, pya, u
from sram_compiler.layout.freepdk45.power_grid import Grid, _stitch23
from sram_compiler.layout.freepdk45.rail_check import check_array
from sram_compiler.layout.freepdk45.technology import check_metal_rules
from sram_compiler.layout.freepdk45.time_control import _band_space
from sram_compiler.layout.freepdk45.verify_full import check_drc, check_lvs


class PhysicalChecks(unittest.TestCase):
    def test_select_routing_space_is_local_to_the_congested_controller(self) -> None:
        # Moving neighbouring registers would invalidate their extractions.
        dff = Component('DFF', (), ())
        gate = Component('GATE', (), ())
        for bits, data, mux, gap in [(6, 8, 8, 180.), (6, 8, 4, 80.), (6, 16, 8, 80.), (5, 8, 8, 80.)]:
            with self.subTest(address=bits, data=data, mux=mux):
                cells = {f'Xdff_buf_addr/{k}': dff for k in range(bits)}
                cells.update({f'Xdff_buf_data/{k}': dff for k in range(data)})
                cells.update({f'Xsel_buf_{k}/Xinv0': gate for k in range(mux)})
                cells['Xrecovered_set'] = gate
                self.assertEqual(_band_space(cells), gap)

    def test_precharge_stitches_keep_cut_spacing_and_metal_ownership(self) -> None:
        grid = Grid(Builder(new_layout(), 'PRE_FEED'))
        grid.draw('m2', grid.box(0, 465, 1200, 535), 'VDD')
        grid.draw('m4', grid.box(0, 430, 1200, 570), 'VDD')
        grid.draw('m3', grid.box(365, 0, 435, 900), 'VSS')
        grid.draw('v2', grid.box(815, 465, 885, 535))
        prior = grid.box(1400, 430, 1470, 570)
        grid.draw('m3', prior, 'VDD')
        # Sites displaced by the VSS crossing and an existing via must
        # resume on the 5 nm search grid, with both cut levels aligned.
        sites = [100, 250, 540, 690, 1000]
        self.assertEqual(_stitch23(grid, 'VDD', 100, 1100, 500, 150), len(sites))
        cuts = pya.Region()
        pads = prior.dup()
        for x in sites:
            cuts += grid.box(x-35, 465, x+35, 535)
            pads += grid.box(x-35, 430, x+35, 570)
        self.assertTrue((grid.local('v3', 0, 0, 1200, 900) ^ cuts).is_empty())
        self.assertTrue((cuts - grid.local('v2', 0, 0, 1200, 900)).is_empty())
        self.assertTrue((grid.own['VDD', 'm3'] ^ pads).is_empty())

    def test_wrong_metal_map_or_process_cannot_reuse_pitches(self) -> None:
        pitch = [65, 70, 70, 140, 140, 140, 400, 400, 800, 800]
        rules = ''.join(f'layer metal{i} {9+2*i}\nINTERNAL metal{i} < {nm/1000}\n'
                        f'EXTERNAL metal{i} < {nm/1000}\n' for i, nm in enumerate(pitch, 1))
        check_metal_rules(rules)
        for text in (rules.replace('metal2 13', 'metal2 15'), rules.replace('0.14', '0.16')):
            with self.assertRaises(ValueError):
                check_metal_rules(text)

    def test_zero_violations_does_not_prove_all_rules_ran(self) -> None:
        deck = 'Well.1 {\n}\nAntenna.poly{\n}\n// old {\n'
        report = """Layout Primary Cell: SRAM
RULECHECK Well.1 ... TOTAL Result Count = 0
RULECHECK Antenna.poly ... TOTAL Result Count = 0
TOTAL DRC RuleChecks Executed: 2
TOTAL DRC Results Generated: 0
"""
        self.assertEqual(check_drc(report, deck, 'SRAM'), 2)
        for damaged in (report.replace('SRAM', 'other'), report.replace('Well.1', 'Antenna.poly'),
                        report.replace('Executed: 2', 'Executed: 1'), report.replace('Generated: 0', 'Generated: 1'),
                        report.replace('Count = 0', 'Count = 1'), report + report):
            with self.subTest(damaged=damaged), self.assertRaises(ValueError):
                check_drc(damaged, deck, 'SRAM')

    def test_lvs_checks_independent_counts_before_refingering_is_reduced(self) -> None:
        meta = dict(primary='SRAM', pins=['BL', 'WL'], physical_gate_count=9, source_mos=6)
        report = """  CORRECT SRAM SRAM
INITIAL NUMBERS OF OBJECTS
 Ports: 2 2
 Total Inst: 9 6
NUMBERS OF OBJECTS AFTER TRANSFORMATION
 Ports: 2 2
 Total Inst: 4 4
"""
        self.assertEqual(check_lvs(report, meta)['reduced'], 4)
        for original, bad in [('SRAM SRAM', 'SRAM other'), ('2 2', '1 1'), ('9 6', '9 7'),
                              ('9 6', '8 6'), ('4 4', '4 3'), ('CORRECT', 'INCORRECT')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_lvs(report.replace(original, bad), meta)

    def test_wide_control_outputs_tap_both_drains_without_moving_the_pin(self) -> None:
        # The 32x256 drivers previously funneled both rails through one 88-ohm cut.
        for name, p, n in [('PRECHARGE', 156420, 52110), ('SENSE_ISOLATION', 46440, 30960),
                           ('SENSE_ENABLE', 28650, 9550)]:
            with self.subTest(driver=name):
                gate = Component(f'PINV_{name}_BUFFER_3', ('VDD', 'VSS', 'A', 'Z'), (
                    Mos('Mp', ('Z', 'A', 'VDD', 'VDD'), 'PMOS_VTG', p*1e-9, 50e-9),
                    Mos('Mn', ('Z', 'A', 'VSS', 'VSS'), 'NMOS_VTG', n*1e-9, 50e-9)))
                view = make_logic(new_layout(), gate, compact=True)
                b = view.builder
                x, y, metal = view.pins['Z']
                self.assertEqual((x, metal), (view.width_nm - 35, 'm3'))
                conductor = pya.Region(b.cell.shapes(b.li(metal))).merged()
                z = conductor.interacting(pya.Region(pya.Box(u(x-5), u(y-5), u(x+5), u(y+5))))
                cuts = pya.Region(b.cell.shapes(b.li('v2'))).interacting(z)
                self.assertTrue((cuts - pya.Region(b.cell.shapes(b.li('m2')))).is_empty())
                ys = [cut.bbox().center().y for cut in cuts.each()]
                self.assertEqual(sum(v < u(y) for v in ys), 12)
                self.assertEqual(sum(v > u(y) for v in ys), 12)
                self.assertEqual(ys.count(u(y)), 1)

    def test_hidden_gap_in_one_of_two_supply_rails(self) -> None:
        ly = new_layout()
        bank = Builder(ly, 'SRAM')
        half = Builder(ly, 'COMPACT_CORE_2X2_C0_2')
        bank.place(half, 0, 0)
        bit = Builder(ly, 'CELL')
        cell.draw(bit)
        y = cell.H + cell.HS
        for col in (0, 2, 3):
            for row in (0, 1):
                half.place(bit, (col + col % 2)*cell.W, y + 2*row*cell.H, mx=bool(col % 2), my=bool(row))
        meta = dict(primary='SRAM', cell_type='6T', rows=2, cols=2, column_split=False, column_mux=2)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.gds'
            ly.write(str(path))
            self.assertEqual(check_array(path, meta)['opens_detected'], 7)
            # Cut only the first VDD trunk in the shared master. Its twin remains intact.
            metal = bit.cell.shapes(bit.li('m2'))
            area = pya.Region(metal)
            x = cell.X_VDD[0]
            metal.clear()
            metal.insert(area - pya.Region(pya.Box(u(x-35), u(100), u(x+35), u(110))))
            ly.write(str(path))
            with self.assertRaisesRegex(ValueError, 'VDD'):
                check_array(path, meta)
