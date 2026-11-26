"""Open Graph share image (1200x630) with the question and current result bars, drawn with Pillow."""
import io
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
BG, CARD, BORDER = "#FFF8F1", "#FFFFFF", "#F1E4D6"
INK, MUTED, ACCENT, ACCENT_LIGHT = "#1C1917", "#6B5E54", "#F26B1D", "#FFF0E3"

FONT_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"
LATIN_BOLD = [FONT_DIR / "SpaceGrotesk-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
LATIN_REG = [FONT_DIR / "Inter-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
DEVANAGARI = [FONT_DIR / "NotoSansDevanagari-Bold.ttf",
              "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
              "C:/Windows/Fonts/NirmalaB.ttf", "C:/Windows/Fonts/Nirmala.ttc"]
NON_LATIN = re.compile(r"[^\x00-\u024F\u2000-\u206F]")


@lru_cache(maxsize=32)
def _font(kind, size):
    paths = {"bold": LATIN_BOLD, "reg": LATIN_REG, "deva": DEVANAGARI}[kind]
    for p in paths:
        try:
            return ImageFont.truetype(str(p), size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def font_for(text, size, bold=True):
    if NON_LATIN.search(text or ""):
        return _font("deva", size)
    return _font("bold" if bold else "reg", size)


def _wrap(draw, text, font, width, max_lines):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,") + "…"
    return lines


def render_og_image(poll, rows, total):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((40, 40, W - 40, H - 40), radius=28, fill=CARD, outline=BORDER, width=2)

    d.text((80, 72), "Chaupaal", font=_font("bold", 40), fill=ACCENT)
    topic = poll.topic.name
    tf = font_for(topic, 24, bold=False)
    tw = d.textlength(topic, font=tf)
    d.rounded_rectangle((W - 80 - tw - 36, 74, W - 80, 118), radius=22, fill=ACCENT_LIGHT)
    d.text((W - 80 - tw - 18, 82), topic, font=tf, fill=ACCENT)

    n = len(rows)
    q_size = 46 if n <= 2 else 40
    qf = font_for(poll.question, q_size)
    y = 150
    for line in _wrap(d, poll.question, qf, W - 160, 2 if n > 2 else 3):
        d.text((80, y), line, font=qf, fill=INK)
        y += int(q_size * 1.25)

    y += 18
    bar_h = 56 if n <= 2 else 46
    gap = 16 if n <= 3 else 12
    for r in rows:
        x0, x1 = 80, W - 80
        col, tint = OPT[r["n"] % 4], OPT_TINT[r["n"] % 4]
        d.rounded_rectangle((x0, y, x1, y + bar_h), radius=14, fill="#F5F5F4")
        if r["pct"]:
            fill_w = max(28, int((x1 - x0) * r["pct"] / 100))
            d.rounded_rectangle((x0, y, x0 + fill_w, y + bar_h), radius=14, fill=tint)
        of = font_for(r["option"].text, 26)
        d.text((x0 + 22, y + bar_h / 2), r["option"].text[:48], font=of, fill=INK, anchor="lm")
        pf = _font("bold", 28)
        d.text((x1 - 22, y + bar_h / 2), f"{r['pct']}%", font=pf, fill=col, anchor="rm")
        y += bar_h + gap

    foot = f"{total:,} logon ne raay di  ·  Aap bhi apni raay dein"
    d.text((80, H - 78), foot, font=_font("reg", 24), fill=MUTED, anchor="lm")

    return _png(img)


OPT = ["#16A34A", "#2563EB", "#EA580C", "#7C3AED"]
OPT_TINT = ["#BBF7D0", "#BFDBFE", "#FED7AA", "#DDD6FE"]
NIGHT = "#2B1A10"


def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render_story_image(poll, rows, total):
    """Vertical 1080x1920 card for Instagram stories / WhatsApp status."""
    SW, SH = 1080, 1920
    img = Image.new("RGB", (SW, SH), NIGHT)
    d = ImageDraw.Draw(img)

    # top: logo + topic
    d.rounded_rectangle((80, 120, 152, 192), radius=18, fill=ACCENT)
    for y0, w, c in ((136, 40, "#FFFFFF"), (154, 26, "#C7D2FE"), (172, 34, "#FFFFFF")):
        d.rounded_rectangle((96, y0, 96 + w, y0 + 8), radius=4, fill=c)
    d.text((172, 156), "Chaupaal", font=_font("bold", 56), fill="#FFFFFF", anchor="lm")
    topic = poll.topic.name.upper()
    tf = _font("bold", 30)
    d.text((SW - 80, 156), topic, font=tf, fill="#FDBA74", anchor="rm")

    d.text((80, 330), "AAPKI RAAY KYA HAI?", font=_font("bold", 34), fill="#FCD34D")
    qf = font_for(poll.question, 76)
    y = 400
    for line in _wrap(d, poll.question, qf, SW - 160, 5):
        d.text((80, y), line, font=qf, fill="#FFFFFF")
        y += 92

    # results card
    y = max(y + 60, 900)
    card_h = 110 + len(rows) * 150
    d.rounded_rectangle((60, y, SW - 60, y + card_h), radius=40, fill="#FFFFFF")
    yy = y + 70
    for r in rows:
        col = OPT[r["n"] % 4]
        of = font_for(r["option"].text, 40)
        d.text((110, yy), r["option"].text[:28], font=of, fill=INK, anchor="lm")
        d.text((SW - 110, yy), f"{r['pct']}%", font=_font("bold", 52), fill=col, anchor="rm")
        bar_y = yy + 40
        d.rounded_rectangle((110, bar_y, SW - 110, bar_y + 26), radius=13, fill="#F5F5F4")
        if r["pct"]:
            w = max(26, int((SW - 220) * r["pct"] / 100))
            d.rounded_rectangle((110, bar_y, 110 + w, bar_y + 26), radius=13, fill=col)
        yy += 150

    d.text((SW / 2, SH - 250), f"{total:,} logon ne raay di", font=_font("bold", 44), fill="#FFFFFF", anchor="mm")
    d.rounded_rectangle((SW / 2 - 330, SH - 190, SW / 2 + 330, SH - 100), radius=45, fill="#FFFFFF")
    d.text((SW / 2, SH - 145), "Link pe tap karke raay dein", font=_font("bold", 38), fill=NIGHT, anchor="mm")
    return _png(img)
