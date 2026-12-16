"""Physical array interconnect, independent of transistor sizing policy.

WL drivers sit at the left edge (column zero); bitline periphery sits at the
row-zero edge. Cell taps sit at half-pitch centers. The default geometry is
illustrative (1 ohm / 0.1 fF per pitch), not extracted metal data.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
from math import isfinite
from pathlib import Path
from typing import Mapping

from PySpice.Unit import u_Ohm

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CRITICAL_ROUTES = (
    'replica_wordline', 'replica_wordline_return', 'replica_bitline', 'decoder_address',
    'data_register_clock', 'precharge_control', 'isolation_control',
    'sense_enable_control', 'write_enable_control', 'wordline_enable_control',
    'peripheral_bitline', 'peripheral_bitline_bar', 'write_data', 'mux_select',
)


def _mapping(value):
    if isinstance(value, Mapping):
        return dict(value)
    if hasattr(value, '__dict__'):
        return vars(value).copy()
    raise ValueError('Interconnect settings must be a mapping')


def _positive(name, value):
    if isinstance(value, bool):
        raise ValueError(f'{name} must be finite and positive')
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{name} must be finite and positive') from exc
    if not isfinite(result) or result <= 0:
        raise ValueError(f'{name} must be finite and positive')
    return result


def _count(name, value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f'{name} must be a positive integer')
    return value


def _network_binding(value):
    path = Path(value['network_file'])
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    expected = value.get('network_sha256')
    if expected is not None and expected != digest:
        raise ValueError('Independent RC network changed; discard the stale baseline')
    return dict(network_file=value['network_file'], network_sha256=digest)


@dataclass(frozen=True)
class WireRC:
    layer: str
    pitch_m: float
    width_m: float
    sheet_resistance_ohm: float
    capacitance_f_per_m: float
    sections_per_half_pitch: int = 1

    def __post_init__(self):
        if not isinstance(self.layer, str) or not self.layer.strip():
            raise ValueError('Wire layer must be a nonempty technology identifier')
        for name in ('pitch_m', 'width_m', 'sheet_resistance_ohm', 'capacitance_f_per_m'):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        _count('sections_per_half_pitch', self.sections_per_half_pitch)

    @property
    def resistance_per_pitch(self):
        return self.sheet_resistance_ohm * self.pitch_m / self.width_m

    @property
    def capacitance_per_pitch(self):
        return self.capacitance_f_per_m * self.pitch_m


ROUTE_MODEL_NAMES = ('wl', 'bl') + CRITICAL_ROUTES


@dataclass(frozen=True)
class RouteModel:
    """Calibrated route RC (V2.3.2 named profile), fitted from extracted macros.

    `axis` is the pitch one load step spans: 'column' for lines along a row
    (wordlines, column-control bars), 'row' for lines along a column
    (bitlines, wl_en). R per pitch is `r_per_um` times that cell pitch; C is
    `c_per_load_f` per load plus `c_fixed_f` at the driver end. Access R
    (driver to the first load) per half is either (a, b) = a + b * columns
    or a table of (columns, ohm) points, linear between and beyond them:
    `access_right` for the right half (or a one-sided line), `access_left`
    for the left. A bar strapped from `wide_cols` columns on (PRE at 256)
    uses `r_per_um_wide` there.
    """
    axis: str
    r_per_um: float
    c_per_load_f: float
    c_fixed_f: float = 0.
    access_right: tuple = (0., 0.)
    access_left: tuple = (0., 0.)
    sections_per_half_pitch: int = 1
    source: str | None = None
    # A route whose loads keep another cell's pitch (the 10T macro's 6T tracking column).
    pitch_um: float | None = None
    r_per_um_wide: float | None = None
    wide_cols: int | None = None
    # Measured wire C per shape [(rows, cols, C_total_F)]: the bound shape takes its nearest
    # measured shape's C per ladder pitch (wl_en's C follows the decoder width, not the rows).
    c_shapes: tuple | None = None
    # Switching factor on C fitted from post-layout far-end edges (coupling to lines that switch
    # with or against this one, e.g. the complementary select lines).
    c_scale: float = 1.0

    def __post_init__(self):
        if self.axis not in ('column', 'row'):
            raise ValueError('Route model axis must be column or row')
        for name in ('r_per_um', 'c_per_load_f'):
            object.__setattr__(self, name, _positive(name, getattr(self, name)))
        if self.c_fixed_f < 0:
            raise ValueError('c_fixed_f must be non-negative')
        for name in ('access_right', 'access_left'):
            raw = getattr(self, name)
            if raw and all(isinstance(v, (list, tuple)) for v in raw):
                value = tuple(sorted((float(c), float(r)) for c, r in raw))
                if not value or not all(isfinite(c) and isfinite(r) for c, r in value):
                    raise ValueError(f'{name} table must hold (columns, ohm) points')
            else:
                value = tuple(float(v) for v in raw)
                if len(value) != 2 or not all(isfinite(v) for v in value):
                    raise ValueError(f'{name} must be (ohm, ohm per column) or a (columns, ohm) table')
            object.__setattr__(self, name, value)
        if (self.r_per_um_wide is None) != (self.wide_cols is None):
            raise ValueError('r_per_um_wide and wide_cols go together')
        if self.r_per_um_wide is not None:
            object.__setattr__(self, 'r_per_um_wide', _positive('r_per_um_wide', self.r_per_um_wide))
            _count('wide_cols', self.wide_cols)
        if self.c_shapes is not None:
            shapes = tuple((int(r), int(c), _positive('c_shapes C', f)) for r, c, f in self.c_shapes)
            if not shapes:
                raise ValueError('c_shapes needs at least one (rows, cols, C) entry')
            object.__setattr__(self, 'c_shapes', shapes)
        object.__setattr__(self, 'c_scale', _positive('c_scale', self.c_scale))
        _count('sections_per_half_pitch', self.sections_per_half_pitch)
        if self.pitch_um is not None:
            object.__setattr__(self, 'pitch_um', _positive('pitch_um', self.pitch_um))


@dataclass(frozen=True)
class CalibratedWire:
    """A RouteModel bound to one cell's pitch; ladders read it like WireRC."""
    layer: str
    resistance_per_pitch: float
    capacitance_per_pitch: float
    sections_per_half_pitch: int
    model: RouteModel
    fixed_c: float = 0.

    def access(self, side: str, columns: int) -> float:
        value = self.model.access_left if side == 'left' else self.model.access_right
        if value and isinstance(value[0], tuple):
            points = value
            if len(points) == 1:
                return max(0., points[0][1])
            (c0, r0), (c1, r1) = next(((p, q) for p, q in zip(points, points[1:]) if columns <= q[0]),
                                      (points[-2], points[-1]))
            return max(0., r0 + (r1 - r0) * (columns - c0) / (c1 - c0))
        a, b = value
        return max(0., a + b * columns)

    def at_columns(self, columns: int) -> 'CalibratedWire':
        """The strapped resistance for bars at least `wide_cols` columns wide."""
        m = self.model
        if m.wide_cols is None or columns < m.wide_cols:
            return self
        from dataclasses import replace
        return replace(self, resistance_per_pitch=self.resistance_per_pitch * m.r_per_um_wide / m.r_per_um)

    @property
    def c_fixed(self) -> float:
        return self.fixed_c


