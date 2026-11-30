# codec2 — two-channel codec prototype

One AK4619VN on Tiliqua's ex0 PMOD port, with two line channels: the operator tap
and a station strip, on board 3. `codec2.kicad_sch` is the root: J1 (PMOD), J5 (logic
analyser), the codec and its supplies, the 5V bench-supply input. `channel.kicad_sch` is
one channel, placed twice: parts Rn01, Cn01 and so on, n the channel; U3/J3 for
channel 1, U4/J4 for channel 2.

Written to `docs/codec_board.md`. Schematic only; the PCB is not laid out. Not built.

Drawn by a script on 2026-11-29 and checked with ERC and against the document's
netlist; from here on it is edited in KiCad like the others. Each SMD part carries
its JLCPCB number in an `LCSC` field.
