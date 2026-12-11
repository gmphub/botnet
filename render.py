#!/usr/bin/env python3
"""Renders every post of content/calendar.json into out/<id>/ (JPEG slides, or an animated reel.mp4 via ffmpeg).
Usage: python render.py [--force]   Fonts: set FONT_BOLD / FONT_REG to a .ttf if the defaults are missing.
Carousels use the static mascot named in post["mascot"] ("character/activity", see assets/mascots); the last slide shows the trio.
Reels use the animated mascot (assets/mascot-animated.webp)."""

import json, math, os, shutil, subprocess, sys
from multiprocessing import Pool
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageSequence

NAVY0, NAVY1, CARD, CORAL, LIME = (
    (8, 26, 52),
    (37, 57, 108),
    (6, 20, 44),
    (255, 115, 88),
    (217, 242, 107),
)
WHITE, MUTED, LINE = (255, 255, 255), (166, 188, 222), (96, 126, 176)
BOLD = [
    os.environ.get("FONT_BOLD", ""),
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
REG = [
    os.environ.get("FONT_REG", ""),
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
SIZES = {"carousel": (1080, 1350), "reel": (1080, 1920)}
UI = {
    "pt": {
        "chip": "PARA INICIANTES",
        "top": "INGLÊS",
        "cta": "LINK NA BIO",
        "line": "Inglês para Iniciantes",
        "url": "fluencia.it",
    },
    "it": {
        "chip": "PER PRINCIPIANTI",
        "top": "INGLESE",
        "cta": "LINK IN BIO",
        "line": "Inglese per principianti",
        "url": "fluencia.it/it/",
    },
}
TRIO = [
    "dunkey/celebrating-with-trophy",
    "dunka/teaching-at-chalkboard",
    "dunkid/studying-at-desk",
]
_bg = {}


def font(paths, size):
    for p in paths:
        if p and os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def wrap(d, text, f, width):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for w in para.split():
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= width:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def spaced(d, xy, text, f, fill, sp):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill)
        x += d.textlength(ch, font=f) + sp
    return x


def spaced_w(d, text, f, sp):
    return sum(d.textlength(c, font=f) + sp for c in text) - sp


def dashed_rrect(d, box, r, color, dash=16, gap=12, w=3):
    x0, y0, x1, y1 = box

    def hl(y, a, b):
        x = a
        while x < b:
            d.line([(x, y), (min(x + dash, b), y)], fill=color, width=w)
            x += dash + gap

    def vl(x, a, b):
        y = a
        while y < b:
            d.line([(x, y), (x, min(y + dash, b))], fill=color, width=w)
            y += dash + gap

    hl(y0, x0 + r, x1 - r)
    hl(y1, x0 + r, x1 - r)
    vl(x0, y0 + r, y1 - r)
    vl(x1, y0 + r, y1 - r)
    for bx, by, s in (
        (x0, y0, 180),
        (x1 - 2 * r, y0, 270),
        (x0, y1 - 2 * r, 90),
        (x1 - 2 * r, y1 - 2 * r, 0),
    ):
        d.arc([bx, by, bx + 2 * r, by + 2 * r], s, s + 90, fill=color, width=w)


def background(size):
    if size in _bg:
        return _bg[size]
    W, H = size
    im = Image.new("RGBA", size)
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        d.line(
            [(0, y), (W, y)],
            fill=tuple(int(NAVY0[k] + (NAVY1[k] - NAVY0[k]) * t) for k in range(3))
            + (255,),
        )
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([W * 0.45, -H * 0.12, W * 1.25, H * 0.2], fill=(40, 90, 170, 90))
    g.ellipse([-W * 0.4, H * 0.62, W * 0.55, H * 1.02], fill=(120, 150, 210, 60))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(70)))
    grid = Image.new("RGBA", size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, W, 54):
        gd.line([(x, 0), (x, H)], fill=(110, 160, 255, 14), width=1)
    for y in range(0, H, 54):
        gd.line([(0, y), (W, y)], fill=(110, 160, 255, 14), width=1)
    im.alpha_composite(grid)
    dashed_rrect(ImageDraw.Draw(im), (30, 30, W - 30, H - 30), 40, (130, 160, 210, 120))
    _bg[size] = im
    return im


