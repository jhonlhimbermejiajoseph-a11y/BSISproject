import tkinter as tk
from tkinter import messagebox, ttk

from src.dsa.bst import BST
from src.dsa.hash_table import HashTable
from src.dsa.stack import Stack
from src.ui import theme as T
from src.ui.catalog_view import ID_HINT, STATUS_COLOR, stock_status, walk_in_resident
from src.ui.inventory_view import load_medicine_photo
from src.ui.scan_dialog import open_scanner
from src.utils import auth, database as db, prescription, receipt, subsidy
from src.utils.scanner import bind_scanner

CARD_W, CARD_H = 168, 212
PIC_W, PIC_H = CARD_W - 20, 96


class CheckupView(tk.Frame):
    """The doctor's screen: pick the resident, click medicine pictures, print a slip with a QR code."""

    def __init__(self, parent):
        super().__init__(parent, bg=T.BG)
        self.residents = HashTable()     # scanned ID -> resident
        self.medicines = HashTable()     # SKU -> medicine
        self.items = []                  # [{"sku", "name", "qty"}]
        self.history = Stack()           # LIFO: every add / remove is pushed, Undo pops the newest
        self.meds = []
        self.stock = {}
        self.cards = []
        self.photos = {}                 # keeps the pictures alive (Tk drops unreferenced images)
        self.cols = 3
        self.recent = []
        self.recent_tree = None
        self._build()
        self.bind_all("<MouseWheel>", self.on_wheel)
        self.refresh()

    def destroy(self):
        try:
            self.unbind_all("<MouseWheel>")
        except tk.TclError:
            pass
        super().destroy()

    # ---------- layout ----------
    def _build(self):
        T.header(self, "Check-up",
                 "Click the medicines, then save. Choose Regular price or With discount, and print the slip with its QR code.").pack(
            fill="x", padx=28, pady=(22, 12))
        body = tk.Frame(self, bg=T.BG)
        body.pack(fill="both", expand=True, padx=28, pady=(0, 18))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=T.BG, width=330)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        left.pack_propagate(False)
        right = tk.Frame(body, bg=T.BG)
        right.grid(row=0, column=1, sticky="nsew")

        # left: the prescription being written
        c2 = T.card(left)
        c2.pack(fill="both", expand=True)
        T.label(c2, "Prescription", 11, True).pack(anchor="w", padx=16, pady=(14, 8))
        frame, self.item_tree = T.table(c2, [
            ("n", "#", 34), ("medicine", "Medicine", 140), ("qty", "Qty", 48), ("stock", "Stock", 64),
        ], height=6)
        frame.pack(fill="both", expand=True, padx=16)
        btns = tk.Frame(c2, bg=T.CARD)
        btns.pack(fill="x", padx=16, pady=(10, 0))
        T.button(btns, "Remove", self.remove_item, "ghost").pack(side="left")
        self.undo_btn = T.button(btns, "Undo", self.undo, "ghost")
        self.undo_btn.pack(side="left", padx=(8, 0))
        T.button(btns, "Save", self.save).pack(side="right")
        self.msg_label = T.label(c2, "", 9, color=T.MUTED, wraplength=290, justify="left")
        self.msg_label.pack(anchor="w", padx=16, pady=(8, 0))
        T.button(c2, "Recent slips", self.open_recent, "ghost").pack(fill="x", padx=16, pady=(8, 14))

        # right: medicine pictures
        bar = tk.Frame(right, bg=T.BG)
        bar.pack(fill="x", pady=(0, 10))
        T.label(bar, "Search", 9, color=T.MUTED).pack(side="left", padx=(0, 8))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *a: self.render_cards())
        search = T.entry(bar, 22)
        search.config(textvariable=self.search_var)
        search.pack(side="left", ipady=5)
        T.label(bar, "Quantity", 9, color=T.MUTED).pack(side="left", padx=(16, 8))
        self.qty_entry = T.entry(bar, 6)
        self.qty_entry.pack(side="left", ipady=5)
        self.qty_entry.insert(0, "1")
        T.label(bar, "Click a medicine to add it.", 9, color=T.MUTED).pack(side="right")

        wrap = tk.Frame(right, bg=T.BG)
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=T.BG, highlightthickness=0)
        scroll = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = tk.Frame(self.canvas, bg=T.BG)
        self.window = self.canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.canvas.bind("<Configure>", self.on_resize)
        self.grid_frame.bind("<Configure>",
                             lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))

    def on_resize(self, event):
        self.canvas.itemconfigure(self.window, width=event.width)
        cols = max(1, event.width // (CARD_W + 12))
        if cols != self.cols:
            self.cols = cols
            self.layout()

    def on_wheel(self, event):
        try:
            self.canvas.yview_scroll(int(-event.delta / 120), "units")
        except tk.TclError:
            pass

    def layout(self):
        cols = max(1, self.cols)
        for i, card in enumerate(self.cards):
            card.grid(row=i // cols, column=i % cols, padx=(0, 12), pady=(0, 12), sticky="n")

    # ---------- data ----------
    def refresh(self):
        residents = db.get_residents()
        self.meds = db.get_medicines()
        self.name_tree = BST.build(self.meds, key=lambda m: m["name"].lower())   # Binary Search Tree
        self.stock = db.stock_by_sku()
        self.residents.clear()
        self.residents.load(residents, "scanned_id")
        self.medicines.clear()
        self.medicines.load(self.meds, "sku")
        self.photos.clear()
        self.render_cards()
        self.render_items()

    def _say(self, text, color=T.MUTED):
        self.msg_label.config(text=text, fg=color)

    # ---------- medicine pictures ----------
    def render_cards(self):
        for card in self.cards:
            card.destroy()
        self.cards = []
        text = self.search_var.get().strip().lower()
        if not text:
            shown = self.name_tree.in_order()                               # BST in-order = sorted by name
        else:
            shown = self.name_tree.starts_with(text)                        # BST prefix search
            if not shown:                                                   # fall back: name/SKU contains text
                shown = [m for m in self.name_tree.in_order()
                         if text in f"{m['sku']} {m['name']}".lower()]
        if not shown:
            empty = T.label(self.grid_frame, "No medicines match your search.", 11, color=T.MUTED)
            empty.grid(row=0, column=0, pady=30, sticky="w")
            self.cards.append(empty)
            return
        for m in shown:
            self.cards.append(self.make_card(m))
        self.layout()

    def make_card(self, m):
        stock = self.stock.get(m["sku"], 0)
        status = stock_status(stock, m["low_stock_level"])
        card = T.card(self.grid_frame, width=CARD_W, height=CARD_H)
        card.pack_propagate(False)

        pic = tk.Frame(card, bg=T.FIELD, width=PIC_W, height=PIC_H)
        pic.pack(padx=10, pady=(10, 6))
        pic.pack_propagate(False)
        if m["sku"] not in self.photos:
            self.photos[m["sku"]] = load_medicine_photo(m["sku"], (PIC_W, PIC_H))
        photo = self.photos[m["sku"]]
        if photo:
            tk.Label(pic, image=photo, bg=T.FIELD).place(relx=0.5, rely=0.5, anchor="center")
        else:
            tk.Label(pic, text="No picture", bg=T.FIELD, fg=T.MUTED, font=T.FONT).place(
                relx=0.5, rely=0.5, anchor="center")

        T.label(card, m["name"], 10, True, wraplength=CARD_W - 22, justify="left").pack(anchor="w", padx=12)
        T.label(card, f"PHP {m['unit_price']:,.2f} each", 9).pack(anchor="w", padx=12, pady=(2, 0))
        label = "Out of stock" if status == "Out of stock" else f"{status}  •  {stock}"
        T.label(card, label, 9, True, STATUS_COLOR[status]).pack(anchor="w", padx=12, pady=(4, 0))

        def bind_click(widget):                      # the whole card is clickable
            widget.bind("<Button-1>", lambda e, sku=m["sku"]: self.pick_medicine(sku))
            for child in widget.winfo_children():
                bind_click(child)
        card.configure(cursor="hand2")
        bind_click(card)
        return card

    def pick_medicine(self, sku):
        try:
            qty = int(self.qty_entry.get().strip())
        except ValueError:
            qty = 0
        if qty <= 0:
            self._say("Quantity must be a whole number above 0.", T.RED)
            return
        name = self.medicines.get(sku)["name"]
        for item in self.items:
            if item["sku"] == sku:                    # same medicine twice: add the quantities
                item["qty"] += qty
                break
        else:
            self.items.append({"sku": sku, "name": name, "qty": qty})
        self.history.push(("add", sku, name, qty))                # remember it for Undo
        self._say(f"Added {name} x {qty}.", T.GREEN)
        self.render_items()

    # ---------- prescription list ----------
    def render_items(self):
        n = len(self.history)
        self.undo_btn.config(text=f"Undo ({n})" if n else "Undo")
        stock = db.stock_by_sku()
        T.fill(self.item_tree, [
            (i, (i + 1, it["name"], it["qty"], stock.get(it["sku"], 0)), None)
            for i, it in enumerate(self.items)
        ])

    def remove_item(self):
        sel = self.item_tree.selection()
        if not sel:
            messagebox.showinfo("Select a medicine", "Click a medicine in the list first.")
            return
        index = int(sel[0])
        removed = self.items.pop(index)
        self.history.push(("remove", index, removed))             # remember it for Undo
        self.render_items()

    def undo(self):
        """Take back the most recent action (LIFO: the last thing done is undone first)."""
        action = self.history.pop()
        if action is None:
            self._say("Nothing to undo.", T.MUTED)
            return
        if action[0] == "add":
            _, sku, name, qty = action
            for item in self.items:
                if item["sku"] == sku:
                    item["qty"] -= qty
                    if item["qty"] <= 0:
                        self.items.remove(item)
                    break
            self._say(f"Undone: added {name} x {qty}.", T.YELLOW)
        else:
            _, index, item = action
            self.items.insert(min(index, len(self.items)), item)   # put it back where it was
            self._say(f"Undone: removed {item['name']}.", T.YELLOW)
        self.render_items()

    # ---------- save and print ----------
    def save(self):
        if not self.items:
            self._say("Click at least one medicine.", T.RED)
            return
        PrescribeDialog(self, self.items, self.stock, self.finish_save)

    def finish_save(self, resident):
        """The doctor chose Regular price or a resident: save the prescription and show the slip."""
        code = db.add_prescription(resident["id"], [(i["sku"], i["qty"]) for i in self.items],
                                   auth.current_user()["id"])
        rx = db.get_prescription(code)
        self.items = []
        self.history.clear()                                       # a saved prescription cannot be undone
        self.render_items()
        self.render_recent()
        self._say(f"Prescription {code} saved.", T.GREEN)
        self.slip(rx)

    def slip(self, rx):
        """Make the slip picture with the QR code and show it on screen."""
        try:
            path, has_qr = prescription.save_slip(rx)
            SlipDialog(self, rx, path, has_qr)
        except Exception as err:
            messagebox.showwarning(
                "Saved, but no slip",
                f"Prescription {rx['code']} was saved, but the slip could not be shown:\n{err}\n\n"
                "Try 'View' from Recent slips.")

    # ---------- recent slips (opens in its own window) ----------
    def open_recent(self):
        dlg = tk.Toplevel(self)
        dlg.title("Recent slips")
        dlg.configure(bg=T.BG)
        dlg.geometry("620x380")
        top = tk.Frame(dlg, bg=T.BG)
        top.pack(fill="x", padx=18, pady=(16, 8))
        T.label(top, "Recent prescriptions", 12, True).pack(side="left")
        T.button(top, "View slip", self.reprint, "ghost").pack(side="right")
        T.button(top, "Cancel selected", self.cancel_rx, "danger").pack(side="right", padx=8)
        frame, self.recent_tree = T.table(dlg, [
            ("code", "Code", 90), ("resident", "Resident", 170), ("items", "Items", 50),
            ("status", "Status", 90), ("time", "Created", 130),
        ], height=10)
        frame.pack(fill="both", expand=True, padx=18, pady=(0, 18))
        dlg.bind("<Destroy>", lambda e: setattr(self, "recent_tree", None) if e.widget is dlg else None)
        self.render_recent()

    def render_recent(self):
        if self.recent_tree is None:
            return
        self.recent = db.get_prescriptions()
        try:
            T.fill(self.recent_tree, [
                (i, (p["code"], p["resident_name"], p["item_count"], p["status"], p["created_at"]), None)
                for i, p in enumerate(self.recent)
            ])
        except tk.TclError:
            self.recent_tree = None

    def _selected_recent(self):
        sel = self.recent_tree.selection() if self.recent_tree else ()
        if not sel:
            messagebox.showinfo("Select a prescription", "Click a prescription in the list first.")
            return None
        return self.recent[int(sel[0])]

    def reprint(self):
        picked = self._selected_recent()
        if picked:
            self.slip(db.get_prescription(picked["code"]))

    def cancel_rx(self):
        picked = self._selected_recent()
        if not picked:
            return
        if picked["status"] != "Open":
            messagebox.showinfo("Cannot cancel", f"{picked['code']} is already {picked['status']}.")
            return
        if messagebox.askyesno("Cancel prescription", f"Cancel {picked['code']}? Its QR will stop working."):
            db.cancel_prescription(picked["id"])
            self.render_recent()


class SlipDialog(tk.Toplevel):
    """Shows the saved prescription slip (picture with the QR code and its code)."""

    def __init__(self, parent, rx, path, has_qr):
        super().__init__(parent)
        from PIL import Image, ImageTk
        self.path = path
        self.title(f"Prescription {rx['code']}")
        self.configure(bg=T.BG)
        self.resizable(False, False)

        image = Image.open(path)
        max_h = max(420, self.winfo_screenheight() - 300)
        if image.height > max_h:                          # fit the screen, keep the proportions
            scale = max_h / image.height
            image = image.resize((int(image.width * scale), max_h))
        self.photo = ImageTk.PhotoImage(image)            # keep a reference, or Tk drops the picture

        body = T.card(self)
        body.pack(padx=18, pady=18)
        T.label(body, f"Saved  •  Code {rx['code']}", 12, True, T.GREEN).pack(
            anchor="w", padx=18, pady=(14, 8))
        tk.Label(body, image=self.photo, bg="white", bd=0).pack(padx=18)
        if not has_qr:
            T.label(body, "The QR could not be drawn. Run:  uv add qrcode\n"
                          "The code is on the slip, so the pharmacy can type it.", 9, color=T.YELLOW,
                    justify="left").pack(anchor="w", padx=18, pady=(8, 0))
        row = tk.Frame(body, bg=T.CARD)
        row.pack(fill="x", padx=18, pady=14)
        T.button(row, "Print", lambda: receipt.print_receipt(self.path)).pack(side="left")
        T.button(row, "Close", self.destroy, "ghost").pack(side="left", padx=8)

        self.transient(parent.winfo_toplevel())
        self.wait_visibility()
        self.grab_set()


class PrescribeDialog(tk.Toplevel):
    """After Save: Regular price or With discount (resident ID, camera or name), then the slip is made."""

    def __init__(self, parent, items, stock, on_save):
        super().__init__(parent)
        self.title("Save prescription")
        self.configure(bg=T.BG)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        self.on_save = on_save
        self.mode = "regular"
        self.resident = None
        self.residents = HashTable()                         # Hash Table: scanned ID -> resident
        self._load()

        box = tk.Frame(self, bg=T.BG)
        box.pack(padx=24, pady=20)
        T.label(box, "Save prescription", 14, True).pack(anchor="w")
        T.label(box, f"{len(items)} medicine" + ("s" if len(items) != 1 else ""), 10,
                color=T.MUTED).pack(anchor="w", pady=(2, 8))
        frame, tree = T.table(box, [("name", "Medicine", 200), ("qty", "Qty", 50), ("stock", "Stock", 100)],
                              height=min(max(len(items), 2), 6))
        frame.pack(fill="x")
        T.fill(tree, [(i, (it["name"], it["qty"],
                           "Out of stock" if stock.get(it["sku"], 0) <= 0 else stock.get(it["sku"], 0)), None)
                      for i, it in enumerate(items)])

        T.label(box, "How will the customer pay?", 10, True).pack(anchor="w", pady=(14, 0))
        row = tk.Frame(box, bg=T.BG)
        row.pack(fill="x", pady=(6, 0))
        self.mode_buttons = {}
        for mode, text in (("regular", "Regular price"), ("discount", "With discount")):
            btn = tk.Button(row, text=text, relief="flat", bd=0, font=T.FONT_BOLD, padx=16, pady=8,
                            cursor="hand2", highlightthickness=0, command=lambda m=mode: self.set_mode(m))
            btn.pack(side="left", fill="x", expand=True, padx=(0, 6) if mode == "regular" else 0)
            self.mode_buttons[mode] = btn
        self.hint = T.label(box, "", 9, color=T.MUTED, wraplength=400, justify="left")
        self.hint.pack(anchor="w", pady=(6, 0))

        self.id_box = T.card(box)                            # shown only for "With discount"
        T.label(self.id_box, "Resident", 11, True, bg=T.CARD).pack(anchor="w", padx=16, pady=(12, 2))
        T.label(self.id_box, "Scan the ID card, type the ID and press Enter, or choose by name.", 9,
                color=T.MUTED, bg=T.CARD, wraplength=400, justify="left").pack(anchor="w", padx=16)
        r = tk.Frame(self.id_box, bg=T.CARD)
        r.pack(fill="x", padx=16, pady=(10, 6))
        self.id_entry = T.entry(r, 20)
        self.id_entry.pack(side="left", fill="x", expand=True, ipady=6)
        handle = bind_scanner(self.id_entry, self.find)
        self.id_entry.bind("<KeyRelease>", self.on_edit, add="+")
        T.button(r, "Find", handle).pack(side="left", padx=(8, 0))
        T.button(r, "Camera", lambda: open_scanner(self, self.find), "ghost").pack(side="left", padx=(6, 0))
        T.button(r, "Clear", self.clear_resident, "ghost").pack(side="left", padx=(6, 0))
        cbox, self.combo = T.labeled_combo(self.id_box, "Or choose by name", 30, list(self.by_label))
        cbox.pack(fill="x", padx=16)
        self.combo.bind("<<ComboboxSelected>>", self.on_pick)
        self.res_label = T.label(self.id_box, ID_HINT, 10, color=T.MUTED, bg=T.CARD, wraplength=400,
                                 justify="left")
        self.res_label.pack(anchor="w", padx=16, pady=(8, 4))
        T.label(self.id_box, "No ID yet? Ask the BHW to register the resident, or choose Regular price.", 9,
                color=T.MUTED, bg=T.CARD, wraplength=400, justify="left").pack(anchor="w", padx=16, pady=(0, 12))

        self.msg = T.label(box, "", 9, color=T.RED, wraplength=400, justify="left")
        self.msg.pack(anchor="w", pady=(8, 0))
        buttons = tk.Frame(box, bg=T.BG)
        buttons.pack(fill="x", pady=(10, 0))
        T.button(buttons, "Save & print slip", self.confirm).pack(side="right")
        T.button(buttons, "Cancel", self.destroy, "ghost").pack(side="right", padx=8)
        self.set_mode("regular")
        self.grab_set()

    def _load(self):
        residents = [r for r in db.get_residents() if r["full_name"] != "Walk-in customer"]
        self.residents.clear()
        self.residents.load(residents, "scanned_id")
        self.by_label = {f"{r['scanned_id']} - {r['full_name']}": r for r in residents}

    def set_mode(self, mode):
        self.mode = mode
        for key, btn in self.mode_buttons.items():
            on = key == mode
            btn.config(bg=T.GREEN if on else T.FIELD, fg="#001a0d" if on else T.TEXT,
                       activebackground=T.GREEN if on else T.FIELD,
                       activeforeground="#001a0d" if on else T.TEXT)
        self.msg.config(text="")
        if mode == "discount":
            self.hint.config(text="Senior citizen, PWD or low-income resident. The ID gives the discount.")
            self.id_box.pack(fill="x", pady=(8, 0), after=self.hint)
            self.id_entry.focus_set()
        else:
            self.hint.config(text="No resident ID needed. The prescription is saved for a walk-in customer.")
            self.id_box.pack_forget()
            self.resident = None
            self.id_entry.delete(0, "end")
            self.combo.set("")
            self.res_label.config(text=ID_HINT, fg=T.MUTED)

    def clear_resident(self):
        """Forget the chosen resident, so another one can be found."""
        self.resident = None
        self.id_entry.delete(0, "end")
        self.combo.set("")
        self.res_label.config(text=ID_HINT, fg=T.MUTED)
        self.msg.config(text="")
        self.id_entry.focus_set()

    def on_edit(self, event=None):
        typed = self.id_entry.get().strip().upper()
        if self.resident is not None and typed != self.resident["scanned_id"].upper():
            self.resident = None
            self.res_label.config(text=ID_HINT, fg=T.MUTED)

    def find(self, code):
        resident = self.residents.get(code) or self.residents.get(code.upper())     # Hash Table lookup
        self.resident = resident
        if resident is None:
            self.res_label.config(text=f"No resident with ID '{code}'.", fg=T.RED)
            return
        rate = subsidy.subsidy_rate(resident["category"]) * 100
        self.res_label.config(
            text=f"{resident['full_name']}  \u2022  {resident['category']}"
                 + (f"  \u2022  {rate:.0f}% discount" if rate else "  \u2022  no discount for this category"),
            fg=T.GREEN if rate else T.YELLOW)
        self.msg.config(text="")

    def on_pick(self, event=None):
        resident = self.by_label.get(self.combo.get())
        if resident:
            self.id_entry.delete(0, "end")
            self.id_entry.insert(0, resident["scanned_id"])
            self.find(resident["scanned_id"])

    def confirm(self):
        if self.mode == "discount" and self.resident is None:
            self.msg.config(text="Scan or type a valid resident ID, or choose Regular price.")
            return
        resident = self.resident if self.mode == "discount" else walk_in_resident()
        self.destroy()
        self.on_save(resident)