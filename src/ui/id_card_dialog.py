"""ID card maker: step 1 take a photo (face frame), step 2 show the finished card."""
import os
import tkinter as tk
from tkinter import filedialog, messagebox

from PIL import Image, ImageOps, ImageTk

from src.ui import theme as T
from src.utils import id_card_design as design

PW, PH = 300, 375            # preview size (4:5 portrait)


class IdCardDialog(tk.Toplevel):
    def __init__(self, parent, resident):
        super().__init__(parent, bg=T.BG)
        self.resident = resident
        self.title("Create ID card")
        self.resizable(False, False)
        self.cap = None
        self.frame_img = None          # last camera frame (PIL)
        self.photo = None              # chosen portrait (PIL)
        self.tkimg = None
        self.running = False
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._open_camera()
        self.show_capture()
        self.transient(parent.winfo_toplevel())
        self.grab_set()

    # ---------- helpers ----------
    def _clear(self):
        for w in self.winfo_children():
            w.destroy()

    def _open_camera(self):
        try:
            import cv2
            cap = cv2.VideoCapture(0)
            if cap.isOpened():
                self.cap = cap
        except ImportError:
            self.cap = None

    def close(self):
        self.running = False
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.destroy()

    # ---------- step 1: photo ----------
    def show_capture(self):
        self._clear()
        r = self.resident
        body = tk.Frame(self, bg=T.BG)
        body.pack(padx=28, pady=22)
        T.label(body, "Take a photo", 16, True).pack(anchor="w")
        T.label(body, f"{r['full_name']}  •  {r['scanned_id']}", 10, color=T.MUTED).pack(anchor="w", pady=(2, 12))

        self.canvas = tk.Canvas(body, width=PW, height=PH, bg="#0a0f12", highlightthickness=1,
                                highlightbackground=T.BORDER)
        self.canvas.pack()
        self.hint = T.label(body, "", 9, color=T.MUTED)
        self.hint.pack(pady=(8, 10))

        row = tk.Frame(body, bg=T.BG)
        row.pack()
        self.shoot_btn = T.button(row, "Take photo", self.shoot)
        self.shoot_btn.pack(side="left", padx=4)
        T.button(row, "Choose file", self.choose_file, "ghost").pack(side="left", padx=4)
        self.next_btn = T.button(row, "Create ID card", self.make)
        self.next_btn.pack(side="left", padx=4)
        T.button(body, "Skip photo", self.skip, "ghost").pack(pady=(10, 0))

        saved = design.photo_path(r)
        if os.path.exists(saved):                         # reuse the portrait taken before
            self.photo = Image.open(saved)
        if self.photo is not None:
            self._show_still()
        elif self.cap is not None:
            self.running = True
            self._tick()
        else:
            self._guide_only("No camera found.\nUse Choose file to pick a photo.")
        self._sync()

    def _sync(self):
        have = self.photo is not None
        live = self.running
        self.shoot_btn.config(text="Take photo" if live else "Retake",
                              state="normal" if (live or self.cap is not None) else "disabled",
                              command=self.shoot if live else self.retake)
        self.hint.config(text=("Line up the face inside the frame, then press Take photo." if live
                               else "Photo ready. Press Create ID card." if have
                               else "Pick a photo from your computer."))
        self.next_btn.config(state="normal" if have else "disabled")

    def _draw_guide(self):
        c = self.canvas
        c.delete("guide")
        pad = 26
        c.create_rectangle(pad, pad, PW - pad, PH - pad, outline=T.GREEN, width=2, dash=(8, 6), tags="guide")
        c.create_oval(PW / 2 - 78, 62, PW / 2 + 78, 240, outline=T.GREEN, width=2, tags="guide")
        c.create_text(PW / 2, PH - 12, text="PLACE FACE HERE", fill=T.GREEN, font=("Segoe UI", 8, "bold"),
                      tags="guide")

    def _guide_only(self, text):
        self.canvas.delete("all")
        self._draw_guide()
        self.canvas.create_text(PW / 2, PH / 2 + 60, text=text, fill=T.MUTED, font=("Segoe UI", 10),
                                justify="center", tags="msg")

    def _put(self, img):
        self.tkimg = ImageTk.PhotoImage(ImageOps.fit(img.convert("RGB"), (PW, PH), Image.LANCZOS,
                                                      centering=(0.5, 0.4)))
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, image=self.tkimg, anchor="nw")

    def _tick(self):
        if not self.running or self.cap is None:
            return
        import cv2
        ok, frame = self.cap.read()
        if ok:
            frame = cv2.flip(frame, 1)                       # mirror, like a selfie
            self.frame_img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            self._put(self.frame_img)
            self._draw_guide()
        self.after(30, self._tick)

    def _show_still(self):
        self._put(self.photo)

    def shoot(self):
        if self.frame_img is None:
            return
        self.running = False
        self.photo = self.frame_img.copy()
        self._show_still()
        self._sync()

    def retake(self):
        self.photo = None
        if self.cap is None:
            self._guide_only("No camera found.\nUse Choose file to pick a photo.")
        else:
            self.running = True
            self._tick()
        self._sync()

    def choose_file(self):
        path = filedialog.askopenfilename(parent=self, title="Choose a photo",
                                          filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp")])
        if not path:
            return
        try:
            self.photo = Image.open(path)
            self.photo.load()
        except Exception:
            messagebox.showerror("Photo", "That file could not be opened as an image.", parent=self)
            return
        self.running = False
        self._show_still()
        self._sync()

    def skip(self):
        self.photo = None
        self.make(save=False)

    # ---------- step 2: the card ----------
    def make(self, save=True):
        r = self.resident
        if save and self.photo is not None:
            design.save_photo(r, self.photo)
        self.running = False
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        path, img = design.create_card(r, T.BARANGAY_NAME, T.logo_path())
        self.path = path
        self._clear()
        body = tk.Frame(self, bg=T.BG)
        body.pack(padx=28, pady=22)
        T.label(body, "ID card ready", 16, True).pack(anchor="w")
        T.label(body, f"Saved to {path}", 9, color=T.MUTED).pack(anchor="w", pady=(2, 12))
        shown = img.resize((640, round(640 * img.size[1] / img.size[0])), Image.LANCZOS)
        self.tkimg = ImageTk.PhotoImage(shown)
        tk.Label(body, image=self.tkimg, bg=T.BG, highlightthickness=1, highlightbackground=T.BORDER).pack()
        row = tk.Frame(body, bg=T.BG)
        row.pack(pady=(14, 0))
        T.button(row, "Print / Open", lambda: design.open_file(path)).pack(side="left", padx=4)
        T.button(row, "Retake photo", self.show_capture, "ghost").pack(side="left", padx=4)
        T.button(row, "Close", self.close, "ghost").pack(side="left", padx=4)
        if self.photo is None and not os.path.exists(design.photo_path(r)):
            self.cap = None