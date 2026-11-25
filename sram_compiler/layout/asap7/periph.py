"""ASAP7 column-periphery leaf cells on the 7.5-track standard-cell template (standard, non-SRAM rules).

Row frame: 270 nm tall, fins at 13.5 + 27 k, VSS rail (M1 + LIG) at y = 0, VDD rail at y = 270, gates at
x = 27 + 54 j, source/drain columns at x = 54 i, dummy gates at the cell edges (the library's convention, so
the cells abut library cells). Periphery row r sits at array y = 270 r - 13.5 (ROW_OFFSET) so its fins continue
the array's grating; odd rows are mirrored like the array columns. The bit-line bridge (make_bridge) jogs the odd
columns' bit lines by one fin pitch, so every row, mirrored or not, sees BL/BLB at row-frame BL_Y / BLB_Y.

Metal scheme (the library's directions; the array's M1/M2 directions stop at the bridge):
  M1  local: vertical straps joining split N/P LISD, gate-contact pads, the rails
  M2  horizontal: BL on BL_Y and BLB on BLB_Y through every bit-line cell, local horizontal links
  M3  vertical: global controls (PREB, W_EN, SEL0/1, ISO, SAEN) through every row
Vias are 18 x 18 on 18 nm lines with a 5 nm end cap (as in the library cells), never stacked.

Patterns copied from the library (asap7sc7p5t_28 INVx1 / NAND2xp33 / DHLx1): 24 nm LISD columns 5 nm from the
gates, SDT over the active part, gate contacts as LIG + V0 away from adjacent LISD, LIG + M1 rails.
"""
from __future__ import annotations

from .lib import CPP, FIN_PITCH, FIN_W, GATE_W, Builder

ROW_H = 270.0
BL_Y = (75.0, 93.0)       # BL track in the row frame (M1 from the bridge, M2 in the cells)
BLB_Y = (204.0, 222.0)    # BLB track in the row frame


def gx(j: int) -> float:
    return 27.0 + CPP * j


def sx(i: int) -> float:
    return CPP * i


def frame(b: Builder, width: float, fins: bool = True) -> None:
    """Boundary, rails (M1 + LIG), fins, boundary gate cuts."""
    b.rect('boundary', 0, 0, width, ROW_H)
    for y in (0.0, ROW_H):
        b.rect('m1', 0, y - 9, width, y + 9)
        b.rect('lig', 0, y - 8, width, y + 8)
        b.rect('gcut', 0, y - 22, width, y + 22)
    if fins:
        for k in range(10):
            yc = 13.5 + FIN_PITCH * k
            b.rect('fin', 0, yc - FIN_W / 2, width, yc + FIN_W / 2)


def gates(b: Builder, js) -> None:
    for j in js:
        b.rect('gate', gx(j) - GATE_W / 2, -5, gx(j) + GATE_W / 2, ROW_H + 5.5)


def sd(b: Builder, i: int, act: tuple, lisd: tuple) -> None:
    """Source/drain column i: SDT over the active rows `act`, LISD over `lisd` (y extents)."""
    b.rect('sdt', sx(i) - 12, act[0], sx(i) + 12, act[1])
    b.rect('lisd', sx(i) - 12, lisd[0], sx(i) + 12, lisd[1])


def v0_sd(b: Builder, i: int, y0: float) -> None:
    b.rect('v0', sx(i) - 9, y0, sx(i) + 9, y0 + 18)


def rail_v0(b: Builder, i: int, y: float) -> None:
    b.rect('v0', sx(i) - 9, y - 9, sx(i) + 9, y + 9)


def via(b: Builder, layer: str, x: float, y: float) -> None:
    """An 18 x 18 via (v0/v1/v2) centred at (x, y)."""
    b.rect(layer, x - 9, y - 9, x + 9, y + 9)


def m3_line(b: Builder, x: float, name: str | None = None) -> None:
    """A global control on M3 through the row (14 nm past the frame so stacked rows join)."""
    b.rect('m3', x - 9, -14, x + 9, ROW_H + 14)
    if name:
        b.label('m3_pin', name, x, ROW_H / 2)


def bl_tracks(b: Builder, x0: float, x1: float, bl: bool = True, blb: bool = True) -> None:
    if bl:
        b.rect('m2', x0, BL_Y[0], x1, BL_Y[1])
    if blb:
        b.rect('m2', x0, BLB_Y[0], x1, BLB_Y[1])


PRE_M3 = 197.0                                         # precharge PREB M3 line (cell x)


