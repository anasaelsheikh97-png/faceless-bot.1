"""Step 4: build one segment per line (clip + voice + animated captions), then join.

Style: slow cinematic pan on the footage, colour grade + vignette, and big
word-by-word captions (uppercase, yellow, thick outline) timed to the voice.
"""
import glob
import re
import subprocess

_FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/montserrat/Montserrat-ExtraBold.otf",
    "/usr/share/fonts/opentype/montserrat/Montserrat-Bold.otf",
    "/usr/share/fonts/truetype/montserrat/Montserrat-ExtraBold.ttf",
    "/usr/share/fonts/truetype/montserrat/Montserrat-Bold.ttf",
    "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _font():
    for p in _FONT_CANDIDATES:
        if glob.glob(p):
            return p
    return _FONT_CANDIDATES[-1]


FONT = _font()


def _run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("ffmpeg failed: " + r.stderr[-800:])


def audio_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], check=True, capture_output=True, text=True)
    return float(out.stdout.strip())


def _chunks(text, max_chars=24):
    """Split narration into caption chunks of 2-4 words (easier to read than 1-3)."""
    words = re.sub(r"\s+", " ", text).strip().split(" ")
    out, cur = [], []
    for w in words:
        if cur and (len(" ".join(cur + [w])) > max_chars or len(cur) >= 4):
            out.append(cur)
            cur = []
        cur.append(w)
        if w[-1:] in ".!?" and cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [" ".join(c) for c in out]


_WHISPER = {}


def _word_times(audio):
    """[(word, start, end)] from Whisper (tiny, on the runner), or None when it is not available."""
    try:
        if "m" not in _WHISPER:
            from faster_whisper import WhisperModel
            _WHISPER["m"] = WhisperModel("tiny.en", device="cpu", compute_type="int8")
        segs, _ = _WHISPER["m"].transcribe(str(audio), word_timestamps=True, language="en", beam_size=1)
        words = [(wd.word.strip(), wd.start, wd.end) for sg in segs for wd in sg.words if wd.word.strip()]
        return words or None
    except Exception as e:
        if not _WHISPER.get("warned"):
            print("Word timing unavailable, using even timing:", str(e)[:100], flush=True)
            _WHISPER["warned"] = True
        return None


def _chunk_times(chunks, speech_dur, words):
    """start time of every chunk from the real word times; None if they look wrong."""
    n_text = sum(len(c.split()) for c in chunks)
    if not words or n_text == 0:
        return None
    m = len(words)
    starts, i = [], 0
    for c in chunks:
        j = int(round(i * (m - 1) / max(n_text - 1, 1)))
        starts.append(min(max(words[j][1], 0.0), speech_dur))
        i += len(c.split())
    if any(b < a for a, b in zip(starts, starts[1:])):
        return None
    starts[0] = 0.0
    return starts


def _caption_filters(text, speech_dur, workdir, idx, w, h, y="h*0.60", audio=None):
    chunks = _chunks(text)
    weights = [max(len(c), 3) for c in chunks]
    total = float(sum(weights))
    real = _chunk_times(chunks, speech_dur, _word_times(audio)) if audio else None
    filters, t = [], 0.0
    for n, (c, wt) in enumerate(zip(chunks, weights)):
        d = speech_dur * wt / total
        start, end = t, t + d
        t = end
        if real:
            start = real[n]
            end = real[n + 1] if n + 1 < len(real) else speech_dur + 0.3
        if n == len(chunks) - 1:
            end = speech_dur + 0.3
        f = workdir / f"cap_{idx}_{n}.txt"
        f.write_text(c.upper(), encoding="utf-8")
        size = int(max(64, min(108, (w * 0.88) / (0.66 * max(len(c), 1)))))
        filters.append(
            f"drawtext=fontfile={FONT}:textfile={f}:fontsize={size}:"
            f"fontcolor=0xFFD60A:borderw=7:bordercolor=black:"
            f"shadowcolor=black@0.6:shadowx=4:shadowy=5:"
            f"x=(w-text_w)/2:y={y}:enable='between(t,{start:.2f},{end:.2f})'")
    return ",".join(filters)


