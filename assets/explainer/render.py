#!/usr/bin/env python3
"""Madrush brand explainer — flat motion-graphics loop. Renders PNG frames.
Ink field, stretched Archivo wordmark, one Rush-yellow block per surface,
JetBrains Mono labels, the five lights, a verdict card with Approve. ~9.4s loop.
"""
import os, math
from PIL import Image, ImageDraw, ImageFont

WD   = os.path.dirname(os.path.abspath(__file__))
ARCH = os.path.join(WD, "fonts", "Archivo.ttf")
JB   = os.path.join(WD, "fonts", "JetBrainsMono.ttf")
OUT  = os.path.join(WD, "frames")
os.makedirs(OUT, exist_ok=True)

W, H, FPS = 1280, 720, 30
T = 9.40
N = round(T * FPS)

# ---- brand tokens
INK   = (11, 11, 12)
RUSH  = (255, 230, 0)
PAPER = (246, 246, 244)
CONCR = (223, 225, 227)
SLATE = (85, 88, 92)
FRAME = (38, 40, 42)
META  = (133, 136, 140)
GO    = (16, 150, 80)      # readable on ink, brand Go family
STOP  = (201, 52, 44)      # readable on ink, brand Stop family
CARD  = (18, 18, 20)

# ---- font cache (variable fonts)
_fc = {}
def _font(path, size, axes):
    key = (path, size, tuple(axes))
    f = _fc.get(key)
    if f is None:
        f = ImageFont.truetype(path, size)
        try: f.set_variation_by_axes(list(axes))
        except Exception: pass
        _fc[key] = f
    return f
def arch(size, wght=900, wdth=125): return _font(ARCH, size, [wght, wdth])
def mono(size, wght=500):           return _font(JB, size, [wght])

# ---- easing / helpers
def clamp(x, a=0.0, b=1.0): return a if x < a else b if x > b else x
def seg(t, a, b): return clamp((t - a) / (b - a)) if b > a else (1.0 if t >= b else 0.0)
def ease(x):  x = clamp(x); return x * x * (3 - 2 * x)           # smoothstep
def easeo(x): x = clamp(x); return 1 - (1 - x) ** 3              # ease-out cubic
def lerp(a, b, t): return a + (b - a) * t
def lerpc(c1, c2, t): return tuple(int(round(lerp(c1[i], c2[i], t))) for i in range(3))
def A(rgb, a): return (rgb[0], rgb[1], rgb[2], int(round(255 * clamp(a))))

def text_w(font, s, track=0.0):
    return sum(font.getlength(ch) for ch in s) + track * max(0, len(s) - 1)

def tracked(d, xy, s, font, fill, track=0.0):
    x, y = xy
    for ch in s:
        d.text((x, y), ch, font=font, fill=fill)
        x += font.getlength(ch) + track
    return x

def layer():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)

def over(base, lyr): return Image.alpha_composite(base, lyr)

# ---- prebuild the wordmark as a tight RGBA layer (scaled per frame)
def build_wordmark():
    f = arch(240, 900, 125)
    s = "MADRUSH"
    tmp = Image.new("RGBA", (10, 10))
    bb = ImageDraw.Draw(tmp).textbbox((0, 0), s, font=f)
    w, h = bb[2] - bb[0], bb[3] - bb[1]
    im = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((-bb[0] + 4, -bb[1] + 4), s, font=f, fill=A(PAPER, 1))
    return im.crop(im.getbbox())
WORD = build_wordmark()
WAR  = WORD.width / WORD.height

# hero vs compact target geometry for the wordmark
HERO_W, HERO_X, HERO_Y = 912, 64, 196      # top-left of wordmark box
COMP_W, COMP_X, COMP_Y = 150, 64, 56

def draw_wordmark(base, p):
    # p: 0 hero .. 1 compact
    w = lerp(HERO_W, COMP_W, p)
    x = lerp(HERO_X, COMP_X, p)
    y = lerp(HERO_Y, COMP_Y, p)
    h = w / WAR
    scaled = WORD.resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
    base.alpha_composite(scaled, (int(x), int(y)))

