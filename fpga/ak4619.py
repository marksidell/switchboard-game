"""Control for a bare AK4619VN on a Tiliqua PMOD port: the two-channel codec
board of docs/codec_board.md. Its PDN and I2C only; the audio is tdm.py's,
which clocks every codec from one engine, as the audio board will.

Tiliqua's own EurorackPmod expects eurorack-pmod's other chips (EEPROM, LED
driver, jack detect, touch) and ties the codec's PDN to the mute. On this board
PDN goes straight to pin 9, so a mute would reset the codec and lose its
registers. This driver does its own I2C:

  1. PDN low for ~17 ms, then high.
  2. ~140 ms for the input coupling capacitors to charge (datasheet 9.6)
     before the ADCs are powered up.
  3. Write registers 0x00-0x14 (CFG), then read them back and compare.
  4. Release reset (RSTN) and soft mute.
  5. On each `check` pulse, read register 0x00 back. A codec that lost its
     digital supply comes back with every register at its default, powered
     down, and says nothing. If the read is wrong twice running, start again
     from step 1. CodecChecker, below, gives the pulses, one codec at a time.

If the configuration write is not acknowledged, or the read-back does not
match (no board on the port yet: with nothing on SDA the ECP5's default
pull-down reads as an acknowledge), wait ~1 s and start again from step 1,
so the board can be plugged in after the bitstream starts.

Status, for the top level to show: cfg_ack (the codec acknowledged the
configuration write), readback_done, readback_ok, and nacks (a saturating
count of failed transactions). The first three are cleared when a check fails,
so they show the codec's present state.
"""
from amaranth import *
from amaranth.lib import wiring
from amaranth.lib.memory import Memory
from amaranth.lib.wiring import In, Out
from vendor.i2c import I2CPinSignature

from tiliqua.periph import i2c


class BareAK4619(wiring.Component):

    ADDR = 0x10

    # Registers 0x00-0x14 at 48 kHz. eurorack-pmod's AK4619VN_CFG_48KHZ except:
    #   0x04, 0x05  input gain -6 dB on all four ADCs (codec_board.md 7, step 7)
    #   0x0B        all inputs differential (eurorack-pmod: single-ended)
    #   0x0D        ADC high-pass filters on (eurorack-pmod: off, it needs DC)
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
        0x00,  # 0x0D ADC mute off, DC-cancelling HPF on (0.9 Hz), both ADCs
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
    I2C_PERIOD_CYC = 256  # ~230 kHz

    i2c:   Out(I2CPinSignature())
    pdn_d: Out(1)
    codec_mute: In(1, init=1)
    check: In(1)

    cfg_ack:       Out(1)
    readback_done: Out(1)
    readback_ok:   Out(1)
    nacks:         Out(8)

    def __init__(self, audio_clock):
        assert not audio_clock.is_192khz(), "48 kHz register list only"
        super().__init__()

    def elaborate(self, platform):
        m = Module()

        # Control: I2C and PDN.
        m.submodules.i2c = streamer = i2c.I2CStreamer(period_cyc=self.I2C_PERIOD_CYC)
        ctl = streamer.control
        wiring.connect(m, streamer.pins, wiring.flipped(self.i2c))
        m.d.comb += ctl.address.eq(self.ADDR)

        pdn = Signal()
        m.d.comb += self.pdn_d.eq(pdn)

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

        # Register check: a pulse waits here until the FSM is idle.
        chk_due = Signal()
        chk_got = Signal()
        chk_bad = Signal()
        chk_val = Signal(8)
        with m.If(self.check):
            m.d.sync += chk_due.eq(1)
        with m.If(ctl.o.valid):
            m.d.sync += [chk_val.eq(ctl.o.payload), chk_got.eq(1)]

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

            # Run: write 0x00 and 0x14 when what they should hold changes, and
            # check 0x00 when asked.
            with m.State("IDLE"):
                with m.If(want00 != have00):
                    m.next = "W00-REG"
                with m.Elif(want14 != have14):
                    m.next = "W14-REG"
                with m.Elif(chk_due):
                    m.d.sync += [chk_due.eq(0), chk_bad.eq(0)]
                    m.next = "CHK-REG"
            with m.State("CHK-REG"):
                m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(0),
                             ctl.i.payload.data.eq(0x00)]
                m.d.sync += chk_got.eq(0)
                m.next = "CHK-READ"
            with m.State("CHK-READ"):
                m.d.comb += [ctl.i.valid.eq(1), ctl.i.payload.rw.eq(1),
                             ctl.i.payload.last.eq(1)]
                m.next = "CHK-WAIT"
            with m.State("CHK-WAIT"):
                with m.If(~ctl.status.busy & ctl.status.rx_empty):
                    nack_check()
                    with m.If(~ctl.status.error & chk_got & (chk_val == have00)):
                        m.next = "IDLE"
                    with m.Elif(~chk_bad):
                        m.d.sync += chk_bad.eq(1)
                        m.next = "CHK-REG"
                    with m.Else():
                        m.d.sync += [self.cfg_ack.eq(0), self.readback_done.eq(0),
                                     self.readback_ok.eq(0), pdn.eq(0), delay.eq(0),
                                     have00.eq(self.CFG[0x00]), have14.eq(self.CFG[0x14])]
                        m.next = "PDN-LOW"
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


class CodecChecker(wiring.Component):
    """Asks each codec in turn to check its registers, one codec per SLOT_CYC,
    so that only one check is ever under way. SLOTS is the audio board's nine
    codecs: each is checked about once a second, however many are fitted."""

    SLOTS = 9
    SLOT_CYC = 6_666_667  # 0.11 s at 60 MHz

    def __init__(self, n_codecs):
        assert n_codecs <= self.SLOTS
        self.n = n_codecs
        super().__init__({"check": Out(n_codecs)})

    def elaborate(self, platform):
        m = Module()
        timer = Signal(range(self.SLOT_CYC))
        slot = Signal(range(self.SLOTS))
        with m.If(timer == self.SLOT_CYC - 1):
            m.d.sync += [timer.eq(0),
                         slot.eq(Mux(slot == self.SLOTS - 1, 0, slot + 1))]
            for k in range(self.n):
                m.d.comb += self.check[k].eq(slot == k)
        with m.Else():
            m.d.sync += timer.eq(timer + 1)
        return m
