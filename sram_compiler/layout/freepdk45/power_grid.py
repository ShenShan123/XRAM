"""Upper-metal supply grid of a complete compact macro (V2.2.8 post-layout fix).

Post-layout transients with the extracted VDD/VSS networks showed 150-950 ohm
from the supply pins to the controller, decoder, wordline drivers and array:
the bank feeds every block through minimum-width M4-M6 bars and single
connection points. This pass adds VDD straps on M8 and VSS straps on M9 (M7
for the top VSS strap, M3 in the controller gap) after all routing, so it never
constrains the controller router:

* a vertical strap pair at the right edge, joined to the root M6 trunks and to
  the right core's M4 supply trunks;
* a vertical strap pair over the left trunks, joined to the left M6 trunks
  and to the left core's M4 supply trunks (an unsplit bank's supply column
  left of its decoder stands in for the left core's trunk slot, V2.3.2);
* a horizontal pair across the top of the macro joining both sides;
* the decoder supply spines, fed at their top ends from the top straps;
* a vertical M3 pair in the gap between the controller and the right half, onto
  which every controller row rail exits at its right end through a row of
  via2 (the enable buffers otherwise share one rail's left exit), and supply
  pins at the bottom of that pair and at both ends of the left straps;
* in the decoder, facing band VSS rails merged into 270 nm M1 buses and the
  top and bottom bands' single rails widened under M2 buses that join the
  VSS spine;
* over each half-array, an M4 VSS mesh: a strap every fourth column with a
  via3 on every row-edge M3 VSS rail, stacked to the top M7 VSS strap and,
  in the left half, to the left M9 VSS strap;
* over each half-array's bottom well-strap row, an M8 VDD strap merged into
  the half's vertical M8 VDD strap and stacked onto the bitcells' VDD M2
  lines every fourth column (V2.2.9 512x256 fix, `array_vdd_straps`);
* on FakeRAM macros, the shared sense/precharge VDD rail fed through
  multi-cut via1/via2 into its M4 bar and dropped on M6 from the array VDD
  strap every fourth column (V2.3.2, `precharge_vdd_feed`);
* on measured 10T macros, M8/M9 peripheral buses with distributed taps
  to the DIN, write-driver, sense and precharge supply rails;
* on FakeRAM macros of the 512-column class, an M2-M5 VSS shunt over every decoder band
  VSS rail across the decoder's left pad onto the left core VSS trunk.

Every via, pad and strap is checked against all existing metal and cut
shapes with the larger of the rule spacing and a margin; a blocked site is
skipped and counted, never forced.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .lib import pya, u

NET_LAYER = {'VDD': 8, 'VSS': 9}
# Square pad size on each metal for a single-cut stack (nm), and the cut size.
PAD = {1: (70, 140), 2: (70, 140), 3: (70, 140), 4: (140, 140), 5: (145, 145), 6: (145, 145),
       7: (410, 410), 8: (410, 410), 9: (800, 800)}
CUT = {1: 70, 2: 70, 3: 70, 4: 140, 5: 140, 6: 140, 7: 400, 8: 400}
# Spacing used against foreign metal: rule spacing, at least as large as any
# wide-metal rule triggered by the grid's own shapes (straps stay <= 0.5/0.8 um).
SPACE = {1: 70, 2: 70, 3: 70, 4: 140, 5: 140, 6: 140, 7: 500, 8: 500, 9: 900}
CUT_SPACE = {1: 80, 2: 80, 3: 80, 4: 160, 5: 160, 6: 160, 7: 440, 8: 440}
STRAP = {8: 500., 9: 800.}
TOP_STRAP = 500.
STEP = 3200.                     # stack pitch per net along a trunk; the other net sits half way
GAP_SPACE = 270.                 # M3 spacing of the 480 nm gap straps (wider than 0.27 um class)
MIN_FILL = 70.                   # narrowest fill chunk drawn on its own (M1 65 / M2 70 nm minimum width)
MESH_PITCH = 4                   # bitcell VSS mesh: one M4 strap per four columns


@dataclass
class Grid:
    b: object
    own: dict = field(default_factory=dict)      # (net, layer) -> Region of grid metal
    report: dict = field(default_factory=lambda: dict(stacks={}, skipped={}, straps=[]))

    def local(self, layer: str, x0: float, y0: float, x1: float, y1: float) -> pya.Region:
        """Merged shapes of `layer` touching a window (spatially indexed cell query)."""
        box = pya.Box(u(round(x0 / 2.5) * 2.5), u(round(y0 / 2.5) * 2.5),
                      u(round(x1 / 2.5) * 2.5), u(round(y1 / 2.5) * 2.5))
        return pya.Region(self.b.cell.begin_shapes_rec_touching(self.b.li(layer), box)).merged()

    def at(self, layer: str, x: float, y: float) -> pya.Region:
        """The `layer` metal under a point, from a small window around it."""
        probe = self.box(x - 2.5, y - 2.5, x + 2.5, y + 2.5)
        return self.local(layer, x - 400., y - 400., x + 400., y + 400.).interacting(probe)

    @staticmethod
    def box(x0, y0, x1, y1):
        return pya.Region(pya.Box(u(x0), u(y0), u(x1), u(y1)))

    def clear(self, layer: str, shape: pya.Region, net: str, target: pya.Region | None = None,
              space: float | None = None) -> bool:
        k = int(layer[1:])
        if space is None:
            space = SPACE[k] if layer.startswith('m') else CUT_SPACE[k]
        halo = shape.sized(u(space))
        nm = self.b.ly.dbu * 1000
        bb = halo.bbox()
        near = self.local(layer, bb.left * nm, bb.bottom * nm, bb.right * nm, bb.top * nm)
        mine = self.own.get((net, layer), pya.Region())
        allowed = mine + (target if target is not None else pya.Region())
        foreign = near - near.interacting(allowed) if not allowed.is_empty() else near
        if not (halo & foreign).is_empty():
            return False
        # Same-net metal is exempt only where it merges with the new shape;
        # a near miss is still a spacing violation.
        own = self.own.get((net, layer), pya.Region())
        return (halo & own.not_interacting(shape)).is_empty()

    def draw(self, layer: str, shape: pya.Region, net: str | None = None):
        for polygon in shape.each():
            self.b.cell.shapes(self.b.li(layer)).insert(polygon)
        if net is not None:
            self.own[(net, layer)] = (self.own.get((net, layer), pya.Region()) + shape).merged()

    def stack(self, net: str, x: float, y: float, low: int, high: int, xmax: float | None = None,
              shift: tuple[int, float] | None = None, grid: float = 5., pads: dict | None = None) -> bool:
        """Single-cut stack from metal `low` (existing net metal at the point) to `high`.

        With `xmax`, pads wider than the landing shift left so no new metal
        passes the macro edge; every cut stays inside both of its pads. With
        `shift` = (metal, dx), the pads and cuts from that metal up sit dx
        from x (|dx| at most half the pad-minus-cut width below it). `grid`
        rounds the centre (2.5 nm for a landing on a 2.5 nm-grid bar: a
        140 nm cut on a 140 nm bar needs the exact centre). `pads` maps a
        metal to its (width, height) pad instead of PAD.
        """
        x, y = round(x / grid) * grid, round(y / grid) * grid
        base = self.at(f'm{low}', x, y)
        if base.is_empty():
            return False

        def centre(width, k=0):
            px = x if xmax is None else min(x, round((xmax - width / 2) / 2.5) * 2.5)
            return px + (shift[1] if shift is not None and k >= shift[0] else 0.)

        shapes, below = [], None
        self.why = None
        for k in range(low, high + 1):
            w, h = (pads or {}).get(k, PAD[k])
            px = centre(w, k)
            pad = self.box(px - w / 2, y - h / 2, px + w / 2, y + h / 2)
            if k > low:
                if not self.clear(f'm{k}', pad, net) or not (below - pad).is_empty():
                    self.why = f'm{k}'
                    return False
                shapes.append((f'm{k}', pad))
            if k < high:
                c = CUT[k]
                upper = (pads or {}).get(k + 1, PAD[k + 1])[0]
                # The cut sits as far right as both its pads allow (2.5 nm enclosure).
                xk = centre(0., k)
                cxk = min(xk, centre(upper, k + 1) + upper / 2 - c / 2 - 2.5)
                if k == low:
                    cxk = xk if xmax is None or x + c / 2 <= xmax else cxk
                cut = self.box(cxk - c / 2, y - c / 2, cxk + c / 2, y + c / 2)
                landing = base if k == low else pad
                if not (cut - landing).is_empty() or not self.clear(f'v{k}', cut, net):
                    self.why = f'v{k}'
                    return False
                shapes.append((f'v{k}', cut))
                below = cut
        for layer, shape in shapes:
            self.draw(layer, shape, net if layer.startswith('m') else None)
        self.report['stacks'][net] = self.report['stacks'].get(net, 0) + 1
        return True

    def strap(self, net: str, x0: float, y0: float, x1: float, y1: float, layer: str | None = None,
              space: float | None = None) -> bool:
        layer = layer or f'm{NET_LAYER[net]}'
        shape = self.box(x0, y0, x1, y1)
        if not self.clear(layer, shape, net, space=space):
            return False
        self.draw(layer, shape, net)
        self.report['straps'].append(dict(net=net, layer=layer, box_nm=[x0, y0, x1, y1]))
        return True

    def jumper(self, net: str, x0: float, x1: float, y: float) -> bool:
        """Horizontal piece on the net's strap layer joining a stack pad to a strap."""
        k = NET_LAYER[net]
        half = PAD[k][1] / 2
        shape = self.box(min(x0, x1), y - half, max(x0, x1), y + half)
        if not self.clear(f'm{k}', shape, net):
            return False
        self.draw(f'm{k}', shape, net)
        return True

    def tie(self, net: str, x_from: float, x_to: float, y: float) -> bool:
        """M3 jumper from an M2 line at x_from (via2) to an M4 line at x_to (via3)."""
        y = round(y / 5) * 5.
        spine = self.at('m2', x_from, y)
        trunk = self.at('m4', x_to, y)
        if spine.is_empty() or trunk.is_empty():
            return False
        lo, hi = min(x_from, x_to), max(x_from, x_to)
        m3 = (self.box(lo - 35, y - 35, hi + 35, y + 35) + self.box(x_from - 35, y - 70, x_from + 35, y + 70)
              + self.box(x_to - 35, y - 70, x_to + 35, y + 70)).merged()
        v2 = self.box(x_from - 35, y - 35, x_from + 35, y + 35)
        v3 = self.box(x_to - 35, y - 35, x_to + 35, y + 35)
        pad4 = self.box(x_to - 70, y - 70, x_to + 70, y + 70)
        if (not self.clear('m3', m3, net) or not self.clear('v2', v2, net) or not self.clear('v3', v3, net)
                or not (v2 - spine).is_empty() or not (pad4 - trunk).is_empty()):
            return False
        for layer, shape in (('m3', m3), ('v2', v2), ('v3', v3)):
            self.draw(layer, shape, net if layer == 'm3' else None)
        self.report['stacks'][f'{net} spine ties'] = self.report['stacks'].get(f'{net} spine ties', 0) + 1
        return True

    def bridge(self, net: str, x_from: float, y: float, layer_from: int, x_to: float, layer_to: int,
               jump: int) -> bool:
        """Existing net metal (x_from, layer_from) -> jumper on `jump` -> existing (x_to, layer_to)."""
        y = round(y / 5) * 5.
        bases = {}
        for x, k in ((x_from, layer_from), (x_to, layer_to)):
            bases[x] = self.at(f'm{k}', x, y)
            if bases[x].is_empty():
                return False
        shapes = []

        def column(x, k0, k1):
            # Cuts between k0 and k1 at x; pads on every layer strictly between,
            # plus the jump layer end pad. The end at the existing metal is its base.
            lo, hi = min(k0, k1), max(k0, k1)
            for k in range(lo, hi):
                c = CUT[k]
                shapes.append((f'v{k}', self.box(x - c / 2, y - c / 2, x + c / 2, y + c / 2)))
            for k in range(lo, hi + 1):
                if k == k0:
                    continue
                w, h = PAD[k]
                shapes.append((f'm{k}', self.box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)))

        column(x_from, layer_from, jump)
        column(x_to, layer_to, jump)
        half = {2: 35, 3: 35, 4: 70, 5: 72.5, 6: 72.5, 9: 400.}[jump]
        shapes.append((f'm{jump}', self.box(min(x_from, x_to) - half, y - half, max(x_from, x_to) + half, y + half)))
        targets = {f'm{layer_from}': bases[x_from], f'm{layer_to}': bases[x_to]}
        merged = {}
        for layer, shape in shapes:
            merged[layer] = (merged.get(layer, pya.Region()) + shape).merged()
        self.why = None
        for layer, shape in merged.items():
            if layer.startswith('m') and layer in targets and not (shape - targets[layer]).is_empty() \
                    and not self.clear(layer, shape - targets[layer], net, targets[layer]):
                self.why = layer
                return False
            if layer.startswith('m') and layer not in targets and not self.clear(layer, shape, net):
                self.why = layer
                return False
            if layer.startswith('v') and not self.clear(layer, shape, net):
                self.why = layer
                return False
        for layer, shape in merged.items():
            self.draw(layer, shape, net if layer.startswith('m') else None)
        key = f'{net} bridges'
        self.report['stacks'][key] = self.report['stacks'].get(key, 0) + 1
        return True

    def bridge_jog(self, net: str, x_from: float, y: float, x_to: float, y_to: float) -> bool:
        """An M2 rail end -> M2 run to x_to -> M2 jog to y_to -> stack M2..M6 onto an M6 trunk.

        The kit charges 88 ohm per minimum via2 and nothing above via2, so the
        M2-M3 step uses two cuts where they fit.
        """
        return self._bridge_jog(net, x_from, y, x_to, y_to, 2) or self._bridge_jog(net, x_from, y, x_to, y_to, 1)

    def _bridge_jog(self, net: str, x_from: float, y: float, x_to: float, y_to: float, cuts: int) -> bool:
        y, y_to = round(y / 5) * 5., round(y_to / 5) * 5.
        rail = self.at('m2', x_from, y)
        trunk = self.at('m6', x_to, y_to)
        if rail.is_empty() or trunk.is_empty():
            return False
        reach = 70. + 75. * (cuts - 1)           # two via2 cuts 150 nm apart (80 nm space)
        m2 = (self.box(min(x_from, x_to) - 35, y - 35, max(x_from, x_to) + 35, y + 35)
              + self.box(x_to - 35, min(y, y_to) - 35, x_to + 35, max(y, y_to) + 35)
              + self.box(x_to - 35, y_to - reach, x_to + 35, y_to + reach)).merged()
        shapes = [('m2', m2 - rail),
                  ('m3', self.box(x_to - 35, y_to - reach, x_to + 35, y_to + reach))]
        for dy in ((-75., 75.) if cuts == 2 else (0.,)):
            shapes.append(('v2', self.box(x_to - 35, y_to + dy - 35, x_to + 35, y_to + dy + 35)))
        for k in (3, 4, 5):
            c = CUT[k]
            shapes.append((f'v{k}', self.box(x_to - c / 2, y_to - c / 2, x_to + c / 2, y_to + c / 2)))
        for k in (4, 5):
            w, h = PAD[k]
            shapes.append((f'm{k}', self.box(x_to - w / 2, y_to - h / 2, x_to + w / 2, y_to + h / 2)))
        for layer, shape in shapes:
            if not self.clear(layer, shape, net, rail if layer == 'm2' else None):
                self.why = layer
                return False
        for layer, shape in shapes:
            self.draw(layer, shape, net if layer.startswith('m') else None)
        key = f'{net} jog bridges ({cuts} via2)'
        self.report['stacks'][key] = self.report['stacks'].get(key, 0) + 1
        return True

    def rail_cuts(self, net: str, x_trunk: float, y: float, direction: float, extra: int = 2,
                  level: int = 2) -> int:
        """Extra via2 cuts where an M2 rail meets its M3 edge trunk.

        A short M3 stub runs along the rail from the trunk; each cut is
        150 nm from the previous one (80 nm space). Returns cuts added.
        """
        y = round(y / 2.5) * 2.5        # rail centres lie on the 2.5 nm grid
        # level 2: M2 rail -> M3 trunk through via2 (controller rows);
        # level 1: M1 rail -> M2 spine through via1 (decoder bands).
        rail_layer, stub_layer, cut_layer = f'm{level}', f'm{level + 1}', f'v{level}'
        rail = self.at(rail_layer, x_trunk + direction * 150., y)
        trunk = self.at(stub_layer, x_trunk, y)
        if rail.is_empty() or trunk.is_empty():
            return 0
        added = 0
        for k in range(1, extra + 1):
            x = x_trunk + direction * 150. * k
            # Metal3.3: M3 extends 35 nm past the cut's far edge (and
            # overlaps the trunk), so the cut has its two opposite extensions.
            far = x + direction * 70.
            stub = self.box(min(x_trunk - 35., far), y - 35, max(x_trunk + 35., far), y + 35)
            cut = self.box(x - 35, y - 35, x + 35, y + 35)
            if not (cut - rail).is_empty() or not self.clear(stub_layer, stub - trunk, net, trunk) \
                    or not self.clear(cut_layer, cut, net):
                break
            self.draw(stub_layer, stub, net)
            self.draw(cut_layer, cut)
            added += 1
        if added:
            key = f'{net} rail {cut_layer} cuts added'
            self.report['stacks'][key] = self.report['stacks'].get(key, 0) + added
        return added

    def gap_exit(self, net: str, x_rail: float, y: float, x_cut: float, cols: int, row: float) -> bool:
        """A controller M2 rail's right end -> M2 run into the gap -> two rows of `cols`
        via2 (at y and y + row) onto the net's M3 gap strap.

        The kit charges 88 ohm per minimum via2, so the M2-M3 step is an array.
        """
        y = round(y / 2.5) * 2.5
        rail = self.at('m2', x_rail, y)
        if rail.is_empty():
            return False
        x_end = rail.bbox().right * self.b.ly.dbu * 1000
        xs = [x_cut + (i - (cols - 1) / 2) * 150. for i in range(cols)]
        ys = sorted((y, y + row))
        m2 = (self.box(x_end - 70., y - 35, xs[-1] + 70., y + 35)
              + self.box(xs[0] - 70., ys[0] - 70., xs[-1] + 70., ys[-1] + 70.)).merged()
        shapes = [('m2', m2 - rail)] + [('v2', self.box(x - 35, v - 35, x + 35, v + 35)) for x in xs for v in ys]
        self.why = None
        for layer, shape in shapes:
            if not self.clear(layer, shape, net, rail if layer == 'm2' else None):
                self.why = layer
                return False
        for layer, shape in shapes:
            self.draw(layer, shape, net if layer.startswith('m') else None)
        key = f'{net} right exits ({cols * 2} via2)'
        self.report['stacks'][key] = self.report['stacks'].get(key, 0) + 1
        return True

    def edge_pin(self, net: str, layer: str, x0: float, x1: float, y_from: float, y_edge: float,
                 side: str) -> bool:
        """Continue a vertical strap from y_from to the macro edge and record a supply pin there."""
        lo, hi = sorted((y_from, y_edge))
        if not self.strap(net, x0, lo, x1, hi, layer):
            self.skip(f'{side} {net} pin')
            return False
        inset = min(250., (x1 - x0) / 2)
        y = y_edge + inset if side == 'bottom' else y_edge - inset
        self.report.setdefault('pins', []).append(dict(net=net, side=side, x_nm=(x0 + x1) / 2, y_nm=y, layer=layer))
        return True

    def fill(self, net: str, layer: str, x0: float, x1: float, y0: float, y1: float, space: float,
             anchors: list, step: float = 200.) -> float:
        """Draw `layer` over y0..y1 along x0..x1 wherever a `step` chunk is clear of foreign
        metal by `space`. Only metal connected to an anchor box (the net's own rail or
        spine) is exempt. Returns the filled length (nm)."""
        filled = 0.
        x = x0
        own = pya.Region()
        for a in anchors:
            own += self.box(*a)
        drawn = False
        while x < x1:
            xe = min(x + step, x1)
            chunk = self.box(x, y0, xe, y1)
            near = self.local(layer, x - space - 100., y0 - space - 100., xe + space + 100., y1 + space + 100.)
            # A remainder chunk below the minimum width only extends a drawn
            # strip; alone it is a sliver (16x64..16x256: 5-65 nm M1/M2 beside
            # the raised RWL driver, whose blockage left the chunk before it empty).
            if (xe - x >= MIN_FILL or drawn) and self.clear(layer, chunk, net, near.interacting(own), space):
                self.draw(layer, chunk, net)
                filled += xe - x
                drawn = True
            else:
                drawn = False
            x = xe
        return filled

    def stitch(self, net: str, x0: float, x1: float, y: float, pitch: float = 400.) -> int:
        """via1 cuts at y along x0..x1 where M1 and M2 of the net both enclose the cut
        (Metal1.4 / Metal2.3: 35 nm past it on two opposite sides). A filled bus can
        end at a cut site (16x4 unsplit: its first chunks fell to a same-net near miss)."""
        y = round(y / 2.5) * 2.5
        added = 0
        x = x0

        def encloses(layer: str) -> bool:
            metal = self.at(layer, x, y)
            return any((self.box(x - 35 - dx, y - 35 - dy, x + 35 + dx, y + 35 + dy) - metal).is_empty()
                       for dx, dy in ((35., 0.), (0., 35.)))
        while x <= x1:
            cut = self.box(x - 35, y - 35, x + 35, y + 35)
            if encloses('m1') and encloses('m2') and self.clear('v1', cut, net):
                self.draw('v1', cut)
                added += 1
            x += pitch
        return added

    def skip(self, what: str):
        self.report['skipped'][what] = self.report['skipped'].get(what, 0) + 1


