"""Tanitim videosu: kampuste bir hafta uzerinden projeyi anlatan animasyon (sessiz, 1920x1080, 30 fps).

Calistirma: python docs/video/make_video.py [cikti.mp4]
Gereken: pillow, numpy, matplotlib (yalniz DejaVu fontu icin), imageio-ffmpeg.
Sonuc sayilari scripts/run_compare.py ciktisindan (BDG2 talep deseni, gunes paneli yok) elle aktarildi.
"""

import math
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import matplotlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, SS, FPS = 1920, 1080, 2, 30
FD = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
_fonts = {}


def font(sz, bold=False):
    k = (sz, bold)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(str(FD / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), int(sz * SS))
    return _fonts[k]


def c(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


NAVY, WATER, WATER_D = c("0F4C81"), c("38BDF8"), c("0284C7")
INK, WHITE, GREY, LIGHT = c("1E293B"), (255, 255, 255), c("94A3B8"), c("F1F5F9")
GREEN, AMBER, RED = c("16A34A"), c("F59E0B"), c("DC2626")


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(p):
    p = clamp(p)
    return p * p * (3 - 2 * p)


def seg(p, a, b):
    return ease((p - a) / (b - a))


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(lerp(x, y, t)) for x, y in zip(c1, c2))


def Z(*v):
    return [x * SS for x in v]


# ---------- cizim yardimcilari (tasarim koordinati 1920x1080) ----------
def rect(d, x0, y0, x1, y1, fill=None, r=0, outline=None, w=0):
    d.rounded_rectangle(Z(x0, y0, x1, y1), radius=r * SS, fill=fill, outline=outline, width=int(w * SS))


def ell(d, cx, cy, rx, ry, fill=None, outline=None, w=0):
    d.ellipse(Z(cx - rx, cy - ry, cx + rx, cy + ry), fill=fill, outline=outline, width=int(w * SS))


def line(d, pts, fill, w):
    d.line([(x * SS, y * SS) for x, y in pts], fill=fill, width=int(w * SS), joint="curve")


def text(d, x, y, s, sz, fill=INK, bold=False, anchor="la"):
    d.text((x * SS, y * SS), s, font=font(sz, bold), fill=fill, anchor=anchor)


def wrap(d, s, sz, maxw, bold=False):
    out, cur = [], ""
    for wd in s.split():
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=font(sz, bold)) / SS <= maxw:
            cur = t
        else:
            out.append(cur)
            cur = wd
    out.append(cur)
    return out


def drop(d, cx, cy, r, fill):
    ell(d, cx, cy, r, r, fill)
    d.polygon([(cx * SS - r * 0.9 * SS, cy * SS - r * 0.4 * SS), (cx * SS + r * 0.9 * SS, cy * SS - r * 0.4 * SS),
               (cx * SS, (cy - r * 2.1) * SS)], fill=fill)


# ---------- gokyuzu ----------
SKY = [(0, "080E26", "19234A"), (5, "141E46", "3C3C6E"), (6.5, "5A78BE", "FAB48C"), (9, "5AAAEB", "C8E6FA"),
       (16, "50A0E6", "D2EBFA"), (18.5, "3C50A0", "FA965A"), (20.5, "14193C", "463C6E"), (24, "080E26", "19234A")]
_sky = {}


def sky(hour, hot=False, rain=0.0):
    key = (round(hour, 2), hot, round(rain, 2))
    if key in _sky:
        return _sky[key]
    for (h0, t0, b0), (h1, t1, b1) in zip(SKY, SKY[1:]):
        if h0 <= hour <= h1:
            t = (hour - h0) / (h1 - h0)
            top, bot = np.array(mix(c(t0), c(t1), t)), np.array(mix(c(b0), c(b1), t))
            break
    if hot:
        bot = (bot * 0.6 + np.array(c("FDBA74")) * 0.4)
    if rain > 0:
        r = rain * 0.75
        top = top * (1 - r) + np.array((40, 48, 62)) * r
        bot = bot * (1 - r) + np.array((80, 90, 105)) * r
    g = np.linspace(0, 1, H * SS)[:, None]
    col = (top[None, :] * (1 - g) + bot[None, :] * g).astype(np.uint8)
    img = np.repeat(col[:, None, :], W * SS, axis=1)
    _sky.clear()
    _sky[key] = img
    return img


def daylight(hour):
    if 6.5 <= hour <= 18.5:
        return 1.0
    if 5 < hour < 6.5:
        return (hour - 5) / 1.5
    if 18.5 < hour < 20.5:
        return 1 - (hour - 18.5) / 2
    return 0.0


# ---------- kampus ----------
STARS = np.random.default_rng(3).uniform([0, 0], [W, 380], (70, 2))
YURT, REVIR, LAB = (960, 360, 1230, 800), (1290, 520, 1490, 800), (1550, 460, 1860, 800)
RT = (790, 600, 920, 760)           # yagmur suyu deposu (icme suyundan ayri)
TRUNK = [760, 1095, 1390, 1705]     # icme suyu hatti: depo -> yurt -> revir -> lab
PURPLE = (c("7E22CE"), c("D8B4FE"), c("C084FC"))


