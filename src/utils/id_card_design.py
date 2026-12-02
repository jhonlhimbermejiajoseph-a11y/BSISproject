"""Draws a resident ID card (with the resident's face) as a PNG. Needs Pillow; the QR needs `qrcode`."""
import os
from datetime import date

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1012, 638                     # credit-card (CR80) ratio
GREEN = (0, 170, 90)
DARK = (15, 21, 25)
INK = (30, 40, 46)
MUTED = (110, 124, 132)
PAPER = (250, 252, 251)

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PHOTO_DIR = os.path.join(ROOT, "assets", "photos")
CARD_DIR = os.path.join(ROOT, "id_cards")

_FONTS = {
    False: ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    True: ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
}


def font(size, bold=False):
    for name in _FONTS[bold]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def photo_path(resident):
    return os.path.join(PHOTO_DIR, f"{resident['scanned_id']}.jpg")


def save_photo(resident, image):
    """Save a PIL image as the resident's portrait (cropped to 4:5)."""
    os.makedirs(PHOTO_DIR, exist_ok=True)
    img = ImageOps.fit(image.convert("RGB"), (480, 600), Image.LANCZOS, centering=(0.5, 0.4))
    img.save(photo_path(resident), quality=92)
    return photo_path(resident)


def _qr(text, size):
    try:
        import qrcode
    except ImportError:
        return None
    img = qrcode.make(text).convert("RGB")
    return img.resize((size, size), Image.NEAREST)


def _rounded(img, radius):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, img.size[0], img.size[1]), radius, fill=255)
    img.putalpha(mask)
    return img


def _fit_text(draw, text, max_w, size, bold=True):
    while size > 16 and draw.textlength(text, font=font(size, bold)) > max_w:
        size -= 2
    return font(size, bold)


def render_card(resident, barangay, logo_path=None, photo=None):
    """Return the finished card as a PIL image. `photo` is a PIL image or None (shows a placeholder)."""
    card = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(card)

    # header band
    d.rectangle((0, 0, W, 128), fill=DARK)
    d.rectangle((0, 128, W, 138), fill=GREEN)
    x = 36
    if logo_path and os.path.exists(logo_path):
        try:
            logo = Image.open(logo_path).convert("RGBA")
            logo.thumbnail((88, 88), Image.LANCZOS)
            card.paste(logo, (36, 20 + (88 - logo.size[1]) // 2), logo)
            x = 144
        except Exception:
            pass
    d.text((x, 26), barangay.upper(), font=_fit_text(d, barangay.upper(), W - x - 36, 38), fill="white")
    d.text((x, 76), "RESIDENT IDENTIFICATION CARD", font=font(22), fill=(0, 210, 106))

    # portrait
    px, py, pw, ph = 40, 170, 270, 338
    if photo is not None:
        face = ImageOps.fit(photo.convert("RGB"), (pw, ph), Image.LANCZOS, centering=(0.5, 0.4))
    else:
        face = Image.new("RGB", (pw, ph), (226, 232, 235))
        fd = ImageDraw.Draw(face)
        fd.ellipse((pw / 2 - 52, 70, pw / 2 + 52, 174), fill=(178, 190, 196))
        fd.ellipse((pw / 2 - 100, 196, pw / 2 + 100, 400), fill=(178, 190, 196))
        fd.text((pw / 2, ph - 26), "NO PHOTO", font=font(18, True), fill=MUTED, anchor="mm")
    face = _rounded(face.convert("RGBA"), 22)
    d.rounded_rectangle((px - 5, py - 5, px + pw + 5, py + ph + 5), 26, fill=GREEN)
    card.paste(face, (px, py), face)

    # details
    tx = 350
    d.text((tx, 168), resident["full_name"], font=_fit_text(d, resident["full_name"], W - tx - 40, 46), fill=INK)
    rows = [("RESIDENT ID", resident["scanned_id"]),
            ("CATEGORY", resident["category"]),
            ("ADDRESS", resident["address"] or "-")]
    y = 238
    for label, value in rows:
        d.text((tx, y), label, font=font(17, True), fill=MUTED)
        d.text((tx, y + 22), value, font=_fit_text(d, value, 380, 30), fill=INK)
        y += 78

    # QR
    qr = _qr(resident["scanned_id"], 190)
    if qr is not None:
        card.paste(qr, (W - 190 - 40, H - 190 - 70))
    # footer
    d.rectangle((0, H - 46, W, H), fill=DARK)
    d.text((40, H - 24), f"Issued {date.today():%b %d, %Y}", font=font(18), fill=(200, 210, 215), anchor="lm")
    d.text((W - 40, H - 24), "Scan the QR at the health center", font=font(18), fill=(0, 210, 106), anchor="rm")
    return card


def create_card(resident, barangay, logo_path=None):
    """Render with the saved portrait (if any), save to id_cards/, return (path, PIL image)."""
    photo = None
    if os.path.exists(photo_path(resident)):
        photo = Image.open(photo_path(resident))
    img = render_card(resident, barangay, logo_path, photo)
    os.makedirs(CARD_DIR, exist_ok=True)
    path = os.path.join(CARD_DIR, f"{resident['scanned_id']}.png")
    img.save(path)
    return path, img


def open_file(path):
    if hasattr(os, "startfile"):
        os.startfile(path)                     # Windows: opens in the default viewer so you can print
    else:
        import subprocess
        subprocess.Popen(["open" if os.uname().sysname == "Darwin" else "xdg-open", path])