@dataclass(frozen=True)
class InterconnectConfig:
    mode: str = 'per_net'
    # Local series pin stubs are optional, independent of the physical wires.
    cell_pin_rc: bool | None = None
    wl: WireRC | None = None
    bl: WireRC | None = None
    calibrated_profile: str | None = None
    calibrated_profile_sha256: str | None = None
    reference_profile: str | None = None
    reference_profile_sha256: str | None = None
    routes: dict | None = None
    net_models: dict | None = None
    power_models: dict | None = None
    # V2.3.2 named calibrated profile: route models and the cell pitches they scale with.
    profile: str | None = None
    route_models: dict | None = None
    pitch_um: dict | None = None
    cell_type: str | None = None
    rows: int | None = None
    cols: int | None = None
    # V2.3.2 round 8: device terms of the named profile (sram_compiler.calibration).
    devices: dict | None = None

    def __post_init__(self):
        if self.mode not in ('per_net', 'distributed'):
            raise ValueError('Interconnect mode must be per_net (distributed is a legacy spelling)')
        object.__setattr__(self, 'mode', 'per_net')
        if self.cell_pin_rc is None:
            object.__setattr__(self, 'cell_pin_rc', False)
        if not isinstance(self.cell_pin_rc, bool):
            raise ValueError('cell_pin_rc must be boolean')
        for field in ('calibrated_profile', 'reference_profile'):
            value = getattr(self, field)
            hash_field = field + '_sha256'
            expected = getattr(self, hash_field)
            if value is not None:
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f'{field} must be a nonempty profile path')
                path = Path(value)
                if not path.is_absolute():
                    path = PROJECT_ROOT / path
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if expected is not None and expected != digest:
                    raise ValueError('Calibrated physical RC profile changed; discard the stale baseline')
                object.__setattr__(self, hash_field, digest)
            elif expected is not None:
                raise ValueError(f'{hash_field} requires {field}')
        for name, layer in (('wl', 'M2-reference'), ('bl', 'M3-reference')):
            if getattr(self, name) is None:
                object.__setattr__(self, name, WireRC(
                    layer=layer, pitch_m=6e-7, width_m=1e-7,
                    sheet_resistance_ohm=1 / 6,
                    capacitance_f_per_m=1.6666666666666666e-10))
            if not isinstance(getattr(self, name), WireRC):
                raise ValueError('Distributed interconnect requires wl and bl wire geometry')
        supplied = {} if self.routes is None else _mapping(self.routes)
        if supplied.keys() - set(CRITICAL_ROUTES):
            raise ValueError('Unknown critical interconnect route')
        resolved = {}
        for name in CRITICAL_ROUTES:
            value = supplied.get(name)
            if value is None:
                value = WireRC(layer=name+'-reference', pitch_m=6e-7, width_m=1e-7,
                               sheet_resistance_ohm=1/6, capacitance_f_per_m=1.6666666666666666e-10)
            elif not isinstance(value, WireRC):
                value = WireRC(**_mapping(value))
            resolved[name] = value
        object.__setattr__(self, 'routes', resolved)
        settings = {} if self.net_models is None else _mapping(self.net_models)
        if any(name.upper() in ('VDD','VSS') for name in settings):
            raise ValueError('Supply RC settings belong in power_models, separately from signals')
        for name, value in settings.items():
            value = _mapping(value)
            if value.keys() - {'resistance_scale', 'capacitance_scale', 'network_file', 'network_sha256'}:
                raise ValueError(f'Unknown RC settings for net {name}')
            settings[name] = {key:_positive(name+'.'+key, value.get(key,1.))
                              for key in ('resistance_scale','capacitance_scale')}
            if value.get('network_file') is not None:
                settings[name].update(_network_binding(value))
            elif 'network_sha256' in value:
                raise ValueError('network_sha256 requires network_file')
        object.__setattr__(self, 'net_models', settings)
        power = {} if self.power_models is None else _mapping(self.power_models)
        if power.keys() - {'VDD','VSS'}:
            raise ValueError('Power RC models must name VDD or VSS')
        resolved_power = {}
        for name in ('VDD','VSS'):
            value = _mapping(power.get(name, {}))
            if value.keys() - {'resistance_scale', 'capacitance_scale', 'network_file', 'network_sha256'}:
                raise ValueError(f'Unknown power RC settings for {name}')
            resolved_power[name] = {key:_positive(name+'.'+key, value.get(key,1.))
                                   for key in ('resistance_scale','capacitance_scale')}
            if value.get('network_file') is not None:
                resolved_power[name].update(_network_binding(value))
            elif 'network_sha256' in value:
                raise ValueError('network_sha256 requires network_file')
        object.__setattr__(self, 'power_models', resolved_power)
        models = {} if self.route_models is None else _mapping(self.route_models)

        def route_set(values):
            values = _mapping(values)
            if values.keys() - set(ROUTE_MODEL_NAMES):
                raise ValueError(f'Unknown calibrated route models: {sorted(values.keys() - set(ROUTE_MODEL_NAMES))}')
            return {k: v if isinstance(v, RouteModel) else RouteModel(**_mapping(v)) for k, v in values.items()}
        # Either one route set for every cell, or one per cell type (SRAM_6T_CELL, ...).
        if models and all(str(k).startswith('SRAM_') for k in models):
            models = {cell: route_set(v) for cell, v in models.items()}
        else:
            models = route_set(models)
        object.__setattr__(self, 'route_models', models or None)
        if models and (not isinstance(self.profile, str) or not self.profile.strip()):
            raise ValueError('Calibrated route models need a profile name')
        if models:
            pitches = _mapping(self.pitch_um or {})
            if not pitches:
                raise ValueError('Calibrated route models need pitch_um per cell type')
            object.__setattr__(self, 'pitch_um', {cell: {axis: _positive(f'{cell}.{axis}', _mapping(v)[axis])
                                                         for axis in ('column', 'row')}
                                                  for cell, v in pitches.items()})
            if self.cell_type is not None and self.cell_type not in self.pitch_um:
                raise ValueError(f'Profile {self.profile} has no pitch for {self.cell_type}')
        if self.devices is not None:
            from sram_compiler.calibration import validate
            if not isinstance(self.profile, str) or not self.profile.strip():
                raise ValueError('Calibrated device terms need a profile name')
            object.__setattr__(self, 'devices', validate(_mapping(self.devices)))

    def for_cell(self, cell_type, rows=None, cols=None):
        """Bind a calibrated profile to the cell whose pitch its routes scale with (and the shape
        whose measured wire C it takes)."""
        if not self.route_models or (self.cell_type, self.rows, self.cols) == (cell_type, rows, cols):
            return self
        from dataclasses import replace
        return replace(self, cell_type=cell_type, rows=rows, cols=cols)

    def line(self, route):
        """Ladder geometry of a route: the profile's calibrated model when it
        has one (bound to a cell), otherwise the illustrative WireRC."""
        models = self.route_models or {}
        if models and all(str(k).startswith('SRAM_') for k in models):
            if self.cell_type is None:
                raise ValueError(f'Profile {self.profile} must be bound to a cell type (for_cell) before use')
            models = models.get(self.cell_type, {})
        model = models.get(route)
        if model is not None:
            if self.cell_type is None:
                raise ValueError(f'Profile {self.profile} must be bound to a cell type (for_cell) before use')
            pitch = model.pitch_um or self.pitch_um[self.cell_type][model.axis]
            c_pitch, c_fixed = model.c_per_load_f, model.c_fixed_f
            if model.c_shapes and self.rows and self.cols:
                from math import log
                r0, c0, total = min(model.c_shapes, key=lambda t: abs(log(t[0] / self.rows)) + abs(log(t[1] / self.cols)))
                c_pitch, c_fixed = total / (c0 if model.axis == 'column' else r0), 0.
            return CalibratedWire(route, model.r_per_um * pitch, c_pitch * model.c_scale,
                                  model.sections_per_half_pitch, model, c_fixed * model.c_scale)
        return {'wl': self.wl, 'bl': self.bl}[route] if route in ('wl', 'bl') else self.routes[route]

    def wire(self, route):
        """Each critical route has independent geometry and RC parameters."""
        return self.line(route)

    @property
    def distributed(self):
        return True

    def to_dict(self):
        values = asdict(self)
        # A profile without device terms keeps its pre-round-8 identity
        # (physical keys of frozen sizing and timing baselines).
        if values['devices'] is None:
            del values['devices']
        return values


