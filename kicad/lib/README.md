# lib — the `switchboard` library

Parts not in KiCad's stock libraries, shared by every project here.

- `switchboard.kicad_sym` — symbols: HCPL-3700, SP721, XFMR_TY-311P, NME2412SC,
  Olimex_ESP32-POE-ISO, B66208B1110T001, RLB1314-222KL, AK4619VN.
- `switchboard.pretty/` — footprints, one `.kicad_mod` each. `PMOD_2x06_P2.54mm_Vertical`
  is KiCad's 2×6 header with its pads numbered as a PMOD's: 1–6 in one row, 7–12 in the other.
  `R_Axial_P10.16mm_Socket_MillMax0667` is KiCad's DIN0207 axial resistor with 1.45mm holes
  for two Mill-Max 0667 pin receptacles, so the resistor plugs in and can be changed.
  `db25` is the line boards' right-angle female DB25 (NorComp 182-025-213R561);
  `db25_male` is the same holes with the pads numbered for a plug, pins 1–13 and 14–25
  each reversed, since a plug's pin 1 is at the other end of its row.

A downloaded symbol is imported into `switchboard.kicad_sym` and its file deleted;
nothing else here is loaded.

Symbol and footprint choices, and which are verified, are in `kicad_library_plan.xlsx`
(in `~/s/game/`).
