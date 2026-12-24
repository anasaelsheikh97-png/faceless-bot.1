"""Custom thumbnail: a clean 3D frame (no subtitles) + big short title."""
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = ["/usr/share/fonts/opentype/montserrat/Montserrat-ExtraBold.otf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def _font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def short_title(title, n=4):
    words = re.sub(r"[^\w' ]", "", title).upper().split()
    skip = {"WHEN", "THE", "A", "AN", "IN", "OF", "TO", "IS", "AND", "YOU", "YOUR", "IT"}
    keep = [w for w in words if w not in skip] or words
    return keep[:n]


def make(clip, title, out_path, at=0.6):
    """clip: a raw 3D clip (no captions). Returns the jpg path or None."""
    frame = Path(str(out_path) + ".png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at), "-i", str(clip),
                    "-frames:v", "1", str(frame)], check=True)
    im = Image.open(frame).convert("RGB").resize((1080, 1920))
    d = ImageDraw.Draw(im)
    words = short_title(title)
    lines = [" ".join(words[:2]), " ".join(words[2:])] if len(words) > 2 else [" ".join(words)]
    y = 230
    for i, ln in enumerate(l for l in lines if l):
        size = 190
        f = _font(size)
        while d.textlength(ln, font=f) > 960 and size > 60:   # always fit the width
            size -= 8
            f = _font(size)
        w = d.textlength(ln, font=f)
        d.text(((1080 - w) / 2, y), ln, font=f, fill=(255, 214, 10) if i else "white",
               stroke_width=14, stroke_fill=(20, 16, 22))
        y += 210
    im.save(out_path, "JPEG", quality=88)
    frame.unlink(missing_ok=True)
    return out_path
