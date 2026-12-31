"""FakeRAM2.0-format Liberty view of a complete OpenYield macro (V2.3.1).

The file keeps FakeRAM2.0's structure (``utils/create_lib.py``): one library
per macro and operating point; the lookup templates
``<name>_mem_out_delay_template`` (input transition x output load),
``<name>_mem_out_slew_template`` (load), ``<name>_constraint_template``
(related x constrained transition) and the two energy templates; the
``<name>_DATA`` / ``<name>_ADDRESS`` bus types and ``memory()`` group; pins
``clk`` (clock, ``min_period``), ``rd_out`` (``rising_edge`` clk->Q),
``we_in``, ``ce_in``, ``addr_in`` and ``wd_in`` (``setup_rising`` /
``hold_rising``), per-pin ``internal_power`` and ``cell_leakage_power``.
FakeRAM fills every table with one constant; here each entry is the
characterized value at that slew and load (``characterize.py``), and the
clock pin carries separate read, write and deselected energies. Units are
FakeRAM's: ns, V, uA, uW, pF; energies in pJ.
"""
from __future__ import annotations

import datetime
from pathlib import Path
from typing import Sequence


def _row(values: Sequence[float]) -> str:
    return ', '.join(f'{v:.6f}' for v in values)


def _table(kind: str, template: str, index_1, index_2=None, values=None, indent='            ') -> list[str]:
    lines = [f'{indent}{kind}({template}) {{', f'{indent}    index_1 ("{_row(index_1)}");']
    if index_2 is None:
        lines.append(f'{indent}    values ("{_row(values)}");')
    else:
        lines.append(f'{indent}    index_2 ("{_row(index_2)}");')
        rows = [f'{indent}      "{_row(r)}"' for r in values]
        lines.append(f'{indent}    values ( \\')
        lines += [r + (', \\' if i < len(rows) - 1 else ' \\') for i, r in enumerate(rows)]
        lines.append(f'{indent}    );')
    lines.append(f'{indent}}}')
    return lines


