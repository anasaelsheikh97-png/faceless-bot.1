"""Title-card style overlays: the red TWIST banner and the 'today's rule' card."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = ["/usr/share/fonts/opentype/montserrat/Montserrat-ExtraBold.otf",
         "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
K = 2


def _font(size):
    for f in FONTS:
        try:
            return ImageFont.truetype(f, size * K)
        except OSError:
            continue
    return ImageFont.load_default()


def twist_banner(path):
    W, H = 700 * K, 230 * K
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((20 * K, 28 * K, W - 20 * K, H - 10 * K), radius=34 * K, fill=(0, 0, 0, 90))  # shadow
    d.rounded_rectangle((12 * K, 12 * K, W - 28 * K, H - 40 * K), radius=34 * K,
                        fill=(222, 66, 74), outline=(25, 20, 25), width=9 * K)
    d.rounded_rectangle((34 * K, 26 * K, W - 50 * K, 70 * K), radius=20 * K, fill=(240, 110, 116))
    f = _font(124)
    w = d.textlength("TWIST", font=f)
    x, y = (W - 16 * K - w) / 2, 22 * K
    d.text((x, y), "TWIST", font=f, fill="white", stroke_width=9 * K, stroke_fill=(25, 20, 25))
    im.resize((W // K, H // K), Image.LANCZOS).save(path)
    return path


def rule_card(path, rule):
    """White card: 'THE RULE =' + the changed rule, with the key word in a red pill."""
    words = rule.strip().rstrip(".").split()
    W = 940 * K
    f_head, f_body = _font(66), _font(58)
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    lines, cur = [], []
    for w_ in words:                                  # wrap to the card width
        t = " ".join(cur + [w_])
        if cur and probe.textlength(t, font=f_body) > W - 190 * K:
            lines.append(cur)
            cur = []
        cur.append(w_)
    lines.append(cur)
    lines = lines[:3]
    H = (150 + 104 * len(lines)) * K
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((14 * K, 22 * K, W - 8 * K, H - 4 * K), radius=40 * K, fill=(0, 0, 0, 80))
    d.rounded_rectangle((6 * K, 6 * K, W - 16 * K, H - 22 * K), radius=40 * K,
                        fill=(250, 250, 252), outline=(20, 20, 28), width=9 * K)
    d.text((44 * K, 30 * K), "THE RULE =", font=f_head, fill=(20, 20, 28))
    y = 118 * K
    for i, ln in enumerate(lines):
        d.rounded_rectangle((38 * K, y, W - 60 * K, y + 90 * K), radius=22 * K,
                            fill=(236, 238, 246), outline=(20, 20, 28), width=6 * K)
        x = 64 * K
        for j, w_ in enumerate(ln):
            last = i == len(lines) - 1 and j == len(ln) - 1
            tw = d.textlength(w_ + " ", font=f_body)
            if last:
                d.rounded_rectangle((x - 14 * K, y + 10 * K, x + d.textlength(w_, font=f_body) + 14 * K, y + 80 * K),
                                    radius=14 * K, fill=(222, 66, 74))
                d.text((x, y + 12 * K), w_, font=f_body, fill="white")
            else:
                d.text((x, y + 12 * K), w_, font=f_body, fill=(20, 20, 28))
            x += tw
        y += 104 * K
    im.resize((W // K, H // K), Image.LANCZOS).save(path)
    return path


def day_pill(path, day):
    """Small label: 'IN THIS TOWN  |  DAY N'."""
    W, H = 760 * K, 120 * K
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6 * K, 6 * K, W - 6 * K, H - 6 * K), radius=48 * K, fill=(24, 22, 40, 215),
                        outline=(255, 214, 10), width=6 * K)
    f1, f2 = _font(42), _font(62)
    t1, t2 = "IN THIS TOWN", f"DAY {day}"
    w1, w2 = d.textlength(t1, font=f1), d.textlength(t2, font=f2)
    x = (W - (w1 + 48 * K + w2)) / 2
    d.text((x, 34 * K), t1, font=f1, fill="white")
    d.rounded_rectangle((x + w1 + 20 * K, 20 * K, x + w1 + 40 * K + w2 + 12 * K, H - 20 * K), radius=30 * K,
                        fill=(255, 214, 10))
    d.text((x + w1 + 30 * K, 22 * K), t2, font=f2, fill=(24, 22, 40))
    im.resize((W // K, H // K), Image.LANCZOS).save(path)
    return path
