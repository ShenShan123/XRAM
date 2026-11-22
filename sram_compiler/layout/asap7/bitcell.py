"""ASAP7 6T "122" bitcell (PU 1 fin, PG 2 fins, PD 2 fins, SRAM Vt) and a test array.

Frame W x H = 108 x 270 nm: 2 gate pitches by 10 fin pitches, top/bottom
boundaries centred on a fin (SRAM rule set, SRAMDRC + SRAMVT over the cell).
Fins and bit lines run along x, gates and word lines along y. The cell is
point-symmetric about its centre; neighbours are mirrored across every frame
edge, so contacts on the edges are shared.

Local y bands (fin rows k at y = 27 k):
  13.5 .. 67.5    N_L  (fins 1, 2): PG_L (gate x=27), PD_L (gate x=81)
  94.5 .. 121.5   P_L  (fin 4):     PU_L (gate x=81)
  148.5 .. 175.5  P_R  (fin 6):     PU_R (gate x=27)
  202.5 .. 256.5  N_R  (fins 8, 9): PD_R (gate x=27), PG_R (gate x=81)
Source/drain columns (LISD) at x = 0, 54, 108:
  x=0:   BL (N_L), VDD (P_R), VSS (N_R)      x=54: Q (N_L..P_L), QB (P_R..N_R)
  x=108: VSS (N_L), VDD (P_L), BLB (N_R)
Gate x=27 is cut (GCUT) between PG_L and the inverter-R gate; gate x=81
between the inverter-L gate and PG_R. LIG ties the inverter gates to the
opposite storage node and lands the word-line gates at the y edges, where
the word-line gate is shared with the mirrored neighbour.
Metal: BL, BLB, VDD on M1 (along x); VSS and WL on M2 (along y).
"""
from __future__ import annotations

from .lib import CPP, FIN_PITCH, FIN_W, GATE_W, Builder, Twin, new_layout, pya, u

W = 2 * CPP            # 108
H = 10 * FIN_PITCH     # 270
GX = (27.0, 81.0)      # gate centres
NAME = 'SRAM6T_122'

# active rows (local), x extents inside the cell
N_L = (13.5, 67.5)
P_L = (94.5, 121.5)
P_L_X = (46.0, W)      # continues into the x-mirrored neighbour (shared VDD)
WELL_Y = (81.0, 189.0)

# metal tracks
M1_BL = (61.5, 79.5)
M1_VDD = (126.0, 144.0)
M1_EXT = 14.0          # M1 lines reach 14 nm past the frame (5 nm past edge V0s)
M2_EXT = 14.0
M2_X = {'VSS_L': (-9.0, 9.0), 'WL': (45.0, 63.0), 'VSS_R': (99.0, 117.0)}