def write_lib(output: Path, view: dict) -> Path:
    """Write one Liberty file.

    ``view`` keys: name, depth, width, addr_width, area_um2, pvt (name,
    process, voltage, temperature), slews_ns, loads_pf, clk (capacitance_pf,
    min_period_ns, energy_read_pj, energy_write_pj, energy_idle_pj),
    rd_out (cell_rise, cell_fall: [slew][load] ns; rise_transition,
    fall_transition: [load] ns; max_capacitance_pf), inputs: pin ->
    (capacitance_pf, setup_rise, setup_fall, hold_rise, hold_fall: [clk
    slew][pin slew] ns, energy_pj), leakage_uw, comment.
    """
    name = view['name']
    pvt = view['pvt']
    slews, loads = view['slews_ns'], view['loads_pf']
    now = datetime.datetime.utcnow()
    oc = pvt['name']
    L = [f'library({name}) {{', '    technology (cmos);', '    delay_model : table_lookup;',
         '    revision : 1.0;', f'    date : "{now:%Y-%m-%d %H:%M:%SZ}";',
         f'    comment : "SRAM {view.get("comment", "")}";',
         '    time_unit : "1ns";', '    voltage_unit : "1V";', '    current_unit : "1uA";',
         '    leakage_power_unit : "1uW";', f'    nom_process : {pvt["process"]:.1f};',
         f'    nom_temperature : {pvt["temperature"]:.3f};', f'    nom_voltage : {pvt["voltage"]:.3f};',
         '    capacitive_load_unit (1,pf);', '', '    pulling_resistance_unit : "1kohm";', '',
         '    char_config () {', '        internal_power_calculation : include_switching;', '    }',
         f'    operating_conditions({oc}) {{', f'        process : {pvt["process"]:.1f};',
         f'        temperature : {pvt["temperature"]:.3f};', f'        voltage : {pvt["voltage"]:.3f};',
         '        tree_type : balanced_tree;', '    }', '',
         '    /* default attributes */', '    default_cell_leakage_power : 0;', '    default_fanout_load : 1;',
         '    default_inout_pin_cap : 0.0;', '    default_input_pin_cap : 0.0;',
         '    default_output_pin_cap : 0.0;', f'    default_max_transition : {max(slews):.3f};', '',
         f'    default_operating_conditions : {oc};', '    default_leakage_power_density : 0.0;', '',
         '    /* additional header data */', '    slew_derate_from_library : 1.000;',
         '    slew_lower_threshold_pct_fall : 20.000;', '    slew_upper_threshold_pct_fall : 80.000;',
         '    slew_lower_threshold_pct_rise : 20.000;', '    slew_upper_threshold_pct_rise : 80.000;',
         '    input_threshold_pct_fall : 50.000;', '    input_threshold_pct_rise : 50.000;',
         '    output_threshold_pct_fall : 50.000;', '    output_threshold_pct_rise : 50.000;', '']
    slew_index = _row(slews)
    load_index = _row(loads)
    L += [f'    lu_table_template({name}_mem_out_delay_template) {{', '        variable_1 : input_net_transition;',
          '        variable_2 : total_output_net_capacitance;', f'            index_1 ("{slew_index}");',
          f'            index_2 ("{load_index}");', '    }',
          f'    lu_table_template({name}_mem_out_slew_template) {{', '        variable_1 : total_output_net_capacitance;',
          f'            index_1 ("{load_index}");', '    }',
          f'    lu_table_template({name}_constraint_template) {{', '        variable_1 : related_pin_transition;',
          '        variable_2 : constrained_pin_transition;', f'            index_1 ("{slew_index}");',
          f'            index_2 ("{slew_index}");', '    }',
          f'    power_lut_template({name}_energy_template_clkslew) {{', '        variable_1 : input_transition_time;',
          f'            index_1 ("{slew_index}");', '    }',
          f'    power_lut_template({name}_energy_template_sigslew) {{', '        variable_1 : input_transition_time;',
          f'            index_1 ("{slew_index}");', '    }',
          '    library_features(report_delay_calculation);']
    for type_name, bits in (('DATA', view['width']), ('ADDRESS', view['addr_width'])):
        L += [f'    type ({name}_{type_name}) {{', '        base_type : array ;', '        data_type : bit ;',
              f'        bit_width : {bits};', f'        bit_from : {bits - 1};', '        bit_to : 0 ;',
              '        downto : true ;', '    }']
    L += [f'cell({name}) {{', f'    area : {view["area_um2"]:.3f};', '    interface_timing : true;',
          '    memory() {', '        type : ram;', f'        address_width : {view["addr_width"]};',
          f'        word_width : {view["width"]};', '    }']
    clk = view['clk']
    L += ['    pin(clk)   {', '        direction : input;', f'        capacitance : {clk["capacitance_pf"]:.6f};',
          '        clock : true;', f'        min_period           : {clk["min_period_ns"]:.3f} ;']
    for when, key in (('(ce_in & !we_in)', 'energy_read_pj'), ('(ce_in & we_in)', 'energy_write_pj'),
                      ('(!ce_in)', 'energy_idle_pj')):
        L += ['        internal_power(){', f'            when : "{when}";']
        L += _table('rise_power', f'{name}_energy_template_clkslew', slews, values=[clk[key]] * len(slews))
        L += _table('fall_power', f'{name}_energy_template_clkslew', slews, values=[0.] * len(slews))
        L.append('        }')
    L += ['    }', '']
    out = view['rd_out']
    L += ['    bus(rd_out)   {', f'        bus_type : {name}_DATA;', '        direction : output;',
          f'        max_capacitance : {out["max_capacitance_pf"]:.6f};', '        memory_read() {',
          '            address : addr_in;',
          '        }', '        timing() {', '            related_pin : "clk" ;',
          '            timing_type : rising_edge;', '            timing_sense : non_unate;']
    L += _table('cell_rise', f'{name}_mem_out_delay_template', slews, loads, out['cell_rise'])
    L += _table('cell_fall', f'{name}_mem_out_delay_template', slews, loads, out['cell_fall'])
    L += _table('rise_transition', f'{name}_mem_out_slew_template', loads, values=out['rise_transition'])
    L += _table('fall_transition', f'{name}_mem_out_slew_template', loads, values=out['fall_transition'])
    L += ['        }', '    }']
    groups = (('we_in', 'pin', None), ('ce_in', 'pin', None),
              ('addr_in', 'bus', f'{name}_ADDRESS'), ('wd_in', 'bus', f'{name}_DATA'))
    for pin, kind, bus_type in groups:
        data = view['inputs'][pin]
        L.append(f'    {kind}({pin})   {{')
        if bus_type:
            L.append(f'        bus_type : {bus_type};')
        if pin == 'wd_in':
            L += ['        memory_write() {', '            address : addr_in;', '            clocked_on : "clk";',
                  '            enable : "ce_in & we_in";',
                  '        }']
        L += ['        direction : input;', f'        capacitance : {data["capacitance_pf"]:.6f};']
        for timing_type, rise, fall in (('setup_rising', 'setup_rise', 'setup_fall'),
                                        ('hold_rising', 'hold_rise', 'hold_fall')):
            L += ['        timing() {', '            related_pin : clk;', f'            timing_type : {timing_type} ;']
            L += _table('rise_constraint', f'{name}_constraint_template', slews, slews, data[rise])
            L += _table('fall_constraint', f'{name}_constraint_template', slews, slews, data[fall])
            L.append('        }')
        L += ['        internal_power(){']
        L += _table('rise_power', f'{name}_energy_template_sigslew', slews, values=[data['energy_pj']] * len(slews))
        L += _table('fall_power', f'{name}_energy_template_sigslew', slews, values=[data['energy_pj']] * len(slews))
        L += ['        }', '    }']
    L += [f'    cell_leakage_power : {view["leakage_uw"]:.3f};', '}', '', '}', '']
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n'.join(L))
    return output
