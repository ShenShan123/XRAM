"""Check changes to the repository and the positional testbench API."""
from __future__ import annotations

import ast
from pathlib import Path
import re
import subprocess
import sys


def git(*args: str) -> str:
    return subprocess.check_output(['git', *args], text=True)


def constructors(source: str) -> dict[str, ast.arguments]:
    return {cls.name: method.args
            for cls in ast.parse(source).body
            if isinstance(cls, ast.ClassDef) and cls.name.endswith(('Factory', 'Testbench'))
            for method in cls.body if isinstance(method, ast.FunctionDef) and method.name == '__init__'}


def check_api(path: Path, base: str) -> None:
    before = constructors(git('show', f'{base}:{path}'))
    after = constructors(path.read_text() if path.exists() else '')
    for name, old in before.items():
        new = after.get(name)
        if new is None:
            sys.exit(f'{path}: removed {name} constructor')
        old_names = [p.arg for p in old.posonlyargs + old.args]
        names = [p.arg for p in new.posonlyargs + new.args]
        if (names[:len(old_names)] != old_names or len(new.posonlyargs) > len(old.posonlyargs)
                or len(names) - len(new.defaults) > len(old_names) - len(old.defaults)):
            sys.exit(f'{path}: preserve {name} positional arguments and append only optional ones')
        required = {p.arg for p, default in zip(new.kwonlyargs, new.kw_defaults) if default is None}
        if required - {p.arg for p, default in zip(old.kwonlyargs, old.kw_defaults) if default is None}:
            sys.exit(f'{path}: new required keyword on {name}')


def main(base: str) -> None:
    subprocess.run(['git', 'diff', '--check', base], check=True)
    changed = set(git('diff', '--name-only', base).splitlines())
    if any(p.startswith(('sram_compiler/', 'utils/', 'tran_models/')) or p == 'main_sram.py'
           for p in changed):
        for path in ('docs/PLAN.md', 'docs/CHANGELOG.md'):
            if path not in changed or not Path(path).is_file() or not Path(path).read_text().strip():
                sys.exit(f'Update {path} alongside compiler changes')
    for subject in git('log', '--no-merges', '--format=%s', f'{base}..HEAD').splitlines():
        if not re.fullmatch(r'[a-z]+(?:\([^)]+\))?!?: \S.*', subject):
            sys.exit(f'Expected a Conventional Commit subject, got {subject!r}')

    supplied = git('diff', '--name-only', '--diff-filter=DMRT', base, '--',
                   'docs/data/*.csv', 'docs/qualification/*.json').splitlines()
    if supplied:
        sys.exit(f'Changed supplied evidence: {supplied}')
    removed = git('diff', '--name-only', '--no-renames', '--diff-filter=D', base, '--',
                  'tests/spice/*.json', 'docs/*.json', 'docs/*.svg', 'docs/*.png').splitlines()
    if removed:
        sys.exit(f'Removed protocols or evidence: {removed}')
    for path in git('ls-files', '-z').split('\0'):
        if path.startswith(('outputs/', 'dev/')) or (path.startswith('tests/') and path.endswith('.py')):
            sys.exit(f'Local file tracked: {path}')
    for path in git('ls-tree', '-r', '--name-only', base, 'sram_compiler/testbenches').splitlines():
        if path.endswith('.py'):
            check_api(Path(path), base)
    for line in git('diff', '--unified=0', base, '--', '*.py', '*.yaml').splitlines():
        if line.startswith('+') and re.search(r'/(?:home|Users|proj/workarea)/[^/\s]+/', line):
            sys.exit(f'Machine-specific path: {line}')


if __name__ == '__main__':
    main(sys.argv[1])
