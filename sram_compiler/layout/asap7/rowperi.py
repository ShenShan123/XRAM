"""ASAP7 row periphery: the pitch-matched word-line driver slot and its strip under the array (stage 4).

Array frame (bitcell.py): word line ix is the M2 line at x = 108 ix + 54 (two gate tracks per word line), the
array's bottom edge is y = 0 with a GCUT band at -40..-13.5 and gate stubs to -20. The driver strip sits below
it, one 108 nm slot per word line, on the array's fin grating (fins along x, gates along y).

Slot (x 0..108, `rows` standard 270 nm rows, row 0 unmirrored, odd rows mirrored so rails are shared):
  each row is a two-finger inverter on the library INVx2 geometry (gates at x = 27 / 81, 3 N + 3 P fins per
  finger): VSS/VDD source columns at the slot edges x = 0 / 108, shared with the neighbouring slots, the output
  column at x = 54 (N + P LISD joined by an M1 strap that jogs to x = 81 through the middle band). The input
  is one LIG over both gates in the middle band -> V0/M1/V1/M2 pad at x = 27 -> V2 -> an M3 line (x = 27) down
  through every row and out of the slot bottom. Row outputs join on M2 at x = 54 across the shared rails; the
  top row's output continues on M2 as the word line.
A strip is `n` slots with an end cell (dummy gates, substrate and well taps) at each side; the array's M2 VSS
lines are brought down to the strip's top rail, which is VSS when `rows` is even.
"""
from __future__ import annotations

import math

from .lib import CPP, FIN_PITCH, FIN_W, GATE_W, Builder
from .periph import ROW_H, RowView, gx, lisd, row_frame, source, sx

SLOT_W = 2 * CPP                 # 108, one word line
END_W = 3 * CPP                  # 162, matches the array's tap edge column
N_ACT3 = (27.0, 108.0)           # 3-fin bands of the library inverter template
P_ACT3 = (162.0, 243.0)
LIG_Y = (124.0, 146.0)
OUT_V = (49.0, 221.0)            # output V0/V1 centres (row frame)
X_IN, X_OUT = gx(0), sx(1)       # input contact (gate 0) / output column
WL_M2 = (X_OUT - 9.0, X_OUT + 9.0)
IN_M3 = (X_IN - 9.0, X_IN + 9.0)
STRIP_TOP = -67.5                # array y of the strip's top rail: fins continue the array grating (27 k)
ARRAY_BAND = (-40.0, -13.5)      # the array's bottom GCUT band (bitcell.make_test_array)


def _inv_row(r: RowView) -> None:
    """One two-finger inverter row in row-frame coordinates (output at X_OUT, input pad at X_IN)."""
    row_frame(r, SLOT_W, 2)
    r.rect('active', -8, N_ACT3[0], SLOT_W + 8, N_ACT3[1])
    r.rect('active', -8, P_ACT3[0], SLOT_W + 8, P_ACT3[1])
    for i in (0, 2):                                      # shared supply columns
        source(r, i, True, N_ACT3)
        source(r, i, False, P_ACT3)
    lisd(r, 1, N_ACT3)                                    # output column
    lisd(r, 1, P_ACT3)
    for y in OUT_V:                                       # output V0s, 26 nm clear of the rails (M1.S.2)
        r.via('v0', X_OUT, y)
    xo, xj = X_OUT, gx(1)                                 # M1 strap with a jog to x = 81 through the middle band
    r.rect('m1', xo - 9, OUT_V[0] - 14, xo + 9, 94.0)
    r.rect('m1', xo - 9, 76.0, xj + 9, 94.0)
    r.rect('m1', xj - 9, 76.0, xj + 9, 194.0)
    r.rect('m1', xo - 9, 176.0, xj + 9, 194.0)
    r.rect('m1', xo - 9, 176.0, xo + 9, OUT_V[1] + 14)
    # input: LIG over both gates (1 nm past each; 32 nm to the neighbour's), contact stack at gate 0
    r.rect('lig', gx(0) - 11, LIG_Y[0], gx(1) + 11, LIG_Y[1])
    yc = sum(LIG_Y) / 2
    for layer in ('v0', 'v1', 'v2'):
        r.via(layer, X_IN, yc)
    for layer in ('m1', 'm2'):
        r.rect(layer, X_IN - 9, yc - 14, X_IN + 9, yc + 14)


