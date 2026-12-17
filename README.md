# whiteboard-explainer

<p align="center"><img src="docs/img/hero.gif" width="360" alt="白板生长讲解动画"></p>

把一段讲解做成一张白板：一句一句往上长，镜头跟着讲到的地方走。整期只有一张图，看完就是整道题的答案。

给 Claude Code / Codex 用的 skill，也可以不用 AI、自己跑脚本。出的是 3:4 竖版视频。

## 解决什么问题

讲解动画最常见的做法是每句话换一个画面。我自己做下来，发现两个问题：

- 画面一直在换，观众看完记不住整体结构；
- 想把画面做得「有意思」，就容易做成抽象的点和线，关掉声音根本看不出在讲什么。

讲一道题，其实就是在纸上画一张答题地图：先写结论，再分几块，每块往下展开，最后拉远看全貌。这个 skill 就按这个思路做动画。

## 怎么工作

- **一张答题地图**：整期是一块大白板，每个元素标上第几句出现（`data-in`），出现后一直留着。
- **按字卡点**（`data-at`）：元素可以等说到那个词才出来。比如「分三块：链路追踪、分层指标、评估闭环」，三个框一个一个出。
- **镜头**（`CAM`）：每句一个镜头位置，讲细节推近，讲全貌拉远。
- **`render(t)`**：画面是时间的纯函数，可以任意跳帧，逐帧截图出片。
- **轻音效**：元素出现、箭头描线、镜头大挪动各有一种声音，全部用代码合成。

## 示例

面试题「Agent 怎么做评测」，11 句，33 秒，带轻音效：[视频](examples/agent-eval/preview.mp4) · [白板源文件](examples/agent-eval/board.html)

<p align="center"><img src="examples/agent-eval/sheet.png" width="720" alt="示例的逐句拼图"></p>

## 10 分钟跑出第一个视频

**先确认电脑上有两样东西：**

