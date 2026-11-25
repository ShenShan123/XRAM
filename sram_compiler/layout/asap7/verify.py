"""Calibre DRC / LVS / xACT runs with the official (encrypted) ASAP7 r1p7 decks.

The decks fix several names that a runset cannot override (verified on Calibre 2025.1):
  DRC   reads `test.gds` in the run directory, top cell `TOPCELL`; writes drc_report, drc_results.db.
  LVS   takes LAYOUT/SOURCE statements before its INCLUDE; writes mask.lvs.rep.
  xACT  reads design/mytopcell.gds (top `mytopcell`) and design/mytopcell.src.net, and keeps its
        SVDB in the absolute directory /tmp/svdb, so extraction runs are serialized with a lock and
        /tmp/svdb is removed afterwards. It writes netlist.sp (+ .pex, .pxi), R+C.
All decks need PDK_DIR/pdk_path and the VAR_M{4..7}_{X,Y}OFFSET grid variables (0 = no offset).

usage: python -m sram_compiler.layout.asap7.verify {drc,lvs,pex} GDS TOP OUT_DIR --pdk-dir DIR [--cdl CDL]
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

try:
    import pya
except ImportError:  # pragma: no cover
    import klayout.db as pya

SVDB = Path('/tmp/svdb')
LOCK = Path('/tmp/asap7_xact.lock')


def env(pdk_dir: Path) -> dict:
    e = dict(os.environ, PDK_DIR=str(pdk_dir), pdk_path=str(pdk_dir))
    for v in ('VAR_M4_YOFFSET', 'VAR_M5_XOFFSET', 'VAR_M6_YOFFSET', 'VAR_M7_XOFFSET'):
        e.setdefault(v, '0')
    return e


def rules(pdk_dir: Path, kind: str) -> Path:
    name = {'drc': 'drc/drcRules_calibre_asap7.rul', 'lvs': 'lvs/lvsRules_calibre_asap7.rul',
            'pex': 'rcx/rcxControl_calibre_asap7.rul'}[kind]
    path = pdk_dir / 'calibre' / 'ruledirs' / name
    if not path.is_file():
        raise FileNotFoundError(f'{path}: ASAP7 Calibre deck not installed (calibre/ruledirs)')
    return path


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def renamed_gds(src: Path, top: str, dst: Path, new_top: str) -> None:
    ly = pya.Layout()
    ly.read(str(src))
    cell = ly.cell(top)
    if cell is None:
        raise ValueError(f'{top} not in {src}')
    for other in list(ly.each_cell()):
        if other.name == new_top and other.cell_index() != cell.cell_index():
            raise ValueError(f'{new_top} already used in {src}')
    cell.name = new_top
    ly.write(str(dst))


def run(cmd: list[str], cwd: Path, log: str, e: dict) -> int:
    with (cwd / log).open('w') as f:
        return subprocess.run(cmd, cwd=cwd, env=e, stdout=f, stderr=subprocess.STDOUT).returncode


def drc(gds: Path, top: str, out: Path, pdk_dir: Path, flat: bool = False) -> dict:
    """flat=True for blocks of library standard cells: their per-cell fins differ in length, which the
    deck's hierarchical FIN.S.1 check reports (DRM note on FIN.S.1); flat runs see one merged grating."""
    out.mkdir(parents=True, exist_ok=False)
    renamed_gds(gds, top, out / 'test.gds', 'TOPCELL')
    deck = rules(pdk_dir, 'drc')
    (out / 'runset').write_text(f'DRC MAXIMUM RESULTS ALL\nINCLUDE "{deck}"\n')
    rc = run(['calibre', '-drc', *([] if flat else ['-hier']), 'runset'], out, 'drc.log', env(pdk_dir))
    report = out / 'drc_report'
    if rc or not report.exists():
        raise RuntimeError(f'Calibre DRC failed (rc={rc}); see {out / "drc.log"}')
    text = report.read_text()
    counts = {m[1]: int(m[2]) for m in re.finditer(r'RULECHECK (\S+) \.+ TOTAL Result Count = (\d+)', text)}
    total = re.search(r'TOTAL DRC Results Generated:\s+(\d+)', text)
    checks = re.search(r'TOTAL DRC RuleChecks Executed:\s+(\d+)', text)
    res = dict(tool='calibre drc' + (' (flat)' if flat else ' -hier'), deck=str(deck), deck_sha256=sha256(deck), top=top,
               rulechecks=int(checks[1]) if checks else None, total=int(total[1]) if total else None,
               violations={k: v for k, v in counts.items() if v})
    (out / 'drc.json').write_text(json.dumps(res, indent=1) + '\n')
    return res


