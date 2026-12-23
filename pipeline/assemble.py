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


def _chunks(text, max_chars=16):
    """Split narration into short caption chunks of 1-3 words."""
    words = re.sub(r"\s+", " ", text).strip().split(" ")
    out, cur = [], []
    for w in words:
        if cur and (len(" ".join(cur + [w])) > max_chars or len(cur) >= 3):
            out.append(cur)
            cur = []
        cur.append(w)
        if w[-1:] in ".!?" and cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [" ".join(c) for c in out]


def _caption_filters(text, speech_dur, workdir, idx, w, h, y="h*0.60"):
    chunks = _chunks(text)
    weights = [max(len(c), 3) for c in chunks]
    total = float(sum(weights))
    filters, t = [], 0.0
    for n, (c, wt) in enumerate(zip(chunks, weights)):
        d = speech_dur * wt / total
        start, end = t, t + d
        t = end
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


def build_segment(clip, audio, text, workdir, idx, cfg, sprites=None):
    """sprites: (mouth_closed_png, mouth_open_png) of the speaking character, or None."""
    w, h = cfg["video"]["width"], cfg["video"]["height"]
    speech = audio_duration(audio)
    dur = speech + 0.25  # tiny pause between lines
    pw, ph = int(w * 1.16) // 2 * 2, int(h * 1.16) // 2 * 2
    # slow pan, alternating direction per segment
    px = f"(iw-ow)*t/{dur:.2f}" if idx % 2 == 0 else f"(iw-ow)*(1-t/{dur:.2f})"
    cap_y = "h*0.40" if sprites else "h*0.60"
    base = (f"[0:v]scale={pw}:{ph}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h}:x='{px}':y='(ih-oh)/2',"
            f"setsar=1,fps=30,"
            f"eq=contrast=1.08:saturation=1.18:brightness=-0.08,"
            f"vignette=PI/5,"
            + _caption_filters(text, speech, workdir, idx, w, h, cap_y))
    out = workdir / f"seg_{idx}.mp4"
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-i", str(audio)]
    if sprites:
        closed, opened = sprites
        size = int(w * 0.80)
        talk = f"lt(mod(t,0.34),0.17)*lt(t,{speech:.2f})"
        bob = "H-h+10+9*sin(9*t)"
        fc = (base + "[bg];"
              f"[2:v]scale={size}:-1,format=rgba[a];[3:v]scale={size}:-1,format=rgba[b];"
              f"[bg][a]overlay=x=(W-w)/2:y='{bob}':enable='1-({talk})'[v1];"
              f"[v1][b]overlay=x=(W-w)/2:y='{bob}':enable='{talk}'[v]")
        cmd += ["-loop", "1", "-i", str(closed), "-loop", "1", "-i", str(opened)]
    else:
        fc = base + "[v]"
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