def person(d, x, y, col, ph):
    ell(d, x, y - 58, 11, 11, col)
    line(d, [(x, y - 46), (x, y - 18)], col, 6)
    sw = math.sin(ph) * 10
    line(d, [(x, y - 18), (x - sw, y)], col, 5)
    line(d, [(x, y - 18), (x + sw, y)], col, 5)
    line(d, [(x, y - 40), (x + sw * 0.8, y - 24)], col, 4)


def pipe(d, pts, flowing, t, col=WATER, dead=False, tone=None):
    outer, inner = (c("64748B"), c("CBD5E1")) if tone is None else tone[:2]
    if dead:
        outer, inner = c("475569"), c("334155")
    line(d, pts, outer, 16)
    line(d, pts, inner, 10)
    if not flowing:
        return
    if tone is not None:
        col = tone[2]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        L = math.hypot(x1 - x0, y1 - y0)
        s = (t * 160) % 40
        while s < L:
            e = min(s + 18, L)
            line(d, [(x0 + (x1 - x0) * s / L, y0 + (y1 - y0) * s / L),
                     (x0 + (x1 - x0) * e / L, y0 + (y1 - y0) * e / L)], col, 8)
            s += 40


def win_rect(b, cols, rows, i, j):
    x0, y0, x1, y1 = b
    gw, gh = (x1 - x0) / cols, (y1 - y0 - 40) / rows
    return (x0 + i * gw + gw * 0.22, y0 + 20 + j * gh + gh * 0.2,
            x0 + (i + 1) * gw - gw * 0.22, y0 + 20 + (j + 1) * gh - gh * 0.25)


def building(d, b, body, lit, cols, rows):
    x0, y0, x1, y1 = b
    rect(d, x0, y0, x1, y1, body)
    rect(d, x0 - 8, y0 - 14, x1 + 8, y0, mix(body, (0, 0, 0), 0.25))
    win = mix(c("BFDBFE"), c("FDE68A"), lit)
    for i in range(cols):
        for j in range(rows):
            wc = mix(c("1E293B"), win, 0.25) if ((i * 7 + j * 3) % 5 == 0 and lit > 0.5) else win
            rect(d, *win_rect(b, cols, rows, i, j), wc, r=3)


def tank_shape(d, x0, y0, x1, y1, level, t, body, water, top, label_sz):
    rect(d, x0, y0, x1, y1, body)
    fy = y1 - (y1 - y0) * level
    wob = math.sin(t * 3) * 3
    rect(d, x0, fy + wob, x1, y1, water)
    ell(d, (x0 + x1) / 2, fy + wob, (x1 - x0) / 2, 12, top)
    ell(d, (x0 + x1) / 2, y0, (x1 - x0) / 2, 14, c("CBD5E1"), outline=c("64748B"), w=3)
    rect(d, x0, y0, x1, y1, None, outline=c("64748B"), w=4)
    yy = (y0 + fy) / 2 if level < 0.8 else y0 + 34
    text(d, (x0 + x1) / 2, yy, f"%{level * 100:.0f}", label_sz, INK, True, "mm")


