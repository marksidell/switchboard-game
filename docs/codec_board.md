**Switchboard Game**

**Two-Channel Codec Prototype Board**

*Rev 14. The changes in each revision are in §10.*

A small board with one AK4619VN codec and two line channels, each with a receive path and a transmit path. It plugs into Tiliqua's ex0 expansion port and connects to two strips of a station board: the operator tap and an ordinary station. It is the prototype of `audio_board.md` §5.7, built to test the audio board's analog front end (§5.3 there) on real strips before the 32-channel board is laid out. This document is the design; the schematic and the PCB are in `kicad/codec2/` (§9). Nothing here has been built. Part numbers are JLCPCB's (LCSC) as listed on 2026-11-29 and checked again on 2026-12-02, all in stock.

# 1. What the Board Does

- **Codec.** One AK4619VN, the FPGA's clock slave, configured over I²C. Two of its four ADC inputs and two of its four DAC outputs are used. The other two of each are left unconnected, as the datasheet allows for unused pins (§5.3 there).
- **Digital side.** A PMOD connector with eurorack-pmod's pinout, so Tiliqua's existing gateware finds the codec where it expects one (§2.1).
- **Line side.** Two channels on 5-pin headers, each a receive pair and a transmit pair. The default stuffing suits the station boards as they are, with no rework (§2.2). The same board, restuffed, tests the one-pair wiring of `audio_board.md` §5.2.
- **Supplies.** Its own 5V from a bench supply for the output drivers, and a low-noise 3.3V regulator for the codec's analog supply. The PMOD's 3.3V powers only the codec's digital interface (§3.1).

# 2. Connections

## 2.1 J1, the PMOD Connector

A 2×6 pin header, 2.54mm, male and vertical, cabled to Tiliqua's ex0 with a PMOD extension ribbon. The TLQ-EXPANDER ships with a male-to-female one; check the gender of ex0 when the Tiliqua arrives and buy a cable to match. Pin numbers are the PMOD standard: 1–6 on the top row, 7–12 below, 5 and 11 ground, 6 and 12 3.3V. KiCad's own 2×6 header footprint numbers its pads the other way, 1 and 2 across the rows, so J1 uses `switchboard:PMOD_2x06_P2.54mm_Vertical`, the same header with its pads numbered as PMOD's.

**The board as built has J1's rows swapped.** Through a straight PMOD cable, male to female with pin 1 marked at both ends, ex0's pin 1 meets J1's pin 7, 2 meets 8, and so on: no orientation of the plug puts them right, since turning it end for end also reverses each row. Found 2026-12-25 at bring-up, step 3 of §7: PDN read LRCK's 1.6V and SCL read SDIN1's 0.4V on J5, the codec stayed in reset, and the FPGA's SDA input, wired to the codec's idle SDOUT1, read every byte as acknowledged. The swap also kept Tiliqua's USB2 from connecting while codec2 was on ex0 (`audio_board.md` §7, question 8). The fix on this board is the header moved to the underside, which mirrors it; with it moved, USB2 connects, the registers read back as written, and each channel's own transmit returns at −0.5dB with −85dB into the other. The library footprint is corrected; the PCB still has the old one (§9). The signals are from Tiliqua's `PMODProvider` (`tiliqua/periph/eurorack_pmod.py`):

| Pin | Signal | Direction | Codec pin |
|---|---|---|---|
| 1 | SDIN1 | FPGA → codec | 1 SDIN1 |
| 2 | SDOUT1 | codec → FPGA | 31 SDOUT1 |
| 3 | LRCK | FPGA → codec | 6 LRCK |
| 4 | BICK | FPGA → codec | 7 BICK |
| 5, 11 | GND | | |
| 6, 12 | +3.3V | from Tiliqua | 3 TVDD, the I²C pull-ups |
| 7 | SCL | FPGA → codec | 28 SCL/SCLK |
| 8 | SDA | both | 30 SDA/SO |
| 9 | PDN | FPGA → codec | 26 PDN |
| 10 | MCLK | FPGA → codec | 8 MCLK |

Tiliqua's documentation limits a PMOD's draw on its 3.3V to about 100mA. This board takes TVDD's 10–20mA and the pull-ups' 1.4mA.

## 2.2 J3 and J4, the Line Terminals

One 1×5 pin header per channel, 2.54mm, male and vertical: J3 for channel 1, J4 for channel 2.

| Pin | Name | Two-pair mode (default) | One-pair mode |
|---|---|---|---|
| 1 | RX+ | the strip's output, J104 hot | the secondary, hot |
| 2 | RX− | J104 cold | the secondary, cold |
| 3 | TX+ | the strip's input, J105 hot | wire link to pin 1 |
| 4 | TX− | J105 cold | wire link to pin 2 |
| 5 | G | the D-Sub ground pin, or nothing | nothing |

**Two-pair mode** connects to a station board exactly as the A32 does today: receive from J104, the strip's 1kΩ Rx08/Rx09 in series; transmit into J105, through the strip's Rx10/Rx11. The board's own series resistors are then 0Ω (§3.3, §3.4), and the network the codec sees is the A32's. **One-pair mode** is `audio_board.md` §5.2: the strip's Rx08/Rx09 linked, Rx10/Rx11 out, the secondary on one pair. The board's series resistors become 1kΩ 0.1%, and the two pairs are joined at the terminal.

For the prototype use board 3, two-pair mode, with TASCAM DB25 breakout cables on its J104 and J105 (`station_circuit.md` §7.6):

| Strip | Circuit | Channel | Hot | Cold | Ground |
|---|---|---|---|---|---|
| 7 | the operator tap, A32 channel 23 | 1 | 15 | 3 | 16 |
| 6 | station 22 | 2 | 4 | 17 | 5 |

