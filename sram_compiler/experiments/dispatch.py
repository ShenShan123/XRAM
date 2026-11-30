"""Route simulation, equivalent and layout commands through main_sram.py."""
from __future__ import annotations

import argparse
import importlib
import sys
from typing import Sequence

from sram_compiler.version import VERSION


LAYOUT_ACTIONS = {
    'cells': 'cell_flow',
    'bank': 'bank',
    'array-10t': 'array_10t',
    'time-control': 'time_control',
    'compare-full': 'compare_full',
    'compare-snm': 'compare_snm',
    'verify-full': 'verify_full',
    'reduce-rc': 'reduce_rc',
    'split-rc': 'split_rc',
    'waveform-metrics': 'waveform_metrics',
    'driver-audit': 'driver_audit',
    'preview': 'preview',
    'views': 'views',
}


def call_module(module_name: str, argv: Sequence[str]) -> int:
    """Adapt existing argparse entrances while preserving the caller's argv."""
    previous = sys.argv
    try:
        sys.argv = ['main_sram.py', *argv]
        module = importlib.import_module(module_name)
        result = module.main()
        return result if isinstance(result, int) else 0
    finally:
        sys.argv = previous


def layout(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(prog='main_sram.py layout',
                                     description='FreePDK45 component, bank, TIME_CONTROL and RC tools.')
    parser.add_argument('action', choices=LAYOUT_ACTIONS)
    parser.add_argument('options', nargs=argparse.REMAINDER,
                        help='options for the selected tool; ACTION --help lists them')
    args = parser.parse_args(argv)
    return call_module(f'sram_compiler.layout.freepdk45.{LAYOUT_ACTIONS[args.action]}', args.options)


def main(argv: Sequence[str], *, simulation_defaults=None) -> int:
    """Simulation accepts an explicit subcommand or direct flags for scripting."""
    parser = argparse.ArgumentParser(prog='main_sram.py',
                                     description=f'XRAM {VERSION}: unified experiment entrance.')
    parser.add_argument('--version', action='version', version=VERSION)
    sub = parser.add_subparsers(dest='command')
    for command, help_text in (
        ('simulate', 'Generate or simulate 6T/10T transient and SNM decks (default).'),
        ('equivalent', 'Compare equivalent modes with the full transistor array.'),
        ('layout', 'Generate, extract, compare and analyze FreePDK45 layouts.'),
    ):
        sub.add_parser(command, add_help=False, help=help_text)
    values = list(argv)
    commands = set(sub.choices)
    if not values or (values[0].startswith('--') and values[0] not in ('--help', '--version')):
        values.insert(0, 'simulate')
    if values and values[0] in commands:
        command, forwarded = values[0], values[1:]
        if forwarded[:1] == ['--']:
            forwarded = forwarded[1:]
        if command == 'simulate':
            from . import simulation
            return simulation.main(forwarded, defaults=simulation_defaults)
        if command == 'layout':
            return layout(forwarded)
        return call_module('sram_compiler.experiments.equivalent', forwarded)
    parser.parse_args(values)
    return 0