def campus(d, base, t, hour, level, pump_on, outflow, mains_ok=True, hot=False, people=None,
           tank_label=True, out_mask=(True, True, True), rain_level=0.7, rain_out=False, raining=0.0,
           flood=0.0, flash=False, release=False, overflow=False):
    dl = daylight(hour) * (1 - 0.45 * raining)
    lit = 1 - dl
    if dl < 0.6 and raining < 0.3:
        for i, (sx, sy) in enumerate(STARS):
            a = (1 - dl / 0.6) * (0.5 + 0.5 * math.sin(t * 2 + i))
            ell(d, sx, sy, 2.2, 2.2, mix(c("19234A"), WHITE, a))
    if raining < 0.3:
        if 5.5 <= hour <= 19.5:
            a = (hour - 5.5) / 14
            sx, sy = lerp(150, 1770, a), 420 - math.sin(a * math.pi) * 330
            r = 70 if hot else 52
            if hot:
                for k in range(12):
                    ang = k * math.pi / 6 + t * 0.4
                    line(d, [(sx + math.cos(ang) * 85, sy + math.sin(ang) * 85),
                             (sx + math.cos(ang) * 115, sy + math.sin(ang) * 115)], c("FBBF24"), 7)
            ell(d, sx, sy, r, r, c("FDE047") if not hot else c("FB923C"))
        else:
            ell(d, 1380, 230, 42, 42, c("E2E8F0"))
            ell(d, 1398, 218, 38, 38, mix(c("080E26"), c("19234A"), 0.3))
    if raining > 0:
        cy = lerp(-160, 90, ease(raining * 1.5))
        ccol = mix(c("94A3B8"), c("334155"), raining)
        for k, (cx, rx) in enumerate([(300, 220), (700, 260), (1150, 240), (1600, 280)]):
            ell(d, cx + math.sin(t * 0.3 + k) * 20, cy + (k % 2) * 30, rx, 70, ccol)
            ell(d, cx + 120 + math.sin(t * 0.3 + k) * 20, cy - 30 + (k % 2) * 30, rx * 0.6, 60, ccol)
    if flash:
        line(d, [(1250, 120), (1210, 220), (1260, 230), (1200, 360)], c("FEF9C3"), 7)
    gcol = mix(c("1F3A1F"), c("4D7C0F") if not hot else c("A16207"), dl)
    rect(d, 0, 800, W, H, gcol)
    rect(d, 0, 800, W, 812, mix(gcol, (0, 0, 0), 0.2))
    # binalar
    building(d, YURT, mix(c("334155"), c("94A3B8"), dl), lit, 5, 7)
    building(d, REVIR, mix(c("475569"), c("E2E8F0"), dl), lit, 3, 4)
    rect(d, 1368, 545, 1412, 557, RED)
    rect(d, 1384, 529, 1396, 573, RED)
    building(d, LAB, mix(c("3F3F46"), c("A1A1AA"), dl), lit, 5, 5)
    # yagmur deposu -> kanal: ustte pasif tasma borusu, altta tahliye vanasi, en altta cek valf
    teal = c("5EEAD4")
    pipe(d, [(920, 618), (945, 618), (945, 745)], overflow, t, col=teal)
    pipe(d, [(920, 745), (945, 745), (945, 800)], overflow or release, t, col=teal)
    rect(d, 928, 798, 962, 810, c("1F2937"))
    for gx in (934, 941, 948, 955):
        line(d, [(gx, 799), (gx, 809)], c("6B7280"), 2)
    # icme suyu borulari
    pipe(d, [(0, 770), (330, 770)], pump_on and mains_ok, t, dead=not mains_ok)
    pipe(d, [(450, 770), (560, 770)], pump_on and mains_ok, t)
    for i in range(3):
        pipe(d, [(TRUNK[i], 785), (TRUNK[i + 1], 785)], outflow and any(out_mask[i:]), t)
        pipe(d, [(TRUNK[i + 1], 785), (TRUNK[i + 1], 800)], outflow and out_mask[i], t)
    # yagmur suyu: oluk -> ayri depo -> mor boru (yalniz WC/sulama)
    pipe(d, [(965, 368), (905, 368), (905, RT[1])], raining > 0.2, t, col=c("7DD3FC"))
    line(d, [(RT[0] + 15, RT[3]), (RT[0] + 15, 800)], c("475569"), 6)
    line(d, [(RT[2] - 15, RT[3]), (RT[2] - 15, 800)], c("475569"), 6)
    pipe(d, [(855, RT[3]), (855, 822), (TRUNK[3] + 40, 822)], rain_out, t, tone=PURPLE)
    tank_shape(d, *RT, rain_level, t, c("ECFDF5"), c("5EEAD4"), c("99F6E4"), 24)
    vc = GREEN if release else RED            # tahliye vanasi (kelebek simgesi)
    d.polygon([Z(924, 735)[0], Z(924, 735)[1], Z(924, 755)[0], Z(924, 755)[1], Z(936, 745)[0], Z(936, 745)[1]],
              fill=vc)
    d.polygon([Z(948, 735)[0], Z(948, 735)[1], Z(948, 755)[0], Z(948, 755)[1], Z(936, 745)[0], Z(936, 745)[1]],
              fill=vc)
    ell(d, 945, 776, 9, 9, WHITE, outline=c("1F2937"), w=2)   # cek valf
    d.polygon([(939 * SS, 772 * SS), (951 * SS, 772 * SS), (945 * SS, 781 * SS)], fill=c("1F2937"))
    text(d, 822, 548, "Yağmur suyu", 17, WHITE, True, "ma")
    rect(d, 784, 568, 860, 592, c("7E22CE"), r=8)
    text(d, 822, 571, "içilmez", 17, WHITE, True, "ma")
    if not mains_ok:
        line(d, [(140, 742), (190, 797)], RED, 9)
        line(d, [(190, 742), (140, 797)], RED, 9)
    # pompa
    rect(d, 330, 715, 450, 825, c("1E3A5F"), r=12)
    ell(d, 390, 770, 36, 36, c("0F172A"))
    run = pump_on and mains_ok
    ang0 = t * 9 if run else 0.3
    for k in range(4):
        a = ang0 + k * math.pi / 2
        line(d, [(390, 770), (390 + math.cos(a) * 30, 770 + math.sin(a) * 30)], WATER if run else GREY, 6)
    ell(d, 435, 728, 7, 7, GREEN if run else c("64748B"))
    # icme suyu deposu
    x0, x1, y0, y1 = 560, 760, 430, 800
    tank_shape(d, x0, y0, x1, y1, level, t, c("E2E8F0"), WATER, c("7DD3FC"), 38)
    ry = y1 - (y1 - y0) * 0.18
    for xx in range(x0, x1, 24):
        line(d, [(xx, ry), (xx + 12, ry)], RED, 4)
    text(d, x0 - 10, ry - 14, "rezerv", 20, c("FCA5A5"), True, "ra")
    if tank_label:
        text(d, (x0 + x1) / 2, 360, "İçme suyu deposu · 100 m³", 22, WHITE, True, "ma")
    for p in people or []:
        person(d, *p)
    if raining > 0:
        for k in range(int(220 * raining)):
            yy = (k * 89 + t * 1100) % 900
            xx = (k * 173 + yy * 0.25) % W
            line(d, [(xx, yy), (xx + 5, yy + 22)], c("CBD5E1"), 2)
    if flood > 0:
        ys = lerp(890, 790, flood)
        pts = [(x, ys + math.sin(x / 60 + t * 3) * 5) for x in range(0, W + 20, 20)] + [(W, H), (0, H)]
        d.polygon([(x * SS, y * SS) for x, y in pts], fill=c("4B6B85"))
    # etiketler en ustte
    text(d, 40, 715, "Şebeke", 24, WHITE if mains_ok else c("CBD5E1"), True)
    text(d, 390, 840, "Pompa", 24, WHITE, True, "ma")
    for b, name in [(YURT, "Yurt"), (REVIR, "Revir"), (LAB, "Laboratuvar")]:
        text(d, (b[0] + b[2]) / 2, 836, name, 24, WHITE, True, "ma")


