**Switchboard Game**

**Version 2: The Audio Board**

*Rev 20. The changes in each revision are in §9.*

The design document for the second version of the game's audio hardware: an audio board of our own in place of the Ferrofish A32, driven by an FPGA that is itself the USB audio interface, so the RME Digiface goes too. It began in a design discussion on 2026-11-29 in a session that did not have the project's documents; Rev 2 checked it against them, Rev 3 moves the codecs off the line boards and works out the cabling and the analog front end, Rev 4 puts in the codec's datasheet figures, Rev 5 makes USB on the audio board the plan, with the Digiface stage set aside, Rev 6 prototypes on Tiliqua's expansion ports, Rev 7 records a trial build showing 32 channels of USB audio fit the ECP5-25K, Rev 8 gives every channel the tap's output gain, Rev 9 adds a ninth codec for the loudspeaker, and Rev 10 records the plan for the board's layout. Nothing here has been built or tested. Items marked UNVERIFIED are from recollection, not from a datasheet or a measurement, and need checking before any schematic work. The AK4619VN figures are from its datasheet, AKM 200900082-E-00 of 2021/06, read from a third-party copy (§References); check them against AKM's own before the schematic.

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

**34 playback channels.** 32 circuits and the loudspeaker. The audio board, which drops the Digiface (§5.5), must provide the monitor output itself.

**Levels and headroom.** Per-channel output level matters: the tap's output needs about +1.6dBu for the operator tone, and a channel at a +4dBu-class full scale has about 2dB of headroom for it (`station_circuit.md` §7.9.3). The converters' noise floor sets the pilot detector's margin. Through the earlier ADA8200 the bench measured a −103dBFS noise floor and 74.6dB pilot-to-noise (`audio-io.md`). A replacement should match or beat that.

# 4. Options Considered and Rejected

| Option | Why not |
|---|---|
| 32 USB audio dongles | Possible, but: 32 free-running clocks, so the pilots drift off their bins and every cross-connection needs resampling or sample slipping; the stock kernel's sound-card limit (UNVERIFIED, check `CONFIG_SND_MAX_CARDS`); xHCI controllers run out of endpoints at roughly 15–30 devices; full-speed dongles need multi-TT hubs; mic-level mono inputs with bias voltage; fragile enumeration for an unattended exhibit. |
| 4× Behringer ADA8200 + Digiface | About $716 + $629. Works with no software change, and an ADA8200 was the bench converter before the A32 (`audio-io.md`). But 4U of rack and per-channel XLR, inputs on the front and outputs on the back. Mark rejected it for rack space and connectors. |
| 2× Ferrofish Pulse 16 + Digiface | $899–1,099 each. 2U, but TRS jacks instead of DB25, and it saves only about $800–1,200. |
| 4× used RME ADI-8 DS + Digiface | About $349 each used. Keeps DB25 (pinout UNVERIFIED; that model also carries TDIF on a DB25). 4U, discontinued gear. |
| Coolaudio V1401/V1402 ADAT chips per 8 channels | Viable. About $10–11 each, from one manufacturer and one small distributor. Needs clock recovery per chip. Set aside in favour of one FPGA. |
| Codecs on the line boards | Rev 1's proposal: two codecs on each station and trunk board, a ribbon of clocks and TDM data to an FPGA hub. Set aside at Rev 3 for an audio board of its own (§5.1); the reasons are there, and the design is kept in §5.8. |
| ESP32-P4 in place of the FPGA | Mark's question, 2026-12-23. Appealing: high-speed USB with its PHY on the chip, JLC can place it, and it reprograms over USB, so no module and no Tiliqua to program it. But it has three I²S controllers, each with one data line each way and TDM up to 16 slots (ESP-IDF I2S docs), and the AK4619 cannot share a data line: in TDM it takes the frame's first 4 slots with no offset setting, and drives SDOUT low in the rest (datasheet, audio interface format). Nine codecs need nine lines each way. It would take a codec with a slot offset and an output that lets go of the line, a new front end, and 36 channels over the P4's USB, which no one has shown: Espressif's own UAC component stops at 8 out and 4 in. The prototype on Tiliqua already carries 36 channels each way, 10 minutes without a fault (`fpga/README.md`). |

Nothing commercial matches the A32 on density, connectors and price together. The premium is roughly what 32 channels in 1U costs.

# 5. The Proposed Architecture

One audio board, a homemade A32: nine 4-channel codecs, eight for the circuits and one for the loudspeaker, the analog front ends, and an FPGA that clocks the codecs and is the USB interface (§5.5). The line boards connect to it by two twisted pairs per channel, receive and transmit, four Cat5 cables per board through adapters on their DB25s (§5.2).

## 5.1 An Audio Board, Not Codecs on the Line Boards

- **The four line boards barely change.** Codecs on the boards would mean revising and rebuilding all four, each with a new analog front end. Here they need only a connector adapter on each DB25, and no change to the boards themselves (§5.2).
- **The codecs stay away from the noise.** The line boards switch relays and carry 90V ring, and a switching transient already resets the MCP23017s through their /RESET line (`station_circuit.md` §9.4, `control.md` §6.2). That is a bad place for a 12MHz clock and a 100dB noise floor, and a glitch on a shared bit clock would corrupt every channel at once. The transformers and balanced cables keep all of that out of the converter today, and this keeps it that way.
- **No new ground problem.** The boards' 24V supply is star-wired from the PSU so that loop current, about 1.5A with every station off-hook, never returns through a conductor the boards share (`station_circuit.md` §10.1). A ribbon tying the boards' logic grounds together, as §5.8 needs, would undo that. Here the line side stays transformer-isolated and balanced, as now.
- **It can be tested on the bench**, with `pilot_loopback_test` and no switchboard, and swapped back for the A32 if it fails.
- **The I²C bus and the firmware are untouched.** The codecs are configured from the audio board itself (§5.4).

## 5.2 Cabling: Two Pairs per Channel, on Cat5

Mark's choice, 2026-12-26. The line boards stay as built, with their DB25s and the 1kΩ resistors Rx08–Rx11 on every strip, and the audio board's channels are balanced line inputs and outputs, as the A32's are. Codec2 was measured this way, on the strips as they are (`codec_board.md` §7 step 8). Each channel takes two pairs: receive from J104, transmit into J105, on both kinds of line board (`trunk_circuit.md` §8.2 has the same arrangement).

**The DB25 looms go.** They are bulky. In their place a small adapter board plugs into each DB25 and carries two RJ45s, four pairs each: strips 1–4 on one, 5–8 on the other. Eight DB25s, eight adapters, sixteen Cat5 cables. One adapter design serves J104 and J105 on station and trunk boards alike: all four boards have the TASCAM pinout on both (`station_circuit.md` §7.6, `trunk_circuit.md` §8.4). The adapter is `kicad/dbrjadapter`, Mark's design. Its DB25 is a right-angle male plug (`switchboard:db25_male`), as the line boards' are female.

**The pinout,** Mark's choice, 2026-12-28. The pairs are the T568B pairs in order, with hot on the striped wire of each, as tip is on the line jacks (`station_circuit.md` §7.7). Channel n is strip n on that board. The audio board's jacks use the same pins for the same signals, so polarity is as it was through the A32: reversing a pair would not hurt the pilot detector or the echo canceller, but every channel should match.

