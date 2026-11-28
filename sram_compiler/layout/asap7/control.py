"""ASAP7 TIME_CONTROL (stage 5): a self-timed access controller from asap7sc7p5t_28 library cells.

Architecture (the compiler's V2.2.9 self-timed controller, recovery before the next capture; the user chose it
over the overlapped-recovery one): the rising clock captures CSB, WEB, the address and DIN; an asynchronously
set flop holds `access_phase` from the capture until `access_done`; PRE is off during the phase and on
otherwise; the request waits for the far PRE observed off; a read ends on the replica bit line, a write on a
timer started at the far replica word line; every enable is released only after its far end is observed.

  CS, WE, AD{i}, DQ{i}   DFFHQNx1 on CLK (QN = !D; the complements are inverted back)
  PH / PHB               DFFASRHQNx1: D = CSB, QN = PH (high while an access is open), SETn = !DONE
  PREB                   PH buffered (high = precharge off)
  REQ                    PH & pre_off_ready (PRE_FAR delayed), AND2
  WE_ACC / RD_ACC        WE & PH / !WE & PH
  WEN                    WE & REQ & !WR_OFF -> buffer (write drivers on while PRE is off, off after the WL)
  WL_START               !WE | wen_ready (WEN_FAR delayed: the 30 ps lead of the write word line)
  WLEN                   REQ & WL_START & !(RD_HELD | WR_HELD)
  ISO                    WE_ACC | RD_HELD (high = sense inputs isolated)
  RBL_B, RBL_DLY         INVx2 on RBL, then a BUFx2 chain (the sense trigger)
  RD_HELD                NOR latch set by RBL_DLY & REQ & !WE, reset by PHB: stops the WL, isolates, fires SAEN
  SAEN                   RD_HELD & RWL_OFF & !RD_END -> buffer (the read word line is observed off first)
  RD_END                 NOR latch set by SEN_FAR delayed (the 40 ps SAEN width), reset by PHB
  WR_HELD                NOR latch set by RWL_FAR delayed (the write word-line time) & WE_ACC, reset by PHB
  WR_OFF                 WR_HELD & RWL_OFF (far replica WL observed low): releases WEN
  DONE                   (RD_END & !SEN_FAR & RWL_OFF) | (WR_OFF & !WEN_FAR) -> SETn pulse on the phase flop;
                         the far SAEN / WEN observations settle through `far_off_stages` before completion
SEL0 / SEL1 come from the column address bit (A5): SEL0 = !A5, SEL1 = A5. Stage counts of the delay chains
are the tuning parameters (BUFx2 stages); they are frozen per class once the extracted block is measured.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ControlConfig:
    row_bits: int = 5
    col_bits: int = 1
    din: int = 16
    pre_off_stages: int = 2           # PRE_FAR -> pre_off_ready (BUFx2 count)
    wen_lead_stages: int = 2          # WEN_FAR -> wen_ready
    rbl_stages: int = 2               # RBL_B -> RBL_DLY
    saen_stages: int = 4              # SEN_FAR -> RD_END set (1 / 2 gave a 33 / 39 ps far SAEN at FF: the slot DFF missed)
    write_stages: int = 4             # RWL_FAR -> WR_HELD set
    rwl_off_stages: int = 1           # !RWL_FAR -> RWL_OFF
    far_off_stages: int = 2           # !SEN_FAR / !WEN_FAR -> settled (completion observers)
    buf: dict = field(default_factory=lambda: dict(PREB='BUFx12f', SAEN='BUFx8', ISO='BUFx6f', WEN='BUFx6f',
                                                   SEL='BUFx4', WLEN='BUFx2', DQ='INVx1', AD='INVx1'))


R = '_ASAP7_75t_R'


def ports(cfg: ControlConfig) -> list[str]:
    p = ['CLK', 'CSB', 'WEB'] + [f'A{i}' for i in range(cfg.row_bits + cfg.col_bits)]
    p += [f'DIN{i}' for i in range(cfg.din)]
    p += ['PREB', 'SAEN', 'ISO', 'WEN', 'SEL0', 'SEL1', 'WLEN'] + [f'AD{i}' for i in range(cfg.row_bits)]
    p += [f'DQ{i}' for i in range(cfg.din)]
    p += ['PRE_FAR', 'SEN_FAR', 'WEN_FAR', 'RWL_FAR', 'RBL', 'VDD', 'VSS']
    return p


def cells_used(cfg: ControlConfig) -> list[str]:
    s = {'DFFHQNx1', 'DFFASRHQNx1', 'INVx1', 'INVx2', 'BUFx2', 'AND2x2', 'AND3x1', 'OR2x2', 'NOR2x1', 'TIEHIx1'}
    s |= set(cfg.buf.values())
    return sorted(s)


def netlist(cfg: ControlConfig, name: str = 'ASAP7_CONTROL') -> str:
    """CDL of the controller: library-cell instances only."""
    L = [f'.SUBCKT {name} {" ".join(ports(cfg))}']
    X = lambda inst, cell, *nets: L.append(f'X{inst} {" ".join(nets)} {cell}{R}')

    def chain(prefix: str, src: str, stages: int) -> str:
        """`stages` BUFx2 in series from `src`; returns the output net (src when stages == 0)."""
        cur = src
        for i in range(stages):
            nxt = f'{prefix}{i + 1}'
            X(f'{prefix}{i + 1}', 'BUFx2', cur, 'VDD', 'VSS', nxt)
            cur = nxt
        return cur

    def nor_latch(tag: str, set_net: str, reset_net: str) -> tuple[str, str]:
        """NOR2 SR latch: Q = NOR(reset, QB), QB = NOR(set, Q); returns (Q, QB)."""
        q, qb = f'{tag}', f'{tag}_B'
        X(f'{tag}_Q', 'NOR2x1', reset_net, qb, 'VDD', 'VSS', q)
        X(f'{tag}_QB', 'NOR2x1', set_net, q, 'VDD', 'VSS', qb)
        return q, qb

    # ---- capture
    X('CS', 'DFFHQNx1', 'CLK', 'CSB', 'CS', 'VDD', 'VSS')                 # QN = !CSB = CS
    X('WE', 'DFFHQNx1', 'CLK', 'WEB', 'WE', 'VDD', 'VSS')                 # QN = !WEB = WE
    X('WEB_Q', 'INVx1', 'WE', 'VDD', 'VSS', 'WEB_Q')
    for i in range(cfg.row_bits):
        X(f'A{i}', 'DFFHQNx1', 'CLK', f'A{i}', f'ADB{i}', 'VDD', 'VSS')
        X(f'AD{i}', cfg.buf['AD'], f'ADB{i}', 'VDD', 'VSS', f'AD{i}')
    c = cfg.row_bits                                                       # column select bit
    X('ACOL', 'DFFHQNx1', 'CLK', f'A{c}', 'SELB_RAW', 'VDD', 'VSS')         # QN = !A5
    X('SEL0', cfg.buf['SEL'], 'SELB_RAW', 'VDD', 'VSS', 'SEL0')
    X('SEL1_I', 'INVx1', 'SELB_RAW', 'VDD', 'VSS', 'SEL1_RAW')
    X('SEL1', cfg.buf['SEL'], 'SEL1_RAW', 'VDD', 'VSS', 'SEL1')
    for i in range(cfg.din):
        X(f'D{i}', 'DFFHQNx1', 'CLK', f'DIN{i}', f'DQB{i}', 'VDD', 'VSS')
        X(f'DQ{i}', cfg.buf['DQ'], f'DQB{i}', 'VDD', 'VSS', f'DQ{i}')
    # ---- access phase (SETn = !DONE forces QN low = phase closed)
    X('TIEH', 'TIEHIx1', 'TIE_H', 'VDD', 'VSS')
    X('PH', 'DFFASRHQNx1', 'CLK', 'CSB', 'PH', 'TIE_H', 'DONE_B', 'VDD', 'VSS')
    X('PHB', 'INVx1', 'PH', 'VDD', 'VSS', 'PHB')
    X('PREB', cfg.buf['PREB'], 'PH', 'VDD', 'VSS', 'PREB')
    pre_ok = chain('PREOFF', 'PRE_FAR', cfg.pre_off_stages)
    X('REQ', 'AND2x2', 'PH', pre_ok, 'VDD', 'VSS', 'REQ')
    X('WEACC', 'AND2x2', 'WE', 'PH', 'VDD', 'VSS', 'WE_ACC')
    # ---- write enable and its lead
    X('WEN_G', 'AND3x1', 'WE', 'REQ', 'WR_OFF_B', 'VDD', 'VSS', 'WEN_RAW')
    X('WEN', cfg.buf['WEN'], 'WEN_RAW', 'VDD', 'VSS', 'WEN')
    wen_ok = chain('WENLEAD', 'WEN_FAR', cfg.wen_lead_stages)
    X('WLSTART', 'OR2x2', 'WEB_Q', wen_ok, 'VDD', 'VSS', 'WL_START')
    # ---- word-line enable
    X('HELD', 'NOR2x1', 'RD_HELD', 'WR_HELD', 'VDD', 'VSS', 'NOT_HELD')
    X('WLEN_G', 'AND3x1', 'REQ', 'WL_START', 'NOT_HELD', 'VDD', 'VSS', 'WLEN_RAW')
    X('WLEN', cfg.buf['WLEN'], 'WLEN_RAW', 'VDD', 'VSS', 'WLEN')
    # ---- read: replica trigger, hold, sense, end
    X('RBLB', 'INVx2', 'RBL', 'VDD', 'VSS', 'RBL_B')
    rbl_dly = chain('RBLD', 'RBL_B', cfg.rbl_stages)
    X('RDDONE', 'AND3x1', rbl_dly, 'REQ', 'WEB_Q', 'VDD', 'VSS', 'RD_DONE')
    nor_latch('RD_HELD', 'RD_DONE', 'PHB')
    X('ISO_G', 'OR2x2', 'WE_ACC', 'RD_HELD', 'VDD', 'VSS', 'ISO_RAW')
    X('ISO', cfg.buf['ISO'], 'ISO_RAW', 'VDD', 'VSS', 'ISO')
    sen_dly = chain('SEND', 'SEN_FAR', cfg.saen_stages)
    nor_latch('RD_END', sen_dly, 'PHB')
    X('SAEN_G', 'AND3x1', 'RD_HELD', 'RWL_OFF', 'RD_END_B', 'VDD', 'VSS', 'SAEN_RAW')   # after the far WL is off
    X('SAEN', cfg.buf['SAEN'], 'SAEN_RAW', 'VDD', 'VSS', 'SAEN')
    # ---- write: timer from the far replica word line, release after it is observed off
    wr_t = chain('WRT', 'RWL_FAR', cfg.write_stages)
    X('WRDONE', 'AND2x2', wr_t, 'WE_ACC', 'VDD', 'VSS', 'WR_DONE')
    nor_latch('WR_HELD', 'WR_DONE', 'PHB')
    X('RWLOFF_I', 'INVx1', 'RWL_FAR', 'VDD', 'VSS', 'RWL_OFF_RAW')
    src = chain('RWLOFF', 'RWL_OFF_RAW', cfg.rwl_off_stages - 1) if cfg.rwl_off_stages else 'RWL_OFF_RAW'
    X('RWLOFF_B', 'BUFx2' if cfg.rwl_off_stages else 'INVx1', src, 'VDD', 'VSS',
      'RWL_OFF' if cfg.rwl_off_stages else 'RWL_OFF_X')
    if not cfg.rwl_off_stages:                               # keep the polarity: two inverters
        X('RWLOFF_B2', 'INVx1', 'RWL_OFF_X', 'VDD', 'VSS', 'RWL_OFF')
    rwl_off = 'RWL_OFF'
    X('WROFF', 'AND2x2', 'WR_HELD', rwl_off, 'VDD', 'VSS', 'WR_OFF')
    X('WROFFB', 'INVx1', 'WR_OFF', 'VDD', 'VSS', 'WR_OFF_B')
    # ---- completion
    X('SENFARB', 'INVx1', 'SEN_FAR', 'VDD', 'VSS', 'SEN_FAR_B0')
    X('WENFARB', 'INVx1', 'WEN_FAR', 'VDD', 'VSS', 'WEN_FAR_B0')
    sen_off = chain('SENOFF', 'SEN_FAR_B0', cfg.far_off_stages)
    wen_off = chain('WENOFF', 'WEN_FAR_B0', cfg.far_off_stages)
    X('RDCOMP', 'AND3x1', 'RD_END', sen_off, rwl_off, 'VDD', 'VSS', 'RD_COMP')
    X('WRCOMP', 'AND2x2', 'WR_OFF', wen_off, 'VDD', 'VSS', 'WR_COMP')
    X('DONE', 'OR2x2', 'RD_COMP', 'WR_COMP', 'VDD', 'VSS', 'DONE')
    X('DONEB', 'INVx1', 'DONE', 'VDD', 'VSS', 'DONE_B')
    L.append('.ENDS')
    return '\n'.join(L) + '\n'


def instance_counts(cfg: ControlConfig) -> dict:
    from collections import Counter
    c = Counter(line.split()[-1].replace(R, '') for line in netlist(cfg).split('\n') if line.startswith('X'))
    return dict(sorted(c.items()))