def lvs(gds: Path, top: str, cdl: Path, out: Path, pdk_dir: Path, virtual_connect=('VDD', 'VSS')) -> dict:
    out.mkdir(parents=True, exist_ok=False)
    deck = rules(pdk_dir, 'lvs')
    vc = ' '.join(f'"{n}"' for n in virtual_connect)
    (out / 'runset').write_text('\n'.join([
        f'LAYOUT PATH "{Path(gds).resolve()}"', f'LAYOUT PRIMARY "{top}"', 'LAYOUT SYSTEM GDSII',
        f'SOURCE PATH "{Path(cdl).resolve()}"', f'SOURCE PRIMARY "{top}"', 'SOURCE SYSTEM SPICE',
        f'INCLUDE "{deck}"', 'LVS POWER NAME "VDD"', 'LVS GROUND NAME "VSS"',
        *( [f'VIRTUAL CONNECT NAME {vc}'] if virtual_connect else []), '']))
    rc = run(['calibre', '-lvs', '-hier', '-spice', 'layout.sp', 'runset'], out, 'lvs.log', env(pdk_dir))
    rep = out / 'mask.lvs.rep'
    if rc or not rep.exists():
        raise RuntimeError(f'Calibre LVS failed (rc={rc}); see {out / "lvs.log"}')
    text = rep.read_text()
    verdict = 'CORRECT' if re.search(r'^\s+CORRECT\s', text, re.M) and 'INCORRECT' not in text else 'INCORRECT'
    res = dict(tool='calibre lvs', deck=str(deck), deck_sha256=sha256(deck), top=top, verdict=verdict,
               virtual_connect=list(virtual_connect or ()))
    (out / 'lvs.json').write_text(json.dumps(res, indent=1) + '\n')
    return res


def pex(gds: Path, top: str, cdl: Path, out: Path, pdk_dir: Path, workers: int = 4, mode: str = '-rcc',
        virtual_connect=('VDD', 'VSS')) -> dict:
    """xACT 3D extraction (default -rcc: R + C + coupling C); the fixed SVDB (/tmp/svdb) forces one run at a time."""
    out.mkdir(parents=True, exist_ok=False)
    (out / 'design').mkdir()
    renamed_gds(gds, top, out / 'design' / 'mytopcell.gds', 'mytopcell')
    src = Path(cdl).read_text()
    src = re.sub(rf'(?im)^(\.subckt\s+){re.escape(top)}\b', r'\1mytopcell', src)
    (out / 'design' / 'mytopcell.src.net').write_text(src)
    deck = rules(pdk_dir, 'pex')
    vc = ' '.join(f'"{n}"' for n in virtual_connect)
    (out / 'runset').write_text(f'INCLUDE "{deck}"\n' + (f'VIRTUAL CONNECT NAME {vc}\n' if virtual_connect else ''))
    e = env(pdk_dir)
    with LOCK.open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            if SVDB.exists():
                shutil.rmtree(SVDB)
            steps = [('lvs', ['calibre', '-lvs', '-hier', '-spice', str(SVDB / 'mytopcell.sp'), 'runset']),
                     ('pdb', ['calibre', '-xact', '-3d', '-pdb', *([mode] if mode else []), '-turbo', str(workers),
                              'runset']),
                     ('fmt', ['calibre', '-xact', '-fmt', 'runset'])]
            for stage, cmd in steps:
                rc = run(cmd, out, stage + '.log', e)
                if rc:
                    raise RuntimeError(f'xACT {stage} failed (rc={rc}); see {out / (stage + ".log")}')
        finally:
            if SVDB.exists():
                shutil.rmtree(SVDB, ignore_errors=True)
    text = (out / 'mask.lvs.rep').read_text()
    if 'INCORRECT' in text or not re.search(r'^\s+CORRECT\s', text, re.M):
        raise RuntimeError(f'xACT LVS stage INCORRECT; see {out / "mask.lvs.rep"}')
    res = dict(tool='calibre xact -3d', deck=str(deck), deck_sha256=sha256(deck), top=top,
               netlist=str(out / 'netlist.sp'), lvs='CORRECT')
    (out / 'pex.json').write_text(json.dumps(res, indent=1) + '\n')
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['drc', 'lvs', 'pex'])
    ap.add_argument('gds', type=Path)
    ap.add_argument('top')
    ap.add_argument('out', type=Path)
    ap.add_argument('--pdk-dir', type=Path, default=os.environ.get('ASAP7_PDK_DIR'))
    ap.add_argument('--cdl', type=Path)
    ap.add_argument('--flat', action='store_true', help='flat DRC (standard-cell blocks)')
    args = ap.parse_args()
    if args.pdk_dir is None:
        ap.error('--pdk-dir or ASAP7_PDK_DIR is required')
    if args.kind == 'drc':
        res = drc(args.gds, args.top, args.out, args.pdk_dir.resolve(), flat=args.flat)
    elif args.kind == 'lvs':
        res = lvs(args.gds, args.top, args.cdl, args.out, args.pdk_dir.resolve())
    else:
        res = pex(args.gds, args.top, args.cdl, args.out, args.pdk_dir.resolve())
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
