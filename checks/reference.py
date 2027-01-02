"""Rebuild a reference package from one published extraction, preserving diagnostic scope."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from checks.peripherals import CORNERS, run
from checks.verify_models import verify
from sram_compiler.layout.freepdk45.rail_check import check_array
from sram_compiler.layout.freepdk45.reduce_rc import sha256
from sram_compiler.layout.freepdk45.verify_full import check_drc, check_lvs
from sram_compiler.layout.freepdk45.views import generate
from sram_compiler.views.characterize import MODEL

ROOT = Path(__file__).resolve().parents[1]
CLOCKS = ROOT/'docs/data/FAKERAM_CLOCKS_V2_3_2.json'


def bind(entry: dict, receipt: dict, meta: dict) -> None:
    shape = (meta['cell_type'], f"{meta['rows']}x{meta['cols']}", meta['column_mux'])
    if shape != (entry['cell'], entry['shape'], entry['mux_ratio']):
        raise ValueError('Wrong reference macro')
    for key in ('layout_sha256', 'dspf_sha256', 'source_deck_sha256'):
        if receipt[key] != entry['macro'][key]:
            raise ValueError(f'Published extraction differs on {key}')
    if receipt['source_sha256'] != entry['macro']['schematic_source_sha256']:
        raise ValueError('Wrong schematic')
    cases = entry['cases']
    if (not cases or len({c['case'] for c in cases}) != entry['passed'] or len(cases) != entry['passed']
            or sum(c['strict_passed'] for c in cases) != entry['strict_passed']
            or any(not c['passed'] or not c['checks'] or c['period_ns'] != entry['confirmed_period_ns']
                   for c in cases)):
        raise ValueError('Incomplete or mixed-clock evidence')


def package(entry: dict, pdk: Path, target: Path, level: str) -> None:
    layout = ROOT/entry['macro']['layout']
    checked = layout.with_name(layout.name+'_verify')
    receipt = json.loads((checked/'receipt.json').read_text())
    meta = json.loads((layout/'layout.json').read_text())
    bind(entry, receipt, meta)
    for case in entry['cases']:
        if sha256(ROOT/f"tran_models/models_{case['corner']}.spice") != case['model_sha256']:
            raise ValueError(f"Model changed for {case['case']}")
    rules = pdk/'ncsu_basekit/techfile/calibre'
    for name in ('calibreDRC.rul', 'calibreLVS.rul', 'calibrexRC.rul'):
        if sha256(rules/name) != receipt['rule_sha256'][name]:
            raise ValueError(f'PDK drift on {name}')
    drc, lvs = checked/'drc/summary', checked/'lvs.report'
    report = dict(level=level, rules=receipt['rule_sha256'], receipt_sha256=sha256(checked/'receipt.json'),
                  drc_rules=check_drc(drc.read_text(), (rules/'calibreDRC.rul').read_text(), meta['primary']),
                  lvs=check_lvs(lvs.read_text(), meta), calibre_sha256=receipt['calibre_sha256'],
                  array=check_array(layout/'full_macro.gds', meta), clocks_sha256=sha256(CLOCKS),
                  model_sha256=sha256(MODEL), clock_evidence=entry)
    target.mkdir(parents=True)
    views = target/'views'
    manifest = generate(layout, views, checked)
    anchor = manifest['characterization']['anchor']
    if any(anchor[key] != receipt[key] for key in ('layout_sha256', 'dspf_sha256')):
        raise ValueError('Liberty fit does not belong to this extraction')
    verify(views, [(manifest['macro'], manifest['depth'], manifest['width'])])
    report['verilog_addresses'] = manifest['depth']
    if level != 'physical':
        corners = ['TT'] if level == 'quick' else list(CORNERS)
        report['peripherals'] = run(layout, checked, target/'peripherals', corners)
        if not report['peripherals']['passed']:
            raise ValueError('Peripheral screen failed')
    report['views_sha256'] = sha256(views/'views.json')
    report['drc_sha256'], report['lvs_sha256'] = sha256(drc), sha256(lvs)
    with ZipFile(target/'reference.zip', 'x', ZIP_DEFLATED) as archive:
        archive.writestr('report.json', json.dumps(report, allow_nan=False, indent=2)+'\n')
        archive.write(drc, 'drc.summary')
        archive.write(lvs, 'lvs.report')
        for name in [*manifest['files'], 'views.json']:
            archive.write(views/name, name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--pdk-dir', required=True, type=Path)
    parser.add_argument('--level', choices=('physical', 'quick', 'corners'), default='physical')
    parser.add_argument('--macro', help='one published tag, for example 6T_32x32_m8')
    args = parser.parse_args()
    entries = {f"{e['cell']}_{e['shape']}_m{e['mux_ratio']}": e for e in json.loads(CLOCKS.read_text())['entries']}
    if args.macro and args.macro not in entries:
        parser.error('Unknown published macro')
    for name in ([args.macro] if args.macro else entries):
        package(entries[name], args.pdk_dir, args.output/name, args.level)
        print(name, args.level, flush=True)