def hud(d, day, clock, tariff):
    rect(d, 40, 36, 380, 150, (15, 23, 42), r=18)
    text(d, 66, 52, day, 26, c("CBD5E1"), True)
    text(d, 66, 84, clock, 54, WHITE, True)
    name, price, col = {"gece": ("Gece tarifesi", "2,94", GREEN), "gunduz": ("Gündüz tarifesi", "4,38", AMBER),
                        "puant": ("Puant tarifesi", "6,17", RED)}[tariff]
    rect(d, 1500, 36, 1880, 150, (15, 23, 42), r=18)
    ell(d, 1536, 72, 12, 12, col)
    text(d, 1560, 56, name, 26, c("CBD5E1"), True)
    text(d, 1528, 88, f"{price} TL/kWh", 46, col, True)


def caption(d, p, title, sub, tag=None):
    k = seg(p, 0.0, 0.08)
    y = lerp(1100, 870, k)
    rect(d, 50, y, 1870, y + 190, (15, 40, 80), r=22)
    text(d, 90, y + 26, title, 40, WHITE, True)
    for i, ln in enumerate(wrap(d, sub, 29, 1700)[:3]):
        text(d, 90, y + 86 + i * 40, ln, 29, c("E0F2FE"))
    if tag:
        tw = d.textlength(tag, font=font(22, True)) / SS
        rect(d, 1840 - tw - 30, y + 24, 1840, y + 64, AMBER, r=12)
        text(d, 1840 - tw - 15, y + 32, tag, 22, INK, True)


def chip(d, x, y, s, col=c("0F172A")):
    tw = d.textlength(s, font=font(17, True)) / SS
    rect(d, x, y, x + tw + 20, y + 28, col, r=8)
    text(d, x + 10, y + 4, s, 17, WHITE, True)
    line(d, [(x, y + 14), (x - 10, y + 14)], col, 3)


def fmt_h(h):
    h %= 24
    return f"{int(h):02d}:{int((h % 1) * 60):02d}"


def canvas_img(arr=None, colr=None):
    if arr is not None:
        return Image.fromarray(arr.copy())
    return Image.new("RGB", (W * SS, H * SS), colr)


# ---------- sahneler: f(p, t) -> Image (SS olcekli) ----------
def s_title(p, t):
    im = canvas_img(colr=NAVY)
    d = ImageDraw.Draw(im)
    for i in range(6):
        yy = 760 + i * 28 + math.sin(t * 1.5 + i) * 8
        line(d, [(x, yy + math.sin(x / 140 + t * 2 + i) * 10) for x in range(0, W + 40, 40)],
             mix(NAVY, WATER, 0.25 + i * 0.08), 6)
    k = seg(p, 0.05, 0.35)
    drop(d, 960, 300 - (1 - k) * 60, 60, mix(NAVY, WATER, k))
    text(d, 960, 420, "AquaVault AI", 96, mix(NAVY, WHITE, seg(p, 0.15, 0.45)), True, "ma")
    text(d, 960, 545, "Kampüs Depo, Pompa ve Kriz Yönetimi", 44, mix(NAVY, c("BAE6FD"), seg(p, 0.3, 0.6)), False, "ma")
    text(d, 960, 640, "Bir kampüste bir hafta", 32, mix(NAVY, c("CBD5E1"), seg(p, 0.45, 0.75)), False, "ma")
    text(d, 960, 1000, "Triocean · Water AI Hackathon 2026", 26, mix(NAVY, c("93C5FD"), seg(p, 0.5, 0.8)), True, "ma")
    return im


def s_night(p, t):
    hour = lerp(2.5, 4.5, p)
    im = canvas_img(sky(hour))
    d = ImageDraw.Draw(im)
    campus(d, im, t, hour, lerp(0.42, 0.86, seg(p, 0.05, 0.95)), True, False)
    hud(d, "Salı", fmt_h(hour), "gece")
    caption(d, p, "Salı, gece 03:00. Kampüs uyuyor, pompa çalışıyor.",
            "Elektrik en ucuzken (gece 2,94 TL/kWh) depo doldurulur. Plan her saat, ertesi 24 saatin "
            "talep ve hava tahminine göre yeniden kurulur.")
    return im


