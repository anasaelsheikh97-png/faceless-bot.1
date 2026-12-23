"""Draws original cartoon characters (head + shoulders) as PNG sprites.

Each character has a "look" (skin, hair colour/style, shirt colour, accessory) and
two sprites: mouth closed / mouth open, so the character can "talk" in the video.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf"
FONT_FALLBACK = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

SKIN = {"light": (255, 214, 170), "tan": (232, 180, 128),
        "brown": (180, 120, 80), "dark": (112, 72, 52)}
HAIR = {"brown": (70, 45, 30), "black": (30, 30, 40), "red": (200, 60, 40),
        "blonde": (240, 200, 80), "gray": (190, 190, 200), "blue": (60, 100, 220),
        "white": (240, 240, 245), "pink": (240, 110, 170)}
SHIRT = {"red": (220, 50, 50), "blue": (40, 130, 240), "green": (50, 170, 90),
         "yellow": (255, 214, 10), "purple": (140, 70, 200), "orange": (250, 130, 30),
         "white": (250, 250, 250), "black": (50, 50, 60), "pink": (240, 110, 170)}
STYLES = ["spiky", "cap", "long", "bun", "bald", "curly"]
ACCESSORIES = ["none", "glasses", "beard", "hat"]
INK = (20, 20, 30)
K = 2  # supersampling


def normalize(look, index=0):
    """Fill gaps / unknown values so any LLM output draws safely."""
    look = dict(look or {})
    skins, hairs, shirts = list(SKIN), list(HAIR), list(SHIRT)
    look["skin"] = look.get("skin") if look.get("skin") in SKIN else skins[index % 4]
    look["hair"] = look.get("hair") if look.get("hair") in HAIR else hairs[(index * 3) % len(hairs)]
    look["shirt"] = look.get("shirt") if look.get("shirt") in SHIRT else shirts[(index * 2 + 1) % len(shirts)]
    look["hair_style"] = look.get("hair_style") if look.get("hair_style") in STYLES else STYLES[index % len(STYLES)]
    look["accessory"] = look.get("accessory") if look.get("accessory") in ACCESSORIES else "none"
    return look


def _sprite(look, name, mouth_open):
    S = 800 * K
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    skin, hair, shirt = SKIN[look["skin"]], HAIR[look["hair"]], SHIRT[look["shirt"]]
    style, acc = look["hair_style"], look["accessory"]

    def R(x0, y0, x1, y1):
        return (x0 * K, y0 * K, x1 * K, y1 * K)

    if style == "long":      # hair behind head and shoulders
        d.rounded_rectangle(R(170, 150, 630, 640), radius=170 * K, fill=hair, outline=INK, width=10 * K)
    if style == "bun":
        d.ellipse(R(340, 20, 460, 140), fill=hair, outline=INK, width=10 * K)
    # shoulders / shirt
    d.rounded_rectangle(R(200, 560, 600, 830), radius=100 * K, fill=shirt, outline=INK, width=10 * K)
    d.rectangle(R(350, 500, 450, 580), fill=skin, outline=INK, width=8 * K)   # neck
    for x in (165, 570):                                                       # ears
        d.ellipse(R(x, 310, x + 65, 410), fill=skin, outline=INK, width=8 * K)
    d.ellipse(R(190, 150, 610, 550), fill=skin, outline=INK, width=12 * K)     # head

    # hair on top
    if style == "spiky":
        d.pieslice(R(190, 120, 610, 410), 180, 360, fill=hair, outline=INK, width=12 * K)
        d.polygon([(400 * K, 40 * K), (345 * K, 155 * K), (455 * K, 155 * K)], fill=hair, outline=INK)
    elif style == "cap":
        d.pieslice(R(190, 110, 610, 410), 180, 360, fill=shirt, outline=INK, width=12 * K)
        d.rounded_rectangle(R(380, 235, 680, 275), radius=20 * K, fill=shirt, outline=INK, width=8 * K)
    elif style in ("long", "bun"):
        d.pieslice(R(190, 120, 610, 400), 180, 360, fill=hair, outline=INK, width=12 * K)
    elif style == "curly":
        for cx in (230, 310, 400, 490, 570):
            d.ellipse(R(cx - 55, 100, cx + 55, 210), fill=hair, outline=INK, width=8 * K)
        d.pieslice(R(195, 140, 605, 380), 180, 360, fill=hair)
    # bald: nothing

    # eyes + brows
    d.ellipse(R(270, 320, 370, 440), fill="white", outline=INK, width=8 * K)
    d.ellipse(R(430, 320, 530, 440), fill="white", outline=INK, width=8 * K)
    d.ellipse(R(310, 360, 355, 415), fill=INK)
    d.ellipse(R(450, 360, 495, 415), fill=INK)
    d.line((255 * K, 290 * K, 370 * K, 275 * K), fill=INK, width=15 * K)
    d.line((430 * K, 275 * K, 545 * K, 290 * K), fill=INK, width=15 * K)
    if acc == "beard":
        d.pieslice(R(215, 330, 585, 640), 10, 170, fill=HAIR["brown"] if look["hair"] != "brown" else (40, 25, 15),
                   outline=INK, width=8 * K)
        d.ellipse(R(320, 470, 480, 510), fill=skin)
    # mouth
    if mouth_open:
        d.ellipse(R(325, 450, 475, 535), fill=(70, 20, 30), outline=INK, width=9 * K)
        d.ellipse(R(350, 500, 450, 535), fill=(235, 100, 110))
    else:
        d.arc(R(325, 420, 475, 520), 15, 165, fill=INK, width=11 * K)
    if acc == "glasses":
        d.ellipse(R(255, 305, 385, 455), outline=INK, width=9 * K)
        d.ellipse(R(415, 305, 545, 455), outline=INK, width=9 * K)
        d.line((385 * K, 370 * K, 415 * K, 370 * K), fill=INK, width=9 * K)
    if acc == "hat":
        d.rectangle(R(240, 70, 560, 170), fill=INK)
        d.rounded_rectangle(R(190, 150, 610, 190), radius=18 * K, fill=INK)
    # name tag
    try:
        font = ImageFont.truetype(FONT, 52 * K)
    except OSError:
        font = ImageFont.truetype(FONT_FALLBACK, 52 * K)
    label = name.upper()[:12]
    w = d.textlength(label, font=font)
    d.rounded_rectangle(((S - w) / 2 - 26 * K, 700 * K, (S + w) / 2 + 26 * K, 785 * K),
                        radius=26 * K, fill=INK)
    d.text(((S - w) / 2, 705 * K), label, font=font, fill=(255, 214, 10))
    return im.resize((800, 800), Image.LANCZOS)


def _shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def _block(d, box, color, r=0, bevel=True):
    """A chunky toy-brick style block with a lit top/left edge and a darker outline."""
    x0, y0, x1, y1 = [v * K for v in box]
    d.rounded_rectangle((x0, y0, x1, y1), radius=r * K, fill=color, outline=INK, width=8 * K)
    if bevel:
        t = 14 * K
        d.rounded_rectangle((x0 + 8 * K, y0 + 8 * K, x1 - 8 * K, y0 + 8 * K + t), radius=r * K // 2,
                            fill=_shade(color, 1.25))
        d.rounded_rectangle((x1 - 8 * K - t, y0 + 8 * K + t, x1 - 8 * K, y1 - 8 * K), radius=r * K // 2,
                            fill=_shade(color, 0.82))


def _sprite_blocky(look, name, mouth_open, arms=True):
    S = 800 * K
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    skin, hair, shirt = SKIN[look["skin"]], HAIR[look["hair"]], SHIRT[look["shirt"]]
    style, acc = look["hair_style"], look["accessory"]
    # arms + torso (arms are separate animated layers when arms=False)
    if arms:
        _block(d, (90, 480, 215, 800), skin, 22)
        _block(d, (585, 480, 710, 800), skin, 22)
    _block(d, (190, 450, 610, 800), shirt, 24)
    _block(d, (350, 450, 450, 520), _shade(skin, 0.92), 10, bevel=False)   # neck
    # back hair for long style
    if style == "long":
        _block(d, (205, 90, 595, 520), hair, 40)
    # head
    _block(d, (230, 90, 570, 470), skin, 56)
    # hair
    if style in ("spiky", "curly"):
        for i, x in enumerate(range(240, 540, 75)):
            _block(d, (x, 40 if i % 2 else 55, x + 70, 150), hair, 12)
    elif style in ("cap", "long", "bun"):
        _block(d, (222, 70, 578, 185), shirt if style == "cap" else hair, 36)
        if style == "cap":
            _block(d, (380, 150, 640, 190), shirt, 14)
        if style == "bun":
            _block(d, (350, 10, 450, 85), hair, 24)
    # face
    _block(d, (300, 250, 360, 330), INK, 14, bevel=False)
    _block(d, (440, 250, 500, 330), INK, 14, bevel=False)
    d.rounded_rectangle((322 * K, 262 * K, 342 * K, 282 * K), radius=6 * K, fill="white")
    d.rounded_rectangle((462 * K, 262 * K, 482 * K, 282 * K), radius=6 * K, fill="white")
    d.line((285 * K, 230 * K, 365 * K, 222 * K), fill=INK, width=12 * K)
    d.line((435 * K, 222 * K, 515 * K, 230 * K), fill=INK, width=12 * K)
    if acc == "beard":
        _block(d, (245, 345, 555, 460), (50, 32, 22), 34)
        _block(d, (340, 375, 460, 425), (50, 32, 22), 10, bevel=False)
    if mouth_open:
        d.rounded_rectangle((345 * K, 365 * K, 455 * K, 430 * K), radius=24 * K, fill=(70, 20, 30), outline=INK, width=8 * K)
        d.rounded_rectangle((365 * K, 400 * K, 435 * K, 424 * K), radius=10 * K, fill=(235, 100, 110))
    else:
        d.arc((330 * K, 330 * K, 470 * K, 420 * K), 15, 165, fill=INK, width=11 * K)
    if acc == "glasses":
        for x in (280, 420):
            d.rounded_rectangle((x * K, 235 * K, (x + 100) * K, 345 * K), radius=14 * K, outline=INK, width=9 * K)
        d.line((380 * K, 285 * K, 420 * K, 285 * K), fill=INK, width=9 * K)
    if acc == "hat":
        _block(d, (270, -10, 530, 100), INK, 14, bevel=False)
        _block(d, (215, 80, 585, 120), INK, 14, bevel=False)
    try:
        font = ImageFont.truetype(FONT, 52 * K)
    except OSError:
        font = ImageFont.truetype(FONT_FALLBACK, 52 * K)
    label = name.upper()[:12]
    w = d.textlength(label, font=font)
    d.rounded_rectangle(((S - w) / 2 - 26 * K, 690 * K, (S + w) / 2 + 26 * K, 775 * K), radius=14 * K, fill=INK)
    d.text(((S - w) / 2, 695 * K), label, font=font, fill=(255, 214, 10))
    return im.resize((800, 800), Image.LANCZOS)


def _arm_sprite(look):
    """One arm, drawn so the shoulder joint sits at the canvas centre (for rotating)."""
    S = 800 * K
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    _block(ImageDraw.Draw(im), (338, 390, 463, 710), SKIN[look["skin"]], 22)
    return im.resize((800, 800), Image.LANCZOS)


def make_sprites(name, look, outdir, style="blocky"):
    """Returns (closed_png, open_png) paths."""
    """Returns dict of PNG paths: closed/open (body only), full (with arms, idle), arm (or None)."""
    outdir = Path(outdir)
    safe = "".join(c for c in name if c.isalnum()) or "char"
    paths = {k: outdir / f"{safe}_{k}.png" for k in ("closed", "open", "full", "arm")}
    if style == "blocky":
        _sprite_blocky(look, name, False, arms=False).save(paths["closed"])
        _sprite_blocky(look, name, True, arms=False).save(paths["open"])
        _sprite_blocky(look, name, False, arms=True).save(paths["full"])
        _arm_sprite(look).save(paths["arm"])
    else:
        _sprite(look, name, False).save(paths["closed"])
        _sprite(look, name, True).save(paths["open"])
        _sprite(look, name, False).save(paths["full"])
        paths["arm"] = None
    return paths
