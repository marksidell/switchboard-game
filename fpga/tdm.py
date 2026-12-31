"""One TDM engine for every AK4619 on the board, as the audio board has it
(docs/audio_board.md 5.5): the FPGA is the clock master, MCLK, BICK and LRCK
come from one divider and go to all the codecs, and each codec has only its
own SDIN and SDOUT.

TDM128, I2S compatible, 32-bit slots, four slots a frame: MCLK 12.288 MHz (the
audio clock itself), BICK 6.144 MHz, LRCK 48 kHz. Bit timing is that of
Tiliqua's I2STDM (tiliqua/periph/eurorack_pmod.py), which assumes registered
IO buffers on SDIN, SDOUT, BICK and LRCK, as Tiliqua's PMODProvider adds.

Every codec's frame is latched on the same LRCK and crosses into the sync
domain together, in one FIFO each way, so all channels stay in step. `o`
gives one ADC frame per LRCK frame, codec k's four slots at 4k..4k+3. `i`
takes one DAC frame per LRCK frame; when it has none ready at a frame's start,
the DACs get silence. Samples are raw codec counts, as ASQ.
"""
from amaranth import *
from amaranth.lib import data, stream, wiring
from amaranth.lib.fifo import AsyncFIFO
from amaranth.lib.wiring import In, Out

from tiliqua.dsp import ASQ


class TDMCodecs(wiring.Component):

    SLOTS = 4

    def __init__(self, n_codecs, fifo_depth=8):
        self.n = n_codecs
        self.fifo_depth = fifo_depth
        frame = data.ArrayLayout(ASQ, self.SLOTS * n_codecs)
        super().__init__({
            "mclk":  Out(1),
            "bick":  Out(1),
            "lrck":  Out(1),
            "sdin":  Out(n_codecs),
            "sdout": In(n_codecs),
            "o":     Out(stream.Signature(frame)),
            "i":     In(stream.Signature(frame)),
        })

    def elaborate(self, platform):
        m = Module()
        n, S = self.n, self.SLOTS
        W = ASQ.as_shape().width

        clkdiv = Signal(8)
        bit = Signal(5)
        bitsel = Signal(range(W))
        slot = Signal(2)
        m.d.audio += clkdiv.eq(clkdiv + 1)
        m.d.comb += [
            self.mclk.eq(ClockSignal("audio")),
            self.bick.eq(clkdiv[0]),
            self.lrck.eq(clkdiv[7]),
            bit.eq(clkdiv[1:6]),
            slot.eq(clkdiv[6:8]),
            bitsel.eq(W - 1 - bit),
        ]
        # A slot's sample is complete, and the next slot's DAC sample is due.
        strobe = Signal()
        m.d.comb += strobe.eq((bit == 30) & ~self.bick)

        m.submodules.adc_fifo = adc_fifo = AsyncFIFO(
            width=S * n * W, depth=self.fifo_depth, w_domain="audio", r_domain="sync")
        m.submodules.dac_fifo = dac_fifo = AsyncFIFO(
            width=S * n * W, depth=self.fifo_depth, w_domain="sync", r_domain="audio")
        m.d.comb += [
            self.o.payload.as_value().eq(adc_fifo.r_data),
            self.o.valid.eq(adc_fifo.r_rdy),
            adc_fifo.r_en.eq(self.o.ready),
            dac_fifo.w_data.eq(self.i.payload.as_value()),
            dac_fifo.w_en.eq(self.i.valid),
            self.i.ready.eq(dac_fifo.w_rdy),
        ]

        adc = [Signal(W, name=f"adc{j}") for j in range(S * n)]
        dac = [Signal(W, name=f"dac{j}") for j in range(S * n)]
        dac_new = Signal(S * n * W)
        dac_new_ok = Signal()
        m.d.comb += [
            dac_new_ok.eq(dac_fifo.r_rdy),
            dac_new.eq(Mux(dac_fifo.r_rdy, dac_fifo.r_data, 0)),
        ]

        # The frame's last slot: load the next DAC frame, and push the ADC
        # frame one cycle later, when its last sample is in.
        push = Signal()
        m.d.audio += push.eq(strobe & (slot == S - 1))
        m.d.comb += [
            adc_fifo.w_data.eq(Cat(*adc)),
            adc_fifo.w_en.eq(push),
        ]
        with m.If(strobe & (slot == S - 1)):
            m.d.comb += dac_fifo.r_en.eq(dac_new_ok)
            for j in range(S * n):
                m.d.audio += dac[j].eq(dac_new[j * W:(j + 1) * W])

        for k in range(n):
            sh = Signal(W, name=f"sh{k}")    # ADC sample shifting in
            cur = Signal(W, name=f"cur{k}")  # DAC sample shifting out
            sdin = Signal(name=f"sdin{k}")
            m.d.comb += self.sdin[k].eq(sdin)

            with m.If(strobe):
                with m.Switch(slot):
                    for s in range(S):
                        with m.Case(s):
                            m.d.audio += adc[k * S + s].eq(sh)
                            if s < S - 1:
                                m.d.audio += cur.eq(dac[k * S + s + 1])
                            else:
                                m.d.audio += cur.eq(dac_new[k * S * W:(k * S + 1) * W])

            # As I2STDM: clear before the slot, shift in on BICK high (data
            # stable; the input FF gives the one-bit offset), shift out on
            # BICK low, MSB first. I2STDM stops one bit early (bit < W - 1),
            # so its DACs never get the LSB; this sends all W.
            with m.If((bit == 30) & self.bick):
                m.d.audio += sh.eq(0)
            with m.If(self.bick):
                with m.If((bit > 0) & (bit <= W)):
                    m.d.audio += sh.eq(Cat(self.sdout[k], sh[:-1]))
            with m.Else():
                with m.If(bit < W):
                    m.d.audio += sdin.eq(cur.bit_select(bitsel, 1))
                with m.Else():
                    m.d.audio += sdin.eq(0)

        return m
