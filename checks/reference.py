"""Rebuild a reference package from one published extraction, preserving diagnostic scope."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

from checks.peripherals import CORNERS, run
from checks.qualification import PROTOCOL, check_cases, read_case, verified_run
from checks.verify_models import verify
from sram_compiler.layout.freepdk45.rail_check import check_array
from sram_compiler.layout.freepdk45.reduce_rc import sha256
from sram_compiler.layout.freepdk45.verify_full import check_drc, check_lvs
from sram_compiler.layout.freepdk45.views import class_reference, generate
from sram_compiler.sizing.timing import _completion_time
from sram_compiler.views.characterize import MODEL, anchor_for, load_model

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
    check_cases(entry)
    clock = class_reference(meta['cell_type'], meta['rows'], meta['cols'], mux=meta['column_mux'])
    deadline = round(_completion_time(clock['access_ps'], clock['margin']) * 1e9, 3)
    if (clock['clock_ns'], deadline) != (entry['confirmed_period_ns'], entry['confirmed_deadline_ns']):
        raise ValueError('Timing lookup differs from the confirmed period or deadline')


def package(entry: dict, pdk: Path, target: Path, level: str) -> None:
    layout = ROOT/entry['macro']['layout']
    checked = layout.with_name(layout.name+'_verify')
    receipt = json.loads((checked/'receipt.json').read_text())
    meta = json.loads((layout/'layout.json').read_text())
    bind(entry, receipt, meta)
    model = load_model()
    fit = anchor_for(model, meta['cell_type'], meta['rows'], meta['cols'], meta['column_mux'])
    if (any(fit['anchor'][key] != receipt[key] for key in ('layout_sha256', 'dspf_sha256'))
            or fit['pvts'].keys() != fit['measurements'].keys() or fit['pvts'].keys() != model['dff'].keys()):
        raise ValueError('Incomplete characterization or wrong extraction')
    if sha256(ROOT/entry['source']/'deck.sp') != receipt['source_deck_sha256']:
        raise ValueError('Source deck changed since extraction')
    policy = json.loads(CLOCKS.read_text())
    if policy['protocol_sha256'] != sha256(PROTOCOL):
        raise ValueError('Clock protocol changed since confirmation')
    for pvt, sample in fit['measurements'].items():
        directory = ROOT/entry['characterization']/pvt
        _, result = verified_run(directory, receipt, policy, entry['drivers_sha256'])
        measured = result['metadata']
        if (result['checks'] != sample['checks'] or result['strict']['passed'] != sample['strict_passed']
                or measured['model_sha256'] != sample['model_sha256']
                or measured['solver']['hspice_deck_sha256'] != sample['translated_deck_sha256']
                or sha256(directory/'char.json') != sample['char_sha256']
                or measured['characterization']['loads_pf'] != fit['loads_pf']):
            raise ValueError(f'{directory}: stale or mismatched loaded measurement')
    for case in entry['cases']:
        directory = ROOT/entry['evidence']/case['case']
        stimulus = json.loads((directory/'case.json').read_text())
        if read_case(directory, stimulus, receipt, policy, entry['drivers_sha256']) != case:
            raise ValueError(f"Stale clock evidence for {case['case']}")
    rules = pdk/'ncsu_basekit/techfile/calibre'
    for name in ('calibreDRC.rul', 'calibreLVS.rul', 'calibrexRC.rul'):
        if sha256(rules/name) != receipt['rule_sha256'][name]:
            raise ValueError(f'PDK drift on {name}')
    drc, lvs = checked/'drc/summary', checked/'lvs.report'
    if sha256(drc) != entry['macro']['drc_sha256'] or sha256(lvs) != entry['macro']['lvs_sha256']:
        raise ValueError('Physical verification reports differ from the clock evidence')
    report = dict(level=level, rules=receipt['rule_sha256'], receipt_sha256=sha256(checked/'receipt.json'),
                  drc_rules=check_drc(drc.read_text(), (rules/'calibreDRC.rul').read_text(), meta['primary']),
                  lvs=check_lvs(lvs.read_text(), meta), calibre_sha256=receipt['calibre_sha256'],
                  array=check_array(layout/'full_macro.gds', meta), clocks_sha256=sha256(CLOCKS),
                  model_sha256=sha256(MODEL), clock_evidence=entry)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise FileExistsError(target)
    with TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / 'package'
        stage.mkdir()
        views = stage/'views'
        manifest = generate(layout, views, checked)
        verify(views, [(manifest['macro'], manifest['depth'], manifest['width'])])
        report['verilog_addresses'] = manifest['depth']
        if level != 'physical':
            corners = ['TT'] if level == 'quick' else list(CORNERS)
            report['peripherals'] = run(layout, checked, stage/'peripherals', corners)
            if not report['peripherals']['passed']:
                failed = {pvt: result['failures'] for pvt, result in report['peripherals']['corners'].items()
                          if not result['passed']}
                raise ValueError(f"{manifest['macro']}: peripheral failures {failed}")
        report['views_sha256'] = sha256(views/'views.json')
        report['drc_sha256'], report['lvs_sha256'] = sha256(drc), sha256(lvs)
        with ZipFile(stage/'reference.zip', 'x', ZIP_DEFLATED) as archive:
            archive.writestr('report.json', json.dumps(report, allow_nan=False, indent=2)+'\n')
            archive.write(drc, 'drc.summary')
            archive.write(lvs, 'lvs.report')
            for name in [*manifest['files'], 'views.json']:
                archive.write(views/name, name)
        stage.rename(target)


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