def make_precharge(ly, fins: int = 6, name: str | None = None) -> Builder:
    """PRECHARGE (M1 BL pull-up, M2 BLB pull-up, M3 equaliser; gates on PREB), one all-PMOS row.

    Diffusion: VDD (x=54) | PREB | BL (108) | PREB | BLB (162) | PREB | VDD (216); dummy gates at 27 / 243.
    The whole row is N-well + PSELECT. BL/BLB: LISD -> V0 -> M1 strap -> V1 -> M2 track (through the cell).
    PREB: LIG strip below the active -> V0 -> M1 pad -> V1 -> M2 pad -> V2 -> M3 line at x = PRE_M3.
    VDD sources: LISD to the top rail.
    """
    if not 1 <= fins <= 6:
        raise ValueError('precharge cell holds 1..6 fins')
    w = 5 * CPP                                        # 270
    b = Builder(ly, name or f'ASAP7_PRECHARGE_F{fins}')
    frame(b, w)
    b.rect('well', 0, 0, w, ROW_H)
    b.rect('pselect', 0, 0, w, ROW_H)
    act = (108.0, 108.0 + FIN_PITCH * fins) if fins <= 4 else (243.0 - FIN_PITCH * fins, 243.0)  # 5-6: up to fin 8
    b.rect('active', 46, act[0], 224, act[1])
    gates(b, range(5))
    sd(b, 1, act, (act[0], ROW_H))                     # VDD
    sd(b, 2, act, act)                                 # BL
    sd(b, 3, act, act)                                 # BLB
    sd(b, 4, act, (act[0], ROW_H))                     # VDD
    rail_v0(b, 1, ROW_H)
    rail_v0(b, 4, ROW_H)
    bl_tracks(b, 0, w)
    # BL: V0 at y 129, strap down to the BL track
    via(b, 'v0', sx(2), 129)
    b.rect('m1', sx(2) - 9, BL_Y[0] - 5, sx(2) + 9, 143)
    via(b, 'v1', sx(2), sum(BL_Y) / 2)
    # BLB: V0 at y 159, strap up to the BLB track
    via(b, 'v0', sx(3), 159)
    b.rect('m1', sx(3) - 9, 145, sx(3) + 9, BLB_Y[1] + 5)
    via(b, 'v1', sx(3), sum(BLB_Y) / 2)
    # PREB: one LIG over the three device gates -> M3
    b.rect('lig', 70, 31, 200, 49)
    b.rect('v0', 131, 29, 149, 51)                     # pad clear of the BL strap's tip (M1.S.2)
    b.rect('m1', 126, 29, 175, 51)
    b.rect('v1', 152, 31, 170, 49)
    b.rect('m2', 147, 31, 211, 49)
    b.rect('v2', 188, 31, 206, 49)
    m3_line(b, PRE_M3)
    for text, layer, x, y in (('BL', 'm2_pin', w - 10, sum(BL_Y) / 2), ('BLB', 'm2_pin', w - 10, sum(BLB_Y) / 2),
                              ('PREB', 'm3_pin', PRE_M3, 135), ('VDD', 'm1_pin', 10, ROW_H), ('VSS', 'm1_pin', 10, 0)):
        b.label(layer, text, x, y)
    return b


# ---------------------------------------------------------------- array -> periphery bit-line bridge
# Array frame (bitcell.py): column iy occupies y = 270 iy .. 270 (iy + 1), odd columns mirrored; BL/BLB on M1 at
# 61.5..79.5 / 190.5..208.5 (even) and 460.5..478.5 / 331.5..349.5 (odd, pair frame). Periphery row r sits at
# y = 270 r - 13.5 (odd rows mirrored), where the row-frame tracks BL_Y / BLB_Y are 61.5..79.5 / 190.5..208.5 (even)
# and 433.5..451.5 / 304.5..322.5 (odd): odd rows jog 27 nm towards their column centre.
ARRAY_BL = {0: ((61.5, 79.5), (190.5, 208.5)), 1: ((460.5, 478.5), (331.5, 349.5))}
ROW_OFFSET = -13.5                       # periphery row r frame origin: y = 270 r + ROW_OFFSET


def periph_tracks(parity: int) -> tuple:
    """(BL, BLB) M1 y ranges, pair frame, that a periphery row of this parity presents to the bridge."""
    if parity == 0:
        return tuple((a + ROW_OFFSET, b + ROW_OFFSET) for a, b in (BL_Y, BLB_Y))
    top = 2 * ROW_H + ROW_OFFSET                             # mirrored row 1 frame: y_pair = top - y_row
    return tuple((top - b, top - a) for a, b in (BL_Y, BLB_Y))


def make_bridge(ly, width: float = 2 * CPP, edge: float = 162.0, name: str | None = None) -> Builder:
    """Bit-line bridge of one column pair, pair frame (array x = 0 at the right, y = 0 at the pair bottom).

    M1 BL/BLB lines run from the array edge (x = 0) across the tap edge column (x = -edge .. 0) and a
    `width`-wide gap to the periphery (x = -edge - width), where a V1 lifts them onto the cells' M2 tracks.
    The odd column's lines jog 27 nm in the gap so that both periphery rows (the odd one mirrored) see
    BL/BLB on their row-frame tracks BL_Y/BLB_Y. No fins, gates,
    implants or wells (the gap separates the SRAM rule region from the standard-rule periphery): the assembly
    draws one rectangular fin grating over periphery, gap and array, because FIN.S.1 flags fin ends that are not
    flush with their neighbours'."""
    if width < 2 * CPP or width % CPP:
        raise ValueError('bridge width must be a multiple of the gate pitch, >= 108 nm')
    b = Builder(ly, name or f'ASAP7_BL_BRIDGE_W{int(width)}')
    x0, xg = -edge - width, -edge
    for parity in (0, 1):
        for (ya, yb), (pa, pb) in zip(ARRAY_BL[parity], periph_tracks(parity)):
            if (ya, yb) == (pa, pb):
                b.rect('m1', x0, ya, 0, yb)
                continue
            xj = xg - width / 2 - 9                              # 18 nm jog column in the middle of the gap
            b.rect('m1', xj, ya, 0, yb)
            b.rect('m1', xj, min(ya, pa), xj + 18, max(yb, pb))
            b.rect('m1', x0, pa, xj + 18, pb)
        for pa, pb in periph_tracks(parity):                     # M1 -> M2 at the periphery end
            b.rect('v1', x0 + 20, pa, x0 + 38, pb)
            b.rect('m2', x0, pa, x0 + 43, pb)
    return b


