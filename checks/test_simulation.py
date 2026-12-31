from __future__ import annotations

import contextlib
import io
from pathlib import Path
import tempfile
import unittest

import pandas as pd

from sram_compiler.experiments.simulation import generate_deck, parse_args
from sram_compiler.testbenches.sram_6t_core_MC_testbench import Sram6TCoreMcTestbench
from utils.finesim import _waveform, translate


class SimulationTests(unittest.TestCase):
    def test_solver_selection_preserves_sampling_snm_and_explicit_requests(self) -> None:
        nominal = ['--variation-mode', 'nominal']
        self.assertEqual(parse_args([]).simulator, 'xyce')
        for operation in ('read', 'write', 'read&write'):
            self.assertEqual(parse_args(nominal + ['--operation', operation]).simulator, 'finesim')
        self.assertEqual(parse_args(nominal + ['--operation', 'hold_snm']).simulator, 'xyce')
        self.assertEqual(parse_args(nominal + ['--run-xyce']).simulator, 'xyce')
        self.assertIsNone(parse_args(nominal + ['--no-run-xyce']).simulator)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            parse_args(['--simulator', 'finesim', '--variation-mode', 'per-device'])

    def test_local_rc_terminates_at_a_connected_replica_pin(self) -> None:
        # A colon names a hierarchical probe in Xyce but a floating top-level
        # net in a FineSim instance. That left the second write blocked.
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            path, _ = generate_deck(parse_args(['--rows', '8', '--cols', '4', '--period', '1e-8',
                                                '--operation', 'write', '--variation-mode', 'nominal',
                                                '--output-dir', tmp, '--w-rc']))
            out = Path(tmp) / 'converted.sp'
            probes = translate(path, out)
            deck = out.read_text()
        self.assertIn('XSRAM_6T_CORE_8X4.WL7_FAR', probes)
        self.assertRegex(deck, r'(?m)^XTIME_CONTROL .* RBL_SENSE_END rbl_delay ')
        self.assertRegex(deck, r'(?m)^XREPLICA_SENSEAMP .* RBL_SENSE_END REPLICA_SENSEAMP_RC$')
        self.assertRegex(deck, r'(?m)^\.subckt REPLICA_SENSEAMP_RC .* IN_end$')
        self.assertNotIn('IF(', deck)
        self.assertIn("par('", deck)
        self.assertIn('VRECOVERY_ERROR_1', deck)
        self.assertIn('VPRE_DRIVE_ERROR_1', deck)
        self.assertIn('V(XSRAM_6T_CORE_8x4.WL7_far)', deck)

    def test_recovery_and_drive_start_are_required_on_the_second_write(self) -> None:
        phases = ['ACCESS', 'HOLD', 'PRE_ACCESS', 'PRE_DRIVE', 'BOUNDARY', 'ROLE', 'ISO',
                  'RECOVERY', 'WEN_ACCESS', 'RESTORE']
        values = pd.DataFrame([{f'V{p}_ERROR_{i}': 0. for p in phases for i in range(2)}])
        def valid(data: pd.DataFrame) -> bool:
            return bool(Sram6TCoreMcTestbench.access_validity(
                data, 'write', 1., self_timed=True, recovery_overlap=True)[0])
        self.assertTrue(valid(values))
        for phase in ('PRE_DRIVE', 'RECOVERY', 'HOLD', 'RESTORE'):
            name = f'V{phase}_ERROR_1'
            self.assertFalse(valid(values.drop(columns=name)))
            self.assertFalse(valid(values.assign(**{name: .11})))

    def test_psf_probe_mapping_and_truncation(self) -> None:
        trace = ('TRACE\n"group" GROUP 2\n"v(x.a)" "V"\n"i(vdd)" "I"\nVALUE\n'
                 '"time" 0\n"group" 0.1\n0\n"time" 1e-9\n"group" 0.9\n0\n')
        with tempfile.TemporaryDirectory() as tmp:
            psf, prn = Path(tmp) / 'timeSweep', Path(tmp) / 'test.prn'
            psf.write_text(trace + 'END\n')
            _waveform(psf, prn, {'X.A': 'X:A'})
            self.assertEqual(prn.read_text().splitlines(), ['TIME V(X:A)', '0.0 0.1', '1e-09 0.9'])
            with self.assertRaisesRegex(ValueError, 'Missing'):
                _waveform(psf, prn, {'X.B': 'X:B'})
            psf.write_text(trace)
            with self.assertRaisesRegex(ValueError, 'truncated'):
                _waveform(psf, prn, {'X.A': 'X:A'})
