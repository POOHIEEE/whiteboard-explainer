"""把本人录的口播视频（画面+声音）按台词逐句对齐，生成真人小窗视频 face.mp4 和动画时间轴 dub-timing.json。

用法（在 Mac 上，用装了 mlx_audio 的 Python）：
  python scripts/align_recording.py \
      --video 录像.mov --script 工程/script.md --project 工程目录 \
      --crop 460:460:310:90 [--speed 1.2] [--transcript 已有转写.json]

固定规则（不要改）：
- 每句前留 0.10 秒、后留 0.15 秒；整体加速 1.2 倍（不变调）；
- 片头第一句前 4 帧；同段句间 3 帧；换段 10 帧；片尾 24 帧；空隙用上一帧定格 + 静音；
- 句内低于 -35 dB 且超过 0.25 秒的静音，仅保留 0.08 秒。
- 同一句读了多遍，只保留最后一遍。
输出：工程/public/face.mp4、工程/src/dub-timing.json、工程/对齐报告.md
"""
import argparse, json, re, subprocess, tempfile, difflib, wave
from pathlib import Path

FPS = 30
LEAD, GAP_LINE, GAP_SCENE, TAIL = 4, 3, 10, 24
MIN_PAUSE, KEEP_PAUSE = 0.25, 0.08
PRE, POST = 0.10, 0.15

def sh(*a):
    return subprocess.run(a, check=True, capture_output=True, text=True)

def read_script(p):
    secs, cur = [], None
    for raw in Path(p).read_text(encoding='utf-8').splitlines():
        l = raw.strip()
        if not l or l.startswith('# ') or l.startswith('一句话版'):
            continue
        m = re.match(r'^##\s+(\S+)', l)
        if m:
            cur = {'id': m.group(1), 'lines': []}; secs.append(cur); continue
        if cur: cur['lines'].append(l)
    return secs

def speech_segments(wav, dur):
    r = subprocess.run(['ffmpeg', '-i', wav, '-af', 'silencedetect=n=-35dB:d=0.35', '-f', 'null', '-'], capture_output=True, text=True)
    st = [float(x) for x in re.findall(r'silence_start: ([\d.]+)', r.stderr)]
    en = [float(x) for x in re.findall(r'silence_end: ([\d.]+)', r.stderr)]
    segs, t = [], 0.0
    for s, e in zip(st, en + [dur]):
        if s - t > 0.25: segs.append([round(t, 3), round(s, 3)])
        t = e
    if dur - t > 0.25: segs.append([round(t, 3), round(dur, 3)])
    return segs

def detect_pauses(wav, duration):
    result = sh('ffmpeg', '-hide_banner', '-i', wav, '-af',
                'silencedetect=n=-35dB:d=0.10', '-f', 'null', '-')
    starts = [float(t) for t in re.findall(r'silence_start: (-?[\d.]+)', result.stderr)]
    ends = [float(t) for t in re.findall(r'silence_end: (-?[\d.]+)', result.stderr)]
    return list(zip(starts, ends + [duration]))


def trim_pauses(ranges, pauses, duration):
    """Keep table-directed cuts and shorten the silence inside each retained range."""
    clips, cuts = [], []
    for index, (start, end) in enumerate(ranges):
        start = max(0, start - (PRE if index == 0 else KEEP_PAUSE / 2))
        end = min(duration, end + (POST if index == len(ranges) - 1 else KEEP_PAUSE / 2))
        for left, right in pauses:
            left, right = max(left, start), min(right, end)
            if right <= left:
                continue
            if left == start and right < end and right - left > KEEP_PAUSE / 2:
                start = right - KEEP_PAUSE / 2
            elif right == end and left > start and right - left > KEEP_PAUSE / 2:
                end = left + KEEP_PAUSE / 2
            elif left > start and right < end and right - left > MIN_PAUSE:
                clips.append((start, left + KEEP_PAUSE / 2))
                cuts.append((left, right))
                start = right - KEEP_PAUSE / 2
        clips.append((start, end))
    return clips, cuts


def asr(video, segs):
    from mlx_audio.stt import load
    model = load('mlx-community/Qwen3-ASR-0.6B-8bit')
    tmp = Path(tempfile.mkdtemp()); out = []
    for i, (a, b) in enumerate(segs):
        w = tmp / f'{i:03d}.wav'
        sh('ffmpeg', '-v', 'error', '-y', '-ss', str(a), '-to', str(b), '-i', video, '-vn', '-ac', '1', '-ar', '16000', str(w))
        r = model.generate(str(w), language='Chinese')
        out.append({'start': a, 'end': b, 'text': getattr(r, 'text', str(r)).strip()})
        print(f'{i+1}/{len(segs)} {a:.1f}-{b:.1f} {out[-1]["text"]}', flush=True)
    return out