def _ys(lo: float, hi: float, step: float = STEP):
    n = max(1, int((hi - lo) // step))
    return [round((lo + (hi - lo) * (i + .5) / n) / 5) * 5. for i in range(n)]


# (Bank LVS source SHA, TIME_CONTROL identity) selects the measured wiring.
# None feeds only the left half. A pair adds right-half feeds with its
# top VDD bus this far above its rail and its top VSS bus at the given Y.
PERIPHERAL_BUS_MIN_COLS = 128
_GENERIC_RIGHT_BUSES = (2100., 2750.)
_PERIPHERAL_BUSES = {
    # 128x128
    ('91ff6ff7b19f7438263c324c52a33250b1c67e10b9eef357aaaa8db74155cc32',
     '032c7b229eca52db86a31a17555f92a0a474c54f180acc3ee196541f2c2f76c5'): None,
    # 256x256
    ('346eaed2b78911b268b096c25bfa65c29e5ec67ac81c2d1140843e6feb42e195',
     '75a84882fb6a4837a02524c8ca90a5a716c29cc910e5fa7dca0de3ccb55e2a26'): (2100., 2750.),
}


def _peripheral_taps(g: Grid, net: str, rail_y: float, bus_y: float, first_x: float,
                     pitch: float, columns: range, jog_layer: int, half_jog: float,
                     skipped: list | None = None) -> None:
    """Join one M4 rail to its VDD or VSS bus at the source-validated tap sites.

    With a `skipped` list (unmeasured frames) a blocked site is recorded and
    left out; otherwise it is an error."""
    top = NET_LAYER[net]

    def blocked(message: str) -> None:
        if skipped is None:
            raise ValueError(message)
        skipped.append(message)

    for col in columns:
        x = first_x + col * pitch
        if not g.stack(net, x, rail_y, 4, jog_layer):
            blocked(f'Blocked {net} peripheral supply stack at {(x, rail_y)} nm')
            continue
        if bus_y != rail_y:
            jog = g.box(x - half_jog, min(rail_y, bus_y) - half_jog,
                        x + half_jog, max(rail_y, bus_y) + half_jog)
            layer = f'm{jog_layer}'
            if not g.clear(layer, jog, net):
                blocked(f'Blocked {net} peripheral supply jog at {(x, rail_y)} nm')
                continue
            g.draw(layer, jog, net)
        if jog_layer != top and not g.stack(net, x, bus_y, jog_layer, top):
            blocked(f'Blocked {net} upper peripheral supply stack at {(x, bus_y)} nm')


def _peripheral_supply_buses(g: Grid, bank: dict, left: dict[str, tuple], right: dict[str, tuple],
                           right_top: tuple[float, float] | None, skipped: list | None = None) -> list[dict]:
    """Reinforce source-owned DIN/write supply rails using measured upper-metal tracks."""
    pitch = bank['core_pitch_nm']['column']
    bands = bank['periphery_bands_nm']
    edge = bands['precharge'][1]
    rails = {net: sorted(y for y in bank['supply_bars_nm'][net] if y <= edge)
             for net in ('VDD', 'VSS')}
    # Rails by role: the write slot's VDD, the sense slot's VDD and VSS, the
    # sense/precharge VDD, the bottom VSS and the sense slot's bottom VSS
    # (shared with the write slot's top, or V2.3.1 FakeRAM: the select-gated
    # write slot ends on its own VDD rail below a separate sense slot).
    write_top, (sense_lo, sense_hi) = bands['write'][1], bands['sense']
    inside = lambda net, lo, hi: [y for y in rails[net] if lo < y < hi]
    # The sense slot's bottom VSS is the band's lowest (an N:1 slot, V2.3.2,
    # starts with its select row below it; 2:1 has it at the band edge).
    sense_vss = [y for y in rails['VSS'] if sense_lo <= y < sense_hi]
    roles = dict(va=inside('VDD', 0., write_top)[:1], vb=inside('VDD', sense_lo, sense_hi),
                 vc=[y for y in rails['VDD'] if y == sense_hi], ga=[y for y in rails['VSS'] if y == 0.],
                 gb=sense_vss[:1], gc=sense_vss[1:])
    if any(len(ys) != 1 for ys in roles.values()):
        raise ValueError(f'Unexpected write, sense and precharge supply rails: {rails}')
    va, vb, vc, ga, gb, gc = (roles[k][0] for k in ('va', 'vb', 'vc', 'ga', 'gb', 'gc'))
    # (rail Y, first tap X relative to the half-array, upper bus Y, jog metal).
    left_vss_y = gb if right_top is None else gb - 300.
    lhs = {'VDD': ((va, 1000., va, 8), (vb, 600., vb + 450., 8), (vc, 600., vc, 8)),
           'VSS': ((ga, 1000., ga, 9), (gb, 1600., left_vss_y, 9), (gc, 600., gc, 9))}
    spans = {side: n for side, _, n in _spans(bank)}
    halves = [('left', 0., left, lhs)] if 'left' in spans else []
    if right_top is not None:
        # M7 output escapes cross three M4 supply rails on the right. Make
        # those taps on M6 and rise past M7 at the adjacent bus instead.
        vdd_rise, vss_track = right_top
        rhs = {'VDD': (*lhs['VDD'][:2], (vc, 600., vc + vdd_rise, 6)),
               'VSS': ((ga, 1000., ga - 1400., 6), lhs['VSS'][1], (gc, 1600., vss_track, 6))}
        halves.append(('right', _right_origin(bank), right, rhs))
    if not halves:
        raise ValueError('An unsplit bank needs right-half peripheral bus offsets')
    joins = []
    for side, origin, spines, sites in halves:
        columns = range(0, spans[side], MESH_PITCH)
        for net, tracks in sites.items():
            k = NET_LAYER[net]
            half = STRAP[k] / 2
            for rail_y, first_x, bus_y, jog_layer in tracks:
                if not g.strap(net, origin + 400., bus_y - half, sum(spines[net]) / 2, bus_y + half):
                    if skipped is None:
                        raise ValueError(f'Blocked {side} {net} peripheral bus at {bus_y} nm')
                    skipped.append(f'Blocked {side} {net} peripheral bus at {bus_y} nm')
                    continue
                # The left-only candidate uses an M7-pad-wide upper jog.
                half_jog = PAD[7][0] / 2 if right_top is None else half
                if jog_layer == 6:
                    half_jog = PAD[6][0] / 2
                _peripheral_taps(g, net, rail_y, bus_y, origin + first_x, pitch, columns, jog_layer, half_jog, skipped)
                joins.append(dict(side=side, net=net, rail_y_nm=rail_y, bus_y_nm=bus_y, taps=len(columns)))
    return joins


def _right_origin(bm: dict) -> float:
    """The right half's first data column (V2.3.2: past the tracking column and its separation slot)."""
    return bm.get('right_data_origin_nm', bm['array_origin_nm'][0])


def _spans(bm: dict) -> list[tuple[str, float, int]]:
    """(side, first data column x, columns) per array span: both halves of a
    column-split bank, or the one span right of an unsplit bank's left-edge
    decoder ('right', V2.3.2). Banks without `array_spans_nm` are split."""
    spans = bm.get('array_spans_nm')
    if spans is None:
        return [('left', 0., bm['cols'] // 2), ('right', _right_origin(bm), bm['cols'] // 2)]
    if len(spans) not in (1, 2):
        raise ValueError(f'Unexpected array spans {spans}')
    return [(('left', 'right')[i + 2 - len(spans)], float(x), int(n)) for i, (x, n) in enumerate(spans)]


def add_grid(b, bm: dict, left_trunks: dict, root: dict, macro_box: tuple, frame_box: tuple,
             controller_identity: str | None = None) -> dict:
    """Draw the supply grid; returns a report of straps, stacks and skipped sites."""
    g = Grid(b)
    x_left, y_bottom, x_right, y_top = macro_box
    cx, array_y = bm['array_origin_nm']
    core = bm['core_geometry']
    nc = bm['cols'] // 2
    W = bm['core_pitch_nm']['column']
    # core_y0: the bottom well strap's lower edge; the RWL load row lies below
    # it (V2.3.2), so the trunks span core_bottom .. core_y1.
    core_y0 = array_y - 460.
    core_bottom = core.get('origin_y_nm', core_y0)
    core_y1 = core_bottom + core['height_nm']
    rx0 = _right_origin(bm)
    spans = _spans(bm)
    nr = spans[-1][2]                        # right (or only) span's columns
    # Core supply trunks in each half's empty column slot (compact_array.VSS/VDD_TRUNK);
    # an unsplit bank's supply column takes the left core's place (compact_bank.SUPPLY_COLUMN).
    core_trunks = {'left': ({'VSS': nc * W + 300., 'VDD': nc * W + 800.} if len(spans) == 2
                            else dict(left_trunks)),
                   'right': {'VSS': rx0 + nr * W + 300., 'VDD': rx0 + nr * W + 800.}}
    report = g.report

    # Vertical straps. Right: VSS on M9 centred on the right core's VSS trunk,
    # VDD on M8 between it and the root trunks. Left: mirrored outside the
    # left trunks, clear of the controller frame.
    rv = core_trunks['right']['VDD']
    right = {'VSS': (core_trunks['right']['VSS'] - 400., core_trunks['right']['VSS'] + 400.),
             'VDD': (root['VDD'] - 205. - 500. - 500., root['VDD'] - 205. - 500.)}
    lv = left_trunks['VSS']
    # In the narrowest macros (4 columns) the left trunks sit near the macro
    # edge; move the VSS strap inside it (no shift elsewhere).
    inside = max(0., x_left - (lv - 2700.))
    left = {'VSS': (lv - 2700. + inside, lv - 1900. + inside), 'VDD': (lv - 1300., lv - 800.)}
    # Top straps: the highest clear band below the macro top. A vertical M9
    # riser crosses the decoder, so the top VSS strap is M7 (clear above the
    # periphery's M7 feedback returns), at least 1 um below the VDD strap.
    top_layer = {'VDD': 8, 'VSS': 7}
    top_y = {}
    for net in ('VDD', 'VSS'):
        layer, half = f'm{top_layer[net]}', TOP_STRAP / 2
        ceiling = y_top - 300. - half if net == 'VDD' else top_y['VDD'] - TOP_STRAP - 1000.
        for k in range(120):
            y = round((ceiling - 100. * k) / 5) * 5.
            if g.clear(layer, g.box(left[net][0], y - half, right[net][1], y + half), net):
                top_y[net] = y
                break
        else:
            y = y_top - 300. - half
            band = g.local(layer, left[net][0], y - 8000., right[net][1], y + half)
            nm = g.b.ly.dbu * 1000
            blockers = [[round(v * nm) for v in (q.bbox().left, q.bbox().bottom, q.bbox().right, q.bbox().top)]
                        for q in band.each()][:6]
            raise ValueError(f'No clear top {net} band on {layer}; blockers {blockers}')
    report['top_strap_y_nm'] = top_y
    for side, xs in (('right', right), ('left', left)):
        for net, (x0, x1) in xs.items():
            if not g.strap(net, x0, y_bottom + 200., x1, top_y['VDD'] + TOP_STRAP / 2):
                raise ValueError(f'{side} {net} strap is blocked; the supply grid needs a clear column')
    # Supply pins at both ends of the left straps: otherwise the decoder,
    # controller and left half return through the top strap to the right pins.
    for net, (x0, x1) in left.items():
        layer = f'm{NET_LAYER[net]}'
        g.edge_pin(net, layer, x0, x1, y_bottom + 300., y_bottom, 'bottom')
        g.edge_pin(net, layer, x0, x1, top_y['VDD'] + TOP_STRAP / 2 - 100., y_top, 'top')
    half = TOP_STRAP / 2
    g.strap('VDD', left['VDD'][0], top_y['VDD'] - half, right['VDD'][1], top_y['VDD'] + half)
    g.strap('VSS', left['VSS'][0], top_y['VSS'] - half, right['VSS'][1], top_y['VSS'] + half, layer='m7')
    # The M7 VSS strap joins each M9 VSS strap through M7-M9 stacks.
    for x in (sum(left['VSS']) / 2, sum(right['VSS']) / 2):
        joined = sum(g.stack('VSS', x, top_y['VSS'] + dy, 7, 9) for dy in (-500., 0., 500.))
        if not joined:
            raise ValueError('Top VSS strap cannot join a vertical VSS strap')

    # Joins: (trunk x, y range, landing metal) -> strap x edge.
    def join(net, x, lo, hi, low, strap_edge, label, xmax=None):
        for y in _ys(lo, hi):
            for dy in (0., 200., -200., 400., -400.):
                if g.stack(net, x, y + dy, low, NET_LAYER[net], xmax):
                    if g.jumper(net, x, strap_edge, y + dy):
                        break
            else:
                g.skip(label)

    # Right root M6 trunks (bottom to top edge); VDD and VSS sites interleave.
    join('VDD', root['VDD'], y_bottom + 300., y_top - 300., 6, right['VDD'][1], 'right root VDD', x_right)
    join('VSS', root['VSS'], y_bottom + 300. + STEP / 2, y_top - 300., 6, right['VSS'][1], 'right root VSS',
         x_right)
    # Core M4 trunks in both halves.
    join('VSS', core_trunks['right']['VSS'], core_bottom + 300., core_y1 - 300., 4, right['VSS'][1], 'right core VSS')
    join('VDD', rv, core_bottom + 300. + STEP / 2, core_y1 - 300., 4, right['VDD'][0], 'right core VDD')
    join('VSS', core_trunks['left']['VSS'], core_bottom + 300., core_y1 - 300., 4, left['VSS'][1], 'left core VSS')
    join('VDD', core_trunks['left']['VDD'], core_bottom + 300. + STEP / 2, core_y1 - 300., 4, left['VDD'][1],
         'left core VDD')
    # Decoder M2 supply spines (compact_decoder: x = 50/200 from the decoder
    # origin) tie to the left core's M4 trunks in the M3 gaps between rows.
    dx, dy0, dx1, dy1 = bm['decoder_bbox_nm']
    spines = {'VDD': dx + 50., 'VSS': dx + 200.}
    H = bm['core_pitch_nm']['row']
    for k in range(int((dy1 - dy0) // (H / 4))):
        y = dy0 + k * H / 4
        order = ('VSS', 'VDD') if int((y - dy0) // H) % 2 else ('VDD', 'VSS')
        for net in order:
            if g.tie(net, spines[net], core_trunks['left'][net], y):
                break
    for net in ('VDD', 'VSS'):
        if not g.report['stacks'].get(f'{net} spine ties'):
            g.skip(f'decoder {net} spine')
    # Each band's VSS M1 rail meets the M2 spine through one via1 (88 ohm in
    # the kit deck). Extra cuts on an M2 stub over the rail, inside the
    # 220 nm next to the rail that decoder gates keep free of M2. VDD rails
    # cannot: their stub would cross the VSS spine.
    xs = spines['VSS']
    rail_ys = []
    for q in g.local('v1', xs - 50., dy0, xs + 50., dy1).each():
        bb = q.bbox()
        rail_ys.append(round((bb.top + bb.bottom) / 2 * g.b.ly.dbu * 1000 / 2.5) * 2.5)
        g.rail_cuts('VSS', xs, (bb.top + bb.bottom) / 2 * g.b.ly.dbu * 1000, 1., extra=4, level=1)
    # Band VSS rails are 70 nm M1 from the wordline drivers at the decoder's right
    # end to the spine (20-38 um); a falling wordline lifted its band's held-low
    # neighbours through them (128x128: WL125 0.165 V as WL127 fell). Facing
    # rails 200 nm apart at band boundaries merge into one 270 nm bus (0.09 um
    # wide-metal spacing). The edge bands' single rails widen outward to 270 nm under
    # an M2 bus that joins the VSS spine, stitched by via1.
    rail_ys.sort()
    x_end = dx1 - 100.
    merged = sum(g.fill('VSS', 'm1', xs - 35., x_end, lo - 35., hi + 35., 90.,
                        [(xs, lo - 2.5, x_end, lo + 2.5), (xs, hi - 2.5, x_end, hi + 2.5)])
                 for lo, hi in zip(rail_ys, rail_ys[1:]) if abs(hi - lo - 200.) < 1.)
    report['decoder_vss_m1_merged_um'] = round(merged / 1000., 1)
    if rail_ys:
        # The edge bands' single rails (top and bottom of the decoder) widen away
        # from the decoder under an M2 bus. The bus keeps 90 nm from the band's M2
        # line over the rail (to 30-40 nm past it); a neck joins it to the spine.
        spine = [(xs - 2.5, rail_ys[0], xs + 2.5, rail_ys[-1])]
        for side, rail, sign in (('top', rail_ys[-1], 1.), ('bottom', rail_ys[0], -1.)):
            def band(a, b):
                return tuple(sorted((rail + sign * a, rail + sign * b)))
            widened = g.fill('VSS', 'm1', xs + 300., x_end, *band(35., 235.), 90., [(xs, rail - 2.5, x_end, rail + 2.5)])
            # The neck is minimum width (70 nm rule). At the top the bus starts flush
            # with the neck (no M2 notch); below the decoder it starts 90 nm from the
            # VDD spine (x - 150), inside the VSS spine that continues down there.
            # Below the decoder M2 on the rail reaches 35 nm under it, so that bus sits
            # 10 nm lower to keep its 90 nm halo clear and merge with the spine.
            near, far, cut = (120., 390., 177.5) if side == 'top' else (130., 400., 182.5)
            neck = g.fill('VSS', 'm2', xs - 35., xs + 35., *band(30., near + 10.), 70., spine)
            bus = g.fill('VSS', 'm2', xs - (35. if side == 'top' else 25.), x_end, *band(near, far), 90., spine)
            # The spine's merged M2 must reach into the bus, or the bus only shunts the rail.
            ylo, yhi = sorted((rail, rail + sign * far))
            b0, b1 = band(near, far)
            on_spine = g.local('m2', xs - 50., ylo, xs + 400., yhi).interacting(
                g.box(xs - 2.5, rail - 2.5, xs + 2.5, rail + 2.5))
            joined = not (on_spine & g.box(xs + 200., b0, xs + 300., b1)).is_empty()
            report[f'decoder_{side}_rail'] = dict(m1_widened_um=round(widened / 1000., 1), m2_bus_um=round(bus / 1000., 1),
                                                  spine_neck=bool(neck), bus_on_spine=joined,
                                                  via1=g.stitch('VSS', xs + 400., x_end - 100., rail + sign * cut))
    # Controller rows: VSS M2 rails join one M3 trunk at the frame's left
    # edge and VDD rails one M3 trunk at its right edge (time_control), each
    # with a single bank feed. Bridge both to the adjacent left M6 trunks.
    fx0, fy0, fx1, fy1 = frame_box
    # A strap pair in the gap between the controller frame and the right half,
    # on M3 (M2/M3 are free there; M4, M5 stubs, M7 and M10 cross it), from
    # supply pins at the macro bottom up to the core. Every controller rail
    # also leaves its right end there (below), so the enable buffers no longer
    # share one rail's left exit. 480 nm keeps them below the 0.5 um
    # wide-metal class; they keep its 0.27 um spacing.
    gap = {}
    if cx - fx1 >= 2000.:
        for net, (x0, x1) in {'VDD': (fx1 + 210., fx1 + 690.), 'VSS': (fx1 + 960., fx1 + 1440.)}.items():
            for k in range(200):
                y_hi = round((core_bottom - 300. - 100. * k) / 5) * 5.
                if y_hi >= fy0 + 2000. and g.strap(net, x0, y_bottom, x1, y_hi, 'm3', space=GAP_SPACE):
                    gap[net] = (x0 + x1) / 2
                    report.setdefault('pins', []).append(dict(net=net, side='bottom', x_nm=(x0 + x1) / 2,
                                                              y_nm=y_bottom + 250., layer='m3'))
                    break
            else:
                g.skip(f'gap {net} strap')
    m3 = g.local('m3', fx0, fy0, fx0 + 400., fy1) & g.box(fx0, fy0, fx0 + 400., fy1)
    trunks3 = [q.bbox() for q in m3.each() if q.bbox().height() > q.bbox().width() * 10]
    nm = g.b.ly.dbu * 1000
    if trunks3:
        t = max(trunks3, key=lambda q: q.height())
        # A native supply access can jog out of the vertical trunk at its
        # bottom. Find the trunk centre through its middle, not its full bbox.
        mid_y = (t.top + t.bottom) / 2 * nm
        section = g.local('m3', t.left * nm, mid_y - 5., t.right * nm, mid_y + 5.)
        section &= g.box(t.left * nm, mid_y - 5., t.right * nm, mid_y + 5.)
        cross = section.bbox()
        xc = (cross.left + cross.right) / 2 * nm
        # VDD rails sit at fixed heights: bridge them first; VSS can tie
        # anywhere along its M3 trunk and fills the remaining gaps.
        rails = g.local('m2', xc - 100., fy0, xc + 2000., fy1) & g.box(xc - 100., fy0, xc + 2000., fy1)
        found = []
        for q in rails.each():
            bb = q.bbox()
            y = round((bb.top + bb.bottom) / 2 * nm / 2.5) * 2.5
            if bb.width() < bb.height() or bb.left * nm > xc + 100.:
                continue
            # A VSS rail's single via2 joins the M3 edge trunk; a VDD rail has none here.
            net = 'VSS' if not g.local('v2', xc - 50., y - 50., xc + 50., y + 50.).is_empty() else 'VDD'
            found.append((net, bb.left * nm + 40., y))
        # Each row rail reaches its edge trunk through one 88-ohm via2 (kit
        # value); the rail's own bridge, with doubled via2, bypasses it.
        # Extra cuts at each rail's own edge trunk: VSS at the left M3
        # trunk, VDD at the right one (time_control: x = width - 100).
        x_vdd = fx1 - 100.
        for net, _, y in found:
            if net == 'VSS':
                g.rail_cuts('VSS', xc, y, 1.)
            elif not g.local('v2', x_vdd - 50., y - 50., x_vdd + 50., y + 50.).is_empty():
                g.rail_cuts('VDD', x_vdd, y, -1.)
        # VSS rails first: their run to the farther VSS trunk crosses the
        # VDD stack column; VDD rails then jog around them where needed.
        for net in ('VSS', 'VDD'):
            for _, x_rail, y in [f for f in found if f[0] == net]:
                if not any(g.bridge_jog(net, x_rail, y, left_trunks[net], y + dy)
                           for dy in (0., 300., -300., 500., -500., 700., -700., 900., -900.)):
                    g.skip(f'controller {net} rail')
        last = None
        for k in range(int((t.top - t.bottom) * nm // 100)):
            y = t.bottom * nm + 100. + 100. * k
            if last is not None and y - last < 900.:
                continue
            if g.bridge('VSS', xc, y, 3, left_trunks['VSS'], 6, 4):
                last = y
        # Right exits: each rail's M2 continues into the gap and joins its M3
        # gap strap through a 3 x 2 via2 array; the second row points away from
        # the neighbouring rail of the other net, 190 nm away. VSS runs pass
        # under the VDD strap.
        for net, _, y in found:
            if net in gap and not any(g.gap_exit(net, fx1 - 300., y, gap[net], cols,
                                                 150. if net == 'VSS' else -150.) for cols in (3, 2)):
                g.skip(f'controller {net} right exit')
    else:
        g.skip('controller VSS trunk')
    # Left M6 trunks below the core.
    for net in ('VDD', 'VSS'):
        lx = left_trunks[net]
        join(net, lx, y_bottom + 300. + (STEP / 2 if net == 'VDD' else 0.), core_bottom - 300., 6, left[net][1],
             f'left trunk {net}')
    report['array_mesh'] = array_mesh(g, bm, core_y0, top_y['VSS'], left['VSS'])
    report['array_vdd_straps'] = array_vdd_straps(g, bm, core_y0, left['VDD'], right['VDD'])
    identity = (bm.get('source_sha256'), controller_identity)
    if bm.get('cell_type') == '10T' and identity in _PERIPHERAL_BUSES:
        report['peripheral_supply_buses'] = _peripheral_supply_buses(g, bm, left, right, _PERIPHERAL_BUSES[identity])
    elif bm.get('cell_type') == '10T' and bm['cols'] >= PERIPHERAL_BUS_MIN_COLS:
        # Unmeasured 10T frames (another controller or shape) get the
        # peripheral feeds on both halves wherever the tracks are free: at
        # 128 columns a one-ended write-supply rail let DIN_BUF sag to
        # 0.71 VDD (FF -40 C), and a 32x128 bank fed on the left only still
        # sagged to 0.86 VDD in the right half. The right-half bus offsets
        # are the 256x256 measured ones; blocked taps are skipped and reported.
        skipped = []
        report['peripheral_supply_buses'] = _peripheral_supply_buses(g, bm, left, right, _GENERIC_RIGHT_BUSES, skipped)
        report['peripheral_supply_skipped'] = skipped
    if bm.get('write_vss_feeds'):
        bused = {j['rail_y_nm'] for j in report.get('peripheral_supply_buses', []) if j['net'] == 'VSS'}
        rails = [feed['rail_y_nm'] for feed in bm['write_vss_feeds'] if feed['rail_y_nm'] not in bused]
        if rails:
            report['write_vss_buses'] = write_vss_bus(g, bm, rails, left, right)
    if bm.get('write_vss_feeds') and bm['cols'] >= CONTROL_STRAP['min_cols']:
        # FakeRAM macros only (write_vss_feeds): legacy 256-column macros keep
        # their V2.3.0 layouts.
        report['control_bar_straps'] = control_bar_straps(g, bm)
    if bm.get('write_vss_feeds'):
        # FakeRAM macros (every V2.3.2 macro); legacy macros keep their V2.3.0 grid.
        # After the buses and PRE straps, so their tracks stay as they were.
        report['precharge_vdd_feed'] = precharge_vdd_feed(g, bm, core_y0 + 147.5,
                                                          dict(left=left['VDD'], right=right['VDD']))
    if bm.get('write_vss_feeds') and bm['cols'] >= DECODER_SHUNT['min_cols'] and rail_ys:
        # FakeRAM macros only, after every other grid element.
        report['decoder_vss_shunt'] = decoder_vss_shunt(g, bm, xs, rail_ys, core_trunks['left'])
    return report


# V2.3.1: M6 straps over the PRE bars of FakeRAM macros with 128-column halves and up.
CONTROL_STRAP = dict(nets=('PRE',), min_cols=256, width=800., margin=400., min_fraction=.75, min_segment=1000.,
                     offsets=(562.5, 500., 625., 437.5, 687.5), detour=dict(dy=1450., width=800.),
                     crossing_widths=(800., 480., 300.))


def control_bar_straps(g: Grid, bm: dict) -> list[dict]:
    """Reinforce PRE and long unsplit 6T isolation bars on M6.

    A half's control bar is one 140 nm M4 line through its slots (288 um and
    about 1 kohm at 256 columns per half). With the wordline on, every
    bitline's discharge couples into the precharge gates along the bar, and
    on 32x512 at FF -40 C the far end drooped to 0.70 V (near-centre 0.79 V)
    against the 0.88 V device-off level while the controller held 0.89 V, so
    the precharge devices re-opened during the read (pre_exclusion) and the
    w_en edge dipped the bar before the write wordline (restore_once). M6 is
    free over the slot bands (the bank's M6 trunks sit in the controller
    channel), so an 800 nm strap runs the bar's length with an M4-M6 stack
    per slot at an in-slot x clear of the M5 bitlines. The strap is in the
    0.27 um wide-metal class; it stays under the 0.9 um parallel run that
    class's spacing needs against the 10T tap jogs it ends at, and the
    segments between those jogs leave the bare bar's 0.6 ohm per gap (a 480
    nm strap left the 10T right far end at 0.889 V). It fails loud below
    `min_fraction` stacks or strapped length. 256-column halves held the bar
    above 1.03 V and keep the bare bar.
    """
    pitch = bm['core_pitch_nm']['column']
    width, half = CONTROL_STRAP['width'], CONTROL_STRAP['width'] / 2
    nm = g.b.ly.dbu * 1000
    out = []
    nets = CONTROL_STRAP['nets']
    if bm['cell_type'] == '6T' and not bm['column_split']:
        # The full-length isolation bar picked up the bitline restore edge.
        nets += ('sa_iso',)
    for net in nets:
        for y in bm['control_bars_nm'][net]:
            for side, origin, ncols in _spans(bm):
                span = origin + ncols * pitch
                bars = g.local('m4', origin - 1000., y - 70., span + 2000., y + 70.)
                bars = [q.bbox() for q in bars.each() if q.bbox().width() * nm > 10 * pitch
                        and abs((q.bbox().top + q.bbox().bottom) / 2 * nm - y) < 100.]
                if len(bars) != 1:
                    raise ValueError(f'{side} {net} bar at {y} nm: expected one M4 bar, found {len(bars)}')
                bar = bars[0]
                # The strap covers the half's columns only: the bar's stub into
                # the controller channel meets its own M6 trunk pad and the
                # bank's M6 supply trunks. It runs in segments between the M6
                # already crossing the band (10T peripheral-bus taps jog on M6
                # past the bar every fourth column).
                x0 = max(bar.left * nm, origin) + CONTROL_STRAP['margin']
                x1 = min(bar.right * nm, span) - CONTROL_STRAP['margin']
                gap = SPACE[6] + 5.
                band = g.local('m6', x0 - gap, y - half - gap, x1 + gap, y + half + gap)
                blockers = sorted((q.bbox().left * nm - gap, q.bbox().right * nm + gap) for q in band.each())
                segments, start = [], x0
                for bl, br in blockers:
                    if br <= x0 or bl >= x1:
                        continue
                    if bl - start >= CONTROL_STRAP['min_segment']:
                        segments.append((start, bl))
                    start = max(start, br)
                if x1 - start >= CONTROL_STRAP['min_segment']:
                    segments.append((start, x1))
                covered = sum(b - a for a, b in segments) / (x1 - x0)
                if covered < CONTROL_STRAP['min_fraction']:
                    raise ValueError(f'{side} {net} M6 strap at {y} nm covers {covered:.0%} of the bar: '
                                     f'{len(blockers)} M6 blockers, first {blockers[:3]}')
                for a, b2 in segments:
                    if not g.strap(net, a, y - half, b2, y + half, 'm6'):
                        raise ValueError(f'Blocked {side} {net} M6 strap segment {a:.0f}..{b2:.0f} at {y} nm')
                pad = PAD[6][0] / 2
                def strapped(x):
                    return any(a + pad <= x <= b2 - pad for a, b2 in segments)
                # Stack sites: the preferred in-slot offsets first (between the
                # 6T bitline stacks), then a 62.5 nm scan of the slot (10T
                # bitlines and the peripheral-tap jogs sit elsewhere); the
                # stack's own pad checks keep the M5 spacing.
                scan = [k * 62.5 for k in range(int(300 / 62.5), int((2 * pitch - 300) / 62.5) + 1)]
                offsets = list(CONTROL_STRAP['offsets']) + [dx for dx in scan if dx not in CONTROL_STRAP['offsets']]
                slots = [c for c in range(0, ncols, 2)
                         if x0 + half <= origin + c * pitch + CONTROL_STRAP['offsets'][0] <= x1 - half]
                skipped = []
                for c in slots:
                    reasons = []
                    for dx in offsets:
                        x = origin + c * pitch + dx
                        if not strapped(x):
                            reasons.append(f'{dx:.0f}:gap')
                            continue
                        if g.stack(net, x, y, 4, 6, grid=2.5):
                            break
                        reasons.append(f'{dx:.0f}:{g.why}')
                    else:
                        skipped.append(f'slot {c // 2}: ' + ' '.join(reasons[:8]))
                placed = len(slots) - len(skipped)
                if placed < CONTROL_STRAP['min_fraction'] * len(slots):
                    raise ValueError(f'{side} {net} strap at {y} nm: {placed}/{len(slots)} stacks; {skipped[:4]}')
                # Between segments only the bare 140 nm bar carries the half's
                # current: the 63 gaps of a 10T right half (its peripheral-tap
                # M6 jogs) left a 142 mV gradient to the far end (0.888 V at
                # FF -40 C) that a wider strap did not change. M7 (a far-end
                # return) and M8 (a peripheral bus) sit over the bar there, so
                # each gap is bridged on M6 above the jogs: two legs on the
                # neighbouring segment ends and a run across, as wide as the
                # strap; a blocked detour leaves its gap bare and is reported.
                det = CONTROL_STRAP['detour']
                yd, hd = y + det['dy'], det['width'] / 2
                bridged, bare = 0, []
                for (a0, a1), (b0, b1) in zip(segments, segments[1:]):
                    xa0, xb1 = a1 - det['width'], b0 + det['width']
                    if xa0 < a0 or xb1 > b1:
                        bare.append(f'{a1:.0f}..{b0:.0f}:short')
                        continue
                    shape = (g.box(xa0, y + half, a1, yd + hd) + g.box(b0, y + half, xb1, yd + hd)
                             + g.box(xa0, yd - hd, xb1, yd + hd)).merged()
                    if not g.clear('m6', shape, net):
                        bare.append(f'{a1:.0f}..{b0:.0f}:m6')
                        continue
                    g.draw('m6', shape, net)
                    bridged += 1
                crossing = None
                if side == 'left':
                    # The left bar reaches its M6 trunk beside the right half
                    # through the bank's 145 nm M6 channel crossing (132 um,
                    # about 180 ohm): with the bar strapped it held the whole
                    # left half 116 mV below the controller pin. Strap the
                    # crossing as wide as its neighbours allow; it merges with
                    # the crossing and the trunk pad (same net).
                    # The strap starts inside the channel: the bank's M6 supply
                    # trunks stand just left of it, over the bar's last 2 um.
                    tx = bm['control_trunks_nm'][net]
                    xc0 = bm['controller_channel_nm'][0] + 100.
                    xc1 = tx + PAD[6][0] / 2
                    # The bank's crossing and trunk pad are this net's metal the
                    # grid did not draw: pass them as the clearance target.
                    near = g.local('m6', xc0, y - 200., xc1, y + 200.)
                    own = near.interacting(g.box(xc0 + 1000., y - 2.5, xc0 + 1005., y + 2.5)
                                           + g.box(tx - 2.5, y - 2.5, tx + 2.5, y + 2.5))
                    for w in CONTROL_STRAP['crossing_widths']:
                        shape = g.box(xc0, y - w / 2, xc1, y + w / 2)
                        if not own.is_empty() and g.clear('m6', shape, net, own):
                            g.draw('m6', shape, net)
                            crossing = w
                            break
                    if crossing is None:
                        g.skip(f'{net} channel crossing strap')
                out.append(dict(net=net, side=side, bar_y_nm=y, strap_nm=[x0, y - half, x1, y + half],
                                segments=[[a, b2] for a, b2 in segments], covered=round(covered, 3),
                                stacks=placed, slots=len(slots), skipped=skipped,
                                detours=bridged, bare_gaps=bare, crossing_width_nm=crossing))
    return out


# V2.3.1 FakeRAM: M9 VSS buses over each half's write-slot VSS bars.
WRITE_BUS = dict(width=1400., tap_columns=8, first_x=1000., min_fraction=.75, narrow_sites=3,
                 offsets=(1000., 1125., 875., 1250., 1375.), search=3500., step=100.)


def _write_tap_clear(g: Grid, x: float, rail_y: float, bus_y: float) -> bool:
    """Would an M4 rail tap at x reach an M9 bus at bus_y (no drawing)?

    Pads of a straight stack when the bus sits on the rail; otherwise the
    M5/M6 pads at the rail, an M6 jog and the M7-M9 pads at the bus.
    """
    def pad(k, y):
        w, h = PAD[k]
        return g.clear(f'm{k}', g.box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), 'VSS')
    if g.at('m4', x, rail_y).is_empty():
        g.why = 'no m4'
        return False
    for k in (5, 6):
        if not pad(k, rail_y):
            g.why = f'm{k}'
            return False
    if bus_y != rail_y:
        hj = PAD[6][0] / 2
        if not g.clear('m6', g.box(x - hj, min(rail_y, bus_y) - hj, x + hj, max(rail_y, bus_y) + hj), 'VSS'):
            g.why = 'm6 jog'
            return False
    for k in (7, 8, 9):
        if not pad(k, bus_y):
            g.why = f'm{k}'
            return False
    return True


def _write_tap(g: Grid, x: float, rail_y: float, bus_y: float) -> bool:
    """Draw one rail-to-bus tap; False (with g.why) when a cut or pad is blocked."""
    if not _write_tap_clear(g, x, rail_y, bus_y):
        return False
    if bus_y == rail_y:
        return g.stack('VSS', x, rail_y, 4, 9)
    if not g.stack('VSS', x, rail_y, 4, 6):
        return False
    hj = PAD[6][0] / 2
    g.draw('m6', g.box(x - hj, min(rail_y, bus_y) - hj, x + hj, max(rail_y, bus_y) + hj), 'VSS')
    return g.stack('VSS', x, bus_y, 6, 9)


def _m9_runs(g: Grid, x0: float, x1: float, y: float, reach: float) -> list[float]:
    """Centre heights of horizontal M9 VSS runs (at most 1.5 um tall) that span
    x0+400..x1-400 within `reach` of y. The grid's own M9 is one merged
    region (buses merge into the vertical straps), so runs are read through
    thin probes at both ends of the span."""
    own = g.own.get(('VSS', 'm9'), pya.Region())
    if own.is_empty():
        return []
    nm = g.b.ly.dbu * 1000
    runs = []
    for q in (own & g.box(x0 + 400., y - reach, x0 + 405., y + reach)).each():
        bb = q.bbox()
        if bb.height() * nm > 1500.:
            continue
        c = round((bb.top + bb.bottom) / 2 * nm / 5) * 5.
        if not (own & g.box(x1 - 405., c - 5., x1 - 400., c + 5.)).is_empty():
            runs.append(c)
    return runs


def write_vss_bus(g: Grid, bm: dict, rails: list[float], left: dict, right: dict) -> list[dict]:
    """Feed the select-gated write slot's VSS bars from an M9 bus per half and rail.

    The 140 nm M4 bars (about 3.4 ohm per slot) are fed from one end of each
    half. With every selected driver pulling a bitline low, the tristate
    rail rose 0.19-0.22 V on 64x64 at FF and the unselected columns' local
    enables followed it; the select NANDs' discharge lifted the bottom rail,
    and the output latches abutting it, 0.12 V on 64x68. A 1.4 um M9 bus
    (below the 1.5 um wide-metal class) runs from the half's far end to its
    vertical M9 VSS strap, with an M4-M9 stack every eighth column (via3 and
    up are 0 ohm in the kit deck; x = 1000 nm into a slot clears the M5
    risers). The control bars' M7 far-end returns cross the right half at
    heights that vary with the frame, so each bus takes the nearest height
    (the rail first) whose M7-M9 pads clear at enough tap sites, and its
    taps then jog on M6 from the rail; a bus keeps the M9 spacing from every
    other M9 run (a 10T peripheral bus, the half's other write bus) so no two
    buses merge past the 1.5 um wide-metal class. Rails that already have a
    peripheral bus (10T) are left out by the caller; where no new bus fits
    but an existing M9 VSS run spans the half within reach (the 10T right
    half's peripheral bus), the taps join that run instead. Halves narrower
    than one tap group (4 columns) keep their trunk-end feed.
    """
    pitch = bm['core_pitch_nm']['column']
    width = WRITE_BUS['width']
    half = width / 2
    joins = []
    spans = _spans(bm)
    if min(n for _, _, n in spans) < WRITE_BUS['tap_columns']:
        # Halves narrower than one tap group (4-column arrays) have one-slot
        # bars: their trunk-end feed and the slot's own multi-cut rails are kept.
        return [dict(side=side, skipped='half narrower than one tap group; trunk-end feed kept')
                for side, _, _ in spans]
    for side, origin, ncols in spans:
        spines = left if side == 'left' else right
        x0, x1 = sorted((origin + 400., sum(spines['VSS']) / 2))
        cols = [c for c in range(0, ncols, WRITE_BUS['tap_columns'])
                if x0 + 400. <= origin + WRITE_BUS['first_x'] + c * pitch <= x1 - 400.]
        if not cols:
            raise ValueError(f'{side} write VSS bus has no tap column')
        # Each site may use any slot of its column group and any of the
        # in-slot positions clear of the M5 risers (562.5 / 1687.5 nm).
        sites = {c: [x for x in (origin + c * pitch + slot * 2 * pitch + dx
                                 for slot in range(WRITE_BUS['tap_columns'] // 2) for dx in WRITE_BUS['offsets'])
                     if x0 + 400. <= x <= x1 - 400. and x < origin + ncols * pitch]
                 for c in cols}
        # A narrow half (at most `narrow_sites` tap groups: the 36-column class
        # probes) takes the height with the most clear sites and accepts a
        # single placed tap, or keeps its trunk-end feed when no height
        # clears: its bars are short enough (nine slots, about 30 ohm) that
        # the bounce stays bounded.
        narrow = len(cols) <= WRITE_BUS['narrow_sites']
        for y in sorted(rails):
            need = WRITE_BUS['min_fraction'] * len(cols)
            best = None
            # Candidates in order: a new bus on the rail, new buses at
            # +-100 nm steps, then an existing M9 VSS run spanning the half
            # within reach (a 10T peripheral bus: the 10T right half has no
            # free 3.2 um M9 corridor between its peripheral buses).
            runs = sorted(_m9_runs(g, x0, x1, y, WRITE_BUS['search']), key=lambda c: abs(c - y))
            steps = int(WRITE_BUS['search'] // WRITE_BUS['step'])
            shifted = sorted((k * WRITE_BUS['step'] * sign for k in range(1, steps + 1) for sign in (1, -1)),
                             key=lambda d: (abs(d), -d))
            candidates = [(y, False)] + [(y + dy, False) for dy in shifted] + [(c, True) for c in runs]
            for bus_y, shared in candidates:
                if not shared:
                    bus = g.box(x0, bus_y - half, x1, bus_y + half)
                    # Clear of every other M9 run (the half's other write bus,
                    # a 10T peripheral bus) by the M9 spacing: merging two
                    # 1.4 um buses would pass the 1.5 um wide-metal class. The
                    # vertical VSS strap the bus ends on is excepted.
                    keep = g.box(x0, bus_y - half - SPACE[9], x1 - STRAP[9] / 2 - SPACE[9], bus_y + half + SPACE[9])
                    if not (g.local('m9', x0, bus_y - half - SPACE[9], x1, bus_y + half + SPACE[9]) & keep).is_empty() \
                            or not g.clear('m9', bus, 'VSS'):
                        continue
                clear = sum(any(_write_tap_clear(g, x, y, bus_y) for x in xs) for xs in sites.values())
                if clear >= need:
                    break
                if clear and (best is None or clear > best[0]):
                    best = (clear, bus_y, shared)
            else:
                if not narrow:
                    raise ValueError(f'{side} write VSS bus for the {y} nm rail: no M9 height within '
                                     f'{WRITE_BUS["search"]:.0f} nm clears the M7-M9 pads at {need:.0f} tap sites')
                if best is None:
                    joins.append(dict(side=side, rail_y_nm=y, skipped='narrow half: no M9 height clears a tap '
                                                                      'site; trunk-end feed kept'))
                    continue
                _, bus_y, shared = best
            if not shared and not g.strap('VSS', x0, bus_y - half, x1, bus_y + half):
                raise ValueError(f'Blocked {side} write VSS bus at {bus_y} nm')
            skipped = []
            for c, xs in sites.items():
                reasons = []
                for x in xs:
                    if _write_tap(g, x, y, bus_y):
                        break
                    reasons.append(f'{x - origin:.0f}:{g.why}')
                else:
                    skipped.append(f'column {c}: ' + ' '.join(reasons[:6]))
            placed = len(cols) - len(skipped)
            if placed < (1 if narrow else need):
                raise ValueError(f'{side} write VSS bus at {bus_y} nm for the {y} nm rail: '
                                 f'{placed}/{len(cols)} taps; {skipped[:4]}')
            joins.append(dict(side=side, rail_y_nm=y, bus_y_nm=bus_y, shared_run=shared,
                              bus_nm=None if shared else [x0, bus_y - half, x1, bus_y + half],
                              taps=placed, sites=len(cols), relaxed=placed < need, skipped=skipped))
    return joins


def array_mesh(g: Grid, bm: dict, core_y0: float, top_vss_y: float, left_vss: tuple) -> dict:
    """M4 VSS straps over both half-arrays, tying every row-edge M3 VSS rail together.

    A cell row has VSS on 70 nm M3 rails along both row edges (compact_core),
    and each half-array joins them to its M4 trunk in the empty column slot
    at one end only (compact_array). A read sinks the whole row's current
    along that row's two rails: at 128x128 FF 1.1 V -40 C the far-end cells'
    ground rose about 0.35 V and the read flipped them. With a strap at every
    fourth column centre and a via3 on each rail, the row current spreads
    over every rail of the half-array. M4-M7 are otherwise empty over the
    data columns; the bitline drop pads at the bottom sit 250 nm to either
    side of a column centre. Straps also stack to the top M7 VSS strap where
    it crosses them, and left-half straps beside the left M9 VSS strap join
    it, because the left core's M4 trunk lies under the M6 wordline
    crossings and has no stack of its own.
    """
    cx, array_y = bm['array_origin_nm']
    rows = bm['rows']
    W, H = bm['core_pitch_nm']['column'], bm['core_pitch_nm']['row']
    yt = array_y + rows * H
    # compact_array.make_core VSS M3 rails: each well-strap row's rail 165 nm
    # below its top edge and every array row edge. The RWL load row below the
    # bottom strap keeps its trunk feed: its M4 fold-back runs under the mesh.
    rails = [core_y0 + 295.] + [array_y + k * H for k in range(rows + 1)] + [yt + 295.]
    out = dict(pitch_columns=MESH_PITCH, straps=0, via3=0, m7_stacks=0, m9_joins=0, skipped={})
    counted = dict(g.report['stacks'])      # mesh stacks are reported under array_mesh only

    def skip(what):
        out['skipped'][what] = out['skipped'].get(what, 0) + 1

    for side, x0, nc in _spans(bm):
        for c in range(1, nc, MESH_PITCH):
            # Column centre on the 5 nm grid that stack() snaps to.
            x = (x0 + c * W + W / 2) // 5 * 5.
            strap = g.box(x - 70., rails[0] - 70., x + 70., rails[-1] + 70.)
            if not g.clear('m4', strap, 'VSS'):
                skip(f'{side} strap')
                continue
            g.draw('m4', strap, 'VSS')
            out['straps'] += 1
            for y in rails:
                cut = g.box(x - 35., y - 35., x + 35., y + 35.)
                if (cut - g.at('m3', x, y)).is_empty() and g.clear('v3', cut, 'VSS'):
                    g.draw('v3', cut)
                    out['via3'] += 1
                else:
                    skip('via3')
            if not g.at('m7', x, top_vss_y).is_empty():
                if g.stack('VSS', x, top_vss_y, 4, 7):
                    out['m7_stacks'] += 1
                else:
                    skip('M7 stack')
            if side == 'left' and left_vss[0] - 1200. <= x <= left_vss[1] + 1200.:
                # M4-M9 stack whose M9 pad runs into the strap (checked as one piece).
                for y in _ys(array_y + 300., yt - 300.):
                    if any(g.bridge('VSS', x, y + dy, 4, sum(left_vss) / 2, 9, 9)
                           for dy in (0., 200., -200., 400., -400.)):
                        out['m9_joins'] += 1
                    else:
                        skip('M9 join')
    g.report['stacks'] = counted
    return out


def array_vdd_straps(g: Grid, bm: dict, core_y0: float, left_vdd: tuple, right_vdd: tuple) -> dict:
    """M8 VDD strap over each half-array's bottom well-strap row, stacked onto the cells' VDD lines.

    A half-array's bitcell VDD is the 65 nm M1 rail of each well-strap row
    (compact_core.draw_strap), joined to the half's M4 trunk at the trunk
    end only; the columns' two VDD M2 lines run between the bottom and top
    strap rows. The whole half-array's static current therefore flows along
    the two rails: at 512x256 SS 0.9 V 125 C the far-end cells' supply sat
    at 0.79 V (0.84 V at 256x256, 0.89 V at 128x128). The strap merges into
    the half's vertical M8 VDD strap and reaches the M1 rail every fourth
    column through an M2-M8 stack on that column's VDD M2 line, so a rail
    segment carries four columns. From M4 up the stack sits 20 nm towards
    the column centre, clear of the bitline drop via4 at the column edge.
    The top strap row keeps its trunk link only: its M3 row-edge rail and
    the right half's M7 top pin leave no stack site there. A half narrower
    than one stack pitch (4-column arrays) gets no strap.
    """
    W = bm['core_pitch_nm']['column']
    # Between the load row's top-edge VSS M3 rail (core_y0 +- 35) and the
    # strap row's own (core_y0 + 260): a horizontal M3 pad keeps 77.5 nm to both.
    y = core_y0 + 147.5
    half = STRAP[8] / 2
    out = dict(straps=0, stacks=0, skipped={})

    def skip(what):
        out['skipped'][what] = out['skipped'].get(what, 0) + 1

    for side, x0, nc in _spans(bm):
        x_end = (left_vdd if side == 'left' else right_vdd)[1]
        # compact_core X_VDD: the column centre +- 92.5 nm in both mirrorings.
        centres = [x0 + c * W + W / 2 for c in range(MESH_PITCH - 1, nc, MESH_PITCH)]
        if not centres:
            # A half narrower than one stack pitch (4-column arrays) carries
            # negligible cell current; it keeps the trunk-end rail feed.
            skip(f'{side} narrow half')
            continue
        if not g.strap('VDD', centres[0] + 92.5 - PAD[8][0] / 2, y - half, x_end, y + half):
            skip(f'{side} strap')
            continue
        out['straps'] += 1
        for x in centres:
            if (g.stack('VDD', x + 92.5, y, 2, 8, shift=(4, -20.), pads={3: (140, 70)})
                    or g.stack('VDD', x - 92.5, y, 2, 8, shift=(4, 20.), pads={3: (140, 70)})):
                out['stacks'] += 1
            else:
                skip(f'{side} stack')
    return out


# V2.3.2 (decision 18): precharge VDD feed. via1/via2 are 88 ohm per cut in the
# kit deck (via3 and up 0 ohm); cut pitch = 70 nm cut + 80 nm via spacing.
PRECHARGE_FEED = dict(cut_pitch=150., min_via1_per_slot=4, min_via23_per_slot=2,
                      drop_offsets=(0., 25., -25., 50., -50., 100., -100., 150., -150., 200., -200.))


def _stitch23(g: Grid, net: str, x0: float, x1: float, y: float, pitch: float) -> int:
    """via2 + via3 cuts at y along x0..x1 from an M2 strip to an M4 bar, each through a
    70 x 140 nm M3 pad, where M2 and M4 enclose the cuts and M3 and both cut layers clear."""
    y = round(y / 2.5) * 2.5
    pads = pya.Region()
    added, x = 0, x0
    while x <= x1:
        cut = g.box(x - 35., y - 35., x + 35., y + 35.)
        pad = g.box(x - 35., y - 70., x + 35., y + 70.)
        if ((cut.sized(u(35.), 0, 2) - g.at('m2', x, y)).is_empty() and (pad - g.at('m4', x, y)).is_empty()
                and g.clear('m3', pad, net) and g.clear('v2', cut, net) and g.clear('v3', cut, net)):
            # The via pitch leaves 80 nm between adjacent pads. They clear
            # each other without a same-net exemption, so merge them once.
            g.draw('m3', pad)
            pads += pad
            g.draw('v2', cut)
            g.draw('v3', cut)
            added += 1
            x += pitch
        else:
            x += 5.
    if added:
        g.own[net, 'm3'] = (g.own.get((net, 'm3'), pya.Region()) + pads).merged()
    return added


def _bus_drop(g: Grid, x: float, rail_y: float, bus_y: float, dry: bool = False) -> int:
    """M4 bar -> M8 bus at x: an M6 jog (M4-M6 stack at the rail, M6-M8 at the bus), or,
    where the M6 PRE strap crosses the band (256+ columns), an M5 line (M4-M5 / M5-M8).
    The bus-end pads and cuts are checked before anything is drawn. Returns the
    drop's metal (6 or 5), 0 if neither fits. `dry` checks the line and the bus end
    only and draws nothing (the rail stack does not depend on the bus height)."""
    def clear_at(layer: str, size: float) -> bool:
        return g.clear(layer, g.box(x - size / 2, bus_y - size / 2, x + size / 2, bus_y + size / 2), 'VDD')
    if not (clear_at('m7', PAD[7][0]) and clear_at('v6', CUT[6]) and clear_at('v7', CUT[7])):
        return 0
    for metal in (6, 5):
        half = PAD[metal][0] / 2
        line = g.box(x - half, rail_y - half, x + half, bus_y + half)
        if metal == 5 and not (clear_at('m6', PAD[6][0]) and clear_at('v5', CUT[5])):
            continue
        if not g.clear(f'm{metal}', line, 'VDD'):
            continue
        if dry:
            return metal
        if g.stack('VDD', x, rail_y, 4, metal):
            g.draw(f'm{metal}', line, 'VDD')
            if not g.stack('VDD', x, bus_y, metal, 8):
                raise ValueError(f'Precharge VDD bus stack failed after its checks at {(x, bus_y)} nm')
            return metal
    return 0


def precharge_vdd_feed(g: Grid, bm: dict, strap_y: float, vdd_straps: dict | None = None) -> dict:
    """Feed the shared sense/precharge VDD rail from the M8 array VDD strap (V2.3.2, decision 18).

    Post-layout, the bitline restore after PRE turns on followed the local VDD,
    not the precharge devices: on the unsplit 6T 512x32 macro (FF -40 C) the
    sense-group VDD sagged to 0.82 V and recovered with a ~540 ps time constant.
    Pins to the precharge sources measured 36.8 ohm (unsplit 6T 32x32 34.4,
    split 18.9): each slot pair's 70 nm M1 rail reaches its M4 bar through one
    via1 + via2 (2 x 88 ohm), and the bar runs to the right root trunk alone.
    Here an M2 strip over the rail takes via1 cuts along it and via2/via3 cuts
    up to the bar wherever M3 is free, and at every array VDD stack site
    (`array_vdd_straps`, every fourth column) an M6 drop joins the bar to the
    strap's M6 pad through an M4-M6 stack in the bitline-drop M5 gaps.
    A span without that strap (10T banks) gets its own M8 bus between the
    precharge band and the core, joined to the half's vertical M8 VDD strap
    (`vdd_straps`), with one M6 drop per four columns (M5 where the M6 PRE
    strap crosses the band).
    Too few cuts, or drops at fewer than three quarters of a span's sites, is an error,
    not a skip.
    """
    W = bm['core_pitch_nm']['column']
    rail_y = bm['periphery_bands_nm']['precharge'][0]
    if rail_y not in bm['supply_bars_nm']['VDD']:
        raise ValueError(f'No VDD bar on the precharge rail at {rail_y} nm')
    pitch = PRECHARGE_FEED['cut_pitch']
    out = dict(rail_y_nm=rail_y, m2_strip_um=0., via1=0, via23=0, drops=0, drop_sites=0, skipped={})

    def check_span(side: str, sites_before: int, drops_before: int) -> None:
        """Each span drops at three quarters of its sites (a global count once hid a half without any)."""
        sites, drops = out['drop_sites'] - sites_before, out['drops'] - drops_before
        if sites and drops * 4 < sites * 3:
            raise ValueError(f'{side} precharge VDD drops: {drops} of {sites} sites')
    for side, x0, nc in _spans(bm):
        # The right (or only) periphery starts with the tracking pair at the array origin: two
        # pitches before the data on 6T, 2650 nm on 10T (its tracking slots keep the 6T pitch).
        xa = bm['array_origin_nm'][0] if side == 'right' else x0
        xb = x0 + nc * W
        slots = round((xb - xa) / (2 * W))
        anchors = [(x - 35., rail_y - 70., x + 35., rail_y + 70.)
                   for x in (xa + 2 * W * k for k in range(slots + 1))]
        out['m2_strip_um'] += g.fill('VDD', 'm2', xa, xb, rail_y - 35., rail_y + 35., 70., anchors) / 1000.
        v1 = g.stitch('VDD', xa + 35., xb - 35., rail_y, pitch)
        v23 = _stitch23(g, 'VDD', xa + 35., xb - 35., rail_y, pitch)
        if v1 < PRECHARGE_FEED['min_via1_per_slot'] * slots or v23 < PRECHARGE_FEED['min_via23_per_slot'] * slots:
            raise ValueError(f'{side} precharge VDD rail takes only {v1} via1 / {v23} via2 cuts over {slots} slots')
        out['via1'] += v1
        out['via23'] += v23
        before, drops_before = out['drop_sites'], out['drops']
        for c in range(MESH_PITCH - 1, nc, MESH_PITCH):
            centre = x0 + c * W + W / 2
            # The strap stack's M6 pad sits 20 nm toward the column centre (array_vdd_straps).
            mine = g.own.get(('VDD', 'm6'), pya.Region())
            pads = [x for x in (centre + 92.5 - 20., centre - 92.5 + 20.)
                    if not (mine & g.box(x - 2.5, strap_y - 2.5, x + 2.5, strap_y + 2.5)).is_empty()]
            if not pads:
                continue
            out['drop_sites'] += 1
            xp, half = pads[0], PAD[6][0] / 2
            for dx in PRECHARGE_FEED['drop_offsets']:
                xd = xp + dx
                drop = (g.box(min(xp, xd) - half, strap_y - half, max(xp, xd) + half, strap_y + half)
                        + g.box(xd - half, rail_y - half, xd + half, strap_y + half)).merged()
                if not g.clear('m6', drop, 'VDD'):
                    continue
                if g.stack('VDD', xd, rail_y, 4, 6):
                    g.draw('m6', drop, 'VDD')
                    out['drops'] += 1
                    break
            else:
                # 256+ columns: the M6 PRE strap (control_bar_straps) crosses the band.
                # The strap stack sits in a bitline-drop M5 gap; drop on M5 there instead.
                half5 = PAD[5][0] / 2
                drop = g.box(xp - half5, rail_y - half5, xp + half5, strap_y + half5)
                if g.clear('m5', drop, 'VDD') and g.stack('VDD', xp, rail_y, 4, 5):
                    g.draw('m5', drop, 'VDD')
                    out['drops'] += 1
                    out['m5_drops'] = out.get('m5_drops', 0) + 1
                else:
                    out['skipped'][f'{side} drop'] = out['skipped'].get(f'{side} drop', 0) + 1
        if any(o.get('side') == side for o in out.get('buses', [])) or out['drop_sites'] > before:
            check_span(side, before, drops_before)
            continue
        # No array VDD strap over this span: an M8 bus of its own.
        if not vdd_straps or side not in vdd_straps:
            raise ValueError(f'{side} span has no array VDD strap and no vertical strap for a precharge bus')
        # The bus spans the half's data and its vertical strap (beside the centre decoder for a
        # split bank's left half, past the right core for the right half).
        sx0, sx1 = vdd_straps[side]
        bx0, bx1 = min(xa, sx0), max(xb, sx1)
        top = bm['periphery_bands_nm']['precharge'][1]
        ceiling = bm['core_geometry']['origin_y_nm'] - 400. - STRAP[8] / 2
        half8, w7 = STRAP[8] / 2, PAD[7][0] / 2
        windows = []
        for c in range(MESH_PITCH - 1, nc, MESH_PITCH):
            lo, hi = x0 + (c - MESH_PITCH + 1) * W, x0 + (c + 1) * W
            mid = round((lo + hi) / 2 / 5) * 5.
            windows.append([x for x in sorted((mid + 25. * k for k in range(-int((hi - lo) / 50), int((hi - lo) / 50) + 1)),
                                              key=lambda x: abs(x - mid)) if lo + 200. <= x <= hi - 200.])

        def fits(y: float) -> bool:
            """Three quarters of the windows can drop to a bus at y (stops once that is out of reach)."""
            misses = 0
            for sites in windows:
                if not any(_bus_drop(g, x, rail_y, y, dry=True) for x in sites):
                    misses += 1
                    if misses * 4 > len(windows):
                        return False
            return True
        # The bus-end stacks' M7 pads need the same track clear along the span, and the drops
        # must land: a track just above the band can sit on the M6 PRE strap's detours, where
        # neither drop fits (10T 128x256 left half: 0 of 32 at 12910 nm).
        bus_y = next((y for y in (round((top + 500. + 50. * k) / 5) * 5. for k in range(200))
                      if y <= ceiling and g.clear('m8', g.box(bx0, y - half8, bx1, y + half8), 'VDD')
                      and g.clear('m7', g.box(xa, y - w7, xb, y + w7), 'VDD') and fits(y)), None)
        if bus_y is None:
            raise ValueError(f'No clear M8 track with drops for the {side} precharge VDD bus')
        g.draw('m8', g.box(bx0, bus_y - half8, bx1, bus_y + half8), 'VDD')
        out.setdefault('buses', []).append(dict(side=side, bus_y_nm=bus_y, bus_nm=[bx0, bx1]))
        for sites in windows:
            out['drop_sites'] += 1
            metal = next((m for m in (_bus_drop(g, x, rail_y, bus_y) for x in sites) if m), 0)
            if metal:
                out['drops'] += 1
                if metal == 5:
                    out['m5_drops'] = out.get('m5_drops', 0) + 1
            else:
                out['skipped'][f'{side} bus drop'] = out['skipped'].get(f'{side} bus drop', 0) + 1
        check_span(side, before, drops_before)
    if not out['drops']:
        raise ValueError('No precharge VDD drop')
    out['m2_strip_um'] = round(out['m2_strip_um'], 1)
    return out


# V2.3.1: stacked VSS shunt over the decoder band VSS rails across a wide decoder pad.
# min_cols: the 512-column class (257-512 columns share its controller, channel and wordline drivers).
DECODER_SHUNT = dict(min_cols=257, width=800., height=270., cut_pitch=150., wide_space=270.,
                     chunk=200., min_fraction=.75)


def _shunt_run(g: Grid, layer: str, x0: float, x_pad: float, x1: float, y0: float, y1: float,
               space: float, contiguous: bool = False) -> list[tuple[float, float]]:
    """VSS metal over y0..y1 from x0: the whole run if it clears, else chunks.

    Chunks left of `x_pad` that do not clear are skipped (with `contiguous` the
    run ends there instead); at or past `x_pad` the run ends at the first
    blocked chunk. Returns the drawn x intervals.
    """
    if x_pad - x0 > DECODER_SHUNT['chunk'] and g.clear(layer, g.box(x0, y0, x_pad, y1), 'VSS', space=space):
        g.draw(layer, g.box(x0, y0, x_pad, y1), 'VSS')
        runs, x = [[x0, x_pad]], x_pad
    else:
        runs, x = [], x0
    step = DECODER_SHUNT['chunk']
    while x < x1:
        xe = min(x + step, x1)
        chunk = g.box(x, y0, xe, y1)
        if xe - x >= MIN_FILL and g.clear(layer, chunk, 'VSS', space=space):
            g.draw(layer, chunk, 'VSS')
            if runs and abs(runs[-1][1] - x) < 1.:
                runs[-1][1] = xe
            else:
                runs.append([x, xe])
        elif x >= x_pad or contiguous:
            break
        x = xe
    return [tuple(r) for r in runs]


def _shunt_cuts(g: Grid, k: int, x0: float, x1: float, y: float, pitch: float, lower: pya.Region,
                upper: pya.Region) -> int:
    """v{k} cuts at y every `pitch` along x0..x1 that lie inside both given VSS regions.

    The 270 nm lines enclose a 70 nm cut by 25 nm across, so via1-via3 cuts
    keep 35 nm of both metals along the line (end-of-line enclosure); a
    140 nm via4 may fill a 140 nm M4 trunk (as `Grid.stack` lands them).
    """
    c = CUT[k]
    ext = 35. if k <= 3 else 0.
    y = round(y / 2.5) * 2.5
    window = g.box(x0 - c - 100., y - c, x1 + c + 100., y + c)
    lower, upper = lower & window, upper & window
    added, x = 0, round(x0 / 2.5) * 2.5
    while x <= x1:
        cut = g.box(x - c / 2, y - c / 2, x + c / 2, y + c / 2)
        reach = g.box(x - c / 2 - ext, y - c / 2, x + c / 2 + ext, y + c / 2)
        if (reach - lower).is_empty() and (reach - upper).is_empty() and g.clear(f'v{k}', cut, 'VSS'):
            g.draw(f'v{k}', cut)
            added += 1
        x += pitch
    return added


def decoder_vss_shunt(g: Grid, bm: dict, xs: float, rail_ys: list[float], trunks: dict) -> list[dict]:
    """M2-M5 VSS shunt over every decoder band VSS rail across the decoder's left pad.

    The band VSS rails are M1 from the wordline drivers at the decoder's
    right end to the VSS spine at its left edge. A 512-column controller
    channel pads the decoder by about 60 um, and a falling 512-column
    wordline lifts its band rail through that run: 6T 32x512 FF -40 C held
    the unselected decoder outputs next to the selected row at 0.118 V
    after WL_EN (first-read limit 0.1 VDD). The extracted transfer
    resistance from the driver to its band's gates was 55 ohm on the edge
    rails (270 nm M1 plus an M2 bus) and 111 ohm on the merged 270 nm M1
    rails between bands, nearly all of it across the pad and the spine's
    single-via2 ties. M2 (on merged rails), M3, M4 and M5 are free over the
    pad: each rail gets an M2 bus (the edge rails have theirs), M3 on it and
    800 nm M4 and M5 straps, stitched by rows of via1/via2 (88 ohm per cut
    in the kit deck) and via3/via4. Each M5 strap continues over the left
    core VDD trunk onto the left core M4 VSS trunk. A rail whose M5 strap
    does not reach the trunk, or covers less than `min_fraction` of the
    pad, is an error. (Inside the gate region the kit's extraction joins
    the rail through the NMOS bulk pins, so its rail resistance there is
    understated; the pad has no devices.)
    """
    p = DECODER_SHUNT
    dx, dy0, dx1, dy1 = bm['decoder_bbox_nm']
    x_pad = dx + 300. + bm.get('decoder_pad_nm', 0.)      # compact_decoder: first level region
    x0, x_end = xs + 300., dx1 - 100.
    w, h, pitch = p['width'], p['height'], p['cut_pitch']
    rail_ys = sorted(rail_ys)
    # (kind, rail centre, M2 bus centre): the edge rails' buses lie outside the decoder.
    groups = [('bottom', rail_ys[0], rail_ys[0] - 265.), ('top', rail_ys[-1], rail_ys[-1] + 255.)]
    inner = rail_ys[1:-1]
    for lo, hi in zip(inner[::2], inner[1::2]):
        if abs(hi - lo - 200.) >= 1.:
            raise ValueError(f'Decoder VSS rails at {lo} and {hi} are not a merged band-boundary pair')
        groups.append(('merged', (lo + hi) / 2, (lo + hi) / 2))
    if len(inner) % 2:
        raise ValueError('Unpaired inner decoder VSS rail')
    out = []
    for kind, rail, c in sorted(groups, key=lambda t: t[1]):
        rec = dict(kind=kind, rail_y_nm=rail, bus_y_nm=c)
        m1 = g.local('m1', x0 - 500., rail - 500., x_end + 500., rail + 500.).interacting(
            g.box(x0, rail - 2.5, x_end, rail + 2.5))
        if kind == 'merged':
            rec['m2'] = _shunt_run(g, 'm2', x0, x_pad, x_end, c - h / 2, c + h / 2, 90.)
            m2 = g.own[('VSS', 'm2')]
            rec['v1'] = sum(_shunt_cuts(g, 1, x0, x_end, c + dy, pitch, m1, m2) for dy in (-75., 75.))
        else:
            # The edge rail's existing via1 row (400 nm pitch) gets a cut half way between each pair.
            sign = 1. if kind == 'top' else -1.
            row = rail + sign * (177.5 if kind == 'top' else 182.5)
            rec['v1'] = _shunt_cuts(g, 1, xs + 600., x_end - 100., row, 400., m1, g.own[('VSS', 'm2')])
        m2 = g.own[('VSS', 'm2')]
        rec['m3'] = _shunt_run(g, 'm3', x0, x_pad, x_end, c - h / 2, c + h / 2, 90.)
        rec['v2'] = sum(_shunt_cuts(g, 2, x0, x_end, c + dy, pitch, m2, g.own[('VSS', 'm3')])
                        for dy in (-75., 75.))
        # M4 and M5 centre on the rail, inside the decoder (the M3 on an edge
        # rail's bus overlaps their outer half).
        x4, r = trunks['VDD'] + 70. + p['wide_space'], rail
        rec['m4'] = _shunt_run(g, 'm4', x4, x_pad, x_end, r - w / 2, r + w / 2, p['wide_space'])
        rec['v3'] = sum(_shunt_cuts(g, 3, x4, x_end, c + dy, pitch, g.own[('VSS', 'm3')], g.own[('VSS', 'm4')])
                        for dy in (-75., 75.))
        # M5: a stub from the core VSS trunk over the VDD trunk (rule spacing:
        # its parallel run with the wordline drops beside it is one pad), then
        # the strap in the wide-metal class. Narrower stubs move off the
        # trunks' join stacks (inward first on an edge rail), keeping 140 nm
        # of overlap with the strap.
        # Where wordline drops and join stacks beside the trunks leave no
        # height at the rail (10T), the stub crosses at a clear height up to
        # 1.6 um away and an M5 connector right of them joins it to the strap.
        xt = trunks['VSS']
        inward = {'bottom': 1., 'top': -1.}.get(kind, 1.)
        near_rail = [(w, 0.), (400., 200. * inward), (400., -200. * inward), (400., 0.), (145., 0.),
                     (145., 200. * inward), (145., -200. * inward), (145., 330. * inward), (145., -330. * inward)]
        away = [(sw, sign * 100. * k) for k in range(4, 17) for sign in (inward, -inward) for sw in (400., 145.)]
        stub = None
        for sw, dy in near_rail + away:
            lo, hi = r + dy - sw / 2, r + dy + sw / 2
            if min(hi, r + w / 2) - max(lo, r - w / 2) >= 140.:
                shapes = [g.box(xt - 72.5, lo, x4 + 400., hi)]
            else:
                shapes = [g.box(xt - 72.5, lo, x4 + 800., hi),
                          g.box(x4 + 400., min(lo, r - w / 2), x4 + 800., max(hi, r + w / 2))]
            if not all(g.clear('m5', q, 'VSS', space=SPACE[5]) for q in shapes):
                continue
            # The stub must also take a via4 onto the trunk (join-stack cuts sit on it).
            ys = r + dy
            trunk = g.local('m4', xt - 200., ys - w, xt + 200., ys + w).interacting(
                g.box(xt - 2.5, ys - 2.5, xt + 2.5, ys + 2.5))
            cuts = [g.box(xt - 70., ys + d - 70., xt + 70., ys + d + 70.) for d in (-300., 0., 300.)
                    if abs(d) + 70. <= sw / 2]
            if not any((q - trunk).is_empty() and g.clear('v4', q, 'VSS') for q in cuts):
                continue
            for q in shapes:
                g.draw('m5', q, 'VSS')
            stub = (sw, dy)
            break
        rec['m5_stub_nm'] = stub
        rec['m5'] = _shunt_run(g, 'm5', x4 + 400., x_pad, x_end, r - w / 2, r + w / 2, p['wide_space'],
                               contiguous=True) if stub else []
        m5 = g.own.get(('VSS', 'm5'), pya.Region())
        rec['trunk_v4'] = 0
        if stub:
            ys = r + stub[1]
            trunk = g.local('m4', xt - 200., ys - w, xt + 200., ys + w).interacting(
                g.box(xt - 2.5, ys - 2.5, xt + 2.5, ys + 2.5))
            rec['trunk_v4'] = sum(_shunt_cuts(g, 4, xt, xt, ys + d, 300., trunk, m5) for d in (-300., 0., 300.))
        rec['v4'] = sum(_shunt_cuts(g, 4, x4, x_end, r + dy, 300., g.own[('VSS', 'm4')], m5) for dy in (-150., 150.))
        span = max(1., x_pad - x0)
        reach = (rec['m5'][0][1] - x0) / span if rec['m5'] and rec['m5'][0][0] <= x4 + 400. + 1. else 0.
        rec['m5_pad_fraction'] = round(min(1., reach), 3)
        for layer in ('m2', 'm3', 'm4', 'm5'):
            if layer in rec:
                rec[layer] = [[round(a, 1), round(b, 1)] for a, b in rec[layer]]
        out.append(rec)
        if not stub or not rec['trunk_v4'] or reach < p['min_fraction']:
            raise ValueError(f'Decoder VSS shunt over the {kind} rail at {rail} nm: M5 stub {stub}, '
                             f'{rec["trunk_v4"]} trunk via4, {reach:.0%} of the pad')
    return out
