"""预览：逐句截图拼成一张图，或出一条无声/带音效的预览 mp4。

用法：
  python3 rec.py board.html                 # 逐句截图 + 拼图 sheet.png
  python3 rec.py board.html video           # 再出 preview.mp4（无声）
  python3 rec.py board.html video sfx.wav   # 预览带上音效（先跑 sfx.py）
  python3 rec.py board.html video sfx.wav --timing timing.json   # 按真实录音时间轴
timing.json = [{"start":秒,"end":秒}, ...]，每句一项。
"""
import json, os, pathlib, shutil, subprocess, sys
from playwright.sync_api import sync_playwright
from PIL import Image
from browser import launch

args = sys.argv[1:]
if not args or not os.path.isfile(args[0]): sys.exit('用法：python rec.py 你的board.html [video] [sfx.wav]')
board = os.path.abspath(args[0]); D = os.path.dirname(board)
timing = None
if '--timing' in args:
    timing = json.load(open(args[args.index('--timing') + 1]))
sfx = next((a for a in args if a.endswith('.wav')), None)
FPS = 30

def ffmpeg_bin():
    if shutil.which('ffmpeg'): return 'ffmpeg'
    try:
        import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception: sys.exit('没找到 ffmpeg，运行：pip install imageio-ffmpeg')

with sync_playwright() as p:
    b = launch(p)
    pg = b.new_page(viewport={'width': 1080, 'height': 1440})
    if timing:
        pg.add_init_script(f'window.TIMING={json.dumps(timing)}')
    pg.goto(pathlib.Path(board).as_uri()); pg.wait_for_timeout(500)
    info = pg.evaluate('EVENTS()'); N, TOTAL = info['n'], info['total']
    # 每句收口前一刻截一张（这句的东西都出来了）
    for i in range(N):
        t = pg.evaluate(f'(()=>{{const s={i}<{N-1}?st({i}+1):TOTAL;return s-0.3}})()')
        pg.evaluate(f'render({t})'); pg.screenshot(path=f'{D}/k{i:02d}.png')
    if 'video' in args:
        cmd = [ffmpeg_bin(), '-y', '-v', 'error', '-f', 'image2pipe', '-framerate', str(FPS), '-c:v', 'mjpeg', '-i', '-']
        if sfx: cmd += ['-i', sfx]
        cmd += ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-vf', 'scale=720:960']
        if sfx: cmd += ['-c:a', 'aac', '-b:a', '160k', '-shortest']
        cmd += ['-movflags', '+faststart', f'{D}/preview.mp4']
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        for f in range(int(TOTAL * FPS)):
            pg.evaluate(f'render({f / FPS})'); ff.stdin.write(pg.screenshot(type='jpeg', quality=88))
            if f % (FPS * 5) == 0: print(f'出视频 {f / FPS:.0f}/{TOTAL:.0f} 秒', flush=True)
        ff.stdin.close()
        if ff.wait(): sys.exit('ffmpeg 出错，看上面的报错')
        print('视频：', f'{D}/preview.mp4')
    b.close()

cols = 6; rows = (N + cols - 1) // cols
W = Image.new('RGB', (cols * 370 + 10, rows * 490 + 10), '#2a2f38')
for i in range(N):
    W.paste(Image.open(f'{D}/k{i:02d}.png').resize((360, 480)), (10 + (i % cols) * 370, 10 + (i // cols) * 490))
    os.remove(f'{D}/k{i:02d}.png')
W.save(f'{D}/sheet.png')
print('拼图：', f'{D}/sheet.png', f'（{N} 句，{TOTAL:.1f} 秒）')