def draw_frame_rect(base):
    _, d = None, ImageDraw.Draw(base)
    d.rectangle([28, 28, W - 29, H - 29], outline=A(FRAME, 1), width=2)

# ---- hero extras (eyebrow, meta, yellow tagline block, footer rail)
def draw_hero(base, a):
    if a <= 0: return
    lyr, d = layer()
    tracked(d, (64, 92), "PERFORMANCE MARKETING OS", mono(19, 500), A(PAPER, 0.82 * a), 5.5)
    s = "LOCAL MCP \u00b7 SKILL"; fm = mono(15, 500)
    tracked(d, (W - 64 - text_w(fm, s, 3), 95), s, fm, A(META, a), 3)
    # the one yellow block: tagline in ink on rush
    bx, by, bw, bh = 64, 404, 792, 76
    d.rectangle([bx, by, bx + bw, by + bh], fill=A(RUSH, a))
    tf = arch(30, 650, 100)
    d.text((bx + 28, by + (bh - 40) / 2 + 2), "Give it a brand. It runs the marketing.",
           font=tf, fill=A(INK, a))
    # footer rail (grey, thematic)
    d.line([64, 636, W - 64, 636], fill=A(FRAME, a), width=1)
    tracked(d, (64, 652), "BRAND.YAML  \u2192  ECON  \u2192  LIGHTS  \u2192  APPROVE  \u2192  LOG",
            mono(15, 500), A(SLATE, a), 2.5)
    base = base  # composite
    return over(base, lyr)

# ---- story: pipeline line
def draw_pipeline(base, t):
    a = seg(t, 2.20, 2.55) * (1 - seg(t, 7.10, 7.50))
    if a <= 0: return base
    lyr, d = layer()
    x, y = 72, 196
    f = mono(26, 600); fa = mono(26, 500)
    toks = [("brand.yaml", PAPER, 2.20), ("econ", PAPER, 2.70), ("lights", PAPER, 3.10)]
    arrow_after = {0: 2.55, 1: 3.00}
    for i, (tok, col, ti) in enumerate(toks):
        ta = easeo(seg(t, ti, ti + 0.30)) * a
        if ta > 0:
            tracked(d, (x, y), tok, f, A(col, ta), 1)
        x += text_w(f, tok, 1) + 18
        if i in arrow_after:
            aa = easeo(seg(t, arrow_after[i], arrow_after[i] + 0.25)) * a
            d.text((x, y), "\u2192", font=fa, fill=A(SLATE, aa))
            x += fa.getlength("\u2192") + 18
    return over(base, lyr)

LIGHTS = [
    ("SCALE", GO,    "under break-even"),
    ("KEEP",  GO,    "holding target"),
    ("HOLD",  SLATE, "watch, no move"),
    ("PAUSE", STOP,  "over 2\u00d7 target CPA"),
    ("WAIT",  SLATE, "not enough data yet"),
]
ROW_Y0, ROW_DY = 272, 68

def draw_lights(base, t):
    a_out = 1 - seg(t, 7.10, 7.50)
    if a_out <= 0: return base
    lyr, d = layer()
    lf = arch(38, 900, 100); nf = mono(18, 500)
    # left index bar (the one yellow block for this scene -> turns slate when card lands)
    appeared = sum(1 for i in range(len(LIGHTS)) if t >= 3.40 + i * 0.26)
    if appeared:
        barh = (ROW_Y0 - 14) + 0  # placeholder
    bar_top = ROW_Y0 - 6
    grow = easeo(seg(t, 3.40, 3.40 + (len(LIGHTS) - 1) * 0.26 + 0.3))
    bar_bot = bar_top + grow * (ROW_DY * (len(LIGHTS) - 1) + 44)
    bar_col = lerpc(RUSH, SLATE, ease(seg(t, 5.20, 5.70)))
    if bar_bot > bar_top:
        d.rectangle([56, bar_top, 62, bar_bot], fill=A(bar_col, a_out))
    for i, (name, dot, note) in enumerate(LIGHTS):
        ti = 3.40 + i * 0.26
        ra = easeo(seg(t, ti, ti + 0.34)) * a_out
        if ra <= 0: continue
        dx = (1 - easeo(seg(t, ti, ti + 0.34))) * 26
        y = ROW_Y0 + i * ROW_DY
        d.ellipse([80 - dx, y + 10, 80 - dx + 15, y + 25], fill=A(dot, ra))
        tracked(d, (112 - dx, y), name, lf, A(PAPER, ra), 1)
        d.text((300 - dx, y + 9), note, font=nf, fill=A(SLATE, ra * 0.95))
    return over(base, lyr)