The breakouts end in TRS plugs, one per strip. Each channel takes two TRS jacks, one for the J104 breakout's plug and one for the J105 breakout's, with wires from the jacks to the header:

| Header pin | Signal | Jack |
|---|---|---|
| 1 | RX+ | receive jack, tip: J104 breakout, plug 7 (J3) or 6 (J4) |
| 2 | RX− | receive jack, ring |
| 3 | TX+ | transmit jack, tip: J105 breakout, plug 7 (J3) or 6 (J4) |
| 4 | TX− | transmit jack, ring |
| 5 | G | both jacks' sleeves |

Twist each jack's tip and ring wires together to the header, and keep them short and away from the PMOD ribbon. Pin 5 goes nowhere on the board until Rn13 is fitted (§3.5).

This takes all of board 3 off the A32 while it lasts, so it is a bench test, not a game.

## 2.3 J2, Power

A 2-way screw terminal, 3.5mm pitch, for a bench supply: pin 1 +5V, pin 2 0V. Set the supply to 5.0V with its current limit at 100mA; the board draws about 40mA. Q1, a P-channel MOSFET in the positive lead, protects the board if the leads are reversed, with almost no drop (§3.1). Nothing protects it from too high a voltage: the regulator's absolute maximum is 6.5V.

Board ground is common with Tiliqua's through J1, and so with portland's through Tiliqua's USB. Leave the bench supply's output floating: do not link its 0V to its earth terminal, or the supply's mains earth and portland's close a loop through the board.

## 2.4 J5, the Logic Analyser Header

A 1×10 pin header for the AD3's flying leads: GND, MCLK, BICK, LRCK, SDIN1, SDOUT1, SCL, SDA, PDN, GND. It taps the J1 side of the series resistors (§3.2).

# 3. Circuit

## 3.1 Supplies

```text
J2-1 ── Q1 D→S ── FB1 ── +5V ── C3 10µ, C4 100n ── GND;  +5V to the op-amps, U2, R1, R5
Q1 gate ── GND
+5V ── U2 LP5907-3.3 (EN tied to IN; C5 1µ in, C6 1µ out) ── AVDD
AVDD ── C7 100n ── C8 10µ, at pin 18 ── GND
AVDD ── R6 0Ω ── VREFH (pin 21) ── C9 100n ── C10 10µ ── VREFL (pin 20) ── GND
J1 +3.3V ── FB2 ── TVDD (pin 3) ── C11 10µ ── C12 100n ── GND
AVDRV (pin 5) ── C13 2.2µ ── VSS2          LDO output, no other load
VCOM  (pin 17) ── C14 2.2µ ── VSS1         no other load
+5V ── R1 10k ── VBIAS ── R2 10k ── GND;  VBIAS ── C1 22µ ‖ C2 22µ ── GND
+5V ── R5 1k ── LED1 ── GND                power indicator
```

- **Q1**, an AO3401A, is the reverse-polarity protection. Connected the right way, its body diode conducts first, then its gate, held at ground, turns it fully on at about −5V V_GS: some 60mΩ, a few millivolts at 40mA. Reversed, the body diode is off and so is the channel. Its V_GS limit, ±12V, is above anything the board survives.
- **AVDD.** The LP5907 is a low-noise regulator, about 10µV RMS. AVDD draws 20–30mA. The datasheet's application circuit puts 0.1µF and 10µF on AVDD and on VREFH, with VREFH tied to AVDD and VREFL to analog ground (its §10, Figures 45 and 46). R6 is a 0Ω link so that a small resistor can be tried there if supply noise on VREFH shows.
- **TVDD** is the codec's digital interface and the input to its internal 1.2V LDO, 1.7–3.6V. It comes from Tiliqua's 3.3V, so the codec's logic levels match the FPGA's.
- **Grounds.** VSS1, VSS2, VREFL and the exposed pad all go to the one ground plane, as the datasheet requires ("VSS1 and VSS2 must be connected to the same analog ground plane"). Do not split the plane.
- **VBIAS**, 2.5V, is the drivers' midpoint. It feeds only op-amp inputs and the 100kΩ bias resistors, so a divider is enough and no buffer is needed. Its time constant, 5kΩ × 44µF ≈ 0.22s, is deliberately longer than the driver's Rn08·Cn05 of 47ms (§3.4), so the drivers follow it up at power-on without a differential step.

## 3.2 The Codec, U1

| Pin | Connection |
|---|---|
| 1 SDIN1 | J1-1 through R9 33Ω |
| 2 SDIN2 | GND (unused; the datasheet says connect to VSS2) |
| 6 LRCK, 7 BICK, 8 MCLK | J1-3, J1-4, J1-10 through R10, R11, R12, 33Ω |
| 26 PDN | J1-9; R7 10kΩ to GND holds the codec in power-down until the FPGA releases it, as the datasheet asks while the supplies ramp |
| 27 CAD/CSN | R8 10kΩ to GND: I²C, and the address Tiliqua's driver uses, 0x10 |
| 28 SCL, 30 SDA | J1-7, J1-8; R14, R15 4.7kΩ to the PMOD's 3.3V |
| 29 SI | GND: in I²C mode SI is held low |
| 31 SDOUT1 | J1-2 through R13 33Ω, placed at the codec |
| 32 SDOUT2 | not connected |
| 16/15 IN1P/IN1N | channel 1 receive (§3.3) |
| 14/13 IN2P/IN2N | channel 2 receive |
| 12, 11, 10, 9 | IN3, IN4: not connected |
| 22 AOUT1L | channel 1 transmit (§3.4) |
| 23 AOUT1R | channel 2 transmit |
| 24, 25 | AOUT2L, AOUT2R: not connected |