def s_morning(p, t):
    hour = lerp(7.6, 9.0, p)
    im = canvas_img(sky(hour))
    d = ImageDraw.Draw(im)
    ppl = []
    for i, col in enumerate([c("F472B6"), c("FACC15"), c("A78BFA"), c("34D399")]):
        x = 1900 - ((t * 120 + i * 260) % 900)
        ppl.append((x, 905 - 60, col, t * 8 + i))
    campus(d, im, t, hour, lerp(0.86, 0.60, p), False, True, people=None)
    for x, y, col, ph in ppl:
        if x > 1240:
            person(d, x, 798, col, ph)
    # dus: yurdun bir penceresinde Elif'in dusu
    wx0, wy0, wx1, wy1 = win_rect(YURT, 5, 7, 2, 3)
    rect(d, wx0, wy0, wx1, wy1, c("FEF3C7"), r=3)
    line(d, [(wx0 + 6, wy0 + 4), (wx1 - 6, wy0 + 4)], c("475569"), 4)
    for k in range(5):
        yy = wy0 + 8 + ((t * 60 + k * 9) % (wy1 - wy0 - 12))
        line(d, [(wx0 + 8 + k * 4, yy), (wx0 + 8 + k * 4, yy + 4)], WATER_D, 2)
    hud(d, "Salı", fmt_h(hour), "gunduz")
    caption(d, p, "08:00. Elif duşa giriyor.",
            "Sabah yoğunluğu gece doldurulan depodan karşılanır. Pompa pahalı saatte beklemede; "
            "güvenlik katmanı depoyu deprem rezervinin altına hiç indirmez.")
    return im


def s_hot(p, t):
    hour = lerp(17.6, 19.0, p)
    im = canvas_img(sky(hour, hot=True))
    d = ImageDraw.Draw(im)
    campus(d, im, t, hour, lerp(0.92, 0.76, p), False, True, hot=True)
    hud(d, "Çarşamba", fmt_h(hour), "puant")
    # termometre
    rect(d, 450, 40, 630, 150, (15, 23, 42), r=18)
    rect(d, 478, 58, 494, 118, WHITE, r=8)
    rect(d, 481, 80, 491, 118, RED, r=5)
    ell(d, 486, 124, 14, 14, RED)
    text(d, 515, 70, "33 °C", 40, c("FDBA74"), True)
    # karsilastirma karti
    k = seg(p, 0.12, 0.3)
    if k > 0:
        y0 = lerp(-260, 170, k)
        X = 850
        rect(d, X, y0, X + 680, y0 + 230, WHITE, r=20, outline=c("CBD5E1"), w=2)
        text(d, X + 30, y0 + 20, "Puant saatlerde (17–22) pompa enerjisi", 26, INK, True)
        text(d, X + 30, y0 + 70, "Klasik kontrol", 26, c("475569"))
        text(d, X + 650, y0 + 66, "55,6 kWh", 32, RED, True, "ra")
        text(d, X + 30, y0 + 115, "AquaVault AI", 26, c("475569"))
        text(d, X + 650, y0 + 111, "0 kWh", 32, GREEN, True, "ra")
        m = seg(p, 0.35, 0.6)
        text(d, X + 30, y0 + 170, f"Sıcak hafta: 658,9 TL → {lerp(658.9, 381.6, m):.1f} TL".replace(".", ","),
             28, NAVY, True)
    caption(d, p, "Çarşamba, 18:00. Hava 33 °C, elektrik en pahalı saatinde.",
            "Hava tahmini sıcak günü bir gün önceden görür: depo gece fazladan doldurulur, puant "
            "saatlerde pompa durur. Sıcak haftada maliyet %42 düşer.")
    return im


def s_rain(p, t):
    hour = lerp(14.5, 17.5, p)
    raining = seg(p, 0.5, 0.65)
    im = canvas_img(sky(hour, rain=raining))
    d = ImageDraw.Draw(im)
    if p < 0.5:
        rl = lerp(0.75, 0.15, seg(p, 0.08, 0.48))
    else:
        rl = lerp(0.15, 0.62, seg(p, 0.62, 1.0))
    campus(d, im, t, hour, 0.80, False, True, rain_level=rl, rain_out=p < 0.5, raining=raining,
           release=0.25 < p < 0.48)
    if 0.2 < p < 0.55:
        chip(d, 968, 731, "tahliye vanası · " + ("açık" if 0.25 < p < 0.48 else "kapalı"),
             GREEN if 0.25 < p < 0.48 else RED)
    hud(d, "Perşembe", fmt_h(hour), "gunduz")
    k = seg(p, 0.06, 0.18)
    if k > 0:
        y0 = lerp(-240, 170, k)
        X = 1000
        rect(d, X, y0, X + 640, y0 + 170, WHITE, r=20, outline=c("CBD5E1"), w=2)
        if p < 0.6:
            text(d, X + 30, y0 + 20, "Hava tahmini: akşam şiddetli yağış", 26, INK, True)
            text(d, X + 30, y0 + 70, "Yağmur deposu boşaltılıyor", 26, c("7E22CE"), True)
            text(d, X + 30, y0 + 112, "→ WC ve sulama; gerekirse vana açılır → kanal", 24, c("475569"))
        else:
            text(d, X + 30, y0 + 20, "Yağış başladı", 26, INK, True)
            text(d, X + 30, y0 + 70, "Çatı suyu boş depoya doluyor", 26, c("0F766E"), True)
            text(d, X + 30, y0 + 112, "İçme suyu deposu: değişmedi", 24, c("475569"))
    caption(d, p, "Perşembe öğleden sonra. Tahmin akşam için yağış gösteriyor.",
            "Yağmur deposu önceden WC ve sulamada kullanılır, gelecek yağmura yer açılır. Bu depo içme "
            "suyundan ayrıdır: arıtılmadan içilmez, şebekeye bağlanmaz. İçme suyu deposu hiç boşaltılmaz.",
            tag="geliştirme aşamasında")
    return im


