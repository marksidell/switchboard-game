"""Simulate USB's OUT path from the channel stream to the DAC frames:
Tiliqua's AudioToChannels (patched) and Playout. Two streams of numbered
frames, 6 every 125 us as the host sends them, with a silence between. Each
must come out whole: silence, then every frame once, in order, all channels
from the same frame, no silent frame inside, nothing of the last stream.
Time is compressed ten times: 125 clocks to a codec frame, 750 to a microframe,
and the idle time 48 frames. Packets come up to a quarter of a microframe late;
PREFILL=0 shows the gaps that playing at once would leave.
Run from Tiliqua's gateware dir:
  TILIQUA_ASQ_WIDTH=24 pdm run python ~/s/sbgame/fpga/test/sim_playout.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from amaranth import *
from amaranth.lib import wiring
from amaranth.sim import Simulator
from luna.gateware.stream import StreamInterface
from tiliqua.dsp import ASQ
from tiliqua.usb_audio.audio_to_channels import AudioToChannels
from playout import Playout

TICK = 125; Playout.IDLE = 48
if "PREFILL" in os.environ: Playout.PREFILL = int(os.environ["PREFILL"])
N = 4; W = ASQ.as_shape().width; Z = 24 - W
to_usb = StreamInterface(payload_width=24, extra_fields=[("channel_nr", 2)])
frm = StreamInterface(payload_width=24, extra_fields=[("channel_nr", 2)])
a2c = AudioToChannels(N, to_usb, frm, 16); po = Playout(N)
m = Module(); m.submodules.a2c = a2c; m.submodules.po = po
m.domains.sync = ClockDomain("sync"); m.domains.usb = ClockDomain("usb")
wiring.connect(m, a2c.o, po.i)
STREAMS = [(1000, 60), (3000, 60)]; got = []; done = [0]

async def host(ctx):
    for base, packets in STREAMS:
        await ctx.tick("usb").repeat(200 + base)    # start anywhere in a frame
        f = base
        for p in range(packets):
            late = (p * 7919) % 200                  # a packet is up to 33 us late
            await ctx.tick("usb").repeat(late + 1)
            used = late + 1
            for _ in range(6):
                for c in range(N):
                    ctx.set(frm.payload, (f * 4 + c) << Z); ctx.set(frm.channel_nr, c); ctx.set(frm.valid, 1)
                    await ctx.tick("usb"); ctx.set(frm.valid, 0)
                    await ctx.tick("usb").repeat(3); used += 4
                f += 1
            await ctx.tick("usb").repeat(6 * TICK - used)
        await ctx.tick("usb").repeat(TICK * 60)
    done[0] = 1

async def codec(ctx):
    k = 0; this = None
    while not done[0]:
        ctx.set(po.tick, k % TICK == 0); k += 1
        await ctx.tick("sync")
        if ctx.get(po.valid):
            this = [ctx.get(po.frame[c].as_value()) & ((1 << W) - 1) for c in range(N)]
        if k % TICK == 0:
            got.append(this); this = None    # None: no frame this tick, a gap

sim = Simulator(m); sim.add_clock(1/60e6, domain="sync"); sim.add_clock(1/60e6, phase=3e-9, domain="usb")
sim.add_testbench(host); sim.add_testbench(codec, background=True); sim.run()

bad = 0; i = 0
for base, packets in STREAMS:
    while i < len(got) and got[i] in (None, [0] * N): i += 1
    want = [[(f * 4 + c) & ((1 << W) - 1) for c in range(N)] for f in range(base, base + 6 * packets)]
    have = got[i:i + len(want)]
    ok = have == want; bad += not ok
    print("PASS" if ok else "FAIL", f"stream at {base}: {len(want)} frames")
    if not ok: print("  first out:", have[:14])
    i += len(want)
rest = [g for g in got[i:] if g not in (None, [0] * N)]
print("PASS" if not rest else "FAIL", "silent after", rest[:3])
sys.exit(bool(bad or rest))