# ---------------------------------------------------------------- two-fin row template (split-gate cells)
# Row frame (unmirrored): N devices on fins 1-2 (1-fin: fin 2), P devices on fins 7-8 (1-fin: fin 7). S/D LISD is
# split at the middle band; M1 straps join the N and P parts. The middle band carries the gate contacts:
# N-part LIG 97..119, GCUT 125..142 (cuts split gates; WELL/PSELECT.GATE.EX.2 want the P piece to start >= 7 nm
# above the well edge at 135), P-part LIG 147..169. Diffusion breaks are two dummy gates (ACTIVE.S.2A = 92 nm).
N_ACT = (27.0, 81.0)
P_ACT = (189.0, 243.0)
N_ACT1 = (54.0, 81.0)
P_ACT1 = (189.0, 216.0)
N_LIG = (97.0, 119.0)
GCUT_MID = (125.0, 142.0)
P_LIG = (147.0, 169.0)
MID_M2 = (122.0, 140.0)       # middle-band M2 pad track (gate-contact lifts)
MID2_M2 = (158.0, 176.0)      # second middle-band M2 track
EXIT_M2 = (39.0, 57.0)        # low M2 track (between the VSS rail and BL_Y)


class RowView:
    """Draws one row of a multi-row cell in row-frame coordinates (y0 = row bottom; mirrored rows flip)."""

    def __init__(self, b: Builder, y0: float, mirrored: bool):
        self.b, self.y0, self.m = b, y0, mirrored

    def y(self, v: float) -> float:
        return self.y0 + (ROW_H - v if self.m else v)

    def rect(self, layer: str, x0: float, y0: float, x1: float, y1: float) -> None:
        self.b.rect(layer, x0, self.y(y0), x1, self.y(y1))

    def via(self, layer: str, x: float, y: float) -> None:
        self.rect(layer, x - 9, y - 9, x + 9, y + 9)

    def label(self, layer: str, text: str, x: float, y: float) -> None:
        self.b.label(layer, text, x, self.y(y))


def row_frame(r: RowView, width: float, ngates: int) -> None:
    """Rails, fins, rail GCUTs, gates j = 0..ngates-1, implants/well of the std-cell row."""
    for y in (0.0, ROW_H):
        r.rect('m1', 0, y - 9, width, y + 9)
        r.rect('lig', 0, y - 8, width, y + 8)
        r.rect('gcut', 0, y - 22, width, y + 22)
    for k in range(10):
        yc = 13.5 + FIN_PITCH * k
        r.rect('fin', 0, yc - FIN_W / 2, width, yc + FIN_W / 2)
    for j in range(ngates):
        r.rect('gate', gx(j) - GATE_W / 2, -5, gx(j) + GATE_W / 2, ROW_H + 5.5)
    r.rect('nselect', 0, 0, width, ROW_H / 2)
    r.rect('pselect', 0, ROW_H / 2, width, ROW_H)
    r.rect('well', 0, ROW_H / 2, width, ROW_H)
    r.rect('boundary', 0, 0, width, ROW_H)


def active(r: RowView, i0: int, i1: int, ys: tuple) -> None:
    """Active from S/D column i0 to i1 (8 nm past each), on fins ys = (y0, y1)."""
    r.rect('active', sx(i0) - 8, ys[0], sx(i1) + 8, ys[1])


def lisd(r: RowView, i: int, ys: tuple, act: tuple | None = None) -> None:
    r.rect('lisd', sx(i) - 12, ys[0], sx(i) + 12, ys[1])
    a = act or ys
    r.rect('sdt', sx(i) - 12, max(ys[0], a[0]), sx(i) + 12, min(ys[1], a[1]))


def source(r: RowView, i: int, nmos: bool, act: tuple) -> None:
    """S/D column i tied to its rail (VSS for N, VDD for P) through LISD and a rail V0."""
    if nmos:
        lisd(r, i, (0.0, act[1]), act)
        r.via('v0', sx(i), 0.0)
    else:
        lisd(r, i, (act[0], ROW_H), act)
        r.via('v0', sx(i), ROW_H)


def strap(r: RowView, i: int, yn: float, yp: float, n_act: tuple = N_ACT, p_act: tuple = P_ACT,
          p_lisd_low: float | None = None, v1s: tuple = ()) -> None:
    """Split S/D column i: N LISD + P LISD joined by an M1 strap with V0s at yn / yp and V1s at v1s (centres).

    The strap ends 5 nm past its outermost via; keep it >= 25 nm from the rails (M1.S.2 tip-to-side)."""
    lisd(r, i, n_act)
    lisd(r, i, (p_lisd_low if p_lisd_low is not None else p_act[0], p_act[1]), p_act)
    r.via('v0', sx(i), yn)
    r.via('v0', sx(i), yp)
    for y in v1s:
        r.via('v1', sx(i), y)
    ys = (yn, yp, *v1s)
    r.rect('m1', sx(i) - 9, min(ys) - 14, sx(i) + 9, max(ys) + 14)


def lift(r: RowView, x_v1: float, y: float, x_v2: float) -> None:
    """V1 at (x_v1, y) on an M1 shape, an M2 pad along y to a V2 at (x_v2, y)."""
    r.via('v1', x_v1, y)
    r.rect('m2', min(x_v1, x_v2) - 14, y - 9, max(x_v1, x_v2) + 14, y + 9)
    r.via('v2', x_v2, y)


MUX_W = 9 * CPP               # 486
MUX_M3 = dict(SA_IN=189.0, SA_INB=414.0)