def resolve_interconnect(options=None):
    if options is None:
        return InterconnectConfig()
    if isinstance(options, InterconnectConfig):
        return options
    values = _mapping(options)
    unknown = values.keys() - {'mode', 'cell_pin_rc', 'wl', 'bl', 'calibrated_profile', 'calibrated_profile_sha256', 'reference_profile', 'reference_profile_sha256', 'routes', 'net_models', 'power_models', 'profile', 'route_models', 'pitch_um', 'cell_type', 'rows', 'cols', 'devices'}
    if unknown:
        raise ValueError(f'Unknown interconnect options: {sorted(unknown)}')
    for key in ('wl', 'bl'):
        if values.get(key) is not None and not isinstance(values[key], WireRC):
            try:
                values[key] = WireRC(**_mapping(values[key]))
            except TypeError as exc:
                raise ValueError(f'Invalid {key} wire geometry: {exc}') from exc
    return InterconnectConfig(**values)


def load_interconnect(path):
    """Read an interconnect YAML mapping; relative paths resolve from the project root.

    The mapping is returned unresolved so callers can store it on
    ``global_config.interconnect`` exactly as a YAML ``interconnect:`` block.
    """
    import yaml

    path = Path(path).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    values = yaml.safe_load(path.read_text())
    if not isinstance(values, Mapping):
        raise ValueError(f'Interconnect file must contain a mapping: {path}')
    resolve_interconnect(values)
    return dict(values)


