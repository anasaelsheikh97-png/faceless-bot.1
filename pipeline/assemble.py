"""Step 4: build one segment per line (clip + voice + caption), then join."""
import subprocess
import textwrap

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def _run(cmd):
    subprocess.run(cmd, check=True, capture_output=True)


def audio_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", path], check=True, capture_output=True, text=True)
    return float(out.stdout.strip())


def build_segment(clip, audio, text, workdir, idx, cfg):
    w, h = cfg["video"]["width"], cfg["video"]["height"]
    dur = audio_duration(audio) + 0.25  # tiny pause between lines
    caption = workdir / f"caption_{idx}.txt"
    caption.write_text("\n".join(textwrap.wrap(text, 24)), encoding="utf-8")
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
          f"setsar=1,fps=30,"
          f"drawtext=fontfile={FONT}:textfile={caption}:fontsize=68:"
          f"fontcolor=white:borderw=4:bordercolor=black:line_spacing=12:"
          f"x=(w-text_w)/2:y=h*0.62")
    out = workdir / f"seg_{idx}.mp4"
    _run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(clip), "-i", str(audio),
          "-t", f"{dur:.2f}", "-vf", vf, "-map", "0:v", "-map", "1:a",
          "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-ar", "44100", "-ac", "2", "-af", "apad", str(out)])
    return out


def join_segments(segments, out_path, workdir):
    listfile = workdir / "list.txt"
    listfile.write_text("".join(f"file '{s.resolve()}'\n" for s in segments))
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listfile),
          "-c", "copy", str(out_path)])
    return out_path
