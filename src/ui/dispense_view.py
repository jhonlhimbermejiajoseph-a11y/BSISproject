import tkinter as tk
from tkinter import messagebox

from src.dsa.hash_table import HashTable
from src.ui import theme as T
from src.ui.scan_dialog import open_scanner
from src.utils import auth, database as db, prescription, receipt, subsidy
from src.utils.fefo import allocate_fefo
from src.utils.scanner import bind_scanner


class DispenseView(tk.Frame):
    """Prescriptions: scan the QR on the patient's slip, see the prices, dispense."""

    def __init__(self, parent):
        super().__init__(parent, bg=T.BG)
        self.rx = None
        self.mode = "regular"            # "regular" or "discount": chosen here, not by the doctor
        self.buyer = None                # the resident whose ID was scanned (discount only)
        self.rows = []                   # one dict per medicine: item, calc, shortfall
        self._build()
        self.render()

    # ---------- layout ----------
    def _step(self, parent, number, title, hint=""):
        """A numbered card, so the screen reads top to bottom: 1 scan, 2 check, 3 dispense."""
        box = T.card(parent)
        box.pack(fill="x", pady=(0, 12))
        head = tk.Frame(box, bg=T.CARD)
        head.pack(fill="x", padx=18, pady=(14, 0))
        tk.Label(head, text=str(number), bg=T.GREEN, fg="#04210f", width=2,
                 font=("Segoe UI", 11, "bold")).pack(side="left")
        T.label(head, title, 12, True, bg=T.CARD).pack(side="left", padx=(10, 0))
        if hint:
            T.label(head, hint, 9, color=T.MUTED, bg=T.CARD).pack(side="left", padx=(12, 0), pady=(3, 0))
        return box

    def _build(self):
        T.header(self, "Prescriptions",
                 "Scan the QR on the slip from Check-up, check the prices, then dispense.").pack(
            fill="x", padx=28, pady=(22, 12))
        body = tk.Frame(self, bg=T.BG)
        body.pack(fill="both", expand=True, padx=28, pady=(0, 22))

        # step 1: scan
        top = self._step(body, 1, "Scan the prescription", "Use the scanner, or type the code (like RX-00001) and press Enter.")
        row = tk.Frame(top, bg=T.CARD)
        row.pack(fill="x", padx=18, pady=(10, 16))
        self.scan_entry = T.entry(row, 24)
        self.scan_entry.pack(side="left", ipady=6)
        handle = bind_scanner(self.scan_entry, self.on_scan)
        T.button(row, "Find", handle).pack(side="left", padx=(8, 0))
        T.button(row, "Use camera", lambda: open_scanner(self, self.on_scan), "ghost").pack(
            side="left", padx=(8, 0))

        # step 2: the order
        mid = self._step(body, 2, "Check the order")
        self.info_label = T.label(mid, "", 12, True, bg=T.CARD, justify="left")
        self.info_label.pack(anchor="w", padx=18, pady=(10, 0))
        self.status_label = T.label(mid, "", 10, color=T.MUTED, bg=T.CARD, wraplength=900, justify="left")
        self.status_label.pack(anchor="w", padx=18, pady=(2, 8))
        frame, self.tree = T.table(mid, [
            ("medicine", "Medicine", 200), ("qty", "Qty", 70), ("price", "Price", 90),
            ("gross", "Gross", 100), ("disc", "Discount", 100), ("pay", "You pay", 100),
            ("stock", "Stock", 130),
        ], height=3)
        frame.pack(fill="x", padx=18)
        self.total_label = T.label(mid, "", 12, True, bg=T.CARD)
        self.total_label.pack(anchor="e", padx=18, pady=(10, 14))

        # step 3: how the customer pays, the resident's ID, then dispense
        bottom = self._step(body, 3, "Payment and resident ID")
        modes = tk.Frame(bottom, bg=T.CARD)
        modes.pack(fill="x", padx=18, pady=(10, 0))
        T.label(modes, "How will the customer pay?", 10, True, bg=T.CARD).pack(side="left", padx=(0, 14))
        self.mode_regular = tk.Label(modes, text="Regular price", font=("Segoe UI", 10, "bold"), width=16, pady=7)
        self.mode_regular.pack(side="left", padx=(0, 6))
        self.mode_discount = tk.Label(modes, text="With discount", font=("Segoe UI", 10, "bold"), width=16, pady=7)
        self.mode_discount.pack(side="left")
        for lab, mode in ((self.mode_regular, "regular"), (self.mode_discount, "discount")):
            lab.config(cursor="hand2")
            lab.bind("<Button-1>", lambda e, m=mode: self.set_mode(m))
        self.pay_hint = T.label(modes, "", 9, color=T.MUTED, bg=T.CARD)
        self.pay_hint.pack(side="left", padx=(14, 0))

        self.id_box = tk.Frame(bottom, bg=T.CARD)
        r = tk.Frame(self.id_box, bg=T.CARD)
        r.pack(fill="x")
        T.label(r, "Resident ID", 10, True, bg=T.CARD).pack(side="left", padx=(0, 10))
        self.id_entry = T.entry(r, 22)
        self.id_entry.pack(side="left", ipady=6)
        verify = bind_scanner(self.id_entry, self.check_id)
        T.button(r, "Find", verify).pack(side="left", padx=(8, 0))
        T.button(r, "Camera", lambda: open_scanner(self, self.check_id), "ghost").pack(side="left", padx=(6, 0))
        T.button(r, "Clear", self.clear_id, "ghost").pack(side="left", padx=(6, 0))
        self.id_status = T.label(r, "", 10, True, bg=T.CARD, wraplength=420, justify="left")
        self.id_status.pack(side="left", padx=(14, 0))

        self.id_var = tk.BooleanVar()            # True once the resident (or Regular price) is cleared
        self.pay_line = tk.Frame(bottom, bg=T.CARD)
        self.pay_line.pack(fill="x", padx=18, pady=(12, 14))
        T.button(self.pay_line, "Dispense & receipt", self.dispense).pack(side="right")
        T.button(self.pay_line, "Clear", self.clear, "ghost").pack(side="right", padx=8)
        self.msg_label = T.label(self.pay_line, "", 9, color=T.MUTED, bg=T.CARD, wraplength=560, justify="left")
        self.msg_label.pack(side="left")

    def _say(self, text, color=T.MUTED):
        self.msg_label.config(text=text, fg=color)

    # ---------- how the customer pays ----------
    def category(self):
        """The price category used right now: the scanned resident's, or Regular."""
        return self.buyer["category"] if (self.mode == "discount" and self.buyer) else "Regular"

    def set_mode(self, mode):
        if not self.rx or mode == self.mode:
            return
        self.mode = mode
        self.clear_id_entry()
        self.refresh_prices()
        if mode == "discount":
            self.id_entry.focus_set()

    def refresh_prices(self):
        if self.rx:
            self.compute()
        self.render()

    def check_id(self, code):
        """Find the resident by the scanned or typed ID (Hash Table lookup). Their category gives the discount."""
        if not self.rx or self.mode != "discount":
            return
        code = code.strip()
        residents = HashTable()
        residents.load([r for r in db.get_residents() if r["full_name"] != "Walk-in customer"], "scanned_id")
        resident = residents.get(code) or residents.get(code.upper())
        if resident is None:
            self.buyer = None
            self.id_var.set(False)
            self.id_status.config(text=f"No resident with ID '{code}'.", fg=T.RED)
        else:
            rate = subsidy.subsidy_rate(resident["category"]) * 100
            used = db.discount_uses(resident["id"]) if rate else 0
            if rate and used >= db.DISCOUNT_LIMIT:
                self.buyer = None
                self.id_var.set(False)
                self.id_status.config(
                    text=f"{resident['full_name']}: discount limit reached ({used} of {db.DISCOUNT_LIMIT} "
                         "this month). Choose Regular price.", fg=T.RED)
            else:
                self.buyer = resident
                self.id_var.set(True)
                self.id_status.config(
                    text=f"{resident['full_name']}  \u2022  {resident['category']}"
                         + (f"  \u2022  {rate:.0f}% discount  \u2022  {used} of {db.DISCOUNT_LIMIT} used this month"
                            if rate else "  \u2022  no discount for this category"),
                    fg=T.GREEN if rate else T.YELLOW)
        self.refresh_prices()

    def clear_id(self):
        self.id_entry.delete(0, "end")
        self.reset_id()
        self.refresh_prices()

    def clear_id_entry(self):
        self.id_entry.delete(0, "end")
        self.reset_id()

    def reset_id(self):
        self.buyer = None
        self.id_var.set(self.mode == "regular" and bool(self.rx))
        self.id_status.config(text="Scan the resident's ID card, or type the ID and press Enter.", fg=T.MUTED)

    def show_payment(self):
        on, off = (T.GREEN, "#04210f"), (T.FIELD, T.MUTED)
        discount = bool(self.rx) and self.mode == "discount"
        regular = bool(self.rx) and self.mode == "regular"
        for lab, active in ((self.mode_regular, regular), (self.mode_discount, discount)):
            bg, fg = on if active else off
            lab.config(bg=bg, fg=fg)
        if not self.rx:
            self.pay_hint.config(text="Scan a prescription first.")
        elif discount:
            self.pay_hint.config(text="Senior citizen, PWD or low-income resident. The ID gives the discount.")
        else:
            self.pay_hint.config(text="Full price. Choose \"With discount\" if the customer has a resident ID.")
        if discount:
            self.id_box.pack(fill="x", padx=18, pady=(12, 0), before=self.pay_line)
        else:
            self.id_box.pack_forget()

    # ---------- scanning ----------
    def on_scan(self, code):
        rx = db.get_prescription(code)
        if rx is None:
            self.rx = None
            self.rows = []
            self.render()
            self._say(f"No prescription with the code '{code}'. Scan the QR on the Check-up slip.", T.RED)
            return
        self.rx = rx
        self.mode = "regular"
        self.clear_id_entry()
        self._say("")
        self.compute()
        self.render()

    def compute(self):
        """Prices, discount and FEFO stock check for each medicine on the prescription."""
        self.rows = []
        for item in self.rx["items"]:
            stock = db.available_stock(item["sku"])
            give = max(0, min(item["quantity"], stock))      # what we can really hand over
            calc = subsidy.calculate(item["unit_price"], give, self.category())
            self.rows.append({"item": item, "calc": calc, "give": give,
                              "shortfall": item["quantity"] - give, "stock": stock})

    def clear(self):
        self.rx = None
        self.rows = []
        self.mode = "regular"
        self.clear_id_entry()
        self._say("")
        self.render()
        self.scan_entry.focus_set()

    # ---------- display ----------
    def render(self):
        self.show_payment()
        if not self.rx:
            self.info_label.config(text="")
            self.status_label.config(text="No prescription scanned yet.", fg=T.MUTED)
            self.total_label.config(text="")
            T.fill(self.tree, [])
            return
        rx = self.rx
        rate = subsidy.subsidy_rate(self.category()) * 100
        who = f"  \u2022  {self.buyer['full_name']} ({self.buyer['scanned_id']})" if self.buyer else ""
        self.info_label.config(text=f"{rx['code']}{who}")
        short = [r["item"]["medicine_name"] for r in self.rows if r["shortfall"] > 0]
        if rx["status"] == "Dispensed":
            self.status_label.config(
                text=f"Already dispensed on {rx['dispensed_at']}. This QR cannot be used again.", fg=T.RED)
        elif rx["status"] == "Cancelled":
            self.status_label.config(text="This prescription was cancelled.", fg=T.RED)
        elif short and not any(r["give"] for r in self.rows):
            self.status_label.config(text="Nothing on this prescription is in stock. Restock first.", fg=T.RED)
        elif short:
            self.status_label.config(
                text="Short on stock: " + ", ".join(short) + ". You can still dispense; "
                     "only what is available is given and charged.", fg=T.YELLOW)
        else:
            self.status_label.config(
                text=(f"{self.category()}  \u2022  {rate:.0f}% discount  \u2022  " if rate else "Full price  \u2022  ")
                     + "Ready to dispense.", fg=T.GREEN)

        T.fill(self.tree, [
            (i, (r["item"]["medicine_name"],
                 r["item"]["quantity"] if not r["shortfall"] else f"{r['give']} of {r['item']['quantity']}",
                 f"{r['item']['unit_price']:,.2f}", f"{r['calc']['gross']:,.2f}",
                 f"-{r['calc']['subsidy']:,.2f}", f"{r['calc']['total']:,.2f}",
                 ("Out of stock" if r["stock"] <= 0 else f"Only {r['stock']} left")
                 if r["shortfall"] > 0 else f"OK ({r['stock']})"),
             "warn" if r["shortfall"] > 0 else None)
            for i, r in enumerate(self.rows)
        ])
        total = sum(r["calc"]["total"] for r in self.rows)
        saved = sum(r["calc"]["subsidy"] for r in self.rows)
        self.total_label.config(text=f"Total: PHP {total:,.2f}     (discount PHP {saved:,.2f})")

    # ---------- dispense ----------
    def dispense(self):
        if not self.rx:
            self._say("Scan a prescription first.", T.RED)
            return
        if self.rx["status"] != "Open":
            self._say(f"This prescription is {self.rx['status'].lower()}. It cannot be dispensed.", T.RED)
            return
        if not self.id_var.get():
            messagebox.showwarning("Resident ID needed",
                                   "Scan the resident's ID card first, or choose Regular price.")
            return
        # The slip has no resident. Whoever pays is recorded here: the scanned resident, or the walk-in.
        if self.buyer and subsidy.subsidy_rate(self.buyer["category"]) > 0 \
                and db.discount_uses(self.buyer["id"]) >= db.DISCOUNT_LIMIT:    # checked again right now
            messagebox.showerror("Discount limit", f"{self.buyer['full_name']} already used "
                                 f"{db.DISCOUNT_LIMIT} discounted purchases this month.")
            return
        rx = dict(self.rx)
        if self.buyer:
            rx.update(resident_id=self.buyer["id"], resident_name=self.buyer["full_name"],
                      scanned_id=self.buyer["scanned_id"], category=self.buyer["category"],
                      address=self.buyer["address"])

        # Re-check the stock right now (FEFO, earliest expiry first). Give what is available.
        lines, skipped = [], []
        for item in self.rx["items"]:
            give = max(0, min(item["quantity"], db.available_stock(item["sku"])))
            if give < item["quantity"]:
                skipped.append(f"{item['medicine_name']} ({give} of {item['quantity']})")
            if give == 0:
                continue
            allocations, shortfall = allocate_fefo(item["sku"], give)
            lines.append({
                "sku": item["sku"], "quantity": give,
                "allocations": [(b["id"], n) for b, n in allocations],
                "calc": subsidy.calculate(item["unit_price"], give, self.category()),
                "batch_info": ", ".join(f"{b['batch_no']} x{n}" for b, n in allocations),
            })
        if not lines:
            self.compute()
            self.render()
            self._say("Nothing on this prescription is in stock. Nothing was dispensed.", T.RED)
            return
        if skipped and not messagebox.askyesno(
                "Short on stock", "These are not fully available:\n\n" + "\n".join(f"\u2022 {x}" for x in skipped)
                                  + "\n\nDispense the rest and show the receipt?"):
            return
        try:
            tids = db.dispense_prescription(rx, lines, auth.current_user()["id"])
        except ValueError as err:
            messagebox.showerror("Could not dispense", str(err))
            self.on_scan(self.rx["code"])
            return

        path = prescription.save_release(rx, [db.get_transaction(t) for t in tids])
        code = self.rx["code"]
        self.on_scan(code)                                   # shows the status as Dispensed
        self._say(f"Dispensed. Receipt saved: {path}", T.GREEN)
        if messagebox.askyesno("Receipt ready", f"Receipt saved:\n{path}\n\nPrint it now?"):
            receipt.print_receipt(path)
        self.scan_entry.focus_set()