| RJ45 pin | Colour | Signal | DB25 pin, strips 1–4 jack | DB25 pin, strips 5–8 jack |
| --- | --- | --- | --- | --- |
| 1 | white/orange | channel 1 or 5 + | 24 | 18 |
| 2 | orange | channel 1 or 5 − | 12 | 6 |
| 3 | white/green | channel 2 or 6 + | 10 | 4 |
| 6 | green | channel 2 or 6 − | 23 | 17 |
| 5 | white/blue | channel 3 or 7 + | 21 | 15 |
| 4 | blue | channel 3 or 7 − | 9 | 3 |
| 7 | white/brown | channel 4 or 8 + | 7 | 1 |
| 8 | brown | channel 4 or 8 − | 20 | 14 |
| shield | | | 2, 5, 8, 11, 16, 19, 22, 25 | the same |

DB25 pin 13 is not connected. The eight DB25 ground pins and both jacks' shields are one node on the adapter, connected to nothing else; the line boards leave their DB25 grounds floating, so a shielded cable is grounded at the audio board alone.

**On the audio board**, two stacked 2×4 RJ45 blocks take the sixteen cables. Each codec's four channels have one receive cable and one transmit cable, a jack above the other (§5.4.2).

**Why two pairs and not one:**

- **No line board changes.** One pair meant 128 resistor changes over four boards, Rx08/Rx09 linked and Rx10/Rx11 out on every strip.
- **The A32 can come back.** The DB25s are untouched, so the old looms and the A32 plug in again without a change.
- **Each channel hears less of itself.** With the strips' network between transmit and receive, a channel's own transmit comes back about 10dB lower than through one pair, by estimate; the tap's tone and the echo canceller (`audio.md` §9.4) both have more room.
- **Any channel is a plain balanced input and output,** for uses other than a line board.

The cost is twice the pairs, sixteen cables where one pair needed eight, and two jacks per codec.

**Things to watch:**

- **Each cable carries one direction.** An adapter on J104 gives receive-only cables and one on J105 transmit-only cables, so a channel's full-level transmit never shares a cable with any channel's receive.
- **The four pairs are the four twisted pairs,** pins 1–2, 3–6, 5–4 and 7–8 (T568B), not adjacent pins: the table above.
- **Jacks without magnetics.** Many stacked RJ45s have Ethernet transformers and LEDs built in. Use plain ones.
- **PoE.** There is a PoE switch in the rack for the ESP32. An audio cable plugged into it by mistake should get nothing from a standard 802.3af/at port, since a transformer winding fails the 25kΩ detection signature. A passive PoE injector would put 24–48V straight onto the secondaries. Use a distinct cable colour and label both ends.
- **Crosstalk.** Twisted pairs at voice and pilot frequencies are very good, better than a DB25 loom. Measure it with `pilot_loopback_test`'s crosstalk matrix before trusting it.
- **Shielding.** The DB25s have a footprint for grounding their shells (R105/R106 on the station board, R102/R103 on the trunk board, unfitted), for ring transients that reach the converter in common mode through Tx01's interwinding capacitance (`station_circuit.md` §7.6). UTP has no shield. If ring clicks in the captured audio, use shielded STP with the shield grounded at the audio board's end only; shielded stacked jacks cost little more, so fit them from the start.

## 5.3 The Analog Front End

The A32 does a lot of work a bare codec does not: balanced line drive into a low load, +20dBu of output, switchable per-channel references, and protection. Per channel, from the pair:

```text
receive pair  ══ RC ─ clamp ─ bias to VCOM ─► codec ADC (diff)
transmit pair ══ DC block ◄─ op-amp driver (gain) ◄─ codec DAC (diff)
(each pair reaches the secondary through the strip's 1kΩ a leg, Rx08–Rx11)
```

**Receive, the pair to the ADC.**

1. **Input.** The AK4619's ADC inputs are differential (IN1P/IN1N to IN4P/IN4N), 25kΩ typical, 17kΩ minimum, with a full scale of 2.83Vpp, proportional to AVDD (0.858 × AVDD). The table gives it as "±2.83Vpp" for the differential input; measured on codec2, it is per pin, 5.66Vpp across the pair at 0dB gain: 4.3V RMS, +14.8dBu, at −6dB input gain (`codec_board.md` §4). The secondary floats, which suits a differential input. Bias the inputs as the datasheet's application circuit does, probably by coupling capacitors to internally biased inputs; not from VCOM, which the datasheet says must not be loaded. No ground connection is needed.
2. **Protection.** The analog inputs' absolute maximum is AVDD + 0.3V. In the ring overlap the secondary sees about 3V RMS (`station_circuit.md` §7.1), about ±4.5V peak, and ring transients can be faster and larger. So clamps are needed: clamp diodes to the rails on each input, behind the strip's 1kΩ and a small series resistor at the codec, as codec2 has (`codec_board.md` §3.3), or a low-capacitance TVS.
3. **Filtering.** A small RC — the strip's 1kΩ and a few nF — for RF and the codec's sampling images. The codec's digital decimation filter does the real anti-aliasing at 48kHz, so this part is easy.
4. **Level.** With no hybrid, each ADC hears its own transmit at full strength. Set the ADC's full scale at or above the DAC's level at the secondary, or the ADC clips on its own pilot and tone. The AK4619 has a gain amplifier ahead of each ADC, −6 to +27dB in 3dB steps, set per channel by register: an input trim in the chip that does on the receive side what the A32's switchable references did. At −6dB the full scale is +14.8dBu, measured, above anything the driver can send. Turn on the codec's high-pass filter on every ADC (register 0x0D), which takes out its DC offset.

**Transmit, the DAC to the pair. The hard direction.**

1. **Drive.** The AK4619's DAC outputs are single-ended (AOUT1L to AOUT2R), with a minimum AC load of 10kΩ and at most 30pF. The pair wants a balanced drive into about 2.6kΩ: 2kΩ in series with the line reflected through the transformer. So each channel needs a single-ended-to-differential driver, a dual op-amp or a fully differential amplifier: 32 of them.
2. **Level.** The DAC's full scale is 1.0V RMS, 2.83Vpp, about +2.2dBu, at each output pin, measured on codec2 (`codec_board.md` §4). A unity-gain single-to-differential driver doubles it, +6dB, to about +8.2dBu. The tap channel must put about +1.6dBu, 0.93V RMS, on the pair for the operator tone (`station_circuit.md` §7.9.3); the A32 does it at its +20dBu reference with 18dB of headroom, and +8.2dBu leaves 6.6dB. A 5V rail-to-rail differential driver swings about +12.8dBu (4.8Vpp a leg, 9.6Vpp across the pair). So **every channel gets the tap's gain**: a differential gain of 3.02, +9.6dB, for a full scale of +11.9dBu (3.05V RMS across the pair, 0.34–4.66V on each leg about a 2.5V bias), 10.3dB over the tap's tone. Codec2 measured it so, with 5.1kΩ and 10kΩ setting each leg's gain of 1.51. It is about the most a 5V supply allows. Every channel is then the same, any channel can be the tap, and there is no stuffing option. The station channels are turned down in software, `sbaudio`'s gain or the codec's digital volume, which is what the A32's per-channel references do today. The cost is about 10dB of output noise floor relative to signal on those channels, about 98dB of the DAC's 108dB left, far more than a telephone line shows; the pilot detector listens on the receive side and is not affected. A thump or a full-scale glitch reaches the line 10dB hotter, so the muting (item 4) matters more. Analog programmable gain per channel, a digital potentiometer or PGA, 32 of them, was considered and not taken: cost, area, another control bus and noise, for a gain that changes only with the hardware.
3. **DC blocking.** No DC may flow in the secondary, or it biases the core. A single-supply driver sits at mid-rail, and any offset between its two sides pushes current through a winding of a few tens of ohms. Use a coupling capacitor in each leg, or a differential driver with a servoed offset.
4. **Muting.** At power-up, power-down and on loss of USB or the host, the outputs must stay quiet. Otherwise every line gets a thump, which the operator hears in the headset and the audience hears through the loudspeaker. Use the codec's soft mute, with the FPGA holding the DACs muted until the clocks are stable. Codec2 measures quiet at every stop, and one 245mV click as the codec starts (§5.7, check 5).