def _ladder(circuit, prefix, start, taps, far, wire, ground, tag=''):
    """Pi ladder from `start` through the named taps to `far` (one tap per pitch).

    Refining sections changes discretization while conserving total R and C.
    `tag` keeps element and intermediate-node names of a second ladder on the
    same prefix distinct.
    """
    steps = 2 * wire.sections_per_half_pitch
    resistance = wire.resistance_per_pitch / steps
    capacitance = wire.capacitance_per_pitch / steps
    caps = {}
    previous = start
    count = len(taps)
    for index in range(count * steps):
        pitch, position = divmod(index + 1, steps)
        if index + 1 == count * steps:
            node = far
        elif position == wire.sections_per_half_pitch:
            node = taps[pitch]
        else:
            node = f'{prefix}_wire{tag}{index}'
        circuit.R(f'wire_{prefix}_{tag}{index}', previous, node, resistance @ u_Ohm)
        caps[previous] = caps.get(previous, 0.) + capacitance / 2
        caps[node] = caps.get(node, 0.) + capacitance / 2
        previous = node
    for index, (node, value) in enumerate(caps.items()):
        circuit.C(f'wire_{prefix}_{tag}{index}', node, ground, value)


def _access(circuit, prefix, start, wire, side, columns, c_fixed, ground, tag=''):
    """A calibrated wire's access R (driver to the first pitch) and fixed C; the ladder's start node."""
    if not isinstance(wire, CalibratedWire):
        return start
    node = f'{prefix}_acc{tag}'
    circuit.R(f'wire_{prefix}_acc{tag}', start, node, max(wire.access(side, columns), 1e-3) @ u_Ohm)
    if c_fixed > 0:
        circuit.C(f'wire_{prefix}_fix{tag}', node, ground, c_fixed)
    return node


