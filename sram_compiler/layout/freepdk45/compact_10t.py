"""Point-symmetric 10T physical candidate, 2010 x 940 nm.

The native 10T topology retains its serial pull-downs and node-controlled
feedback devices. PG/PD1/PD2 share one diffusion strip per side; neighbours
mirror in both axes and share boundary contacts. M2 carries BL/BLB and VDD,
M3 carries WL and local cross-coupling, and isolated M4 routes drive the
feedback gates from their own storage nodes. Wells are tied in array straps.

This view requires the explicitly approved 287.5 nm PD candidate. The
released 287 nm sizing and simulation RC/timing policy are not changed.
"""
from __future__ import annotations

from .components import CellView, Component
from .dense_contract import require_devices
from .lib import Builder, Sym, pya

W, H, HS = 2010., 940., 460.
CX = W / 2


def draw(b: Builder) -> dict[str, tuple[float, float, str]]:
    """Draw one half and its rotational twin; return native MOS contacts."""
    s = Sym(b, W, H)
    def x(v: float) -> float:
        return CX + v
    b.rect('nwell', x(-185), -92.5, x(185), H+92.5)
    b.rect('pplus', x(-200), -92.5, x(200), H+92.5)
    for lo, hi in ((0., x(-185)), (x(185), W)):
        b.rect('pwell', lo, -92.5, hi, H+92.5)
    for lo, hi in ((0., x(-200)), (x(200), W)):
        b.rect('nplus', lo, -92.5, hi, H+92.5)
    b.rect('vtg', 0, -92.5, W, H+92.5)
    b.rect('bnd', 0, 0, W, H)
    s.rect('active', x(40), 170, x(130), 487.5)
    s.polygon('active', [(x(422.5),-37.5),(x(557.5),-37.5),(x(557.5),637.5),
                         (x(270),637.5),(x(270),170),(x(422.5),170)])
    s.rect('active', x(642.5), 575, x(777.5), H+37.5)
    s.rect('poly', x(372.5), 70, W+37.5, 120)
    s.rect('poly', W-37.5, 57.5, W+37.5, 132.5)
    s.rect('poly', x(-125), 275, x(607.5), 325)
    s.rect('poly', x(-125), 282.5, x(-50), 357.5)
    s.rect('poly', x(220), 475, x(902.5), 525)
    s.rect('poly', x(827.5), 440, x(902.5), 517.5)
    s.rect('poly', x(592.5), 680, x(902.5), 730)
    s.rect('poly', x(827.5), 612.5, x(902.5), 730)
    contacts = [(x(487.5),0), (x(307.5),207.5), (x(487.5),407.5), (x(307.5),600),
                (x(77.5),207.5), (x(92.5),450), (x(680),612.5), (x(710),H),
                (W,95), (x(-87.5),320), (x(865),477.5), (x(865),650)]
    for px, py in contacts:
        s.cont(px, py)
        if (px,py) in ((x(77.5),207.5),(x(865),650),(x(487.5),407.5)):
            s.rect('m1',px-32.5,py-67.5,px+32.5,py+67.5)
        else:
            s.rect('m1',px-67.5,py-32.5,px+67.5,py+32.5)
    # Storage nodes: PU/PD/PG drains; gate cross-coupling on separate M3 tracks.
    s.rect('m1', x(45),175,x(375),240)
    # VN joins the serial pull-down diffusion to the feedback transistor.
    s.rect('m1',x(455),375,x(520),645)
    s.rect('m1',x(455),580,x(747.5),645)
    # PU source access to the common central VDD rail.
    s.rect('m1',CX-32.5,417.5,x(160),482.5)
    b.rect('m1',CX-67.5,417.5,CX+67.5,H-417.5)
    b.sq('v1',CX,H/2,65)
    b.rect('m2',CX-35,-67.5,CX+35,H+67.5)
    # Each inverter gate escapes toward the opposite storage-node track.
    s.rect('m1',x(-172.5),287.5,x(-20),352.5)
    s.rect('m1',x(-172.5),170,x(-107.5),352.5)
    # Via1 and M2 segments, each drawn with its point-symmetric twin.
    segments = [(x(487.5),0,0,H), (W,95,95,H/2),
                (x(-140),170,170,650), (x(660),477.5,477.5,650),
                (x(865),650,650,650),
                (x(307.5),207.5,207.5,H-650),
                (x(307.5),600,600,H), (x(710),H,800,H)]
    s.rect('m1',x(592.5),445,x(932.5),510)
    for px, py, ya, yb in segments:
        if px==x(865):
            s.rect('m1',px-32.5,py-67.5,px+32.5,py+67.5)
        else:
            s.rect('m1',px-67.5,py-32.5,px+67.5,py+32.5)
        b.sq('v1',px,py,65); b.sq('v1',W-px,H-py,65)
        low,high=ya-67.5,yb+67.5
        if px==W:
            low,high=ya-35,yb+35
            s.rect('m2',px-67.5,ya-35,px+67.5,ya+35)
        if px==x(660): high=yb+35
        if px==x(710): low=ya-35
        s.rect('m2',px-35,low,px+35,high)
        if px in (W,x(660)):
            s.rect('m2',px-67.5,yb-35,px+67.5,yb+35)
        if px==x(710):
            s.rect('m2',px-67.5,ya-35,px+67.5,ya+35)
    # Q and QB cross-couple the two inverters and both serial pull-down gates.
    for px in (x(-307.5),x(-140),x(660)):
        b.sq('v2',px,650,65);b.sq('v2',W-px,H-650,65)
    s.rect('m3',x(-375),615,x(727.5),685)
    # Each feedback gate takes its own storage node on an isolated M4 L-route.
    for px,py in ((x(307.5),H-650),(x(865),650)):
        b.sq('v3',px,py,65);b.sq('v3',W-px,H-py,65)
    b.sq('v2',x(865),650,65);b.sq('v2',W-x(865),H-650,65)
    s.rect('m3',x(797.5),615,x(932.5),685)
    s.rect('m4',x(237.5),H-720,x(377.5),720)
    s.rect('m4',x(307.5),580,x(935),720)
    for px in (CX,x(710)):
        b.sq('v2',px,800,65);b.sq('v2',W-px,H-800,65)
        if px == CX:
            s.rect('m2',px-35,732.5,px+35,867.5)
        else:
            s.rect('m2',px-67.5,765,px+67.5,835)
    s.rect('m3',CX-67.5,765,x(777.5),835)
    for px,py in ((W,H/2),(0,H/2),(x(307.5),H),(x(-307.5),0)):
        b.sq('v2',px,py,65)
    for yy in (0,H/2,H):
        b.rect('m3',-67.5,yy-35,W+67.5,yy+35)
    def p(px: float, py: float) -> tuple[float,float,str]:
        return px,py,'m1'
    right = {'MAXR':[p(x(487.5),0),p(W,95),p(x(307.5),207.5),p(x(307.5),600)],
             'MPR':[p(x(77.5),207.5),p(x(-87.5),320),p(x(92.5),450),p(x(92.5),450)],
             'MNR1':[p(x(307.5),207.5),p(x(-87.5),320),p(x(487.5),407.5),p(x(307.5),600)],
             'MNR2':[p(x(487.5),407.5),p(x(865),477.5),p(x(307.5),600),p(x(307.5),600)],
             'MNFR':[p(x(680),612.5),p(x(865),650),p(x(710),H),p(x(307.5),600)]}
    names = {'MAXR':'MAXL','MPR':'MPL','MNR1':'MNL1','MNR2':'MNL2','MNFR':'MNFL'}
    both = dict(right)
    both.update({names[name]:[(W-px,H-py,l) for px,py,l in points] for name,points in right.items()})
    return {f'{name}@0:{t}': point for name,points in both.items() for t,point in zip('dgsb',points)}


