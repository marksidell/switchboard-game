**Switchboard Game**

**Version 2: Replacing the Audio I/O Hardware**

*Rev 3. The changes in each revision are in §9.*

A proposal for a second version of the game's audio hardware: a converter board of our own in place of the Ferrofish A32, driven by an FPGA, first through the existing RME Digiface and later perhaps without it. It began in a design discussion on 2026-11-29 in a session that did not have the project's documents; Rev 2 checked it against them, and Rev 3 moves the codecs off the line boards and works out the cabling and the analog front end. Nothing here has been built or tested. Items marked UNVERIFIED are from recollection, not from a datasheet or a measurement, and need checking before any schematic work.

# 1. Why This Came Up

The game gets its audio channels from a Ferrofish A32 Pro converter connected to an RME Digiface USB over ADAT. The pair costs about $3,600, by far the most of anything in the project. Mark asked whether there is a cheaper way, starting from "could I use 32 separate USB audio interfaces on Ubuntu?" And the A32's DB25 looms are huge.

# 2. The System Today

- **Boards.** Three station boards of 8 strips each, identical but for a DIP-switch address strap (MCP23017 at 0x20, 0x21, 0x22), and one trunk board of 8 trunks, a different design with its address wired at 0x23 (`station_circuit.md` §9.2, `trunk_circuit.md` §10.2). 32 strips: stations 1–22, the operator tap on board 3 strip 7 (channel 23), station 24, a real telephone, on board 3 strip 8, and trunks 1–8 on channels 25–32. The boards are mounted about 1 inch apart. Each reaches the A32 on two DB25s in TASCAM pinout, one for its eight outputs to the A32's inputs and one for the A32's eight outputs back.
- **Control.** One ESP32 on the ring generator board drives all four boards over one daisy-chained I²C bus at 100kHz. Each board has exactly one MCP23017, and every pin of each is used: 8 ring-detect or seize inputs and 8 relay drives (`station_circuit.md` §9.1). Polling takes about 40% of the bus (`control.md` §6.3).
- **Audio.** The A32 feeds the Digiface over four ADAT pairs. The host sees one ALSA card on one clock: 32 capture channels, and 34 playback channels, the 32 ADAT channels plus the Digiface's own analog output on 33/34, which feeds the audience loudspeaker (`audio.md` §2, §10). Today the Digiface and the A32 lock over ADAT, one the clock master. There is no TotalMix under Linux to set or inspect which (`audio.md` §4).
- **Software.** `sbaudio`, a C++ program, owns one duplex ALSA stream at 48kHz, S32_LE, 256-frame periods. It mixes, plays files, generates the pilot comb and the trunk tones, and runs the pilot and speech detectors. The Python game engine never touches samples.
- **Analog.** Each strip's audio passes through a 600Ω:600Ω transformer, Tx01, with a floating secondary. The A32's input bridges the secondary through Rx08/Rx09, 1kΩ each, and the A32's output drives it through Rx10/Rx11, 1kΩ each (`station_circuit.md` §7.3–§7.4, `trunk_circuit.md` §8.2). There is no hybrid: transmit and receive meet at the secondary, which is why a circuit hears its own pilot at full strength (`station_circuit.md` §8.4). The A32's per-channel analog reference levels (+4, +13 or +20dBu) and digital trim are part of the level plan: the tap's channel runs at +20dBu so the operator tone has headroom (`station_circuit.md` §7.9.3), and the pilots go out at −40dBFS, about 12mV on the line (§8.4).

# 3. The Requirements

**One sample clock.** A cord connects one line's input to another line's output, so audio crosses from one channel to another all the time. More than that, the pilot detector depends on it. Every pilot completes a whole number of cycles in the 4096-sample FFT and sits exactly on its bin only while generation and analysis run from one clock (`audio.md` §4, `station_circuit.md` §8.2). Any design that presents the PC with one multichannel device on one clock needs no change to the software.

