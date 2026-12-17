# 合成一段原创、无版权的科技感氛围 BGM（A 小调，84 BPM），只做辅助：无鼓、低通铺底 + 轻拨弦琶音。长度可指定
import numpy as np, sys, wave
SR = 44100; DUR = float(sys.argv[1]) if len(sys.argv) > 1 else 122.0; OUT = sys.argv[2] if len(sys.argv) > 2 else 'bgm.wav'
BPM = 84; BEAT = 60 / BPM; BAR = 4 * BEAT
N = int(SR * DUR)
if N < 1:
    sys.exit("BGM 时长至少需要容纳一个采样")
L = np.zeros(N); R = np.zeros(N)
rng = np.random.default_rng(7)
def hz(m): return 440 * 2 ** ((m - 69) / 12)
def env(n, a, r):
    e = np.ones(n); ai = int(a * SR); ri = int(r * SR)
    if ai: e[:ai] = np.linspace(0, 1, ai)
    if ri: e[-ri:] *= np.linspace(1, 0, ri)
    return e
def lp(x, cut):
    a = np.exp(-2 * np.pi * cut / SR); y = np.empty_like(x); s = 0.0
    for i in range(len(x)): s = (1 - a) * x[i] + a * s; y[i] = s
    return y
def add(sig, t0, pan=0.0, gain=1.0):
    i = int(t0 * SR); j = min(N, i + len(sig))
    if j <= i: return
    L[i:j] += sig[:j - i] * gain * (1 - pan) / 2 * 2 ** 0.5
    R[i:j] += sig[:j - i] * gain * (1 + pan) / 2 * 2 ** 0.5
CH = [[57, 60, 64, 67], [53, 57, 60, 64], [48, 52, 55, 59], [55, 59, 62, 64]]  # Am7 Fmaj7 Cmaj7 G6
ROOT = [45, 41, 48, 43]
nchord = int(np.ceil(DUR / (2 * BAR)))
# pad：每个和弦两小节，柔和锯齿 + 低通
for k in range(nchord):
    t0 = k * 2 * BAR; n = int(2 * BAR * SR) + int(0.8 * SR); t = np.arange(n) / SR
    sig = np.zeros(n)
    for m in CH[k % 4]:
        for det in (-0.07, 0.07):
            f = hz(m + det); sig += 2 * ((t * f) % 1) - 1
    sig = lp(sig / 8, 650) * env(n, 1.6, 1.8)
    add(sig, t0, gain=0.2)
# bass：每拍 1、3
for b in range(int(DUR / BEAT)):
    if b % 2: continue
    k = int(b * BEAT // (2 * BAR)); f = hz(ROOT[k % 4]); n = int(BEAT * 1.8 * SR); t = np.arange(n) / SR
    sig = np.sin(2 * np.pi * f * t) * np.exp(-t * 1.6) * env(n, 0.04, 0.2)
    add(sig, b * BEAT, gain=0.16 if b * BEAT > 6 else 0.0)
# 拨弦琶音：八分音符，8 秒后进入
for e8 in range(int(DUR / (BEAT / 2))):
    t0 = e8 * BEAT / 2
    if t0 < 8: continue
    k = int(t0 // (2 * BAR)); notes = CH[k % 4]; m = notes[[0, 2, 1, 3, 2, 1, 3, 2][e8 % 8]] + 12
    n = int(0.9 * SR); t = np.arange(n) / SR
    sig = (np.sin(2 * np.pi * hz(m) * t) + 0.15 * np.sin(6 * np.pi * hz(m) * t)) * np.exp(-t * 7) * env(n, 0.01, 0.05)
    add(sig, t0, pan=0.45 if e8 % 2 else -0.45, gain=0.06)
# 简单延迟混响
for buf in (L, R):
    d = int(0.33 * SR); tmp = buf.copy()
    for rep in range(1, min(4, (N - 1) // d) + 1):
        tmp[d * rep:] += buf[:-d * rep] * (0.35 ** rep)
    buf[:] = tmp
fade = np.ones(N)
fade_in = min(N, int(2 * SR))
fade_out = min(N, int(3.5 * SR))
fade[:fade_in] = np.linspace(0, 1, fade_in)
fade[-fade_out:] = np.linspace(1, 0, fade_out)
L *= fade; R *= fade
peak = max(np.abs(L).max(), np.abs(R).max())
if peak > 0:
    L /= peak / 0.8
    R /= peak / 0.8
st = (np.stack([L, R], 1) * 32767).astype('<i2')
with wave.open(OUT, 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())
print('ok', OUT, DUR)
