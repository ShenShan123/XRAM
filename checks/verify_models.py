"""Run the generated Verilog and independently check its interface and retained data."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from sram_compiler.layout.freepdk45.views import macro_name
from sram_compiler.views.verilog import write_verilog


def configurations() -> list[tuple[str, int, int, int]]:
    """Physical rows and columns, before the column mux reshapes the words."""
    sizes = (32, 64, 128, 256, 512)
    return [(cell, rows, cols, mux) for rows in sizes for cols in sizes
            for cell in ('6T', '10T') for mux in (2, 4, 8)]


def bench(name: str, depth: int, width: int) -> str:
    return f"""
module test_{name};
  localparam W={width}, D={depth}, A=$clog2(D);
  reg clk=0, ce, we;
  reg [A-1:0] addr;
  reg [W-1:0] data, held, pattern;
  wire [W-1:0] q;
  {name} dut(q, addr, we, data, clk, ce);
  task cycle(input c, w, input [A-1:0] a, input [W-1:0] d);
    begin
      ce=c; we=w; addr=a; data=d; #1;
      if (q !== held) $fatal(1, "%m asynchronous output change");
      clk=1; #1; clk=0;
    end
  endtask
  integer i, shift;
  initial begin
    if (dut.BITS!=W || dut.WORD_DEPTH!=D || dut.ADDR_WIDTH!=A)
      $fatal(1, "%m geometry mismatch");
    // Narrow words need multiple passes to distinguish every pair of addresses.
    for (shift=0; shift<A; shift=shift+W) begin
      for (i=0; i<D; i=i+1) begin
        cycle(1,1,i,(i >> shift) ^ {{W/2{{2'b10}}}});
        if (q !== held) $fatal(1, "%m write changed output");
      end
      for (i=D-1; i>=0; i=i-1) begin
        pattern=(i >> shift) ^ {{W/2{{2'b10}}}};
        cycle(0,1,i,~pattern);
        if (q !== held) $fatal(1, "%m deselect changed output");
        cycle(1,0,i,'x);
        if (q !== pattern) $fatal(1, "%m addr %d read %h wanted %h",i,q,pattern);
        held=pattern;
        cycle(1,1,i,~pattern);
        if (q !== held) $fatal(1, "%m overwrite changed output");
      end
      for (i=0; i<D; i=i+1) begin
        pattern=(i >> shift) ^ {{W/2{{2'b10}}}};
        cycle(1,0,i,'x);
        held=~pattern;
        if (q !== held) $fatal(1, "%m overwrite or alias at %d",i);
      end
    end
    cycle(0,'x,'x,'x);
    if (q !== held) $fatal(1, "%m idle corrupted output");
    cycle(1'bz,1,0,0);
    if (q !== {{W{{1'bx}}}}) $fatal(1, "%m floating chip enable");
    held='x;
    cycle(1,0,D-1,0);
    if (q !== held) $fatal(1, "%m stale data after unknown control");
    $display("PASS {name}");
  end
endmodule
"""


def verify(directory: Path, macros: list[tuple[str, int, int]]) -> None:
    (directory / 'tb.sv').write_text(''.join(bench(*item) for item in macros))
    names = [name for name, _, _ in macros]
    subprocess.run(['iverilog', '-g2005', '-tnull', *(f'{n}.bb.v' for n in names)],
                   cwd=directory, check=True)
    subprocess.run(['iverilog', '-g2012', '-gspecify', '-o', 'sim', 'tb.sv', *(f'{n}.v' for n in names)],
                   cwd=directory, check=True)
    result = subprocess.run(['vvp', 'sim'], cwd=directory, stdout=subprocess.PIPE, text=True, check=True)
    if sorted(result.stdout.splitlines()) != sorted('PASS ' + n for n in names):
        raise RuntimeError(result.stdout)


def run_batch(configs: list[tuple[str, int, int, int]]) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        macros = []
        for cell, rows, cols, mux in configs:
            name = macro_name(cell, rows, cols, mux)
            depth, width = rows * mux, cols // mux
            write_verilog(Path(tmp), name, width, depth, (depth - 1).bit_length())
            macros.append((name, depth, width))
        verify(Path(tmp), macros)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--diagnostics', action='store_true',
                        help='all 6T/10T and mux combinations on the 32..512 power-of-two grid')
    if parser.parse_args().diagnostics:
        configs = configurations()
    else:
        receipts = Path(__file__).resolve().parents[1] / 'docs/data/FAKERAM_CLOCKS_V2_3_2.json'
        entries = json.loads(receipts.read_text())['entries']
        configs = [(e['cell'], *map(int, e['shape'].split('x')), e['mux_ratio']) for e in entries]
    run_batch(configs)
    print(f'{len(configs)} generated SRAM models passed')


if __name__ == '__main__':
    main()