**48kHz.** The pilot comb is at 6.0–8.9kHz (bins 512–760 of a 4096-point FFT at 48kHz) and the operator tone is at 9kHz (`pilot-map.md`). A converter at 16kHz cannot carry them. The rate also fixes every detector constant. So 48kHz is required, not just convenient, and ADAT fixes it too.

**34 playback channels.** 32 circuits and the loudspeaker. A design that drops the Digiface (stage 2, §5.5) must provide the monitor output itself.

**Levels and headroom.** Per-channel output level matters: the tap's output needs about +1.6dBu for the operator tone, and a channel at a +4dBu-class full scale has about 2dB of headroom for it (`station_circuit.md` §7.9.3). The converters' noise floor sets the pilot detector's margin. Through the earlier ADA8200 the bench measured a −103dBFS noise floor and 74.6dB pilot-to-noise (`audio-io.md`). A replacement should match or beat that.

# 4. Options Considered and Rejected

| Option | Why not |
|---|---|
| 32 USB audio dongles | Possible, but: 32 free-running clocks, so the pilots drift off their bins and every cross-connection needs resampling or sample slipping; the stock kernel's sound-card limit (UNVERIFIED, check `CONFIG_SND_MAX_CARDS`); xHCI controllers run out of endpoints at roughly 15–30 devices; full-speed dongles need multi-TT hubs; mic-level mono inputs with bias voltage; fragile enumeration for an unattended exhibit. |
| 4× Behringer ADA8200 + Digiface | About $716 + $629. Works with no software change, and an ADA8200 was the bench converter before the A32 (`audio-io.md`). But 4U of rack and per-channel XLR, inputs on the front and outputs on the back. Mark rejected it for rack space and connectors. |
| 2× Ferrofish Pulse 16 + Digiface | $899–1,099 each. 2U, but TRS jacks instead of DB25, and it saves only about $800–1,200. |
| 4× used RME ADI-8 DS + Digiface | About $349 each used. Keeps DB25 (pinout UNVERIFIED; that model also carries TDIF on a DB25). 4U, discontinued gear. |
| Coolaudio V1401/V1402 ADAT chips per 8 channels | Viable. About $10–11 each, from one manufacturer and one small distributor. Needs clock recovery per chip. Set aside in favour of one FPGA. |
| Codecs on the line boards | Rev 1's proposal: two codecs on each station and trunk board, a ribbon of clocks and TDM data to an FPGA hub. Set aside at Rev 3 for a converter board of its own (§5.1); the reasons are there, and the design is kept in §5.8. |

Nothing commercial matches the A32 on density, connectors and price together. The premium is roughly what 32 channels in 1U costs.

# 5. The Proposed Architecture

One converter board, a homemade A32: eight 4-channel codecs, the analog front ends, and an FPGA that clocks the codecs and talks ADAT to the Digiface. The line boards connect to it by one twisted pair per channel, two Cat5 cables per board.

## 5.1 A Converter Board, Not Codecs on the Line Boards

- **The four line boards barely change.** Codecs on the boards would mean revising and rebuilding all four, each with a new analog front end. Here they need only a resistor change and a connector adapter (§5.2).
- **The codecs stay away from the noise.** The line boards switch relays and carry 90V ring, and a switching transient already resets the MCP23017s through their /RESET line (`station_circuit.md` §9.4, `control.md` §6.2). That is a bad place for a 12MHz clock and a 100dB noise floor, and a glitch on a shared bit clock would corrupt every channel at once. The transformers and balanced cables keep all of that out of the converter today, and this keeps it that way.
- **No new ground problem.** The boards' 24V supply is star-wired from the PSU so that loop current, about 1.5A with every station off-hook, never returns through a conductor the boards share (`station_circuit.md` §10.1). A ribbon tying the boards' logic grounds together, as §5.8 needs, would undo that. Here the line side stays transformer-isolated and balanced, as now.
- **It can be tested on the bench**, with `pilot_loopback_test` and no switchboard, and swapped back for the A32 if it fails.
- **The I²C bus and the firmware are untouched.** The codecs are configured from the converter board itself (§5.4).

