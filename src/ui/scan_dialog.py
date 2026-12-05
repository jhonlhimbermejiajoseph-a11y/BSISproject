"""Camera scanner for resident ID cards: a big preview with a guide box, and a box that follows the QR code."""
import tkinter as tk

from PIL import Image, ImageDraw, ImageTk

from src.ui import theme as T

VIEW_W, VIEW_H = 720, 540          # size of the camera picture on screen
GUIDE = 0.62                       # the guide box is this fraction of the picture height
TICK_MS = 30                       # screen refresh
DETECT_EVERY = 2                   # look for the QR on every 2nd picture (keeps the preview smooth)


def _make_detector():
    """Use the strong detector in src/qr_detect.py if it is there, otherwise OpenCV's own reader."""
    try:
        from src.qr_detect import QRDetector
        return QRDetector().detect
    except Exception:
        pass
    import cv2
    reader = cv2.QRCodeDetector()

    def detect(frame):
        try:
            text, pts, _ = reader.detectAndDecode(frame)
        except cv2.error:
            return "", None
        return text or "", (pts.reshape(-1, 2) if pts is not None and len(pts) else None)
    return detect


def _prepare_camera():
    import cv2
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        return None
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
    except Exception:
        pass
    return cap


def draw_guide(img, found=False, corners=None):
    """Darken everything outside a square guide box, draw bright corners, and outline the QR if it is seen."""
    w, h = img.size
    side = int(h * GUIDE)
    x0, y0 = (w - side) // 2, (h - side) // 2
    x1, y1 = x0 + side, y0 + side
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 120))
    ImageDraw.Draw(shade).rectangle((x0, y0, x1, y1), fill=(0, 0, 0, 0))     # clear window in the middle
    out = Image.alpha_composite(img.convert("RGBA"), shade)
    d = ImageDraw.Draw(out)
    colour = (0, 210, 106, 255) if found else (255, 255, 255, 255)
    arm = side // 6
    for (cx, cy, sx, sy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.line((cx, cy, cx + sx * arm, cy), fill=colour, width=6)
        d.line((cx, cy, cx, cy + sy * arm), fill=colour, width=6)
    if corners is not None:
        pts = [(float(x), float(y)) for x, y in corners]
        d.line(pts + [pts[0]], fill=(0, 210, 106, 255), width=4)
    return out.convert("RGB")


class ScanDialog(tk.Toplevel):
    def __init__(self, parent, on_code):
        super().__init__(parent)
        self.on_code = on_code
        self.title("Scan resident ID")
        self.configure(bg=T.BG)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.cap = None
        self.running = False
        self.count = 0
        self.last = ("", None)
        self.tkimg = None
        self.protocol("WM_DELETE_WINDOW", self.close)

        box = T.card(self)
        box.pack(padx=20, pady=20)
        T.label(box, "Scan resident ID", 16, True, bg=T.CARD).pack(anchor="w", padx=22, pady=(18, 2))
        T.label(box, "Put the QR code of the ID card inside the corners.", 10, color=T.MUTED,
                bg=T.CARD).pack(anchor="w", padx=22)
        self.view = tk.Label(box, bg="#05090b", width=VIEW_W, height=VIEW_H, text="Starting camera...",
                             fg=T.MUTED, font=T.FONT, compound="center")
        self.view.config(width=VIEW_W // 8, height=VIEW_H // 16)
        self.view.pack(padx=22, pady=14)
        self.status = T.label(box, "Looking for a QR code...", 10, color=T.MUTED, bg=T.CARD)
        self.status.pack()
        T.button(box, "Cancel", self.close, "ghost").pack(pady=(10, 18))

        try:
            self.detect = _make_detector()
            self.cap = _prepare_camera()
        except ImportError:
            self.cap = None
        if self.cap is None:
            self.view.config(text="No camera found.\nType the ID instead.", image="")
            self.status.config(text="")
        else:
            self.running = True
            self.grab_set()
            self.tick()

    def tick(self):
        if not self.running:
            return
        import cv2
        ok, frame = self.cap.read()
        if ok:
            self.count += 1
            if self.count % DETECT_EVERY == 0:
                self.last = self.detect(frame)
            text, pts = self.last
            h, w = frame.shape[:2]
            img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            scale = min(VIEW_W / w, VIEW_H / h)
            img = img.resize((int(w * scale), int(h * scale)), Image.BILINEAR)
            corners = None if pts is None else [(x * scale, y * scale) for x, y in pts]
            img = draw_guide(img, found=bool(text) or corners is not None, corners=corners)
            self.tkimg = ImageTk.PhotoImage(img)
            self.view.config(image=self.tkimg, text="", width=img.size[0], height=img.size[1])
            if text:
                self.status.config(text="Code found!", fg=T.GREEN)
                self.running = False
                self.after(250, lambda code=text.strip(): self.done(code))
                return
            self.status.config(text="QR seen. Hold still..." if pts is not None
                               else "Looking for a QR code...", fg=T.MUTED)
        self.after(TICK_MS, self.tick)

    def done(self, code):
        self.close()
        self.on_code(code)

    def close(self):
        self.running = False
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        try:
            self.destroy()
        except tk.TclError:
            pass


def open_scanner(parent, on_code):
    """Open the camera scanner. on_code(text) is called once with the text of the QR code."""
    ScanDialog(parent, on_code)