## 5.4 Codecs and Their Control

- Nine AKM AK4619VN, eight for the circuits and one for the loudspeaker (§5.5), each a 4-channel 24-bit ADC with per-channel gain and a 4-channel 32-bit DAC, 8–192kHz, clock slave only, 32-pin QFN, a few dollars each at DigiKey. At 48kHz: ADC dynamic range 106dB and S/(N+D) 95dB typical, differential input; DAC dynamic range 108dB and S/(N+D) 91dB; interchannel isolation 105–110dB. All comfortably better than the −103dBFS floor and 74.6dB pilot-to-noise the detector was built on (§3).
- **Supplies.** AVDD, analog, 3.0–3.6V, 3.3V typical, about 20mA. TVDD, the digital interface and the input to an internal LDO, 1.7–3.6V, so 3.3V or 1.8V to match the FPGA's I/O bank, about 10mA. The LDO makes the 1.2V core itself and needs only its capacitor. The power-up order of AVDD and TVDD does not matter; PDN is held low until both are up. VCOM is an output at AVDD/2 and must not be loaded.
- Run them in TDM mode: each codec carries its four channels on one data pin in each direction.
- The Tiliqua and eurorack-pmod open hardware projects use the AK4619VN with an FPGA and have public gateware: a reference for register setup and the serial interface.
- **Control from the FPGA.** The AK4619 takes I²C at up to 400kHz or SPI at up to 7MHz; its CAD/CSN pin is the I²C address bit in one mode and the SPI chip select in the other. With every codec on one board, the FPGA configures them itself over SPI with a chip select each, which avoids the I²C address limit entirely. The I²C address is 0010000 in the datasheet's text, with CAD giving a second (0x10 and 0x11, to confirm), clear of the MCP23017s at 0x20–0x23. It holds the codecs in reset until their supplies and clocks are up. The FPGA checks the configuration as it runs, as the firmware does for the expanders (`control.md` §6.4): one checker goes round the nine codecs, one register of one codec every 0.11s, so each is checked about once a second and only one transaction is ever on the bus. A codec that reads wrong twice running is reset and configured again, alone, while the others play on, so each needs its own reset line, or failing the pins, its registers rewritten without a reset. On codec2 the registers do not survive a loss of the 3.3V and the codec gives no sign of it; on one board that is a supply dip or a static discharge rather than an unplugged ribbon. The prototype's gateware has the same checker (`fpga/ak4619.py`), over I²C.
- **Gain per channel.** On the receive side the codec's input gain amplifier, −6 to +27dB, set at configuration. On the transmit side there is no counterpart to the A32's switchable reference: the driver gain is fixed on the board, the same on every channel (§5.3), and the level per channel is set digitally.
- **TDM.** TDM128 and TDM256 modes; TDM128 at 48kHz carries four 32-bit slots on one data pin per direction at a 6.144MHz BCLK.

## 5.4.1 The Audio Board's Supplies

- 5V for the 32 output drivers;
- a clean, low-noise 3.3V for the codecs' AVDD, regulated on the board apart from the digital supplies;
- 3.3V or 1.8V for the codecs' TVDD and the FPGA's I/O bank that talks to them;
- the FPGA's own core and auxiliary supplies;
- the USB PHY's 3.3V and its own 1.8V or 1.2V, as its datasheet asks; USB's 5V is not used to power the board's audio.

## 5.4.2 The Audio Board's Layout

Mark's plan, 2026-12-03, worked out in discussion after codec2's layout (`codec_board.md`). Nothing is drawn yet.

**The arrangement.** A grid of 9 rows by 4 channels, one row per codec. The codecs stand in a column at one end of their rows, beside the digital bus from the FPGA. Each row's jacks are at the far end, two per codec, one above the other: a receive cable and a transmit cable, four pairs each, from the adapters on one line board's DB25s (§5.2). The rows' pitch at that end is then the stacked block's port pitch; take it from the chosen part. Digital stays on the FPGA side of the codecs, and analog stays on the jack side.

- **With the jack at the far end, every signal flows the same way.** Channel 1, next to the codec, has the long run to the jack. Channel 4 has the long run from the codec. Every channel's total trace is about one row long. With the jack at the codec end, channel 4 would carry both long runs.
- **The codec's pins suit it.** Sides 1 and 4 (pins 1–8, 25–32) are digital, and sides 2 and 3 are analog: inputs on pins 9–16, AOUTs on 22–25. Turn each codec so sides 2 and 3 face its channels. AOUT2R, pin 25, is the exception, at the corner of side 4.
- **Considered and not taken:**
  - The codec in the middle of its row, two channels each side. The connector runs remove most of the saving, and the FPGA's traces to the codec would have to cross channels.
  - Each channel as a lane running straight from codec to jack. That needs about 0.75" a lane, which puts the board at about two feet across.

**Crosstalk.** The codec's traces pass through the sections of the channels between it and the jack. Five rules make that safe:

1. **Six layers.**

   | Layer | Use |
   |---|---|
   | L1 | Parts |
   | L2 | GND |
   | L3 | Analog pass-through |
   | L4 | GND |
   | L5, L6 | Supplies, digital, crossings |

   A trace on L3 is shielded from the parts above by L2 and from the digital below by L4. Running under another channel's section in plan view is fine wherever solid ground lies between the layers. Never put a digital trace and an analog trace on adjacent layers without ground between them.
2. **A corridor.**
   - Reserve a strip along one side of each row on L3 for the pass-through bundle.
   - Keep it clear of vias, except where a channel's traces leave it at that channel's section.
   - Put a ground strip, stitched with vias, between rows.
