"""Simulate BareAK4619 against a model of the codec's I2C registers: start-up,
then the register check in every case it is for.
  steady   checks pass, nothing is rewritten
  glitch   one bad read is forgiven
  wiped    the registers return to default (digital supply lost): configured again
  open     board unplugged, SDA reading low (the ECP5's pull-down), then back
  high     the same with SDA reading high
Then CodecChecker: each codec in turn, never two at once.
Run from Tiliqua's gateware dir: pdm run python ~/s/sbgame/fpga/test/sim_check.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from amaranth import *
from amaranth.sim import Simulator
import ak4619
from ak4619 import BareAK4619, CodecChecker

BareAK4619.PDN_LOW_CYC = 100
BareAK4619.PDN_WAIT_CYC = 200
BareAK4619.RETRY_CYC = 3000
BareAK4619.I2C_PERIOD_CYC = 32
CHECK_EVERY = 4000


class Clk:
    def is_192khz(self): return False


class Target:
    """AK4619 registers on I2C, address 0x10, auto-increment. step() takes the
    bus as the FPGA drives it and returns SDA as the FPGA reads it."""
    def __init__(self):
        self.regs = [0] * 32; self.plugged = True; self.open_level = 0
        self.writes = 0; self.glitch = False
        self.low = False; self.scl = self.sda = 1; self.state = "idle"
        self.bits = []; self.ptr = 0
    def step(self, scl, sda_m, pdn):
        if not self.plugged:
            self.low = False; self.state = "idle"
            return self.open_level if sda_m else 0
        if not pdn:
            self.regs = [0] * 32
        sda = sda_m and not self.low
        if self.scl and scl and self.sda != sda:
            self.state = "addr" if not sda else "idle"
            self.bits = []; self.low = False
        elif scl and not self.scl:
            self.bits.append(int(sda))
        elif self.scl and not scl:
            self.fall()
        self.scl, self.sda = scl, (sda_m and not self.low)
        return int(self.sda)
    def out(self):
        v = self.regs[self.ptr]
        if self.glitch: v ^= 0x10; self.glitch = False
        self.sh = v; self.ptr = (self.ptr + 1) % 32
    def fall(self):
        n = len(self.bits)
        if self.state in ("addr", "reg", "wr"):
            if n == 8:
                v = int("".join(map(str, self.bits)), 2); self.v = v
                ok = self.state != "addr" or v >> 1 == 0x10
                self.low = ok
                if not ok: self.state = "idle"
            elif n == 9:
                self.low = False; self.bits = []
                if self.state == "addr":
                    if self.v & 1: self.state = "rd"; self.out(); self.low = not (self.sh >> 7)
                    else: self.state = "reg"
                elif self.state == "reg": self.ptr = self.v; self.state = "wr"
                else:
                    self.regs[self.ptr] = self.v; self.ptr = (self.ptr + 1) % 32; self.writes += 1
        elif self.state == "rd":
            if n < 8: self.low = not (self.sh >> (7 - n)) & 1
            elif n == 8: self.low = False
            else:
                if self.bits[8]: self.state = "idle"
                else: self.bits = []; self.out(); self.low = not (self.sh >> 7)


dut = BareAK4619(Clk())
m = Module(); m.submodules.dut = dut
m.domains.sync = ClockDomain("sync")
fails = []
WANT = list(BareAK4619.CFG); WANT[0] |= 1; WANT[0x14] &= ~0x30


async def bench(ctx):
    t = Target(); n = 0
    async def run(cyc, until=None):
        nonlocal n
        for _ in range(cyc):
            ctx.set(dut.check, n % CHECK_EVERY == 0)
            i = t.step(0 if ctx.get(dut.i2c.scl.oe) else 1,
                       0 if ctx.get(dut.i2c.sda.oe) else 1, ctx.get(dut.pdn_d))
            ctx.set(dut.i2c.sda.i, i); ctx.set(dut.i2c.scl.i, 0 if ctx.get(dut.i2c.scl.oe) else 1)
            await ctx.tick(); n += 1
            if until and until(): return True
        return False
    st = lambda: ctx.get(dut.cfg_ack) | ctx.get(dut.readback_done) << 1 | ctx.get(dut.readback_ok) << 2
    def check(name, ok, *info):
        print("PASS" if ok else "FAIL", name, *info)
        if not ok: fails.append(name)
    good = lambda: st() == 7 and t.regs[:21] == WANT
    ctx.set(dut.codec_mute, 0)
    check("start-up", await run(60000, good), "cycles", n)
    await run(2000)
    w = t.writes; await run(5 * CHECK_EVERY)
    check("steady", good() and t.writes == w, "rewrites", t.writes - w)
    t.glitch = True; await run(3 * CHECK_EVERY)
    check("glitch", good() and not t.glitch and t.writes == w, "rewrites", t.writes - w)
    t.regs = [0] * 32; a = n
    lost = await run(2 * CHECK_EVERY + 4000, lambda: st() != 7); b = n
    check("wiped: noticed", lost, "after", b - a, "cycles")
    check("wiped: configured again", await run(60000, good), "after", n - b)
    for lev, name in ((0, "open"), (1, "high")):
        t.plugged = False; t.open_level = lev
        check(name + ": noticed", await run(2 * CHECK_EVERY + 4000, lambda: st() != 7), "status", st())
        await run(40000); check(name + ": stays bad", not ctx.get(dut.readback_ok), "status", st(), "nacks", ctx.get(dut.nacks))
        t.plugged = True; t.regs = [0] * 32; a = n
        check(name + ": back", await run(80000, good), "after", n - a)
        w = t.writes; await run(3 * CHECK_EVERY)
        check(name + ": steady after", good() and t.writes == w)

sim = Simulator(m); sim.add_clock(1 / 60e6); sim.add_testbench(bench); sim.run()

CodecChecker.SLOT_CYC = 10
ck = CodecChecker(2); m2 = Module(); m2.submodules.ck = ck; m2.domains.sync = ClockDomain("sync")
ev = []
async def bench2(ctx):
    for i in range(400):
        v = ctx.get(ck.check)
        if v: ev.append((i, v))
        await ctx.tick()
sim = Simulator(m2); sim.add_clock(1 / 60e6); sim.add_testbench(bench2); sim.run()
a = [i for i, v in ev if v == 1]; b = [i for i, v in ev if v == 2]
ok = len(a) >= 4 and len(b) >= 4 and {y - x for x, y in zip(a, a[1:])} == {90} and {y - x for x, y in zip(a, b)} == {10} and len(a) + len(b) == len(ev)
print("PASS" if ok else "FAIL", "checker turns", ev[:4])
sys.exit(bool(fails) or not ok)