def make_wl_driver(ly, rows: int = 2, name: str | None = None) -> Builder:
    """Word-line driver slot: `rows` stacked two-finger inverter rows (3/3 fins each) in parallel."""
    if rows < 1:
        raise ValueError('rows >= 1')
    b = Builder(ly, name or f'ASAP7_WLDRV_R{rows}')
    h = rows * ROW_H
    for k in range(rows):
        _inv_row(RowView(b, ROW_H * k, k % 2 == 1))       # RowView: y0 = row bottom, odd rows mirrored
    # outputs join on M2 at X_OUT across each shared rail (the V1s nearest the rail, at rail -/+ 49, so no M2
    # runs past a middle band); the top row's output leaves at the slot top
    for k in range(1, rows):
        for y in (ROW_H * k - OUT_V[0], ROW_H * k + OUT_V[0]):
            b.rect('v1', X_OUT - 9, y - 9, X_OUT + 9, y + 9)
        b.rect('m2', WL_M2[0], ROW_H * k - OUT_V[0] - 14, WL_M2[1], ROW_H * k + OUT_V[0] + 14)
    b.rect('v1', X_OUT - 9, h - OUT_V[0] - 9, X_OUT + 9, h - OUT_V[0] + 9)
    b.rect('m2', WL_M2[0], h - OUT_V[0] - 14, WL_M2[1], h + 14)
    b.rect('m3', IN_M3[0], -14, IN_M3[1], h - ROW_H + sum(LIG_Y) / 2 + 14)
    b.label('m2_pin', 'WL', X_OUT, h)
    b.label('m3_pin', 'A', X_IN, -10)
    return b


def driver_cdl(rows: int = 2, name: str | None = None) -> str:
    n3, p3 = 'nmos_rvt w=81n l=20n nfin=3', 'pmos_rvt w=81n l=20n nfin=3'
    L = [f'.SUBCKT {name or f"ASAP7_WLDRV_R{rows}"} A WL VDD VSS']
    for k in range(rows):
        L += [f'MN{k}a WL A VSS VSS {n3}', f'MN{k}b VSS A WL VSS {n3}',
              f'MP{k}a WL A VDD VDD {p3}', f'MP{k}b VDD A WL VDD {p3}']
    L.append('.ENDS')
    return '\n'.join(L) + '\n'


def _end_row(r: RowView) -> None:
    """Strip end (local x -162..0): dummy gates, select flip at x = -54, P+ substrate tap (N band) to VSS and
    N+ well tap (well band) to VDD at the column x = -108, 92 nm from the slot's active (two dummy gates)."""
    for y in (0.0, ROW_H):
        r.rect('m1', -END_W, y - 9, 0, y + 9)
        r.rect('lig', -END_W, y - 8, 0, y + 8)
        r.rect('gcut', -END_W, y - 22, 0, y + 22)
    for xg in (-27.0, -81.0, -135.0):
        r.rect('gate', xg - GATE_W / 2, -5, xg + GATE_W / 2, ROW_H + 5.5)
    r.rect('nselect', -54, 0, 0, ROW_H / 2)
    r.rect('pselect', -54, ROW_H / 2, 0, ROW_H)
    r.rect('pselect', -END_W, 0, -54, ROW_H / 2)
    r.rect('nselect', -END_W, ROW_H / 2, -54, ROW_H)
    r.rect('well', -END_W, ROW_H / 2, 0, ROW_H)
    r.rect('boundary', -END_W, 0, 0, ROW_H)
    xt = -108.0
    r.rect('active', xt - 8, N_ACT3[0], xt + 8, N_ACT3[1])
    r.rect('active', xt - 8, P_ACT3[0], xt + 8, P_ACT3[1])
    r.rect('lisd', xt - 12, 0, xt + 12, N_ACT3[1])
    r.rect('sdt', xt - 12, N_ACT3[0], xt + 12, N_ACT3[1])
    r.via('v0', xt, 0.0)
    r.rect('lisd', xt - 12, P_ACT3[0], xt + 12, ROW_H)
    r.rect('sdt', xt - 12, P_ACT3[0], xt + 12, P_ACT3[1])
    r.via('v0', xt, ROW_H)