def _mux_row(r: RowView, export: str) -> None:
    """One column of COLUMNMUX2 (select inverter + TG_BL + TG_BLB).

    j: 0 dummy | 1 INV (SEL) | 2-3 break | 4 TG_BL (N: SEL, P: SELB) | 5-6 break | 7 TG_BLB | 8 dummy
    i: 1 source | 2 SELB | 4 SA_IN | 5 BL | 7 BLB | 8 SA_INB
    Gates j = 2..7 are cut at GCUT_MID: their N parts sit on the SEL LIG strip, their P parts on the SELB strip.
    `export` ('SA_IN' or 'SA_INB') leaves the cell on the EXIT_M2 track; the other goes to its M3 jumper.
    SEL (the column's select) leaves on MID_M2 at the right edge; the write driver lifts it to the SEL M3 line.
    """
    row_frame(r, MUX_W, 9)
    ye, ym = sum(EXIT_M2) / 2, sum(MID2_M2) / 2
    # select inverter (1 fin): source at i=1, SELB at i=2 (its P LISD reaches down to the SELB LIG strip)
    active(r, 1, 2, N_ACT1)
    active(r, 1, 2, P_ACT1)
    source(r, 1, True, N_ACT1)
    source(r, 1, False, P_ACT1)
    strap(r, 2, 67.5, 202.5, N_ACT1, P_ACT1, p_lisd_low=P_LIG[0])
    # transmission gates (2 fins)
    for i0 in (4, 7):
        active(r, i0, i0 + 1, N_ACT)
        active(r, i0, i0 + 1, P_ACT)
    strap(r, 4, 67, 202.5, v1s=(ye,) if export == 'SA_IN' else (ym,))           # SA_IN
    strap(r, 5, 49, 202.5, v1s=(sum(BL_Y) / 2,))                                  # BL
    strap(r, 7, 49, 195, p_lisd_low=P_LIG[1] + 14, v1s=(sum(BLB_Y) / 2,))         # BLB
    strap(r, 8, 67, 202.5, v1s=(ye,) if export == 'SA_INB' else (ym,))           # SA_INB
    # gate contacts: SEL on the N LIG strip (inverter gate + split N parts), SELB on the P strip from i=2
    r.rect('lig', 54, N_LIG[0], gx(7) + 11, N_LIG[1])
    r.rect('lig', gx(1) + 10 + 17, P_LIG[0], gx(7) + 11, P_LIG[1])
    r.rect('gcut', gx(2) - 27, GCUT_MID[0], gx(7) + 27, GCUT_MID[1])
    r.via('v0', 64, sum(N_LIG) / 2)
    r.rect('m1', 55, N_LIG[0] - 3, 73, MID_M2[1] + 5)
    r.via('v1', 64, sum(MID_M2) / 2)
    r.rect('m2', 50, MID_M2[0], MUX_W, MID_M2[1])             # SEL leaves at the right edge (write driver)
    # bit lines in from the right edge (M2)
    r.rect('m2', sx(5) - 14, BL_Y[0], MUX_W, BL_Y[1])
    r.rect('m2', sx(7) - 14, BLB_Y[0], MUX_W, BLB_Y[1])
    # SA_IN / SA_INB: one leaves on EXIT_M2, the other lifts to its M3 jumper on MID2_M2
    if export == 'SA_IN':
        r.rect('m2', 0, EXIT_M2[0], sx(4) + 14, EXIT_M2[1])
        r.via('v2', MUX_M3['SA_IN'], ye)
        r.rect('m2', MUX_M3['SA_INB'] - 14, MID2_M2[0], sx(8) + 14, MID2_M2[1])
        r.via('v2', MUX_M3['SA_INB'], ym)
    else:
        r.rect('m2', 0, EXIT_M2[0], sx(8) + 14, EXIT_M2[1])
        r.via('v2', MUX_M3['SA_INB'], ye)
        r.rect('m2', MUX_M3['SA_IN'] - 14, MID2_M2[0], sx(4) + 14, MID2_M2[1])
        r.via('v2', MUX_M3['SA_IN'], ym)


def make_mux(ly, name: str = 'ASAP7_COLMUX2') -> Builder:
    """COLUMNMUX2 for one column pair (two rows, pair frame): row A (y 0..270) = column 0, row B (mirrored,
    270..540) = column 1. Ports: BL0/BLB0 on row A's BL_Y/BLB_Y M2 tracks and BL1/BLB1 on row B's (right edge);
    SA_IN on row A's EXIT_M2 track and SA_INB on row B's (left edge); SEL0/SEL1 on row A's / row B's MID_M2
    track (right edge, continued by the write driver).
    M3 jumpers at MUX_M3['SA_IN'] / ['SA_INB'] join the rows' SA_IN / SA_INB."""
    b = Builder(ly, name)
    _mux_row(RowView(b, 0.0, False), 'SA_IN')
    _mux_row(RowView(b, ROW_H, True), 'SA_INB')
    ra, rb = RowView(b, 0.0, False), RowView(b, ROW_H, True)
    for net, (ya, yb) in (('SA_IN', (sum(EXIT_M2) / 2, sum(MID2_M2) / 2)),
                          ('SA_INB', (sum(MID2_M2) / 2, sum(EXIT_M2) / 2))):
        lo, hi = sorted((ra.y(ya), rb.y(yb)))
        b.rect('m3', MUX_M3[net] - 9, lo - 14, MUX_M3[net] + 9, hi + 14)
    return b


