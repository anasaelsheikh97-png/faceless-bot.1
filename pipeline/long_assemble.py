"""Long video assembly: one still picture per scene with a slow camera move (push / pull / pan),
Arabic captions (shaped right-to-left by ffmpeg) and the narration; scenes joined with short dips."""
import math
import re
import unicodedata
import subprocess
from pathlib import Path

W, H, FPS = 1920, 1080, 30
MOVES = ["push", "pan_r", "pull", "push_up", "pan_l", "pull_up"]


def _font():
    for q in ("sans:lang=ar:bold", "Noto Naskh Arabic:bold", "Amiri:bold", "sans:lang=ar", "DejaVu Sans:bold"):
        try:
            f = subprocess.run(["fc-match", "-f", "%{file}", q], capture_output=True, text=True).stdout.strip()
            if f and Path(f).exists():
                return f
        except Exception:
            pass
    return "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def audio_len(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def _wrap(words, width=40):
    lines, cur = [], []
    for w in words:
        if cur and len(" ".join(cur + [w])) > width:
            lines.append(" ".join(cur))
            cur = []
        cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return "\n".join(lines)


def chunks(text, max_words=9):
    """caption chunks: break at punctuation first, then at max_words."""
    text = "".join(ch for ch in str(text) if unicodedata.category(ch) not in ("Cf", "Cc", "Co", "Cs") or ch in " \n")
    parts = [p for p in re.split(r"(?<=[\.\!\?،؛:؟,])\s+", text.strip()) if p]
    out = []
    for p in parts:
        w = p.split()
        n = max(1, math.ceil(len(w) / max_words))
        size = math.ceil(len(w) / n)
        out += [w[i:i + size] for i in range(0, len(w), size)]
    return out


def _zoompan(move, n):
    z0, z1 = (1.0, 1.17) if "push" in move else (1.17, 1.0)
    if move.startswith("pan"):
        z = "1.13"
        x = f"(iw-iw/zoom)*{'on' if move == 'pan_r' else '(' + str(n) + '-on)'}/{n}"
        y = "(ih-ih/zoom)/2"
    else:
        z = f"{z0}+({z1}-{z0})*on/{n}"
        x = "iw/2-(iw/zoom/2)"
        y = "(ih-ih/zoom)*0.55" if move.endswith("_up") else "ih/2-(ih/zoom/2)"
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={FPS}"


def build_scene_clip(still, audio, text, dur, speech, idx, workdir, font, move):
    workdir = Path(workdir)
    n = int(math.ceil(dur * FPS))
    up = workdir / f"up_{idx}.png"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(still), "-vf",
                    "scale=3200:-2:flags=lanczos", str(up)], check=True)
    cks = chunks(text)
    weights = [max(len(" ".join(c)), 6) for c in cks]
    tot = float(sum(weights))
    vf = [_zoompan(move, n)]
    t = 0.0
    for k, (c, wt) in enumerate(zip(cks, weights)):
        d = speech * wt / tot
        a, b = t, (t + d if k < len(cks) - 1 else dur)
        t += d
        f = workdir / f"cap_{idx}_{k}.txt"
        f.write_text(_wrap(c), encoding="utf-8")
        vf.append(f"drawtext=fontfile='{font}':textfile='{f}':fontsize=56:fontcolor=white:borderw=3:bordercolor=black@0.9:"
                  f"box=1:boxcolor=black@0.38:boxborderw=18:line_spacing=10:x=(w-text_w)/2:y=h-text_h-70:"
                  f"enable='between(t,{a:.2f},{b:.2f})'")
    vf.append(f"fade=t=in:st=0:d=0.35,fade=t=out:st={max(dur - 0.35, 0):.2f}:d=0.35,format=yuv420p")
    out = workdir / f"scene_{idx}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "1", "-i", str(up), "-i", str(audio),
                    "-vf", ",".join(vf), "-af", f"apad=pad_dur=2,afade=t=in:d=0.05,aresample=44100",
                    "-t", f"{dur:.3f}", "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                    "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-shortest", str(out)], check=True)
    up.unlink(missing_ok=True)
    return out


def join(clips, out, workdir):
    lst = Path(workdir) / "list.txt"
    lst.write_text("\n".join(f"file '{Path(c).resolve()}'" for c in clips), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
    return out


def thumbnail(still, title, out, font):
    f = Path(out).with_suffix(".txt")
    f.write_text(_wrap(title.split(), 18), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(still), "-vf",
                    f"scale=1280:720,eq=brightness=-0.08,drawtext=fontfile='{font}':textfile='{f}':fontsize=96:"
                    f"fontcolor=white:borderw=6:bordercolor=black:x=(w-text_w)/2:y=(h-text_h)/2:line_spacing=14",
                    "-frames:v", "1", "-q:v", "3", str(out)], check=True)
    return out