The 33Ω resistors on the clocks and SDIN1 sit near J1 and damp ringing on the ribbon; SDOUT1's sits at the codec, its source. Fit 33Ω; 0Ω is the fallback. Which TDM slot each input and output lands in is set by the gateware, not by this board.

## 3.3 Receive, per Channel

For channel n (1 or 2), both legs alike:

```text
RX+ ── Rn01 ──┬── Cn01 1µ ──┬── Rn04 220Ω ──┬── INnP
              │             Dn01 BAT54S     Cn03 1n C0G
            Rn03 (DNP)      (to AVDD, GND)  │
              │                             │
RX− ── Rn02 ──┴── Cn02 1µ ──┬── Rn05 220Ω ──┴── INnN
                            Dn02 BAT54S
```

- **Rn01, Rn02**: 0Ω in two-pair mode, where the strip's Rx08/Rx09 are the series resistors; 1kΩ 0.1% in one-pair mode, where they are these.
- **Rn03**, across the pair, is not fitted: an attenuator to try if a channel's own transmit clips its ADC (§4).
- **Cn01, Cn02** couple the pair to inputs the codec biases itself. The datasheet: "The operating common level of the analog input pins ... is the VCOM voltage", fed through 25kΩ inside the chip. 1µF into 25kΩ is a 6.4Hz corner. The secondary floats, Cn08/Cn09 blocking the driver's 2.5V, so in normal use the inputs would bias themselves through the winding without them. They are protection: DC put on the pair by mistake, a passive PoE injector (`audio_board.md` §5.2), a line transformer's insulation failing, a grounded instrument, reaches neither the clamps nor VCOM, which the datasheet says must not be loaded.
- **Dn01, Dn02**: a BAT54S on each pin node, from the node to AVDD and to ground. The analog inputs' absolute maximum is AVDD + 0.3V and −0.3V, at under 10mA. Schottky clamps conduct before the chip's own protection diodes do. In the ring overlap, about ±4.5V peak on the secondary (`station_circuit.md` §7.1), they pass about 1mA through the 2kΩ in series; that is harmless.
- **Rn04, Rn05**, 220Ω, keep clamp current out of the chip's own protection diodes. **Cn03**, 1nF C0G across the pins, is the RF filter: about 65kHz with the source resistance, so 0.1dB at 9kHz.
- **Gain** is the codec's input amplifier, −6 to +27dB in 3dB steps, set per channel by register. Channel 1, the tap, arrives about 15dB below its line (`station_circuit.md` §7.9.3) and wants gain. Channel 2 will run near 0dB.

## 3.4 Transmit, per Channel

One TLV9062 dual op-amp per channel, Un (U3 for channel 1, U4 for channel 2), on 5V:

```text
AOUTn ── Cn04 1µ ──┬── UnA (+)          UnA: non-inverting, gain 1 + Rn07/Rn08 = 1.51
                   Rn06 100k            UnA (−) ── Rn07 5.1k ‖ Cn06 100p ── UnA out
                   │                    UnA (−) ── Rn08 10k ── Cn05 4.7µ ── GND
                 VBIAS
UnA out ── Rn09 10k ── UnB (−)          UnB: inverting, gain −1
UnB (−) ── Rn10 10k ‖ Cn07 100p ── UnB out;  UnB (+) ── VBIAS

UnA out ── Rn11 ── Cn08 10µ ── TX+
UnB out ── Rn12 ── Cn09 10µ ── TX−
+5V ── Cn10 100n at Un pin 8
```

- **The gain**: 1.51 on one leg and −1.51 on the other, a differential gain of 3.02, +9.6dB. The DAC's full scale is the datasheet's 2.83Vpp, 1.0V RMS, at each output pin (§4). It becomes 3.05V RMS across the pair, +11.9dBu, measured. Each leg then swings 0.34–4.66V around VBIAS, just inside the TLV9062's rail-to-rail output on 5V. Every channel is built the same, at the tap's gain (`audio_board.md` §5.3); station channels are turned down in software.
- **Rn07 is through-hole**, an axial resistor on a 10.16mm pitch plugged into two Mill-Max 0667 pin receptacles, so its value can be changed by hand to try other gains. Use small-body resistors, Yageo MFR-12 or the like: their 0.45mm leads go in easily, where a standard ¼W lead, about 0.6mm, is at the receptacle's 0.64mm limit. It alone sets the gain: each leg is 1 + Rn07/10kΩ, and UnB copies UnA. 0Ω gives +6.0dB differential, 5.1kΩ +9.6dB, 10kΩ +12.0dB, 15kΩ +14.0dB. 5.1kΩ is about the most the 5V supply allows: above about 6kΩ a leg reaches its rails before the DAC reaches full scale. At 15kΩ, fitted from 2026-12-26 to 12-31, the driver clipped above about −4dBFS: THD −70dB at −6dBFS, −45dB at −3, −17dB at 0.
- **The DAC's load** is Rn06, 100kΩ, far above the 10kΩ minimum. Cn04 into it is a 1.6Hz corner.
- **Cn05** makes UnA's DC gain 1, so its output sits at VBIAS whatever the gain, and UnB follows. Rn08·Cn05 is a 3.4Hz corner.
- **Cn06, Cn07**, 100pF, roll the drivers off above about 300kHz.
- **Rn11, Rn12**: 0Ω in two-pair mode, where the strip's Rx10/Rx11 are the series resistors; 1kΩ 0.1% in one-pair mode.
- **Cn08, Cn09** block DC from the winding. The two legs sit at the same 2.5V, so without them only the op-amps' offset difference would drive DC, a few µA through 2kΩ. The capacitors keep it at zero if an op-amp fails to a rail: then 2.5mA would flow, enough to bias a small core. The two in series, 5µF, into at least 2.6kΩ is a 12Hz corner.
- **Muting.** At power-down the DAC outputs go to high impedance, each driver's input rests at VBIAS, and both legs sit at 2.5V, so the line hears nothing. At power-up VBIAS rises slowly enough that both legs move together (§3.1). Soft mute in the codec covers the clocks starting and stopping; the gateware holds it until they are stable (`audio_board.md` §5.3). Measured 2026-12-31 (`audio_board.md` §5.7, check 5): the line is quiet at every stop; the codec starting puts one click of 245mV on the pair, gone in about 10ms.