def add_tapped_line(circuit, prefix, start, count, wire, ground='VSS'):
    """Add count pitches, each with a centered cell tap and symmetric pi RC.

    Refining sections changes discretization while conserving total R and C.
    The far endpoint includes the last half pitch beyond the final cell tap.
    A calibrated wire adds its access R and fixed C at the driver end.
    """
    _count('tap count', count)
    taps = tuple(f'{prefix}_tap{i}' for i in range(count))
    begin = _access(circuit, prefix, start, wire, 'right', count,
                    wire.c_fixed if isinstance(wire, CalibratedWire) else 0., ground)
    _ladder(circuit, prefix, begin, taps, f'{prefix}_far', wire, ground)
    return taps


TRACKING_LEAD = 2   # right-half pitches before its first data column: tracking column + separation slot


def tracking_lead(mux_ratio: int = 2) -> int:
    """Right-half pitches before the first data column at an N:1 column mux.

    The tracking periphery keeps the replica's full COLUMNMUXN (decision 27),
    so N > 2 widens the tracking region to N column slots; 2:1 keeps
    TRACKING_LEAD. 10T arrays count the same slots in their own column pitch,
    the approximation 2:1 already makes (post-layout is the reference).
    """
    if isinstance(mux_ratio, bool) or mux_ratio not in (2, 4, 8):
        raise ValueError('mux_ratio must be 2, 4 or 8')
    return max(TRACKING_LEAD, mux_ratio)
