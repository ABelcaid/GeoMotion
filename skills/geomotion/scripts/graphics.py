"""Screen typography, georeferenced callouts and animated traffic paths."""

from functools import lru_cache

import numpy as np
from camera import ramp
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

GOLD = (255, 207, 65)
WHITE = (252, 253, 255)
ICE = (111, 232, 255)


@lru_cache(None)
def font(s, w=800):
    f = ImageFont.truetype("assets/Inter.ttf", s)
    f.set_variation_by_axes([32, w])
    return f


def place(bg, fg, x, y, alpha=1):
    if alpha <= 0:
        return
    if alpha < 1:
        fg = fg.copy()
        fg.putalpha(fg.getchannel("A").point(lambda i: int(i * alpha)))
    bg.paste(fg, (round(x), round(y)), fg)


@lru_cache(None)
def glyph(word, s, w=810, color=WHITE, tracking=0):
    f = font(s, w)
    width = f.getlength(word) + tracking * (len(word) - 1)
    pic = Image.new("RGBA", (int(width + 64), s + 70))
    d = ImageDraw.Draw(pic)
    if not tracking:
        d.text((32, s + 24), word, font=f, fill=color, anchor="ls")
    else:
        for j, c in enumerate(word):
            d.text(
                (32 + f.getlength(word[:j]) + j * tracking, s + 24),
                c,
                font=f,
                fill=color,
                anchor="ls",
            )
    mask = pic.getchannel("A")
    bg = Image.new("RGBA", pic.size, (1, 8, 17, 0))
    shadow = ImageChops.add(
        mask.filter(ImageFilter.GaussianBlur(10)),
        mask.filter(ImageFilter.GaussianBlur(3)),
        scale=1.25,
    )
    bg.putalpha(ImageChops.offset(shadow, 0, 4))
    return Image.alpha_composite(bg, pic), width


def label(im, text, x, y, size, alpha, spacing=4, color=WHITE, w=725):
    g, width = glyph(text, size, w, color, spacing)
    place(im, g, x - width / 2 - 32, y - size * 0.63 - 24, alpha)


def caption(im, t, scene, end, last):
    start, s, lines = scene["at"], 81, scene["caption"]
    hot = [i for i, w in enumerate(" ".join(lines).split()) if w.startswith("*")]
    lines = [row.replace("*", "") for row in lines]
    delay = min(0.21, (end - start) * 0.58 / max(1, len(" ".join(lines).split()) - 1))
    while max(font(s, 810).getlength(line) for line in lines) > 849:
        s -= 1
    y = 1460 - (len(lines) - 1) * int(s * 1.04)
    fade = 1 - ramp(t, end - 0.29, end - 0.016) if not last else 1
    k = 0
    for line in lines:
        f = font(s, 810)
        x = 516 - f.getlength(line) / 2
        for word in line.split():
            u = ramp(t - start, 0.025 + k * delay, 0.262 + k * delay)
            tile, width = glyph(word, s, 810, GOLD if k in hot else WHITE)
            place(
                im, tile, x - 32, y - s - 24 + 19 * (1 - u) - 9 * (1 - fade), u * fade
            )
            x += width + f.getlength(" ")
            k += 1
        y += int(s * 1.04)


@lru_cache(None)
def fade_mask():
    y = np.arange(1920)
    mask = (133 * np.exp(-(((y - 1450) / 278) ** 2)) + 112 * (y / 1920) ** 5).clip(
        0, 174
    )
    return Image.fromarray(mask.astype("B")[:, None]).resize((1080, 1920))


def dot(d, p, r, fill, stroke=None, w=1):
    x, y = p
    d.ellipse((x - r, y - r, x + r, y + r), fill, outline=stroke, width=w)


def light(im, layer, fade):
    if fade <= 0:
        return
    for blur, weight in [(20, 1.7), (6, 1.04)]:
        a = layer.filter(ImageFilter.GaussianBlur(blur))
        im.paste(
            ImageChops.add(im, a.convert("RGB").point(lambda x: int(x * fade * weight)))
        )
    place(im, layer, 0, 0, fade)


def route(layer, cam, points, fraction, color):
    d = ImageDraw.Draw(layer)
    pts = np.array(points, float)
    pts[:, 0] = np.unwrap(pts[:, 0], period=360)
    lengths = np.r_[
        0, np.cumsum(np.maximum(1e-6, np.linalg.norm(np.diff(pts, axis=0), axis=1)))
    ]
    step = np.linspace(0, lengths[-1] * fraction, 120)
    path = np.column_stack([np.interp(step, lengths, v) for v in pts.T])
    prev = None
    for pt in path:
        xy = cam.project(pt)
        if xy is not None and prev is not None:
            d.line([tuple(prev), tuple(xy)], color, 5)
        prev = xy
    for point in [path[0], path[-1]]:
        xy = cam.project(point)
        if xy is not None:
            dot(d, xy, 9, WHITE)
            dot(d, xy, 15, None, color, 3)


def overlay(im, cam, scene, end, last):
    size = im.size
    if size != (1080, 1920):
        im = im.resize((1080, 1920))
    im.paste((1, 9, 21), (0, 0, *im.size), fade_mask())
    t, start = cam.t, scene["at"]
    a = ramp(t, start, start + 0.33) * (1 - ramp(t, end - 0.35, end) if not last else 1)
    if scene.get("lines"):
        layer = Image.new("RGBA", im.size)
    for i, line in enumerate(scene.get("lines", [])):
        route(
            layer,
            cam,
            line,
            ramp(t, start, start + min(2.0, (end - start) * 0.65)),
            [GOLD, ICE][i % 2],
        )
    if scene.get("lines"):
        light(im, layer, a)
    for name, x, y in scene.get("labels", []):
        p = cam.project((x, y))
        if p is None:
            continue
        px, py = p
        width = glyph(name, 43, 760, WHITE, 5)[1] / 2
        opacity = a * min(
            ramp(min(px, 1040 - px) - width, 15, 60),
            ramp(py, 310, 430),
            1 - ramp(py, 1170, 1240),
        )
        if opacity <= 0:
            continue
        d = ImageDraw.Draw(im, "RGBA")
        dot(d, p, 10, (*GOLD, round(255 * opacity)), (*WHITE, round(255 * opacity)), 3)
        dot(
            d,
            p,
            16 + 10 * ((t - start) % 1),
            None,
            (*GOLD, int(208 * opacity * (1 - (t - start) % 1))),
            3,
        )
        label(im, name, px, py - 50, 43, opacity, 5, WHITE, 760)
    if "heading" in scene:
        label(im, scene["heading"], 514, 302, 34, a, 5, GOLD, 740)
    caption(im, t, scene, end, last)
    return im.resize(size, Image.Resampling.LANCZOS) if im.size != size else im