3. **Spacing, not guard traces.**
   - Keep each receive pair tight and the same length, so what couples in is common-mode and the codec's differential input rejects it.
   - Keep one channel's traces about 3× the height to the plane away from the next channel's: about 0.6mm at 0.2mm dielectric (check JLC's 6-layer stackup). The single-ended AOUTs are the likelier aggressors and get the most room.
   - A GND pour on L3 fills every gap wide enough. Set it to remove islands, and add a ground via wherever a long fill strip has none. A guard trace costs about the same width and needs its own vias.
4. **A ground via beside every signal via.** A signal that changes layer moves its return current between planes, and that via is the return current's path.
5. **Low impedance on the long runs.**
   - Each long run should be a driven node, as on codec2: AOUT from the codec's output, and the receive pair from the line side.
   - The high-impedance parts stay at each channel's section: Cn04 and Rn06 at the op-amp input, and the receive network's resistors.
   - Rough scale: adjacent traces 10cm long have about 5pF between them. Into a 10kΩ node that is about −60dB at 3kHz and −44dB at 20kHz.

**Other details:**

- **At the jack, use the T568B pair order** (1-2, 3-6, 5-4, 7-8), so standard patch cables work, with the pins of §5.2's table. Pair 4-5 sits inside 3-6, so one crossing at each jack is unavoidable: make it a short hop on another layer, with its ground via. The codec's corner fan-out is the other unavoidable crossing.
- **MCLK, 12.288MHz,** runs the length of the codec column to nine loads.
  - Route it on an inner layer between grounds.
  - Fit a series resistor at the FPGA, as R12 on codec2.
  - Or drive it from several FPGA pins, one per group of codecs: 11 are spare after the indicators (§5.5).
- **The supply.** A driver at full scale into a line pulls a few mA from 5V. Give each channel its own decoupling, and a short path to a wide supply trace or pour.
- **USB, Mark's request, 2026-12-23.** USB 2.0 high speed, 480Mbit/s, not USB 3. The PHY and the FPGA's ULPI bus to it are on the Soldiercrab, so the only fast traces on this board are D+ and D− from the M.2 edge to the USB-C receptacle.
  - **A 90Ω differential pair,** to JLC's impedance calculator for the stackup, over unbroken ground.
  - **Short and direct.** The receptacle beside the M.2 socket, a few cm at most. D+ and D− matched within about 1mm, no stubs, no layer change if possible; if one is needed, both traces change together, with a ground via beside them.
  - **Away from the clocks.** Not near MCLK, BICK or LRCK, and not across the codec column.
  - **ESD protection,** a low-capacitance two-line part at the receptacle.
  - **USB-C as a device.** The receptacle's two D+ pins tied together, and its two D− pins; 5.1kΩ from each CC pin to ground; VBUS to the PHY's VBUS sense only, as the board has its own supply. The shield to ground directly or through an RC.
  - **Copy Tiliqua.** Its motherboard routes the same Soldiercrab's USB from the same M.2 socket to a USB-C receptacle, in open KiCad files.
- **Measure first.** On codec2, drive channel 1's transmit at full scale and read channel 2's receive. Its traces are short, so this is the floor set by the codec and front end. It tells how much isolation the long runs need.

## 5.5 The FPGA and USB

- The FPGA runs from one crystal and is the clock master for all nine codecs: MCLK 12.288MHz, BCLK 6.144MHz (4 channels × 32 bits × 48kHz), LRCK 48kHz. On one board these are short traces, not a cable.
- **USB on the audio board.** The FPGA is a USB Audio Class 2 device, 36 in and 36 out at 48kHz, which Linux's `snd-usb-audio` drives with no driver of its own. 36 channels × 32 bits × 48kHz is about 55Mbit/s each way, so it must be USB 2.0 high speed; an FPGA's own pins manage only full speed, so the board carries a ULPI PHY (USB3320 or similar) beside it. The board is the clock master and the host follows it, through the asynchronous feedback endpoint UAC2 provides. The PC sees one card on one clock, as now; the channel map changes only where the Digiface's own pair was.
- **36 channels is the limit at 32-bit samples.** A high-speed isochronous packet carries at most 1024 bytes per 125µs microframe. At 48kHz that is 6 sample frames on average, but with the host following the board's clock a packet sometimes carries 7, and the endpoint must allow for it: 36 × 4 bytes × 7 = 1008 bytes fits, 37 channels does not. Beyond 36, the samples go as 24 bits, 3 bytes, for up to 48 channels; the codecs are 24-bit anyway. High-bandwidth endpoints, up to three packets per microframe, are the other way, if LUNA supports them, which is not checked.
- **No Digiface.** That removes the ADAT links and their gateware, and the question of whether the Digiface will slave to an ADAT input from Ubuntu. It also removes the loudspeaker's output on 33/34. A ninth codec replaces it, Mark's choice, 2026-12-02, rather than giving up a trunk: the loudspeaker takes one of its four outputs, or two for stereo, and the rest of its outputs and inputs are spare. The loudspeaker stays in the one duplex stream on the board's clock; a separate USB DAC would be a second clock and a second stream. The audio program's monitor channel moves with it (`--monitor-ch`).
- **The loudspeaker's output,** Mark's choice, 2026-12-02. The loudspeaker's amplifier is already fed through a 600Ω transformer into its balanced XLR input, fitted at the cabinet 2026-10-30 (`audio.md` §10.1), so the board drives that transformer's primary and the cabinet is unchanged.
  - **The driver** is the circuits' own (§5.3), on the ninth codec's channel. One pair runs to the transformer's primary, and the primary is driven balanced, one leg to each end.
  - **Level and current.** Full scale is +11.9dBu, 3.05V RMS across the pair: the DAC's 1.0V RMS times the driver's differential gain of 3.02. Into 600Ω that is about 5mA RMS, which the TLV9062 handles. Since the load is 600Ω, +11.9dBu is also +11.9dBm, about 15mW. The loudspeaker never runs near full scale.
  - **One leg alone also works.** One leg to one end of the primary with the other end grounded, as today, gives 6dB less.
  - **Coupling capacitors: 47µF in place of the circuits' 10µF.** Two 10µF in series, 5µF, into 600Ω roll off below about 53Hz, fine for speech. 47µF a leg, 23.5µF in series, moves the corner to about 11Hz, for any file with bass. That is the only difference from a circuit channel.
- **Ground.** USB ground reaches the audio board. The line side is still isolated by the transformers.
- **Not from scratch.** USB audio in an FPGA has been done in the open: adat-usb2-audio-interface, a 32-channel UAC2 interface on a Cyclone IV that enumerates on Linux, and Tiliqua, an ECP5 with an AK4619 and a high-speed USB PHY, whose `usb_audio` gateware borrows from it. Both are in Amaranth, on the LUNA USB core (§References).
- **The FPGA as a module.** Soldiercrab, Tiliqua's FPGA module, is sold on its own: the ECP5-25K, the ULPI PHY, 32MB of RAM and 16MB of flash, in an M.2 socket, needing only 3.3V and JTAG. On the audio board it would leave the hardest parts to solder, the FPGA and the PHY, already assembled and tested, and the prototype's gateware would carry over unchanged. A trial build says the 25K part is big enough (§5.5.1). Its M.2 edge carries 47 user I/O at 3.3V, JTAG apart (Soldiercrab R3's map in Tiliqua's `platform.py`); nine codecs over SPI need 34: SDIN, SDOUT and a chip select each, MCLK, BICK, LRCK, the SPI clock and two data lines, and PDN.
- **Indicators,** Mark's choice, 2026-12-28. Steady LEDs only, which draw a constant current and stay out of the audio; no LEDs in the RJ45 blocks.
  - **USB,** one LED on its own FPGA pin, near the USB connector: off with no host or before the host configures the board; steady while audio streams both ways; a slow blink when connected with nothing playing, `sbaudio` stopped. Not per packet: at 8,000 packets a second that is always on.
  - **One per codec,** nine, each at the end of its codec's row of jacks, so a failed codec shows beside the channels it serves: lit when the codec failed its configuration or read-back. They hang on the codecs' SPI bus through two 74HC595 shift registers in a chain, one chip-select pin for all nine; the bus is quiet except when a codec is configured or an LED changes.
  - **Pins:** two, leaving 11 of the 13 spare, enough to split the clocks (§5.4.2).
  - **The host** also gets each codec's status over USB, for the logs and for checks from afar. The prototype carries it as a status word on channel 35, which on this board is the loudspeaker codec's, so it needs another home: open question 9.
- **Firmware updates through the Tiliqua,** Mark's choice, 2026-12-23. The audio board has no JTAG header and no programmer of its own. To update it, the Soldiercrab moves to the Tiliqua, the bitstream is written over the Tiliqua's dbg port to flash address 0, where the ECP5 loads it at power-up, and the module moves back. Two consequences:
  - **One module is enough.** The Tiliqua serves only as the programmer; its bootloader is not needed and is overwritten. A second Soldiercrab is needed only to use the Tiliqua as itself again, and would serve as a spare for the installed board.
  - **The pin map.** In the Tiliqua, the audio board's bitstream runs from power-up until it is overwritten, a few seconds. A pin the audio board drives must not be one the Tiliqua also drives: its codec's SDOUT, the encoder, the touch sensor, and the like. Put the audio board's outputs only on pins that are inputs or unconnected on the Tiliqua, the ex0 and ex1 PMOD pins first, checked against Soldiercrab R3's map in Tiliqua's `platform.py`.
- **The fallback** is an off-the-shelf XMOS xcore.ai 32×32 UAC2 board, with TDM to the codecs, if the USB gateware proves too much.
- **The Digiface stage, set aside at Rev 5.** Rev 1 to Rev 4 put four ADAT optical links to the existing Digiface first, which kept the PC side unchanged but needed an ADAT transmitter and receiver ×4 and the Digiface slaved to an ADAT input. It stays possible: the codec half of the board is the same either way.

## 5.5.1 The Trial Build: 32 Channels on an ECP5-25K

Built on portland on 2026-11-29 from Tiliqua's `usb_audio` design (commit c9efdf7) for Tiliqua R5 with Soldiercrab R3 (LFE5U-25F), with Tiliqua's own toolchain (Yosys and nextpnr-ecp5). The 32-channel variant keeps Tiliqua's codec on channels 0–3 and loops channels 4–31 back, so nothing is optimised away. The work is in `~/fpga/` on portland, not in this repository (`usb32/top.py`, `usb32/fifo_test.py`, and the Tiliqua clone's branch `usb32-test`).

