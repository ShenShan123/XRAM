from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from checks.qualification import bounds
from checks.reference import CLOCKS
from checks.release import publish
from sram_compiler.layout.freepdk45.views import macro_name


class ReleaseTests(unittest.TestCase):
    def test_preserve_last_release_when_a_corner_or_payload_is_lost(self) -> None:
        entry = json.loads(CLOCKS.read_text())['entries'][0]
        for case in entry['cases']:
            case.update(period_ns=7., deadline_ns=4., decoder_windows=5, decoder_setup_ps=210.,
                        strict_failures=int(not case['strict_passed']),
                        pre_after_admission_ps=91., done_ps=4200., recovered_ps=5800.,
                        occupancy_ps=5300., admit_ps=500., access_ps=3400.)
        entry.update(confirmed_period_ns=7., confirmed_deadline_ns=4., measured_bounds_ns=bounds(entry['cases']))
        tag = f"{entry['cell']}_{entry['shape']}_m{entry['mux_ratio']}"
        rows, cols = map(int, entry['shape'].split('x'))
        mux = entry['mux_ratio']
        name = macro_name(entry['cell'], rows, cols, mux)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / tag).mkdir()
            clocks = root / 'clocks.json'
            clocks.write_text(json.dumps(dict(entries=[entry])))
            target = root / 'release.zip'
            model = root / 'model.json'
            model.write_text('{}')

            def stage(defect: str) -> None:
                pvts = ['ff_1p10v_m40c', 'tt_1p00v_25c', 'ss_0p90v_125c']
                libs = [f'{name}_{pvt}.lib' for pvt in pvts if not (defect == 'missing' and pvt.startswith('ss'))]
                files = [name + ext for ext in ('.lef', '.gds', '.v', '.bb.v')] + libs
                views = dict(macro=name, cell=entry['cell'], rows=rows, cols=cols, column_mux=mux,
                             depth=rows*mux, width=cols//mux, libs=libs,
                             characterization=dict(model_sha256=sha256(model.read_bytes()).hexdigest()),
                             layout_sha256=entry['macro']['layout_sha256'], dspf_sha256=entry['macro']['dspf_sha256'],
                             class_reference=dict(clock_ns=7.), files={f: sha256(f.encode()).hexdigest() for f in files})
                if defect == 'stale':
                    views['characterization']['model_sha256'] = 'obsolete'
                manifest = json.dumps(views).encode()
                report = dict(clock_evidence=entry, views_sha256=sha256(manifest).hexdigest(),
                              model_sha256=sha256(model.read_bytes()).hexdigest(),
                              clocks_sha256=sha256(clocks.read_bytes()).hexdigest())
                with ZipFile(root / tag / 'reference.zip', 'w') as archive:
                    archive.writestr('views.json', manifest)
                    archive.writestr('report.json', json.dumps(report))
                    archive.writestr('private.log', 'local')
                    for f in files:
                        archive.writestr(f, 'changed' if defect == 'changed' and f.endswith('.v') else f)

            with patch('checks.release.CLOCKS', clocks), patch('checks.release.MODEL', model):
                stage('')
                publish(root, target)
                good = target.read_bytes()
                with ZipFile(target) as archive:
                    self.assertNotIn('private.log', archive.namelist())
                    self.assertEqual(len(archive.namelist()), 10)
                    self.assertTrue(all(f.date_time == (1980, 1, 1, 0, 0, 0) for f in archive.infolist()))
                for defect in ('missing', 'changed', 'stale'):
                    stage(defect)
                    with self.assertRaises(ValueError):
                        publish(root, target)
                    self.assertEqual(target.read_bytes(), good)