def s_flood(p, t):
    hour = lerp(2.0, 2.6, p)
    im = canvas_img(sky(hour, rain=1.0))
    d = ImageDraw.Draw(im)
    flash = (0.18 < p < 0.2) or (0.66 < p < 0.68)
    campus(d, im, t, hour, lerp(0.78, 0.74, p), p < 0.5, True, mains_ok=p < 0.62,
           rain_level=lerp(0.62, 1.0, seg(p, 0.0, 0.3)), raining=1.0, flood=seg(p, 0.1, 0.6), flash=flash,
           overflow=p > 0.3)
    if p > 0.3:
        chip(d, 968, 604, "taşma borusu → kanal")
        chip(d, 968, 762, "çek valf: geri akış yok")
    hud(d, "Cumartesi", fmt_h(hour), "gece")
    if p > 0.3 and int(t * 2.5) % 2 == 0:
        rect(d, 700, 40, 1220, 120, AMBER, r=16)
        text(d, 960, 80, "SEL UYARISI · şiddetli yağış", 34, INK, True, "mm")
    k = seg(p, 0.25, 0.35)
    if k > 0:
        x0 = lerp(1960, 1080, k)
        rect(d, x0, 160, x0 + 800, 514, WHITE, r=20, outline=c("CBD5E1"), w=2)
        text(d, x0 + 28, 176, "Sel modunda ne oluyor?", 28, INK, True)
        rows = [("Yağmur deposu ilk yağışı tuttu, sonra doldu", p > 0.32),
                ("Taşma borusu → kanal; çek valf geri akışı keser", p > 0.42),
                ("Pompa dairesine su girdi → pompa güvenle durdu", p > 0.52),
                ("Şebeke suyunda kirlenme riski → giriş kapandı", p > 0.62),
                ("İçme suyu rezervden, önce kritik noktalara", p > 0.72)]
        for i, (s, on) in enumerate(rows):
            yy = 230 + i * 54
            ell(d, x0 + 46, yy + 18, 18, 18, GREEN if on else c("CBD5E1"))
            text(d, x0 + 46, yy + 18, str(i + 1), 22, WHITE, True, "mm")
            text(d, x0 + 80, yy + 4, s, 25, INK if on else GREY, on)
    caption(d, p, "Cumartesi, 02:00. Şiddetli yağış, kampüste su baskını.",
            "Yağmur deposu ilk yağışı tutar; dolunca fazlası taşma borusundan kanala gider, çek valf geri akışı "
            "keser. Pompa dairesine su girince pompa durur; şebeke kirlenebileceği için giriş kapanır, su rezervden verilir.",
            tag="geliştirme aşamasında")
    return im


SIG = np.random.default_rng(7).normal(0, 1, 6000)


def s_pump(p, t):
    im = canvas_img(colr=c("0B1220"))
    d = ImageDraw.Draw(im)
    rect(d, 60, 40, 1860, 840, c("111827"), r=24, outline=c("334155"), w=3)
    text(d, 100, 70, "Tesis ekranı · Pompa P1", 32, WHITE, True)
    text(d, 1820, 76, "Cuma 10:00", 28, c("94A3B8"), True, "ra")
    # titresim grafigi
    gx0, gy0, gx1, gy1 = 100, 150, 1180, 560
    rect(d, gx0, gy0, gx1, gy1, c("0F172A"), r=12)
    text(d, gx0 + 20, gy0 + 16, "Titreşim (RMS) ve motor akımı", 24, c("94A3B8"))
    an = seg(p, 0.2, 0.55)
    n = 400
    off = int(t * 60)
    pts = []
    for i in range(n):
        x = gx0 + 20 + (gx1 - gx0 - 40) * i / (n - 1)
        prog = i / (n - 1)
        amp = 30 * (1 + an * 1.8 * prog ** 2)
        v = math.sin((i + off) * 0.25) * amp + SIG[(i + off) % 6000] * (8 + an * 30 * prog ** 2)
        pts.append((x, (gy0 + gy1) / 2 + 20 + v))
    line(d, pts, mix(WATER, AMBER, an), 3)
    lim = (gy0 + gy1) / 2 + 20 - 95
    for xx in range(gx0 + 20, gx1 - 20, 30):
        line(d, [(xx, lim), (xx + 15, lim)], RED, 3)
    text(d, gx0 + 20, lim - 30, "normal bant sınırı", 20, c("FCA5A5"))
    # saglik skoru
    score = lerp(94, 58, seg(p, 0.25, 0.6))
    cx, cy, r = 1500, 360, 180
    col = GREEN if score > 80 else (AMBER if score > 65 else RED)
    d.arc(Z(cx - r, cy - r, cx + r, cy + r), 135, 405, fill=c("1F2937"), width=28 * SS)
    d.arc(Z(cx - r, cy - r, cx + r, cy + r), 135, 135 + 270 * score / 100, fill=col, width=28 * SS)
    text(d, cx, cy - 20, f"{score:.0f}", 96, WHITE, True, "mm")
    text(d, cx, cy + 70, "sağlık skoru", 26, c("94A3B8"), False, "mm")
    # uyari
    k = seg(p, 0.6, 0.72)
    if k > 0:
        y0 = lerp(860, 600, k)
        rect(d, 100, y0, 1820, y0 + 200, c("422006"), r=18, outline=AMBER, w=3)
        text(d, 140, y0 + 26, "Erken uyarı: titreşim normal bandın dışına çıkıyor", 32, c("FDE68A"), True)
        text(d, 140, y0 + 84, "Plan güncellendi → yük yedek pompa P2'ye kaydırıldı", 28, WHITE)
        text(d, 140, y0 + 128, "Bakım talebi açıldı · su kesintisi yok", 28, WHITE)
    caption(d, p, "Cuma, 10:00. Tesis sorumlusunun ekranında bir uyarı.",
            "Pompa sensör verisindeki anomali, arıza su kesintisine dönüşmeden yakalanır. Sağlık skoru "
            "ayrı bir alarm değil, planın kısıtıdır.", tag="geliştirme aşamasında")
    return im