## 3.5 Line Ground, Rn13

Terminal pin 5, G, goes to board ground through Rn13, a 0Ω position left unfitted, like R105/R106 on the station board (`station_circuit.md` §7.6). Fit it, or 100Ω ‖ 10nF, only if ring clicks show in the captured audio.

# 4. Levels

At the codec's full scale, with the drivers' gain of 3.02 (Rn07 5.1kΩ). Measured on codec2, 2026-12-31, with AVDD at 3.3V: 3.05V RMS across TX±, so the DAC's full scale is 1.0V RMS at each pin. The ADC's is about 4.3V RMS across the pair, +14.8dBu, at −6dB input gain (§7 step 7).

| | Channel 1, the tap | Channel 2, a station |
|---|---|---|
| Wanted on the line | the operator tone, +1.6dBu at the driver, as at the A32 today | speech and pilot |
| Full scale at the driver | +11.9dBu | +11.9dBu |
| Headroom over the tone | 10.3dB | — |
| Own transmit at its ADC, at driver full scale | about +10.3dBu, −4.5dBFS: the secondary is lightly loaded, about 17kΩ | about −1dBu: the line's 600Ω loads the secondary |
| ADC full scale | +14.8dBu at −6dB input gain; +8.8dBu at 0dB | the same |

So channel 1 cannot clip its own ADC: with its DAC at full scale the ADC reads −4.5dBFS, in step with the DAC to 0.1dB all the way up. The operator tone goes out at −10.3dBFS. The datasheet's 2.83Vpp is per pin for both converters: the ADC's 5.66Vpp across the pair, 2.0V RMS, is +8.2dBu at 0dB gain, and measured within 0.6dB.

The levels recorded from 2026-12-26 to 12-31, Rev 8 to Rev 13, were 6dB low. They rested on one AD3 reading, taken over a capture in which the tone was on for about half the time (§7 step 7).

# 5. Layout

## 5.1 The Board

- **Four layers**, JLCPCB's standard 1.6mm stackup. 67.3 × 55.1mm, four M3 holes.

| Layer | Use |
|---|---|
| 1, top | parts and most routing |
| 2 | ground, solid and unbroken: every top-layer trace has its return path directly beneath it |
| 3 | ground, poured round the supply traces: +5V, +3.3VA (AVDD), +3V3 and VBIAS, each a trace rather than a pour |
| 4, bottom | crossings and what does not fit on the top; no pour: layer 3's ground lies 0.2mm above it |

  Layer 2 is the plane the codec's grounds go to (§3.1). No supply planes or pours: the supplies are small, about 40mA on +5V and 30mA on AVDD, a 0.5mm trace carries either, and each pin's fast current comes from its decoupling capacitors (§5.2). A supply's via to layer 3 is on the far side of the capacitors from the pin it feeds. Layers 2 and 3 are stitched by every ground via, including the decoupling capacitors' and the exposed pad's, with one beside each signal via, so a signal changing layers has its return path at hand, and a few more in the open areas. A trace on layer 4 never runs under the codec or the analog paths unless it must.
- **The 32-channel board** will need at least four layers; this one tries the same stackup.
- **Digital on one side, analog on the other.** J1, the series resistors, J5 and the I²C pull-ups on the digital side, nearest the codec's pins 1–8 and 26–32. The input networks, drivers and J3/J4 on the other side, nearest pins 9–25. MCLK, the fastest edge, takes the shortest route from J1 and no route past the analog side.
- **The exposed pad** to ground through a grid of vias.
- **U2, the AVDD regulator,** next to the codec's AVDD pin, so AVDD is a short, wide trace that nothing else shares.
- **Matched legs.** Route each channel's two legs alike, and place Rn01/Rn02, Rn04/Rn05, Cn01/Cn02, Dn01/Dn02 and Rn11/Rn12, Cn08/Cn09 as mirrored pairs.
- **Silkscreen** each mode's stuffing beside Rn01/Rn02 and Rn11/Rn12, and what fitting Rn03 and Rn13 means, so no one fits a missing part by assumption. Mark R107 and R207 "gain".

## 5.2 Capacitors

Every decoupling capacitor goes on the top, beside the pin it serves, with no via between them; its ground end takes its own via to the layer 2 ground at the pad. The loop from the pin through the capacitor to ground and back is what to keep small. Where a pin has two, the 100nF is nearest and the larger one just behind it.

| Capacitors | Where |
|---|---|
| C7 100n, C8 10µ | AVDD, pin 18 |
| C9 100n, C10 10µ | across VREFH, pin 21, and VREFL, pin 20: the two pins are adjacent, so the capacitors sit straight across them, and VREFL's via to the plane is at the pin |
| C14 2.2µ | VCOM, pin 17, to VSS1. The datasheet's most sensitive pin: nothing else on the VCOM trace, and no clock nearby |
| C13 2.2µ | AVDRV, pin 5, to VSS2 |
| C11 10µ, C12 100n | TVDD, pin 3, the 100nF nearest |
| C5 1µ, C6 1µ | U2's input and output pins, within a couple of millimetres |
| C3 10µ, C4 100n | +5V after FB1, at the input |
| Cn10 100n | Un pin 8, its ground via beside pin 4 |
| C1, C2 22µ | VBIAS at the R1/R2 divider; run VBIAS from there to the op-amps away from the clocks |

