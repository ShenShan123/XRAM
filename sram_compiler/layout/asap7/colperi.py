"""ASAP7 column periphery: one 2:1-mux column-pair slot and a bit-line slice (array + taps + bridge + slots).

Slot (two rows, pair frame; x grows towards the array):
  TAPCELL | SA + equalizer + INVxp33 pair + DFFLQNx3 (rd) | COLUMNMUX2 | WRITEDRIVER_SEL pair | PRECHARGE x2
The output stage (INVxp33 x2, DFFLQNx3) is SLVT by default (periph.OUT_FLAVOUR, stage 3d); the rest is RVT.
The slot's right edge meets the bit-line bridge (periph.make_bridge), which meets the array's tap edge column.
Global controls are M3 lines through every slot (PREB twice: precharge and SA equalizer, joined by the controller);
DIN and rd are M3 stubs per pair (the data path lifts them to M4 outside this module).

usage: python -m sram_compiler.layout.asap7.colperi --pdk-dir DIR --out DIR [--rows 32] [--pairs 2]
       [--wd-fingers 4] [--out-flavour R|L|SL] [--pex]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import periph as P
from .bitcell import EDGE_W, make_test_array, source_netlist
from .lib import CPP, Builder, import_cell, stdcell_gds

BRIDGE_W = 2 * CPP


def slot_geometry(wd_fingers: int = P.WD_FINGERS) -> tuple:
    """(SLOT_X, SLOT_W, SLOT_M3): cell origins, slot width and the M3 x of every slot net, slot frame."""
    wd_w, wd_m3 = P.wd_geometry(wd_fingers)[1:]
    x = dict(TAP=0.0, SA=108.0, MUX=108.0 + P.SA_X0 + P.SA_W)
    x['WD'] = x['MUX'] + P.MUX_W
    x['PRE'] = x['WD'] + wd_w
    sa = x['SA'] + P.SA_X0
    m3 = dict(SAEN=sa + P.SA_M3['SAEN'], ISO=sa + P.SA_M3['ISO'], PREB_SA=sa + P.SA_M3['PREB'],
              RD=x['SA'] + P.RD_M3, SEL0=x['WD'] + wd_m3['SEL0'], SEL1=x['WD'] + wd_m3['SEL1'],
              WEN=x['WD'] + wd_m3['WEN'], DIN=x['WD'] + wd_m3['DIN'], PREB=x['PRE'] + P.PRE_M3)
    return x, x['PRE'] + 5 * CPP, m3


SLOT_X, SLOT_W, SLOT_M3 = slot_geometry()
LIBCELLS = ('TAPCELL', 'INVx1', 'INVx2', 'NAND2x1', 'DECAPx10')
OUT_CELLS = ('INVxp33', 'DFFLQNx3')       # output stage, Vt flavour `out_flavour` (R, L or SL; P.OUT_FLAVOUR)


def make_slot(ly, gds, name: str = 'ASAP7_COLSLOT', wd_fingers: int = P.WD_FINGERS,
              out_flavour: str = P.OUT_FLAVOUR) -> Builder:
    sx = slot_geometry(wd_fingers)[0]
    tap = import_cell(ly, gds, 'TAPCELL_ASAP7_75t_R')
    sa = P.make_sa_pair(ly, gds, out_flavour=out_flavour)
    mux = P.make_mux(ly)
    wd = P.make_wd_pair(ly, gds, fingers=wd_fingers)
    pre = P.make_precharge(ly)
    b = Builder(ly, name)
    b.place(tap, sx['TAP'], 0)
    b.place(tap, sx['TAP'], 2 * P.ROW_H, my=True)
    b.place(sa, sx['SA'], 0)
    b.place(mux, sx['MUX'], 0)
    b.place(wd, sx['WD'], 0)
    b.place(pre, sx['PRE'], 0)
    b.place(pre, sx['PRE'], 2 * P.ROW_H, my=True)
    return b


def slot_netlist(name: str = 'ASAP7_COLSLOT', wd_fingers: int = P.WD_FINGERS,
                 out_flavour: str = P.OUT_FLAVOUR) -> str:
    """CDL of make_slot (library cells by subcircuit name; fingers written as drawn)."""
    n1, p1 = 'nmos_rvt w=27n l=20n nfin=1', 'pmos_rvt w=27n l=20n nfin=1'
    n2, p2 = 'nmos_rvt w=54n l=20n nfin=2', 'pmos_rvt w=54n l=20n nfin=2'
    p6 = 'pmos_rvt w=162n l=20n nfin=6'
    L = [f'.SUBCKT {name} BL0 BLB0 BL1 BLB1 DIN RD WEN SEL0 SEL1 SAEN ISO PREB VDD VSS']
    # sense amplifier halves: row A (Q side, with the equalizer) and row B (QB side)
    for t, out, gin, inn, eq in (('A', 'Q', 'QB', 'SA_IN', True), ('B', 'QB', 'Q', 'SA_INB', False)):
        L += [f'M7{t}a VSS SAEN N1 VSS {n2}', f'M7{t}b N1 SAEN VSS VSS {n2}']
        for k, (a, c) in enumerate((('N1', out), (out, 'N1'), ('N1', out), (out, 'N1'))):
            L.append(f'M1{t}{k} {a} {gin} {c} VSS {n2}')
        L += [f'M2{t}a {out} {gin} VDD VDD {p2}', f'M2{t}b VDD {gin} {out} VDD {p2}',
              f'M5{t}a {out} ISO {inn} VDD {p2}', f'M5{t}b {inn} ISO {out} VDD {p2}',
              f'M5{t}c {out} ISO {inn} VDD {p2}']
        if eq:
            L.append(f'M8{t} {gin} PREB {out} VDD {p2}')
    L += [f'XINVQ Q VDD VSS DQ INVxp33_ASAP7_75t_{out_flavour}',
          f'XINVQB QB VDD VSS DQB INVxp33_ASAP7_75t_{out_flavour}',
          f'XDFF SAEN DQ RD VDD VSS DFFLQNx3_ASAP7_75t_{out_flavour}', 'XDEC VDD VSS DECAPx10_ASAP7_75t_R']
    for c in (0, 1):
        sel = f'SEL{c}'
        # column mux
        L += [f'MSIN{c} SELB{c} {sel} VSS VSS {n1}', f'MSIP{c} SELB{c} {sel} VDD VDD {p1}',
              f'MTNB{c} BL{c} {sel} SA_IN VSS {n2}', f'MTPB{c} BL{c} SELB{c} SA_IN VDD {p2}',
              f'MTNBB{c} BLB{c} {sel} SA_INB VSS {n2}', f'MTPBB{c} BLB{c} SELB{c} SA_INB VDD {p2}']
        # write driver
        L += [f'XNAND{c} {sel} WEN VDD VSS ENB{c} {P.WD_CELLS["NAND"]}',
              f'XINVE{c} ENB{c} VDD VSS ENL{c} {P.WD_CELLS["INVE"]}',
              f'XINVD{c} DIN VDD VSS DINB{c} {P.WD_CELLS["INVD"]}']
        for tag, out, d in (('L', f'BL{c}', f'DINB{c}'), ('R', f'BLB{c}', 'DIN')):
            for f in 'abcd'[:wd_fingers]:
                i1, i2 = f'i1{tag}{c}{f}', f'i2{tag}{c}{f}'
                L += [f'MWP{tag}{c}{f}1 {i1} {d} VDD VDD {p2}', f'MWP{tag}{c}{f}2 {out} ENB{c} {i1} VDD {p2}',
                      f'MWN{tag}{c}{f}1 {i2} {d} VSS VSS {n2}', f'MWN{tag}{c}{f}2 {out} ENL{c} {i2} VSS {n2}']
        # precharge
        L += [f'MPA{c} BL{c} PREB VDD VDD {p6}', f'MPB{c} BLB{c} PREB VDD VDD {p6}',
              f'MPE{c} BL{c} PREB BLB{c} VDD {p6}']
    L.append('.ENDS')
    return '\n'.join(L) + '\n'


def build_slice(pdk: Path, out: Path, rows: int, pairs: int, name: str | None = None,
                wd_fingers: int = P.WD_FINGERS, out_flavour: str = P.OUT_FLAVOUR):
    """rows word lines x 2*pairs columns of 122 cells, tap edges, bridges and slots; writes GDS + CDL and
    returns (gds, cdl, top)."""
    ny = 2 * pairs
    top_name = name or f'ASAP7_SLICE_{rows}x{ny}'
    SLOT_X, SLOT_W, SLOT_M3 = slot_geometry(wd_fingers)
    ly, top = make_test_array(rows, ny, name=top_name)
    gds = stdcell_gds(pdk)
    slot = make_slot(ly, gds, wd_fingers=wd_fingers, out_flavour=out_flavour)
    br = P.make_bridge(ly, BRIDGE_W, EDGE_W)
    x_slot = -EDGE_W - BRIDGE_W - SLOT_W
    for p in range(pairs):
        top.place(br, 0, 2 * P.ROW_H * p)
        top.place(slot, x_slot, 2 * P.ROW_H * p + P.ROW_OFFSET)
    for k in range(-2, 10 * ny + 3):                       # one grating, flush with the array's
        y = 27.0 * k
        top.rect('fin', x_slot, y - 3.5, -EDGE_W, y + 3.5)
    # labels: supplies on every slot rail, global M3 lines once, per-pair data
    for r in range(ny + 1):
        top.label('m1_pin', 'VSS' if r % 2 == 0 else 'VDD', x_slot + 20, P.ROW_H * r + P.ROW_OFFSET)
    ymid = P.ROW_H + P.ROW_OFFSET
    for net in ('SAEN', 'ISO', 'SEL0', 'SEL1', 'WEN'):
        top.label('m3_pin', net, x_slot + SLOT_M3[net], ymid)
    for net in ('PREB', 'PREB_SA'):
        top.label('m3_pin', 'PREB', x_slot + SLOT_M3[net], ymid)
    for p in range(pairs):
        y0 = 2 * P.ROW_H * p + P.ROW_OFFSET
        top.label('m3_pin', f'DIN{p}', x_slot + SLOT_M3['DIN'], y0 + P.ROW_H)
        top.label('m3_pin', f'RD{p}', x_slot + SLOT_M3['RD'], y0 + P._c(P.T1))
    out.mkdir(parents=True, exist_ok=True)
    gpath = out / f'{top_name}.gds'
    ly.write(str(gpath))
    cpath = out / f'{top_name}.cdl'
    cpath.write_text(slice_netlist(pdk, rows, pairs, top_name, wd_fingers, out_flavour))
    return gpath, cpath, top_name


def library_cdl(pdk: Path, out_flavour: str = P.OUT_FLAVOUR) -> str:
    """The LVS CDL subcircuits of the library cells the slot uses (verbatim)."""
    import re
    out = []
    for flavour, cells in (('R', LIBCELLS), (out_flavour, OUT_CELLS)):
        path = stdcell_gds(pdk).parents[1] / 'CDL' / 'LVS' / f'asap7sc7p5t_28_{flavour}.cdl'
        text = path.read_text()
        for c in cells:
            m = re.search(rf'^\.SUBCKT {c}_ASAP7_75t_{flavour} .*?^\.ENDS\s*$', text, re.M | re.S)
            if m:
                out.append(m.group(0))
    return '\n'.join(out) + '\n'


def slice_netlist(pdk: Path, rows: int, pairs: int, top_name: str, wd_fingers: int = P.WD_FINGERS,
                  out_flavour: str = P.OUT_FLAVOUR) -> str:
    ny = 2 * pairs
    ports = ' '.join([f'BL{i} BLB{i}' for i in range(ny)] + [f'WL{i}' for i in range(rows)]
                     + [f'DIN{p} RD{p}' for p in range(pairs)]
                     + ['WEN', 'SEL0', 'SEL1', 'SAEN', 'ISO', 'PREB', 'VDD', 'VSS'])
    arr_ports = ' '.join([f'BL{i} BLB{i}' for i in range(ny)] + [f'WL{i}' for i in range(rows)] + ['VDD', 'VSS'])
    L = [library_cdl(pdk, out_flavour), source_netlist(rows, ny, 'ARR'),
         slot_netlist(wd_fingers=wd_fingers, out_flavour=out_flavour),
         f'.SUBCKT {top_name} {ports}',
         f'XARR {arr_ports} ARR']
    for p in range(pairs):
        c0, c1 = 2 * p, 2 * p + 1
        L.append(f'XSLOT{p} BL{c0} BLB{c0} BL{c1} BLB{c1} DIN{p} RD{p} WEN SEL0 SEL1 SAEN ISO PREB VDD VSS '
                 'ASAP7_COLSLOT')
    L.append('.ENDS')
    return '\n'.join(L) + '\n'


def main():
    from . import verify
    ap = argparse.ArgumentParser()
    ap.add_argument('--pdk-dir', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--rows', type=int, default=32)
    ap.add_argument('--pairs', type=int, default=2)
    ap.add_argument('--wd-fingers', type=int, default=P.WD_FINGERS, help='write-driver fingers per stack device')
    ap.add_argument('--out-flavour', default=P.OUT_FLAVOUR, choices=('R', 'L', 'SL'),
                    help='Vt flavour of the output stage (INVxp33 x2, DFFLQNx3)')
    ap.add_argument('--pex', action='store_true')
    a = ap.parse_args()
    pdk, out = a.pdk_dir.resolve(), a.out.resolve()
    gds, cdl, top = build_slice(pdk, out, a.rows, a.pairs, wd_fingers=a.wd_fingers, out_flavour=a.out_flavour)
    res = dict(drc=verify.drc(gds, top, out / 'drc', pdk, flat=True),
               lvs=verify.lvs(gds, top, cdl, out / 'lvs', pdk, virtual_connect=('VDD', 'VSS', 'PREB')))
    if a.pex:
        res['pex'] = verify.pex(gds, top, cdl, out / 'pex', pdk, virtual_connect=('VDD', 'VSS', 'PREB'))
    keys = ('total', 'violations', 'verdict', 'netlist')
    print(json.dumps({k: {kk: v.get(kk) for kk in keys} for k, v in res.items()}, indent=1))


if __name__ == '__main__':
    main()
