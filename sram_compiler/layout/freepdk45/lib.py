"""Layout helpers for the FreePDK45 8x8 SRAM macro (klayout.db).

All coordinates are nanometres on the 2.5 nm manufacturing grid. The GDS
database unit is 0.5 nm, so every coordinate maps to an integer.
"""
try:
    import pya
except ImportError:
    import klayout.db as pya

from .technology import CONT, DBU_UM, GRID_NM, LAYERS, VIA, VIA4


def u(v: float) -> int:
    """nm -> database units; refuses off-grid values."""
    r = round(v / GRID_NM)
    if abs(v / GRID_NM - r) > 1e-6:
        raise ValueError("off-grid coordinate %r nm" % v)
    return int(r) * round(GRID_NM / (1000 * DBU_UM))


class Builder(object):
    """Thin wrapper around a pya.Cell taking nm coordinates."""

    def __init__(self, layout, name):
        self.ly = layout
        self.cell = layout.create_cell(name)
        self.name = name

    def li(self, layer):
        return self.ly.layer(*LAYERS[layer])

    def rect(self, layer, x1, y1, x2, y2):
        xa, xb = sorted((x1, x2))
        ya, yb = sorted((y1, y2))
        if xa == xb or ya == yb:
            raise ValueError("degenerate %s rect in %s" % (layer, self.name))
        self.cell.shapes(self.li(layer)).insert(pya.Box(u(xa), u(ya), u(xb), u(yb)))

    def polygon(self, layer, pts):
        self.cell.shapes(self.li(layer)).insert(
            pya.Polygon([pya.Point(u(x), u(y)) for x, y in pts]))

    def sq(self, layer, x, y, size):
        h = size / 2.0
        self.rect(layer, x - h, y - h, x + h, y + h)

    def cont(self, x, y):
        self.sq("cont", x, y, CONT)

    def via(self, n, x, y):
        self.sq("v%d" % n, x, y, VIA4 if n >= 4 else VIA)

    def label(self, layer, text, x, y):
        self.cell.shapes(self.li(layer)).insert(pya.Text(text, pya.Trans(u(x), u(y))))

    def place(self, child, x=0.0, y=0.0, mx=False, my=False):
        """Instance `child` (a Builder). mx mirrors x (x->-x), my mirrors y (y->-y),
        both together rotate by 180 degrees; then translate by (x, y)."""
        if mx and my:
            t = pya.Trans(pya.Trans.R180, u(x), u(y))
        elif mx:
            t = pya.Trans(pya.Trans.M90, u(x), u(y))
        elif my:
            t = pya.Trans(pya.Trans.M0, u(x), u(y))
        else:
            t = pya.Trans(pya.Trans.R0, u(x), u(y))
        self.cell.insert(pya.CellInstArray(child.cell.cell_index(), t))


class Sym(object):
    """Draws a shape and optionally its 180-degree rotated twin about the
    centre of a W x H frame (used for the point-symmetric bitcell)."""

    def __init__(self, b, w, h):
        self.b, self.w, self.h = b, w, h

    def rect(self, layer, x1, y1, x2, y2, twin=True):
        self.b.rect(layer, x1, y1, x2, y2)
        if twin:
            self.b.rect(layer, self.w - x1, self.h - y1, self.w - x2, self.h - y2)

    def polygon(self, layer, pts, twin=True):
        self.b.polygon(layer, pts)
        if twin:
            self.b.polygon(layer, [(self.w - x, self.h - y) for x, y in pts])

    def cont(self, x, y, twin=True):
        self.b.cont(x, y)
        if twin:
            self.b.cont(self.w - x, self.h - y)

    def via(self, n, x, y, twin=True):
        self.b.via(n, x, y)
        if twin:
            self.b.via(n, self.w - x, self.h - y)


def new_layout():
    ly = pya.Layout()
    ly.dbu = DBU_UM
    return ly