def build_segment(clip, audio, text, workdir, idx, cfg, actor=None, listener=None,
                  plain=False, cap_y=None, overlays=None):
    """actor: {"sprites": make_sprites() dict, "slot": "left"|"right"|"center"} for the speaker.
    listener: sprites dict of the character standing silently on the other side, or None."""
    w, h = cfg["video"]["width"], cfg["video"]["height"]
    speech = audio_duration(audio)
    dur = speech + 0.25  # tiny pause between lines
    pw, ph = int(w * 1.16) // 2 * 2, int(h * 1.16) // 2 * 2
    px = f"(iw-ow)*t/{dur:.2f}" if idx % 2 == 0 else f"(iw-ow)*(1-t/{dur:.2f})"
    cap_y = cap_y or ("h*0.40" if actor else "h*0.60")
    if plain:   # pre-rendered 3D clip: no pan/grade, just captions
        # soft bloom (bright areas glow), warm grade, light vignette
        base = (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,fps=30,"
                "eq=contrast=1.06:saturation=1.15,unsharp=5:5:0.7,"
                "split[a][b];[b]curves=all='0/0 0.78/0 1/1',gblur=sigma=22[g];"
                "[a][g]blend=all_mode=screen:all_opacity=0.22,vignette=PI/6,"
                + _caption_filters(text, speech, workdir, idx, w, h, cap_y, audio=audio if cfg.get("whisper_captions", True) else None))
    else:
      base = (f"[0:v]scale={pw}:{ph}:force_original_aspect_ratio=increase,"
              f"crop={w}:{h}:x='{px}':y='(ih-oh)/2',"
              f"setsar=1,fps=30,"
              f"eq=contrast=1.08:saturation=1.18:brightness=-0.08,"
              f"vignette=PI/5,"
              + _caption_filters(text, speech, workdir, idx, w, h, cap_y, audio=audio if cfg.get("whisper_captions", True) else None))
    out = workdir / f"seg_{idx}.mp4"
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-i", str(audio)]
    if overlays:     # [(png, start, end, y_fraction)] pop-in cards (rule card, TWIST banner)
        parts, last, n = [base + "[bg]"], "bg", 2
        for item in overlays:
            png, a, b, yf = item[:4]
            static = len(item) > 4 and item[4]
            wf = item[5] if len(item) > 5 else 0.80
            cmd += ["-loop", "1", "-i", str(png)]
            if static:      # always-on label (no pop-in)
                parts.append(f"[{n}:v]format=rgba,scale=w={int(w * wf)}:h=-1[ov{n}]")
            else:
                pop = f"min((t-{a:.2f})/0.18,1)"
                parts.append(f"[{n}:v]format=rgba,scale=w='{int(w * wf)}*(0.6+0.4*{pop})':h=-1:eval=frame[ov{n}]")
            parts.append(f"[{last}][ov{n}]overlay=x=(W-w)/2:y=H*{yf}-h/2:"
                         f"enable='between(t,{a:.2f},{b:.2f})'[o{n}]")
            last, n = f"o{n}", n + 1
        fc = ";".join(parts) + f";[{last}]null[v]"
    elif not actor:
        fc = base + "[v]"
    else:
        sp, slot = actor["sprites"], actor["slot"]
        size = int(w * (0.80 if slot == "center" else 0.62)) // 2 * 2
        sc = size / 800.0
        cx = {"left": 0.30, "right": 0.70, "center": 0.5}[slot] * w
        speaking = f"lt(t,{speech:.2f})"
        excited = text.strip().endswith(("!", "?"))
        ease = "pow(1-min(t/0.28,1),2)"
        dx = {"left": f"(-{0.55 * w:.0f}*{ease})", "right": f"({0.55 * w:.0f}*{ease})",
              "center": "0"}[slot]
        dy = f"({0.35 * h:.0f}*{ease})" if slot == "center" else "0"
        bob = f"(8*sin(9*t)*{speaking}+3*sin(3*t)*(1-{speaking}))"
        hop = f"(-45*abs(sin(7*t))*{speaking})" if excited else "0"
        x0 = f"({cx - size / 2:.1f}+{dx})"
        y0 = f"({h - size + 12}+{dy}+{bob}+{hop})"
        talk = f"lt(mod(t,0.34),0.17)*{speaking}"
        rot = "rotate=a='0.05*sin(5*t)':c=black@0:ow=iw:oh=ih"
        parts = [base + "[bg]"]
        inputs, n = [], 2
        last = "bg"
        if listener:
            lsize = int(w * 0.46) // 2 * 2
            lcx = {"left": 0.70, "right": 0.30}.get(slot, 0.78) * w
            inputs += ["-loop", "1", "-i", str(listener["full"])]
            parts.append(f"[{n}:v]scale={lsize}:-1,format=rgba,"
                         f"colorchannelmixer=rr=0.55:gg=0.55:bb=0.55[ls]")
            parts.append(f"[{last}][ls]overlay=x={lcx - lsize / 2:.0f}:"
                         f"y='{h - lsize + 70}+4*sin(3*t)'[l1]")
            last, n = "l1", n + 1
        inputs += ["-loop", "1", "-i", str(sp["closed"]), "-loop", "1", "-i", str(sp["open"])]
        parts.append(f"[{n}:v]scale={size}:-1,format=rgba,{rot}[bc]")
        parts.append(f"[{n + 1}:v]scale={size}:-1,format=rgba,{rot}[bo]")
        parts.append(f"[{last}][bc]overlay=x='{x0}':y='{y0}':enable='1-({talk})'[o1]")
        parts.append(f"[o1][bo]overlay=x='{x0}':y='{y0}':enable='{talk}'[o2]")
        last, n = "o2", n + 2
        if sp.get("arm"):
            asz = int(800 * sc) // 2 * 2
            inputs += ["-loop", "1", "-i", str(sp["arm"])]
            ang_l = f"0.18+0.30*sin(8*t)*{speaking}"
            ang_r = (f"(-2.4+0.35*sin(14*t))*{speaking}-0.18*(1-{speaking})" if excited
                     else f"-0.18-0.30*sin(8*t+1.6)*{speaking}")
            parts.append(f"[{n}:v]scale={asz}:-1,format=rgba,split=2[a0][a1]")
            parts.append(f"[a0]rotate=a='{ang_l}':c=black@0:ow=iw:oh=ih[al]")
            parts.append(f"[a1]rotate=a='{ang_r}':c=black@0:ow=iw:oh=ih[ar]")
            parts.append(f"[{last}][al]overlay=x='{x0}+{152 * sc - asz / 2:.1f}':"
                         f"y='{y0}+{490 * sc - asz / 2:.1f}'[o3]")
            parts.append(f"[o3][ar]overlay=x='{x0}+{647 * sc - asz / 2:.1f}':"
                         f"y='{y0}+{490 * sc - asz / 2:.1f}'[v]")
        else:
            parts.append(f"[{last}]null[v]")
        fc = ";".join(parts)
        cmd += inputs
    cmd += ["-t", f"{dur:.2f}", "-filter_complex", fc, "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-ar", "44100", "-ac", "2", "-af", "apad", str(out)]
    _run(cmd)
    return out


def join_segments(segments, out_path, workdir):
    listfile = workdir / "list.txt"
    listfile.write_text("".join(f"file '{s.resolve()}'\n" for s in segments))
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
          "-c", "copy", str(out_path)])
    return out_path