def norm(s):
    return re.sub(r'[^一-鿿A-Za-z0-9]', '', s).lower()

def cover(seg, line):
    """seg 的字有多少落在 line 里（0-1）。"""
    a, b = norm(seg), norm(line)
    if not a: return 0.0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(x.size for x in m.get_matching_blocks()) / len(a)

def align(trans, lines):
    """按顺序把每段转写分给某一句台词（只允许留在当前句、回到前一句重读、或往后跳最多 3 句）。"""
    assign, cur = [], 0
    for t in trans:
        cands = range(max(0, cur - 1), min(len(lines), cur + 4))
        best = max(cands, key=lambda k: (cover(t['text'], lines[k]), -abs(k - cur)))
        sc = cover(t['text'], lines[best])
        if sc < 0.45 or len(norm(t['text'])) < 2:
            assign.append(None); continue
        assign.append(best); cur = best
    # 每句取「最后一遍」：同一句再次从开头读起（或被别的句子隔开后又出现）就算新的一遍
    groups, prev = {}, None
    for i, k in enumerate(assign):
        if k is None: continue
        head = norm(lines[k])[:4]
        restart = k in groups and k == prev and head and norm(trans[i]['text']).startswith(head[:3])
        if k == prev and not restart:
            groups[k][-1].append(i)
        else:
            groups.setdefault(k, []).append([i])
        prev = k
    res = {}
    for k, gs in groups.items():
        g = gs[-1]
        res[k] = {'start': trans[g[0]]['start'], 'end': trans[g[-1]]['end'], 'asr': ''.join(trans[i]['text'] for i in g), 'takes': len(gs)}
    return res

