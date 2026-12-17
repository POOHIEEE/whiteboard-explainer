"""轻音效：读 board.html 的事件表，合成一条 sfx.wav（全部现场合成，无版权素材）。

  python3 sfx.py board.html sfx.wav [--timing timing.json]

三种声音，都很轻、很短，只给画面「落点」，不抢人声：
  pop    元素出现   —— 60ms 柔和短音
  draw   箭头描线   —— 0.3s 笔尖划纸的沙沙声
  whoosh 镜头大挪动 —— 0.4s 低沉气流声
音量：峰值约 -24 dBFS（人声 -16 LUFS 时，音效比人声低一大截）。
"""
import json, os, pathlib, sys, wave
import numpy as np
from playwright.sync_api import sync_playwright
from browser import launch

SR = 48000
rng = np.random.default_rng(7)

def env(n, a, r):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / r)

def lowpass(x, k):
    return np.convolve(x, np.ones(k) / k, mode='same')

def pop():
    n = int(0.09 * SR); t = np.arange(n) / SR
    f = 700 + 500 * np.exp(-t / 0.02)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.003, 0.025)

def draw():
    n = int(0.32 * SR); x = rng.standard_normal(n)
    x = x - lowpass(x, 12)                      # 去低频，留沙沙的高频
    grain = 0.6 + 0.4 * np.sin(2 * np.pi * 23 * np.arange(n) / SR)
    e = np.sin(np.pi * np.arange(n) / n) ** 0.7
    return x * grain * e * 0.5

def whoosh():
    n = int(0.42 * SR); x = lowpass(rng.standard_normal(n), 40)
    e = np.sin(np.pi * np.arange(n) / n) ** 2
    return x * e * 3

SOUND = {'pop': pop, 'draw': draw, 'whoosh': whoosh}
PEAK = {'pop': 10 ** (-24 / 20), 'draw': 10 ** (-28 / 20), 'whoosh': 10 ** (-27 / 20)}

def main():
    args = sys.argv[1:]
    board, outp = os.path.abspath(args[0]), args[1]
    timing = json.load(open(args[args.index('--timing') + 1])) if '--timing' in args else None
    with sync_playwright() as p:
        b = launch(p); pg = b.new_page(viewport={'width': 1080, 'height': 1440})
        if timing: pg.add_init_script(f'window.TIMING={json.dumps(timing)}')
        pg.goto(pathlib.Path(board).as_uri()); pg.wait_for_timeout(300)
        info = pg.evaluate('EVENTS()'); b.close()
    total = info['total']
    mix = np.zeros(int((total + 1) * SR))
    for ev in info['events']:
        s = SOUND[ev['kind']](); s = s / np.abs(s).max() * PEAK[ev['kind']]
        i = int(max(0, ev['t']) * SR); mix[i:i + len(s)] += s[:len(mix) - i]
    mix = np.clip(mix, -1, 1)
    with wave.open(outp, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    print('ok', len(info['events']), 'events ->', outp)

if __name__ == '__main__':
    main()