## 5.2 Cabling: One Pair per Channel

The strips' transmit and receive already meet at the transformer secondary (§2). The DB25s carry two pairs per channel only because the 1kΩ resistors Rx08–Rx11 sit on the line board. Move them to the converter board and a channel is one pair: the secondary itself. Eight channels a board is eight pairs, which is two Cat5 cables with four pairs each, eight cables in all where there are eight DB25 looms today.

**The line boards without a revision.** On every strip fit 0Ω links in place of Rx08 and Rx09, and leave Rx10 and Rx11 out. The pins of the board's output D-Sub (J104 on both boards) are then the secondary, and the other D-Sub is unused. A small adapter, a DB25 to two RJ45s, plugs into J104. That is 128 resistor changes over four boards and nothing else. The trunk board has the same Rx08–Rx11 arrangement (`trunk_circuit.md` §8.2), so it takes the same change. A future revision of the boards could carry the RJ45s directly.

**The converter board** puts the same network back per channel: 1kΩ in each leg to the ADC, 1kΩ in each leg from the DAC driver (§5.3).

**Things to watch:**

- **PoE.** There is a PoE switch in the rack for the ESP32. An audio cable plugged into it by mistake should get nothing from a standard 802.3af/at port, since a transformer winding fails the 25kΩ detection signature. A passive PoE injector would put 24–48V straight onto the secondaries. Use a distinct cable colour and label both ends.
- **Crosstalk.** Each cable carries four channels, each with its own transmit at full level beside its neighbours' receive. Twisted pairs at voice and pilot frequencies are very good, better than a typical DB25 loom. Measure it with `pilot_loopback_test`'s crosstalk matrix before trusting it.
- **Shielding.** The DB25s have a footprint for grounding their shells (R105/R106 on the station board, R102/R103 on the trunk board, unfitted), for ring transients that reach the converter in common mode through Tx01's interwinding capacitance (`station_circuit.md` §7.6). UTP has no shield. If ring clicks in the captured audio, use shielded STP with the shield grounded at the converter end only.

## 5.3 The Analog Front End

The A32 does a lot of work a bare codec does not: balanced line drive into a low load, +20dBu of output, switchable per-channel references, and protection. Per channel, from the pair:

```text
              ┌─ 1k ─┬─ RC ─ clamp ─ bias to VCOM ─► codec ADC (diff)
pair (sec.) ══┤
              └─ 1k ◄─ DC block ◄─ op-amp driver (gain) ◄─ codec DAC (diff)
```

**Receive, the pair to the ADC.**

1. **Bias.** The secondary floats, which suits a differential input; each input still needs a resistor to the codec's mid-rail reference (VCOM) to sit in range. No ground connection is needed.
2. **Protection.** In the ring overlap the secondary sees about 3V RMS (`station_circuit.md` §7.1), about ±4.5V peak, against a codec on 3.3V, and ring transients can be faster and larger. The 1kΩ series resistors help; add clamp diodes to the rails on each input, or a low-capacitance TVS.
3. **Filtering.** A small RC — the 1kΩ and a few nF — for RF and the codec's sampling images. The codec's digital decimation filter does the real anti-aliasing at 48kHz, so this part is easy.
4. **Level.** With no hybrid, each ADC hears its own transmit at full strength. Set the ADC's full scale at or above the DAC's level at the secondary, or the ADC clips on its own pilot and tone.

**Transmit, the DAC to the pair. The hard direction.**

