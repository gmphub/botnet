#!/usr/bin/env python3
"""Renders every post of content/calendar.json into out/<id>/ (JPEG slides, or an animated reel.mp4 via ffmpeg).
Usage: python render.py [--force]   Fonts: set FONT_BOLD / FONT_REG to a .ttf if the defaults are missing.
Carousels use the static mascot named in post["mascot"] ("character/activity", see assets/mascots); the last slide shows the trio.
Reels use the animated mascot (assets/mascot-animated.webp)."""
import json, math, os, shutil, subprocess, sys
from multiprocessing import Pool
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageSequence

NAVY0, NAVY1, CARD, CORAL, LIME = (8, 26, 52), (37, 57, 108), (7, 26, 51), (255, 115, 88), (217, 242, 107)
WHITE, MUTED, LINE = (255, 255, 255), (166, 188, 222), (96, 126, 176)
BOLD = [os.environ.get("FONT_BOLD", ""), "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
REG = [os.environ.get("FONT_REG", ""), "/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
SIZES = {"carousel": (1080, 1350), "reel": (1080, 1920)}
UI = {"pt": {"chip": "PARA INICIANTES", "top": "INGLÊS", "cta": "Comece hoje", "line": "Inglês para Iniciantes", "url": "fluencia.it"},
      "it": {"chip": "PER PRINCIPIANTI", "top": "INGLESE", "cta": "Inizia oggi", "line": "Inglese per principianti", "url": "fluencia.it/it/"}}
TRIO = ["dunkey/celebrating-with-trophy", "dunka/teaching-at-chalkboard", "dunkid/studying-at-desk"]
_bg = {}

def font(paths, size):
    for p in paths:
        if p and os.path.exists(p): return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def wrap(d, text, f, width):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= width: cur = t
            else: lines.append(cur); cur = w
        lines.append(cur)
    return lines

def spaced(d, xy, text, f, fill, sp):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill); x += d.textlength(ch, font=f) + sp
    return x

def spaced_w(d, text, f, sp): return sum(d.textlength(c, font=f) + sp for c in text) - sp

def dashed_rrect(d, box, r, color, dash=16, gap=12, w=3):
    x0, y0, x1, y1 = box
    def hl(y, a, b):
        x = a
        while x < b: d.line([(x, y), (min(x + dash, b), y)], fill=color, width=w); x += dash + gap
    def vl(x, a, b):
        y = a
        while y < b: d.line([(x, y), (x, min(y + dash, b))], fill=color, width=w); y += dash + gap
    hl(y0, x0 + r, x1 - r); hl(y1, x0 + r, x1 - r); vl(x0, y0 + r, y1 - r); vl(x1, y0 + r, y1 - r)
    for bx, by, s in ((x0, y0, 180), (x1 - 2 * r, y0, 270), (x0, y1 - 2 * r, 90), (x1 - 2 * r, y1 - 2 * r, 0)):
        d.arc([bx, by, bx + 2 * r, by + 2 * r], s, s + 90, fill=color, width=w)

def background(size):
    if size in _bg: return _bg[size]
    W, H = size
    im = Image.new("RGBA", size); d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H; d.line([(0, y), (W, y)], fill=tuple(int(NAVY0[k] + (NAVY1[k] - NAVY0[k]) * t) for k in range(3)) + (255,))
    glow = Image.new("RGBA", size, (0, 0, 0, 0)); g = ImageDraw.Draw(glow)
    g.ellipse([W * 0.45, -H * 0.12, W * 1.25, H * 0.2], fill=(40, 90, 170, 90)); g.ellipse([-W * 0.4, H * 0.62, W * 0.55, H * 1.02], fill=(120, 150, 210, 60))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(70)))
    grid = Image.new("RGBA", size, (0, 0, 0, 0)); gd = ImageDraw.Draw(grid)
    for x in range(0, W, 54): gd.line([(x, 0), (x, H)], fill=(110, 160, 255, 14), width=1)
    for y in range(0, H, 54): gd.line([(0, y), (W, y)], fill=(110, 160, 255, 14), width=1)
    im.alpha_composite(grid)
    dashed_rrect(ImageDraw.Draw(im), (30, 30, W - 30, H - 30), 40, (130, 160, 210, 120))
    _bg[size] = im
    return im

