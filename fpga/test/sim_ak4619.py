"""Simulate BareAK4619's start-up: PDN timing, the I2C transactions it queues,
the calibration writes, and the run-state writes when the mute changes.
No I2C target is modelled: SDA reads 0, so every byte is ACKed and reads
return 0 (so read-back must report a mismatch).
SIM_ABSENT=N holds SDA high (no board, every byte NACKed) for the first N
cycles, to check the retry.
Run from Tiliqua's gateware dir: pdm run python ~/s/sbgame/fpga/test/sim_ak4619.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from amaranth import *
from amaranth.sim import Simulator
import ak4619

ak4619.BareAK4619.PDN_LOW_CYC = 100
ak4619.BareAK4619.PDN_WAIT_CYC = 200
ak4619.BareAK4619.RETRY_CYC = 5000
ABSENT = int(os.environ.get("SIM_ABSENT", "0"))

class Clk:
    def is_192khz(self): return False

dut = ak4619.BareAK4619(Clk())
m = Module()
m.submodules.dut = dut
m.domains.sync = ClockDomain("sync")
m.domains.audio = ClockDomain("audio")

log = []
async def bench(ctx):
    ctl = dut  # signals via ctx
    t = 0; pdn_rise = None; muted_off = False
    ctx.set(dut.codec_mute, 1)
    ctx.set(dut.pins.i2c.sda.i, 1 if ABSENT else 0)
    while t < 600000:
        await ctx.tick()
        t += 1
        if t == ABSENT: ctx.set(dut.pins.i2c.sda.i, 0)
        if pdn_rise is None and ctx.get(dut.pins.pdn_d): pdn_rise = t
        s = dut._sim_ctl
        if ctx.get(s.i.valid) and ctx.get(s.i.ready):
            log.append((t, ctx.get(s.i.payload.rw), ctx.get(s.i.payload.data), ctx.get(s.i.payload.last)))
        if ctx.get(dut.readback_done) and not muted_off:
            muted_off = True; t_unmute = t
            ctx.set(dut.codec_mute, 0)
        if muted_off and t > t_unmute + 50000: break
    print("PDN rose at cycle", pdn_rise)
    print("cfg_ack", ctx.get(dut.cfg_ack), "readback_done", ctx.get(dut.readback_done),
          "readback_ok", ctx.get(dut.readback_ok), "nacks", ctx.get(dut.nacks))
    # group into transactions by 'last'
    tr = []; cur = []
    for e in log:
        cur.append(e)
        if e[3]: tr.append(cur); cur = []
    for x in tr:
        kind = "R" if x[-1][1] else "W"
        print(f"  cycle {x[0][0]:6d} {len(x):2d} entries: " +
              " ".join(("r" if e[1] else f"{e[2]:02x}") for e in x))

# expose the streamer's control port to the bench
orig = ak4619.BareAK4619.elaborate
def elab(self, platform):
    mm = orig(self, platform)
    self._sim_ctl = mm.submodules.i2c.control if hasattr(mm.submodules, "i2c") else None
    return mm
ak4619.BareAK4619.elaborate = elab
from amaranth.hdl import Fragment
Fragment.get(m, None)
sim = Simulator(m)
sim.add_clock(1/60e6, domain="sync")
sim.add_clock(1/12.288e6, domain="audio")
sim.add_testbench(bench)
sim.run()
