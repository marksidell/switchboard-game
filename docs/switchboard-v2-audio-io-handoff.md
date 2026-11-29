**Switchboard Game**

**Version 2: Replacing the Audio I/O Hardware**

*Rev 2. The changes in each revision are in §8.*

A proposal for a second version of the game's audio hardware, from a design discussion on 2026-11-29 in a session that did not have the project's documents. Rev 2 checks it against them. Nothing here has been built or tested. Items marked UNVERIFIED are from recollection, not from a datasheet or a measurement, and need checking before any schematic work.

# 1. Why This Came Up

The game gets its audio channels from a Ferrofish A32 Pro converter connected to an RME Digiface USB over ADAT. The pair costs about $3,600, by far the most of anything in the project. Mark asked whether there is a cheaper way, starting from "could I use 32 separate USB audio interfaces on Ubuntu?"

# 2. The System Today

- **Boards.** Three station boards of 8 strips each, identical but for a DIP-switch address strap (MCP23017 at 0x20, 0x21, 0x22), and one trunk board of 8 trunks, a different design with its address wired at 0x23 (`station_circuit.md` §9.2, `trunk_circuit.md` §10.2). 32 strips: stations 1–22, the operator tap on board 3 strip 7 (channel 23), station 24, a real telephone, on board 3 strip 8, and trunks 1–8 on channels 25–32. The boards are mounted about 1 inch apart, and each reaches the A32 on its own DB25s.
- **Control.** One ESP32 on the ring generator board drives all four boards over one daisy-chained I²C bus at 100kHz. Each board has exactly one MCP23017, and every pin of each is used: 8 ring-detect or seize inputs and 8 relay drives (`station_circuit.md` §9.1). Polling takes about 40% of the bus (`control.md` §6.3).
- **Audio.** The A32 feeds the Digiface over four ADAT pairs. The host sees one ALSA card on one clock: 32 capture channels, and 34 playback channels, the 32 ADAT channels plus the Digiface's own analog output on 33/34, which feeds the audience loudspeaker (`audio.md` §2, §10). Today the Digiface and the A32 lock over ADAT, one the clock master. There is no TotalMix under Linux to set or inspect which (`audio.md` §4).
- **Software.** `sbaudio`, a C++ program, owns one duplex ALSA stream at 48kHz, S32_LE, 256-frame periods. It mixes, plays files, generates the pilot comb and the trunk tones, and runs the pilot and speech detectors. The Python game engine never touches samples.
- **Analog.** Each strip's audio passes through a 600Ω:600Ω transformer (Tx01) with a floating secondary, so the A32 sees a balanced signal isolated from the line (`station_circuit.md` §7). The A32's per-channel analog reference levels (+4, +13 or +20dBu) and digital trim are part of the level plan: the tap's channel runs at +20dBu so the operator tone has headroom (`station_circuit.md` §7.9.3), and the pilots go out at −40dBFS, about 12mV on the line (§8.4).

# 3. The Requirements

**One sample clock.** A cord connects one line's input to another line's output, so audio crosses from one channel to another all the time. More than that, the pilot detector depends on it. Every pilot completes a whole number of cycles in the 4096-sample FFT and sits exactly on its bin only while generation and analysis run from one clock (`audio.md` §4, `station_circuit.md` §8.2). Any design that presents the PC with one multichannel device on one clock needs no change to the software.

**48kHz.** The pilot comb is at 6.0–8.9kHz (bins 512–760 of a 4096-point FFT at 48kHz) and the operator tone is at 9kHz (`pilot-map.md`). A converter at 16kHz cannot carry them. The rate also fixes every detector constant. So 48kHz is required, not just convenient, and ADAT fixes it too.

**34 playback channels.** 32 circuits and the loudspeaker. A design that drops the Digiface (stage 2, below) must provide the monitor output itself.

**Levels and headroom.** Per-channel output level matters: the tap's output needs about +1.6dBu for the operator tone, and a channel left at a +4dBu-class full scale has about 2dB of headroom (`station_circuit.md` §7.9.3). The converters' noise floor sets the pilot detector's margin. Through the earlier ADA8200 the bench measured a −103dBFS noise floor and 74.6dB pilot-to-noise (`audio-io.md`). A replacement should match or beat that.

# 4. Options Considered and Rejected

| Option | Why not |
|---|---|
| 32 USB audio dongles | Possible, but: 32 free-running clocks, so the pilots drift off their bins and every cross-connection needs resampling or sample slipping; the stock kernel's sound-card limit (UNVERIFIED, check `CONFIG_SND_MAX_CARDS`); xHCI controllers run out of endpoints at roughly 15–30 devices; full-speed dongles need multi-TT hubs; mic-level mono inputs with bias voltage; fragile enumeration for an unattended exhibit. |
| 4× Behringer ADA8200 + Digiface | About $716 + $629. Works with no software change, and an ADA8200 was the bench converter before the A32 (`audio-io.md`). But 4U of rack and per-channel XLR, inputs on the front and outputs on the back. Mark rejected it for rack space and connectors. |
| 2× Ferrofish Pulse 16 + Digiface | $899–1,099 each. 2U, but TRS jacks instead of DB25, and it saves only about $800–1,200. |
| 4× used RME ADI-8 DS + Digiface | About $349 each used. Keeps DB25 (pinout UNVERIFIED; that model also carries TDIF on a DB25). 4U, discontinued gear. |
| XMOS USB bridge + TDM to the boards | Viable and cheap. The XMOS xcore.ai reference design supports 32 in / 32 out over USB Audio Class 2. Set aside in favour of the FPGA, but it is the fallback if the FPGA proves too much. |
| Coolaudio V1401/V1402 ADAT chips on each board | Viable. About $10–11 each, one of each per board, from one manufacturer and one small distributor. Needs clock recovery per board. Set aside in favour of one central FPGA. |

