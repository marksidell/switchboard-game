"""Driver for a bare AK4619VN on a Tiliqua PMOD port: the two-channel codec
board of docs/codec_board.md.

Tiliqua's own EurorackPmod expects eurorack-pmod's other chips (EEPROM, LED
driver, jack detect, touch) and ties the codec's PDN to the mute. On this board
PDN goes straight to pin 9, so a mute would reset the codec and lose its
registers. This driver uses Tiliqua's I2S TDM core and calibrator unchanged
and does its own I2C:

  1. PDN low for ~17 ms, then high.
  2. ~140 ms for the input coupling capacitors to charge (datasheet 9.6)
     before the ADCs are powered up.
  3. Write registers 0x00-0x14 (CFG), then read them back and compare.
  4. Release reset (RSTN) and soft mute. After that the bus is quiet except
     when the mute changes.

If the configuration write is not acknowledged, or the read-back does not
match (no board on the port yet: with nothing on SDA the ECP5's default
pull-down reads as an acknowledge), wait ~1 s and start again from step 1,
so the board can be plugged in after the bitstream starts.

Status, for the top level to show: cfg_ack (the codec acknowledged the
configuration write), readback_done, readback_ok, and nacks (a saturating
count of failed transactions).
"""
from amaranth import *
from amaranth.lib import data, stream, wiring
from amaranth.lib.memory import Memory
from amaranth.lib.wiring import In, Out

from tiliqua.dsp import ASQ
from tiliqua.periph import i2c
from tiliqua.periph.eurorack_pmod import (EurorackPmodPinSignature, I2SCalibrator,
                                          I2STDM)