The signal-path capacitors are placed for the signal, not the supply:

- **Cn03, 1nF,** straight across INnP and INnN at the codec's pins, after Rn04/Rn05, both legs the same length.
- **Cn06 and Cn07, 100pF,** at the op-amp's own pins, inverting input to output, not at the far end of Rn07 or Rn10. The inverting input is the board's most sensitive node: keep R107/R207's receptacles beside UnA's pins 1 and 2, so that node stays a few millimetres long.
- **Cn04 and Rn06** at UnA's pin 3. The node they share with it is held only by Rn06's 100kΩ, so it is the one to keep short; the AOUT trace before Cn04 is driven by the DAC's output and can run longer, over unbroken ground and away from the digital side.
- **Cn01/Cn02, Cn05, Cn08/Cn09** in the flow of the signal; their placement is not critical beyond the matched pairs.

Keep ceramic capacitors, the 0805s above all, a few millimetres clear of the screw terminals, the M3 holes and the board edge. Tightening a screw flexes the board, and a flexed ceramic capacitor can crack and short.

# 6. Bill of Materials

JLCPCB assembles the SMD parts. The through-hole parts are hand-soldered: the connectors, J1 to J5, and the gain resistors' receptacles, four Mill-Max 0667 for R107 and R207 (§3.4). The schematic carries each SMD part's LCSC number as an `LCSC` field, for JLCPCB's BOM. "Basic" parts carry no JLCPCB setup fee; "extended" ones carry a small fee each.

| Ref | Value | Package | LCSC | Type | Stock 2026-11-29 |
|---|---|---|---|---|---|
| U1 | AK4619VN | QFN-32 5×5 | C3034747 | extended | 270 |
| U2 | LP5907MFX-3.3/NOPB (TI) | SOT-23-5 | C80670 | extended | 4,054 |
| U3, U4 | TLV9062IDR (TI) | SOIC-8 | C398355 | extended | 144,478 |
| D101, D102, D201, D202 | BAT54S,215 | SOT-23 | C47546 | extended | 244,687 |
| Q1 | AO3401A | SOT-23 | C15127 | basic | 803,190 |
| FB1, FB2 | BLM18PG221SN1D | 0603 | C80165 | extended | 154,527 |
| Rn01, Rn02, Rn11, Rn12 | 0Ω (two-pair) | 0603 | C21189 | basic | |
| | 1kΩ 0.1% (one-pair) | 0603 | C110776 | extended | 814,345 |
| R1, R2, R7, R8, Rn08, Rn09, Rn10 | 10kΩ 1% | 0603 | C25804 | basic | |
| Rn07 | 5.1kΩ 1%, axial, MFR-12 (the gain, §3.4) | THT, plugged in | hand-fitted | | |
| | Mill-Max 0667-0-15-15-30-27-10-0, two per Rn07 | 1.45mm hole | hand-fitted | | |
| R14, R15 | 4.7kΩ 1% | 0603 | C23162 | basic | |
| Rn06 | 100kΩ 1% | 0603 | C25803 | basic | |
| Rn04, Rn05 | 220Ω 1% | 0603 | C22962 | basic | |
| R9–R13 | 33Ω | 0603 | C23140 | basic | |
| R6 | 0Ω | 0603 | C21189 | basic | |
| R5 | 1kΩ 1% | 0603 | C21190 | basic | |
| Rn03, Rn13 | not fitted | 0603 | | | |
| C4, C7, C9, C12, Cn10 | 100nF X7R | 0603 | C14663 | basic | |
| C3, C8, C10, C11, Cn08, Cn09 | 10µF 25V X5R | 0805 | C15850 | basic | |
| C1, C2 | 22µF 25V X5R | 0805 | C45783 | basic | |
| C13, C14 | 2.2µF X5R | 0603 | C23630 | basic | |
| C5, C6, Cn01, Cn02, Cn04 | 1µF 25V X7R | 0603 | C29936 | extended | 2,694,717 |
| Cn05 | 4.7µF 25V X5R | 0805 | C1779 | basic | |
| Cn03 | 1nF 50V C0G | 0603 | C163508 | extended | 156,491 |
| Cn06, Cn07 | 100pF 50V C0G | 0603 | C14858 | basic | |
| LED1 | green, KT-0603G | 0603 | C12624 | extended | 133,225 |
| J1 | 2×6 header, 2.54mm, male, vertical | THT | hand-fitted | | |
| J2 | 2-way screw terminal, 3.5mm | THT | hand-fitted | | |
| J3, J4 | 1×5 pin header, 2.54mm, male, vertical | THT | hand-fitted | | |
| J5 | 1×10 header, 2.54mm | THT | hand-fitted | | |

The coupling capacitors in the signal path, Cn01, Cn02 and Cn04, are X7R ceramics. Little signal voltage appears across them at these impedances, so their voltage coefficient adds little distortion. Film capacitors are the upgrade if the measurements say otherwise.

# 7. Bring-Up and Test Plan

In order. Each step needs the one before it. Write down what each step finds, the numbers as measured, beside the step.

**On arrival.** The finish is OSP, which solders well for a few months, so fit the through-hole parts soon: J1 to J5, and the Mill-Max receptacles for R107 and R207 with 15kΩ in them.