def pill(d, x1, y, text, f, fill=None, outline=None, tcolor=WHITE, pad=24, h=56):
    w = int(d.textlength(text, font=f)) + 2 * pad
    d.rounded_rectangle([x1 - w, y, x1, y + h], radius=h // 2, fill=fill, outline=outline, width=2)
    d.text((x1 - w + pad, y + (h - f.size) // 2 - 2), text, font=f, fill=tcolor)
    return x1 - w - 14

def base(post, i, n, slide, size):
    W, H = size; ui = UI[post["lang"]]
    im = background(size).copy(); d = ImageDraw.Draw(im)
    d.rounded_rectangle([80, 70, W - 80, 150], radius=26, fill=CARD + (255,), outline=(40, 66, 106), width=2)
    spaced(d, (112, 92), "FLUENCIA", font(BOLD, 38), WHITE, 8)
    cf = font(BOLD, 24); x = W - 100
    x = pill(d, x, 82, ui["top"], cf, fill=CORAL, tcolor=CARD, h=56)
    pill(d, x, 82, "DUNKEY FAMILY", cf, outline=LINE)
    # main card: measure first
    x0, x1, y0 = 80, W - 80, 200; inner = x1 - x0 - 90; probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    size_t, max_lines = (84 if i == 0 else 76), (4 if H > 1500 else 3)
    while True:
        tf = font(BOLD, size_t); lines = wrap(probe, slide["title"], tf, inner)
        if len(lines) <= max_lines or size_t <= 52: break
        size_t -= 6
    sf = font(REG, 46); sub = wrap(probe, slide.get("body", ""), sf, inner) if slide.get("body") else []
    top_h = 48 + 56 + 28
    ch = top_h + int(len(lines) * size_t * 1.15) + (30 + len(sub) * 62 if sub else 0) + 110
    ch = max(ch, 440 if H < 1500 else 560)
    d.rounded_rectangle([x0, y0, x1, y0 + ch], radius=38, fill=CARD + (255,), outline=(46, 74, 118), width=2)
    y = y0 + 48
    spaced(d, (x0 + 45, y + 12), post.get("tag", ""), font(BOLD, 28), CORAL, 4)
    chip = Image.new("RGBA", (520, 80), (0, 0, 0, 0)); cd = ImageDraw.Draw(chip); chf = font(BOLD, 24)
    cw = int(spaced_w(cd, ui["chip"], chf, 1)) + 40
    cd.rounded_rectangle([6, 8, 6 + cw, 60], radius=12, fill=LIME); spaced(cd, (26, 21), ui["chip"], chf, CARD, 1)
    im.alpha_composite(chip.rotate(2, resample=Image.BICUBIC, center=(6, 60)), (x1 - 45 - cw - 6, int(y) - 6)); y += 56 + 28
    for line in lines: d.text((x0 + 45, y), line, font=tf, fill=WHITE); y += int(size_t * 1.15)
    if sub:
        y += 30
        for line in sub: d.text((x0 + 45, y), line, font=sf, fill=MUTED); y += 62
    # footer: dots, url, button
    fy = H - 190; dy = fy - 28
    for k in range(n):
        cx = W // 2 + int((k - (n - 1) / 2) * 30)
        d.ellipse([cx - 8, dy - 8, cx + 8, dy + 8], fill=CORAL if k == i else None, outline=CORAL if k == i else LINE, width=2)
    d.text((80, fy + 6), ui["url"], font=font(BOLD, 36), fill=WHITE); d.text((80, fy + 52), ui["line"], font=font(REG, 28), fill=MUTED)
    bf = font(BOLD, 34); bw = int(d.textlength(ui["cta"], font=bf)) + 70; bx = W - 80 - bw
    d.rounded_rectangle([bx, fy + 14, bx + bw, fy + 100], radius=26, fill=(196, 78, 58, 255))
    d.rounded_rectangle([bx, fy + 6, bx + bw, fy + 92], radius=26, fill=CORAL + (255,))
    d.text((bx + 35, fy + 28), ui["cta"], font=bf, fill=CARD)
    return im, y0 + ch

def mascot(key):
    c, a = key.split("/"); return Image.open(f"assets/mascots/{c}/{c}-{a}-halo.webp").convert("RGBA")

def fit(img, h): return img.resize((max(1, int(img.width * h / img.height)), h), Image.LANCZOS)

def add_mascots(im, keys, card_bottom, size):
    W, H = size; bottom = H - 232
    mh = max(280, min(760 if H > 1500 else 620, bottom - (card_bottom - 90)))
    if len(keys) == 1:
        m = fit(mascot(keys[0]), mh); im.alpha_composite(m, ((W - m.width) // 2, bottom - mh))
    else:
        for k, key in enumerate(keys):
            hh = int(mh * (0.98 if k == 1 else 0.78)); m = fit(mascot(key), hh)
            cx = int(W * (0.2, 0.5, 0.8)[k]); im.alpha_composite(m, (cx - m.width // 2, bottom - hh))

def render_carousel(post, out):
    n = len(post["slides"])
    for i, s in enumerate(post["slides"]):
        im, cb = base(post, i, n, s, SIZES["carousel"])
        add_mascots(im, TRIO if i == n - 1 else [post["mascot"]], cb, SIZES["carousel"])
        im.convert("RGB").save(os.path.join(out, f"slide_{i + 1}.jpg"), quality=92)

def render_reel(post, out):
    size = SIZES["reel"]; W, H = size; fps, per = 24, int(3.5 * 24); n = len(post["slides"])
    anim = [f.convert("RGBA") for f in ImageSequence.Iterator(Image.open("assets/mascot-animated.webp"))]
    anim = [fit(f, 580) for f in anim]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", os.path.join(out, "reel.mp4")], stdin=subprocess.PIPE)
    prev, g = None, 0
    for i, s in enumerate(post["slides"]):
        b, cb = base(post, i, n, s, size)
        for t in range(per):
            fr = b.copy(); m = anim[int(g * 1000 / fps // 440) % len(anim)]
            fr.alpha_composite(m, ((W - m.width) // 2, H - 232 - m.height + int(14 * math.sin(2 * math.pi * g / (fps * 2.2)))))
            fr = fr.convert("RGB")
            if prev is not None and t < 8: fr = Image.blend(prev, fr, (t + 1) / 8)
            ff.stdin.write(fr.tobytes()); g += 1
        prev = fr
    ff.stdin.close(); ff.wait()

def render(args):
    post, force = args
    out = os.path.join("out", post["id"])
    final = os.path.join(out, "reel.mp4" if post["format"] == "reel" else "slide_1.jpg")
    if os.path.exists(final) and not force: return post["id"]
    shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    (render_reel if post["format"] == "reel" else render_carousel)(post, out)
    return post["id"]

if __name__ == "__main__":
    posts = json.load(open("content/calendar.json", encoding="utf-8"))["posts"]
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    if only: posts = [p for p in posts if p["id"] in only]
    with Pool(os.cpu_count()) as pool:
        for pid in pool.imap_unordered(render, [(p, "--force" in sys.argv) for p in posts]): print("ok", pid, flush=True)
    print(f"rendered {len(posts)} posts into out/")
