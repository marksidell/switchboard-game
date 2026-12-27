"""USB36 with the two-channel codec board (docs/codec_board.md) on ex0.

USB channels, both directions:
  0-3    Tiliqua's own codec (jacks in0-3 / out0-3)
  4-5    the codec board's channel 1 and channel 2
  6-34   loop back in the gateware, paced by the codec frame tick
  35     IN only: status word (16 bits, the top of the 32-bit USB sample)
           bit 0  codec acknowledged its configuration write
           bit 1  register read-back finished
           bit 2  register read-back matched the configuration
           bits 8-15  failed I2C transactions, saturating at 255

When nothing has played over USB for 10 ms, the codec board's outputs are
silent. (They once looped its inputs back, for codec_board.md 7 step 5; with
a line on a channel, which hears its own transmit, that oscillated.)

LEDs on Tiliqua's out3 and out2 jacks: out3 green = configuration
acknowledged, red = not; out2 green = read-back matched, red = mismatch, dark
until read-back has run.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from amaranth import *
from amaranth.lib import cdc, wiring
from amaranth.lib.fifo import SyncFIFOBuffered

from ak4619 import BareAK4619
from tiliqua import usb_audio
from tiliqua.build.cli import top_level_cli
from tiliqua.build.types import BitstreamHelp
from tiliqua.periph import eurorack_pmod
from tiliqua.platform import RebootProvider

N = 36
EX = 4          # first USB channel of the codec board
STATUS = N - 1  # status word channel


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

        # Tiliqua's own codec.
        m.submodules.pmod0_provider = prov0 = eurorack_pmod.FFCProvider()
        m.submodules.pmod0 = pmod0 = eurorack_pmod.EurorackPmod(self.clock_settings.audio_clock)
        wiring.connect(m, pmod0.pins, prov0.pins)
        m.d.comb += pmod0.codec_mute.eq(reboot.mute)

        # The codec board on ex0.
        m.submodules.ex0_provider = prov1 = eurorack_pmod.PMODProvider(0)
        m.submodules.ex0 = ex0 = BareAK4619(self.clock_settings.audio_clock)
        wiring.connect(m, ex0.pins, prov1.pins)
        m.d.comb += ex0.codec_mute.eq(reboot.mute)

        m.submodules.usbif = usbif = usb_audio.USB2AudioInterface(
            audio_clock=self.clock_settings.audio_clock, nr_channels=N)

        # Everything is paced by Tiliqua's own codec: each ADC frame taken by
        # USB pulls exactly one frame from USB out (see top.py).
        dac = [Signal.like(usbif.o.payload[0]) for _ in range(N)]
        dac_valid = Signal()
        tick = Signal()
        m.d.comb += [
            tick.eq(pmod0.o_cal.valid & usbif.i.ready),
            pmod0.o_cal.ready.eq(usbif.i.ready),
            usbif.i.valid.eq(pmod0.o_cal.valid),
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

        # Tiliqua's codec: as top.py.
        m.d.comb += pmod0.i_cal.valid.eq(dac_valid)
        for n in range(4):
            m.d.comb += [
                pmod0.i_cal.payload[n].eq(dac[n]),
                usbif.i.payload[n].eq(pmod0.o_cal.payload[n]),
            ]

        # The codec board: its ADC frames go through a FIFO, one out per
        # tick. It runs on the same audio clock as Tiliqua's codec, a few
        # cycles apart, and the two cross into this domain separately, so
        # which arrives first varies; holding only the latest frame sent a
        # frame early about 90 times a second. Popping starts once two frames
        # are in, so at a tick there is always one; with no tick the FIFO is
        # kept from filling. Its DAC is fed once per tick from USB or, when
        # USB is idle, with silence. (It once looped its own inputs back when
        # idle; with a line on a channel, which hears its own transmit, that
        # oscillates.)
        m.submodules.ex_fifo = ex_fifo = SyncFIFOBuffered(
            width=len(ex0.o_cal.payload.as_value()), depth=8)
        primed = Signal()
        m.d.comb += [
            ex_fifo.w_data.eq(ex0.o_cal.payload.as_value()),
            ex_fifo.w_en.eq(ex0.o_cal.valid),
            ex0.o_cal.ready.eq(1),
            ex_fifo.r_en.eq((tick & primed) | (ex_fifo.r_level >= 5)),
        ]
        with m.If(ex_fifo.r_level >= 2):
            m.d.sync += primed.eq(1)
        ex_frame = Signal.like(ex0.o_cal.payload)
        with m.If(tick & primed & ex_fifo.r_rdy):
            m.d.sync += ex_frame.eq(ex_fifo.r_data)
        ex_adc = [ex_frame[k] for k in range(2)]
        m.d.comb += ex0.i_cal.valid.eq(dac_valid | (tick & out_idle))
        for k in range(2):
            m.d.comb += [
                usbif.i.payload[EX + k].eq(ex_adc[k]),
                ex0.i_cal.payload[k].eq(Mux(out_idle, 0, dac[EX + k])),
            ]
        # Unused DAC2 slots: silence.
        for k in range(2, 4):
            m.d.comb += ex0.i_cal.payload[k].eq(0)

        # Loopback channels.
        for n in range(EX + 2, STATUS):
            m.d.comb += usbif.i.payload[n].eq(dac[n])

        # Status word.
        raw = usbif.i.payload.as_value()
        w = raw.shape().width // N
        # In the top 16 bits of the sample whatever its width (TILIQUA_ASQ_WIDTH).
        m.d.comb += raw[STATUS*w:(STATUS+1)*w].eq(Cat(C(0, w - 16),
            ex0.cfg_ack, ex0.readback_done, ex0.readback_ok, C(0, 5), ex0.nacks))

        # Status LEDs: Tiliqua's out3 (jack 7) and out2 (jack 6) in manual mode.
        GREEN, RED = -100, 100
        m.d.comb += pmod0.led_mode.eq(0x3F)
        m.d.comb += pmod0.led[7].eq(Mux(ex0.cfg_ack, GREEN, RED))
        with m.If(ex0.readback_done):
            m.d.comb += pmod0.led[6].eq(Mux(ex0.readback_ok, GREEN, RED))
        with m.Else():
            m.d.comb += pmod0.led[6].eq(0)

        return m


if __name__ == "__main__":
    top_level_cli(USBAudio36Codec2Top, video_core=False)
