"""مولّد صور الكابتشا (كود عشوائي أو معادلة حسابية) بتصميم داكن وذهبي أنيق.

- كل صورة تُولَّد عشوائياً: ألوان، ميلان الحروف، تموّج، خطوط وتشويش.
- الصورة تحتوي رموزاً لاتينية وأرقاماً فقط (لا نص عربي داخل الصورة)،
  والتعليمات تُكتب في كابشن الرسالة.
- يعمل بـ Pillow فقط، والخط مرفق داخل المشروع: assets/fonts/DejaVuSans-Bold.ttf
"""
from __future__ import annotations

import io
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

WIDTH, HEIGHT = 900, 420

# أحرف واضحة بلا لبس (بدون 0/O و1/I/L و5/S و2/Z)
CODE_ALPHABET = "ABCDEFGHJKMNPQRTUVWXY346789"
CODE_LENGTH = 5

_FONT_CANDIDATES = [
    Path(__file__).resolve().parents[1] / "assets" / "fonts" / "DejaVuSans-Bold.ttf",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
]
_font_cache: dict[int, ImageFont.FreeTypeFont] = {}

GOLD = (245, 197, 66)
GOLD_SOFT = (214, 166, 52)
TEXT_COLORS = [
    (255, 224, 130), (255, 255, 255), (125, 226, 255),
    (255, 170, 120), (176, 255, 186), (255, 143, 189),
]


def _font(size: int):
    if size in _font_cache:
        return _font_cache[size]
    font = None
    for path in _FONT_CANDIDATES:
        try:
            if path.exists():
                font = ImageFont.truetype(str(path), size)
                break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default(size=size)
    _font_cache[size] = font
    return font


def generate_code() -> str:
    return "".join(random.choices(CODE_ALPHABET, k=CODE_LENGTH))


def generate_math() -> tuple[str, str]:
    """يعيد (نص المعادلة، الجواب)."""
    op = random.choice(["+", "-", "x"])
    if op == "+":
        a, b = random.randint(3, 40), random.randint(2, 30)
        return f"{a} + {b} = ?", str(a + b)
    if op == "-":
        a = random.randint(12, 60)
        b = random.randint(2, a - 3)
        return f"{a} - {b} = ?", str(a - b)
    a, b = random.randint(2, 9), random.randint(2, 9)
    return f"{a} \u00d7 {b} = ?", str(a * b)


def _background() -> Image.Image:
    top = (10, 14, 32)
    bottom = (27, 16, 52)
    img = Image.new("RGB", (WIDTH, HEIGHT), top)
    px = ImageDraw.Draw(img)
    for y in range(HEIGHT):
        t = y / HEIGHT
        px.line([(0, y), (WIDTH, y)], fill=tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)))
    glow = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([WIDTH * 0.15, HEIGHT * 0.1, WIDTH * 0.85, HEIGHT * 0.95], fill=(70, 52, 14))
    gd.ellipse([-120, -120, 320, 260], fill=(26, 40, 96))
    gd.ellipse([WIDTH - 340, HEIGHT - 220, WIDTH + 120, HEIGHT + 120], fill=(70, 22, 92))
    glow = glow.filter(ImageFilter.GaussianBlur(70))
    return Image.blend(img, glow, 0.65)


def _noise_layer() -> Image.Image:
    layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(6):
        pts = []
        x = random.randint(-20, 120)
        y0 = random.randint(60, HEIGHT - 60)
        amp = random.randint(10, 46)
        freq = random.uniform(0.008, 0.02)
        phase = random.uniform(0, 6.28)
        while x < WIDTH + 20:
            pts.append((x, y0 + math.sin(x * freq + phase) * amp))
            x += 14
        color = random.choice(TEXT_COLORS) + (random.randint(55, 105),)
        d.line(pts, fill=color, width=random.randint(2, 4))
    for _ in range(260):
        x, y = random.randint(0, WIDTH), random.randint(0, HEIGHT)
        r = random.randint(1, 3)
        d.ellipse([x, y, x + r, y + r], fill=random.choice(TEXT_COLORS) + (random.randint(50, 130),))
    return layer