def make_strip_end(ly, rows: int = 2, name: str | None = None) -> Builder:
    b = Builder(ly, name or f'ASAP7_WLDRV_END_R{rows}')
    for k in range(rows):
        _end_row(RowView(b, ROW_H * k, k % 2 == 1))
    return b


def place_strip(top: Builder, ly, n: int, rows: int = 2, replica: bool = False) -> dict:
    """Place `n` driver slots and the end cells under an array of `n` word lines (array frame, x = 0 at WL0's
    slot); draw the strip grating, the GCUT join to the array band and the M2 joins. Returns the geometry."""
    if rows % 2:
        raise ValueError('rows must be even: the strip top rail is VSS (array VSS lines land on it)')
    drv = make_wl_driver(ly, rows)
    end = make_strip_end(ly, rows)
    h = rows * ROW_H
    y0 = STRIP_TOP - h
    ns = n + (1 if replica else 0)                         # replica word-line slot after the last word line
    aw = SLOT_W * ns
    for k in range(ns):
        top.place(drv, SLOT_W * k, y0)
    top.place(end, 0.0, y0)
    top.place(end, aw, y0, mx=True)
    xl, xr = -END_W, aw + END_W
    for k in range(rows * 10):                             # one grating, continuing the array's (27 k)
        yc = y0 + 13.5 + FIN_PITCH * k
        top.rect('fin', xl, yc - FIN_W / 2, xr, yc + FIN_W / 2)
    top.rect('gcut', xl, STRIP_TOP + 22, xr, ARRAY_BAND[0])  # join the top rail cut to the array band
    # gate lines are continuous (cut only by GCUT): fill the strip gate ends up to the array's gate stubs
    gates = [SLOT_W * k + g for k in range(ns) for g in (gx(0), gx(1))]
    gates += [-27.0, -81.0, -135.0, aw + 27.0, aw + 81.0, aw + 135.0]
    for x in gates:
        top.rect('gate', x - GATE_W / 2, STRIP_TOP + 5, x + GATE_W / 2, -20.0)
    for k in range(ns):                                    # word lines up to the array's M2 (-14); the replica
        x = SLOT_W * k + X_OUT                             # slot's output continues in the right tap column
        top.rect('m2', x - 9, STRIP_TOP, x + 9, -13.0)
    for k in range(n + 1):                                 # array VSS M2 lines down to the top rail
        x = SLOT_W * k
        top.rect('m2', x - 9, STRIP_TOP - 14, x + 9, -13.0)
        top.rect('v1', x - 9, STRIP_TOP - 9, x + 9, STRIP_TOP + 9)
    return dict(y0=y0, top=STRIP_TOP, height=h, slot_w=SLOT_W, end_w=END_W, slots=ns,
                a_m3_x=[SLOT_W * k + X_IN for k in range(ns)], a_m3_bottom=y0 - 14,
                x_rwl=SLOT_W * n + X_OUT if replica else None)