- Python 3.10 或更新：终端运行 `python3 --version` 看版本号。没有或太旧，去 [python.org/downloads](https://www.python.org/downloads/) 下载安装包，装完重开终端
- Google Chrome（或 Edge）：装在默认位置就行，脚本会直接用它

下面的命令都在终端里、在本文件夹（有 `README.md` 的这一层）里运行。先下载并进入文件夹：

```bash
git clone https://github.com/POOHIEEE/whiteboard-explainer
cd whiteboard-explainer
```

不用 git 的话，在仓库网页点 Code → Download ZIP，解压后 `cd` 进去。

**第 1 步：装依赖**（通常 1–5 分钟，看网速）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

下载很慢的话，最后一行换成国内镜像：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

**第 2 步：复制一份模板**

```bash
mkdir -p my-first
cp template/board.html my-first/
```

**第 3 步：先出拼图**（几秒）

```bash
python template/rec.py my-first/board.html
```

打开 `my-first/sheet.png`，应该看到 11 格画面：从题目「Agent 怎么做评测」开始，每格多长出一点东西。

**第 4 步：出视频**（约 1–3 分钟，会打印进度）

```bash
python template/rec.py my-first/board.html video
```

打开 `my-first/preview.mp4`：33 秒，720×960，没有声音。看到这条视频就算跑通了。

想加轻音效（出现时「啵」、箭头「沙沙」）：

```bash
python template/sfx.py my-first/board.html my-first/sfx.wav
python template/rec.py my-first/board.html video my-first/sfx.wav
```

## 改成你自己的

只改 `my-first/board.html`，改完重跑第 3 步看拼图，满意了再跑第 4 步。

1. **字幕**：找到 `const SUB=[`，一个引号里是一句。
2. **画面**：每个框是一个带 `class="el"` 的元素，`data-in="3"` 表示第 4 句出现（从 0 数），`left` / `top` 是它在白板上的位置。
3. **镜头**：找到 `const CAM=[`，一句一个 `[中心x, 中心y, 缩放]`。缩放大是推近，小是拉远。

先试一个最小的改动：把 `SUB` 第一句和上面 `<!-- s0 题目 -->` 里的题目换成你的题。

- 只换文字，`<b>`、`<span …>`、`<br>` 这些标签留着不动。
- 题目最多 9 个汉字（两个英文字母约算一个汉字）。再长会被画面两边切掉，而且不会报错。要放更长的题目，把同一行的 `font-size:104px` 改小，比如 12 个字用 `78px`。
- 改完先重跑第 3 步看拼图，再重跑第 4 步。不重跑第 4 步，`preview.mp4` 还是旧的。

注意：`SUB` 和 `CAM` 的条数要一样多。模板最后的脚本里还有一个数组 `H`（虚线面板每句的高度），加句或删句时也要同步改。

## 让 AI 帮你做

把整个文件夹放进 skills 目录（Claude Code 是 `~/.claude/skills/`），然后说：

> 用 whiteboard-explainer 把这份逐字稿做成讲解动画，先出拼图给我看。

它会照 [SKILL.md](SKILL.md) 排答题地图、逐句写画面和镜头。

## 依赖

- 无声预览使用 `requirements.txt` 里的 Playwright、Pillow 和 imageio-ffmpeg，以及 Chrome 或 Edge。轻音效和 BGM 使用同文件已列出的 NumPy。
- 对齐、成片混音和闪屏回查需要系统 FFmpeg 和 FFprobe（终端可直接运行 `ffmpeg -version`、`ffprobe -version`）。
- 自动转写使用 Apple Silicon Mac 和可选的 `mlx-audio`（运行 `python -m pip install mlx-audio`，首次转写需要下载 Qwen3-ASR 模型）。传入已有的 `--transcript` 或人工 `--table` 时可以跳过这项依赖。

## 配音成片与回查

从包根目录运行。准备实际录音、按段落标题分组且每行一句的逐字稿，选择脸部正方形裁切 `w:h:x:y`。在工程里先建 `public/` 和 `src/`，供脚本写入小窗与时间轴。

```bash
mkdir -p 工程/public 工程/src
python scripts/align_recording.py --video 录像.mov --script 工程/script.md --project 工程 --crop 460:460:310:90 --table 对齐表.json
```

人工对齐表是 `[{"line":1,"start":0.8,"end":3.2}]` 形式的 JSON，需覆盖全部台词，行号从 1 开始，时间单位为秒。使用自动转写时去掉 `--table`。按 `工程/src/dub-timing.json` 的句级时间在白板上同步动画，并用 `工程/public/face.mp4` 的真人画面和音轨合成 `out/成片-配音版.mp4`，视频用 `yuv420p`。无声预览可直接用上面的模板命令。

用 FFprobe 取配音版时长，生成 BGM，再单独标准化人声，由人声触发背景压低。

```bash
duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 out/成片-配音版.mp4)
python scripts/make_bgm.py "$duration" bgm.wav
ffmpeg -i out/成片-配音版.mp4 -i bgm.wav -filter_complex "[0:a]loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,asplit=2[v][sc];[1:a]aresample=48000,volume=0.2[b];[b][sc]sidechaincompress=threshold=0.015:ratio=8:attack=15:release=600[bd];[v][bd]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -movflags +faststart out/成片-配音版-BGM.mp4
```

抽看开口帧与段落中间帧，检查字幕、口型、动画切点和黑屏。用以下命令导出逐帧平均亮度，检查单帧突变超过 4 且下一帧立即恢复的闪屏，验收值为 0。

```bash
ffmpeg -i out/成片-配音版-BGM.mp4 -vf "scale=270:360,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=yavg.txt" -f null -
```

## 出错了看这里

| 看到什么 | 怎么办 |
|---|---|
| `No module named 'playwright'` | 没进虚拟环境，重新运行 `source .venv/bin/activate` |
| `没找到浏览器` | 装 Google Chrome 后重跑 |
| `pip install` 卡住或超时 | 用上面的国内镜像命令 |
| 中文变成方框 | 系统缺中文字体，装 Noto Sans CJK SC（Mac 自带中文字体，不会遇到） |

在 macOS 上跑通过；Windows 和 Linux 没测。

## 文件

```
SKILL.md              给 AI 读的规则
template/board.html   白板模板（画面、字幕、镜头都在这里）
template/rec.py       出拼图和视频
template/sfx.py       合成轻音效
template/browser.py   找电脑上的浏览器
scripts/align_recording.py  逐句对齐与真人小窗
scripts/make_bgm.py         合成背景音乐
examples/agent-eval/        示例：Agent 怎么做评测
docs/img/                   README 用到的动图
requirements.txt            Python 依赖
LICENSE                     MIT 许可证
```

## 已知限制

没有录音时，「按字卡点」是按字数比例估算的，和真实语速会有一点误差。

## 致谢

- 按字卡点的思路来自 [Motion Canvas](https://motioncanvas.io/) 的 time events。
- 给讲解视频加轻音效的思路来自 [doorlessai/explainer-video](https://github.com/doorlessai/explainer-video)。本仓库的音效全部用代码合成，没有使用其素材。

## 许可证

[MIT](LICENSE)