def make_bitcell(ly, name: str = NAME, fins: bool = True) -> Builder:
    """The cell; arrays pass fins=False and draw one fin grating (equal-length fins for hierarchical DRC)."""
    b = Builder(ly, name)
    s = Twin(b, W, H)
    # fins: whole cell width; the boundary fins are shared with the y-mirrored neighbours
    for k in range(11 if fins else 0):
        y = k * FIN_PITCH
        b.rect('fin', 0, y - FIN_W / 2, W, y + FIN_W / 2)
    # gates: continuous; GCUT marks the cuts
    for gx in GX:
        b.rect('gate', gx - GATE_W / 2, 0, gx + GATE_W / 2, H)
    s.rect('gcut', 0, 72, 54, 89)                 # PG_L | inverter-R gate on x=27
    s.rect('gcut', 54, -9.5, 108, 9.5)            # inverter-L gates of vertically adjacent cells
    # active
    s.rect('active', 0, N_L[0], W, N_L[1])
    s.rect('active', P_L_X[0], P_L[0], P_L_X[1], P_L[1])
    # implants, well, threshold, markers
    s.rect('nselect', 0, 0, W, WELL_Y[0])
    b.rect('pselect', 0, WELL_Y[0], W, WELL_Y[1])
    b.rect('well', 0, WELL_Y[0], W, WELL_Y[1])
    for layer in ('sramvt', 'sramdrc', 'boundary'):
        b.rect(layer, 0, 0, W, H)
    # source/drain contacts: LISD with SDT over the active part
    s.rect('lisd', -12, 23, 12, 79.5)             # BL (x=0, N_L); shortened for the WL LIG at y=0
    s.rect('sdt', -12, 23, 12, N_L[1])
    s.rect('lisd', 42, 23, 66, P_L[1])            # Q: N_L .. P_L
    s.rect('sdt', 42, 23, 66, N_L[1])
    s.rect('sdt', 42, P_L[0], 66, P_L[1])
    s.rect('lisd', 96, N_L[0], 120, N_L[1])       # VSS (x=108, N_L)
    s.rect('sdt', 96, N_L[0], 120, N_L[1])
    s.rect('lisd', 96, P_L[0], 120, M1_VDD[1])    # VDD (x=108, P_L), up to the VDD M1 line
    s.rect('sdt', 96, P_L[0], 120, P_L[1])
    # LIG: word-line gate contact (shared at y=0) and the cross-couple to Q
    s.rect('lig', 17, -8.5, 37, 8.5)
    s.rect('lig', 17, 94, 54, 111.5)
    # V0
    s.rect('v0', 18, -11, 36, 11)                 # on the WL LIG (2.5 nm past it in y)
    s.rect('v0', -9, M1_BL[0], 9, M1_BL[1])       # BL
    s.rect('v0', 99, 13.5, 117, 35.5)             # VSS (N_L)
    s.rect('v0', 99, M1_VDD[0], 117, M1_VDD[1])   # VDD (P_L)
    # M1: BL / BLB / VDD lines along x, WL and VSS landing pads
    s.rect('m1', -M1_EXT, M1_BL[0], W + M1_EXT, M1_BL[1])
    b.rect('m1', -M1_EXT, M1_VDD[0], W + M1_EXT, M1_VDD[1])
    s.rect('m1', 18, -11, 68, 11)                 # WL pad (V0 at 18..36, V1 at 45..63)
    s.rect('m1', 94, 13.5, 122, 35.5)             # VSS pad
    # V1 and M2: WL and VSS along y
    s.rect('v1', 45, -9, 63, 9)
    s.rect('v1', 99, 15.5, 117, 33.5)
    for x0, x1 in M2_X.values():
        b.rect('m2', x0, -M2_EXT, x1, H + M2_EXT)
    return b


EDGE_W = 3 * CPP       # tap edge column width (162)


