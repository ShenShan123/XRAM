"""Package only complete, clock-qualified SRAM views. Exclude raw tool logs and decks."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from checks.qualification import check_cases
from checks.reference import CLOCKS
from sram_compiler.layout.freepdk45.views import macro_name
from sram_compiler.views.characterize import MODEL


def write(output: ZipFile, name: str, data: bytes) -> None:
    # Keep the archive hash independent of packaging time and local permissions.
    member = ZipInfo(name)
    member.create_system = 3
    member.external_attr = 0o100644 << 16
    output.writestr(member, data, compress_type=ZIP_DEFLATED)


def copy_views(source: ZipFile, output: ZipFile, entry: dict, clocks: str, model: str) -> dict:
    if 'measured_bounds_ns' not in entry:
        raise ValueError('Missing confirmation measurements')
    check_cases(entry)
    rows, cols = map(int, entry['shape'].split('x'))
    mux = entry['mux_ratio']
    name = macro_name(entry['cell'], rows, cols, mux)
    manifest = source.read('views.json')
    views = json.loads(manifest)
    report = json.loads(source.read('report.json'))
    if len(set(source.namelist())) != len(source.namelist()):
        raise ValueError(f'{name}: ambiguous archive')
    if (report['clock_evidence'] != entry or report['clocks_sha256'] != clocks
            or report['model_sha256'] != model or report['views_sha256'] != sha256(manifest).hexdigest()
            or views['characterization']['model_sha256'] != model
            or (views['cell'], views['rows'], views['cols'], views['column_mux']) != (entry['cell'], rows, cols, mux)
            or views['macro'] != name or views['class_reference']['clock_ns'] != entry['confirmed_period_ns']
            or (views['depth'], views['width']) != (rows * mux, cols // mux)
            or any(views[k] != entry['macro'][k] for k in ('layout_sha256', 'dspf_sha256'))):
        raise ValueError(f'{name}: stale package or mismatched clock')
    libraries = [f'{name}_{pvt}.lib' for pvt in ('ss_0p90v_125c', 'tt_1p00v_25c', 'ff_1p10v_m40c')]
    expected = sorted(libraries + [name + ext for ext in ('.gds', '.lef', '.v', '.bb.v')])
    if sorted(views['files']) != expected or sorted(views['libs']) != sorted(libraries):
        raise ValueError(f'{name}: incomplete view set')
    for filename in expected:
        payload = source.read(filename)
        if not payload or sha256(payload).hexdigest() != views['files'][filename]:
            raise ValueError(f'{name}: changed {filename}')
        write(output, f'{name}/{filename}', payload)
    write(output, f'{name}/views.json', manifest)
    return dict(macro=name, depth=views['depth'], width=views['width'], period_ns=entry['confirmed_period_ns'],
                read_deadline_ns=entry['confirmed_deadline_ns'], checks=sum(c['checks'] for c in entry['cases']),
                cases=entry['passed'], strict_passed=entry['strict_passed'], views_sha256=report['views_sha256'])


def publish(packages: Path, destination: Path) -> None:
    records = CLOCKS.read_bytes()
    clocks, model = sha256(records).hexdigest(), sha256(MODEL.read_bytes()).hexdigest()
    index = {}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        path = Path(tmp) / 'views.zip'
        with ZipFile(path, 'x') as output:
            for entry in json.loads(records)['entries']:
                tag = f"{entry['cell']}_{entry['shape']}_m{entry['mux_ratio']}"
                if tag in index:
                    raise ValueError(f'Duplicate clock for {tag}')
                with ZipFile(packages / tag / 'reference.zip') as source:
                    index[tag] = copy_views(source, output, entry, clocks, model)
            if not index:
                raise ValueError('No qualified clocks')
            write(output, 'clocks.json', records)
            write(output, 'index.json', (json.dumps(index, allow_nan=False, indent=2) + '\n').encode())
        path.replace(destination)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packages', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    publish(args.packages, args.destination)