# ---------------------------------------------------------------- row decoder (library-cell rows under the strip)
# Row stack below the strip (array frame; rails alternate, odd/even rows mirrored so neighbours share rails):
#   D0..D5   NAND3x1 rows: NAND k (WLB_k = NAND3(PLO[k % 8], PHI[k // 8], WLEN_B)) in row k % 6 at x = 108 k - 540,
#            so its Y pin's vertical M1 lies under the slot's M3 input line at x = 108 k + 27
#   band A   M4 bus: PLO0..7 and PHI0.. (3 row heights)
#            each D row starts with a mirrored INVx8 (WLEN_BB -> WLEN_B<r>) driving the row's T5 line
#   P0       AND3x1 x 8 (PLO) on a 432 nm pitch (cell + FILLER), P1: INVx8 (WLEN -> WLEN_BB, far left) | ANDx
#            (PHI) at +108 in the first 2^hi periods | INVx2 (address complements) at +216 in the next periods;
#            every output vertical sits on an x = 108 m + 27 track (free below the NAND rows), inputs on 108 m + 81
#   band B   M4 bus: A0 AB0 A1 AB1 A2 AB2 | A3 AB3 A4 AB4 .. WLEN (3 row heights); address pins at its left end
# M3 verticals (18 wide): NAND A input at x = 108 k - 117 (column k - 2, track 99), B at 108 k - 45 (column
# k - 1, track 63), library pins at their M1 pin centres; M2 jogs on the row tracks (Y pad T2, A jog T3, B jog
# T4, WLEN_B line T5). Every decoder row spans the same x range; gate lines are filled across the bus bands
# (GATE.AUX.2: gate may not be discontinuous). M4 lines (24 wide) sit on the 48 nm routing tracks, lower edge at
# 48 N (M4.AUX.1/2), and span their band's full extent.
LIBC = dict(NAND='NAND3x1', AND3='AND3x1', AND2='AND2x2', INV='INVx2', INVW='INVx8', INVR='INVx8', TAP='TAPCELL',
            FILL='FILLER', FILL5='FILLERxp5')
T2, T3, T4, T5 = (75.0, 93.0), (111.0, 129.0), (147.0, 165.0), (183.0, 201.0)
M4_W, M4_P = 24.0, 48.0
NAND_ROWS = 6                    # NAND3x1 (594 nm) spans 5.5 slots
X_WLEN = -621.0                  # WLEN_BB (inverted WLEN) M3 vertical: P1 INVx4 Y -> every D row's INVx8 A
X_INVR = -1134.0                 # per-row INVx8 (mirrored: Y at x + 27 = -1107, A at x + 513 = -621)


def _mid(t: tuple) -> float:
    return sum(t) / 2


class LibRow:
    """One standard-cell row of library cells in the array frame (x0..x1, TAPCELL at both ends, filled)."""

    def __init__(self, top: Builder, ly, gds, pdk, bottom: float, mirrored: bool, x0: float, x1: float):
        self.top, self.ly, self.gds, self.pdk = top, ly, gds, pdk
        self.bottom, self.m, self.x0, self.x1 = bottom, mirrored, x0, x1
        self.used: list[tuple] = []
        self.insts: list[tuple] = []

    def y(self, v: float) -> float:
        return self.bottom + (ROW_H - v if self.m else v)

    def place(self, cell: str, x: float, mx: bool = False) -> dict:
        from .lib import import_cell, lef_macro
        name = f'{cell}_ASAP7_75t_R'
        c = import_cell(self.ly, self.gds, name)
        info = lef_macro(self.pdk, name)
        w = info['size'][0]
        if x < self.x0 or x + w > self.x1 or x % CPP:
            raise ValueError(f'{cell} at {x} outside the row {self.x0}..{self.x1} or off the gate grid')
        for a, b in self.used:
            if x < b and x + w > a:
                raise ValueError(f'{cell} at {x} overlaps a placed cell at {a}..{b}')
        self.used.append((x, x + w))
        self.insts.append((name, x))
        self.top.place(c, x + (w if mx else 0.0), self.bottom + (ROW_H if self.m else 0.0), mx=mx, my=self.m)
        pins = {}
        for pin, rects in info['pins'].items():
            pins[pin] = [(layer, x + (w - rx1 if mx else rx0), self.y(ry1 if self.m else ry0),
                          x + (w - rx0 if mx else rx1), self.y(ry0 if self.m else ry1))
                         for layer, rx0, ry0, rx1, ry1 in rects]
        return dict(x=x, w=w, pins=pins)

    def finish(self) -> None:
        """TAPCELLs at both ends, fillers in every gap."""
        self.place(LIBC['TAP'], self.x0)
        self.place(LIBC['TAP'], self.x1 - 108.0)
        edges = sorted(self.used)
        for (a0, b0), (a1, b1) in zip(edges, edges[1:]):
            x = b0
            while a1 - x >= 108.0:
                self.place(LIBC['FILL'], x)
                x += 108.0
            if a1 - x == 54.0:
                self.place(LIBC['FILL5'], x)
            elif a1 - x:
                raise ValueError(f'gap {a1 - x} at {x} is not a multiple of 54')

    def via(self, layer: str, x: float, y: float) -> None:
        self.top.rect(layer, x - 9, y - 9, x + 9, y + 9)

    def pad(self, layer: str, x: float, y: float) -> None:
        self.top.rect(layer, x - 9, y - 14, x + 9, y + 14)


