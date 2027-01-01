# FPGA gateware

Prototype gateware for the v2 audio interface (`docs/audio_board.md` §5.5–5.7), on a Tiliqua R5 (Soldiercrab R3, ECP5-25K).

- `usb36/top.py`: a 36-in, 36-out, 48 kHz USB Audio Class 2 device. Channels 0–3 go to and from Tiliqua's own codec; channels 4–35 loop back, paced by the codec's sample clock.
- `usb36/top_codec2.py`: two-channel codec boards (`docs/codec_board.md`) on ex0 and ex1, built as the audio board will be: one TDM engine clocks every codec, each port on its own pins, their frames cross to USB together, and USB is paced by that engine. Each codec is four USB channels, its four TDM slots: ex0's on 4–7 (its channels 1 and 2 are 4 and 5), ex1's on 8–11; the other channels loop back, and 35 and 34 are ex0's and ex1's status words. A port with no board is retried about once a second. Tiliqua's own codec is not in the audio path, only driving the LEDs: ex0's board on out3 and out2, ex1's on out1 and out0. With nothing playing over USB, the boards' outputs are silent. Each LED pair: configuration acknowledged, then register read-back matched; green good, red bad.
- `tdm.py`: the TDM engine, any number of codecs: MCLK, BICK and LRCK from one divider, one SDIN and SDOUT per codec, one FIFO each way for all their channels. Bit timing is Tiliqua's `I2STDM`'s, except that it sends the DAC's last bit, which `I2STDM` drops. `test/sim_tdm.py` loops each SDIN to its SDOUT and checks every frame, slot and bit.
- `ak4619.py`: control of that board's bare AK4619: PDN timing and its register list (differential inputs, −6 dB input gain, high-pass filters on) over I2C, with read-back, and a check of one register about once a second after that: a codec that has lost its registers (its ribbon unplugged, its 3.3V gone) is reset and configured again. `CodecChecker` goes round the codecs in turn, at the audio board's pace for nine. `test/sim_ak4619.py` simulates the start-up; `test/sim_check.py` runs it against a model of the codec's registers, through a bad read, lost registers and an unplugged board.
- `playout.py`: USB's OUT frames to the DACs. Silence when nothing plays, and four frames' wait when a stream starts, so that the FIFO does not run dry in the first half millisecond. `test/sim_playout.py` checks that a stream comes out whole, with nothing left from the one before.
- `tiliqua-usb36.patch`: our changes to Tiliqua's shared `usb_audio` code, against Tiliqua commit c9efdf7:
  - the packet size is capped at the 1024-byte high-speed limit, so more than 32 channels fit;
  - `ChannelsToUSBStream`'s FIFO is in block RAM, to meet 60 MHz;
  - each IN packet is sized by the frames waiting in the IN FIFO, not mirrored from the last OUT packet. The stock code pads a zero frame into the capture about every 10 s;
  - an OUT frame is written when its last channel arrives, not its first. The stock code puts channel 0 one frame ahead of the rest, and keeps a stream's last frame back to play at the start of the next: a spike, 1 V on codec2's line on 2026-12-31.

Tiliqua does not accept AI-assisted code in its shared libraries, so the patch stays here; the bug is reported upstream as an issue.

## Build and flash

Toolchain setup is Tiliqua's own (`gateware/docs/install.rst`); on eliza it is in `~/fpga` (`tooling.md`).

```
cd ~/fpga/tiliqua && git checkout -b usb36 c9efdf7 && git apply ~/s/sbgame/fpga/tiliqua-usb36.patch
cd gateware
../../pdm-venv/bin/pdm run ~/s/sbgame/fpga/usb36/top.py build --name USB36 --brief "36in + 36out, 0-3 codec, 4-35 loopback"
../../pdm-venv/bin/pdm flash archive build/usb36-r5/usb36-*.tar.gz --slot 6 --noconfirm
TILIQUA_ASQ_WIDTH=24 ../../pdm-venv/bin/pdm run ~/s/sbgame/fpga/usb36/top_codec2.py build --name USB36C2 --brief "36ch USB, codec boards on ex0 ch 4-7 and ex1 ch 8-11, 24-bit"
```

`TILIQUA_ASQ_WIDTH=24` carries 24-bit samples end to end; Tiliqua's default is 16, which truncates every sample between the codec and USB (codec2's idle noise read −98dBFS at 16 bits, −104dBFS at 24). The status word stays in the top 16 bits either way.

All the codecs' frames cross into the USB clock together, in one FIFO. On 2026-12-26 codec2 had its own crossing, beside Tiliqua's codec, which paced USB; the two crossings' order varied, and about 90 of codec2's frames a second went out one early. A tone's noise read −42dBFS, where it is now −102.

The 60MHz clock has little margin (61–65MHz), and some placements miss it. `--quiet` hides nextpnr's PASS lines, so a FAIL warning in the build output is the only sign. Try another placement seed: `AMARANTH_nextpnr_opts="--timing-allow-fail --seed 3"` (seed 3 has passed every build so far).

Keep Tiliqua's USB cable short. A cable of several metres gave CRC errors, a whole packet lost each time, about 25 a second on portland and a few in ten minutes on eliza; a short one gave none in ten minutes. If the board must sit far from the host, put a powered USB 2.0 hub near it.

USB-C to USB-C may not enumerate: no bitstream without a CPU sets the Tiliqua's TUSB322 to device mode (Tiliqua's xbeam firmware does). On 2026-12-24 one of eliza's USB-C ports gave nothing with it, stock build or ours; on 12-25 eliza's other one, and portland's, worked. An A-to-C cable always has. dbg has its own CC resistors and works either way.

Codec2 as built has J1's rows swapped (`docs/codec_board.md` §2.1); with them so, USB2 never connected while codec2 was on ex0, and the codec stayed in reset. With the header moved, codec2 can be connected from power-up. The driver retries the codec's configuration about once a second until the registers read back as written, so it can also be plugged in after the bitstream starts.

After a flash the bootloader autoboots the slot it last started; to start another, hold the encoder for 3 s and pick it.

## Soak test

`test/soak [seconds]` plays a known pattern to the Tiliqua and checks the
capture: channels 0-3 are sines through Tiliqua's codec (patch out0-3 to
in0-3), and the rest are counters looped back in the gateware. Which channels
are counters is `SOAK_CHANNELS`, first:end: `4:30` by default, for the
debugging build of 2026-12-22 that carried fault counters on 30-35 (missed IN
microframe, IN zero fill, IN FIFO discard, DAC FIFO full, ADC drop, DAC frame
missing; its changes are not kept), and `12:34` for USB36C2, whose 0-3 loop
back, which gets sines at -20 dBFS on 4-11 and logs the status words on 34-35. Default 600 s; results go
to `/tmp/tiliqua-soak-*`. Events in the first second are start-up and
those after the end of playback are the capture's tail. Needs `python3-numpy`.
