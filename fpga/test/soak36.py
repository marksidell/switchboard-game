import sys, numpy as np
N, FS = 36, 48000
import os
# Counter-pattern channels LO..NC-1; NC..35 are logged as they change.
# USB36DBG: 4:30 (30-35 fault counters). USB36C2: 12:34 (4-11 codec boards, 34-35 status).
LO, NC = (int(v) for v in os.environ.get("SOAK_CHANNELS", "4:30").split(":"))
F = np.array([2000, 2500, 3000, 3500]); A = 10 ** (-12 / 20)
B = 3072                                   # pattern and all four sines repeat
t = np.arange(B)
blk = np.zeros((B, N), dtype=np.int32)
for c in range(4):
    blk[:, c] = (A * np.sin(2*np.pi*F[c]*t/FS) * 2**31).astype(np.int32)
for c in range(4, LO):  # codec board channels: sines at -20 dBFS, 1 kHz and 1.5 kHz
    blk[:, c] = (10 ** (-20 / 20) * np.sin(2*np.pi*(1000 + 500*(c-4))*t/FS) * 2**31).astype(np.int32)
for c in range(LO, N):
    v = (c << 10) | (t & 0x3FF)
    blk[:, c] = ((v << 16) & 0xFFFFFFFF).astype(np.uint32).view(np.int32)
if sys.argv[1] == 'gen':
    out = sys.stdout.buffer; b = blk.tobytes()
    for _ in range(int(sys.argv[2]) * FS // B): out.write(b)
    sys.exit()
# check: read the capture from stdin in 1 s chunks
k = 2*np.cos(2*np.pi*F/FS)
inp = sys.stdin.buffer
last_cv = None; cev = []; prev = None; started = False; frames = 0; brk = []; zero = []; sine = []
while True:
    raw = inp.read(FS * N * 4)
    if not raw: break
    x = np.frombuffer(raw[:len(raw)//(N*4)*N*4], dtype=np.int32).reshape(-1, N)
    if prev is not None: x2 = np.vstack([prev, x])
    else: x2 = x
    hi = (x2[:, LO:NC].view(np.uint32) >> 16)
    if not started:
        ok = np.all((hi >> 10) == np.arange(LO, NC), axis=1)
        if not ok.any(): prev = x[-2:]; frames += len(x); continue
        s0 = int(np.argmax(ok)); started = True; base = frames - (0 if prev is None else len(prev)) + s0
        x2 = x2[s0:]; hi = hi[s0:]
    d = (np.diff(hi.astype(np.int64), axis=0)) & 0x3FF
    chok = np.all((hi >> 10) == np.arange(LO, NC), axis=1)
    bad = np.where(~np.all(d == 1, axis=1) | ~chok[1:])[0]
    off = frames - (0 if prev is None else len(prev))
    brk += [(off + i + 1) / FS for i in bad]
    for i in bad[:3]:
        print(f"break at {(off+i+1)/FS:.4f} s: ch4 {[hex(v) for v in hi[max(i-2,0):i+4,0]]}", file=sys.stderr)
    s = x2[:, :4] / 2**31
    r = np.abs(s[2:] - (k*s[1:-1] - s[:-2]))
    sb = np.where(np.any(r > 0.02, axis=1))[0]
    sine += [(off + i + 2) / FS for i in sb]
    cv = (x[:, NC:].view(np.uint32) >> 16).astype(np.int64)
    if last_cv is None: last_cv = cv[0].copy(); print(f"counters at start: {cv[0].tolist()}", file=sys.stderr)
    full = np.vstack([last_cv[None, :], cv])
    for i, c in zip(*np.where(np.diff(full, axis=0) != 0)):
        cev.append(((frames + i) / FS, NC + c, int(full[i+1, c])))
    last_cv = cv[-1].copy()
    prev = x[-2:]; frames += len(x)
def ev(l):  # merge events within 10 ms
    o = []
    for v in l:
        if not o or v - o[-1] > 0.01: o.append(v)
    return o
print(f"{frames/FS:.1f} s captured; counter breaks {len(ev(brk))} at {[round(v,3) for v in ev(brk)[:10]]}; "
      f"sine glitches {len(ev(sine))} at {[round(v,3) for v in ev(sine)[:10]]}")
names = {} if NC != 30 else {30:'IN uframe missed',31:'IN zero fill',32:'IN discard',33:'DAC FIFO full',34:'ADC drop',35:'DAC missing'}
print(f"counters at end: {last_cv.tolist()}")
grp = []  # merge same-channel changes within 10 ms
for t_, ch, v in cev:
    if grp and grp[-1][1] == ch and t_ - grp[-1][3] < 0.01:
        grp[-1][3] = t_; grp[-1][4] = v; grp[-1][5] += 1
    else:
        grp.append([t_, ch, None, t_, v, 1])
for g in grp:
    print(f"  {g[0]:9.4f}-{g[3]:9.4f} s ch{g[1]} {names.get(g[1], 'status' if g[1] == 35 else '')}: {g[5]} steps -> {g[4]}")
