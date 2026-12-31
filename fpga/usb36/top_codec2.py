"""USB36 with two-channel codec boards (docs/codec_board.md) on ex0 and ex1,
built as the audio board will be (docs/audio_board.md 5.5): one TDM engine
(tdm.py) clocks every codec, each port on its own pins, their frames cross to
USB together, and USB is paced by that engine. Tiliqua's own codec is not in
the audio path; it is kept only for the status LEDs.

USB channels, both directions, from CODECS:
  4-7    the board on ex0, its four TDM slots: its channel 1 is slot 0, USB 4,
         and its channel 2 slot 1, USB 5; 6-7 are its unused ADC2 and DAC2
  8-11   the board on ex1, the same: channels 1 and 2 on USB 8 and 9
  35, 34 IN only: the ex0 and ex1 boards' status words (16 bits, the top of
         the sample)
           bit 0  codec acknowledged its configuration write
           bit 1  register read-back finished
           bit 2  register read-back matched the configuration
           bits 8-15  failed I2C transactions, saturating at 255
  others loop back in the gateware, one frame each way per codec frame

A board missing from its port is retried about once a second, and its status
word reads 0x0003, the read-back done and not matching (an open SDA reads as an
acknowledge); the rest runs as usual.

When nothing has played over USB for 10 ms, the codecs' outputs are silent.
(They once looped their inputs back; with a line on a channel, which hears its
own transmit, that oscillated.)

LEDs on Tiliqua's out jacks, ex0's board on out3 and out2, ex1's on out1 and
out0: out3/out1 green = configuration acknowledged, red = not; out2/out0 green
= read-back matched, red = mismatch, dark until read-back has run.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from amaranth import *
from amaranth.lib import cdc, wiring

from ak4619 import BareAK4619
from tdm import TDMCodecs
from tiliqua import usb_audio
from tiliqua.build.cli import top_level_cli
from tiliqua.build.types import BitstreamHelp
from tiliqua.periph import eurorack_pmod
from tiliqua.platform import RebootProvider

N = 36
# (PMOD port, first USB channel, status word channel) for each codec, in TDM
# engine order.
CODECS = [(0, 4, 35), (1, 8, 34)]
STATUS = sorted(st for _, _, st in CODECS)


class USBAudio36Codec2Top(Elaboratable):
    bitstream_help = BitstreamHelp(
        brief="36in + 36out USB, codec board on ex0 at ch 4-5.",
        io_left=['']*8, io_right=['']*6)

    def __init__(self, clock_settings):
        super().__init__()
        self.clock_settings = clock_settings

    def elaborate(self, platform):
        m = Module()
        m.submodules.car = car = platform.clock_domain_generator(self.clock_settings)
        m.submodules.reboot = reboot = RebootProvider(car.settings.frequencies.sync)
        m.submodules.btn = cdc.FFSynchronizer(platform.request("encoder").s.i, reboot.button)

        # Tiliqua's own codec: LEDs only, its audio unused.
        m.submodules.pmod0_provider = prov0 = eurorack_pmod.FFCProvider()
        m.submodules.pmod0 = pmod0 = eurorack_pmod.EurorackPmod(self.clock_settings.audio_clock)
        wiring.connect(m, pmod0.pins, prov0.pins)
        m.d.comb += pmod0.codec_mute.eq(reboot.mute)

        # The codecs: one TDM engine, and each codec's control on its own port.
        m.submodules.tdm = tdm = TDMCodecs(len(CODECS))
        ctls = []
        for k, (port, _, _) in enumerate(CODECS):
            prov = eurorack_pmod.PMODProvider(port)
            ctl = BareAK4619(self.clock_settings.audio_clock)
            m.submodules[f"ex{port}_provider"] = prov
            m.submodules[f"ex{port}"] = ctl
            wiring.connect(m, ctl.i2c, prov.pins.i2c)
            m.d.comb += [
                prov.pins.pdn_d.eq(ctl.pdn_d),
                prov.pins.pdn_clk.eq(0),
                prov.pins.i2s.mclk.eq(tdm.mclk),
                prov.pins.i2s.bick.eq(tdm.bick),
                prov.pins.i2s.lrck.eq(tdm.lrck),
                prov.pins.i2s.sdin1.eq(tdm.sdin[k]),
                tdm.sdout[k].eq(prov.pins.i2s.sdout1),
                ctl.codec_mute.eq(reboot.mute),
            ]
            ctls.append(ctl)

        m.submodules.usbif = usbif = usb_audio.USB2AudioInterface(
            audio_clock=self.clock_settings.audio_clock, nr_channels=N)

        # Everything is paced by the TDM engine: each ADC frame taken by USB
        # pulls exactly one frame from USB out (see top.py).
        dac = [Signal.like(usbif.o.payload[0]) for _ in range(N)]
        dac_valid = Signal()
        tick = Signal()
        m.d.comb += [
            tick.eq(tdm.o.valid & usbif.i.ready),
            tdm.o.ready.eq(usbif.i.ready),
            usbif.i.valid.eq(tdm.o.valid),
            usbif.o.ready.eq(tick),
        ]
        m.d.sync += dac_valid.eq(0)
        with m.If(tick & usbif.o.valid):
            m.d.sync += dac_valid.eq(1)
            for n in range(N):
                m.d.sync += dac[n].eq(usbif.o.payload[n])

        # USB OUT is idle when no frame has come for 480 ticks (10 ms).
        idle_cnt = Signal(range(481), init=480)
        out_idle = Signal()
        with m.If(tick):
            with m.If(usbif.o.valid):
                m.d.sync += idle_cnt.eq(0)
            with m.Elif(idle_cnt != 480):
                m.d.sync += idle_cnt.eq(idle_cnt + 1)
        m.d.comb += out_idle.eq(idle_cnt == 480)

        # Codec channels to and from USB; silence to the DACs when USB is idle.
        m.d.comb += tdm.i.valid.eq(dac_valid | (tick & out_idle))
        codec_ch = set()
        for k, (_, base, _) in enumerate(CODECS):
            for s in range(TDMCodecs.SLOTS):
                ch = base + s
                codec_ch.add(ch)
                m.d.comb += [
                    usbif.i.payload[ch].eq(tdm.o.payload[k * TDMCodecs.SLOTS + s]),
                    tdm.i.payload[k * TDMCodecs.SLOTS + s].eq(Mux(out_idle, 0, dac[ch])),
                ]

        # Loopback channels.
        for n in range(N):
            if n not in codec_ch and n not in STATUS:
                m.d.comb += usbif.i.payload[n].eq(dac[n])

        # Status words, one per codec, in the top 16 bits of the sample
        # whatever its width (TILIQUA_ASQ_WIDTH).
        raw = usbif.i.payload.as_value()
        w = raw.shape().width // N
        for ctl, (_, _, st) in zip(ctls, CODECS):
            m.d.comb += raw[st*w:(st+1)*w].eq(Cat(C(0, w - 16),
                ctl.cfg_ack, ctl.readback_done, ctl.readback_ok, C(0, 5), ctl.nacks))

        # Status LEDs, Tiliqua's out jacks in manual mode: the first codec on
        # out3 (acknowledged) and out2 (read back), the second on out1 and out0.
        GREEN, RED = -100, 100
        m.d.comb += pmod0.led_mode.eq(0x0F)  # 1 = automatic: jacks 4-7 manual
        for ctl, (ack, rb) in zip(ctls, [(7, 6), (5, 4)]):
            m.d.comb += pmod0.led[ack].eq(Mux(ctl.cfg_ack, GREEN, RED))
            with m.If(ctl.readback_done):
                m.d.comb += pmod0.led[rb].eq(Mux(ctl.readback_ok, GREEN, RED))
            with m.Else():
                m.d.comb += pmod0.led[rb].eq(0)

        return m


if __name__ == "__main__":
    top_level_cli(USBAudio36Codec2Top, video_core=False)