| Build | Logic (LUTs) | Flip-flops | Block RAM | LUT RAM | 60MHz USB clock |
|---|---|---|---|---|---|
| Stock, 4 channels | 18% | 8% | 2/56 | 3% | 67.0MHz, passes |
| 32 channels, as written | 44% | 22% | 4/56 | 26% | 57.9MHz, fails |
| 32 channels, one FIFO in block RAM | 24% | 22% | 6/56 | 9% | 65.9MHz, passes |

- **The failure** was the 2048-entry byte FIFO in `channels_to_usb_stream.py`, built in LUT RAM; four more placement seeds failed too, at 55.5–58.2MHz. Changing `SyncFIFO` to `SyncFIFOBuffered`, two lines, puts it in block RAM.
- **Same behaviour.** A simulation of the block alone, 32 channels, 8 USB microframes, 48 sample sets, gave byte-identical output from both FIFOs, every channel in order and no set missing.
- **Room for the codecs.** About three quarters of the logic is free; TDM for eight codecs is a few hundred flip-flops, estimated, not built.
- **Not yet shown:** enumeration as a 32-channel device on Linux, glitch-free audio, and the feedback endpoint, all of which need hardware; and the rest of the USB path under simulation. The FIFO change could be offered upstream to Tiliqua.

## 5.6 Gateware

Mark has not programmed an FPGA before. In order:

1. Clock divider: MCLK, BCLK and LRCK from one oscillator.
2. TDM shift registers for the codecs.
3. Codec configuration over SPI, at reset, with the DACs muted until the clocks are stable.
4. USB Audio Class 2: the descriptors, the isochronous endpoints and the feedback endpoint, on the LUNA core. The block that takes real thought, and the one with the most existing code to start from.

Amaranth, the language of LUNA and both reference projects, with a simulation for every block before hardware, on a Lattice ECP5, which has an open toolchain (Yosys, nextpnr). Claude Code can write and simulate the gateware, build it, and flash a board plugged into portland; what it cannot do is see the hardware, so captures come from the AD3's logic analyzer.

## 5.7 Prototype First

On a dev board, not on the audio board: the FPGA side changes most while it is learned, and the audio board's analog layout should not be respun for it.

**Tiliqua** is the dev board. It is FPGA, codec and USB on one board, the audio board's design at small scale: an ECP5-25K and a high-speed USB PHY on its Soldiercrab module, one AK4619 on a eurorack-pmod board for synthesiser levels, and two PMOD-compatible expansion ports, ex0 and ex1, for up to 24 audio channels in all, an AK4619 board on each. It takes Eurorack power, ±12V on a 16-pin header, so the bench needs a small Eurorack supply or a bench supply wired to one. Cynthion (ECP5, USB high speed, LUNA's own board) is the other candidate, with no codec.

**A small codec board of our own** on ex0, assembled by JLCPCB: one AK4619VN, its supplies, and two channels of the §5.3 front end, both directions, so that one board tests **the tap strip**, board 3 strip 7, and an ordinary station strip. The tap is the worst case in both directions: the hot operator tone out, a receive 15dB down (`station_circuit.md` §7.9.3), and its own tone back at full strength; both channels are identical (§5.3).

- **Its PMOD connector has eurorack-pmod's pinout**, the codec's clocks, data, I²C and reset on a PMOD's 8 signals, so Tiliqua's existing gateware drives it unchanged and steps 2 and 3 below run on existing code. Codec control is then over I²C, as eurorack-pmod's is, not the SPI of §5.4; the audio board can still choose SPI.
- **Its own 5V.** A PMOD's 3.3V is shared with Tiliqua's own supply and good for about 100mA. The board takes 5V for the drivers and regulates the codec's AVDD itself (§5.4.1).

In order:

1. The dev board alone: clocks and a test pattern, checked on the AD3.
2. The codec board added: audio looped through the FPGA, no USB.
3. USB Audio Class 2 enumerating on portland.
4. Real audio through `sbaudio` on the two channels.

Then check:

- the noise floor, level, THD and crosstalk with `tools/pilot_loopback_test` against `audio-io.md`'s numbers;
- the tap's +1.6dBu out with headroom, and its tone returning unclipped;
- the pilot detector's own purity check, which shows at once whether the codec shares the PC's clock (`audio.md` §15);
- ring clicks, with a station rung on the same board.

If the tap passes, every other strip is easier.

**Where it stands, 2026-12-26.** Steps 1–4 are done but for `sbaudio` itself: Tiliqua carries 36 channels each way over USB, clean for 10 minutes on a short cable (`fpga/README.md`); codec2's levels are measured and its driver gain set; on board 3 the tap's tone returns unclipped, isolation is 90dB or better, and station 22 to trunk 2 works both ways, within software trims of the A32 (`codec_board.md` §4, §7 steps 7–8). Two pairs per channel is decided (§5.2).