def make_edge_tap(ly, name: str = NAME + '_EDGE_TAP', fins: bool = False) -> Builder:
    """Edge column for the x=0 side of an unmirrored cell (local x -162..0, y 0..270).

    Terminates the boundary actives 8 nm past the frame (25 nm past gate x=27), adds dummy gates at
    x = -27, -81, -135 and, between the last two, a P+ substrate tap in each N band (to the M2 VSS line
    at x = -108) and an N+ well tap in the well band (to the row's VDD M1 line). Selects switch type
    at x = -54, 7 nm or more from every dummy gate; each select region is 108 nm wide.
    """
    b = Builder(ly, name)
    x0 = -EDGE_W
    for k in range(11 if fins else 0):
        y = k * FIN_PITCH
        b.rect('fin', x0, y - FIN_W / 2, 0, y + FIN_W / 2)
    # boundary actives of the cell continue 8 nm into the edge
    for ya, yb in (N_L, (148.5, 175.5), (202.5, 256.5)):
        b.rect('active', -8, ya, 0, yb)
    # implants and well: cell types next to the array, inverted types over the taps
    for ya, yb in ((0, WELL_Y[0]), (WELL_Y[1], H)):
        b.rect('nselect', -54, ya, 0, yb)
        b.rect('pselect', x0, ya, -54, yb)
    b.rect('pselect', -54, WELL_Y[0], 0, WELL_Y[1])
    b.rect('nselect', x0, WELL_Y[0], -54, WELL_Y[1])
    b.rect('well', x0, WELL_Y[0], 0, WELL_Y[1])
    for layer in ('sramvt', 'sramdrc', 'boundary'):
        b.rect(layer, x0, 0, 0, H)
    for gx in (-27.0, -81.0, -135.0):
        b.rect('gate', gx - GATE_W / 2, 0, gx + GATE_W / 2, H)
    # taps between the dummy gates at -135 and -81
    tx = (-116.0, -100.0)
    for ya, yb in (N_L, (202.5, 256.5), (94.5, 175.5)):
        b.rect('active', tx[0], ya, tx[1], yb)
        b.rect('lisd', -120, ya, -96, yb)
        b.rect('sdt', -120, ya, -96, yb)
    # substrate taps -> M1 pad -> V1 -> M2 VSS line at x = -108 (same stack as the cell's VSS contact)
    for v0y, v1y in (((13.5, 35.5), (15.5, 33.5)), ((234.5, 256.5), (236.5, 254.5))):
        b.rect('v0', -117, v0y[0], -99, v0y[1])
        b.rect('m1', -122, v0y[0], -94, v0y[1])
        b.rect('v1', -117, v1y[0], -99, v1y[1])
    b.rect('m2', -117, -M2_EXT, -99, H + M2_EXT)
    # well tap -> the row's VDD M1 line, extended through the edge column
    b.rect('v0', -117, M1_VDD[0], -99, M1_VDD[1])
    b.rect('m1', -135, M1_VDD[0], 0, M1_VDD[1])
    return b


def _trans(ix: int, iy: int) -> 'pya.Trans':
    """Local -> global transform of array cell (ix, iy) (x mirrored on odd ix, y on odd iy)."""
    mx, my = ix % 2 == 1, iy % 2 == 1
    rot = {(False, False): pya.Trans.R0, (True, False): pya.Trans.M90, (False, True): pya.Trans.M0,
           (True, True): pya.Trans.R180}[(mx, my)]
    return pya.Trans(rot, u(W * (ix + 1 if mx else ix)), u(H * (iy + 1 if my else iy)))


