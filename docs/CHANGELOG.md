# FreePDK45 timing update

The [qualified clocks](data/FAKERAM_CLOCKS_V2_3_2.json) replace the [eight earlier records](data/FAKERAM_CLOCKS_V2_3_2_BASELINE.json). The 6T 32×32 mux8 idle checks pass at 7.15 ns. Separating the 10T mux8 returns on M7 reduced the far sense-enable peak during isolation recovery from 10.95% to 5.74% of VDD on the 32×64 fast mixed-access trace.

Wide control drivers now tap both drain rails. Unsplit wide 6T banks reinforce the isolation line on M6. Longer precharge-off guards target decoder setup at 10T 512×32 and precharge settling at 6T 32×256.

One extra track between logic cells let both 64×64 mux8 controllers route. The 6T 256×32 mux8 and 64×256 mux4 controllers use wider frames to avoid repeated routing conflicts. An extra 0.5 µm cleared a write-enable antenna violation at 10T 64×256 mux4. Precharge supply stitching now merges M3 pads once per span.

Each exported GDS uses private cell names. Previously, importing two macros could merge unrelated banks and decoders.

Clock review now checks the full case list, selected rows and decoder windows. It derives cycle and read bounds from active accesses. The release packager checks all three Liberty corners and preserves the previous archive if any file fails validation.

The standalone write-driver screen now solves the initial DC operating point and checks every inhibited bitline sample. Skipping that solve pulsed the internal enable with both write and select low on 6T 64×32 mux4.

## Earlier verification

The [OpenSRAM comparison](OPENSRAM_REVIEW.md) led to Calibre coverage checks, array continuity tests and standalone peripheral screens. Refingering can change the raw device counts. The layout and schematic must each match their own count before LVS reduction.

FineSim runs nominal transients. Sampling and SNM retain Xyce. Local RC defaults on with a fixed period. The [solver comparison](data/FINESIM_MODES_V2_3_2.json) found that faster SS screens could predict recovery 46–62 ps early or fail to converge. Clock qualification uses spicexd.

The earlier eight macros passed the standard waveform screen in all 172 cases. The strict screen flagged 23 cases. The [verification record](data/SRAM_VERIFICATION_V2_3_2.json) also covers the historical 28,224-model sweep, extracted load limits and eight failed high-load trials.