def s_quake(p, t):
    hour = lerp(4.28, 4.6, p)
    im = canvas_img(sky(hour))
    d = ImageDraw.Draw(im)
    q = seg(p, 0.02, 0.06) * (1 - seg(p, 0.14, 0.2))
    alarm = p > 0.1
    order = [p > 0.38, p > 0.5, p > 0.62]          # yurt, revir, lab sirasi asagida ayarlanir
    mask = (order[1], order[0], order[2])           # boru dallari: yurt, revir, lab
    campus(d, im, t, hour, lerp(0.80, 0.74, seg(p, 0.35, 1)), not alarm, alarm and p > 0.38,
           mains_ok=not alarm, out_mask=mask)
    hud(d, "Pazar", fmt_h(hour), "gece")
    if alarm and int(t * 2.5) % 2 == 0:
        rect(d, 700, 40, 1220, 120, RED, r=16)
        text(d, 960, 80, "AFET MODU · şebeke suyu yok", 34, WHITE, True, "mm")
    k = seg(p, 0.25, 0.38)
    if k > 0:
        x0 = lerp(1960, 1160, k)  # kart
        rect(d, x0, 170, x0 + 720, 470, WHITE, r=20, outline=c("CBD5E1"), w=2)
        text(d, x0 + 28, 186, "Rezerv dağıtım önceliği", 28, INK, True)
        rows = [("1", "Revir · içme ve tıbbi kullanım", p > 0.38),
                ("2", "Yurt · içme ve yemek suyu", p > 0.5),
                ("3", "Laboratuvar · güvenlik duşu", p > 0.62),
                ("4", "WC ve temizlik · yağmur suyu deposundan", p > 0.74)]
        for i, (n, s, on) in enumerate(rows):
            yy = 240 + i * 54
            ell(d, x0 + 46, yy + 18, 18, 18, GREEN if on else c("CBD5E1"))
            text(d, x0 + 46, yy + 18, n, 22, WHITE, True, "mm")
            text(d, x0 + 80, yy + 4, s, 25, INK if on else GREY, on)
    caption(d, p, "Pazar, 04:17. Deprem.",
            "Şebeke kesilir, sistem afet moduna geçer: pompa durur, rezerv korunur. Su, bölge "
            "önceliğine göre sırayla dağıtılır; ilk sırada revir var.", tag="öncelikli dağıtım geliştirme aşamasında")
    if q > 0:
        dx, dy = (math.sin(t * 70) * 14 * q, math.cos(t * 53) * 10 * q)
        im = Image.fromarray(np.roll(np.roll(np.asarray(im), int(dy * SS), 0), int(dx * SS), 1))
    return im


RESULTS = [("Normal hafta", 457.9, 338.1), ("Sıcak hafta", 658.9, 381.6), ("Tatil haftası", 114.6, 62.4),
           ("Deprem haftası", 284.2, 200.6)]


def s_results(p, t):
    im = canvas_img(colr=LIGHT)
    d = ImageDraw.Draw(im)
    text(d, 80, 60, "Bir haftalık simülasyon: klasik kontrol ve AquaVault AI", 44, NAVY, True)
    text(d, 80, 125, "Haftalık pompalama maliyeti (TL), güneş paneli yok", 28, c("475569"))
    bx0, by1, bh = 120, 760, 520
    vmax = 700
    g = seg(p, 0.05, 0.45)
    for i, (name, a, b) in enumerate(RESULTS):
        x = bx0 + i * 250
        ha, hb = bh * a / vmax * g, bh * b / vmax * g
        rect(d, x, by1 - ha, x + 90, by1, c("94A3B8"), r=6)
        rect(d, x + 100, by1 - hb, x + 190, by1, WATER_D, r=6)
        if g > 0.95:
            text(d, x + 45, by1 - ha - 34, f"{a:.0f}", 24, c("475569"), True, "ma")
            text(d, x + 145, by1 - hb - 34, f"{b:.0f}", 24, WATER_D, True, "ma")
            text(d, x + 95, by1 - ha - 80, f"−%{(1 - b / a) * 100:.0f}", 30, GREEN, True, "ma")
        text(d, x + 95, by1 + 16, name, 24, INK, True, "ma")
    line(d, [(100, by1), (1110, by1)], c("64748B"), 3)
    rect(d, 120, 830, 150, 856, c("94A3B8"), r=4)
    text(d, 162, 830, "Klasik (sabit eşik)", 24, INK)
    rect(d, 440, 830, 470, 856, WATER_D, r=4)
    text(d, 482, 830, "AquaVault AI", 24, INK)
    k = seg(p, 0.4, 0.6)
    if k > 0:
        rect(d, 1220, 200, 1840, 640, WHITE, r=24, outline=c("CBD5E1"), w=2)
        text(d, 1530, 240, "Tek gösterge", 30, c("475569"), True, "ma")
        text(d, 1530, 310, "0,88 → 0,64", 92, mix(WHITE, NAVY, k), True, "ma")
        text(d, 1530, 430, "TL / m³ pompalanan su", 32, NAVY, True, "ma")
        text(d, 1530, 500, "normal hafta, aynı rezerv güvencesiyle", 26, c("475569"), False, "ma")
        text(d, 1530, 560, "rezerv ihlali: 0 · karşılanmayan talep: 0", 26, GREEN, True, "ma")
    if p > 0.55:
        note = ("Varsayımlar: 100 m³ depo, 400 kişi. Talep deseni gerçek kampüs verisi (BDG2, 29 yurt binası), "
                "İstanbul ölçeğine ve 2025 sıcaklığına (Open-Meteo) göre ölçeklendi. EPDK üç zamanlı tarife. "
                "Simülasyon sonucudur, saha ölçümü değildir. Yağış ve sel senaryoları henüz simüle edilmedi.")
        for i, ln in enumerate(wrap(d, note, 22, 1760)):
            text(d, 80, 930 + i * 32, ln, 22, c("475569"))
    return im