class BareAK4619(wiring.Component):

    ADDR = 0x10

    # Registers 0x00-0x14 at 48 kHz. eurorack-pmod's AK4619VN_CFG_48KHZ except:
    #   0x04, 0x05  input gain -6 dB on all four ADCs (codec_board.md 7, step 7)
    #   0x0B        all inputs differential (eurorack-pmod: single-ended)
    # Channel 1 is IN1P/N -> ADC1 Lch, TDM slot 0; channel 2 is IN2P/N -> ADC1
    # Rch, slot 1. AOUT1L/R are DAC1 L/R, fed from SDIN1 slots 0 and 1.
    CFG = [
        0x36,  # 0x00 Power management: ADCs and DACs on, RSTN held (0)
        0xAE,  # 0x01 Audio I/F: TDM128, I2S compatible, 32-bit slots, BCKP
        0x1C,  # 0x02 Audio I/F: SLOT, 24-bit in, 24-bit out
        0x00,  # 0x03 System clock: MCLK 256fs, 48 kHz
        0x00,  # 0x04 MIC AMP gain ADC1 L/R: -6 dB / -6 dB
        0x00,  # 0x05 MIC AMP gain ADC2 L/R: -6 dB / -6 dB (unused)
        0x30,  # 0x06 ADC1 Lch digital volume 0 dB
        0x30,  # 0x07 ADC1 Rch
        0x30,  # 0x08 ADC2 Lch
        0x30,  # 0x09 ADC2 Rch
        0x22,  # 0x0A ADC digital filter
        0x00,  # 0x0B ADC inputs: all differential
        0x00,  # 0x0C reserved
        0x06,  # 0x0D ADC mute off, HPF
        0x18,  # 0x0E DAC1 Lch digital volume 0 dB
        0x18,  # 0x0F DAC1 Rch
        0x18,  # 0x10 DAC2 Lch
        0x18,  # 0x11 DAC2 Rch
        0x04,  # 0x12 DAC1 <- SDIN1, DAC2 <- SDIN2 slots
        0x05,  # 0x13 de-emphasis off
        0x3A,  # 0x14 DAC soft mute on (both), filters
    ]
    RSTN    = 0x01  # in 0x00
    DA_MUTE = 0x30  # DA2MUTE | DA1MUTE in 0x14

    PDN_LOW_CYC  = 2**20  # ~17 ms at 60 MHz
    PDN_WAIT_CYC = 2**23  # ~140 ms
    RETRY_CYC    = 2**26  # ~1.1 s between attempts while the codec does not answer

    pins:  Out(EurorackPmodPinSignature())
    i_cal:  In(stream.Signature(data.ArrayLayout(ASQ, 4)))
    o_cal: Out(stream.Signature(data.ArrayLayout(ASQ, 4)))
    codec_mute: In(1, init=1)

    cfg_ack:       Out(1)
    readback_done: Out(1)
    readback_ok:   Out(1)
    nacks:         Out(8)

    def __init__(self, audio_clock):
        assert not audio_clock.is_192khz(), "48 kHz register list only"
        super().__init__()

    def elaborate(self, platform):
        m = Module()

        # Audio: Tiliqua's I2S TDM core and calibrator, calibration set to
        # identity (raw codec counts) once at start-up.
        m.submodules.i2stdm = i2stdm = I2STDM(audio_192=False)
        m.submodules.calibrator = cal = I2SCalibrator()
        wiring.connect(m, i2stdm.i2s, wiring.flipped(self.pins.i2s))
        m.d.comb += [
            cal.channel.eq(i2stdm.channel),
            cal.strobe.eq(i2stdm.strobe),
            cal.i_uncal.eq(i2stdm.o),
            i2stdm.i.eq(cal.o_uncal),
        ]
        wiring.connect(m, cal.o_cal, wiring.flipped(self.o_cal))
        wiring.connect(m, wiring.flipped(self.i_cal), cal.i_cal)

        # The calibrator strobes `ready` on a rising edge of `valid` only, so
        # drop `valid` for a while between the eight writes.
        cal_ch  = Signal(4)
        cal_gap = Signal(8)
        m.d.comb += [
            cal.cal_mem_write.payload.a.eq(1 << ASQ.f_bits),  # 1.0
            cal.cal_mem_write.payload.b.eq(0),
            cal.cal_mem_write.payload.channel.eq(cal_ch[:3]),
            cal.cal_mem_write.valid.eq(~cal_ch[3] & (cal_gap == 0)),
        ]
        with m.If(cal_gap != 0):
            m.d.sync += cal_gap.eq(cal_gap - 1)
        with m.If(cal.cal_mem_write.valid & cal.cal_mem_write.ready):
            m.d.sync += [cal_ch.eq(cal_ch + 1), cal_gap.eq(0xFF)]

        # Control: I2C and PDN.
        m.submodules.i2c = streamer = i2c.I2CStreamer(period_cyc=256)  # ~230 kHz
        ctl = streamer.control
        wiring.connect(m, streamer.pins, wiring.flipped(self.pins.i2c))
        m.d.comb += [
            ctl.address.eq(self.ADDR),
            self.pins.pdn_clk.eq(0),
        ]

        pdn = Signal()
        m.d.comb += self.pins.pdn_d.eq(pdn)

        n = len(self.CFG)
        m.submodules.rom = rom = Memory(shape=unsigned(8), depth=n, init=self.CFG)
        rd = rom.read_port(domain="comb")
        idx = Signal(range(n + 1))
        delay = Signal(range(self.RETRY_CYC + 1))

        # Read-back compare, running beside the FSM: every byte that arrives is
        # checked against the ROM in order.
        m.submodules.rom_cmp = rom_cmp = Memory(shape=unsigned(8), depth=n, init=self.CFG)
        rd_cmp = rom_cmp.read_port(domain="comb")
        rb_idx = Signal(range(n + 1))
        rb_bad = Signal()
        m.d.comb += [rd_cmp.addr.eq(rb_idx), ctl.o.ready.eq(1)]
        with m.If(ctl.o.valid):
            m.d.sync += rb_idx.eq(rb_idx + 1)
            with m.If(ctl.o.payload != rd_cmp.data):
                m.d.sync += rb_bad.eq(1)

        want00 = Signal(8)
        want14 = Signal(8)
        have00 = Signal(8, init=self.CFG[0x00])
        have14 = Signal(8, init=self.CFG[0x14])
        with m.If(self.codec_mute):
            m.d.comb += [want00.eq(self.CFG[0x00] | self.RSTN),
                         want14.eq(self.CFG[0x14] | self.DA_MUTE)]
        with m.Else():
            m.d.comb += [want00.eq(self.CFG[0x00] | self.RSTN),
                         want14.eq(self.CFG[0x14] & ~self.DA_MUTE)]

        def nack_check():
            with m.If(ctl.status.error & (self.nacks != 0xFF)):
                m.d.sync += self.nacks.eq(self.nacks + 1)

        m.d.comb += rd.addr.eq(idx)
        with m.FSM():
            with m.State("PDN-LOW"):
                m.d.sync += delay.eq(delay + 1)
                with m.If(delay == self.PDN_LOW_CYC):
                    m.d.sync += [pdn.eq(1), delay.eq(0)]
                    m.next = "PDN-WAIT"
            with m.State("PDN-WAIT"):
                m.d.sync += delay.eq(delay + 1)
                with m.If(delay == self.PDN_WAIT_CYC):
                    m.next = "CFG-REG"

            # Configuration write: register address 0x00, then the list.
            with m.State("CFG-REG"):
                m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(0),
                             ctl.i.payload.data.eq(0x00)]
                m.d.sync += idx.eq(0)
                m.next = "CFG-DATA"
            with m.State("CFG-DATA"):
                m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(0),
                             ctl.i.payload.data.eq(rd.data),
                             ctl.i.payload.last.eq(idx == n - 1)]
                with m.If(ctl.i.ready):
                    m.d.sync += idx.eq(idx + 1)
                    with m.If(idx == n - 1):
                        m.next = "CFG-WAIT"
            with m.State("CFG-WAIT"):
                with m.If(~ctl.status.busy):
                    nack_check()
                    m.d.sync += [self.cfg_ack.eq(~ctl.status.error), delay.eq(0)]
                    with m.If(ctl.status.error):
                        m.next = "RETRY"
                    with m.Else():
                        m.next = "RB-REG"
            with m.State("RETRY"):
                m.d.sync += delay.eq(delay + 1)
                with m.If(delay == self.RETRY_CYC):
                    m.d.sync += [pdn.eq(0), delay.eq(0),
                                 have00.eq(self.CFG[0x00]), have14.eq(self.CFG[0x14])]
                    m.next = "PDN-LOW"

            # Read-back: register address 0x00, then n reads.
            with m.State("RB-REG"):
                m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(0),
                             ctl.i.payload.data.eq(0x00)]
                m.d.sync += [idx.eq(0), rb_idx.eq(0), rb_bad.eq(0)]
                m.next = "RB-READ"
            with m.State("RB-READ"):
                m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(1),
                             ctl.i.payload.last.eq(idx == n - 1)]
                with m.If(ctl.i.ready):
                    m.d.sync += idx.eq(idx + 1)
                    with m.If(idx == n - 1):
                        m.next = "RB-WAIT"
            with m.State("RB-WAIT"):
                with m.If(~ctl.status.busy & ctl.status.rx_empty):
                    nack_check()
                    ok = ~ctl.status.error & ~rb_bad & (rb_idx == n)
                    m.d.sync += [self.readback_done.eq(1), self.readback_ok.eq(ok),
                                 delay.eq(0)]
                    with m.If(ok):
                        m.next = "IDLE"
                    with m.Else():
                        m.next = "RETRY"

            # Run: write 0x00 and 0x14 only when what they should hold changes.
            with m.State("IDLE"):
                with m.If(want00 != have00):
                    m.next = "W00-REG"
                with m.Elif(want14 != have14):
                    m.next = "W14-REG"
            for reg, want, have in [(0x00, want00, have00), (0x14, want14, have14)]:
                val = Signal(8, name=f"val{reg:02x}")
                with m.State(f"W{reg:02X}-REG"):
                    m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(0),
                                 ctl.i.payload.data.eq(reg)]
                    m.d.sync += val.eq(want)
                    m.next = f"W{reg:02X}-DATA"
                with m.State(f"W{reg:02X}-DATA"):
                    m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(0),
                                 ctl.i.payload.data.eq(val), ctl.i.payload.last.eq(1)]
                    m.next = f"W{reg:02X}-WAIT"
                with m.State(f"W{reg:02X}-WAIT"):
                    with m.If(~ctl.status.busy):
                        nack_check()
                        with m.If(~ctl.status.error):
                            m.d.sync += have.eq(val)
                        m.next = "IDLE"

        return m