Nothing commercial matches the A32 on density, DB25 connectors and price together. The premium is roughly what 32 channels in 1U with D-subs costs.

# 5. The Proposed Architecture

Put the codecs on the station and trunk boards and connect all four boards to one small FPGA hub board. This removes the A32 and the DB25 cabling.

## 5.1 Codecs

- Two AKM AK4619VN per board (each a 4-channel ADC and a 4-channel DAC, TDM support, 8–192kHz, clock slave only, I²C or SPI control, 3.3V analog supply, 32-pin QFN). A few dollars each at DigiKey.
- Run them in TDM mode: each codec carries its four channels on one data pin in each direction.
- The Tiliqua and eurorack-pmod open hardware projects use the AK4619VN with an FPGA and have public gateware: a reference for register setup and the serial interface.
- **The analog front end** goes between Tx01's secondary and the codec pins: differential or single-ended, anti-alias filtering, DC blocking, and a gain to set full scale. Whether the AK4619's inputs and outputs are differential, and its full-scale level, are UNVERIFIED. The A32's switchable reference has no counterpart on a codec, so the tap strip's output gain has to be chosen on the board (or by a stuffing option, as the tap already is), with digital gain in `sbaudio` for the rest.
- **Clock integrity on a noisy board.** The boards switch relays and carry 90V ring. A switching transient already resets the MCP23017s through their /RESET line (`station_circuit.md` §9.4, `control.md` §6.2). A glitch on a shared BCLK or LRCK would corrupt every channel at once, not one. Receive the clocks with Schmitt-trigger buffers on each board, keep the clock traces away from the relay and ring circuitry, and give the codecs' own reset an RC filter.

## 5.2 The FPGA Hub

- The FPGA runs from one crystal and is the clock master for all eight codecs. It generates MCLK (12.288MHz), BCLK (6.144MHz for 4 channels × 32 bits × 48kHz) and LRCK (48kHz).
- **Stage 1:** the hub talks to the existing Digiface over four ADAT optical pairs, in place of the A32. The Digiface slaves its clock to an ADAT input. The returning ADAT data is then frequency-locked to the FPGA's own clock, so the receiver only has to find bit phase by oversampling, with no PLL or clock recovery. The PC side is unchanged: same card, same channel map, the monitor still on 33/34.
- **Stage 2 (optional):** a USB high-speed PHY on the hub, and the USB audio function in the FPGA, which removes the Digiface. Put the PHY footprint on the first hub board so this is a gateware change. Stage 2 must also provide the loudspeaker output: a ninth codec on the hub, or one channel of a board codec, and the audio program's monitor channel number changes with it.
- ADAT: 8 channels at 48kHz per lightpipe, NRZI coded, 12.288MHz bit rate (the same as a 256 × fs master clock). TOSLINK modules must be rated for that rate; some cheap ones are good only to about 6Mbps. Everlight PLT133 / PLR135 are believed to be 16Mbps parts (UNVERIFIED).

## 5.3 Between the Hub and Each Board

All 3.3V CMOS. Seven signals per board, plus ground:

| Signal | Direction | Rate | Purpose |
|---|---|---|---|
| MCLK | hub to board | 12.288MHz | codec master clock |
| BCLK | hub to board | 6.144MHz | bit clock |
| LRCK | hub to board | 48kHz | frame sync |
| SDIN A, SDIN B | hub to board | | playback data, one line per codec |
| SDOUT A, SDOUT B | board to hub | | capture data, one line per codec |

With the boards 1 inch apart:

- The three clocks can be bussed across all four boards from one buffered, series-terminated driver (about 33Ω at the source).
- Across the stack: 3 shared clocks, 16 data lines (4 per board) and interleaved grounds. That fits a 40-pin ribbon with one IDC connector per board and one for the hub.
- The three station boards are identical, so each selects its own four data lines with solder jumpers, set to match its address strap. The trunk board is one of a kind and can be wired to the fourth set.
- Round-trip delay is negligible against the 163ns bit period, so capture data needs no return clock.
- **Grounds.** The ribbon ties the four boards' logic grounds together, and that is a change. The boards' 24V supply is star-wired from the PSU so that loop current, about 1.5A with every station off-hook, never returns through a conductor the boards share (`station_circuit.md` §10.1). The ribbon's grounds must carry no supply current, and the boards' logic ground and the line side must stay separated as today, by the transformers. In stage 1 the optical links isolate the boards from the PC; in stage 2 USB ground reaches them, so the hub should isolate USB or the PC's ground should be checked against the boards'.