def s_end(p, t):
    im = s_title(1.0, t)
    d = ImageDraw.Draw(im)
    rect(d, 0, 0, W, H, NAVY)
    for i in range(6):
        yy = 800 + i * 28 + math.sin(t * 1.5 + i) * 8
        line(d, [(x, yy + math.sin(x / 140 + t * 2 + i) * 10) for x in range(0, W + 40, 40)],
             mix(NAVY, WATER, 0.25 + i * 0.08), 6)
    k = seg(p, 0.05, 0.4)
    text(d, 960, 230, "Depo bir enerji bataryası, rezerv bir güvence.", 46, mix(NAVY, WHITE, k), True, "ma")
    text(d, 960, 310, "Üç işlev, tek karar motoru: depo planı, pompa sağlığı, kriz dağıtımı.", 32,
         mix(NAVY, c("BAE6FD"), k), False, "ma")
    k2 = seg(p, 0.3, 0.6)
    text(d, 960, 470, "Triocean", 64, mix(NAVY, WHITE, k2), True, "ma")
    text(d, 960, 570, "Betül Aladağ  ·  Eda Güneş  ·  Şükriye İpek", 36, mix(NAVY, c("E0F2FE"), k2), False, "ma")
    text(d, 960, 660, "Water AI Hackathon 2026", 28, mix(NAVY, c("93C5FD"), k2), True, "ma")
    return im


SCENES = [(s_title, 5), (s_night, 9), (s_morning, 9), (s_hot, 11), (s_rain, 12), (s_pump, 10),
          (s_flood, 12), (s_quake, 12),
          (s_results, 13), (s_end, 6)]


AUDIO_DIR = Path(__file__).resolve().parent / "ses"
LEAD, TAIL = 0.6, 1.0


def read_wav(path):
    import wave
    with wave.open(str(path)) as w:
        sr, n = w.getframerate(), w.getnframes()
        x = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
        if w.getnchannels() == 2:
            x = x.reshape(-1, 2).mean(axis=1)
    return x, sr


def plan():
    out = []
    for fn, base in SCENES:
        f = AUDIO_DIR / f"{fn.__name__}.wav"
        clip = read_wav(f) if f.exists() else None
        dur = base if clip is None else max(base, len(clip[0]) / clip[1] + LEAD + TAIL)
        out.append((fn, dur, clip))
    return out


def write_track(scenes, path):
    import wave
    sr = next((cl[1] for _, _, cl in scenes if cl is not None), None)
    if sr is None:
        return False
    total = sum(int(dur * FPS) for _, dur, _ in scenes) / FPS
    track = np.zeros(int(total * sr) + sr, dtype=np.float32)
    t0 = 0.0
    for _, dur, cl in scenes:
        if cl is not None:
            i = int((t0 + LEAD) * sr)
            track[i:i + len(cl[0])] += cl[0]
        t0 += int(dur * FPS) / FPS
    pcm = (np.clip(track, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return True


def main(out):
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    scenes = plan()
    track = out.with_suffix(".anlatim.wav")
    has_audio = write_track(scenes, track)
    cmd = [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if has_audio:
        cmd += ["-i", str(track), "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "160k", "-shortest"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19", "-preset", "medium",
            "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    T = 0.0
    for fn, dur, _ in scenes:
        n = int(dur * FPS)
        for i in range(n):
            p = i / (n - 1)
            im = fn(p, T).reduce(SS)
            fade = min(1.0, i / 12, (n - 1 - i) / 12)
            if fade < 1:
                im = Image.blend(Image.new("RGB", im.size, (0, 0, 0)), im, max(fade, 0))
            proc.stdin.write(im.tobytes())
            T += 1 / FPS
        print(f"{fn.__name__} tamam ({dur:.1f} sn)", flush=True)
    proc.stdin.close()
    proc.wait()
    if has_audio:
        track.unlink()
    print("yazildi:", out)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--still":
        names = {f.__name__: f for f, _ in SCENES}
        fn, p = names[sys.argv[2]], float(sys.argv[3])
        fn(p, 3.0).reduce(SS).save(sys.argv[4])
    else:
        main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("aquavault_tanitim.mp4"))
