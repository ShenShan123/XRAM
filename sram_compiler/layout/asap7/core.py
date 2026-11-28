"""ASAP7 32 x 32 core block (stage 5): array, column slots, row decoder with the replica word-line slot, replica
row, replica precharge, and the control-line risers the controller rows connect to.

Array frame (bitcell.py): word line k is the M2 line at x = 108 k + 54 (gates / word lines along y), bit row i
occupies y = 270 i .. 270 (i + 1) (bit lines along x). Around it:
  left   (x < -162)      16 column slots (colperi.make_slot) in pair rows, the bit-line bridge, the tap edge
  bottom (y < -67.5)     the driver strip (33 slots: 32 word lines + RWL) and the decoder rows (rowperi)
  top    (y > 8707.5)    the replica row (replica.py) with its end cells, a filler and the replica precharge cell
                         at its left end (RBL jogs from the low M2 track to the precharge's BL track inside the
                         filler), and the control-line risers: every slot M3 control line (PREB x2, SAEN, ISO,
                         WEN, SEL0, SEL1), the replica precharge PREB and the RWL far tap continue upward on M3
                         to CTRL_Y, where the controller rows (stage 5b) take them.
Ports (CDL): WLEN, A0..A4 (decoder), DIN0..15, RD0..15, WEN, SEL0, SEL1, SAEN, ISO, PREB, RBL, RWL, VDD, VSS.
"""
from __future__ import annotations

from pathlib import Path

from . import periph as P
from . import replica, rowperi
from .bitcell import EDGE_W, make_test_array, source_netlist
from .colperi import BRIDGE_W, library_cdl, make_slot, slot_geometry, slot_netlist
from .lib import CPP, FIN_PITCH, FIN_W, Builder, stdcell_gds

N, NY, PAIRS = 32, 32, 16
CTRL_GAP = 2 * P.ROW_H          # free rows between the replica row and the controller rows