def nframes(p):
    r = sh('ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', str(p))
    return int(r.stdout.strip())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True); ap.add_argument('--script', required=True); ap.add_argument('--project', required=True)
    ap.add_argument('--crop', required=True, help='w:h:x:y，脸所在的正方形区域')
    ap.add_argument('--speed', type=float, default=1.2); ap.add_argument('--transcript')
    ap.add_argument('--table', help='人工对齐表 JSON：[{line, start, end}]，有它就跳过转写和自动匹配')
    a = ap.parse_args()
    proj = Path(a.project); secs = read_script(a.script)
    lines = [l for s in secs for l in s['lines']]
    owner = [s['id'] for s in secs for _ in s['lines']]
    dur = float(sh('ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', a.video).stdout)
    tmp = Path(tempfile.mkdtemp())
    wav = str(tmp / 'a.wav'); sh('ffmpeg', '-v', 'error', '-y', '-i', a.video, '-vn', '-ac', '1', '-ar', '48000', wav)
    if a.table:
        rows = json.loads(Path(a.table).read_text(encoding='utf-8'))
        if len(rows) != len(lines): raise SystemExit(f'对齐表 {len(rows)} 行，台词 {len(lines)} 句，对不上')
        got = {r['line'] - 1: {'start': r['start'], 'end': r['end'], 'asr': r.get('asr', ''), 'takes': 1, 'segs': r.get('segs')} for r in rows}
        trans = None
    elif a.transcript and Path(a.transcript).exists():
        trans = json.loads(Path(a.transcript).read_text())
    else:
        trans = asr(a.video, speech_segments(wav, dur))
        (proj / '转写-逐段.json').write_text(json.dumps(trans, ensure_ascii=False, indent=1), encoding='utf-8')
    if trans is not None: got = align(trans, lines)
    missing = [i + 1 for i in range(len(lines)) if i not in got]
    report = ['# 对齐报告', '', f'台词 {len(lines)} 句，对上 {len(got)} 句。']
    if missing:
        report += [f'**缺少的句子（行号）：{missing}**——先人工在 转写-逐段.json 里找到对应时间，补进 对齐表.json 后用 --transcript 重跑。']
        (proj / '对齐报告.md').write_text('\n'.join(report), encoding='utf-8'); print('\n'.join(report)); raise SystemExit(1)
    table = [{'line': i + 1, 'text': lines[i], **got[i]} for i in range(len(lines))]
    (proj / '对齐表.json').write_text(json.dumps(table, ensure_ascii=False, indent=1), encoding='utf-8')
    vf = f'crop={a.crop},scale=480:480,setpts=PTS/{a.speed},fps={FPS},format=yuv420p'
    parts, timing, cum, scene_start = [], {}, 0, {}
    pauses = detect_pauses(wav, dur)
    pause_log = []
    for i, row in enumerate(table):
        sid = owner[i]
        last_in_scene = i == len(lines) - 1 or owner[i + 1] != sid
        gap = TAIL if i == len(lines) - 1 else (GAP_SCENE if last_in_scene else GAP_LINE)
        lead = LEAD if i == 0 else 0
        speech = tmp / f'{i:03d}s.mp4'
        ranges = row.get('segs') or [[row['start'], row['end']]]
        clips, cuts = trim_pauses(ranges, pauses, dur)
        pause_log.append({'line': i + 1, 'source': clips, 'pauses': cuts})
        if len(clips) == 1:
            s0, s1 = clips[0]
            sh('ffmpeg', '-v', 'error', '-y', '-ss', f'{s0:.3f}', '-to', f'{s1:.3f}', '-i', a.video, '-vf', vf,
               '-af', f'atempo={a.speed},aresample=48000', '-ac', '2', '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-c:a', 'aac', '-b:a', '160k', str(speech))
        else:
            ins, fc = [], ''
            for j, (x0, x1) in enumerate(clips):
                ins += ['-ss', f'{x0:.3f}', '-to', f'{x1:.3f}', '-i', a.video]
                fc += f'[{j}:v]{vf}[v{j}];[{j}:a]atempo={a.speed},aresample=48000[a{j}];'
            fc += ''.join(f'[v{j}][a{j}]' for j in range(len(clips))) + f'concat=n={len(clips)}:v=1:a=1[v][a]'
            sh('ffmpeg', '-v', 'error', '-y', *ins, '-filter_complex', fc, '-map', '[v]', '-map', '[a]', '-ac', '2',
               '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-c:a', 'aac', '-b:a', '160k', str(speech))
        n = nframes(speech)
        part = tmp / f'{i:03d}.mp4'
        v = f'tpad=start_mode=clone:start={lead}:stop_mode=clone:stop={gap}'
        au = f'adelay={int(lead*1000/FPS)}:all=1,apad=whole_dur={(lead+n+gap)/FPS:.4f}'
        sh('ffmpeg', '-v', 'error', '-y', '-i', str(speech), '-vf', v, '-af', au, '-frames:v', str(lead + n + gap),
           '-c:v', 'libx264', '-crf', '18', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', str(part))
        tot = nframes(part); parts.append((part, tot))
        start, end = cum + lead, cum + lead + n
        if sid not in scene_start: scene_start[sid] = 0 if i == 0 else start
        base = scene_start[sid]
        timing.setdefault(sid, {'lines': []})['lines'].append({'text': row['text'], 'from': start - base, 'to': end - base})
        cum += tot
        if last_in_scene: timing[sid]['frames'] = cum - base
    lst = tmp / 'list.txt'
    entries = []
    cursor = 0
    for part, frames in parts:
        micros = round((cursor + frames) * 1_000_000 / FPS) - round(cursor * 1_000_000 / FPS)
        entries.append(f"file '{part}'\nduration {micros / 1_000_000:.6f}\n")
        cursor += frames
    lst.write_text(''.join(entries))
    voice = tmp / 'voice.wav'
    with wave.open(str(voice), 'wb') as track:
        track.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
        for part, frames in parts:
            pcm = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(part),
                                           '-vn', '-ac', '2', '-ar', '48000', '-f', 's16le', '-'])
            size = frames * (48000 // FPS) * 4
            track.writeframesraw(pcm[:size].ljust(size, b'\0'))
    (proj / 'public').mkdir(exist_ok=True)
    sh('ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst), '-i', str(voice),
       '-map', '0:v:0', '-map', '1:a:0', '-bsf:v', 'setts=pts=round(PTS*TB*30)/(TB*30):dts=round(DTS*TB*30)/(TB*30)',
       '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(proj / 'public' / 'face.mp4'))
    (proj / '剪停顿记录.json').write_text(json.dumps(pause_log, ensure_ascii=False, indent=1), encoding='utf-8')
    total = nframes(proj / 'public' / 'face.mp4'); s = sum(t['frames'] for t in timing.values())
    (proj / 'src' / 'dub-timing.json').write_text(json.dumps(timing, ensure_ascii=False, indent=1), encoding='utf-8')
    report += ['', f'face.mp4 总帧数 {total}，时间轴合计 {s}，差 {total - s} 帧（必须 ≤ 2）。', '', '| 行 | 读了几遍 | 识别出的文字 |', '|---|---|---|']
    for r in table:
        flag = ' ⚠' if difflib.SequenceMatcher(None, norm(r['asr']), norm(r['text'])).ratio() < 0.8 else ''
        report.append(f"| {r['line']}{flag} | {r['takes']} | {r['asr']} |")
    (proj / '对齐报告.md').write_text('\n'.join(report), encoding='utf-8')
    print('\n'.join(report[:6]))
    if abs(total - s) > 2: raise SystemExit('时间轴和 face.mp4 对不上，先别渲染')

if __name__ == '__main__':
    main()