1. **Drive.** The DAC sees 2kΩ in series with the line reflected through the transformer, about 2.6kΩ in all. Codec DAC outputs are usually specified for 5–10kΩ or more (the AK4619's figure is UNVERIFIED), so each channel needs an op-amp driver, a dual op-amp or a differential driver: 32 of them.
2. **Level.** The tap channel must put about +1.6dBu, 0.93V RMS, on the pair for the operator tone (`station_circuit.md` §7.9.3). The A32 does it at its +20dBu reference with 18dB of headroom. A codec's full scale is probably near 1V RMS differential (UNVERIFIED), which leaves none. So the driver needs gain, 12–18dB on the tap strip at least, and supply to swing it: a 5V rail-to-rail differential driver reaches about +12dBu. Every other channel carries only −40dBFS pilots and speech, so one gain for all and a higher one on the tap's channel, a stuffing option as the tap is on its own board, would do.
3. **DC blocking.** No DC may flow in the secondary, or it biases the core. A single-supply driver sits at mid-rail, and any offset between its two sides pushes current through a winding of a few tens of ohms. Use a coupling capacitor in each leg, or a differential driver with a servoed offset.
4. **Muting.** At power-up, power-down and on loss of the optical link, the outputs must stay quiet. Otherwise every line gets a thump, which the operator hears in the headset and the audience hears through the loudspeaker. Use the codec's soft mute, with the FPGA holding the DACs muted until the clocks are stable.

## 5.4 Codecs and Their Control

- Eight AKM AK4619VN (each a 4-channel ADC and a 4-channel DAC, TDM support, 8–192kHz, clock slave only, I²C or SPI control, 3.3V analog supply, 32-pin QFN). A few dollars each at DigiKey.
- Run them in TDM mode: each codec carries its four channels on one data pin in each direction.
- The Tiliqua and eurorack-pmod open hardware projects use the AK4619VN with an FPGA and have public gateware: a reference for register setup and the serial interface.
- **Control from the FPGA.** With every codec on one board, the FPGA configures them itself, over SPI with a chip select each if the AK4619's SPI mode is as remembered (UNVERIFIED), which avoids the two-address I²C limit entirely; or over two I²C buses. It holds the codecs in reset until their supplies and clocks are up. If a codec's configuration can be read back, the FPGA can check one register now and then and reconfigure on a mismatch, as the firmware does for the expanders (`control.md` §6.4).
- **Gain per channel.** The A32's switchable reference has no counterpart here. Fix the analog gains on the board (§5.3) and leave the rest to `sbaudio`'s digital gain.

## 5.5 The FPGA, and the Stages

- The FPGA runs from one crystal and is the clock master for all eight codecs: MCLK 12.288MHz, BCLK 6.144MHz (4 channels × 32 bits × 48kHz), LRCK 48kHz. On one board these are short traces, not a cable.
- **Stage 1:** the converter board talks to the existing Digiface over four ADAT optical pairs, in place of the A32. The Digiface slaves its clock to an ADAT input. The returning ADAT data is then frequency-locked to the FPGA's own clock, so the receiver only has to find bit phase by oversampling, with no PLL or clock recovery. The PC side is unchanged: same card, same channel map, the monitor still on 33/34.
- **Stage 2 (optional):** USB audio on the converter board, which removes the Digiface. A USB high-speed PHY and a USB audio function in the FPGA is a much bigger job than stage 1. An off-the-shelf XMOS xcore.ai 32×32 USB Audio Class 2 board, with TDM to the codecs, may be less work than a USB core of one's own, and is the fallback either way. Stage 2 must also provide the loudspeaker output: a ninth codec or one more DAC channel, and the audio program's monitor channel changes with it. In stage 2 USB ground reaches the converter board; the line side is still isolated by the transformers.
- ADAT: 8 channels at 48kHz per lightpipe, NRZI coded, 12.288MHz bit rate, the same as a 256 × fs master clock. TOSLINK modules must be rated for that rate; some cheap ones are good only to about 6Mbps. Everlight PLT133 / PLR135 are believed to be 16Mbps parts (UNVERIFIED).

## 5.6 Gateware for Stage 1

Mark has not programmed an FPGA before. Stage 1 is a reasonable first project:

1. Clock divider: MCLK, BCLK and LRCK from one oscillator.
2. TDM shift registers for 8 codecs.
3. Codec configuration over SPI or I²C, at reset.
4. ADAT transmitter ×4: a framed NRZI shift register.
5. ADAT receiver ×4: oversample, pick phase, deframe. The only block that takes real thought, and well-trodden ground (§References).

Plain Verilog, a testbench for every block, simulated before hardware. Lattice ECP5 or iCE40, which have open toolchains and are used by most of the open audio FPGA projects.

## 5.7 Prototype First

The FPGA is not the hard part; the analog side is. Before laying out a board, build one channel on a dev board — one codec, one front end of §5.3 — and connect it to **the tap strip**, board 3 strip 7. The tap is the worst case in both directions: the hot operator tone out, a receive 15dB down (`station_circuit.md` §7.9.3), and its own tone back at full strength. Check:

- the noise floor, level, THD and crosstalk with `tools/pilot_loopback_test` against `audio-io.md`'s numbers;
- the tap's +1.6dBu out with headroom, and its tone returning unclipped;
- the pilot detector's own purity check, which shows at once whether the codec shares the PC's clock (`audio.md` §15);
- ring clicks, with a station rung on the same board.

If the tap passes, every other strip is easier.

## 5.8 The Alternative Kept: Codecs on the Line Boards

Rev 1 and Rev 2's design, set aside at Rev 3 (§5.1), kept here in brief in case board revisions happen anyway:

- Two AK4619VN on each line board, in TDM, behind the board's own analog front end.
- An FPGA hub board, the clock master, bussing MCLK, BCLK and LRCK across the four boards from one buffered, series-terminated driver (about 33Ω at the source), with two SDIN and two SDOUT lines per board: 3 shared clocks and 16 data lines on a 40-pin ribbon with interleaved grounds. The station boards select their data lines with solder jumpers set to match their address straps; the trunk board is wired to the fourth set. Round-trip delay is negligible against the 163ns bit period, so capture data needs no return clock.
- Schmitt-trigger receivers for the clocks on each board, clock traces away from the relays and ring, and an RC on the codecs' reset.
- The ribbon's grounds must carry no supply current, against the star-wired supply (§5.1).
- Codec control from the ESP32 over the existing I²C bus, a firmware change: an I²C switch per board (TCA9543A a candidate, UNVERIFIED, at 0x70–0x73, clear of the expanders at 0x20–0x23), since the AK4619 has only two I²C addresses (UNVERIFIED). Codec reset cannot come from the MCP23017s, every pin of which is used (§2). The firmware would read back one codec register per poll cycle and reconfigure on a mismatch.

# 6. Is It Worth It

On cost alone, no: the A32 and the Digiface are owned, and the game is not for sale, so the $3,600 is spent. What it buys is a smaller rig with eight thin cables in place of eight DB25 looms, a much cheaper second copy if there is ever one, and an FPGA project, which is reason enough if that appeals. Stage 1 is the right size for a first FPGA project, keeps the PC side unchanged, and can be swapped back for the A32. Stage 2 is a different scale of job.

# 7. Open Questions

1. Can the Digiface USB be set to sync to an ADAT input from Ubuntu? There is no TotalMix on Linux (`audio.md` §4). If the setting cannot be made, or kept, the FPGA must recover the Digiface's clock, which is harder. Find out which unit is the clock master today: if it is the A32, the Digiface already syncs to ADAT and stage 1 needs nothing new.
2. The AK4619 datasheet: full-scale input and output levels; the minimum DAC load; differential or single-ended I/O; SPI control and read-back; TDM slot format and BCLK rate in TDM mode; MCLK requirements; I²C addresses. These decide how much of §5.3 is needed.
3. The ring-overlap and ring-transient voltages actually reaching a secondary, measured, for the clamps of §5.3.
4. Crosstalk and ring clicks through Cat5 (§5.2), measured on one cable before committing to it.
5. What happens on loss of the optical link: the DACs muted (§5.3).
6. The FPGA part and package, including whether it can be hand-assembled.
7. The loudspeaker output in stage 2 (§5.5).

# 8. Rough Cost (Prices Seen 2026-11-29)

- Today: Ferrofish A32 Pro $2,999 + RME Digiface USB $629.
- Stage 1: the Digiface ($629, already owned), 8 codecs, 32 op-amp drivers, an FPGA, 8 TOSLINK modules, a converter PCB, four DB25-to-RJ45 adapters and eight Cat5 cables. Parts in the tens of dollars beyond the Digiface, an estimate and not a quote.
- Stage 2: parts only, or an XMOS board.

**References**

- AK4619VN product brief: https://mouser.com/datasheet/2/1431/Asahi_ak4619vn_Product_Brief-3476019.pdf
- Tiliqua (AK4619 + ECP5, open hardware): https://github.com/apfaudio/tiliqua
- eurorack-pmod (AK4619 gateware): https://github.com/schnommus/eurorack-pmod
- OpenCores ADAT feed-forward receiver (FPGA proven, 682 LEs): https://opencores.org/projects/adat_optical_feed_forward_receiver
- adat-usb2-audio-interface (Amaranth, USB2 HS audio with ADAT, "basically useable"): https://github.com/hansfbaier/adat-usb2-audio-interface
- USB2 high-speed core (Amaranth, from LUNA): https://github.com/amaranth-farm/usb2-highspeed-core
- XMOS ADAT app note AN01004 (protocol description): https://www.xmos.com/download/XM-006829-PC-7
- XMOS lib_adat: https://github.com/xmos/lib_adat
- XMOS xcore.ai multichannel board manual (32×32 USB audio fallback): https://www.xmos.com/download/XCORE_AI-Multichannel-Audio-Platform-1V1-Hardware-Manual(1V1).pdf
- Coolaudio V1401 at Cabintech (ADAT encoder, fallback): https://cabintechglobal.com/v1401
- Coolaudio V1402 datasheet (ADAT decoder, fallback): https://www.coolaudio.com/docs/COOLAUDIO_V1402_DATASHEET.pdf

# 9. Revision History

## 9.3 Changes in Rev 3

— A converter board, Mark's agreement, 2026-11-29. The codecs move off the line boards onto a board of their own with the FPGA (§5.1): the line boards barely change, the codecs stay away from relay and ring noise, the star-wired ground is kept, it can be bench-tested and swapped back, and the firmware is untouched. Codecs on the line boards become the alternative (§5.8). One twisted pair per channel, two Cat5 cables per board, Mark's idea: the strips' transmit and receive already meet at Tx01's secondary, so with Rx08/Rx09 linked and Rx10/Rx11 out, J104 carries the secondary, and a DB25-to-RJ45 adapter replaces the looms with no board revision (§5.2). The analog front end worked out (§5.3): bias, protection, filtering and level on receive; an op-amp driver with gain, DC blocking and muting on transmit. Codec control from the FPGA (§5.4). An XMOS board as the likely route for stage 2 (§5.5). Prototype one channel on the tap strip first (§5.7). An assessment (§6). Open questions on measured ring voltages and Cat5 crosstalk.

## 9.2 Changes in Rev 2

— Checked against the project's documents, Mark's request, 2026-11-29. Corrections: the boards are three identical station boards and a different trunk board, not four identical boards; the audio program is C++, not C; the Digiface carries 34 playback channels, the loudspeaker on 33/34, which stage 2 must replace; 48kHz is required by the pilot comb at 6.0–8.9kHz and the 9kHz operator tone, so the 16kHz option is withdrawn; codec reset cannot come from spare MCP23017 outputs, because there are none. Additions: the pilot detector's dependence on one clock; the level plan the A32's per-channel references carry; clock integrity on boards that switch relays and carry ring; the star-wired ground the ribbon must respect; codec read-back after an unseen reset, as the firmware does for the expanders; the existing bench tools as the prototype's test; which unit is the clock master today. Restyled as the project's other documents.

## 9.1 Rev 1

— The handoff notes as written, 2026-11-29, in a session without the project's documents.
