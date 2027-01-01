"""Playout: USB's OUT frames to the DACs, one per tick of the codecs' clock.

When no frame has come for IDLE ticks (10 ms) the stream has stopped, and the
frames out are silence. When one starts, silence goes on for PREFILL more
ticks, so that the host's next packet arrives before the first is used up. USB
brings 6 frames every 125 us; played from the first one, the FIFO ran dry
several times in the first half millisecond, a silent frame each time.
"""
from amaranth import *
from amaranth.lib import data, stream, wiring
from amaranth.lib.wiring import In, Out

from tiliqua.dsp import ASQ


class Playout(wiring.Component):

    IDLE = 480
    PREFILL = 4

    def __init__(self, nr_channels):
        frame = data.ArrayLayout(ASQ, nr_channels)
        super().__init__({
            "i":     In(stream.Signature(frame)),   # from USB
            "tick":  In(1),                         # one per codec frame
            "frame": Out(frame),                    # held until the next
            "valid": Out(1),                        # one pulse per new frame
        })

    def elaborate(self, platform):
        m = Module()
        idle_cnt = Signal(range(self.IDLE + 1), init=self.IDLE)
        fill = Signal(range(self.PREFILL + 1))
        primed = Signal()
        m.d.comb += [
            primed.eq(fill == self.PREFILL),
            self.i.ready.eq(self.tick & primed),
        ]
        m.d.sync += self.valid.eq(0)
        with m.If(self.tick):
            with m.If(self.i.valid):
                m.d.sync += idle_cnt.eq(0)
                with m.If(~primed):
                    m.d.sync += fill.eq(fill + 1)
            with m.Elif(idle_cnt != self.IDLE):
                m.d.sync += idle_cnt.eq(idle_cnt + 1)
            with m.Else():
                m.d.sync += fill.eq(0)

            with m.If(primed & self.i.valid):
                m.d.sync += [self.frame.eq(self.i.payload), self.valid.eq(1)]
            with m.Elif(~primed | (idle_cnt == self.IDLE)):
                m.d.sync += [self.frame.as_value().eq(0), self.valid.eq(1)]
        return m