## 5.4 Codec Control

- **From the ESP32, over the existing I²C bus.** This keeps an I²C master out of the FPGA, and the ESP32 already configures, monitors and recovers every chip on the bus. It is a firmware change, in `control.md`.
- **Address collision.** The AK4619 has one address-select pin, so two I²C addresses (UNVERIFIED). Eight codecs on one bus collide.
  - Recommended: a 2-channel I²C switch on each board, addressed by the board's strap, with that board's two codecs behind it. TCA9543A is a candidate (UNVERIFIED: two address pins, four addresses, 0x70–0x73). That range does not collide with the MCP23017s at 0x20–0x23. The trunk board's switch is wired to the fourth address, as its expander is.
  - Prototype shortcut: if all eight codecs get identical register writes, the four "A" codecs can share one address and the four "B" codecs the other. That loses per-board control and meaningful read-back.
- **Codec reset and power-down cannot come from the MCP23017s:** every pin is in use on every board (§2). Hold the codecs in reset until their supplies are up with an RC or a supervisor, or have the hub drive their reset, since the hub owns their clocks anyway.
- **Configuration after a reset.** Bus traffic for setup is a few hundred bytes at boot, not a polling load. But the firmware learned the hard way that a chip on these boards can reset unseen and lose its configuration (`control.md` §6.4). A codec that resets mid-game would go silent or come back at default gain. The firmware should read back one codec register per poll cycle, as it reads IPOLA on 0x22, and reconfigure on a mismatch.

## 5.5 Gateware for Stage 1

Mark has not programmed an FPGA before. Stage 1 is a reasonable first project:

1. Clock divider: MCLK, BCLK and LRCK from one oscillator.
2. TDM shift registers for 8 codecs.
3. ADAT transmitter ×4: a framed NRZI shift register.
4. ADAT receiver ×4: oversample, pick phase, deframe. The only block that takes real thought.

Plain Verilog, a testbench for every block, simulated before hardware. Lattice ECP5 or iCE40, which have open toolchains and are used by most of the open audio FPGA projects. Prototype on a cheap dev board wired to one interface board before laying out the hub.

**Checking it.** The project already has the tests: `tools/pilot_loopback_test` measures level, noise floor, THD, crosstalk and xruns through any converter (`audio-io.md`), and the pilot detector's own purity check shows at once whether the codecs share the PC's clock (`audio.md` §15). Run both on the dev-board prototype and compare against `audio-io.md`'s numbers.

# 6. Open Questions

1. Can the Digiface USB be set to sync to an ADAT input from Ubuntu? There is no TotalMix on Linux (`audio.md` §4). If the setting cannot be made, or kept, the FPGA must recover the Digiface's clock, which is harder. Find out which unit is the clock master today: if it is the A32, the Digiface already syncs to ADAT and stage 1 needs nothing new.
2. AK4619 datasheet: TDM slot format and BCLK rate in TDM mode; MCLK requirements; the exact I²C addresses; differential or single-ended I/O and full-scale levels; whether two codecs can share one TDM line (not assumed here).
3. How the boards would carry a ribbon connector and where a hub board would sit physically. Today each board's audio leaves on DB25s and its I²C on the daisy-chain cable.
4. The analog front end between each strip's transformer and the codec pins (§5.1), and whether the tap strip and station 24 need anything different from the rest.
5. What happens on loss of the optical link: mute the codec outputs so a bumped fibre does not put noise on the lines.
6. The FPGA part and package, including whether it can be hand-assembled.
7. The loudspeaker output in stage 2 (§5.2).

# 7. Rough Cost (Prices Seen 2026-11-29)

- Today: Ferrofish A32 Pro $2,999 + RME Digiface USB $629.
- Stage 1: the Digiface ($629, already owned), 8 codecs, an FPGA, 8 TOSLINK modules and a hub PCB. Parts in the tens of dollars beyond the Digiface, an estimate and not a quote, before the four board revisions the codecs need.
- Stage 2: parts only.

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

# 8. Revision History

## 8.2 Changes in Rev 2

— Checked against the project's documents, Mark's request, 2026-11-29. Corrections: the boards are three identical station boards and a different trunk board, not four identical boards; the audio program is C++, not C; the Digiface carries 34 playback channels, the loudspeaker on 33/34, which stage 2 must replace; 48kHz is required by the pilot comb at 6.0–8.9kHz and the 9kHz operator tone, so the 16kHz option is withdrawn; codec reset cannot come from spare MCP23017 outputs, because there are none. Additions: the pilot detector's dependence on one clock; the level plan the A32's per-channel references carry; clock integrity on boards that switch relays and carry ring; the star-wired ground the ribbon must respect; codec read-back after an unseen reset, as the firmware does for the expanders; the existing bench tools as the prototype's test; which unit is the clock master today. Restyled as the project's other documents.

## 8.1 Rev 1

— The handoff notes as written, 2026-11-29, in a session without the project's documents.