SPLIT_MIN = 64  # V2.3.2: rows and columns from which an array no taller than wide splits


def column_split(rows: int, cols: int) -> bool:
    """V2.3.2 floorplan rule (user, 2026-12-04): an array with at least
    SPLIT_MIN rows and SPLIT_MIN columns and no more rows than columns splits
    its columns into two halves around a centre decoder.

    Smaller, short (rows < 64) and tall (rows > cols) arrays keep one column
    span right of a decoder at the left edge, with the tracking column beside
    the decoder: their wordlines and column-control bars are driven from the
    left end over every column. Netlist and layout both take the floorplan
    from this rule.
    """
    _count('rows', rows)
    _count('cols', cols)
    return SPLIT_MIN <= rows <= cols


def add_split_line(circuit, prefix, start, count, wire, ground='VSS', lead=0, split=True):
    """A centre-driven line over `count` pitches, as the column-split layout draws it.

    The driver at `start` sits between columns count/2 - 1 and count/2 and
    feeds two ladders: the right one through taps count/2 .. count-1 to
    `{prefix}_far`, the left one through taps count/2 - 1 .. 0 to
    `{prefix}_far_left`. Taps keep their column index, so `taps[col]` is
    column col's connection on either half. `lead` pitches precede the
    right half's first data column (V2.3.2: the tracking column and its
    separation slot beside the decoder); their taps are `{prefix}_lead{i}`.
    With ``split=False`` (an unsplit array, `column_split`) the driver sits
    at the left end and one ladder runs through the lead and every column
    tap to `{prefix}_far`; there is no `{prefix}_far_left`.
    """
    _count('tap count', count)
    if type(split) is not bool:
        raise ValueError('split must be boolean')
    if split and count % 2:
        raise ValueError('A centre-split line needs an even tap count')
    if isinstance(lead, bool) or not isinstance(lead, int) or lead < 0:
        raise ValueError('lead must be a non-negative pitch count')
    half = count // 2
    taps = tuple(f'{prefix}_tap{i}' for i in range(count))
    leads = tuple(f'{prefix}_lead{i}' for i in range(lead))
    if not split:
        if isinstance(wire, CalibratedWire):
            wire = wire.at_columns(count)
        begin = _access(circuit, prefix, start, wire, 'right', count,
                        wire.c_fixed if isinstance(wire, CalibratedWire) else 0., ground)
        _ladder(circuit, prefix, begin, leads + taps, f'{prefix}_far', wire, ground)
        return taps
    # A calibrated wire's access R per half (a + b * columns) and half its fixed C each.
    if isinstance(wire, CalibratedWire):
        wire = wire.at_columns(count)
    fixed = wire.c_fixed / 2 if isinstance(wire, CalibratedWire) else 0.
    right = _access(circuit, prefix, start, wire, 'right', count, fixed, ground)
    left = _access(circuit, prefix, start, wire, 'left', count, fixed, ground, tag='L')
    _ladder(circuit, prefix, right, leads + taps[half:], f'{prefix}_far', wire, ground)
    _ladder(circuit, prefix, left, taps[half - 1::-1], f'{prefix}_far_left', wire, ground, tag='L')
    return taps


def cell_wire_nodes(core, row, col):
    return f'BL{col}_tap{row}', f'BLB{col}_tap{row}', f'WL{row}_tap{col}'


def add_array_wires(core):
    """Wordlines are driven from the decoder (centre of a column-split array,
    left edge otherwise) and cross the tracking column on its right; bitlines
    from the periphery below the array."""
    config = core.interconnect
    split = column_split(core.num_rows, core.num_cols)
    for row in range(core.num_rows):
        add_split_line(core, f'WL{row}', f'WL{row}', core.num_cols, config.line('wl'), lead=core.tracking_lead,
                       split=split)
    for col in range(core.num_cols):
        for name in ('BL', 'BLB'):
            add_tapped_line(core, f'{name}{col}', f'{name}{col}', core.num_rows, config.line('bl'))
