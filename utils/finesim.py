"""FineSim adapter for the compiler's single-sample nominal transient decks."""
from __future__ import annotations

import math
from pathlib import Path
import re
import subprocess


def _measure(line: str) -> str:
    line = re.sub(r'(TRIG|TARG) (V\([^)]+\))=', r'\1 \2 VAL=', line.replace(':', '.'))
    line = re.sub(r'PARAM=\{(.+)\}', r"PARAM='\1'", line)
    line = re.sub(r'\{(.+)\}', r"par('\1')", line)
    # FineSim accepts the ternary operator but silently reports errors for
    # IF(). Translate innermost first, leaving commas in MAX(a,b) alone.
    while 'IF(' in line:
        start = line.rindex('IF(')
        level, commas = 1, []
        for end in range(start + 3, len(line)):
            ch = line[end]
            if ch == ',' and level == 1:
                commas.append(end)
            level += (ch == '(') - (ch == ')')
            if not level:
                break
        if level or len(commas) != 2:
            raise ValueError(f'Malformed IF in {line}')
        a, b = commas
        line = (line[:start] + f'(({line[start+3:a]})?({line[a+1:b]}):({line[b+1:end]}))'
                + line[end+1:])
    return line


def translate(deck: Path, target: Path) -> dict[str, str]:
    """Keep the circuit and measurements. Map hierarchical probes back to Xyce names."""
    lines = deck.read_text().splitlines()
    out = ['* ' + lines[0], '.option probe=1 interp=1 ingold=2 numdgt=10 measdgt=10']
    probes = {}
    for line in lines[1:]:
        tokens = line.split()
        if not tokens:
            continue
        key = tokens[0].lower()
        if key == '.options':
            option = tokens[1].upper()
            if option == 'TEMP':
                out.append(f'.temp {tokens[-1]}')
            elif option == 'TNOM':
                out.append(f'.option tnom={tokens[-1]}')
            elif option not in ('OUTPUT', 'MEASURE', 'SAMPLES'):
                raise ValueError(f'Unsupported FineSim option: {line}')
        elif key == '.ic':
            pairs = tokens[1:]
            for i in range(0, len(pairs), 6):
                prefix = '.ic ' if i % 1200 == 0 else '+ '
                out.append(prefix + ' '.join(pairs[i:i+6]).replace(':', '.'))
        elif key == '.tran':
            out.extend([f'.option finesim_delmax={tokens[1]}', line])
        elif key == '.print':
            for node in re.findall(r'V\(([^)]+)\)', line.upper()):
                probes[node.replace(':', '.')] = node
        elif key == '.meas':
            out.append(_measure(line))
        elif key != '.end':
            out.append(line)
    nodes = list(probes)
    for i in range(0, len(nodes), 8):
        out.append('.probe tran ' + ' '.join(f'v({n})' for n in nodes[i:i+8]))
    target.write_text('\n'.join([*out, '.end', '']))
    return probes


def _waveform(path: Path, target: Path, probes: dict[str, str]) -> None:
    """Stream the PSF ASCII group, excluding extra signals used only by .meas."""
    with path.open() as stream, target.open('w') as out:
        for line in stream:
            if line.startswith('TRACE'):
                break
        count = 0
        columns = {}
        for line in stream:
            if line.startswith('VALUE'):
                break
            if line.startswith('"group"'):
                continue
            name = re.match(r'"v\(([^)]+)\)"', line, re.I)
            if name and name[1].upper() in probes:
                columns[count] = probes[name[1].upper()]
            count += 1
        missing = set(probes.values()) - set(columns.values())
        if missing:
            raise ValueError(f'Missing FineSim probes: {sorted(missing)[:5]}')
        out.write('TIME ' + ' '.join(f'V({n})' for n in columns.values()) + '\n')
        last = -1.
        for line in stream:
            if line.startswith('END'):
                if last > 0:
                    return
                break
            if not line.startswith('"time"'):
                raise ValueError('Expected a PSF time point')
            time = float(line.split()[1])
            group = stream.readline().split()
            if len(group) != 2 or group[0] != '"group"' or not math.isfinite(time) or time < last:
                raise ValueError('Invalid FineSim waveform group')
            values = [group[1]] + [stream.readline().strip() for _ in range(count - 1)]
            if time > last:
                out.write(str(time) + ' ' + ' '.join(values[i] for i in columns) + '\n')
            last = time
        raise ValueError('Empty or truncated FineSim transient')


def run_finesim(deck: Path, executable: str) -> None:
    work = deck.parent / 'finesim'
    work.mkdir()
    probes = translate(deck, work / 'deck.sp')
    log = work / 'run.log'
    with log.open('w') as stream:
        result = subprocess.run([executable, '-mode', 'spicexd', '-format', 'psfascii',
                                 '-mt', '2', '-i', 'deck.sp', '-o', 'deck'],
                                cwd=work, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode or 'FineSim Successfully Completed' not in log.read_text():
        raise RuntimeError(f'FineSim did not complete, see {log}')
    # FineSim writes one row with the nominal measurements and two trailing
    # metadata columns. Keep failed measurements visible to the shared checks.
    rows = (work / 'deck.mt0').read_text().splitlines()
    names, values = rows[-2].upper().split(), rows[-1].split()
    if len(names) != len(values) or names[-2:] != ['TEMPER', 'ALTER#']:
        raise ValueError('Malformed nominal FineSim measurements')
    with Path(str(deck) + '.mt0').open('w') as stream:
        for name, value in zip(names[:-2], values):
            if value.lower() in ('error', 'failed'):
                value = 'FAILED'
            stream.write(f'{name} = {value}\n')
    if probes:
        _waveform(work / 'deck_psf/timeSweep', Path(str(deck) + '.prn'), probes)