# ---------------------------------------------------------------- SEL-gated write driver (V2.3.1 WRITEDRIVER_SEL)
TRI_W = 6 * CPP               # 324
TRI_V1 = dict(ENL=(118.0, sum(EXIT_M2) / 2), ENB=(206.0, sum(MID_M2) / 2), D1=(81.0, sum(MID2_M2) / 2),
              D2=(243.0, sum(MID2_M2) / 2), OUT=162.0)


def make_tristate(ly, out: str = 'BL', name: str | None = None) -> Builder:
    """One write-driver tristate (4-fin stacks as two 2-fin fingers sharing the output), one row.

    P: VDD | D | int1 | ENB | OUT | ENB | int1' | D | VDD     N: VSS | D | int2 | ENL | OUT | ENL | int2' | D | VSS
    j: 0 dummy | 1 D | 2 EN | 3 EN | 4 D | 5 dummy;  i: 1 src | 2 int | 3 OUT | 4 int | 5 src.
    The EN gates (j2, j3) are cut: an N LIG strip (ENL, contacted left over i2) and a P LIG strip (ENB, contacted
    right over i4). The D gates are contacted on their own LIGs, j1 at the P-strip height and j4 at the N-strip
    height (LIG.S.1 checks corners), and lift to MID2_M2. OUT lands on BL_Y (out='BL') or BLB_Y (out='BLB').
    V1 landings: TRI_V1 (EXIT_M2: ENL, MID_M2: ENB, MID2_M2: D1, D2; OUT on its bit-line track).
    """
    b = Builder(ly, name or f'ASAP7_WD_TRI_{out}')
    r = RowView(b, 0.0, False)
    row_frame(r, TRI_W, 6)
    active(r, 1, 5, N_ACT)
    active(r, 1, 5, P_ACT)
    for i in (1, 5):
        source(r, i, True, N_ACT)
        source(r, i, False, P_ACT)
    for i in (2, 4):
        lisd(r, i, N_ACT)
        lisd(r, i, P_ACT)
    if out == 'BL':
        strap(r, 3, 49, 202.5, v1s=(sum(BL_Y) / 2,))
    else:
        strap(r, 3, 49, 213, p_lisd_low=P_LIG[1] + 14, v1s=(sum(BLB_Y) / 2,))
    r.rect('gcut', gx(2) - 27, GCUT_MID[0], gx(3) + 27, GCUT_MID[1])
    # ENL: N strip over j2..j3, contact over i2 -> EXIT_M2
    r.rect('lig', gx(1) + 27, N_LIG[0], gx(3) + 11, N_LIG[1])
    x, y = TRI_V1['ENL']
    r.via('v0', x, sum(N_LIG) / 2)
    r.rect('m1', x - 9, y - 14, x + 9, sum(N_LIG) / 2 + 14)
    r.via('v1', x, y)
    # ENB: P strip over j2..j3, contact over i4 -> MID_M2
    r.rect('lig', gx(2) - 11, P_LIG[0], gx(4) - 27, P_LIG[1])
    x, y = TRI_V1['ENB']
    r.via('v0', x, sum(P_LIG) / 2)
    r.rect('m1', x - 9, y - 14, x + 9, sum(P_LIG) / 2 + 14)
    r.via('v1', x, y)
    # data gates: j1 at the P-strip height, j4 at the N-strip height, both lift to MID2_M2
    for key, lig in (('D1', P_LIG), ('D2', N_LIG)):
        x, y = TRI_V1[key]
        r.rect('lig', x - 11, lig[0], x + 11, lig[1])
        r.via('v0', x, sum(lig) / 2)
        r.rect('m1', x - 9, min(y, sum(lig) / 2) - 14, x + 9, max(y, sum(lig) / 2) + 14)
        r.via('v1', x, y)
    return b


WD_X = dict(NAND=0.0, INV2=324.0, TRI1=486.0, INV1=972.0, TRI2=972.0)    # INV1 mirrored, occupies 810..972
WD_W = 1296.0
WD_M3 = dict(SEL0=90.0, SEL1=126.0, WEN=207.0, DIN=1108.0)
WD_CELLS = dict(NAND='NAND2xp67_ASAP7_75t_R', INV='INVx1_ASAP7_75t_R')


