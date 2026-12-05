"""V2.3.2 T5 write tracking (opt-in ``tracking_write``, decision 16).

`WriteTrackingColumn` is one extra bitline pair (WTBL/WTBLB) in the tracking
pair's second slot, beside the replica column. Its `num_rows` cells sit on the
same tapped bitline geometry as a data column. All but one are passive loads
(both storage nodes at VDD, wordlines tied to VSS, as in the replica column).
The tracker cell is a functional bitcell of the array's cell type at
``tracker_row``, the top row (the far end of the bitline, driven from the
periphery below) by default. Its wordline (port WL) comes from a row driver
that waits for both that row's wl_en tap and the tracking riser
(Sram6TCoreTestbench.create_write_tracking). A minimum inverter observes its Q node and
a line driver, scaled with the rows it drives (``LINE_DRIVER_ROWS``), returns
Q down the column (port QT, the same polarity as Q).

The tracker resets itself: while its wordline is low a local inverter turns
on a reset NMOS that holds Q at 0, so every access starts from Q = 0. The
replica write driver writes 1 on every write, so each write flips the tracker
the same way (Q rising, the slower direction: Q carries the observer and reset
loads). Write completion is the observed flip (``wtrack_q`` rising) through a
fixed two-stage guard in TIME_CONTROL, armed by the tracking wordline. With
the minimum observer alone driving the return line, a 512-row Q return took
358-695 ps at SS (schematic, outputs/v232/t5): hence the line driver.
"""
from __future__ import annotations

from typing import Optional

from PySpice.Spice.Netlist import SubCircuitFactory
from PySpice.Unit import u_Ohm, u_pF

from sram_compiler.config_yaml.time_control_config import resolve_time_control_config
from sram_compiler.interconnect import add_tapped_line, resolve_interconnect
from .base_subcircuit import BaseSubcircuit
from .replica_column import ReplicaCell
from .standard_cell import Pinv

OBSERVER_WIDTHS = (0.09e-6, 0.27e-6)   # (nmos, pmos) minimum inverter (Q observer, wordline reset inverter)
# Sizing policy kept beside the topology for this opt-in prototype: the
# return-line driver is OBSERVER_WIDTHS x ceil(rows / LINE_DRIVER_ROWS).
LINE_DRIVER_ROWS = 32


class TrackingCell(BaseSubcircuit):
    """A functional 6T or 10T (Schmitt-trigger) bitcell with its Q node buffered to `QO` (= !Q).

    While `WL` is low, `RST` (an NMOS of the pull-down width, gated by the
    wordline through a minimum inverter) holds Q at 0.
    """
    NAME = 'WRITE_TRACKING_CELL'
    NODES = ('VDD', 'VSS', 'BL', 'BLB', 'WL', 'QO')

    def __init__(self,
                 pd_nmos_model: str, pu_pmos_model: str, pg_nmos_model: str, fd_nmos_model: Optional[str],
                 pd_width, pu_width, pg_width, length, fd_width=None,
                 sram_cell_type: str = 'SRAM_6T_CELL',
                 w_rc: bool = False, pi_res=100 @ u_Ohm, pi_cap=0.001 @ u_pF,
                 observer_nmos_model: str = 'NMOS_VTG', observer_pmos_model: str = 'PMOS_VTG') -> None:
        super().__init__(pd_nmos_model, pu_pmos_model, pd_width, pu_width, length, w_rc, pi_res, pi_cap)
        vdd, vss = 'VDD', 'VSS'
        q, qb = 'Q', 'QB'
        kw = dict(l=length)
        if sram_cell_type == 'SRAM_10T_CELL':
            fd = fd_width if fd_width is not None else pg_width
            self.M('AXL', 'BL', 'WL', q, vss, model=pg_nmos_model, w=pg_width, **kw)
            self.M('AXR', 'BLB', 'WL', qb, vss, model=pg_nmos_model, w=pg_width, **kw)
            self.M('PL', q, qb, vdd, vdd, model=pu_pmos_model, w=pu_width, **kw)
            self.M('PR', qb, q, vdd, vdd, model=pu_pmos_model, w=pu_width, **kw)
            self.M('NL1', q, qb, 'VNL', vss, model=pd_nmos_model, w=pd_width, **kw)
            self.M('NR1', qb, q, 'VNR', vss, model=pd_nmos_model, w=pd_width, **kw)
            self.M('NL2', 'VNL', qb, vss, vss, model=pd_nmos_model, w=pd_width, **kw)
            self.M('NR2', 'VNR', q, vss, vss, model=pd_nmos_model, w=pd_width, **kw)
            self.M('NFL', 'VNL', q, vdd, vss, model=fd_nmos_model, w=fd, **kw)
            self.M('NFR', 'VNR', qb, vdd, vss, model=fd_nmos_model, w=fd, **kw)
        else:
            self.M('PGL', 'BL', 'WL', q, vss, model=pg_nmos_model, w=pg_width, **kw)
            self.M('PGR', 'BLB', 'WL', qb, vss, model=pg_nmos_model, w=pg_width, **kw)
            self.M('PDL', q, qb, vss, vss, model=pd_nmos_model, w=pd_width, **kw)
            self.M('PUL', q, qb, vdd, vdd, model=pu_pmos_model, w=pu_width, **kw)
            self.M('PDR', qb, q, vss, vss, model=pd_nmos_model, w=pd_width, **kw)
            self.M('PUR', qb, q, vdd, vdd, model=pu_pmos_model, w=pu_width, **kw)
        n, p = OBSERVER_WIDTHS
        self.M('OBSN', 'QO', q, vss, vss, model=observer_nmos_model, w=n, **kw)
        self.M('OBSP', 'QO', q, vdd, vdd, model=observer_pmos_model, w=p, **kw)
        self.M('RSTIN', 'WLB', 'WL', vss, vss, model=observer_nmos_model, w=n, **kw)
        self.M('RSTIP', 'WLB', 'WL', vdd, vdd, model=observer_pmos_model, w=p, **kw)
        self.M('RST', q, 'WLB', vss, vss, model=pd_nmos_model, w=pd_width, **kw)


