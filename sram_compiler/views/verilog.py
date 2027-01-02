"""FakeRAM2.0-format Verilog views of an OpenYield macro (V2.3.1).

``<name>.v`` keeps FakeRAM2.0's module shape (ports rd_out, addr_in, we_in,
wd_in, clk, ce_in; BITS / WORD_DEPTH / ADDR_WIDTH parameters; X-corruption
on unknown controls; a specify block with the clk->rd_out arc and
setup/hold checks) but describes this macro's behaviour: a read latches
mem[addr_in] into rd_out, which then holds through writes and deselected
cycles until the next read (FakeRAM's model updates rd_out on every enabled
cycle and drives X when deselected). Word ``w`` of row ``r`` and column bit
``c`` is ``addr_in = {r, c}``: the low log2(N) bits select the N:1 mux input.
``<name>.bb.v`` is the port-only blackbox.
"""
from __future__ import annotations

from pathlib import Path


def _header(name: str, bits: int, depth: int, addr_width: int, masked: bool) -> list[str]:
    controls = ['   ce_in,', '   wmask_in'] if masked else ['   ce_in']
    return [f'module {name}', '(', '   rd_out,', '   addr_in,', '   we_in,', '   wd_in,', '   clk,', *controls,
            ');', f'   parameter BITS = {bits};', f'   parameter WORD_DEPTH = {depth};',
            f'   parameter ADDR_WIDTH = {addr_width};', '   parameter corrupt_mem_on_X_p = 1;', '']


def write_verilog(output_dir: Path, name: str, bits: int, depth: int, addr_width: int,
                  *, write_size: int | None = None) -> tuple[Path, Path]:
    """Optional active-high write lanes are behavioral prototypes with separate module names."""
    if write_size is not None and (type(write_size) is not int or write_size <= 0 or bits % write_size):
        raise ValueError('Write lane size must be a positive divisor of the word width')
    masked = write_size is not None and write_size < bits
    write = ['            mem[addr_in] <= wd_in;']
    mask_check = []
    if masked:
        name += f'_wm{write_size}'
        lane = f'j*{write_size} +: {write_size}'
        write = [f'            for (j = 0; j < BITS/{write_size}; j = j + 1) begin',
                 "               if (wmask_in[j] === 1'b1)",
                 f'                  mem[addr_in][{lane}] <= wd_in[{lane}];',
                 "               else if (corrupt_mem_on_X_p && wmask_in[j] !== 1'b0)",
                 f"                  mem[addr_in][{lane}] <= {{{write_size}{{1'bx}}}};",
                 '            end']
        mask_check = ['      $setuphold (posedge clk, wmask_in,  0, 0, notifier);']
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    head = _header(name, bits, depth, addr_width, masked)
    ports = ['   output reg [BITS-1:0]    rd_out;', '   input  [ADDR_WIDTH-1:0]  addr_in;',
             '   input                    we_in;', '   input  [BITS-1:0]        wd_in;',
             '   input                    clk;', '   input                    ce_in;', '']
    if masked:
        ports.insert(-1, f'   input  [BITS/{write_size}-1:0] wmask_in;')
    body = ['   reg    [BITS-1:0]        mem [0:WORD_DEPTH-1];', '', '   integer j;', '',
            '   always @(posedge clk)', '   begin', '      if (ce_in)', '      begin',
            "         if (corrupt_mem_on_X_p &&",
            "             ((^we_in === 1'bx) || (^addr_in === 1'bx))",
            '            )', '         begin',
            '            // WEN or ADDR is unknown, so corrupt entire array (using unsynthesizeable for loop)',
            '            for (j = 0; j < WORD_DEPTH; j = j + 1)', "               mem[j] <= {BITS{1'bx}};",
            f'            $display("warning: ce_in=1, we_in is %b, addr_in = %x in {name}", we_in, addr_in);',
            "            rd_out <= {BITS{1'bx}};", '         end', '         else if (we_in)', '         begin',
            '            // write: rd_out holds the last read word', *write,
            '         end', '         else', '         begin', '            // read', '            rd_out <= mem[addr_in];',
            '         end', '      end', "      else if (corrupt_mem_on_X_p && (^ce_in === 1'bx))", '      begin',
            '         for (j = 0; j < WORD_DEPTH; j = j + 1)', "            mem[j] <= {BITS{1'bx}};", "         rd_out <= {BITS{1'bx}};",
            '      end', '      // deselected: memory and rd_out hold', '   end', '',
            '   // Timing check placeholders (will be replaced during SDF back-annotation)', '   reg notifier;',
            '   specify', '      // Delay from clk to rd_out', '      (posedge clk *> (rd_out : rd_out)) = (0, 0);', '',
            '      // Timing checks', '      $width     (posedge clk,            0, 0, notifier);',
            '      $width     (negedge clk,            0, 0, notifier);',
            '      $period    (posedge clk,            0,    notifier);',
            '      $setuphold (posedge clk, we_in,     0, 0, notifier);',
            '      $setuphold (posedge clk, ce_in,     0, 0, notifier);',
            '      $setuphold (posedge clk, addr_in,   0, 0, notifier);',
            '      $setuphold (posedge clk, wd_in,     0, 0, notifier);', *mask_check, '   endspecify', '', 'endmodule', '']
    model = output_dir / f'{name}.v'
    model.write_text('\n'.join(head + ports + body))
    blackbox = output_dir / f'{name}.bb.v'
    blackbox.write_text('\n'.join(head + ports + ['endmodule', '']))
    return model, blackbox
