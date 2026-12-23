import sys, numpy as np
N, FS = 4, 48000
F = np.array([2000, 2500, 3000, 3500]); A = 10 ** (-12 / 20)
B = 3072
t = np.arange(B)
blk = np.zeros((B, N), dtype=np.int32)
for c in range(4):
    blk[:, c] = (A * np.sin(2*np.pi*F[c]*t/FS) * 2**31).astype(np.int32)
if sys.argv[1] == 'gen':
    out = sys.stdout.buffer; b = blk.tobytes()
    for _ in range(int(sys.argv[2]) * FS // B): out.write(b)
    sys.exit()
k = 2*np.cos(2*np.pi*F/FS)
inp = sys.stdin.buffer
prev = None; frames = 0; sine = []
while True:
    raw = inp.read(FS * N * 4)
    if not raw: break
    x = np.frombuffer(raw[:len(raw)//(N*4)*N*4], dtype=np.int32).reshape(-1, N)
    x2 = x if prev is None else np.vstack([prev, x])
    off = frames - (0 if prev is None else len(prev))
    s = x2 / 2**31
    r = np.abs(s[2:] - (k*s[1:-1] - s[:-2]))
    sb = np.where(np.any(r > 0.02, axis=1))[0]
    sine += [(off + i + 2) / FS for i in sb]
    prev = x[-2:]; frames += len(x)
o = []
for v in sine:
    if not o or v - o[-1] > 0.01: o.append(v)
print(f"{frames/FS:.1f} s captured; sine glitches {len(o)} at {[round(v,3) for v in o[:30]]}")
