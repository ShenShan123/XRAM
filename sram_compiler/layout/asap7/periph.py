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
Vias are 18 x 18 on 18 nm lines with a 5 nm end cap (as in the library cells); V0/V1/V2 may stack
(DRC-probed), and the SA and rd landings do.

Patterns copied from the library (asap7sc7p5t_28 INVx1 / NAND2xp33 / DHLx1): 24 nm LISD columns 5 nm from the
gates, SDT over the active part, gate contacts as LIG + V0 away from adjacent LISD, LIG + M1 rails.
"""
from __future__ import annotations

from pathlib import Path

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
WD_FINGERS = 4                # 2-fin fingers per tristate stack: 4 -> 8-fin stacks (stage 3c), 2 -> the 3b 4-fin


def tri_width(fingers: int = WD_FINGERS) -> float:
    return (2 * fingers + 2) * CPP


def tri_contacts(fingers: int = WD_FINGERS) -> dict:
    """V1 landings of make_tristate, cell x: EXIT_M2 ENL, MID_M2 ENB, MID2_M2 D (data gates), OUT straps.
    Finger pair k (k = 0 .. fingers/2 - 1) repeats the first pair 4 CPP to the right."""
    ks = [4 * CPP * k for k in range(fingers // 2)]
    return dict(ENL=[118.0 + d for d in ks], ENB=[206.0 + d for d in ks],
                D=sorted([81.0 + d for d in ks] + [243.0 + d for d in ks]), OUT=[162.0 + d for d in ks])


def make_tristate(ly, out: str = 'BL', name: str | None = None, fingers: int = WD_FINGERS) -> Builder:
    """One write-driver tristate (2-fin fingers sharing the output, `fingers` per stack device), one row.

    One finger pair (4 CPP): P: VDD | D | int1 | ENB | OUT | ENB | int1' | D | VDD
                            N: VSS | D | int2 | ENL | OUT | ENL | int2' | D | VSS
    j: 1 D | 2 EN | 3 EN | 4 D;  i: 1 src | 2 int | 3 OUT | 4 int | 5 src. Further pairs repeat 4 CPP to the right
    and share the source column; dummies at j0 and the last gate.
    The EN gates (j2, j3) are cut: an N LIG strip (ENL, contacted left over i2) and a P LIG strip (ENB, contacted
    right over i4). The D gates are contacted on their own LIGs, j1 at the P-strip height and j4 at the N-strip
    height (LIG.S.1 checks corners), and lift to MID2_M2. OUT lands on BL_Y (out='BL') or BLB_Y (out='BLB').
    V1 landings: tri_contacts(fingers).
    """
    if fingers not in (2, 4):
        raise ValueError('tristate fingers: 2 or 4')
    b = Builder(ly, name or f'ASAP7_WD_TRI_{out}' + ('' if fingers == 2 else f'_F{fingers}'))
    r = RowView(b, 0.0, False)
    n_i = 2 * fingers + 1                                 # last S/D column
    row_frame(r, tri_width(fingers), n_i + 1)
    active(r, 1, n_i, N_ACT)
    active(r, 1, n_i, P_ACT)
    yn2, ym, ym2 = sum(EXIT_M2) / 2, sum(MID_M2) / 2, sum(MID2_M2) / 2
    for k in range(fingers // 2):
        o, d = 4 * k, 4 * CPP * k
        for i in (1 + o, 5 + o):
            source(r, i, True, N_ACT)
            source(r, i, False, P_ACT)
        for i in (2 + o, 4 + o):
            lisd(r, i, N_ACT)
            lisd(r, i, P_ACT)
        if out == 'BL':
            strap(r, 3 + o, 49, 202.5, v1s=(sum(BL_Y) / 2,))
        else:
            strap(r, 3 + o, 49, 213, p_lisd_low=P_LIG[1] + 14, v1s=(sum(BLB_Y) / 2,))
        r.rect('gcut', gx(2 + o) - 27, GCUT_MID[0], gx(3 + o) + 27, GCUT_MID[1])
        # ENL: N strip over j2..j3, contact over i2 -> EXIT_M2
        r.rect('lig', gx(1 + o) + 27, N_LIG[0], gx(3 + o) + 11, N_LIG[1])
        x = 118.0 + d
        r.via('v0', x, sum(N_LIG) / 2)
        r.rect('m1', x - 9, yn2 - 14, x + 9, sum(N_LIG) / 2 + 14)
        r.via('v1', x, yn2)
        # ENB: P strip over j2..j3, contact over i4 -> MID_M2
        r.rect('lig', gx(2 + o) - 11, P_LIG[0], gx(4 + o) - 27, P_LIG[1])
        x = 206.0 + d
        r.via('v0', x, sum(P_LIG) / 2)
        r.rect('m1', x - 9, ym - 14, x + 9, sum(P_LIG) / 2 + 14)
        r.via('v1', x, ym)
        # data gates: j1 at the P-strip height, j4 at the N-strip height, both lift to MID2_M2
        for x, lig in ((81.0 + d, P_LIG), (243.0 + d, N_LIG)):
            r.rect('lig', x - 11, lig[0], x + 11, lig[1])
            r.via('v0', x, sum(lig) / 2)
            r.rect('m1', x - 9, min(ym2, sum(lig) / 2) - 14, x + 9, max(ym2, sum(lig) / 2) + 14)
            r.via('v1', x, ym2)
    return b


def wd_geometry(fingers: int = WD_FINGERS) -> tuple:
    """(WD_X, WD_W, WD_M3) of make_wd_pair: cell origins (INVD mirrored, occupying TRI1 end .. INVD), pair width,
    M3 line x (SEL0/SEL1/WEN over the NAND, DIN over the second tristate's first data gate pair)."""
    tw = tri_width(fingers)
    x = dict(NAND=0.0, INVE=324.0)
    x['TRI1'] = x['INVE'] + WD_CELL_W[WD_CELLS['INVE']]
    x['INVD'] = x['TRI1'] + tw + WD_CELL_W[WD_CELLS['INVD']]
    x['TRI2'] = x['INVD']
    return x, x['TRI2'] + tw, dict(SEL0=90.0, SEL1=126.0, WEN=207.0, DIN=x['TRI2'] + 136.0)


# enable path (NAND -> ENB, INVE -> EN_loc) and data inverter (INVD); widths in nm. Stage 3c: NAND2x1 / INVx2 for
# the 8-fin stacks' doubled EN gate load (NAND2xp67 / INVx1 left EN_loc 39-41 ps behind W_EN at SS, later than the
# 30-ps WL lead, and 24-29 ps into the precharge after W_EN fell)
WD_CELLS = dict(NAND='NAND2x1_ASAP7_75t_R', INVE='INVx2_ASAP7_75t_R', INVD='INVx1_ASAP7_75t_R')
WD_CELL_W = {'NAND2x1_ASAP7_75t_R': 324.0, 'INVx2_ASAP7_75t_R': 216.0, 'INVx1_ASAP7_75t_R': 162.0}
WD_X, WD_W, WD_M3 = wd_geometry()


def _wd_row(b: Builder, r: RowView, cells: dict, sel_x: float, fingers: int) -> None:
    """One column's WRITEDRIVER_SEL: NAND (A = SEL, B = W_EN) -> ENB, INVE -> ENL, tristate BL,
    INVD (DIN -> DINB, mirrored), tristate BLB (WD_CELLS); M2 links on EXIT/MID/MID2, BL/BLB tracks through.
    (Post-layout sizing: NAND2xp33 / INVxp33 left EN_loc 43 ps behind W_EN at TT on the extracted slice.)"""
    wx, ww, wm3 = wd_geometry(fingers)
    tc = tri_contacts(fingers)
    m = r.m
    yb = r.y0 if not m else r.y0 + ROW_H
    b.place(cells['NAND'], wx['NAND'], yb, my=m)
    b.place(cells['INVE'], wx['INVE'], yb, my=m)
    b.place(cells['TRI_BL'], wx['TRI1'], yb, my=m)
    b.place(cells['INVD'], wx['INVD'], yb, mx=True, my=m)
    b.place(cells['TRI_BLB'], wx['TRI2'], yb, my=m)
    ye, ym, ym2 = sum(EXIT_M2) / 2, sum(MID_M2) / 2, sum(MID2_M2) / 2
    t1, t2 = wx['TRI1'], wx['TRI2']
    # NAND2x1 pins: A (x 27, 65..236) = SEL on MID (arrives from the mux), B (x 243, 106..200) = W_EN on MID2,
    # Y (x 297) = ENB on MID
    r.rect('m2', 0, MID_M2[0], sel_x + 14, MID_M2[1])
    r.via('v1', 27, ym)
    r.via('v2', sel_x, ym)
    r.via('v1', 243, ym2)
    r.rect('m2', wm3['WEN'] - 14, MID2_M2[0], 257, MID2_M2[1])
    r.via('v2', wm3['WEN'], ym2)
    # ENB: NAND Y -> INVE A -> tristate P strips
    for x in (297, wx['INVE'] + 27):
        r.via('v1', x, ym)
    r.rect('m2', 283, MID_M2[0], t2 + tc['ENB'][-1] + 14, MID_M2[1])
    # ENL: INVE Y -> tristate N strips
    r.via('v1', wx['INVE'] + 135, ye)
    r.rect('m2', wx['INVE'] + 121, EXIT_M2[0], t2 + tc['ENL'][-1] + 14, EXIT_M2[1])
    # DINB: INVD Y (x INVD - 135) -> TRI1 data gates; DIN: INVD A (x INVD - 27) -> TRI2 data gates + M3 stub
    r.via('v1', wx['INVD'] - 135, ym2)
    r.rect('m2', t1 + tc['D'][0] - 14, MID2_M2[0], wx['INVD'] - 121, MID2_M2[1])
    r.via('v1', wx['INVD'] - 27, ym2)
    r.rect('m2', wx['INVD'] - 41, MID2_M2[0], t2 + tc['D'][-1] + 14, MID2_M2[1])
    r.via('v2', wm3['DIN'], ym2)
    # bit-line tracks through the whole row
    bl_tracks_row(r, 0, ww)


def bl_tracks_row(r: RowView, x0: float, x1: float) -> None:
    r.rect('m2', x0, BL_Y[0], x1, BL_Y[1])
    r.rect('m2', x0, BLB_Y[0], x1, BLB_Y[1])


def make_wd_pair(ly, stdcell_gds, name: str | None = None, fingers: int = WD_FINGERS) -> Builder:
    """WRITEDRIVER_SEL for one column pair (two rows, pair frame; row B mirrored). Library cells WD_CELLS
    from `stdcell_gds`; tristate stacks of `fingers` 2-fin fingers. Ports: BL0/BLB0 (row A), BL1/BLB1 (row B) on
    the M2 tracks at both edges; W_EN, SEL0, SEL1 on M3 lines (SEL also on each row's MID_M2 stub at the left
    edge, from the mux) and DIN on an M3 stub joining both rows (wd_geometry)."""
    from .lib import import_cell
    wm3 = wd_geometry(fingers)[2]
    cells = {k: import_cell(ly, stdcell_gds, v) for k, v in WD_CELLS.items()}
    cells.update(TRI_BL=make_tristate(ly, 'BL', fingers=fingers), TRI_BLB=make_tristate(ly, 'BLB', fingers=fingers))
    b = Builder(ly, name or 'ASAP7_WD_SEL_PAIR' + ('' if fingers == 2 else f'_F{fingers}'))
    _wd_row(b, RowView(b, 0.0, False), cells, wm3['SEL0'], fingers)
    _wd_row(b, RowView(b, ROW_H, True), cells, wm3['SEL1'], fingers)
    for net in ('WEN', 'SEL0', 'SEL1'):
        b.rect('m3', wm3[net] - 9, -14, wm3[net] + 9, 2 * ROW_H + 14)
        b.label('m3_pin', net, wm3[net], ROW_H)
    ym2 = sum(MID2_M2) / 2
    b.rect('m3', wm3['DIN'] - 9, ym2 - 14, wm3['DIN'] + 9, 2 * ROW_H - ym2 + 14)
    b.label('m3_pin', 'DIN', wm3['DIN'], ROW_H)
    return b


# ---------------------------------------------------------------- sense amplifier + output DFF (one column pair)
# Compact SA half-row (stage 3c): N and P devices share the gate columns (cut gates where their nets differ), so
# OUT/GIN stay inside a 9-CPP row. M2 tracks (row frame) through the SA region (no bit lines here):
T1, T2, T3, T4 = (39.0, 57.0), (75.0, 93.0), (111.0, 129.0), (147.0, 165.0)
TP = (211.0, 229.0)           # P-region track (V0 + V1 stacked on the P LISD)
OUTSTAGE_W = 1188.0           # DFFLQNx3 (row A) / DECAPx10 (row B)
OUT_FLAVOUR = 'SL'            # Vt flavour of the output stage (INVxp33 x2, DFFLQNx3): stage 3d, rd at SS
SA_X0 = OUTSTAGE_W + 162.0    # SA origin (after the INVxp33)
SA_W = 9 * CPP                # 486
# M3 x (SA-local): global SAEN / PREB (equalizer) / ISO lines, pair jumpers N1 (n1), X1 (row A OUT -> row B GIN),
# X2 (row B OUT -> row A GIN)
SA_M3 = dict(SAEN=-90.0, PREB=20.0, X1=145.0, X2=185.0, N1=300.0, ISO=420.0)
RD_M3 = 26.0                  # rd stub (pair-cell x, on the mirrored DFF's QN pin at the outer edge)


def _c(t: tuple) -> float:
    return sum(t) / 2


def _sa_row(b: Builder, r: RowView, x0: float, eq: bool, x_out: float, x_gin: float) -> None:
    """Half of SENSEAMP (+M8 when eq) in one row, SA-local x (+x0). OUT/GIN are Q/QB (row A, eq=True) or QB/Q.

    S/D i:  1     2     3     4     5     6     7     8
      P    GIN   OUT   VDD   OUT   IN    OUT   IN    -        (GIN only with eq)
      N     -    VSS   n1    OUT   n1    OUT   n1    VSS
    gate j:   1      2      3      4      5      6      7
      P     PREB   GIN    GIN    ISO    ISO    ISO     -       M8 | M2 x2 | M5 x3
      N      -     SAEN   GIN    GIN    GIN    GIN    SAEN     M7 x2, M1 x4
    j3 is shared (uncut); j2 and j4..j6 are cut at GCUT_MID; j1 (PREB) and j7 (SAEN) carry one device each.
    LIG: N band  PREB j1 | SAEN j2 | GIN j3..j6 | SAEN j7;  P band  GIN j2..j3 (joins j2-P through j3) | ISO j4..j6.
    Straps (N + P OUT) at i4 and i6; P OUT at i2 and the IN/GIN columns stack V0 + V1 on the TP track.
    M2: T1 n1 (+ PREB stub, + IN at the right edge for the mux), T2 OUT (straps), T3 SAEN, T4 GIN | ISO,
        TP OUT (P i2 -> output INV) | IN (-> M1 jog at x 459 -> T1).
    x_out / x_gin: SA-local x of this row's X jumpers (V2 on its OUT T2 + TP, and on its GIN T4).
    """
    class X(RowView):
        def rect(self, layer, xa, ya, xb, yb):
            RowView.rect(self, layer, xa + x0, ya, xb + x0, yb)

    q = X(b, r.y0, r.m)
    row_frame(q, SA_W, 9)
    active(q, 2, 8, N_ACT)
    active(q, 1 if eq else 2, 7, P_ACT)
    yt1, yt2, yt3, yt4, ytp = _c(T1), _c(T2), _c(T3), _c(T4), _c(TP)
    ynl, ypl = _c(N_LIG), _c(P_LIG)

    def pad(x, ya, yb):                                   # M1 pad covering vias at ya and yb (5 nm end caps)
        q.rect('m1', x - 9, min(ya, yb) - 14, x + 9, max(ya, yb) + 14)
    # --- S/D
    for i in (2, 8):
        source(q, i, True, N_ACT)                         # VSS
    source(q, 3, False, P_ACT)                            # VDD
    for i in (3, 5, 7):                                   # n1: V0 + V1 stacked on T1
        lisd(q, i, N_ACT)
        q.via('v0', sx(i), yt1)
        q.via('v1', sx(i), yt1)
        pad(sx(i), yt1, yt1)
    for i in (4, 6):                                      # OUT straps: V1 on T2
        strap(q, i, 49, 216, v1s=(yt2,))
    stacks = [(2, 'OUT'), (5, 'IN'), (7, 'IN')] + ([(1, 'GIN')] if eq else [])
    for i, _ in stacks:                                   # P stacks on the TP track
        lisd(q, i, P_ACT)
        q.via('v0', sx(i), ytp)
        if i == 1:                                        # GIN-eq drops to T4 (TP carries OUT here)
            q.via('v1', sx(i), yt4)
            pad(sx(i), yt4, ytp)
        else:
            q.via('v1', sx(i), ytp)
            pad(sx(i), ytp, ytp)
    # --- gates: cuts, LIG, contacts
    q.rect('gcut', gx(2) - 27, GCUT_MID[0], gx(2) + 27, GCUT_MID[1])
    q.rect('gcut', gx(4) - 27, GCUT_MID[0], gx(6) + 27, GCUT_MID[1])
    lig_n = [(gx(2) - 11, gx(2) + 11), (gx(3) - 11, gx(6) + 11), (gx(7) - 11, gx(7) + 11)]
    if eq:
        lig_n.append((gx(1) - 11, gx(1) + 11))
    for xa, xb in lig_n:
        q.rect('lig', xa, N_LIG[0], xb, N_LIG[1])
    q.rect('lig', gx(2) - 11, P_LIG[0], gx(3) + 11, P_LIG[1])          # GIN (P) j2..j3
    q.rect('lig', gx(4) - 11, P_LIG[0], gx(6) + 26, P_LIG[1])          # ISO j4..j6, contact past j6
    for x in (gx(2), gx(7)):                              # SAEN -> T3
        q.via('v0', x, ynl)
        q.via('v1', x, yt3)
        pad(x, ynl, yt3)
    q.via('v0', sx(5), ynl)                               # GIN -> T4
    q.via('v1', sx(5), yt4)
    pad(sx(5), ynl, yt4)
    xi = gx(6) + 16                                       # ISO -> T4
    q.via('v0', xi, ypl)
    q.via('v1', xi, yt4)
    q.rect('m1', xi - 9, min(ypl, yt4) - 14, xi + 9, max(ypl, yt4) + 14)
    if eq:                                                # PREB -> T1
        q.via('v0', gx(1), ynl)
        q.via('v1', gx(1), yt1)
        pad(gx(1), yt1, ynl)
        q.rect('m2', SA_M3['PREB'] - 14, T1[0], gx(1) + 14, T1[1])
        q.via('v2', SA_M3['PREB'], yt1)
    # IN: M1 jog at x 459 from TP down to T1, which continues into the mux (its EXIT_M2 track)
    xj = gx(8)
    q.via('v1', xj, ytp)
    q.via('v1', xj, yt1)
    pad(xj, yt1, ytp)
    # --- M2
    q.rect('m2', sx(3) - 14, T1[0], sx(7) + 14, T1[1])                 # n1
    q.via('v2', SA_M3['N1'], yt1)
    q.rect('m2', xj - 14, T1[0], SA_W, T1[1])                          # IN -> mux
    q.rect('m2', min(x_out, sx(4)) - 14, T2[0], sx(6) + 14, T2[1])     # OUT straps
    q.rect('m2', SA_M3['SAEN'] - 14, T3[0], gx(7) + 14, T3[1])         # SAEN
    q.via('v2', SA_M3['SAEN'], yt3)
    q.rect('m2', sx(1) - 14, T4[0], sx(5) + 14, T4[1])                 # GIN
    q.rect('m2', xi - 14, T4[0], SA_M3['ISO'] + 14, T4[1])             # ISO
    q.via('v2', SA_M3['ISO'], yt4)
    q.rect('m2', -149.0, TP[0], max(x_out, sx(2)) + 14, TP[1])         # OUT: P i2 -> output INV A
    q.rect('m2', sx(5) - 14, TP[0], xj + 14, TP[1])                    # IN
    # X jumper landings
    q.via('v2', x_out, yt2)
    q.via('v2', x_out, ytp)
    q.via('v2', x_gin, yt4)


def flavour_gds(stdcell_gds, flavour: str):
    """The asap7sc7p5t_28 GDS of Vt `flavour` (R, L, SL) next to the R file."""
    p = Path(stdcell_gds)
    return p.with_name(p.name.replace('_R_', f'_{flavour}_'))


def make_sa_pair(ly, stdcell_gds, name: str = 'ASAP7_SA_DFF_PAIR', out_flavour: str = OUT_FLAVOUR) -> Builder:
    """SENSEAMP + 2-fin equalizer + output stage for one column pair (two rows, pair frame).

    Row A: DFFLQNx3 mirrored (CLK = SAEN and D = dq face the SA, QN = rd at the outer edge; x3 for the
           post-layout rd settle into 5 fF), INVxp33 (Q -> dq), SA half with Q as OUT (and the equalizer).
    Row B: DECAPx10, INVxp33 (QB -> dqb, load match), SA half with QB as OUT.
    Ports: SA_IN on row A's T1 and SA_INB on row B's T1 (right edge, matching the mux EXIT_M2 track);
    SAEN, ISO, PREB on M3 lines; rd on an M3 stub over the DFF QN pin (RD_M3).
    out_flavour: Vt flavour of the output stage (INVxp33 x2, DFFLQNx3), R / L / SL; the DECAP stays R.
    """
    from .lib import import_cell
    cells = {'DECAPx10': import_cell(ly, stdcell_gds, 'DECAPx10_ASAP7_75t_R')}
    cells.update({k: import_cell(ly, flavour_gds(stdcell_gds, out_flavour), f'{k}_ASAP7_75t_{out_flavour}')
                  for k in ('DFFLQNx3', 'INVxp33')})
    b = Builder(ly, name)
    ra, rb = RowView(b, 0.0, False), RowView(b, ROW_H, True)
    for r in (ra, rb):
        yb = r.y0 + (ROW_H if r.m else 0)
        if r is ra:                                      # DFF mirrored: QN at x 26, D at 891, CLK at 1080
            b.place(cells['DFFLQNx3'], OUTSTAGE_W, yb, mx=True, my=r.m)
        else:
            b.place(cells['DECAPx10'], 0.0, yb, my=r.m)
        b.place(cells['INVxp33'], OUTSTAGE_W, yb, my=r.m)
        r.via('v1', OUTSTAGE_W + 27, _c(TP))             # INV A (x 18..36) <- OUT on TP
    sx0 = SA_X0
    _sa_row(b, ra, sx0, True, SA_M3['X1'], SA_M3['X2'])
    _sa_row(b, rb, sx0, False, SA_M3['X2'], SA_M3['X1'])
    # row A output stage wiring: dq (INV Y -> DFF D) on T2 (the DFF's own M2 occupies T4 there),
    # SAEN -> DFF CLK on T1, QN -> rd stub on T1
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
    # M3: global SAEN / ISO / PREB lines, pair-local jumpers (N1, X1, X2)
    for net in ('SAEN', 'ISO', 'PREB'):
        x = sx0 + SA_M3[net]
        b.rect('m3', x - 9, -14, x + 9, 2 * ROW_H + 14)
        b.label('m3_pin', net, x, ROW_H)
    for net, ya, yb in (('N1', _c(T1), _c(T1)), ('X1', _c(T2), _c(T4)), ('X2', _c(T4), _c(T2))):
        x = sx0 + SA_M3[net]
        lo, hi = sorted((ra.y(ya), rb.y(yb)))
        b.rect('m3', x - 9, lo - 14, x + 9, hi + 14)
    return b
