# ASAP7 6T bitcell sizing (FreePDK45 → ASAP7 transfer, stage 1)

Stage 1 of the ASAP7 transfer chooses the fin counts and threshold flavour of
the 6T cell. The later stages are the cell layout, the read/write periphery and
TIME_CONTROL. The result is a DC characterization only. No layout, array
waveform or yield claim follows from it.

**Baseline:** the **122** cell with SRAM-Vt devices: PU `pmos_sram` 1 fin,
PG `nmos_sram` 2 fins, PD `nmos_sram` 2 fins, L = 20 nm (the only drawn gate
length, DRM GATE.W.1). It runs at 0.7 V nominal and is sized for 0.63–0.77 V and
−40 to 125 °C without read or write assist. The user chose it from the table
below on 2026-11-22. ASAP7's published xACT runset also names an
`sram_cell_6t_122` cell.

In netlists a device is written `nmos_sram w=54n l=20n nfin=2`. This is the
PDK CDL convention: W = 27 nm × nfin, and BSIM-CMG uses `nfin`. Any width an
ASAP7 YAML stores must therefore be an integer multiple of 27 nm.

## Method

- **Solver and models:** FineSim V-2023.12-SP1, DC sweeps. The models are
  ASAP7 r1p7 BSIM-CMG cards `7nm_{TT,FF,SS}_160803.pm`; FineSim per-fin Idsat
  reproduces the paper's tables (nmos_sram 28.6 µA, pmos_sram 26.9 µA at
  0.7 V). FS and SF are **synthetic**: the n cards of FF (SS) combined with the
  p cards of SS (FF). The PDK has no skewed corners.
- **PVT grid:** 5 corners × {−40, 25, 125} °C × {0.63, 0.70, 0.77} V.
- **Candidates:** fins PU:PG:PD ∈ {111, 112, 113, 122, 123, 124, 134} ×
  PU Vt × NMOS Vt ∈ {sram, rvt, lvt}. PG and PD share one diffusion, so they
  share a Vt flavour.
- **Hold and read SNM:** the largest square in each butterfly lobe, from
  half-cell VTCs in 45°-rotated coordinates. Hold uses WL = 0, BL = VDD; read
  uses WL = BL = VDD. The smaller lobe is reported.
- **BL write trip:** the cell stores 1 with WL = BLB = VDD. BL is swept down in
  0.19–0.26 mV steps, and the trip is the BL voltage at which Q falls below
  VDD/2. A higher trip is an easier write; a trip below 0 V means BL at VSS
  does not write.
- **Read current and leakage:** read current is I(BL) with WL = BL = BLB = VDD
  and Q = 0. Leakage is the total current in hold.
- **Mismatch (first order):** each device is weakened by 10 mV through a
  series gate offset, one device at a time. Each device has
  σ = σ1/√nfin, and σ_metric = √Σ(∂m/∂Vt_i · σ_i)². **σ1 = 30 mV per fin is an
  assumption** because the ASAP7 cards carry no statistical parameters.
  μ/σ scales as 1/σ1, so 40 mV per fin would turn 6σ into 4.5σ.
  - Read and hold use the lobe of the perturbed VTCs.
  - Write uses the BL trip, with **one bistable cell per deck**.
- **Area:** a fin-count formula, not a drawn layout: 2 CPP (108 nm) ×
  (2·max(PG,PD) + 2·PU + 4) × 27 nm.
- **Reference:** the same harness run on the FreePDK45/PTM YAML default cell
  gives hold SNM 0.3479 V at TT/1.0 V, matching the recorded Xyce value
  0.34791 V.

### Traps found

- **Non-converged steps:** FineSim writes `nan` for every trace at a
  non-converged DC step. Those steps are dropped, and the drop count is
  recorded per row.
- **Disturbed bistable cells:** when one cell of a multi-cell deck flips, the
  DC solver restarts, which disturbs the other bistable cells in the same deck.
  Multi-cell trips were off by up to 48 mV; single-cell decks agree with each
  other within 3.5–8 mV. The CSV keeps the multi-cell trips and WL margins only
  as labelled `*_multicell` columns.
