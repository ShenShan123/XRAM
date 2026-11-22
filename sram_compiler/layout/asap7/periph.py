"""ASAP7 column-periphery leaf cells on the 7.5-track standard-cell template (standard, non-SRAM rules).

Row frame: 270 nm tall, fins at 13.5 + 27 k, VSS rail (M1 + LIG) at y = 0, VDD rail at y = 270, gates at
x = 27 + 54 j, source/drain columns at x = 54 i, dummy gates at the cell edges (the library's convention, so
the cells abut library cells). Rows are mirrored like the array columns; a periphery row sits at array-column
frame y - 13.5, so its fins continue the array's fin grating. In an unmirrored row over an unmirrored
(even) array column the bit lines arrive on M1 at row-frame y = 75..93 (BL) and 204..222 (BLB) and leave each
cell at its right edge (towards the array). Rows mirror about axes 13.5 nm from the array columns' axes, so a
mirrored (odd) row sees its column's BL/BLB at row-frame 48..66 / 177..195: the cells here cover even rows only;
odd rows need their own variant (or a bit-line jog), not verified yet.

Patterns copied from the library (asap7sc7p5t_28 INVx1 / NAND2xp33): 24 nm LISD columns 5 nm from the gates,
SDT over the active part, gate contacts as LIG + V0 away from adjacent LISD, 18 nm M1/V0, LIG + M1 rails.
"""
from __future__ import annotations

from .lib import CPP, FIN_PITCH, FIN_W, GATE_W, Builder

ROW_H = 270.0
BL_Y = (75.0, 93.0)       # array BL M1 track in the row frame
BLB_Y = (204.0, 222.0)    # array BLB M1 track in the row frame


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


def make_precharge(ly, fins: int = 4, name: str | None = None) -> Builder:
    """PRECHARGE (M1 BL pull-up, M2 BLB pull-up, M3 equaliser; gates on PREB), one all-PMOS row.

    Diffusion: VDD (x=54) | PREB | BL (108) | PREB | BLB (162) | PREB | VDD (216); dummy gates at 27 / 243.
    The whole row is N-well + PSELECT. PREB: LIG strip below the active, V0 -> M1 pad -> V1 -> M2 line
    at x = 135 (runs along y through all rows). VDD sources: LISD to the top rail.
    """
    if not 1 <= fins <= 4:
        raise ValueError('precharge cell holds 1..4 fins')
    w = 5 * CPP                                        # 270
    b = Builder(ly, name or f'ASAP7_PRECHARGE_F{fins}')
    frame(b, w)
    b.rect('well', 0, 0, w, ROW_H)
    b.rect('pselect', 0, 0, w, ROW_H)
    act = (108.0, 108.0 + FIN_PITCH * fins)             # fins 4 .. 3+fins
    b.rect('active', 46, act[0], 224, act[1])
    gates(b, range(5))
    sd(b, 1, act, (act[0], ROW_H))                     # VDD
    sd(b, 2, act, (BL_Y[0], act[1]))                   # BL
    sd(b, 3, act, (act[0], BLB_Y[1]))                  # BLB
    sd(b, 4, act, (act[0], ROW_H))                     # VDD
    rail_v0(b, 1, ROW_H)
    rail_v0(b, 4, ROW_H)
    v0_sd(b, 2, BL_Y[0])
    v0_sd(b, 3, BLB_Y[0])
    b.rect('m1', 94, BL_Y[0], w, BL_Y[1])
    b.rect('m1', 148, BLB_Y[0], w, BLB_Y[1])
    # PREB: one LIG over the three device gates, landed at the middle gate
    b.rect('lig', 70, 31, 200, 49)
    b.rect('v0', 126, 29, 144, 51)
    b.rect('m1', 110, 29, 160, 51)
    b.rect('v1', 126, 31, 144, 49)
    b.rect('m2', 126, -14, 144, ROW_H + 14)
    for text, layer, x, y in (('BL', 'm1_pin', w - 10, 84), ('BLB', 'm1_pin', w - 10, 213),
                              ('PREB', 'm2_pin', 135, 135), ('VDD', 'm1_pin', 10, ROW_H), ('VSS', 'm1_pin', 10, 0)):
        b.label(layer, text, x, y)
    return b