**What remains,** to be sure of the design. Board 3 cannot be split between the A32 and codec2, as its DB25s carry all eight strips; with codec2 on it, its other stations are dead and boards 1 and 2 stay on the A32.

| # | Question | How | Switchboard |
|---|---|---|---|
| 1 | The operator tone through the switchboard: the tap's 9kHz to a station, a station's pilot and speech to the tap | codec2 on the tap and station 22; a cord from the tap to a station on board 1 or 2, on the A32; bench tools on both interfaces | yes |
| 2 | The ring overlap, ring into an off-hook station, the clamps' case | the same; the operator rings station 22 off-hook; capture codec2, and the AD3 on station 22's receive pair for the voltage (§7, question 3) | yes |
| 3 | The pilot detector: noise, THD, crosstalk, and the purity check that shows whether codec and USB share a clock | done 2026-12-26, `pilot_loopback_test` on Tiliqua, slots 1–2 on codec2: station 22's pilot −23.2dBFS over noise −102.0dBFS, 78.8dB against the 74.6 of §3, THD −92dBc; the tap's noise is trunk 3's pilot, over the Ethernet loop; crosstalk 74–84dB; tone offset 0.004ppm, one clock. It first found a gateware fault, ~90 one-frame slips a second on codec2's ADC, now fixed (`fpga/README.md`) | no |
| 4 | 24-bit samples | done 2026-12-26: USB36C2 carries 24 bits (`fpga/README.md`); station 22 idle −103 to −104dBFS, against −98 at 16 bits; a −100dBFS tone returns at −98.8 | no |
| 5 | Muting at power-up, power-down, and loss of USB or the host (§7, question 5) | done 2026-12-31, the AD3 across codec2's TX±, a 1kHz tone at −20dBFS (430mV peak) playing. Host program killed, interrupted or frozen: the tone stops, silence. USB pulled: the same, 9mV at most, gone in about 15ms; plugged back: nothing. Tiliqua off: 7mV at most. Tiliqua on: one 245mV click as the codec starts, mostly gone in 10ms, 15dB under the operator tone's peak, accepted. Codec2's 5V switched alone, its codec playing: bursts of 1.5V off and 1.9V on; the audio board's supplies come and go together, so to be measured there. A tone's start was ragged for its first 0.5ms, with one 1V spike: the last frame of the stream before was played first, and the buffer ran dry in the first few samples. Both fixed in the gateware (`fpga/playout.py`, `fpga/tiliqua-usb36.patch`) and measured 2027-01-01: four starts, all clean | no |
| 6 | Cat5 and the DB25 adapter: crosstalk and ring clicks (§7, question 4) | one adapter built; codec2 over Cat5; repeat 2 and 3 | for 2 |
| 7 | The loudspeaker channel into its 600Ω transformer at +11.9dBm (§5.5) | codec2's channel 2 into the monitor transformer: level and THD | no |
| 8 | More than one codec: shared clocks, separate data lines | done 2027-01-01, a second codec2 on ex1 with each channel's TX looped to its RX, the first on ex0 with the tap and station 22. Both codecs on the same frame: the delay between them the same within 0.0013 samples over 12 stream starts, and to 0.0002 after one codec's ribbon was pulled and replaced. The other codec took no notice of that: level unchanged, no click. Loop −2.4dB against −2.9 reckoned; crosstalk on the second board −85dB. A 10-minute 36-channel soak with both boards: no errors. The prototype's only test of scaling | no |
| 9 | The game on the new hardware | `sbaudio` on Tiliqua, the gateware moving codec2 to slots 22 and 23; the loopback channels look like idle circuits hearing their own pilots. Optional | for a real call |

Order: 5 on the bench; 1 and 2 in one switchboard session, with 7 if the monitor transformer is at hand; 6 when an adapter exists; 9 if wanted. Not testable on the prototype, and resting on the layout rules of §5.4.2: crosstalk among nine codecs on one board, and the USB pair's routing.

## 5.8 The Alternative Kept: Codecs on the Line Boards

Rev 1 and Rev 2's design, set aside at Rev 3 (§5.1), kept here in brief in case board revisions happen anyway:

- Two AK4619VN on each line board, in TDM, behind the board's own analog front end.
- An FPGA hub board, the clock master, bussing MCLK, BCLK and LRCK across the four boards from one buffered, series-terminated driver (about 33Ω at the source), with two SDIN and two SDOUT lines per board: 3 shared clocks and 16 data lines on a 40-pin ribbon with interleaved grounds. The station boards select their data lines with solder jumpers set to match their address straps; the trunk board is wired to the fourth set. Round-trip delay is negligible against the 163ns bit period, so capture data needs no return clock.
- Schmitt-trigger receivers for the clocks on each board, clock traces away from the relays and ring, and an RC on the codecs' reset.
- The ribbon's grounds must carry no supply current, against the star-wired supply (§5.1).
- Codec control from the ESP32 over the existing I²C bus, a firmware change: an I²C switch per board (TCA9543A a candidate, UNVERIFIED, at 0x70–0x73, clear of the expanders at 0x20–0x23), since the AK4619 has one address pin and so two I²C addresses (§5.4). Codec reset cannot come from the MCP23017s, every pin of which is used (§2). The firmware would read back one codec register per poll cycle and reconfigure on a mismatch.

# 6. Is It Worth It

On cost alone, no: the A32 and the Digiface are owned, and the game is not for sale, so the $3,600 is spent. What it buys is a smaller rig with eight thin cables in place of eight DB25 looms, a much cheaper second copy if there is ever one, and an FPGA project, which is reason enough if that appeals. USB in the FPGA is a bigger first FPGA project than the Digiface stage was, but it replaces both units, has working open designs to start from, and the board can still be swapped back for the A32 and the Digiface.

# 7. Open Questions

1. Whether Tiliqua's `usb_audio` gateware at 32 channels enumerates and runs glitch-free on Linux. It fits and meets timing on the 25K part (§5.5.1); that much is settled.
2. The AK4619 datasheet, from AKM itself: the input bias and coupling of the application circuit; the second I²C address; register read-back over SPI; TDM slot order and MCLK requirements. Rev 4 settled the rest (§5.3, §5.4).
3. The ring-overlap and ring-transient voltages actually reaching a secondary, measured, for the clamps of §5.3.
4. Crosstalk and ring clicks through Cat5 and the DB25 adapters (§5.2), measured on one adapter and cable before committing to them.
5. What happens on loss of USB, or of the host: settled 2026-12-31, the gateware plays silence within 10ms (§5.7, check 5).
6. The FPGA part and package, including whether it can be hand-assembled.
7. The loudspeaker output: settled at Rev 9, a ninth codec (§5.5).
8. **Tiliqua's USB2 with codec2 on ex0,** found 2026-12-24. With codec2 cabled to ex0 while Tiliqua loads a bitstream, stock or ours, USB2 never connects: the host sees no attempt at all. With the ribbon at ex0 but not at codec2's J1, or codec2 plugged in after the bitstream is running, USB2 works. The same with codec2's 5V on or off, and with its bench supply disconnected. No ex0 pin is shared on Tiliqua or is an ECP5 configuration pin. Cause unknown; to be found with a scope on Tiliqua's 3.3V and the ex0 lines while the FPGA configures. It matters here: the audio board's codecs are always present when its FPGA configures. Found 2026-12-25: codec2's J1 has its rows swapped (`codec_board.md` §2.1), so all of this was with FPGA pins wired to the wrong codec pins. With the header moved, the same day, USB2 connects with codec2 on ex0 from power-up and the codec configures: closed, the swap was the cause.
9. **Codec status to the host** (§5.5, indicators). The prototype puts it on channel 35, a codec channel here. Candidates: a USB control request the host polls, or a 37th IN channel if the packet allows it at 24-bit samples (§5.5).