def _wd_row(b: Builder, r: RowView, cells: dict, sel_x: float) -> None:
    """One column's WRITEDRIVER_SEL: NAND2xp67 (A = SEL, B = W_EN) -> ENB, INVx1 -> ENL, tristate BL,
    INVx1 (DIN -> DINB, mirrored), tristate BLB; M2 links on EXIT/MID/MID2, BL/BLB tracks through.
    (Post-layout sizing: NAND2xp33 / INVxp33 left EN_loc 43 ps behind W_EN at TT on the extracted slice.)"""
    m = r.m
    yb = r.y0 if not m else r.y0 + ROW_H
    b.place(cells['NAND'], WD_X['NAND'], yb, my=m)
    b.place(cells['INV'], WD_X['INV2'], yb, my=m)
    b.place(cells['TRI_BL'], WD_X['TRI1'], yb, my=m)
    b.place(cells['INV'], WD_X['INV1'], yb, mx=True, my=m)
    b.place(cells['TRI_BLB'], WD_X['TRI2'], yb, my=m)
    ye, ym, ym2 = sum(EXIT_M2) / 2, sum(MID_M2) / 2, sum(MID2_M2) / 2
    t1, t2 = WD_X['TRI1'], WD_X['TRI2']
    # NAND2xp67 pins: A (x 27, 63..243) = SEL on MID (arrives from the mux), B (x 243, 106..189) = W_EN on MID2,
    # Y (x 297) = ENB on MID
    r.rect('m2', 0, MID_M2[0], sel_x + 14, MID_M2[1])
    r.via('v1', 27, ym)
    r.via('v2', sel_x, ym)
    r.via('v1', 243, ym2)
    r.rect('m2', WD_M3['WEN'] - 14, MID2_M2[0], 257, MID2_M2[1])
    r.via('v2', WD_M3['WEN'], ym2)
    # ENB: NAND Y -> INV2 A -> tristate P strips
    for x in (297, WD_X['INV2'] + 27):
        r.via('v1', x, ym)
    r.rect('m2', 283, MID_M2[0], t2 + TRI_V1['ENB'][0] + 14, MID_M2[1])
    # ENL: INV2 Y -> tristate N strips
    r.via('v1', WD_X['INV2'] + 135, ye)
    r.rect('m2', WD_X['INV2'] + 121, EXIT_M2[0], t2 + TRI_V1['ENL'][0] + 14, EXIT_M2[1])
    # DINB: INV1 Y (x 972 - 135) -> TRI1 data gates; DIN: INV1 A (x 972 - 27) -> TRI2 data gates + M3 stub
    r.via('v1', WD_X['INV1'] - 135, ym2)
    r.rect('m2', t1 + TRI_V1['D1'][0] - 14, MID2_M2[0], WD_X['INV1'] - 121, MID2_M2[1])
    r.via('v1', WD_X['INV1'] - 27, ym2)
    r.rect('m2', WD_X['INV1'] - 41, MID2_M2[0], t2 + TRI_V1['D2'][0] + 14, MID2_M2[1])
    r.via('v2', WD_M3['DIN'], ym2)
    # bit-line tracks through the whole row
    bl_tracks_row(r, 0, WD_W)


def bl_tracks_row(r: RowView, x0: float, x1: float) -> None:
    r.rect('m2', x0, BL_Y[0], x1, BL_Y[1])
    r.rect('m2', x0, BLB_Y[0], x1, BLB_Y[1])


def make_wd_pair(ly, stdcell_gds, name: str = 'ASAP7_WD_SEL_PAIR') -> Builder:
    """WRITEDRIVER_SEL for one column pair (two rows, pair frame; row B mirrored). Library cells WD_CELLS
    from `stdcell_gds`. Ports: BL0/BLB0 (row A), BL1/BLB1 (row B) on the M2 tracks at both edges; W_EN, SEL0,
    SEL1 on M3 lines (SEL also on each row's MID_M2 stub at the left edge, from the mux) and DIN on an M3 stub
    joining both rows (WD_M3)."""
    from .lib import import_cell
    cells = dict(NAND=import_cell(ly, stdcell_gds, WD_CELLS['NAND']),
                 INV=import_cell(ly, stdcell_gds, WD_CELLS['INV']),
                 TRI_BL=make_tristate(ly, 'BL'), TRI_BLB=make_tristate(ly, 'BLB'))
    b = Builder(ly, name)
    _wd_row(b, RowView(b, 0.0, False), cells, WD_M3['SEL0'])
    _wd_row(b, RowView(b, ROW_H, True), cells, WD_M3['SEL1'])
    for net in ('WEN', 'SEL0', 'SEL1'):
        b.rect('m3', WD_M3[net] - 9, -14, WD_M3[net] + 9, 2 * ROW_H + 14)
        b.label('m3_pin', net, WD_M3[net], ROW_H)
    ym2 = sum(MID2_M2) / 2
    b.rect('m3', WD_M3['DIN'] - 9, ym2 - 14, WD_M3['DIN'] + 9, 2 * ROW_H - ym2 + 14)
    b.label('m3_pin', 'DIN', WD_M3['DIN'], ROW_H)
    return b


# ---------------------------------------------------------------- sense amplifier + output DFF (one column pair)
# SA row tracks (M2, row frame); the SA region carries no bit lines.
T1, T2, T3, T4, T5 = (39.0, 57.0), (75.0, 93.0), (111.0, 129.0), (147.0, 165.0), (183.0, 201.0)
OUTSTAGE_W = 1188.0           # DFFLQNx3 (row A) / DECAPx10 (row B)
SA_X0 = OUTSTAGE_W + 162.0    # SA origin (after the INVxp33)
SA_W = 16 * CPP               # 864: N part 0..432, P part 432..864
SA_M3 = dict(SAEN=-90.0, N1=252.0, X1=306.0, X2=342.0, PREB=549.0, ISO=792.0)     # SA-local x
RD_M3 = 26.0                  # rd stub (pair-cell x, on the mirrored DFF's QN pin at the outer edge)


def _c(t: tuple) -> float:
    return sum(t) / 2


