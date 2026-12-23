"""Size test: Tiliqua's USB2 audio interface at 36 in / 36 out.

Channels 0-3 go to and from Tiliqua's own codec; channels 4-35 loop back,
paced by the codec's sample clock.
"""
from amaranth import *
from amaranth.lib import cdc, wiring

from tiliqua import usb_audio
from tiliqua.build.cli import top_level_cli
from tiliqua.periph import eurorack_pmod
from tiliqua.build.types import BitstreamHelp
from tiliqua.platform import RebootProvider

N = 36

class USBAudio36Top(Elaboratable):
    bitstream_help = BitstreamHelp(brief="USB soundcard size test, 36in + 36out.",
                                   io_left=['']*8, io_right=['']*6)

    def __init__(self, clock_settings):
        super().__init__()
        self.clock_settings = clock_settings

    def elaborate(self, platform):
        m = Module()
        m.submodules.car = car = platform.clock_domain_generator(self.clock_settings)
        m.submodules.reboot = reboot = RebootProvider(car.settings.frequencies.sync)
        m.submodules.btn = cdc.FFSynchronizer(platform.request("encoder").s.i, reboot.button)

        m.submodules.pmod0_provider = prov = eurorack_pmod.FFCProvider()
        m.submodules.pmod0 = pmod0 = eurorack_pmod.EurorackPmod(self.clock_settings.audio_clock)
        wiring.connect(m, pmod0.pins, prov.pins)
        m.d.comb += pmod0.codec_mute.eq(reboot.mute)

        m.submodules.usbif = usbif = usb_audio.USB2AudioInterface(
            audio_clock=self.clock_settings.audio_clock, nr_channels=N)

        # Everything is paced by the codec: each ADC frame taken by USB pulls
        # exactly one frame from USB out. Its channels 0-3 go to the codec, and
        # 4-35 return to USB in with the next ADC frame. (Latching every USB
        # transfer instead samples a bursty stream: the codec's input FIFO takes
        # a whole microframe at once, so only its last frame survived.)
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
        m.d.comb += pmod0.i_cal.valid.eq(dac_valid)
        for n in range(4):
            m.d.comb += [
                pmod0.i_cal.payload[n].eq(dac[n]),
                usbif.i.payload[n].eq(pmod0.o_cal.payload[n]),
            ]
        for n in range(4, N):
            m.d.comb += usbif.i.payload[n].eq(dac[n])
        return m

if __name__ == "__main__":
    top_level_cli(USBAudio36Top, video_core=False)