def m4_track(y_max: float) -> float:
    """Centre of the highest M4 routing track (lower edge at 48 N, width 24) at or below y_max + 12."""
    return 48.0 * math.floor((y_max - 12.0) / 48.0) + 12.0


def _v3(top: Builder, x: float, y: float) -> None:
    """V3 (18 x 24) at an M3 vertical / M4 line crossing."""
    top.rect('v3', x - 9, y - 12, x + 9, y + 12)


def make_decoder(top: Builder, ly, gds, pdk, n: int, strip: dict, replica: bool = False) -> dict:
    """Place the decoder rows and buses for `n` word lines under the strip. Returns the CDL lines (library
    instances), the pin positions and the geometry."""
    from math import log2
    bits = int(log2(n))
    if 2 ** bits != n or bits < 4 or bits > 6:
        raise ValueError('n must be 16, 32 or 64')
    hi = bits - 3
    y_s0 = strip['y0']
    x_c0 = -486.0                                        # P0 period origin (x_c0 + 297 = 108 m + 27)
    PER = 432.0
    x_inv0 = x_c0 + 216.0 + PER * 2 ** hi
    x_d0 = X_INVR - 108.0
    ns = n + (1 if replica else 0)
    x_d1 = max(SLOT_W * ns + END_W, x_inv0 + PER * (bits - 1) + 216.0 + 108.0,
               (SLOT_W * n - 540.0 + 594.0 + 108.0 + 108.0) if replica else 0.0)   # replica NAND + filler + tap
    cdl: list[str] = []
    # ---- D rows
    drows = [LibRow(top, ly, gds, pdk, y_s0 - ROW_H * (r + 1), r % 2 == 0, x_d0, x_d1) for r in range(NAND_ROWS)]
    band_a_top = y_s0 - ROW_H * NAND_ROWS
    ya0 = m4_track(band_a_top - 96.0)
    ya = {f'PLO{i}': ya0 - M4_P * i for i in range(8)}
    ya.update({f'PHI{j}': ya0 - M4_P * (8 + j) for j in range(2 ** hi)})
    lines_a: dict[str, list[float]] = {k: [] for k in ya}
    c_x_max = {r: X_INVR + 27.0 for r in range(NAND_ROWS)}
    for r, row in enumerate(drows):                      # per-row WLEN_B driver (mirrored INVx8)
        c = row.place(LIBC['INVR'], X_INVR, mx=True)
        cdl.append(f'XINVR{r} WLEN_BB VDD VSS WLEN_B{r} {LIBC["INVR"]}_ASAP7_75t_R')
        y5 = row.y(_mid(T5))
        row.via('v1', X_INVR + 27.0, y5)                 # Y -> T5 line
        ya3 = row.y(_mid(T3))
        row.via('v1', X_WLEN, ya3)                       # A <- WLEN_BB vertical
        row.pad('m2', X_WLEN, ya3)
        row.via('v2', X_WLEN, ya3)
    for k in range(ns):
        r = k % NAND_ROWS
        row = drows[r]
        x = SLOT_W * k - 540.0
        row.place(LIBC['NAND'], x)
        if k < n:
            plo, phi = f'PLO{k % 8}', f'PHI{k // 8}'
        else:                                            # replica word line: A and B tied to VDD
            plo, phi = 'VDD', 'VDD'
        cdl.append(f'XNAND{k} {plo} {phi} WLEN_B{r} VDD VSS WLB{k} {LIBC["NAND"]}_ASAP7_75t_R')
        # Y -> slot input line (M3 at 108 k + 27), pad on T2
        xy, yy = SLOT_W * k + X_IN, row.y(_mid(T2))
        row.via('v1', xy, yy)
        row.pad('m2', xy, yy)
        row.via('v2', xy, yy)
        top.rect('m3', xy - 9, yy - 14, xy + 9, y_s0)
        xa, ya4 = x + 459.0, row.y(_mid(T3))
        xb, yb3 = x + 297.0, row.y(_mid(T4))
        if k < n:
            row.via('v1', xa, ya4)
            row.via('v1', xb, yb3)
            # A (PLO) : V1 at pin x 459, jog on T3 to the vertical at 108 k - 117, down to band A
            xav = SLOT_W * k - 117.0
            top.rect('m2', min(xa, xav) - 14, ya4 - 9, max(xa, xav) + 14, ya4 + 9)
            row.via('v2', xav, ya4)
            top.rect('m3', xav - 9, ya[plo] - 32, xav + 9, ya4 + 14)
            _v3(top, xav, ya[plo])
            lines_a[plo].append(xav)
            # B (PHI) : V1 at pin x 297, jog on T4 to the vertical at 108 k - 45
            xbv = SLOT_W * k - 45.0
            top.rect('m2', min(xb, xbv) - 14, yb3 - 9, max(xb, xbv) + 14, yb3 + 9)
            row.via('v2', xbv, yb3)
            top.rect('m3', xbv - 9, ya[phi] - 32, xbv + 9, yb3 + 14)
            _v3(top, xbv, ya[phi])
            lines_a[phi].append(xbv)
        else:                                            # A, B tied to the VDD rail: T4 jogs (A right into a
            row.place(LIBC['FILL'], x + 594.0)           # filler, B left into the 54 nm gap) + M1 verticals
            y_rail = row.y(ROW_H)                        # (T3 crosses the Y pad on T2; T5 leaves the pin metal)
            yv = row.y(_mid(T4))
            for pin_x, xm in ((xa, x + 594.0 + 27.0), (xb, x - 27.0)):
                row.via('v1', pin_x, yv)
                row.via('v1', xm, yv)
                top.rect('m2', min(pin_x, xm) - 14, yv - 9, max(pin_x, xm) + 14, yv + 9)
                top.rect('m1', xm - 9, min(yv - 14, y_rail - 9), xm + 9, max(yv + 14, y_rail + 9))   # flush with the rail
        # C (WLEN_B): V1 on the row's T5 line
        xc = x + 70.0
        row.via('v1', xc, row.y(_mid(T5)))
        c_x_max[r] = max(c_x_max[r], xc)
    for r, row in enumerate(drows):
        row.finish()
        y5 = row.y(_mid(T5))
        top.rect('m2', X_INVR + 27.0 - 14, y5 - 9, c_x_max[r] + 14, y5 + 9)
    # ---- P rows (below band A)
    p0_bottom = band_a_top - 3 * ROW_H - ROW_H
    p0 = LibRow(top, ly, gds, pdk, p0_bottom, True, x_d0, x_d1)
    band_b_top = p0_bottom - 0.0
    # band B: 2 bits + 1 lines, 2 extra pitches between the bit groups, 12 nm half line, 40 nm to the P1 row
    gap_b = max(3, math.ceil((96 + M4_P * (2 * bits + 2) + 12 + 40) / ROW_H))     # 3 rows at 5 bits, 4 at 6
    p1_bottom = p0_bottom - gap_b * ROW_H - ROW_H
    p1 = LibRow(top, ly, gds, pdk, p1_bottom, False, x_d0, x_d1)
    # band B lines: upper group (bits 0-2) read by P0 from above, lower group (bits 3..) and WLEN by P1 from below
    yb: dict[str, float] = {}
    y = m4_track(band_b_top - 96.0)
    for b in range(3):
        yb[f'A{b}'], yb[f'AB{b}'] = y, y - M4_P
        y -= 2 * M4_P
    y -= 2 * M4_P
    for b in range(3, bits):
        yb[f'A{b}'], yb[f'AB{b}'] = y, y - M4_P
        y -= 2 * M4_P
    yb['WLEN'] = y
    if y - 12 < p1_bottom + ROW_H + 40:
        raise ValueError('band B does not fit')
    lines_b: dict[str, list[float]] = {k: [] for k in yb}

    def pin_v1(row: LibRow, rects, x: float, track: tuple) -> float:
        """V1 + M2 pad at (x, track) on an M1 pin; returns y."""
        yv = row.y(_mid(track))
        ok = any(l == 'M1' and x0 <= x - 9 and x + 9 <= x1 and y0 <= yv - 9 and yv + 9 <= y1
                 for l, x0, y0, x1, y1 in rects)
        if not ok:
            raise ValueError(f'V1 at ({x}, {yv}) is not inside the pin {rects}')
        row.via('v1', x, yv)
        row.pad('m2', x, yv)
        row.via('v2', x, yv)
        return yv

    # P0: AND3x1 i -> PLO i (A = bit 0, B = bit 1, C = bit 2), inputs down to band B, output up to band A
    for i in range(8):
        x = x_c0 + PER * i
        c = p0.place(LIBC['AND3'], x)
        nets = [f'A{b}' if (i >> b) & 1 else f'AB{b}' for b in range(3)]
        cdl.append(f'XPLO{i} {nets[0]} {nets[1]} {nets[2]} VDD VSS PLO{i} {LIBC["AND3"]}_ASAP7_75t_R')
        for pin, net, xp in zip('ABC', nets, (81.0, 135.0, 189.0)):
            yv = pin_v1(p0, c['pins'][pin], x + xp, T4)
            top.rect('m3', x + xp - 9, yb[net] - 32, x + xp + 9, yv + 14)
            _v3(top, x + xp, yb[net])
            lines_b[net].append(x + xp)
        yv = pin_v1(p0, c['pins']['Y'], x + 297.0, T4)
        top.rect('m3', x + 288.0, yv - 14, x + 306.0, ya[f'PLO{i}'] + 32)
        _v3(top, x + 297.0, ya[f'PLO{i}'])
        lines_a[f'PLO{i}'].append(x + 297.0)
    p0.finish()
    # P1: INVx8 (WLEN -> WLEN_BB) at the far left (Y under the X_WLEN vertical), PHI cells, address inverters
    x_w = X_WLEN - 513.0
    c = p1.place(LIBC['INVW'], x_w)
    cdl.append(f'XINVW WLEN VDD VSS WLEN_BB {LIBC["INVW"]}_ASAP7_75t_R')
    yv = pin_v1(p1, c['pins']['A'], x_w + 27.0, T3)
    top.rect('m3', x_w + 18.0, yv - 14, x_w + 36.0, yb['WLEN'] + 32)
    _v3(top, x_w + 27.0, yb['WLEN'])
    lines_b['WLEN'].append(x_w + 27.0)
    yv = pin_v1(p1, c['pins']['Y'], X_WLEN, T4)
    top.rect('m3', X_WLEN - 9, yv - 14, X_WLEN + 9, drows[0].y(_mid(T3)) + 14)
    if hi == 1:
        raise NotImplementedError('16 rows: PHI from the address lines is not wired yet')
    cell = LIBC['AND2'] if hi == 2 else LIBC['AND3']
    xpins = (135.0, 27.0) if hi == 2 else (81.0, 135.0, 189.0)
    for j in range(2 ** hi):
        x = x_c0 + 108.0 + PER * j
        c = p1.place(cell, x)
        nets = [f'A{3 + b}' if (j >> b) & 1 else f'AB{3 + b}' for b in range(hi)]
        cdl.append(f'XPHI{j} {" ".join(nets)} VDD VSS PHI{j} {cell}_ASAP7_75t_R')
        for pin, net, xp in zip('ABC', nets, xpins):
            yv = pin_v1(p1, c['pins'][pin], x + xp, T4)
            top.rect('m3', x + xp - 9, yv - 14, x + xp + 9, yb[net] + 32)
            _v3(top, x + xp, yb[net])
            lines_b[net].append(x + xp)
        yv = pin_v1(p1, c['pins']['Y'], x + 297.0, T4)
        top.rect('m3', x + 288.0, yv - 14, x + 306.0, ya[f'PHI{j}'] + 32)
        _v3(top, x + 297.0, ya[f'PHI{j}'])
        lines_a[f'PHI{j}'].append(x + 297.0)
    for b in range(bits):
        x = x_inv0 + PER * b
        c = p1.place(LIBC['INV'], x)
        cdl.append(f'XINV{b} A{b} VDD VSS AB{b} {LIBC["INV"]}_ASAP7_75t_R')
        for pin, net, xp in (('A', f'A{b}', 27.0), ('Y', f'AB{b}', 135.0)):
            yv = pin_v1(p1, c['pins'][pin], x + xp, T4)
            top.rect('m3', x + xp - 9, yv - 14, x + xp + 9, yb[net] + 32)
            _v3(top, x + xp, yb[net])
            lines_b[net].append(x + xp)
    p1.finish()
    # ---- M4 lines: every line of a band spans the band's full extent (no partial tracks)
    xa0 = min(min(xs) for xs in lines_a.values() if xs) - 30
    xa1 = max(max(xs) for xs in lines_a.values() if xs) + 30
    for net in lines_a:
        top.rect('m4', xa0, ya[net] - M4_W / 2, xa1, ya[net] + M4_W / 2)
    x_pin = x_d0 + 48.0
    xb1 = max(max(xs) for xs in lines_b.values() if xs) + 30
    pins = {}
    for net in lines_b:
        top.rect('m4', x_pin, yb[net] - M4_W / 2, xb1, yb[net] + M4_W / 2)
        if (net.startswith('A') and 'B' not in net) or net == 'WLEN':
            top.label('m4_pin', net, x_pin + 20, yb[net])
            pins[net] = (x_pin + 20, yb[net])
    # ---- gate lines across the two bus bands (collinear gate ends must be joined)
    for j in range(int((x_d1 - x_d0) // CPP)):
        xg = x_d0 + gx(j)
        top.rect('gate', xg - GATE_W / 2, p0_bottom + ROW_H, xg + GATE_W / 2, band_a_top)
        top.rect('gate', xg - GATE_W / 2, p1_bottom + ROW_H, xg + GATE_W / 2, p0_bottom)
    # TAPCELL and FILLER cells have no devices and no CDL subcircuit
    bottom = p1_bottom
    rails = [(y_s0 - ROW_H * r, 'VSS' if r % 2 == 0 else 'VDD') for r in range(NAND_ROWS + 1)]
    rails += [(p0_bottom, 'VDD'), (p0_bottom + ROW_H, 'VSS'), (p1_bottom, 'VSS'), (p1_bottom + ROW_H, 'VDD')]
    return dict(cdl=cdl, pins=pins, bottom=bottom, rails=rails, x_min=x_d0, x_max=x_d1, lines_a=ya, lines_b=yb)
