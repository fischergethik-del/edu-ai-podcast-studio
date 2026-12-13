"""EDU-AI Podcast-Titelkachel: Rubrik, Überschrift, Unterzeile, Sprecherfoto am Mikrofon.

Formate: '1:1' (1080×1080, LinkedIn/Instagram) und '16:9' (1920×1080, YouTube).
Das Foto wird beim Hochladen einmal freigestellt (rembg, falls installiert).
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BRAND = Path(__file__).parent / 'static' / 'brand'
WHITE = (255, 255, 255, 255)
SUB = (205, 218, 238, 255)
ACCENT = (127, 178, 255, 255)


def font(weight: str, px: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(BRAND / f'Inter-{weight}.otf'), px)


# --- Hintergrund im EDU-AI-Stil ------------------------------------------------
def gradient(w: int, h: int, cx: float = .5, cy: float = .35,
             c0=(0x1f, 0x3a, 0x66), c1=(0x17, 0x2c, 0x52), c2=(0x10, 0x20, 0x3f)) -> Image.Image:
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    s = max(w, h)
    d = np.clip(np.sqrt(((x - cx * w) / (.75 * s)) ** 2 + ((y - cy * h) / (.85 * s)) ** 2), 0, 1)[..., None]
    c0, c1, c2 = (np.array(c, np.float32) for c in (c0, c1, c2))
    img = np.where(d < .55, c0 + (c1 - c0) * (d / .55), c1 + (c2 - c1) * ((d - .55) / .45))
    return Image.fromarray(img.astype(np.uint8), 'RGB').convert('RGBA')


def network(w: int, h: int, seed: int = 7) -> Image.Image:
    """Feine Netzlinien oben rechts, wie in den EDU-AI-Kacheln."""
    rng = np.random.default_rng(seed)
    lay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    k = h / 1080
    pts = [(w - rng.uniform(0, 420) * k, rng.uniform(0, 360) * k) for _ in range(14)]
    for i, p in enumerate(pts):
        dist = sorted(pts, key=lambda q: (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2)[1:3]
        for q in dist:
            d.line([p, q], fill=(255, 255, 255, 20), width=max(1, round(1.3 * k)))
    for x, y in pts:
        r = rng.uniform(3, 6) * k
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 34))
    return lay


def wrap(text: str, fnt, maxw: float) -> list[str]:
    d = ImageDraw.Draw(Image.new('RGB', (1, 1)))
    out = []
    for para in text.split('|'):
        cur = ''
        for word in para.split():
            t = f'{cur} {word}'.strip()
            if d.textlength(t, font=fnt) <= maxw or not cur:
                cur = t
            else:
                out.append(cur)
                cur = word
        if cur:
            out.append(cur)
    return out


# --- Mikrofon (Foto, freigestellt) ---------------------------------------------
MIC = BRAND / 'mikrofon.png'
MIC_GRILLE = (80, 245)      # Mitte des Korbs im Originalbild (Pixel)
MIC_HEAD_W = 470            # Breite des Mikrofonkopfs im Originalbild
MIC_TUBE_Y = 560            # ab hier zeigt das Bild nur noch das Stativrohr


def _extend_stand(mic: Image.Image, tube_y: int, height: int) -> Image.Image:
    """Schneidet unter dem Kopf ab und verlängert das Stativrohr bis zum unteren Bildrand."""
    top = mic.crop((0, 0, mic.width, tube_y))
    row = mic.crop((0, tube_y - 2, mic.width, tube_y - 1))
    out = Image.new('RGBA', (mic.width, tube_y + height), (0, 0, 0, 0))
    out.paste(top, (0, 0))
    out.paste(row.resize((mic.width, height)), (0, tube_y))
    return out


def soundwave(w: int, h: int, bars: int = 34) -> Image.Image:
    """Stilisierte Tonwelle als Gestaltungselement."""
    lay = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    bw = w / bars
    rng = np.random.default_rng(11)
    for i in range(bars):
        env = math.sin(math.pi * (i + .5) / bars) ** .7
        a = h * (.15 + .85 * env * rng.uniform(.35, 1))
        x = i * bw + bw * .2
        d.rounded_rectangle([x, (h - a) / 2, x + bw * .55, (h + a) / 2], radius=int(bw * .27),
                            fill=(170, 200, 255, int(110 + 120 * env)))
    return lay


# --- Sprecher-Szene -------------------------------------------------------------
def speaker_panel(w: int, h: int, person: Image.Image | None, radius: int,
                  scale: float = 1.02, center: float = .66) -> tuple[Image.Image, Image.Image]:
    """Helleres Blau mit Lichtkegel, Person und Mikrofon. Gibt (Bild, Maske) zurück."""
    panel = gradient(w, h, cx=.62, cy=.35, c0=(0x3b, 0x66, 0xa8), c1=(0x26, 0x47, 0x80), c2=(0x18, 0x30, 0x5c))
    # Lichtkegel hinter dem Kopf
    glow = Image.new('L', (w, h), 0)
    gd = ImageDraw.Draw(glow)
    gd.ellipse([w * .38, -h * .15, w * .98, h * .75], fill=120)
    glow = glow.filter(ImageFilter.GaussianBlur(h * .12))
    panel.alpha_composite(Image.merge('RGBA', [Image.new('L', (w, h), 190), Image.new('L', (w, h), 215),
                                                Image.new('L', (w, h), 255), glow]))
    if person is not None:
        bbox = person.getbbox() or (0, 0, person.width, person.height)
        p = person.crop(bbox)
        ph = int(h * scale)
        p = p.resize((int(p.width * ph / p.height), ph), Image.LANCZOS)
        # harte Bildkanten an den Schultern weich ausblenden
        ramp = np.ones((p.height, p.width), np.float32)
        fade = int(p.width * .07)
        lin = np.linspace(0, 1, fade, dtype=np.float32)
        rows = np.clip((np.arange(p.height) / p.height - .55) / .25, 0, 1)[:, None]
        ramp[:, :fade] = 1 - rows * (1 - lin[None, :])
        ramp[:, -fade:] = 1 - rows * (1 - lin[None, ::-1])
        p.putalpha(Image.fromarray((np.array(p.getchannel('A'), np.float32) * ramp).astype(np.uint8)))
        px = int(w * center - p.width / 2)
        py = h - ph + int(h * .04)
        # weicher Schatten hinter der Person
        sh = Image.new('RGBA', p.size, (5, 12, 30, 0))
        sh.putalpha(p.getchannel('A').point(lambda v: int(v * .45)))
        sh = sh.filter(ImageFilter.GaussianBlur(h * .03))
        panel.alpha_composite(sh, (px - int(w * .02), py + int(h * .02)))
        panel.alpha_composite(p, (px, py))
        # Mikrofon seitlich neben dem Gesicht auf Mundhöhe, Korb zeigt zum Mund
        if MIC.exists():
            mic = Image.open(MIC).convert('RGBA')
            face_w = .28 * p.width
            sc = 1.3 * face_w / MIC_HEAD_W
            mic = mic.resize((int(mic.width * sc), int(mic.height * sc)), Image.LANCZOS)
            mic = _extend_stand(mic, int(MIC_TUBE_Y * sc), h)
            mouth_x, mouth_y = px + p.width * .5, py + ph * .47
            gx, gy = mouth_x + face_w * .78, mouth_y + face_w * .22
            mx, my = int(gx - MIC_GRILLE[0] * sc), int(gy - MIC_GRILLE[1] * sc)
            pad = int(h * .08)
            msh = Image.new('RGBA', (mic.width + 2 * pad, mic.height + 2 * pad), (5, 12, 30, 0))
            a = Image.new('L', msh.size, 0)
            a.paste(mic.getchannel('A').point(lambda v: int(v * .45)), (pad, pad))
            msh.putalpha(a)
            panel.alpha_composite(msh.filter(ImageFilter.GaussianBlur(h * .02)),
                                  (mx - pad + int(h * .015), my - pad + int(h * .015)))
            panel.alpha_composite(mic, (mx, my))
    mask = Image.new('L', (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([-radius, 0, w, h + radius], radius=radius, fill=255)
    return panel, mask


def cutout(photo: Path, out: Path) -> Path:
    """Foto freistellen. Ohne rembg wird das Foto unverändert genutzt."""
    try:
        from rembg import new_session, remove
        img = remove(Image.open(photo).convert('RGB'), session=new_session('isnet-general-use'))
    except ImportError:
        img = Image.open(photo).convert('RGBA')
    img.save(out)
    return out


def render(out: Path, rubrik: str, title: str, subtitle: str, person_png: Path | None,
           fmt: str = '1:1', static_wave: bool = True, layout: str = 'szene') -> dict:
    """layout='szene': freigestellte Studioszene (Person am Tisch mit Mikrofon) unten rechts direkt auf dem Blau.
    layout='portraet': Porträtfoto im abgerundeten Feld, das Mikrofon wird dazugesetzt."""
    """Rendert die Kachel. Gibt den Bereich zurück, in dem im Video die Wellenform laufen kann."""
    W, H = (1080, 1080) if fmt == '1:1' else (1920, 1080)
    k = H / 1080
    img = gradient(W, H)
    img.alpha_composite(network(W, H))
    d = ImageDraw.Draw(img)
    person = Image.open(person_png).convert('RGBA') if person_png and Path(person_png).exists() else None

    logo = Image.open(BRAND / 'eduai_logo_white.png').convert('RGBA')
    lw = int(210 * k)
    logo = logo.resize((lw, int(logo.height * lw / logo.width)), Image.LANCZOS)
    margin = int(64 * k)
    img.alpha_composite(logo, (margin, int(56 * k)))

    if fmt == '1:1':
        text_w, top, text_bottom = W - 2 * margin, int(175 * k), int((500 if layout == 'szene' else 530) * k)
        panel_box = (0, int(560 * k), int(W - 70 * k), H)
    else:
        text_w, top, text_bottom = int(W * .46), int(250 * k), int(H - 120 * k)
        panel_box = (int(W * .52), int(120 * k), W, H)

    # Rubrik-Pille
    y = top
    if rubrik.strip():
        rf = font('SemiBold', int(26 * k))
        tw = d.textlength(rubrik, font=rf)
        ph, pw = int(46 * k), int(tw + 44 * k)
        d.rounded_rectangle([margin, y, margin + pw, y + ph], radius=ph // 2, fill=(232, 240, 252, 255))
        d.text((margin + 22 * k, y + ph / 2), rubrik, font=rf, fill=(0x17, 0x2c, 0x52, 255), anchor='lm')
        y += ph + int(26 * k)

    # Überschrift und Unterzeile: größte Schrift, die passt
    space = text_bottom - y
    for hpx in range(84, 40, -4):
        hf, sf = font('Bold', int(hpx * k)), font('Regular', int(max(24, hpx * .38) * k))
        hl = wrap(title, hf, text_w)
        sl = wrap(subtitle, sf, text_w) if subtitle.strip() else []
        hh = len(hl) * hf.size * 1.1
        sh = len(sl) * sf.size * 1.4
        gap = int(24 * k) if sl else 0
        if hh + gap + sh <= space and len(hl) <= 4:
            break
    for line in hl:
        d.text((margin, y), line, font=hf, fill=WHITE)
        y += hf.size * 1.1
    y += gap
    for line in sl:
        d.text((margin, y), line, font=sf, fill=SUB)
        y += sf.size * 1.4

    if layout == 'szene':
        if person is not None:
            scene = person.crop(person.getbbox() or (0, 0, person.width, person.height))
            sh_ = int(H * (.82 if fmt == '16:9' else .54))
            scene = scene.resize((int(scene.width * sh_ / scene.height), sh_), Image.LANCZOS)
            if scene.width > W * .62:  # sehr breite Szenen begrenzen
                sw = int(W * .62)
                scene = scene.resize((sw, int(scene.height * sw / scene.width)), Image.LANCZOS)
            # weicher Lichtschein hinter der Person
            glow = Image.new('L', (W, H), 0)
            gx0 = W - scene.width * .75
            ImageDraw.Draw(glow).ellipse([gx0 - scene.width * .35, H - scene.height * 1.05,
                                          gx0 + scene.width * .45, H - scene.height * .2], fill=70)
            glow = glow.filter(ImageFilter.GaussianBlur(H * .08))
            img.alpha_composite(Image.merge('RGBA', [Image.new('L', (W, H), v) for v in (120, 160, 230)] + [glow]))
            img.alpha_composite(scene, (W - scene.width, H - scene.height))
    else:
        x0, y0, x1, y1 = panel_box
        radius = int(70 * k)
        panel, mask = speaker_panel(x1 - x0, y1 - y0, person, radius,
                                    *((1.0, .52) if fmt == '1:1' else (.92, .44)))
        if fmt == '16:9':  # links ebenfalls abgerundet
            mask = Image.new('L', panel.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, panel.width + radius, panel.height + radius],
                                                   radius=radius, fill=255)
        img.paste(panel, (x0, y0), mask)

    if fmt == '1:1':
        wave = (int(40 * k), int(H - 230 * k), int(W * .22), int(130 * k))
    else:
        wave = (margin, int(H - 250 * k), int(W * .40), int(150 * k))
    if static_wave:
        img.alpha_composite(soundwave(wave[2], wave[3]), (wave[0], wave[1]))
    img.convert('RGB').save(out, quality=95)
    return {'wave': wave}