# 8. Rough Cost (Prices Seen 2026-11-29)

- Today: Ferrofish A32 Pro $2,999 + RME Digiface USB $629.
- v2: 9 codecs, 32 op-amp drivers and the loudspeaker's, an FPGA, a USB PHY, the audio board's PCB, eight DB25-to-RJ45 adapters and sixteen Cat5 cables. Parts only, an estimate and not a quote; or an XMOS board in place of the FPGA and PHY.
- The prototype: a dev board and a small assembled codec board.

**References**

- AK4619VN product brief: https://mouser.com/datasheet/2/1431/Asahi_ak4619vn_Product_Brief-3476019.pdf
- AK4619VN datasheet, AKM 200900082-E-00 (2021/06), a third-party copy: https://allelcoelec.pt/datasheets.57/AK4619VN.pdf
- Tiliqua (AK4619 + ECP5 + USB high speed, open hardware, sold through Crowd Supply; `usb_audio` gateware): https://github.com/apfaudio/tiliqua
- eurorack-pmod (AK4619 gateware): https://github.com/schnommus/eurorack-pmod
- OpenCores ADAT feed-forward receiver (FPGA proven, 682 LEs): https://opencores.org/projects/adat_optical_feed_forward_receiver
- adat-usb2-audio-interface (Amaranth on LUNA, a custom board around a QMTech Cyclone IV core board, built with Quartus; enumerates class-compliant on Linux in 2- and 32-channel modes, 48kHz only): https://github.com/hansfbaier/adat-usb2-audio-interface
- Tiliqua's documentation (expansion ports, Soldiercrab, PMOD supply limit): https://apfaudio.github.io/tiliqua/
- Cynthion (ECP5, USB high speed, LUNA's board): https://github.com/greatscottgadgets/cynthion-hardware
- USB2 high-speed core (Amaranth, from LUNA): https://github.com/amaranth-farm/usb2-highspeed-core
- XMOS ADAT app note AN01004 (protocol description): https://www.xmos.com/download/XM-006829-PC-7
- XMOS lib_adat: https://github.com/xmos/lib_adat
- XMOS xcore.ai multichannel board manual (32×32 USB audio fallback): https://www.xmos.com/download/XCORE_AI-Multichannel-Audio-Platform-1V1-Hardware-Manual(1V1).pdf
- Coolaudio V1401 at Cabintech (ADAT encoder, fallback): https://cabintechglobal.com/v1401
- Coolaudio V1402 datasheet (ADAT decoder, fallback): https://www.coolaudio.com/docs/COOLAUDIO_V1402_DATASHEET.pdf

# 9. Revision History

## 9.20 Changes in Rev 20

— Two codecs, 2027-01-01 (§5.7, check 8 done): a second codec2 on ex1 keeps the same frame as the first, through stream starts and through losing its supply and being configured again.

## 9.19 Changes in Rev 19

— Levels corrected, 2026-12-31 (§5.3, §5.5; `codec_board.md` Rev 14): the DAC's full scale is the datasheet's 1.0V RMS at each pin, not half of it, and the ADC's is +14.8dBu at −6dB input gain. The driver's differential gain is 3.02, not 5, for a full scale of +11.9dBu; at 5 it clipped. Check 5, muting, done (§5.7): quiet at every stop, one small click at power-up. The register check made part of the design (§5.4): one checker in turn round the nine codecs, and a reset line for each.

## 9.18 Changes in Rev 18

— The ADC's full scale corrected, 2026-12-31 (§5.3; `codec_board.md` Rev 13): +8.5dBu at −6dB input gain, not +6.6dBu; codec2's receive readings of 2026-12-26, those of §5.7 included, are 1.92dB high, by a calibration left in the gateware. Pilot-to-noise and the transmit levels stand. The codecs' high-pass filters are to be on.

## 9.17 Changes in Rev 17

— The adapter's pinout, Mark's choice, 2026-12-28 (§5.2): the T568B pairs in order, hot on the striped wire, as tip is on the line jacks; the audio board's jacks the same. Both line boards confirmed TASCAM on J104 and J105. The adapter is `kicad/dbrjadapter`, with a male DB25 (`switchboard:db25_male`, new).

## 9.16 Changes in Rev 16

— Indicators, Mark's choice, 2026-12-28 (§5.5): a USB LED on its own pin, and one LED per codec at its row, driven through two 74HC595s on the SPI bus, one pin for all nine; no LEDs in the RJ45 blocks. 11 pins stay spare, enough to split the clocks (§5.4.2). Codec status to the host needs a home other than channel 35: open question 9.

## 9.15 Changes in Rev 15

— The pilot detector on Tiliqua, 2026-12-26 (§5.7, check 3 done): station 22's pilot-to-noise 78.8dB, THD −92dBc, one clock. The first run found codec2's ADC frames slipping a frame about 90 times a second, the gateware holding only the latest frame where the two codecs' frames cross into the USB clock together; a FIFO fixed it.

## 9.14 Changes in Rev 14

— 24-bit samples, 2026-12-26 (§5.7, check 4 done): the gateware's path was 16 bits; at 24, station 22's idle floor on codec2 is −103 to −104dBFS, against −98, and a −100dBFS tone returns at −98.8dBFS.

## 9.13 Changes in Rev 13

— Two pairs per channel, Mark's choice, 2026-12-26 (§5.2, rewritten; §5, §5.1, §5.3, §5.4.2, §7, §8). The line boards stay as built, the strips' 1kΩ network included, and the audio board's channels are balanced line inputs and outputs. The DB25 looms give way to an adapter on each DB25, two RJ45s of four pairs, sixteen Cat5 cables in all, into two stacked 2×4 RJ45 blocks on the audio board. Each cable carries one direction. One pair, and its 128 resistor changes, not taken; the A32 can still plug back in. Where the prototype stands, and the nine checks that remain, in order (§5.7).

## 9.12 Changes in Rev 12

— Levels measured on codec2, 2026-12-26 (§5.3; `codec_board.md` Rev 8): the DAC's full scale is 0.5V RMS at each pin, half what the datasheet's 2.83Vpp was taken to mean, and the ADC's 2.83Vpp is across the pair, +6.6dBu at −6dB input gain. The driver's differential gain goes from 3 to 5, +14dB, for +10.2dBu full scale, 8.6dB over the tap's tone; the loudspeaker channel's full scale is +10.2dBm into 600Ω. Question 2 no longer asks about the full scale.

## 9.11 Changes in Rev 11

— Renamed from `switchboard-v2-audio-io-handoff.md`, Mark's request, 2026-12-23: the audio board's design document, no longer a handoff; "the converter board" is now "the audio board" throughout. Firmware updates through the Tiliqua, Mark's choice, 2026-12-23 (§5.5): no JTAG header on the audio board; the module moves to the Tiliqua to be written. One module is enough; the pin map's outputs drive nothing the Tiliqua drives. Open question 8: Tiliqua's USB2 does not connect when codec2 is on ex0 while a bitstream loads; closed 2026-12-25, codec2's J1 rows were swapped. An ESP32-P4 in place of the FPGA, Mark's question, 2026-12-23, rejected (§4): the AK4619 cannot share a TDM data line, so nine codecs need nine lines each way and the P4 has three; 36 channels over its USB is unshown. USB routing (§5.4.2), Mark's request, 2026-12-23: a 90Ω pair from the M.2 edge to USB-C, short and matched, ESD, CC resistors; copy Tiliqua's.

## 9.10 Changes in Rev 10

— The audio board's layout, Mark's plan, 2026-12-03 (§5.4.2, new): 9 rows of 4 channels, the codec at one end of each row and its RJ45 at the other; six layers with the analog pass-through on L3 between ground planes; spacing and a ground pour rather than guard traces; a ground via beside every signal via; the long runs at low impedance; T568B at the jacks; MCLK along the codec column. A crosstalk measurement on codec2 first. The loudspeaker's output (§5.5), Mark's choice, 2026-12-02: the circuits' driver on the ninth codec, balanced into the 600Ω transformer already at the amplifier's input, with 47µF coupling capacitors for an 11Hz corner.

## 9.9 Changes in Rev 9

— The loudspeaker output, Mark's question, 2026-12-02 (§5.5, open question 7): a ninth codec, not a trunk given up, so the board has 36 channels each way. 36 is the most a high-speed isochronous packet carries at 32-bit samples, allowing for 7 frames in a microframe; 24-bit samples raise it to 48. Soldiercrab's edge has 47 user I/O, and nine codecs need 34. The board's description at the head of §5 no longer says the FPGA talks ADAT to the Digiface, left over from before Rev 5.

## 9.8 Changes in Rev 8

— One output gain for every channel, Mark's question on software gain, 2026-11-29 (§5.3, §5.4). The receive side already has software gain, the codec's input amplifier. On the transmit side every channel gets the tap's gain, a differential gain of 3 for about +11.7dBu full scale, and the station channels are trimmed digitally; the tap's stuffing option is gone. Rev 4's "+6dB and about +16dB on the tap" corrected: +16dB would drive a 5V driver into its rails below the DAC's full scale. Programmable analog gain considered and not taken.

## 9.7 Changes in Rev 7

— The trial build, Mark's request, 2026-11-29 (§5.5.1): Tiliqua's USB audio design at 32 channels fits the ECP5-25K at 24% of the logic and 6 of 56 block RAMs, and meets its 60MHz USB clock at 65.9MHz once one FIFO is moved to block RAM, a change shown in simulation not to alter its output. The Cyclone IV route is not needed. Open question 1 narrowed to what needs hardware.

## 9.6 Changes in Rev 6

— Prototyping on Tiliqua, Mark's question, 2026-11-29, from Tiliqua's documentation. Its two PMOD-compatible expansion ports take more AK4619 boards, up to 24 channels in all; the two-channel codec board goes on ex0 with eurorack-pmod's pinout, so Tiliqua's own gateware drives it, and takes its own 5V, the port's 3.3V being shared and limited to about 100mA. Tiliqua takes Eurorack ±12V. Soldiercrab, Tiliqua's ECP5 and USB PHY on an M.2 module, sold on its own, as a way to put the FPGA on the audio board without soldering it, with its size to check (§5.5, §5.7, §7).

## 9.5 Changes in Rev 5

— USB on the audio board is the plan, Mark's decision, 2026-11-29: the FPGA is a USB Audio Class 2 device with a ULPI PHY, and the Digiface goes, with its loudspeaker pair (§5.5). The Digiface stage, ADAT to the existing unit, is set aside and kept in brief. The gateware list loses the ADAT blocks and gains UAC2 on LUNA, in Amaranth (§5.6). The prototype is a dev board with an ECP5 and a high-speed USB PHY (Tiliqua or Cynthion) and a two-channel codec board of our own, assembled by JLCPCB, for the tap and a station strip, in four steps (§5.7). Open question 1, the Digiface's ADAT sync, gives way to whether existing USB audio gateware carries to 32 channels on an ECP5. The adat-usb2-audio-interface reference corrected: a Cyclone IV built with Quartus, not ECP5.

## 9.4 Changes in Rev 4

— The AK4619VN's datasheet figures, Mark's request, 2026-11-29, from a third-party copy of AKM 200900082-E-00 (2021/06): supplies (AVDD 3.0–3.6V, TVDD 1.7–3.6V, an internal 1.2V LDO, VCOM not to be loaded); ADC inputs differential, 25kΩ, 2.83Vpp full scale, a −6 to +27dB gain amplifier per channel, absolute maximum AVDD + 0.3V; DAC outputs single-ended, 2.83Vpp, about +2.2dBu, 10kΩ minimum load; I²C or SPI on one pin, TDM128 and TDM256; dynamic range and isolation. The transmit driver is single-to-differential, +6dB for every channel and about +16dB on the tap's, and the receive trim is the codec's own gain amplifier (§5.3, §5.4). The audio board's supplies (§5.4.1). The UNVERIFIED marks these settle are gone.

## 9.3 Changes in Rev 3

— An audio board, Mark's agreement, 2026-11-29. The codecs move off the line boards onto a board of their own with the FPGA (§5.1): the line boards barely change, the codecs stay away from relay and ring noise, the star-wired ground is kept, it can be bench-tested and swapped back, and the firmware is untouched. Codecs on the line boards become the alternative (§5.8). One twisted pair per channel, two Cat5 cables per board, Mark's idea: the strips' transmit and receive already meet at Tx01's secondary, so with Rx08/Rx09 linked and Rx10/Rx11 out, J104 carries the secondary, and a DB25-to-RJ45 adapter replaces the looms with no board revision (§5.2). The analog front end worked out (§5.3): bias, protection, filtering and level on receive; an op-amp driver with gain, DC blocking and muting on transmit. Codec control from the FPGA (§5.4). An XMOS board as the likely route for stage 2 (§5.5). Prototype one channel on the tap strip first (§5.7). An assessment (§6). Open questions on measured ring voltages and Cat5 crosstalk.

## 9.2 Changes in Rev 2

— Checked against the project's documents, Mark's request, 2026-11-29. Corrections: the boards are three identical station boards and a different trunk board, not four identical boards; the audio program is C++, not C; the Digiface carries 34 playback channels, the loudspeaker on 33/34, which stage 2 must replace; 48kHz is required by the pilot comb at 6.0–8.9kHz and the 9kHz operator tone, so the 16kHz option is withdrawn; codec reset cannot come from spare MCP23017 outputs, because there are none. Additions: the pilot detector's dependence on one clock; the level plan the A32's per-channel references carry; clock integrity on boards that switch relays and carry ring; the star-wired ground the ribbon must respect; codec read-back after an unseen reset, as the firmware does for the expanders; the existing bench tools as the prototype's test; which unit is the clock master today. Restyled as the project's other documents.

## 9.1 Rev 1

— The handoff notes as written, 2026-11-29, in a session without the project's documents.