class WriteTrackingColumn(SubCircuitFactory):
    """`num_rows` cells on tapped WTBL / WTBLB wires: passive loads and one tracker.

    Ports: VDD, VSS, WTBL, WTBLB, WL (the tracker's wordline), QT (the tracker's
    Q through its observer and line driver). The passive cells' wordlines are
    tied to VSS.
    """

    def __init__(self, num_rows: int,
                 pd_nmos_model: str, pu_pmos_model: str, pg_nmos_model: str, fd_nmos_model: Optional[str],
                 pd_width=0.205e-6, pu_width=0.09e-6, pg_width=0.135e-6, length=50e-9, fd_width=None,
                 w_rc: bool = False, sram_cell_type: str = 'SRAM_6T_CELL',
                 pi_res=100 @ u_Ohm, pi_cap=0.001 @ u_pF,
                 interconnect=None, tracker_row: Optional[int] = None) -> None:
        self.interconnect = resolve_interconnect(interconnect)
        self.tracker_row = num_rows - 1 if tracker_row is None else tracker_row
        if not 0 <= self.tracker_row < num_rows:
            raise ValueError('tracker_row must be a row of the column')
        self.NAME = f'write_tracking_column_{num_rows}' + ('' if tracker_row is None else f'_r{tracker_row}')
        self.NODES = ('VDD', 'VSS', 'WTBL', 'WTBLB', 'WL', 'QT')
        super().__init__()
        add_tapped_line(self, 'WTBL', 'WTBL', num_rows, self.interconnect.wire('replica_bitline'))
        add_tapped_line(self, 'WTBLB', 'WTBLB', num_rows, self.interconnect.wire('replica_bitline'))
        sizes = (pd_nmos_model, pu_pmos_model, pg_nmos_model, fd_nmos_model, pd_width, pu_width, pg_width, length,
                 fd_width)
        load = ReplicaCell(*sizes, sram_cell_type=sram_cell_type, w_rc=w_rc, pi_res=pi_res, pi_cap=pi_cap,
                           cell_pin_rc=self.interconnect.cell_pin_rc, passive=True)
        tracker = TrackingCell(*sizes, sram_cell_type=sram_cell_type, w_rc=w_rc, pi_res=pi_res, pi_cap=pi_cap)
        scale = -(-num_rows // LINE_DRIVER_ROWS)
        n, p = OBSERVER_WIDTHS
        driver = Pinv('NMOS_VTG', 'PMOS_VTG', n * scale, p * scale, length, num=f'_WTRACK_X{scale}',
                      max_finger_width=resolve_time_control_config().devices.max_finger_width_m)
        self.subcircuit(load)
        self.subcircuit(tracker)
        self.subcircuit(driver)
        self.X('TRACK_DRV', driver.name, 'VDD', 'VSS', 'QO', 'QT')
        for row in range(num_rows):
            if row == self.tracker_row:
                self.X('TRACKER', tracker.name, 'VDD', 'VSS', f'WTBL_tap{row}', f'WTBLB_tap{row}', 'WL', 'QO')
            else:
                self.X(f'WT_CELL_{row}', load.name, 'VDD', 'VSS', f'WTBL_tap{row}', f'WTBLB_tap{row}', 'VSS')
