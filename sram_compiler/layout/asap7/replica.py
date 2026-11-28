"""ASAP7 replica bit row (stage 5): the self-timed sense trigger's reference bit line.

A fixed-state 122 cell cannot be made by metal changes alone: between the cell's BL and VDD M1 lines there is a
46.5 nm window (an 18 nm pad plus two 18 nm spacings needs 54), the two storage LISDs sit at the 27 nm tip-to-tip
limit, and any horizontal LIG tie contacts the second inverter gate. The replica row is therefore a periphery
row (the 270 nm standard template, as the driver strip and the column slot) placed above the array, one 108 nm
cell per word line:
  N band  VSS (x = 0) | gate 27 = VDD | MID | gate 81 = G | RBL (x = 108): a 2-fin always-on pull-down in
          series with a 2-fin pass device on RBL, the read path of a 122 cell storing 0 (the compiler's replica cell); odd
          cells x-mirrored so RBL and VSS columns are shared and the active is continuous (no diffusion break)
  RBL     LISD -> V0 -> M1 strap -> V1 -> the row's low M2 track (EXIT_M2, 39..57; BL_Y would collide with
          the gate pad), RBLB the BLB_Y track (no devices); both precharged by a precharge cell at the row end
  G       gate 81 -> LIG -> V0/M1/V1 -> RWL, an M2 line on T3 over every cell (the gate load of a real word
          line); the K active cells (right, the far end of RBL) have their pull-down gate on VDD, the passive
          cells on VSS (an off stack: the leakage of an unselected cell). RWL is observed at its left end.
The K active cells are the rightmost. The row's bottom rail sits at array y = 270 ny + 67.5 (fins on the 27 nm
grid), its rail GCUT joined to the array's top band and the gate lines filled across, as the strip does below.
RWL comes up the right tap-edge column on M2 at x = 108 n + 54 from a 33rd driver slot, the length of a real
word line.
"""
from __future__ import annotations

from .lib import CPP, FIN_PITCH, FIN_W, GATE_W, Builder
from .periph import BLB_Y, EXIT_M2, N_ACT, N_LIG, ROW_H, RowView, gx, lisd, row_frame, source, sx

CELL_W = 2 * CPP
END_W = 3 * CPP
T3 = (111.0, 129.0)
RBL_V0_Y = 49.0
GAP = 67.5                       # row bottom rail above the array's top edge (fins stay on the 27 nm grid)


def _cell(r: RowView, active: bool) -> None:
    """VSS (x = 0) | g27 = VDD | MID (x = 54) | g81 = G | RBL (x = 108): a 2-fin always-on pull-down in series
    with a 2-fin pass device on RBL, the read path of a 122 cell storing 0. Odd cells are placed x-mirrored, so
    RBL columns (and VSS columns) are shared between neighbours and the active is continuous along the row."""
    row_frame(r, CELL_W, 2)
    r.rect('active', -8, N_ACT[0], CELL_W + 8, N_ACT[1])
    source(r, 0, True, N_ACT)                                # VSS
    lisd(r, 1, N_ACT)                                        # MID: LISD only
    lisd(r, 2, N_ACT)                                        # RBL -> V0 -> M1 -> V1 -> the low M2 track
    r.via('v0', sx(2), RBL_V0_Y)
    r.via('v1', sx(2), sum(EXIT_M2) / 2)
    r.rect('m1', sx(2) - 9, min(RBL_V0_Y, sum(EXIT_M2) / 2) - 14, sx(2) + 9, max(RBL_V0_Y, sum(EXIT_M2) / 2) + 14)
    yl, yt = sum(N_LIG) / 2, sum(T3) / 2
    r.rect('lig', gx(1) - 11, N_LIG[0], gx(1) + 11, N_LIG[1])   # G: gate 81 -> V0 / M1 / V1 -> the T3 line
    r.via('v0', gx(1), yl)
    r.rect('m1', gx(1) - 9, yl - 14, gx(1) + 9, yt + 14)
    r.via('v1', gx(1), yt)
    r.rect('lig', gx(0) - 11, N_LIG[0], gx(0) + 11, N_LIG[1])   # gate 27 -> V0 / M1 strap -> VDD (active) or VSS
    r.via('v0', gx(0), yl)
    if active:
        r.rect('m1', gx(0) - 9, yl - 14, gx(0) + 9, ROW_H + 9)
    else:
        r.rect('m1', gx(0) - 9, -9.0, gx(0) + 9, yl + 14)
    r.rect('m2', 0, EXIT_M2[0], CELL_W, EXIT_M2[1])          # RBL
    r.rect('m2', 0, BLB_Y[0], CELL_W, BLB_Y[1])              # RBLB (no devices)


