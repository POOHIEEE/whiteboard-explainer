"""打开浏览器：优先用电脑上已装的 Chrome / Edge，都没有再用 playwright 自带的 chromium。"""
import sys


def launch(p):
    for ch in ('chrome', 'msedge'):
        try: return p.chromium.launch(channel=ch)
        except Exception: pass
    try: return p.chromium.launch()
    except Exception:
        sys.exit('没找到浏览器。装一个 Google Chrome 再重跑；或者运行：python -m playwright install chromium')