def _draw_chars(tokens: list[str], font_size: int, char_gap: int, token_gap: int) -> Image.Image:
    """يرسم الرموز؛ المسافة داخل الكلمة/الرقم أصغر من المسافة بين الكلمات."""
    layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    font = _font(font_size)
    items = []  # (tile, gap_after)
    for t_index, token in enumerate(tokens):
        for c_index, ch in enumerate(token):
            tile = Image.new("RGBA", (font_size * 2, font_size * 2), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            td.text((font_size // 2, font_size // 3), ch, font=font,
                    fill=random.choice(TEXT_COLORS) + (255,),
                    stroke_width=2, stroke_fill=(0, 0, 0, 170))
            tile = tile.rotate(random.uniform(-15, 15), resample=Image.BICUBIC)
            tile = tile.crop(tile.getbbox() or (0, 0, font_size, font_size))
            last_in_token = c_index == len(token) - 1
            items.append((tile, token_gap if last_in_token else char_gap))
    total = sum(t.width + g for t, g in items) - items[-1][1]
    x = (WIDTH - total) // 2
    for tile, gap in items:
        y = (HEIGHT - tile.height) // 2 + random.randint(-12, 12)
        layer.alpha_composite(tile, (max(0, x), max(0, y)))
        x += tile.width + gap
    return layer


def _wave(layer: Image.Image) -> Image.Image:
    out = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    amp = random.uniform(6, 11)
    freq = random.uniform(0.012, 0.022)
    phase = random.uniform(0, 6.28)
    step = 3
    for x in range(0, layer.width, step):
        strip = layer.crop((x, 0, min(x + step, layer.width), layer.height))
        out.paste(strip, (x, int(math.sin(x * freq + phase) * amp)), strip)
    return out


def _frame(img: Image.Image, label: str) -> Image.Image:
    d = ImageDraw.Draw(img, "RGBA")
    d.rounded_rectangle([14, 14, WIDTH - 14, HEIGHT - 14], radius=34, outline=GOLD + (230,), width=3)
    d.rounded_rectangle([26, 26, WIDTH - 26, HEIGHT - 26], radius=26, outline=GOLD_SOFT + (80,), width=1)
    small = _font(22)
    d.text((54, 42), "SECURITY CHECK", font=small, fill=GOLD + (255,))
    w = d.textlength(label, font=small)
    d.text((WIDTH - 54 - w, HEIGHT - 66), label, font=small, fill=(200, 200, 215, 200))
    d.ellipse([WIDTH - 78, 44, WIDTH - 54, 68], fill=(80, 220, 130, 255))
    return img


def render_captcha(kind: str, display: str) -> bytes:
    """يرسم الصورة ويعيدها كبايتات PNG. kind: 'code' | 'math'."""
    base = _background().convert("RGBA")
    base.alpha_composite(_noise_layer())
    if kind == "math":
        text_layer = _draw_chars(display.split(" "), 96, 2, 34)
    else:
        text_layer = _draw_chars(list(display), 112, 22, 22)
    text_layer = _wave(text_layer)
    base.alpha_composite(text_layer.filter(ImageFilter.GaussianBlur(0.6)))
    # خطوط فوق النص لصعوبة القراءة الآلية
    over = Image.new("RGBA", base.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(over)
    for _ in range(4):
        y1, y2 = random.randint(100, HEIGHT - 100), random.randint(100, HEIGHT - 100)
        od.line([(random.randint(40, 200), y1), (random.randint(WIDTH - 200, WIDTH - 40), y2)],
                fill=random.choice(TEXT_COLORS) + (110,), width=random.randint(2, 3))
    base.alpha_composite(over)
    label = "Type the code" if kind == "code" else "Solve the equation"
    out = _frame(base.convert("RGB"), label)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
