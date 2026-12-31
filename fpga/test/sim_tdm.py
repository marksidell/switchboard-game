"""Simulate tdm.TDMCodecs with each codec's SDIN looped to its SDOUT through
DELAY audio cycles (the IO registers either way, as Tiliqua's PMODProvider
adds them). Pushes numbered DAC frames, one per LRCK, and checks the ADC frames
that come back: in order, each slot where it went, every bit intact. The real
AK4619's SDOUT timing is not modelled; the slot/bit alignment against a codec
is checked on hardware.
Run from Tiliqua's gateware dir:
  TILIQUA_ASQ_WIDTH=24 pdm run python ~/s/sbgame/fpga/test/sim_tdm.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from amaranth import *
from amaranth.sim import Simulator
from tiliqua.dsp import ASQ
import tdm

NC = 2; S = 4; W = ASQ.as_shape().width
DELAY = int(os.environ.get("DELAY", "2"))
dut = tdm.TDMCodecs(NC)
m = Module(); m.submodules.dut = dut
m.domains.sync = ClockDomain("sync"); m.domains.audio = ClockDomain("audio")
# loop: sdout = sdin delayed
for k in range(NC):
    p = dut.sdin[k]
    for d in range(DELAY):
        q = Signal(name=f"loop{k}_{d}"); m.d.audio += q.eq(p); p = q
    m.d.comb += dut.sdout[k].eq(p)

def val(f, j): return ((f * 37 + j * 0x1111 + 0x5A5A5) * 2654435761) & ((1 << W) - 1)
FR = 40; got = []
async def bench(ctx):
    f = 0
    while len(got) < FR:
        if f < FR + 10 and ctx.get(dut.i.ready):
            for j in range(NC * S):
                ctx.set(dut.i.payload[j].as_value(), val(f, j))
            ctx.set(dut.i.valid, 1)
        else:
            ctx.set(dut.i.valid, 0)
        ctx.set(dut.o.ready, 1)
        await ctx.tick("sync")
        if ctx.get(dut.i.valid) and ctx.get(dut.i.ready): f += 1
        ctx.set(dut.i.valid, 0)
        if ctx.get(dut.o.valid):
            got.append([ctx.get(dut.o.payload[j].as_value()) for j in range(NC * S)])
        # pace DAC pushes about one per frame: 60 MHz / 48 kHz = 1250
        for _ in range(1249):
            await ctx.tick("sync")
            if ctx.get(dut.o.valid):
                got.append([ctx.get(dut.o.payload[j].as_value()) for j in range(NC * S)])

sim = Simulator(m)
sim.add_clock(1/60e6, domain="sync"); sim.add_clock(1/12.288e6, domain="audio")
sim.add_testbench(bench)
sim.run()
M = (1 << W) - 1
got = [[x & M for x in g] for g in got]
def rel(g):
    """(frame, bit shift) such that g == val(frame) shifted, every slot, or None."""
    for f in range(FR + 10):
        for sh in range(-3, 4):
            e = [((val(f, j) << sh) if sh >= 0 else (val(f, j) >> -sh)) & M for j in range(NC * S)]
            if sh > 0: e2 = [x & ~((1 << sh) - 1) for x in e]; g2 = [x & ~((1 << sh) - 1) for x in g]
            elif sh < 0: e2 = [x & (M >> -sh) for x in e]; g2 = [x & (M >> -sh) for x in g]
            else: e2, g2 = e, g
            if g2 == e2: return (f, sh)
    return None
print("(DAC frame, bit shift) per ADC frame:", [rel(g) for g in got])
# find frame f whose values appear at each slot
ok = 0; shifts = set()
for g in got:
    for f in range(FR + 10):
        if all(g[j] == val(f, j) for j in range(NC * S)):
            ok += 1; shifts.add(f); break
print(f"W={W} delay={DELAY}: {len(got)} ADC frames, {ok} exactly equal to a DAC frame")
fs = [next((f for f in range(FR + 10) if all(g[j] == val(f, j) for j in range(NC*S))), None) for g in got]
print("DAC frame index per ADC frame:", fs)
for g in got[-1:]:
    print("last frame, got vs nearest:", [hex(x) for x in g])
if os.environ.get("DEBUG"):
    for gi, g in enumerate(got[-3:]):
        for jj, x in enumerate(g):
            hits = [(f, j, sh) for f in range(FR + 10) for j in range(NC * S) for sh in range(-3, 4)
                    if (((val(f, j) << sh) if sh >= 0 else (val(f, j) >> -sh)) & M & (M >> 3) & ~7) == (x & (M >> 3) & ~7)]
            print(f"got[-{3-gi}][{jj}] {x:06x} matches (frame, slot, shift)", hits[:3])
if os.environ.get("DEBUG"):
    for j in range(NC * S):
        print(f"slot {j}: sent {val(38, j):024b}\n        got  {got[-1][j]:024b}")