def _sa_row(b: Builder, r: RowView, x0: float, eq: bool, out_x: float, gin_x: float) -> None:
    """Half of SENSEAMP (+M8) in one row, SA-local x (+x0). OUT/GIN are Q/QB (row A, eq=True) or QB/Q.

    N part  j: 1 EN | 2-5 GIN | 6 EN;  i: 1 VSS 2 n1 3 OUT 4 n1 5 OUT 6 n1 7 VSS  (M7 half: 2x2 fins, M1/M3: 4x2)
    P part  j: 9 PREB (eq) | 10-11 GIN | 12-14 ISO;  i: 9 GIN(eq) 10 OUT 11 VDD 12 OUT 13 IN 14 OUT 15 IN
            (M8 2 fins, M2/M4 2x2, M5/M6 3x2). Gate contacts: N part in the empty P band, P part in the empty
    N band; the P-band contacts never neighbour an S/D strap.
    Tracks: T1 n1 | PREB | IN,  T2 ISO,  T3 EN | GIN,  T4 OUT,  T5 GIN (N part).
    """
    class X(RowView):
        def rect(self, layer, xa, ya, xb, yb):
            RowView.rect(self, layer, xa + x0, ya, xb + x0, yb)

        def via(self, layer, x, y):
            RowView.via(self, layer, x, y)

    q = X(b, r.y0, r.m)
    # frame (gates j = 0..15), N part active i1..i7, P part active i9/i10..i15
    for y in (0.0, ROW_H):
        q.rect('m1', 0, y - 9, SA_W, y + 9)
        q.rect('lig', 0, y - 8, SA_W, y + 8)
        q.rect('gcut', 0, y - 22, SA_W, y + 22)
    for j in range(16):
        q.rect('gate', gx(j) - GATE_W / 2, -5, gx(j) + GATE_W / 2, ROW_H + 5.5)
    for k in range(10):
        q.rect('fin', 0, 13.5 + FIN_PITCH * k - FIN_W / 2, SA_W, 13.5 + FIN_PITCH * k + FIN_W / 2)
    q.rect('nselect', 0, 0, SA_W, ROW_H / 2)
    q.rect('pselect', 0, ROW_H / 2, SA_W, ROW_H)
    q.rect('well', 0, ROW_H / 2, SA_W, ROW_H)
    q.rect('boundary', 0, 0, SA_W, ROW_H)
    active(q, 1, 7, N_ACT)
    active(q, 9 if eq else 10, 15, P_ACT)

    def v(layer, x, y):
        q.rect(layer, x - 9, y - 9, x + 9, y + 9)

    # --- N part S/D
    for i in (1, 7):
        source(q, i, True, N_ACT)
    for i in (2, 4, 6):                                   # n1: V0 + V1 stacked on T1
        lisd(q, i, N_ACT)
        v('v0', sx(i), _c(T1))
        v('v1', sx(i), _c(T1))
        q.rect('m1', sx(i) - 9, T1[0] - 5, sx(i) + 9, T1[1] + 5)
    for i in (3, 5):                                      # OUT: V0 low in the N LISD, strap up to T4
        lisd(q, i, N_ACT)
        v('v0', sx(i), 72)
        v('v1', sx(i), _c(T4))
        q.rect('m1', sx(i) - 9, 58, sx(i) + 9, T4[1] + 5)
    q.rect('m2', sx(2) - 14, T1[0], sx(6) + 14, T1[1])                     # n1 link
    v('v2', SA_M3['N1'], _c(T1))
    # EN gates j1, j6: contacts on T3; EN link T3 from the SAEN line (left of the SA) to j6
    for j in (1, 6):
        q.rect('lig', gx(j) - 11, T3[0] - 2, gx(j) + 11, T3[1] + 2)
        v('v0', gx(j), _c(T3))
        v('v1', gx(j), _c(T3))
        q.rect('m1', gx(j) - 9, T3[0] - 5, gx(j) + 9, T3[1] + 5)
    q.rect('m2', SA_M3['SAEN'] - 14, T3[0], gx(6) + 14, T3[1])
    v('v2', SA_M3['SAEN'], _c(T3))
    # GIN strip over j2..j5 on T5, contact at i4
    q.rect('lig', gx(1) + 27, T5[0] - 2, gx(6) - 27, T5[1] + 2)
    v('v0', sx(4), _c(T5))
    v('v1', sx(4), _c(T5))
    q.rect('m1', sx(4) - 9, T5[0] - 5, sx(4) + 9, T5[1] + 5)
    q.rect('m2', sx(4) - 14, T5[0], sx(9) + 14, T5[1])                     # GIN (N part) -> link at i9
    # --- P part S/D (i = 9..15 at x = 486..810)
    if eq:                                                # M8 GIN column: V0 in the P LISD
        lisd(q, 9, P_ACT)
        v('v0', sx(9), 201)
    for y in (_c(T3), _c(T5)):                            # GIN link T3 <-> T5 at i9 (both rows)
        v('v1', sx(9), y)
    q.rect('m1', sx(9) - 9, T3[0] - 5, sx(9) + 9, (210 if eq else T5[1]) + 5)
    for i in (10, 12, 14):                                # OUT: V0 at the P LISD bottom, strap down to T4
        lisd(q, i, P_ACT)
        v('v0', sx(i), 198)
        v('v1', sx(i), _c(T4))
        q.rect('m1', sx(i) - 9, T4[0] - 5, sx(i) + 9, 212)
    source(q, 11, False, P_ACT)                           # VDD
    for i in (13, 15):                                    # IN: V0 high in the P LISD, strap down to T1
        lisd(q, i, P_ACT)
        v('v0', sx(i), 214)
        v('v1', sx(i), _c(T1))
        q.rect('m1', sx(i) - 9, T1[0] - 5, sx(i) + 9, 228)
    q.rect('m2', sx(13) - 14, T1[0], SA_W, T1[1])                          # IN from the mux
    q.rect('m2', -SA_X0 + OUTSTAGE_W + 27 - 14, T4[0], sx(14) + 14, T4[1])  # OUT link (to the output INV)
    # GIN strip over j10..j11 on T3, contact at i11 (VDD column: no M1 there)
    q.rect('lig', gx(9) + 27, T3[0] - 2, gx(12) - 27, T3[1] + 2)
    v('v0', sx(11), _c(T3))
    v('v1', sx(11), _c(T3))
    q.rect('m1', sx(11) - 9, T3[0] - 5, sx(11) + 9, T3[1] + 5)
    q.rect('m2', sx(9) - 14, T3[0], sx(11) + 14, T3[1])
    # ISO strip over j12..j14 on T2, contact at i14
    q.rect('lig', gx(12) - 11, T2[0] - 2, gx(14) + 11, T2[1] + 2)
    v('v0', sx(14), _c(T2))
    v('v1', sx(14), _c(T2))
    q.rect('m1', sx(14) - 9, T2[0] - 5, sx(14) + 9, T2[1] + 5)
    q.rect('m2', sx(14) - 14, T2[0], SA_M3['ISO'] + 14, T2[1])
    v('v2', SA_M3['ISO'], _c(T2))
    if eq:                                                # PREB on j9 (T1)
        q.rect('lig', gx(9) - 11, T1[0] - 2, gx(9) + 11, T1[1] + 2)
        v('v0', gx(9), _c(T1))
        v('v1', gx(9), _c(T1))
        q.rect('m1', gx(9) - 9, T1[0] - 5, gx(9) + 9, T1[1] + 5)
        q.rect('m2', gx(9) - 14, T1[0], SA_M3['PREB'] + 14, T1[1])
        v('v2', SA_M3['PREB'], _c(T1))
    # cross-coupling jumpers: own OUT (T4) up/down to the other row's GIN (T5)
    v('v2', out_x, _c(T4))
    v('v2', gin_x, _c(T5))


