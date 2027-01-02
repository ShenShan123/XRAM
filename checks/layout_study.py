"""Check folded column groups and bound track reuse on routed compact macros."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

import klayout.db as db

from sram_compiler.layout.freepdk45.compact_slots import JOIN_Y, SENSE
from sram_compiler.layout.freepdk45.export import parse_file
from sram_compiler.layout.freepdk45.lib import LAYERS, u
from sram_compiler.layout.freepdk45.rail_check import require_metal
from sram_compiler.layout.freepdk45.reduce_rc import sha256
from sram_compiler.layout.freepdk45.technology import MINW, SPACE


def pack(spans: list[tuple[float, float, str]], clearance: float) -> dict[str, int]:
    """Minimum track assignment for intervals alone. Pin and via constraints remain fixed in GDS."""
    ends: list[float] = []
    tracks = {}
    for left, right, net in sorted(spans):
        if right <= left or net in tracks:
            raise ValueError(f'Invalid routing span for {net}')
        slot = next((i for i, end in enumerate(ends) if left >= end + clearance), len(ends))
        if slot == len(ends):
            ends.append(right)
        else:
            ends[slot] = right
        tracks[net] = slot
    return tracks


def read_layout(folder: Path) -> tuple[dict, db.Layout]:
    meta = json.loads((folder/'layout.json').read_text())
    for key, file in [('layout_sha256', 'full_macro.gds'), ('source_sha256', 'source.sp')]:
        if sha256(folder/file) != meta[key]:
            raise ValueError(f'Stale layout artifact {file}')
    ly = db.Layout()
    ly.read(str(folder/'full_macro.gds'))
    if ly.top_cell().name != meta['primary']:
        raise ValueError('Wrong GDS primary')
    return meta, ly


def same_arrays(before: db.Layout, after: db.Layout) -> int:
    def arrays(ly: db.Layout) -> dict:
        cells = (ly.cell(i) for i in ly.top_cell().called_cells())
        return {c.name: c for c in cells if c.name.startswith(('COMPACT_CORE_', 'ARRAY_10T_'))}
    left, right = arrays(before), arrays(after)
    if not left or left.keys() != right.keys():
        raise ValueError('Array master inventory changed')
    # LayoutDiff compares the whole layer table, including unused upper controller metals.
    for layer in before.layer_infos() + after.layer_infos():
        before.layer(layer)
        after.layer(layer)
    for name in left:
        if not db.LayoutDiff().compare(left[name], right[name], db.LayoutDiff.Silent):
            raise ValueError(f'Changed array geometry in {name}')
    return len(left)


def study(layout: Path, baseline: Path | None = None) -> dict:
    meta, ly = read_layout(layout)
    bank = layout.with_name(layout.name + '_parts')/'bank'
    bm, bly = read_layout(bank)
    if bm['layout_sha256'] not in meta['source_artifacts'].values():
        raise ValueError('Layout embeds a different bank')
    halves = same_arrays(bly, ly)
    if baseline:
        old, original = read_layout(baseline)
        if old['source_sha256'] != meta['source_sha256']:
            raise ValueError('Candidate changed source connectivity or device sizes')
        same_arrays(original, ly)
    mux, bits = meta['column_mux'], meta['cols']//meta['column_mux']
    if mux not in (4, 8):
        raise ValueError('The join study requires a 4:1 or 8:1 macro')
    places = defaultdict(list)
    for cell in bm['placements']:
        places[cell['instance']].append(cell)
    # Pair the sense receivers by electrical input nets, independent of instance order.
    inst = {t[0]: t[1:-1] for t in parse_file(bank/'source.sp').children[bm['primary']].lines}
    amps = {tuple(p[4:6]): name for name, p in inst.items() if name.startswith('XSENSEAMP_')}
    if len(amps) != bits:
        raise ValueError('Missing or shared differential receiver')
    spans = []
    tracks = set()
    joins = db.Region()
    for bit in range(bits):
        name = f'XCOLUMNMUX{mux}_{bit}'
        pins = inst[name]
        amp = amps.pop(tuple(pins[2:4]))
        slots = sorted(places[name], key=lambda s: s['x_nm'])
        if len(slots) != mux//2 or places[amp][0]['x_nm'] != slots[0]['x_nm']:
            raise ValueError(f'{name} is separated from its amplifier')
        for j in range(mux):
            c = bit*mux+j
            pair = [pins[4+mux+j], pins[4+2*mux+j]]
            if (inst[f'XWRITEDRIVER_SEL_{c}'][-2:] != pair or inst[f'XPRECHARGE_{c}'][-2:] != pair
                    or inst[f'XDIN_BUF_{c}'][2] != f'DIN_dff{bit}'
                    or any(places[f'{role}_{c}'][0]['x_nm'] != slots[j//2]['x_nm']
                           for role in ('XWRITEDRIVER_SEL', 'XPRECHARGE', 'XDIN_BUF'))):
                raise ValueError(f'Column {c} left its read/write group')
        for pin, net in zip(('SA_IN', 'SA_INB'), pins[2:4]):
            lo, hi = (s['x_nm'] + SENSE[pin] for s in (slots[0], slots[-1]))
            y = slots[0]['y_nm'] + JOIN_Y[pin]
            tracks.add(y)
            spans.append((lo, hi, net))
            half = MINW['m2']/2
            joins.insert(db.Box(u(lo), u(y-half), u(hi), u(y+half)))
    # M2 endpoints have 140 nm via pads. Preserve edge clearance between unrelated nets.
    assignment = pack(spans, 140. + SPACE['m2'])
    require_metal('mux joins', joins, db.Region(bly.top_cell().shapes(bly.layer(*LAYERS['m2']))))
    paths: dict[str, db.Region] = defaultdict(db.Region)
    length = 0.
    for name, layer, start, end in meta['local_paths']:
        if layer == 'via' or not name.startswith(('RETURN_', 'A_dff', 'SA_Q')):
            continue
        x, y = start
        xx, yy = end
        half = MINW[layer]/2
        paths[layer].insert(db.Box(u(min(x, xx)-half), u(min(y, yy)-half),
                                   u(max(x, xx)+half), u(max(y, yy)+half)))
        length += abs(x-xx)+abs(y-yy)
    for layer, expected in paths.items():
        require_metal(layer, expected, db.Region(ly.top_cell().shapes(ly.layer(*LAYERS[layer]))))
    x, y, xx, yy = meta['controller_block_nm']
    return dict(layout_sha256=meta['layout_sha256'], array_masters=halves, macro_area_um2=meta['macro_area_um2'],
                controller_um=[(xx-x)/1000, (yy-y)/1000], register_gap_nm=meta['register_gap_nm'],
                decoder_pad_nm=meta['decoder_pad_nm'], groups=bits, mux_spans=len(spans),
                routed_m2_tracks=len(tracks), interval_minimum=len(set(assignment.values())),
                return_decoder_sense_um=length/1000,
                area_delta_um2=meta['macro_area_um2']-old['macro_area_um2'] if baseline else None)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layout', type=Path)
    parser.add_argument('--baseline', type=Path)
    args = parser.parse_args()
    print(json.dumps(study(args.layout, args.baseline), indent=2))