- **Write-butterfly σ is unusable:** the narrowest-gap write SNM often sits at
  the end of the curve overlap. There a 10 mV shift moves it by exactly δ/2 for
  every device, a geometric artifact. Its σ was therefore not used, and the CSV omits it.

## Results (SRAM-Vt rows; worst over the whole grid)

μ/σ is computed at σ1 = 30 mV. "Real" is the worst case over TT/FF/SS only.
Write μ/σ is evaluated at the write-worst points (SF/−40 °C/0.63 V and its
neighbours; SS/−40 °C/0.63 V for "real").

| Cell | Area µm² | Hold SNM min V | Read SNM TT / min V | BL trip TT / min V | Read μ/σ all / real | Write μ/σ all / real | Iread TT / min µA | Leak max pA |
|---|---|---|---|---|---|---|---|---|
| 111 | 0.0233 | 0.250 | 0.156 / 0.127 | 0.201 / 0.106 | 5.4 / 5.8 | **2.5** / – | 15.3 / 8.2 | 973 |
| 112 | 0.0292 | 0.257 | 0.182 / 0.147 | 0.169 / 0.076 | 8.2 / 8.6 | **1.9** / – | 20.4 / 11.0 | 1100 |
| **122** | **0.0292** | 0.257 | 0.149 / 0.116 | 0.249 / 0.152 | 6.7 / 7.3 | 5.7 / 7.1 | 30.6 / 16.4 | 1245 |
| 123 | 0.0350 | 0.257 | 0.164 / 0.128 | 0.237 / 0.141 | 8.8 / 9.3 | 5.3 / 6.9 | 36.8 / 19.8 | 1371 |
| 134 | 0.0408 | 0.255 | 0.155 / 0.118 | 0.263 / 0.165 | 9.3 / 9.9 | 7.7 / 9.4 | 52.6 / 28.3 | 1643 |

- **Where the worst cases fall:** the read worst case sits at FS/125 °C (0.63–0.77 V)
  (FF/125 °C on real corners). The write worst case sits at SF/−40 °C/0.63 V
  (SS/−40 °C on real corners).
- **111 and 112:** they fail write without assist, which the ASAP7 paper also
  notes.
- **Why 122:** it is the densest cell that clears 6σ read and write on every
  real corner. It falls short only at the synthetic SF/−40 °C/0.63 V point
  (5.7σ write).
- **123 and 134:** 123 trades write for read at +20 % area. 134 clears
  everywhere at +40 % area.
- **Mixed Vt:** RVT or LVT NMOS raises nominal write and read current. It costs
  read SNM and 5–50× leakage, and was not chosen; the full table is in the CSV.
- **Against the 45 nm baseline:** the 45 nm cell's TT read SNM is 17 % of VDD
  (0.173 V at 1.0 V). The 122 cell's is 21 % of VDD.

## Limits

- **Mismatch is not Monte Carlo.** The numbers are first-order and
  one-at-a-time, with an assumed σ1. Monte Carlo is not ported to ASAP7: the
  compiler's per-device `vth0/u0/voff` cards are BSIM4-only.
- **Corners:** the FS/SF corners are synthetic.
- **DC only:** dynamic read/write and BL loading are checked at array level in
  later stages.
- **Area:** an estimate until the layout of stage 2 exists.

## Evidence

- **Data:** [ASAP7_BITCELL_SIZING.csv](../../data/ASAP7_BITCELL_SIZING.csv)
  has one row per candidate (63).
- **Provenance:** [ASAP7_BITCELL_SIZING.json](../../data/ASAP7_BITCELL_SIZING.json)
  holds the decision, solver, model hashes, PVT grid, mismatch assumptions,
  the 270 single-cell trips, the write sensitivities and the commands.
- **Scripts:** the local harness is `dev/asap7/bitcell_{char,sens,bltrip,report}.py`,
  with hashes in the JSON. Decks and PSF results live under the ignored
  `outputs/asap7/bitcell/`.