1. **Power alone, no J1.** The bench supply at 5.0V, limit 100mA.
   - About 40mA drawn.
   - +5V after Q1 within a few millivolts of the supply.
   - AVDD 3.3V, VBIAS 2.5V, both legs of each driver at 2.5V.
2. **The PMOD cable, checked before it carries power.** A straight 2×6 PMOD cable, male at ex0 and female at J1, 15cm at most. Unkeyed headers let a socket go on turned 180°, which swaps pin 1 with pin 12 and puts 3.3V on a signal. With Tiliqua unpowered, meter J1 pin 6 to ex0's 3.3V and J1 pin 5 to its ground, and then the rows, which the power pins cannot show: ex0 pin 1 to J5's SDIN1 and ex0 pin 7 to J5's SCL (§2.1).
3. **On Tiliqua, J1 connected, before any gateware of ours.** TVDD 3.3V. Run a stock bitstream that does not use ex0; `xbeam-ex`, for one, expects expansion boards there.
4. **Clocks and I²C.** With a test bitstream:
   - MCLK 12.288MHz, BICK and LRCK 48kHz on J5.
   - The codec acknowledges at 0x10.
   - The registers read back as written (§8): ADC inputs differential, not eurorack-pmod's single-ended.
5. **Loopback through the FPGA.** Each input to its own output, no USB, checked with a signal generator and the AD3.
6. **USB.** The board's channels on portland as part of Tiliqua's USB sound card. The bench tools run against it by device name.
7. **Channel to channel, no station board.** In two-pair mode, wire J3's TX+ and TX− (pins 3, 4) to J4's RX+ and RX− (pins 1, 2), and J4's TX to J3's RX, plus to plus, in short twisted pairs.
   - **Level.** Driver full scale is +11.9dBu and the ADC's +14.8dBu at its lowest input gain, so with the input gain at −6dB nothing clips.
   - **Receive readings of 2026-12-26 are 1.92dB high,** here and in step 8, but where a corrected figure is given: Tiliqua's default ADC calibration, ×−1.248 and −0.03, was still in the gateware's path, and was thought to be set to 1. Found 2026-12-31, when gateware without the calibrator read the same two pilots 1.93 and 1.97dB lower; the old DC reading, −0.0028, is today's −0.0218 through the same constants. Ratios stand.
   - **Gain end to end.** −10dBFS out comes back at −8.5dBFS (read as −6.6), measured 2026-12-26 on portland, both directions within 0.2dB; harmonics −103dBFS and below, and −86 to −90dB of the tone back in the sending channel. With Rn07 at 5.1kΩ it was read as −11dBFS, 4.5dB under the −6.4dBFS expected then: the AD3 read 158mV RMS on U3 pin 3 at −10dBFS, where 316mV was expected, and 473mV across TX±, and the DAC was taken to be 6dB under its datasheet. **That reading was wrong.** The tone was on for about half the capture, which halved it: the same capture's 2.73V peak to peak is 966mV RMS, and its DC on U3 pin 3, 1.13V, is half of VBIAS.
   - **Levels again, 2026-12-31,** the AD3 across TX± of channel 1, on the tap's strip. Rn07 15kΩ: 1.604V RMS at −10dBFS, clipping above about −4dBFS at ±5.0V. Rn07 back to 5.1kΩ: 965mV at −10dBFS, full scale 3.05V RMS. The tap's own ADC fell 4.38dB with the change, as the gains say. From both values the ADC's full scale is 4.27V RMS.
   - **Noise floor and THD** of a whole path, with `pilot_loopback_test`.
   - **Crosstalk.** Drive channel 1 only. Channel 2's receive carries the signal. Channel 1's own receive has no hybrid, so what it hears is the board's own transmit-to-receive crosstalk. Then the same with channel 2 driven. This is the floor the audio board's layout is designed against (`audio_board.md` §5.4.2).
   - Nothing here loads the driver: the far input is high-impedance. Drive into a line is step 8's.