def make_test_array(nx: int, ny: int, name: str | None = None):
    """nx x ny mirrored bitcells (nx along the bit lines, ny along the word lines) with tap edges.

    Left/right: tap edge columns (make_edge_tap) placed in each row's frame; for an unmirrored last
    column the edge is the 180-degree twin about the cell centre. Bottom/top: gate ends inside GCUT
    bands and fins. Word lines (M2) are labelled WL<ix>, bit lines (M1) BL<iy>/BLB<iy>, supplies VDD
    (M1) / VSS (M2); wells and substrate are reached only through the edge taps.
    """
    ly = new_layout()
    cell = make_bitcell(ly, fins=False)
    edge = make_edge_tap(ly)
    top = Builder(ly, name or f'SRAM6T_122_ARRAY_{nx}x{ny}')
    for ix in range(nx):
        for iy in range(ny):
            top.cell.insert(pya.CellInstArray(cell.cell.cell_index(), _trans(ix, iy)))
    aw, ah = W * nx, H * ny
    twin = pya.Trans(pya.Trans.R180, u(W), u(H))
    for iy in range(ny):
        top.cell.insert(pya.CellInstArray(edge.cell.cell_index(), _trans(0, iy)))
        last = _trans(nx - 1, iy)
        outward_is_x0 = (nx - 1) % 2 == 1          # a mirrored last column faces out with its x=0 side
        top.cell.insert(pya.CellInstArray(edge.cell.cell_index(), last if outward_is_x0 else last * twin))
    xl, xr = -EDGE_W, aw + EDGE_W
    for layer in ('sramvt', 'sramdrc'):
        top.rect(layer, xl, -CPP, xr, ah + CPP)
    # gate ends: every gate line (cells and edge dummies) runs 20 nm past the array into a GCUT band
    gates = [W * i + g for i in range(nx) for g in GX]
    gates += [-27.0, -81.0, -135.0, aw + 27.0, aw + 81.0, aw + 135.0]
    for gx in gates:
        top.rect('gate', gx - GATE_W / 2, -20, gx + GATE_W / 2, 0)
        top.rect('gate', gx - GATE_W / 2, ah, gx + GATE_W / 2, ah + 20)
    top.rect('gcut', xl, -40, xr, -13.5)
    top.rect('gcut', xl, ah + 13.5, xr, ah + 40)
    # close the gap to the cells' own boundary cuts (inverter-L gates at y=0 / y=ah)
    for ix in range(nx):
        mx = ix % 2 == 1
        x0 = W * ix
        lo = (x0 + 54, x0 + 108) if not mx else (x0, x0 + 54)      # local 54..108 at the y=0 side
        top.rect('gcut', lo[0], -13.5, lo[1], -9.5)
        # top side: the top row is mirrored when ny is even -> its y=0 side faces up
        top_lo = lo if ny % 2 == 0 else ((x0, x0 + 54) if not mx else (x0 + 54, x0 + 108))
        top.rect('gcut', top_lo[0], ah + 9.5, top_lo[1], ah + 13.5)
    for k in range(-2, 10 * ny + 3):             # one fin grating over the array and its edge ring
        y = k * FIN_PITCH
        top.rect('fin', xl, y - FIN_W / 2, xr, y + FIN_W / 2)
    # labels: word lines on M2 at the bottom, bit lines on M1 at the left, supplies
    for ix in range(nx):
        top.label('m2_pin', f'WL{ix}', W * ix + 54.0, -10)
    for k in range(nx + 1):                      # VSS M2 lines at every frame edge
        top.label('m2_pin', 'VSS', W * k, -10)
    top.label('m2_pin', 'VSS', -108, -10)
    top.label('m2_pin', 'VSS', aw + 108, -10)
    for iy in range(ny):
        my = iy % 2 == 1
        y0 = H * iy
        bl = (y0 + sum(M1_BL) / 2) if not my else (y0 + H - sum(M1_BL) / 2)
        blb = (y0 + H - sum(M1_BL) / 2) if not my else (y0 + sum(M1_BL) / 2)
        top.label('m1_pin', f'BL{iy}', -10, bl)
        top.label('m1_pin', f'BLB{iy}', -10, blb)
        top.label('m1_pin', 'VDD', -10, y0 + sum(M1_VDD) / 2)
    return ly, top


def source_netlist(nx: int, ny: int, name: str) -> str:
    """CDL for the test array (bulk pins: VDD for PMOS, VSS for NMOS)."""
    cell = [f'.SUBCKT {NAME} BL BLB WL VDD VSS',
            'MPGL BL WL Q VSS nmos_sram w=54n l=20n nfin=2',
            'MPDL Q QB VSS VSS nmos_sram w=54n l=20n nfin=2',
            'MPUL Q QB VDD VDD pmos_sram w=27n l=20n nfin=1',
            'MPGR BLB WL QB VSS nmos_sram w=54n l=20n nfin=2',
            'MPDR QB Q VSS VSS nmos_sram w=54n l=20n nfin=2',
            'MPUR QB Q VDD VDD pmos_sram w=27n l=20n nfin=1',
            '.ENDS']
    ports = ' '.join([f'BL{i} BLB{i}' for i in range(ny)] + [f'WL{i}' for i in range(nx)] + ['VDD', 'VSS'])
    arr = [f'.SUBCKT {name} {ports}']
    for ix in range(nx):
        for iy in range(ny):
            arr.append(f'X{ix}_{iy} BL{iy} BLB{iy} WL{ix} VDD VSS {NAME}')
    arr.append('.ENDS')
    return '\n'.join(cell + [''] + arr) + '\n'