def build_core(pdk: Path, out: Path, k_active: int = 4, name: str = 'ASAP7_CORE_32x32') -> dict:
    ly, top = make_test_array(N, NY, name=name)
    gds = stdcell_gds(pdk)
    ah = P.ROW_H * NY
    # ---- column slots (as colperi.build_slice)
    SLOT_X, SLOT_W, SLOT_M3 = slot_geometry()
    slot = make_slot(ly, gds)
    br = P.make_bridge(ly, BRIDGE_W, EDGE_W)
    x_slot = -EDGE_W - BRIDGE_W - SLOT_W
    for p in range(PAIRS):
        top.place(br, 0, 2 * P.ROW_H * p)
        top.place(slot, x_slot, 2 * P.ROW_H * p + P.ROW_OFFSET)
    for k in range(-2, 10 * NY + 3):
        y = 27.0 * k
        top.rect('fin', x_slot, y - 3.5, -EDGE_W, y + 3.5)
    for r in range(NY + 1):
        top.label('m1_pin', 'VSS' if r % 2 == 0 else 'VDD', x_slot + 20, P.ROW_H * r + P.ROW_OFFSET)
    for p in range(PAIRS):
        y0 = 2 * P.ROW_H * p + P.ROW_OFFSET
        top.label('m3_pin', f'DIN{p}', x_slot + SLOT_M3['DIN'], y0 + P.ROW_H)
        top.label('m3_pin', f'RD{p}', x_slot + SLOT_M3['RD'], y0 + P._c(P.T1))
    # ---- decoder and driver strip with the replica word-line slot
    strip = rowperi.place_strip(top, ly, N, 2, replica=True)
    dec = rowperi.make_decoder(top, ly, gds, pdk, N, strip, replica=True)
    # the decoder rows reach left under the slot column: fill the gate lines between D0's top and the slots
    y_d0_top = strip['y0'] + 5.0
    j = 0
    while dec['x_min'] + 27.0 + CPP * j < -EDGE_W:
        xg = dec['x_min'] + 27.0 + CPP * j
        top.rect('gate', xg - 10, y_d0_top, xg + 10, P.ROW_OFFSET - 5.0)
        j += 1
    top.rect('gcut', dec['x_min'], y_d0_top + 17.0, -EDGE_W, P.ROW_OFFSET - 22.0)
    # ---- replica row and its precharge (left end: end cell -162..0, FILLER -270..-162, precharge -540..-270)
    rep = replica.place_replica_row(top, ly, N, k_active, ah)
    y_r = rep['y0']
    from .lib import import_cell
    fill = import_cell(ly, gds, 'FILLER_ASAP7_75t_R')
    pre = P.make_precharge(ly)
    top.place(fill, -270.0, y_r)
    top.place(pre, -540.0, y_r)
    # gate lines are continuous between the slot column top and the replica-row cells (GATE.AUX.2 / GATE.S.1)
    y_slot_top = 2 * P.ROW_H * PAIRS + P.ROW_OFFSET
    for j in range(7):
        xg = -540.0 + 27.0 + CPP * j
        top.rect('gate', xg - 10, y_slot_top + 4.0, xg + 10, y_r - 5.0)     # overlaps the slot gate ends
    top.rect('gcut', -540.0, y_slot_top + 22.0, -162.0, y_r - 22.0)
    for xg in (-243.0, -189.0):                                   # bridge gap: gate lines continuous through it
        top.rect('gate', xg - 10, P.ROW_OFFSET - 5.0, xg + 10, y_slot_top + 4.0)
    # RBL: low track (EXIT_M2) from the end cell into the filler, M1 jog up to the precharge BL track (BL_Y)
    xj = -216.0
    ye, yb = y_r + P._c(P.EXIT_M2), y_r + P._c(P.BL_Y)
    top.rect('m2', xj - 14, y_r + P.EXIT_M2[0], 0.0, y_r + P.EXIT_M2[1])
    top.rect('v1', xj - 9, ye - 9, xj + 9, ye + 9)
    top.rect('m1', xj - 9, ye - 14, xj + 9, yb + 14)
    top.rect('v1', xj - 9, yb - 9, xj + 9, yb + 9)
    top.rect('m2', -270.0, y_r + P.BL_Y[0], xj + 14, y_r + P.BL_Y[1])
    top.rect('m2', -270.0, y_r + P.BLB_Y[0], 0.0, y_r + P.BLB_Y[1])   # RBLB straight through
    top.label('m2_pin', 'RBL', -200.0, yb)
    top.label('m2_pin', 'RBLB', -200.0, y_r + P._c(P.BLB_Y))
    # ---- control-line risers to the controller rows
    ctrl_y = y_r + P.ROW_H + CTRL_GAP
    risers = {}
    for net, key in (('PREB', 'PREB'), ('PREB', 'PREB_SA'), ('SAEN', 'SAEN'), ('ISO', 'ISO'), ('WEN', 'WEN'),
                     ('SEL0', 'SEL0'), ('SEL1', 'SEL1')):
        x = x_slot + SLOT_M3[key]
        y_top_slot = 2 * P.ROW_H * PAIRS + P.ROW_OFFSET
        top.rect('m3', x - 9, y_top_slot - 14, x + 9, ctrl_y + 14)
        top.label('m3_pin', net, x, ctrl_y)
        risers.setdefault(net, []).append(x)
    x_pre = -540.0 + P.PRE_M3                                         # replica precharge PREB
    top.rect('m3', x_pre - 9, y_r + 100.0, x_pre + 9, ctrl_y + 14)
    top.label('m3_pin', 'PREB', x_pre, ctrl_y)
    risers['PREB'].append(x_pre)
    x_rwl = -60.0                                                     # RWL far tap (replica.py M3 stub)
    top.rect('m3', x_rwl - 9, y_r + P.ROW_H + 30.0, x_rwl + 9, ctrl_y + 14)
    top.label('m3_pin', 'RWL', x_rwl, ctrl_y)
    risers['RWL'] = [x_rwl]
    # ---- labels: array supplies / word lines / bit lines come from make_test_array; decoder pins and rails
    for y, net in dec['rails']:
        top.label('m1_pin', net, -600.0, y)
    for k in range(3):
        top.label('m1_pin', 'VSS' if k % 2 == 0 else 'VDD', 20.0, strip['y0'] + P.ROW_H * k)
    # ---- one fin grating over the whole block (FIN.S.1: fin ends flush with their neighbours'); every sub-block's
    # fins already sit on the 27 nm grid
    x0, x1 = min(x_slot, dec['x_min']) - 2 * CPP, max(dec['x_max'], 3 * CPP + CPP * 2 * N) + 2 * CPP
    k0, k1 = int((dec['bottom'] - 54.0) // FIN_PITCH), int((ctrl_y + 54.0) // FIN_PITCH) + 1
    for k in range(k0, k1):
        yc = FIN_PITCH * k
        top.rect('fin', x0, yc - FIN_W / 2, x1, yc + FIN_W / 2)
    # ---- write
    out.mkdir(parents=True, exist_ok=True)
    gpath = out / f'{name}.gds'
    ly.write(str(gpath))
    cpath = out / f'{name}.cdl'
    cpath.write_text(core_cdl(pdk, dec, rep, name))
    geom = dict(ah=ah, x_slot=x_slot, slot_m3=SLOT_M3, strip=strip, replica=dict(y0=y_r, x_rwl=rep['x_rwl']),
                decoder=dict(bottom=dec['bottom'], x_min=dec['x_min'], x_max=dec['x_max'], pins=dec['pins']),
                ctrl_y=ctrl_y, risers=risers, x_pre_m3=x_pre)
    return dict(gds=gpath, cdl=cpath, top=name, geom=geom)


DEC_CELLS = ('NAND3x1', 'AND3x1', 'AND2x2', 'INVx8')     # decoder cells not in the slot's library list


def _library_cdl(pdk: Path, cells) -> str:
    import re
    text = (stdcell_gds(pdk).parents[1] / 'CDL' / 'LVS' / 'asap7sc7p5t_28_R.cdl').read_text()
    out = []
    for c in cells:
        m = re.search(rf'^\.SUBCKT {c}_ASAP7_75t_R .*?^\.ENDS\s*$', text, re.M | re.S)
        if m:
            out.append(m.group(0))
    return '\n'.join(out) + '\n'


def core_cdl(pdk: Path, dec: dict, rep: dict, name: str) -> str:
    ny = NY
    ports = ' '.join([f'BL{i} BLB{i}' for i in range(ny)] + [f'WL{k}' for k in range(N)] + ['WLEN']
                     + [f'A{b}' for b in range(5)] + [f'DIN{p} RD{p}' for p in range(PAIRS)]
                     + ['WEN', 'SEL0', 'SEL1', 'SAEN', 'ISO', 'PREB', 'RBL', 'RBLB', 'RWL', 'VDD', 'VSS'])
    arr_ports = ' '.join([f'BL{i} BLB{i}' for i in range(ny)] + [f'WL{i}' for i in range(N)] + ['VDD', 'VSS'])
    p6 = 'pmos_rvt w=162n l=20n nfin=6'
    L = [library_cdl(pdk), _library_cdl(pdk, DEC_CELLS), source_netlist(N, ny, 'ARR'), slot_netlist(),
         rowperi.driver_cdl(2), replica.replica_cell_cdl(), f'.SUBCKT {name} {ports}', f'XARR {arr_ports} ARR']
    for p in range(PAIRS):
        c0, c1 = 2 * p, 2 * p + 1
        L.append(f'XSLOT{p} BL{c0} BLB{c0} BL{c1} BLB{c1} DIN{p} RD{p} WEN SEL0 SEL1 SAEN ISO PREB VDD VSS '
                 'ASAP7_COLSLOT')
    L += [f'XDRV{k} WLB{k} WL{k} VDD VSS ASAP7_WLDRV_R2' for k in range(N)]
    L.append(f'XDRV{N} WLB{N} RWL VDD VSS ASAP7_WLDRV_R2')
    L += dec['cdl']
    L += rep['cdl']
    L += [f'MRPA RBL PREB VDD VDD {p6}', f'MRPB RBLB PREB VDD VDD {p6}', f'MRPE RBL PREB RBLB VDD {p6}']
    L.append('.ENDS')
    return '\n'.join(L) + '\n'