def strap(b: Builder) -> None:
    b.rect('nwell',CX-185,0,CX+185,HS)
    b.rect('nplus',CX-200,92.5,CX+200,HS-92.5)
    for lo,hi in ((0,CX-185),(CX+185,W)):
        b.rect('pwell',lo,0,hi,HS)
    for lo,hi in ((0,CX-200),(CX+200,W)):
        b.rect('pplus',lo,92.5,hi,HS-92.5)
    b.rect('active',CX-60,120,CX+60,210)
    b.cont(CX,165); b.sq('v1',CX,165,65)
    b.rect('m1',CX-67.5,132.5,CX+67.5,197.5)
    for px in (CX,CX-487.5,CX+487.5):
        b.rect('m2',px-35,0,px+35,HS)
    for px in (0,W):
        b.rect('active',px-45,250,px+45,340)
        b.cont(px,295)
        b.rect('m1',px-67.5,262.5,px+67.5,327.5)
        b.sq('v1',px,295,65);b.sq('v2',px,295,65)
        b.rect('m2',px-35,227.5,px+35,362.5)
    b.rect('m3',-67.5,260,W+67.5,330)


def contract(component: Component) -> None:
    """Reject resizing, missing devices and topology changes before drawing."""
    if component.ports != ('VDD', 'VSS', 'BL', 'BLB', 'WL') or component.passives:
        raise ValueError('10T physical candidate requires the native ordered cell ports and no passives')
    require_devices(component, {
        'MAXL': ('BL WL Q VSS', 'N', 135), 'MAXR': ('BLB WL QB VSS', 'N', 135),
        'MPL': ('Q QB VDD VDD', 'P', 90), 'MPR': ('QB Q VDD VDD', 'P', 90),
        'MNL1': ('Q QB VNL VSS', 'N', 287.5), 'MNR1': ('QB Q VNR VSS', 'N', 287.5),
        'MNL2': ('VNL QB VSS VSS', 'N', 287.5), 'MNR2': ('VNR Q VSS VSS', 'N', 287.5),
        'MNFL': ('VNL Q VDD VSS', 'N', 135), 'MNFR': ('VNR QB VDD VSS', 'N', 135),
    })


def bitline_x(column: int) -> tuple[float, float]:
    """Logical BL/BLB offsets after the column mirror."""
    a, b = CX - 487.5, CX + 487.5
    return (b, a) if column % 2 else (a, b)


def make_cell(layout: pya.Layout, component: Component) -> CellView:
    contract(component)
    builder = Builder(layout, 'COMPACT_10T')
    terminals = draw(builder)
    pins = {'VDD': (CX, H, 'm2'), 'VSS': (0., H, 'm3'),
            'BL': (CX-487.5, H/2, 'm2'), 'BLB': (CX+487.5, H/2, 'm2'),
            'WL': (0., H/2, 'm3')}
    return CellView(component, builder, W, H, pins, terminals, [], [], [])
