"""Generate FakeRAM2.0-format views of a verified FakeRAM-interface macro (V2.3.1).

    python main_sram.py layout views --layout-dir L [--verify-dir V] --output-dir O
                                     [--name N] [--model M] [--pvt P ...]

Writes <name>.gds (the macro GDS with its top cell renamed), <name>.lef,
<name>.v / <name>.bb.v and one <name>_<pvt>.lib per characterized PVT, plus
views.json (sources, hashes, class reference, which PVTs and whether the
size was measured or scaled). Pin capacitances are the extracted net
capacitance (DSPF) plus 1 fF per um of connected gate width.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

import klayout.db as db

ROOT = Path(__file__).resolve().parents[3]
GATE_F_PER_UM = 1.0e-15
CELL_TYPES = {'6T': 'SRAM_6T_CELL', '10T': 'SRAM_10T_CELL'}


def macro_name(cell: str, rows: int, cols: int, mux: int = 2) -> str:
    """FakeRAM-style <prefix>_<depth>x<width> (N:1 mux: depth = N rows, width = cols / N).

    N > 2 appends m<N>: a 4:1 64x128 and a 2:1 128x64 macro are both 256x32.
    """
    return f'openyield_sram{cell.lower()}_{mux * rows}x{cols // mux}' + (f'm{mux}' if mux > 2 else '')


def class_reference(cell: str, rows: int, cols: int, lookup: Path | None = None, mux: int = 2) -> dict:
    """The FakeRAM timing block's budgets (reference PVT) for this macro: its
    exact anchor, else the joint class of its row and column classes, as the
    compiler resolves the macro's clock (sizing.timing.resolve_timing)."""
    from sram_compiler.sizing.timing import (
        _completion_time, _within, fakeram_block, fakeram_envelope, load_timing_lookup, require_envelope,
    )
    table = load_timing_lookup(str(lookup or ROOT / 'sram_compiler/sizing/layout_timing_lookup.json'))
    name = fakeram_block(CELL_TYPES[cell], mux)
    block = table.get(name)
    if block is None:
        raise ValueError(f'No {name} timing block: no FakeRAM clock for {cell} at {mux}:1')
    require_envelope(rows, cols, fakeram_envelope(table, name))
    shape = f'{rows}x{cols}'
    if shape in block.get('exact_shapes', []):
        entry = block['anchors'][shape]
        return dict(access_ps=entry['access_ps'], cycle_ps=entry['cycle_ps'], margin=block['margin'],
                    clock_ns=round(_completion_time(entry['cycle_ps'], block['margin']) * 1e9, 3),
                    size_class=f'exact {shape}', evidence='postlayout')
    if not _within(block, rows, cols):
        raise ValueError(f'No FakeRAM {cell} clock covers {shape}')
    row = min(e['max_rows'] for e in block['row_classes'] if e['max_rows'] >= rows)
    col = min(e['max_cols'] for e in block['column_classes'] if e['max_cols'] >= cols)
    entry = next(e for e in block['joint_classes'] if (e['max_rows'], e['max_cols']) == (row, col))
    return dict(access_ps=entry['access_ps'], cycle_ps=entry['cycle_ps'], margin=block['margin'],
                clock_ns=round(_completion_time(entry['cycle_ps'], block['margin']) * 1e9, 3),
                size_class=f'rows<={row}/cols<={col}', evidence=entry.get('evidence_status', 'postlayout'))


def pin_capacitance(verify: Path, ports: list[str]) -> dict[str, float]:
    """pF per pin group (worst bit): the extracted net capacitance plus the
    gate width of every device whose gate sits on the net (DSPF)."""
    wires: dict[str, float] = {}
    on_gate: dict[str, list[str]] = {}
    widths: dict[str, float] = {}
    net, device = None, None
    with (verify / 'xrc' / 'full_macro.dspf').open() as stream:
        for line in stream:
            if line.startswith('*|NET '):
                _, net, cap = line.split()[:3]
                net = net.upper()
                wires[net] = float(cap)
                on_gate[net] = []
            elif line.startswith('*|I (') and net is not None:
                pin = line[5:].split()[0]
                if pin.lower().endswith(':g'):
                    on_gate[net].append(pin[:-2])
            elif line[:1] in 'Mm':
                device = line.split()[0][1:]
                if 'W=' in line:
                    widths[device] = float(re.search(r'W=(\S+)', line)[1])
            elif line.startswith('+') and device is not None and 'W=' in line and device not in widths:
                widths[device] = float(re.search(r'W=(\S+)', line)[1])
    group: dict[str, float] = {}
    for port in ports:
        base = port.split('[')[0]
        gate_um = sum(widths.get(d, 0.) for d in on_gate.get(port.upper(), [])) * 1e6
        cap = wires.get(port.upper(), 0.) + gate_um * GATE_F_PER_UM
        group[base] = max(group.get(base, 0.), cap * 1e12)
    return group