# ---- story: verdict card with Approve chip (one yellow block for this scene)
def draw_card(base, t):
    a = ease(seg(t, 5.20, 5.60)) * (1 - seg(t, 7.10, 7.60))
    if a <= 0: return base
    lyr, d = layer()
    rise = (1 - ease(seg(t, 5.20, 5.60))) * 22
    x0, y0, x1, y1 = 724, int(262 + rise), 1192, int(486 + rise)
    d.rectangle([x0, y0, x1, y1], fill=A(CARD, a), outline=A(FRAME, a), width=2)
    d.rectangle([x0, y0, x1, y0 + 4], fill=A(SLATE, a * 0.6))
    tracked(d, (x0 + 30, y0 + 28), "VERDICT", mono(16, 600), A(SLATE, a), 4)
    d.ellipse([x0 + 30, y0 + 66, x0 + 52, y0 + 88], fill=A(GO, a))
    d.text((x0 + 66, y0 + 54), "SCALE", font=arch(58, 900, 100), fill=A(PAPER, a))
    d.text((x0 + 30, y0 + 120), "within break-even \u00b7 needs approval",
           font=mono(17, 500), fill=A(CONCR, a * 0.9))
    # Approve chip = the single yellow block
    cx0, cy0 = x0 + 30, y1 - 58
    cf = arch(22, 800, 100)
    cw = text_w(cf, "APPROVE", 2) + 48
    d.rectangle([cx0, cy0, cx0 + cw, cy0 + 40], fill=A(RUSH, a))
    tracked(d, (cx0 + 24, cy0 + 8), "APPROVE", cf, A(INK, a), 2)
    rf = mono(16, 500)
    d.text((cx0 + cw + 22, cy0 + 12), "edit \u00b7 reject", font=rf, fill=A(SLATE, a))
    return over(base, lyr)

# ---- timeline params
def compact_p(t):
    if t <= 1.40: return 0.0
    if t < 2.20:  return ease(seg(t, 1.40, 2.20))
    if t < 7.10:  return 1.0
    if t < 8.10:  return 1 - ease(seg(t, 7.10, 8.10))
    return 0.0

def hero_a(t):
    if t <= 1.40: return 1.0
    if t < 1.90:  return 1 - ease(seg(t, 1.40, 1.90))
    if t < 7.70:  return 0.0
    if t < 8.10:  return ease(seg(t, 7.70, 8.10))
    return 1.0

def render_frame(i):
    t = i / FPS
    base = Image.new("RGBA", (W, H), INK + (255,))
    draw_frame_rect(base)
    base = draw_pipeline(base, t)
    base = draw_lights(base, t)
    base = draw_card(base, t)
    draw_wordmark(base, compact_p(t))       # wordmark rides above story on return/leave
    hb = draw_hero(base, hero_a(t))
    if hb is not None: base = hb
    return base.convert("RGB")

if __name__ == "__main__":
    for i in range(N):
        render_frame(i).save(os.path.join(OUT, f"{i:04d}.png"))
    print(f"rendered {N} frames @ {FPS}fps  ({T}s)  {W}x{H}")