def make_replica_cell(ly, active: bool) -> Builder:
    b = Builder(ly, f'ASAP7_REPLICA_{"ACTIVE" if active else "PASSIVE"}')
    _cell(RowView(b, 0.0, False), active)
    b.label('m2_pin', 'G', gx(1), sum(T3) / 2)
    b.label('m2_pin', 'RBL', CELL_W / 2, sum(EXIT_M2) / 2)
    b.label('m2_pin', 'RBLB', CELL_W / 2, sum(BLB_Y) / 2)
    return b


def replica_cell_cdl() -> str:
    n2 = 'nmos_rvt w=54n l=20n nfin=2'
    return '\n'.join(['.SUBCKT ASAP7_REPLICA_ACTIVE RBL G VDD VSS', f'MPG RBL G MID VSS {n2}',
                      f'MPD MID VDD VSS VSS {n2}', '.ENDS',
                      '.SUBCKT ASAP7_REPLICA_PASSIVE RBL G VDD VSS', f'MPG RBL G MID VSS {n2}',
                      f'MPD MID VSS VSS VSS {n2}', '.ENDS']) + '\n'


def place_replica_row(top: Builder, ly, n: int, k_active: int, ah: float) -> dict:
    """The replica row over an array of `n` word lines whose top edge is at y = ah; passive cells at the left,
    `k_active` active cells at the right; RWL rises on M2 at x = 108 n + 54 from below (the 33rd driver slot).
    Returns the geometry and the CDL instance lines (RBL, RBLB, RWL, VSS, VDD)."""
    if not 1 <= k_active <= n - 2:
        raise ValueError('k_active: at least two passive cells')
    from .rowperi import make_strip_end
    act, pas = make_replica_cell(ly, True), make_replica_cell(ly, False)
    end = make_strip_end(ly, 1)                               # one-row end cell (taps, dummy gates)
    y0 = ah + GAP
    aw = CELL_W * n
    ia = n - k_active
    for k in range(n):                                       # odd cells x-mirrored: shared RBL / VSS columns
        top.place(act if k >= ia else pas, CELL_W * k + (CELL_W if k % 2 else 0.0), y0, mx=bool(k % 2))
    top.place(end, 0.0, y0)
    top.place(end, aw, y0, mx=True)
    xl, xr = -END_W, aw + END_W
    for k in range(10):                                       # the row's grating over cells and end cells
        yc = y0 + 13.5 + FIN_PITCH * k
        top.rect('fin', xl, yc - FIN_W / 2, xr, yc + FIN_W / 2)
    top.rect('gcut', xl, ah + 40.0, xr, y0 - 22.0)            # join the array band to the row's rail cut
    gates = [CELL_W * k + g for k in range(n) for g in (gx(0), gx(1))]
    gates += [-27.0, -81.0, -135.0, aw + 27.0, aw + 81.0, aw + 135.0]
    for x in gates:
        top.rect('gate', x - GATE_W / 2, ah + 20.0, x + GATE_W / 2, y0 - 5.0)
    # RWL on T3 over every cell (every pass gate loads it, like a real word line), fed at x = 108 n + 54 from the
    # right tap column and observed at its far (left) end, x = -60, where an M3 stub takes it to the controller
    x_rwl = aw + 54.0
    yt = y0 + sum(T3) / 2
    xg = -60.0
    top.rect('m2', xg - 14.0, y0 + T3[0], x_rwl + 9, y0 + T3[1])
    top.rect('m2', x_rwl - 9, -14.0, x_rwl + 9, yt + 9)
    top.label('m2_pin', 'RWL', x_rwl, ah / 2)
    top.rect('v2', xg - 9, yt - 9, xg + 9, yt + 9)
    top.rect('m3', xg - 9, yt - 14.0, xg + 9, y0 + ROW_H + 40.0)
    top.label('m3_pin', 'RWL', xg, y0 + ROW_H + 30.0)
    top.label('m1_pin', 'VSS', 20.0, y0)
    top.label('m1_pin', 'VDD', 20.0, y0 + ROW_H)
    top.label('m2_pin', 'RBL', 10.0, y0 + sum(EXIT_M2) / 2)
    top.label('m2_pin', 'RBLB', 10.0, y0 + sum(BLB_Y) / 2)
    cdl = [f'XR{k} RBL RWL VDD VSS ASAP7_REPLICA_{"ACTIVE" if k >= ia else "PASSIVE"}' for k in range(n)]
    return dict(y0=y0, top=y0 + ROW_H, x_rwl=x_rwl, cdl=cdl)