8. **The strips, two-pair mode,** on board 3 as today, with the A32's network: the checks in `audio_board.md` §5.7.
   - Noise floor, level, THD and crosstalk with `pilot_loopback_test`.
   - The tap's tone out with headroom, and back unclipped.
   - The pilot detector's purity check.
   - Ring clicks with a station rung.
   - **Results, 2026-12-26,** on portland, Rn07 15kΩ, J3 on the tap's strip 7 and J4 on station 22's strip 6, with an Ethernet loop on the line side joining stations 21–24 to trunks 1–4 (so the tap's line went to trunk 3):
     - All at Rn07 15kΩ. At 5.1kΩ everything codec2 sends is 4.4dB lower at the same dBFS; what it hears is unchanged.
     - The tap's 9kHz tone at −8.6dBFS, +7.7dBu and so 6dB over its planned level, comes back on its own ADC at −6.5dBFS, unclipped; its 2nd harmonic −65dBFS. At 1kHz the 3rd harmonic is −61dBc, the strip's transformer, not the codec (−103dBc on the bench).
     - Station 22's own transmit comes back 11dB under the tap's, its line loading the secondary; 3rd harmonic −78dBc.
     - Tap to station 22, 90–108dB; idle −98dBFS RMS on station 22, −96dBFS on the tap less trunk 3's pilot.
     - Station 22 rung through trunk 2, on-hook: nothing on either ADC above −78dBFS. Off-hook and on-hook: a −80dBFS blip. The ring overlap, ring into an off-hook station, needs the switchboard: the controller will not ring a seized trunk.
     - Station 22 to trunk 2 on the A32, off-hook, 1kHz at −20dBFS: −44.9dBFS at the A32; trunk 2 to station 22, −32.7dBFS at codec2, harmonics −105dBFS. The A32's own stations 1–3 to trunks 5–7 measured the same way, both directions −41.8 to −41.9dBFS within 0.1dB. So codec2 sends 3dB less and, corrected, hears 7.2dB more than the A32 at the same dBFS: trims, in `sbaudio`.
     - At 24-bit samples (the gateware had been 16), station 22's idle is −103 to −104dBFS RMS, against −98; a −100dBFS tone on the tap returns at −98.8dBFS.
     - `pilot_loopback_test`, slots 1–2 on J3 and J4: station 22's pilot −23.2dBFS, noise −102.0dBFS, THD −92dBc; the tap's pilot −9.8dBFS, THD −71dBc, its noise −64.6dBFS being trunk 3's pilot; crosstalk 74–84dB. The first run read noise −42 and −53dBFS: the gateware slipped a frame on the ADC side about 90 times a second, fixed with a FIFO (`fpga/README.md`).
     - The same test, 2026-12-31, on the gateware built as the audio board's will be, one TDM engine for every codec, no calibrator, high-pass filters on: station 22's pilot −25.1dBFS, noise −103.7dBFS, 78.6dB, THD −91dBc; the tap's pilot −11.7dBFS, THD −71dBc; idle on station 22 −105.5dBFS RMS; DC under 10⁻⁶ of full scale, from −0.022 with the filters off.
     - USB36C2's idle loopback, codec inputs to its outputs, oscillated on the strips, each channel hearing its own transmit: the gateware now plays silence when USB is idle (`fpga/README.md`).

9. **One pair, not done.** The audio board keeps two pairs per channel (`audio_board.md` §5.2, Rev 13), so one-pair mode, Rn01/Rn02 and Rn11/Rn12 at 1kΩ with the strips reworked, is not tested. The board can still be restuffed for it.

# 8. Gateware and Software

- **The driver.** Tiliqua's `EurorackPmod` also drives eurorack-pmod's EEPROM, LED controller, jack-detect expander and touch sensor, at 0x52, 0x05, 0x18 and 0x37, none of which this board has. A variant for a bare AK4619 is needed, or a check that the driver carries on past absent chips.
- **The codec's registers.** Its configuration is a register list in the gateware (`AK4619VN_CFG_48KHZ`): ADC inputs differential, the input gain per channel, the DAC soft mute, and the ADCs' high-pass filters on (register 0x0D, 0x00), 0.9Hz, which take out the codec's own DC, −0.022 of full scale on codec2. eurorack-pmod turns them off, as it carries control voltages. eurorack-pmod's values are a starting point, not ours.
- **The register check.** The registers live on TVDD, Tiliqua's 3.3V. Unplug the ribbon and plug it back, and the codec comes back powered down, its ADCs reading exact zeros, with no sign of it on the bus. The gateware reads register 0x00 back about once a second and, if it is wrong twice running, resets and configures the codec again. The 5V can come and go without harm to the registers. Measured 2027-01-01, the ribbon pulled for 12 seconds with a tone playing: the loss was flagged within a second, the codec was back within a second of the ribbon going in, and the line made no click either way. The check adds nothing to the idle noise.
- **USB.** Tiliqua's `xbeam-ex` build already exposes 12 in and 12 out over USB with expansion boards on ex0 and ex1; that, or the 32-channel `usb_audio` of `audio_board.md` §5.5.1, carries this board's channels to portland.
- **The PC side.** The board's channels arrive on Tiliqua's sound card, not the Digiface, on another clock. The bench tools take a device name and can run against it; `sbaudio` would need a second instance on Tiliqua's card alone. The game itself stays on the A32 until the audio board.

# 9. The KiCad Project

`kicad/codec2/`, KiCad 9. `codec2.kicad_sch` is the root: J1, J5, the codec and its supplies, the 5V input, and the two channels as sheets. `channel.kicad_sch` is one channel, placed twice as `channel1` and `channel2`; its parts are numbered Rn01, Cn01 and so on, with n the channel, and its op-amp is U3 or U4 and its terminal J3 or J4. Mark redrew both sheets with wires, 2026-11-30. ERC is clean, and the netlist was checked against this document net by net.

The codec's symbol, `AK4619VN`, is in `kicad/lib/switchboard.kicad_sym`, its pins from the datasheet's §5; the footprint is KiCad's `QFN-32-1EP_5x5mm_P0.5mm_EP3.7x3.7mm_ThermalVias`, for the package's 3.70mm pad (datasheet §11.1). Its nine vias are drilled 0.2mm, so the board's minimum hole is 0.2mm.

`codec2.kicad_pcb` is Mark's layout, 2026-12-02. DRC is clean and the board matches the schematic. Its J1 is the footprint as it was, rows swapped (§2.1); for another run, update J1 from the library and re-route its twelve pads, or put J1 on the bottom, as the rework does. The JLCPCB files are plot output, not tracked: Gerbers and separate PTH and NPTH drill files from `kicad-cli pcb export gerbers` and `export drill`, the placement file from `export pos`, and the BOM from `kicad-cli sch export bom`, with the parts that carry no LCSC number or are marked DNP left out. Those are J1–J5 and R107/R207, fitted by hand, and R103/R203 and R113/R213, not fitted.

# 10. Revision History

## 10.14 Rev 14

— Levels corrected and Rn07 back to 5.1kΩ, 2026-12-31 (§3.4, §4, §6, §7 steps 7–8). The AD3 reading of 2026-12-26 behind Rev 8 was half the true value: the DAC's full scale is 1.0V RMS at each pin, as the datasheet has it, and the ADC's is +14.8dBu at −6dB input gain. At 15kΩ the drivers clipped above about −4dBFS. At 5.1kΩ, the value first designed and the one in the schematic, full scale is +11.9dBu, 10.3dB over the operator tone. The gateware now checks the codec's registers about once a second, because the codec loses them if it loses Tiliqua's 3.3V (§8). Muting measured (§3.4).

## 10.13 Rev 13

— The ADC's full scale corrected, 2026-12-31 (§4, §7 steps 7–8): +8.5dBu at −6dB input gain, not +6.6dBu. The gateware of 2026-12-26 still had Tiliqua's default ADC calibration in its path, so its receive readings are 1.92dB high. The tap's ADC clips only at its DAC's full scale; codec2 hears 7.2dB more than the A32, not 9. The DAC's full scale and Rn07 stand. The codec's DC-cancelling high-pass filters are on (§8).

## 10.12 Rev 12

— Cn01/Cn02's reason corrected, Mark's question, 2026-12-28 (§3.3): the secondary floats, so they protect against DC put on the pair; they do not bias against the transmit side's 2.5V, which Cn08/Cn09 already block.

## 10.11 Rev 11

— The pilot detector on codec2, 2026-12-26 (§7 step 8): station 22's pilot-to-noise 78.8dB once a gateware frame slip was fixed.

## 10.10 Rev 10

— 24-bit samples, 2026-12-26 (§7 step 8): station 22's idle −103 to −104dBFS, against −98 at 16 bits.

## 10.9 Rev 9

— Step 8 measured on board 3, 2026-12-26 (§7): the tap's tone unclipped, isolation, idle noise, ringing on-hook, and the station 22 to trunk 2 path against the A32's own stations. Step 9, one pair, dropped: the audio board keeps two pairs (`audio_board.md` Rev 13).

## 10.8 Rev 8

— Levels measured, 2026-12-26 (§3.4, §4, §7 step 7): the DAC's full scale is 0.5V RMS at each pin, half the 1.0V RMS assumed; the ADC's is +6.6dBu across the pair at −6dB input gain, not +8.2dBu. With Rn07 at 5.1kΩ the driver's full scale was +5.8dBu, 4.2dB over the operator tone. Rn07 now 15kΩ, Mark's choice: a differential gain of 5.0, +10.2dBu, 8.6dB over the tone, each leg 0.73–4.27V; −10dBFS channel to channel comes back at −6.6dBFS. Rn07's limit is about 19kΩ, not 6kΩ. The tap's own ADC clips only above about −3.6dBFS on its DAC.

## 10.7 Rev 7

— J1's rows swapped, found at bring-up 2026-12-25 (§2.1): a straight PMOD cable meets pin 1 at pin 7. It also kept Tiliqua's USB2 from connecting. The header goes to the underside on this board; `switchboard:PMOD_2x06_P2.54mm_Vertical` mirrored, so pin 1 is in the other row; the PCB keeps the old footprint (§9). The cable check (§7 step 2) now meters the rows, and names a straight male-to-female cable, not an IDC ribbon.

## 10.6 Rev 6

— The test plan, Mark's request, 2026-12-07 (§7, was Bring-Up). The PMOD cable checked before power. Channel to channel with no station board, at −10dBFS and −6dB input gain, for gain end to end, the ADC full-scale question and the board's own crosstalk. One pair to a station board without reworking the strips, through 1kΩ added in each transmit leg: three ways, by which D-subs are plugged. The own-transmit-to-far-end ratio is the measurement that matters there. Fit the through-hole parts soon after the boards arrive, for the OSP finish.

## 10.5 Rev 5

— Mark's layout, 2026-12-02: the PCB is drawn (§9). Layer 3 is ground with the supplies as traces, not supply pours, and layer 4 has no pour (§5.1). Stitching is the ground vias themselves, one beside each signal via, not a 5mm grid. The board's size, and how the JLCPCB files are made (§9).

## 10.4 Rev 4

— Mark's request, 2026-12-01: four layers rather than two (§5.1): top for parts and routing, a solid ground plane under it, supply pours on layer 3 rather than a +5V plane, and the bottom for crossings, filled with ground.

— Mark's change, 2026-12-01: the line connectors J3 and J4 are 1×5 2.54mm pin headers, `Connector_Generic:Conn_01x05`, rather than screw terminals (§2.2). J2, the power input, stays a screw terminal. §9 records that the schematic is now drawn with wires. The TRS jack wiring for the bench test is in §2.2.

— Mark's question, 2026-12-01: Cn04 and Rn06 go at the op-amp's input, not at the codec's AOUT pin (§5.2); the high-impedance node is the one to keep short.

## 10.3 Rev 3

— Mark's request, 2026-11-30: Rn07, the output gain resistor, is through-hole in Mill-Max 0667 pin receptacles so its value can be changed by hand (§3.4), and is out of JLCPCB's BOM (§6). The schematic's R107 and R207 use `switchboard:R_Axial_P10.16mm_Socket_MillMax0667`, 1.45mm holes, and have no LCSC number. The layout notes are §5.1, and the capacitors' placement is §5.2, new.

## 10.2 Rev 2

— Mark's request, 2026-11-29: power from a bench supply on a screw terminal (§2.3), with reverse-polarity protection, Q1 (§3.1), instead of USB-C; R3 and R4, USB-C's CC resistors, are gone. The line terminals are plain screw terminals, the station boards' footprint. J1's footprint numbers its pads as PMOD does (§2.1). The schematic is drawn (§9).

## 10.1 Rev 1

— First version, Mark's request, 2026-11-29: one AK4619VN on Tiliqua's ex0 with eurorack-pmod's PMOD pinout; two channels with the receive and transmit front ends of `audio_board.md` §5.3, every channel at the tap's gain; two-pair mode for the station boards as built and one-pair mode by restuffing; its own 5V from USB-C and a low-noise AVDD; parts from JLCPCB's library.