def write_gds(layout_dir: Path, output: Path, name: str) -> None:
    ly = db.Layout()
    ly.read(str(layout_dir / 'full_macro.gds'))
    top = ly.top_cell()
    if ly.cell(name) is not None and ly.cell(name).cell_index() != top.cell_index():
        raise ValueError(f'{name} already names another cell in the macro GDS')
    top.name = name
    ly.write(str(output))


def generate(layout_dir: Path, output: Path, verify: Path | None = None, name: str | None = None,
             model_path: Path | None = None, pvts: list[str] | None = None) -> dict:
    from sram_compiler.views.characterize import load_model, pvt_view
    from sram_compiler.views.lef import write_lef
    from sram_compiler.views.liberty import write_lib
    from sram_compiler.views.verilog import write_verilog
    layout_dir = Path(layout_dir)
    verify = Path(verify) if verify else layout_dir.with_name(layout_dir.name + '_verify')
    meta = json.loads((layout_dir / 'layout.json').read_text())
    receipt = json.loads((verify / 'receipt.json').read_text())
    if receipt.get('status') != 'extracted' or receipt.get('lvs') != 'CORRECT' or receipt.get('drc_violations') != 0:
        raise ValueError('Views need a DRC-clean, LVS-correct, extracted macro')
    rows, cols, cell = meta['rows'], meta['cols'], meta.get('cell_type', '6T')
    ports = sorted({r['port'] for r in meta['macro_pins']} - {'VDD', 'VSS'})
    if not {'clk', 'ce_in', 'we_in'} <= set(ports) or not any(p.startswith('rd_out[') for p in ports):
        raise ValueError('Views follow the FakeRAM interface; build the macro with sizing.interface: fakeram')
    mux = meta.get('column_mux', 2)
    name = name or macro_name(cell, rows, cols, mux)
    width, depth = cols // mux, mux * rows
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    write_gds(layout_dir, output / f'{name}.gds', name)
    directions = {p: ('OUTPUT' if p.startswith('rd_out') else 'INPUT') for p in ports}
    lef = write_lef(layout_dir, output / f'{name}.lef', name, width_bits=width, depth=depth,
                    signal_directions=directions)
    addr_width = sum(1 for p in ports if p.startswith('addr_in['))
    write_verilog(output, name, width, depth, addr_width)
    model = load_model(model_path)
    reference = class_reference(cell, rows, cols, mux=mux)
    caps = pin_capacitance(verify, ports)
    written = []
    for pvt in pvts or sorted(model['cells'][cell]['pvts']):
        view = pvt_view(model, cell, pvt, rows, cols, reference, caps, meta['macro_area_um2'], name, mux=mux)
        view['addr_width'] = addr_width
        path = write_lib(output / f'{name}_{pvt}.lib', view)
        written.append(path.name)
    digest = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    manifest = dict(macro=name, cell=cell, rows=rows, cols=cols, column_mux=mux, width=width, depth=depth,
                    layout_sha256=meta.get('layout_sha256'), dspf_sha256=receipt.get('dspf_sha256'),
                    class_reference=reference, pin_capacitance_pf=caps, lef=lef, libs=written,
                    characterization=dict(model_sha256=digest(model_path or ROOT / 'sram_compiler/views/liberty_characterization.json'),
                                          anchor=model['cells'][cell]['anchor'],
                                          scaling=model['cells'][cell]['scaling']),
                    files={p.name: digest(p) for p in sorted(output.iterdir()) if p.is_file() and p.name != 'views.json'})
    (output / 'views.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(prog='main_sram.py layout views', description=__doc__.splitlines()[0])
    parser.add_argument('--layout-dir', required=True, type=Path)
    parser.add_argument('--verify-dir', type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    parser.add_argument('--name')
    parser.add_argument('--model', type=Path)
    parser.add_argument('--pvt', action='append')
    args = parser.parse_args()
    manifest = generate(args.layout_dir, args.output_dir, args.verify_dir, args.name, args.model, args.pvt)
    print(manifest['macro'], len(manifest['libs']), 'libs', args.output_dir)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