def pill(d, x1, y, text, f, fill=None, outline=None, tcolor=WHITE, pad=24, h=56):
    w = int(d.textlength(text, font=f)) + 2 * pad
    d.rounded_rectangle(
        [x1 - w, y, x1, y + h], radius=h // 2, fill=fill, outline=outline, width=2
    )
    d.text((x1 - w + pad, y + (h - f.size) // 2 - 2), text, font=f, fill=tcolor)
    return x1 - w - 14


_reel_bg = {}
_reel_layouts = {}


def reel_background(size):
    if size not in _reel_bg:
        _reel_bg[size] = background(size)
    return _reel_bg[size]


def get_reel_layout(post, size):
    """One panel and one type scale per reel, measured from its heaviest slide."""
    if post["id"] in _reel_layouts:
        return _reel_layouts[post["id"]]
    inner = 838
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    steps = [
        {
            "title": 104,
            "title_lh": 109.2,
            "sub": 44,
            "sub_lh": 57.2,
            "item": 40,
            "item_lh": 52.0,
            "mascot": 300,
        },
        {
            "title": 88,
            "title_lh": 92.4,
            "sub": 40,
            "sub_lh": 52.0,
            "item": 36,
            "item_lh": 46.8,
            "mascot": 240,
        },
    ]
    measured = []
    for step in steps:
        slides, heights = [], []
        for slide in post["slides"]:
            title = wrap(probe, slide["title"], font(BOLD, step["title"]), inner)
            sub = (
                wrap(probe, slide.get("body", ""), font(REG, step["sub"]), inner)
                if slide.get("body")
                else []
            )
            raw_items = slide.get("items", [])
            items = [
                wrap(
                    probe,
                    item if isinstance(item, str) else item.get("text", ""),
                    font(REG, step["item"]),
                    inner,
                )
                for item in raw_items
            ]
            content_h = (
                56 + 28 + len(title) * step["title_lh"] + 32 + len(sub) * step["sub_lh"]
            )
            if items:
                content_h += (
                    28
                    + sum(len(lines) * step["item_lh"] for lines in items)
                    + 16 * (len(items) - 1)
                )
            heights.append(394 + step["mascot"] + content_h)
            slides.append({"title": title, "sub": sub, "items": items})
        measured.append((step, slides, max(heights)))
    step, slides, needed = measured[0]
    if needed <= 1130:
        panel_h = int(math.ceil(needed / 10.0) * 10)
    else:
        step, slides, needed = measured[1]
        if needed > 1130:
            raise ValueError(
                f"{post['id']}: content needs {needed:.0f}px; split the reel or trim the copy (limit 1130px)"
            )
        panel_h = 1130
    layout = {
        "step": step,
        "slides": slides,
        "h": panel_h,
        "top": round(855 - panel_h / 2),
        "mascot": step["mascot"],
    }
    _reel_layouts[post["id"]] = layout
    return layout


def draw_reel(post, i, n, slide, size):
    W, H = size
    ui = UI[post["lang"]]
    layout = get_reel_layout(post, size)
    step = layout["step"]
    im = reel_background(size).copy()
    d = ImageDraw.Draw(im)
    px0, px1, py0, panel_h = 65, W - 65, layout["top"], layout["h"]
    panel_bottom = py0 + panel_h
    d.rounded_rectangle(
        [px0, py0, px1, panel_bottom],
        radius=48,
        fill=(107, 173, 248, 255),
        outline=(255, 255, 255, 60),
        width=2,
    )
    left, right = px0 + 56, px1 - 56
    # Brand row
    brand_y = py0 + 56
    spaced(d, (left, brand_y + 10), "FLUENCIA", font(BOLD, 38), WHITE, 8)
    # Language pill removed per request (was "Dunkey Family" area)
    # Label row, then top-anchored content
    content_y = brand_y + 64 + 56
    spaced(d, (left, content_y + 8), post.get("tag", ""), font(BOLD, 36), CORAL, 3)
    pill(
        d,
        right,
        content_y,
        ui["chip"],
        font(BOLD, 36),
        fill=LIME,
        tcolor=CARD,
        h=56,
        pad=18,
    )
    data = layout["slides"][i]
    y = content_y + 56 + 28
    tf = font(BOLD, step["title"])
    for line in data["title"]:
        d.text((left, round(y)), line, font=tf, fill=WHITE)
        y += step["title_lh"]
    y += 32
    sf = font(REG, step["sub"])
    for line in data["sub"]:
        d.text((left, round(y)), line, font=sf, fill=(157, 180, 224))
        y += step["sub_lh"]
    if data["items"]:
        y += 28
        item_font = font(REG, step["item"])
        for item_index, lines in enumerate(data["items"]):
            for line in lines:
                d.text((left, round(y)), line, font=item_font, fill=(157, 180, 224))
                y += step["item_lh"]
            if item_index < len(data["items"]) - 1:
                y += 16
    # Bottom-anchored dots, mascot and footer. The flexible spacer is above the dots.
    footer_y = panel_bottom - 56 - 48
    mascot_top = footer_y - 24 - layout["mascot"]
    dots_y = mascot_top - 32 - 18
    for k in range(n):
        cx = W // 2 + int((k - (n - 1) / 2) * 36)
        d.ellipse(
            [cx - 8, dots_y + 1, cx + 8, dots_y + 17],
            fill=CORAL if k == i else None,
            outline=CORAL if k == i else LINE,
            width=2,
        )
    # Footer: left-aligned fluencia.it + Inglês para Iniciantes + LINK NA BIO
    footer_left = left
    parts = [
        (ui["url"], font(BOLD, 36), WHITE),
        (" • ", font(REG, 36), MUTED),
        (ui["line"], font(REG, 36), MUTED),
        (" • ", font(REG, 36), MUTED),
        (ui["cta"], font(BOLD, 36), CORAL),
    ]
    fx = footer_left
    for part_index, (text, f, color) in enumerate(parts):
        d.text((round(fx), footer_y + 4), text, font=f, fill=color)
        fx += d.textlength(text, font=f)
    return im, mascot_top, layout["mascot"]


def base(post, i, n, slide, size):
    W, H = size
    ui = UI[post["lang"]]
    if H > 1500:
        return draw_reel(post, i, n, slide, size)
    im = background(size).copy()
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(
        [80, 70, W - 80, 150],
        radius=26,
        fill=CARD + (255,),
        outline=(40, 66, 106),
        width=2,
    )
    spaced(d, (112, 92), "FLUENCIA", font(BOLD, 38), WHITE, 8)
    # Language pill removed per request (was "Dunkey Family" area)
    # cf = font(BOLD, 24)
    # pill(d, W - 100, 82, ui["top"], cf, fill=CORAL, tcolor=CARD, h=56)
    # Carousel (original layout)
    x0, x1, y0 = 80, W - 80, 200
    inner = x1 - x0 - 90
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    size_t, max_lines = (84 if i == 0 else 76), 4
    while True:
        tf = font(BOLD, size_t)
        lines = wrap(probe, slide["title"], tf, inner)
        if len(lines) <= max_lines or size_t <= 52:
            break
        size_t -= 6
    sf = font(REG, 46)
    sub = wrap(probe, slide.get("body", ""), sf, inner) if slide.get("body") else []
    top_h = 48 + 56 + 28
    ch = (
        top_h
        + int(len(lines) * size_t * 1.15)
        + (30 + len(sub) * 62 if sub else 0)
        + 110
    )
    ch = max(ch, 440)
    d.rounded_rectangle(
        [x0, y0, x1, y0 + ch],
        radius=38,
        fill=CARD + (255,),
        outline=(46, 74, 118),
        width=2,
    )
    y = y0 + 48
    spaced(d, (x0 + 45, y + 12), post.get("tag", ""), font(BOLD, 28), CORAL, 4)
    chip = Image.new("RGBA", (520, 80), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chip)
    chf = font(BOLD, 24)
    cw = int(spaced_w(cd, ui["chip"], chf, 1)) + 40
    cd.rounded_rectangle([6, 8, 6 + cw, 60], radius=12, fill=LIME)
    spaced(cd, (26, 21), ui["chip"], chf, CARD, 1)
    im.alpha_composite(
        chip.rotate(2, resample=Image.BICUBIC, center=(6, 60)),
        (x1 - 45 - cw - 6, int(y) - 6),
    )
    y += 56 + 28
    for line in lines:
        d.text((x0 + 45, y), line, font=tf, fill=WHITE)
        y += int(size_t * 1.15)
    if sub:
        y += 30
        for line in sub:
            d.text((x0 + 45, y), line, font=sf, fill=MUTED)
            y += 62
    fy = H - 190
    dy = fy - 28
    for k in range(n):
        cx = W // 2 + int((k - (n - 1) / 2) * 30)
        d.ellipse(
            [cx - 8, dy - 8, cx + 8, dy + 8],
            fill=CORAL if k == i else None,
            outline=CORAL if k == i else LINE,
            width=2,
        )
    # Footer: left-aligned fluencia.it + Inglês para Iniciantes + LINK NA BIO
    fy = H - 190 + 34
    fx = x0 + 45
    parts = [
        (ui["url"], font(BOLD, 30), WHITE),
        (" • ", font(REG, 28), MUTED),
        (ui["line"], font(REG, 28), MUTED),
        (" • ", font(REG, 28), MUTED),
        (ui["cta"], font(BOLD, 30), CORAL),
    ]
    for part_index, (text, f, color) in enumerate(parts):
        d.text((fx, fy), text, font=f, fill=color)
        fx += d.textlength(text, font=f)
    # Underline CTA (last part's font)
    cta_font = parts[4][1]
    cta_w = d.textlength(ui["cta"], font=cta_font)
    d.line([(fx - cta_w, fy + 38), (fx, fy + 38)], fill=CORAL, width=4)
    return im, y0 + ch


def mascot(key):
    c, a = key.split("/")
    return Image.open(f"assets/mascots/{c}/{c}-{a}-halo.webp").convert("RGBA")


def fit(img, h):
    return img.resize((max(1, int(img.width * h / img.height)), h), Image.LANCZOS)


def add_mascots(im, keys, card_bottom, size):
    W, H = size
    bottom = H - 232
    mh = max(280, min(760 if H > 1500 else 620, bottom - (card_bottom - 90)))
    if len(keys) == 1:
        m = fit(mascot(keys[0]), mh)
        im.alpha_composite(m, ((W - m.width) // 2, bottom - mh))
    else:
        for k, key in enumerate(keys):
            hh = int(mh * (0.98 if k == 1 else 0.78))
            m = fit(mascot(key), hh)
            cx = int(W * (0.2, 0.5, 0.8)[k])
            im.alpha_composite(m, (cx - m.width // 2, bottom - hh))


def render_carousel(post, out):
    n = len(post["slides"])
    for i, s in enumerate(post["slides"]):
        im, cb = base(post, i, n, s, SIZES["carousel"])
        add_mascots(im, TRIO if i == n - 1 else [post["mascot"]], cb, SIZES["carousel"])
        im.convert("RGB").save(os.path.join(out, f"slide_{i + 1}.jpg"), quality=92)


def render_reel(post, out):
    size = SIZES["reel"]
    W, H = size
    fps = 24
    n = len(post["slides"])
    source = Image.open("assets/mascot-animated.webp")
    raw_frames = list(ImageSequence.Iterator(source))
    durations = [max(40, int(f.info.get("duration", 440))) for f in raw_frames]
    anim = [f.convert("RGBA") for f in raw_frames]
    # Play the complete mascot animation once per slide at its authored speed.
    # Text changes are hard cuts: no crossfade and no compressed half-second gesture.
    schedule, per = [], max(1, round(sum(durations) * fps / 1000))
    for t in range(per):
        elapsed_ms = t * 1000 / fps
        acc = 0
        frame_index = len(anim) - 1
        for j, duration in enumerate(durations):
            acc += duration
            if elapsed_ms < acc:
                frame_index = j
                break
        schedule.append(frame_index)
    ff = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "veryfast",
            os.path.join(out, "reel.mp4"),
        ],
        stdin=subprocess.PIPE,
    )
    for i, s in enumerate(post["slides"]):
        b, mascot_top, mascot_h = base(post, i, n, s, size)
        mfit = [fit(m, mascot_h) for m in anim]
        mx_base = (W - mfit[0].width) // 2
        for frame_index in schedule:
            fr = b.copy()
            fr.alpha_composite(mfit[frame_index], (mx_base, mascot_top))
            ff.stdin.write(fr.convert("RGB").tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError(f"ffmpeg failed for {post['id']}")


def render(args):
    post, force = args
    out = os.path.join("out", post["id"])
    final = os.path.join(out, "reel.mp4" if post["format"] == "reel" else "slide_1.jpg")
    if os.path.exists(final) and not force:
        return post["id"]
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    (render_reel if post["format"] == "reel" else render_carousel)(post, out)
    return post["id"]


if __name__ == "__main__":
    posts = json.load(open("content/calendar.json", encoding="utf-8"))["posts"]
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    if only:
        posts = [p for p in posts if p["id"] in only]
    with Pool(os.cpu_count()) as pool:
        for pid in pool.imap_unordered(
            render, [(p, "--force" in sys.argv) for p in posts]
        ):
            print("ok", pid, flush=True)
    print(f"rendered {len(posts)} posts into out/")