def make_sa_pair(ly, stdcell_gds, name: str = 'ASAP7_SA_DFF_PAIR') -> Builder:
    """SENSEAMP + 2-fin equalizer + output stage for one column pair (two rows, pair frame).

    Row A: DFFLQNx3 mirrored (CLK = SAEN and D = dq face the SA, QN = rd at the outer edge; x3 for the
           post-layout rd settle into 5 fF), INVxp33 (Q -> dq), SA half with Q as OUT.
    Row B: DECAPx10, INVxp33 (QB -> dqb, load match), SA half with QB as OUT.
    Ports: SA_IN on row A's T1 and SA_INB on row B's T1 (right edge, matching the mux EXIT_M2 track);
    SAEN, ISO, PREB on M3 lines; rd on an M3 stub over the DFF QN pin (RD_M3).
    """
    from .lib import import_cell
    cells = {k: import_cell(ly, stdcell_gds, f'{k}_ASAP7_75t_R')
             for k in ('DFFLQNx3', 'DECAPx10', 'INVxp33')}
    b = Builder(ly, name)
    ra, rb = RowView(b, 0.0, False), RowView(b, ROW_H, True)
    for r in (ra, rb):
        yb = r.y0 + (ROW_H if r.m else 0)
        if r is ra:                                      # DFF mirrored: QN at x 26, D at 891, CLK at 1080
            b.place(cells['DFFLQNx3'], OUTSTAGE_W, yb, mx=True, my=r.m)
        else:
            b.place(cells['DECAPx10'], 0.0, yb, my=r.m)
        b.place(cells['INVxp33'], OUTSTAGE_W, yb, my=r.m)
        # INV A (x 18..36) <- OUT on T4; INV Y (x 126..144) -> dq on T2 (row A)
        r.via('v1', OUTSTAGE_W + 27, _c(T4))
    sx0 = SA_X0
    _sa_row(b, ra, sx0, True, SA_M3['X1'], SA_M3['X2'])
    _sa_row(b, rb, sx0, False, SA_M3['X2'], SA_M3['X1'])
    # row A output stage wiring: dq (INV Y -> DFF D) on T2, SAEN -> DFF CLK on T1, QN -> rd stub on T3
    ra.via('v1', OUTSTAGE_W + 135, _c(T2))
    ra.via('v1', OUTSTAGE_W - 297, _c(T2))
    ra.rect('m2', OUTSTAGE_W - 311, T2[0], OUTSTAGE_W + 149, T2[1])
    ra.via('v1', OUTSTAGE_W - 108, _c(T1))
    ra.rect('m2', OUTSTAGE_W - 122, T1[0], sx0 + SA_M3['SAEN'] + 14, T1[1])
    ra.via('v2', sx0 + SA_M3['SAEN'], _c(T1))
    ra.via('v1', RD_M3, _c(T1))
    ra.rect('m2', RD_M3 - 18, T1[0], RD_M3 + 26, T1[1])
    ra.via('v2', RD_M3, _c(T1))
    ra.rect('m3', RD_M3 - 9, T1[0] - 20, RD_M3 + 9, T1[1] + 20)
    ra.label('m3_pin', 'rd', RD_M3, _c(T1))
    # M3: global SAEN / ISO / PREB lines, pair-local jumpers (n1, X1, X2)
    for net in ('SAEN', 'ISO', 'PREB'):
        x = sx0 + SA_M3[net]
        b.rect('m3', x - 9, -14, x + 9, 2 * ROW_H + 14)
        b.label('m3_pin', net, x, ROW_H)
    for net, (ya, yb) in (('N1', (_c(T1), _c(T1))), ('X1', (_c(T4), _c(T5))), ('X2', (_c(T5), _c(T4)))):
        x = sx0 + SA_M3[net]
        lo, hi = sorted((ra.y(ya), rb.y(yb)))
        b.rect('m3', x - 9, lo - 14, x + 9, hi + 14)
    return b
