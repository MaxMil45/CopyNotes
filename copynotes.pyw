"""CopyNotes desktop workspace."""
import ctypes
import os
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

import clipboard
import quickpaste
from store import Store

DATA = Path(__file__).resolve().parent / "data"
SETTLE_MS = 40       # let a program finish writing the clipboard
EXPORT_MS = 3000     # group notes.txt updates
PREVIEW_CHARS = 100_000
NAV, ACTIVE, MINT = "#172b32", "#28454b", "#8fe4c4"
INK, MUTED, GREEN = "#192f36", "#61737c", "#08785f"
LINE, BG, WHITE, TINT = "#e0e7e8", "#f6f8f9", "#ffffff", "#e0f4ec"
ICONS = dict(all="\ue8fd", pin="\ue718", today="\ue787", link="\ue71b",
             search="\ue721", copy="\ue8c8", edit="\ue70f", delete="\ue74d",
             add="\ue710", pause="\ue769", play="\ue768", file="\ue8a5",
             close="\ue711", check="\ue73e", text="\ue8a4", rich="\ue8d2",
             unpin="\ue77a", top="\ue740")
FILTERS = {"all": "All clips", "pin": "Pinned", "today": "Today", "link": "Links"}


def font(size=10, bold=False):
    return ("Segoe UI Semibold" if bold else "Segoe UI", size)


def label(parent, text="", size=10, color=INK, bold=False, **kw):
    return tk.Label(parent, text=text, font=font(size, bold), fg=color,
                    bg=parent["bg"], bd=0, padx=0, pady=0, **kw)


def button(parent, text, command, icon=None, bg=None, fg=INK, hover=TINT, pad=10):
    """Flat, keyboard-accessible button with a Windows system icon."""
    bg = bg or parent["bg"]
    frame = tk.Frame(parent, bg=bg, cursor="hand2", takefocus=True,
                     highlightthickness=1, highlightbackground=bg, highlightcolor=MINT)
    if icon:
        frame.icon = tk.Label(frame, text=ICONS[icon], font=("Segoe MDL2 Assets", 11),
                              bg=bg, fg=fg, bd=0)
        frame.icon.pack(side="left", padx=(pad, 6 if text else pad), pady=8)
    frame.title = label(frame, text, 10, fg, True)
    if text:
        frame.title.pack(side="left", padx=(0 if icon else pad, pad), pady=7)
    frame.base = bg
    def paint(color):
        frame.configure(bg=color, highlightbackground=color)
        for item in frame.winfo_children():
            item.configure(bg=color)
    frame.paint = paint
    frame.bind("<Enter>", lambda e: paint(hover))
    frame.bind("<Leave>", lambda e: paint(frame.base))
    for item in [frame, *frame.winfo_children()]:
        item.bind("<Button-1>", lambda e: command())
    for key in ("<Return>", "<space>"):
        frame.bind(key, lambda e: command())
    return frame


class Picker:
    def __init__(self, app, target):
        self.app, self.target = app, target
        win = self.win = tk.Toplevel(app.root, bg=NAV, padx=1, pady=1)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        head = tk.Frame(win, bg=NAV, padx=12, pady=5)
        head.pack(fill="x")
        label(head, "CopyNotes", 12, WHITE, True).pack(side="left")
        button(head, "", self.cancel, "close", NAV, WHITE, ACTIVE).pack(side="right")
        self.mode = button(head, "Plain text", self.toggle, bg=NAV, fg=MINT, hover=ACTIVE)
        self.mode.pack(side="right")
        self.rich = app.formatting.get()
        self.update_mode()
        body = tk.Frame(win, bg=WHITE, padx=10, pady=9)
        body.pack(fill="both")
        search = tk.Frame(body, bg=BG, padx=9, pady=7)
        search.pack(fill="x", pady=(0, 6))
        tk.Label(search, text=ICONS["search"], font=("Segoe MDL2 Assets", 11),
                 bg=BG, fg=GREEN).pack(side="left", padx=(0, 8))
        self.query = tk.StringVar(win)
        self.entry = tk.Entry(search, textvariable=self.query, width=30, bg=BG, fg=INK,
                              font=font(11), bd=0, insertbackground=GREEN)
        self.entry.pack(side="left", fill="x", expand=True)
        self.hint = label(self.entry, "Search clipboard", color=MUTED)
        self.hint.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.listbox = tk.Listbox(body, width=42, height=min(8, max(1, len(app.store.list()))), font=font(12), bg=WHITE,
                                  fg=INK, bd=0, highlightthickness=0, activestyle="none",
                                  selectbackground=TINT, selectforeground=GREEN,
                                  selectborderwidth=0, exportselection=False, cursor="hand2")
        self.listbox.pack(fill="x")
        self.footer = label(body, size=9, color=MUTED)
        self.footer.pack(anchor="w", padx=5, pady=(7, 0))
        self.query.trace_add("write", lambda *_: self.filter())
        self.filter()
        win.bind("<Escape>", lambda e: self.cancel())
        win.bind("<Return>", lambda e: self.choose())
        win.bind("<Up>", lambda e: self.move(-1))
        win.bind("<Down>", lambda e: self.move(1))
        self.listbox.bind("<Button-1>", self.click)
        win.bind("<FocusOut>", lambda e: win.after_idle(self.check_focus))
        win.update_idletasks()
        quickpaste.position(win)
        win.deiconify()
        win.lift()
        quickpaste.user.SetForegroundWindow(quickpaste.handle(win))
        self.entry.focus_force()

    def update_mode(self):
        self.mode.title.configure(text="With formatting" if self.rich else "Plain text")

    def toggle(self):
        self.rich = not self.rich
        self.update_mode()
        self.entry.focus_set()

    def filter(self):
        query = self.query.get()
        if query:
            self.hint.place_forget()
        else:
            self.hint.place(x=3, rely=.5, anchor="w")
        self.listbox.delete(0, "end")
        self.ids = []
        for key, text, date, pinned, _ in self.app.store.list(query):
            self.ids.append(key)
            self.listbox.insert("end", ("  ★   " if pinned else "  ·    ") +
                                " ".join(text[:240].split()))
        if self.ids:
            self.listbox.selection_set(0)
            self.listbox.see(0)
            self.footer.configure(text="↑ ↓  Select      Enter  Paste      Esc  Close")
        else:
            self.footer.configure(text="No matches" if query else "Copy some text to get started.")

    def move(self, step):
        if self.ids:
            i = max(0, min(len(self.ids)-1, self.listbox.curselection()[0]+step))
            self.listbox.selection_clear(0, "end")
            self.listbox.selection_set(i)
            self.listbox.see(i)
        return "break"

    def click(self, event):
        i = self.listbox.nearest(event.y)
        if self.ids and (box := self.listbox.bbox(i)) and box[1] <= event.y < box[1]+box[3]:
            self.choose(i)
        return "break"

    def check_focus(self):
        if self.win.winfo_exists() and quickpaste.user.GetForegroundWindow() != quickpaste.handle(self.win):
            self.dismiss()

    def dismiss(self):
        self.app.picker = None
        self.win.destroy()

    def cancel(self):
        self.dismiss()
        if self.target:
            quickpaste.user.SetForegroundWindow(self.target)

    def choose(self, index=None):
        if not self.ids or quickpaste.user.GetForegroundWindow() != quickpaste.handle(self.win):
            return
        key = self.ids[self.listbox.curselection()[0] if index is None else index]
        clip = self.app.store.get(key)
        if not clip or not self.app._write(clip, self.rich):
            self.footer.configure(text="Unable to copy. Try again.")
            return
        self.app.current_id = key
        seq = self.app.last_seq
        self.cancel()
        self.app.root.after(45, self.deliver, seq, 20)

    def deliver(self, seq, retries):
        if self.app.picker or clipboard.sequence() != seq:
            return
        if self.target and quickpaste.user.GetForegroundWindow() == self.target:
            if quickpaste.modifiers_down():
                if retries:
                    self.app.root.after(40, self.deliver, seq, retries-1)
                    return
            elif quickpaste.paste(self.target):
                return
        self.app.status.set("Clip copied. Press Ctrl+V to paste.")



class App:
    def __init__(self, root, store):
        self.root, self.store = root, store
        self.hwnd = root.winfo_id()
        self.last_seq = clipboard.sequence()
        self.current_id = None
        self.active = None
        self.filter = "all"
        self.formatting = tk.BooleanVar(value=store.get_setting("formatting", "0") == "1")
        self.paused = tk.BooleanVar()
        self.on_top = tk.BooleanVar()
        self.search = tk.StringVar()
        self.status = tk.StringVar()
        self.capture_status = tk.StringVar()
        self.rows = {}
        self.height = round(root.winfo_fpixels("72p"))
        self.picker = None
        self.shortcut = None
        self.stale = None
        self.export_timer = None
        self.check_pending = False
        self.hotkey = tk.BooleanVar(value=store.get_setting("hotkey", "1") == "1")
        self._build()
        self.refresh()
        root.bind("<Map>", self.restored, add="+")
        store.on_change = self.schedule_export
        self.retry_ms = EXPORT_MS
        if store.dirty:
            self.export()

    def _build(self):
        root = self.root
        root.title("CopyNotes")
        unit = root.winfo_fpixels("1p") / 1.333
        root.geometry(f"{min(round(1150*unit),root.winfo_screenwidth()-50)}x"
                      f"{min(round(720*unit),root.winfo_screenheight()-95)}")
        root.minsize(round(940*unit), round(555*unit))
        root.configure(bg=LINE)
        root.grid_rowconfigure(0, weight=1)
        root.grid_columnconfigure(1, weight=2, minsize=round(305*unit))
        root.grid_columnconfigure(2, weight=3, minsize=round(430*unit))
        side = tk.Frame(root, bg=NAV, padx=round(17*unit), pady=20)
        side.grid(row=0, column=0, sticky="nswe")
        brand = tk.Frame(side, bg=NAV)
        brand.pack(fill="x", padx=6, pady=(3, 28))
        logo = tk.Canvas(brand, width=36, height=36, bg=NAV, highlightthickness=0)
        logo.pack(side="left", padx=(0, 9))
        logo.create_rectangle(3, 3, 23, 26, outline=MINT, width=2)
        logo.create_rectangle(10, 9, 31, 33, fill=MINT, outline=NAV, width=2)
        for y, w in [(16, 11), (21, 8)]:
            logo.create_line(15, y, 15+w, y, fill=NAV, width=2)
        label(brand, "CopyNotes", 15, WHITE, True).pack(side="left")
        button(side, "New note", self.editor, "add", MINT, NAV, "#acf4d9", 16).pack(fill="x")
        label(side, "LIBRARY", 9, "#a5bdc3", True).pack(anchor="w", padx=12, pady=(28, 9))
        self.nav = {}
        for key, name in FILTERS.items():
            b = button(side, name, lambda k=key: self.switch(k), key, NAV, WHITE, ACTIVE)
            b.pack(fill="x", pady=2)
            b.count = label(b, "", 9, "#b9d1d5")
            b.count.pack(side="right", padx=10)
            b.count.bind("<Button-1>", lambda e, k=key: self.switch(k))
            self.nav[key] = b
        self.pause_btn = button(side, "Pause saving", self.change_pause, "pause",
                                NAV, MINT, ACTIVE)
        self.pause_btn.pack(side="bottom", fill="x")
        tk.Frame(side, height=1, bg=ACTIVE).pack(side="bottom", fill="x", pady=10)
        button(side, "Open notes.txt", self.open_notes,
               "file", NAV, WHITE, ACTIVE).pack(side="bottom", fill="x")
        tk.Checkbutton(side, text=" Always on top", font=font(), variable=self.on_top,
                       command=lambda: root.attributes("-topmost", self.on_top.get()),
                       bg=NAV, fg=WHITE, selectcolor=ACTIVE, activebackground=NAV,
                       activeforeground=MINT, cursor="hand2").pack(side="bottom", anchor="w", padx=7)

        tk.Checkbutton(side, text=" Ctrl+Shift+V", font=font(), variable=self.hotkey,
                       command=self.set_shortcut, bg=NAV, fg=MINT, selectcolor=ACTIVE,
                       activebackground=NAV, activeforeground=MINT, cursor="hand2"
                       ).pack(side="bottom", anchor="w", padx=7, pady=4)

        left = tk.Frame(root, bg=BG, width=1)
        left.grid(row=0, column=1, sticky="nsew", padx=(0, 1))
        left.pack_propagate(False)
        self.heading = label(left, "", 18, INK, True)
        self.heading.pack(anchor="w", padx=20, pady=(20, 14))
        search = tk.Frame(left, bg=WHITE, highlightthickness=1, highlightbackground=LINE)
        search.pack(fill="x", padx=18, pady=(0, 12))
        tk.Label(search, text=ICONS["search"], font=("Segoe MDL2 Assets", 11),
                 bg=WHITE, fg=MUTED).pack(side="left", padx=9, pady=9)
        self.search_box = tk.Entry(search, textvariable=self.search, font=font(11), bd=0,
                                   fg=INK, bg=WHITE, width=1, insertbackground=GREEN)
        self.search_box.pack(side="left", fill="x", expand=True)
        self.hint = label(self.search_box, "Search clips     Ctrl+F", color=MUTED)
        self.hint.bind("<Button-1>", lambda e: self.search_box.focus_set())
        self.search_box.bind("<FocusIn>", lambda e: self.hint.place_forget())
        self.search_box.bind("<FocusOut>", lambda e: self.placeholder())
        self.clear_search = button(search, "", lambda: self.search.set(""), "close", fg=MUTED)
        self.search.trace_add("write", lambda *_: self.refresh(reset=True))
        self.search_box.bind("<Escape>", lambda e: self.search.set(""))
        self.search_box.bind("<Return>", lambda e: self.copy())
        foot = tk.Frame(left, bg=BG)
        foot.pack(side="bottom", fill="x", padx=10, pady=8)
        self.total = label(foot, color=MUTED, size=9)
        self.total.pack(side="left", padx=8)
        button(foot, "Clear unpinned", self.clear, fg=MUTED, hover=LINE).pack(side="right")
        retention = tk.Frame(left, bg=BG)
        retention.pack(side="bottom", fill="x", padx=18, pady=(6, 0))
        label(retention, "Keep unpinned for", 9, MUTED).pack(side="left")
        self.retention = ttk.Combobox(retention, state="readonly", width=10,
                                      values=list(Store.RETENTION.values()))
        self.retention.set(Store.RETENTION[self.store.days])
        self.retention.pack(side="right")
        self.retention.bind("<<ComboboxSelected>>", self.change_retention)
        self.listbox = tk.Canvas(left, bg=BG, highlightthickness=0, takefocus=True,
                                 cursor="hand2", yscrollincrement=1)
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Slim.Vertical.TScrollbar", background="#c6d6d6", troughcolor=BG,
                        arrowcolor=MUTED, borderwidth=0, arrowsize=10, gripcount=0)
        self.scrollbar(left, self.listbox, on_scroll=self.schedule_draw)
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<Configure>", lambda e: self.draw())
        self.listbox.bind("<MouseWheel>", lambda e: self.listbox.yview_scroll(
            -round(e.delta*self.height/120), "units"))
        self.listbox.bind("<Button-1>", self.pick)
        self.listbox.bind("<Double-1>", lambda e: self.pick(e, True))
        self.listbox.bind("<Return>", lambda e: self.copy())
        self.listbox.bind("<Delete>", lambda e: self.delete())
        for widget in (self.search_box, self.listbox):
            widget.bind("<Down>", lambda e: self.move(1))
            widget.bind("<Up>", lambda e: self.move(-1))
        root.bind("<Control-f>", lambda e: self.search_box.focus_set())
        root.bind("<Control-n>", lambda e: self.editor())

        right = tk.Frame(root, bg=WHITE, padx=24, pady=20)
        right.grid(row=0, column=2, sticky="nsew")
        right.pack_propagate(False)
        top = tk.Frame(right, bg=WHITE)
        top.pack(fill="x")
        label(top, "Paste as", 10, MUTED, True).pack(side="left", padx=(0, 12))
        modes = tk.Frame(top, bg=BG, padx=3, pady=3)
        modes.pack(side="left")
        self.modes = []
        for value, name in enumerate(("Plain text", "With formatting")):
            b = button(modes, name, lambda v=value: self.change_mode(v), fg=MUTED, hover="#58aa95")
            b.pack(side="left")
            self.modes.append(b)
        tk.Frame(right, bg=LINE, height=1).pack(fill="x", pady=(18, 20))
        self.meta = label(right, color=MUTED, size=10)
        self.meta.pack(anchor="w")
        self.actions = tk.Frame(right, bg=WHITE)
        self.actions.pack(side="bottom", fill="x")
        button(self.actions, "Copy", self.copy, "copy", GREEN, WHITE, "#08624f", 15).pack(side="left")
        self.pin_button = button(self.actions, "Pin", self.pin, "pin", BG)
        self.pin_button.pack(side="left", padx=7)
        button(self.actions, "Edit copy", lambda: self.editor(True), "edit", BG).pack(side="left")
        button(self.actions, "", self.delete, "delete", fg="#ad4646", hover="#ffecec").pack(side="right")
        self.divider = tk.Frame(right, bg=LINE, height=1)
        self.divider.pack(side="bottom", fill="x", pady=14)
        label(right, textvariable=self.capture_status, color=MUTED, size=9, anchor="w").pack(
            side="bottom", fill="x", pady=(4, 0))
        label(right, textvariable=self.status, color=GREEN, size=9, anchor="w").pack(side="bottom", fill="x")
        self.export_warning = tk.Frame(right, bg=WHITE)
        button(self.export_warning, "Retry now", self.export, bg=BG).pack(side="right")
        label(self.export_warning, "notes.txt may contain deleted clips.",
              size=9, color="#ad4646").pack(side="left")
        self.preview = tk.Text(right, wrap="word", bg=WHITE, fg=INK, relief="flat",
                               spacing2=4, spacing3=5, font=font(12), state="disabled",
                               width=1, height=1, selectbackground=MINT, selectforeground=INK)
        self.scrollbar(right, self.preview, 16)
        self.preview.pack(fill="both", expand=True, pady=16)
        for name, options in {
            "plain": {"font": ("Consolas", 12)},
            "code": {"font": ("Consolas", 11)},
            "bold": {"font": ("Segoe UI", 12, "bold")},
            "italic": {"font": ("Segoe UI", 12, "italic")},
            "bold-italic": {"font": ("Segoe UI", 12, "bold italic")},
            "heading": {"font": font(16, True)},
            "underline": {"underline": True},
            "link": {"foreground": GREEN, "underline": True},
            "empty": {"font": font(17, True), "foreground": INK, "spacing3": 12},
            "hint": {"font": font(11), "foreground": MUTED},
        }.items():
            self.preview.tag_configure(name, **options)

    @staticmethod
    def scrollbar(parent, widget, pady=0, on_scroll=None):
        bar = ttk.Scrollbar(parent, command=widget.yview, style="Slim.Vertical.TScrollbar")
        def update(first, last):
            if float(first) <= 0 and float(last) >= 1:
                bar.pack_forget()
            elif not bar.winfo_manager():
                bar.pack(side="right", fill="y", before=widget, pady=pady)
            bar.set(first, last)
            if on_scroll:
                on_scroll()
        widget.configure(yscrollcommand=update)

    def placeholder(self):
        if not self.search.get() and self.root.focus_get() != self.search_box:
            self.hint.place(x=0, rely=.5, anchor="w")
        else:
            self.hint.place_forget()

    def switch(self, key):
        self.filter = key
        self.search.set("")

    def refresh(self, select=None, reset=False):
        self.stale = None
        self.placeholder()
        if self.search.get():
            self.clear_search.pack(side="right")
        else:
            self.clear_search.pack_forget()
        self.heading.configure(text=FILTERS[self.filter])
        today = datetime.now().date().isoformat()
        groups = {k: [] for k in FILTERS}
        for row in self.store.list():
            groups["all"].append(row)
            if row[3]:
                groups["pin"].append(row)
            if row[2][:10] == today:
                groups["today"].append(row)
            if self.is_link(row[1]):
                groups["link"].append(row)
        for key, b in self.nav.items():
            b.count.configure(text=str(len(groups[key])))
            b.base = ACTIVE if key == self.filter else NAV
            b.paint(b.base)
            b.icon.configure(fg=MINT if key == self.filter else "#b9d1d5")
        rows = groups[self.filter]
        if self.search.get():
            found = {r[0] for r in self.store.list(self.search.get())}
            rows = [r for r in rows if r[0] in found]
        self.rows = {r[0]: r for r in rows}
        self.keys = list(self.rows)
        n = len(self.rows)
        self.total.configure(text=f"{n} clip" + ("" if n == 1 else "s"))
        wanted = select or self.active
        self.active = wanted if not reset and wanted in self.rows else next(iter(self.rows), None)
        self.draw()
        self.reveal()
        self.show()

    @staticmethod
    def is_link(text):
        return text.lstrip().lower().startswith(("http://", "https://", "www."))

    def schedule_draw(self):
        if not getattr(self, "draw_pending", False):
            self.draw_pending = True
            self.root.after_idle(self.draw)

    def draw(self):
        self.draw_pending = False
        c, h = self.listbox, self.height
        w = c.winfo_width()
        c.delete("all")
        region = f"0 0 {w} {len(self.rows)*h}"
        if c["scrollregion"] != region:
            c.configure(scrollregion=region)
        if w < 80:
            return
        if not self.rows:
            c.create_text(w/2, 40, text="No matches" if self.search.get() else "No clips yet",
                          fill=MUTED, font=font(11))
        start = max(0, int(c.canvasy(0)//h)-1)
        end = start + c.winfo_height()//h + 4
        for i in range(start, min(end, len(self.keys))):
            key, text, date, pinned, length = self.rows[self.keys[i]]
            y = i*h
            selected = key == self.active
            color = TINT if selected else WHITE
            c.create_rectangle(14, y+2, w-14, y+h-5, fill=color, outline="#90cbb8" if selected else LINE)
            if selected:
                c.create_rectangle(14, y+2, 17, y+h-5, fill=GREEN, outline="")
            when = datetime.fromisoformat(date)
            stamp = when.strftime("%H:%M" if when.date() == datetime.now().date() else "%d %b")
            kind = "pin" if pinned else "link" if self.is_link(text) else "text"
            c.create_text(39, y+h*.22, text=ICONS[kind], font=("Segoe MDL2 Assets", 11), fill=GREEN)
            c.create_text(57, y+h*.22, anchor="w", text={"pin":"Pinned","text":"Text","link":"Link"}[kind],
                          font=font(9, True), fill=GREEN)
            c.create_text(w-29, y+h*.22, anchor="e", text=stamp, font=font(9), fill=MUTED)
            lines = [line.strip() for line in text[:500].splitlines() if line.strip()]
            title = lines[0] if lines else "Text"
            rest = " ".join(lines[1:])
            if not rest and len(title) > 42:
                split = title.rfind(" ", 18, 42)
                if split > 0:
                    title, rest = title[:split], title[split+1:]
            if not rest:
                rest = f"{length:,} characters"
            for body, pos, face, ink in [(title, .51, font(11, True), INK),
                                         (rest, .77, font(10), MUTED)]:
                item = c.create_text(30, y+h*pos, anchor="w", text=body, font=face, fill=ink)
                while len(body) > 1 and c.bbox(item)[2] > w-28:
                    size = int(len(body)*(w-68)/(c.bbox(item)[2]-30))
                    body = body[:max(1, min(len(body)-1, size))]
                    c.itemconfigure(item, text=body+"\u2026")

    def reveal(self):
        if self.active is None:
            return
        c, h = self.listbox, self.height
        top = self.keys.index(self.active)*h
        offset = c.canvasy(0)
        if top < offset or top+h > offset+c.winfo_height():
            pos = top if top < offset else max(0, top+h-c.winfo_height())
            c.yview_moveto(pos/(len(self.rows)*h))

    def pick(self, event, copy=False):
        self.listbox.focus_set()
        i = int(self.listbox.canvasy(event.y)//self.height)
        if 0 <= i < len(self.rows):
            self.active = self.keys[i]
            self.draw()
            self.show()
            if copy:
                self.copy()

    def move(self, step):
        if self.active:
            keys = self.keys
            self.active = keys[max(0, min(len(keys)-1, keys.index(self.active)+step))]
            self.draw()
            self.reveal()
            self.show()
        return "break"

    def start(self):
        self.shortcut = quickpaste.Listener(self.root, self.copied, self.open_picker)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.set_shortcut()
        if not self.shortcut.watching:
            self.status.set("Windows refused clipboard access. Restart CopyNotes to save copies.")
        self.copied()  # anything copied while starting up

    def update_capture_status(self):
        if not self.shortcut:
            return
        saving = "Saving paused" if self.paused.get() else "Saving on"
        if not self.shortcut.watching:
            saving = "Clipboard unavailable"
        self.capture_status.set(f"{saving}  |  Ctrl+Shift+V {self.shortcut_state}")

    def set_shortcut(self):
        if not self.shortcut:
            return
        requested = self.hotkey.get()
        enabled = self.shortcut.enable(requested)
        self.hotkey.set(enabled)
        if requested and not enabled:
            self.shortcut_state = "unavailable"
            self.status.set("Ctrl+Shift+V unavailable. Check other apps and retry.")
        elif enabled and not requested:
            self.shortcut_state = "on"
            self.status.set("Could not release Ctrl+Shift+V. Try again.")
        else:
            self.shortcut_state = "on" if enabled else "off"
            self.store.set_setting("hotkey", str(int(enabled)))
            self.status.set("Ctrl+Shift+V opens quick paste." if enabled else "Shortcut disabled.")
        self.update_capture_status()

    def close(self):
        self.shortcut.close()
        self.export(closing=True)
        self.root.destroy()

    def open_picker(self, target):
        if self.picker:
            self.picker.cancel()
        elif not self.root.grab_current() and target == quickpaste.user.GetForegroundWindow():
            self.picker = Picker(self, target)

    def copied(self):
        """Windows says the clipboard changed. Apps often write it in several steps."""
        if not self.check_pending:
            self.check_pending = True
            self.root.after(SETTLE_MS, self.handle_copy, 20)

    def handle_copy(self, retries):
        self.check_pending = False
        try:
            self.check_clipboard()
        except clipboard.ClipboardBusy:
            if retries:
                self.check_pending = True
                self.root.after(100, self.handle_copy, retries-1)
            else:
                self.status.set("Another program kept the clipboard busy. Copy again.")
        except Exception as error:
            self.current_id = None
            self.last_seq = clipboard.sequence()
            self.status.set(f"Could not save that copy: {error}")

    def schedule_export(self):
        if not self.export_timer:
            self.export_timer = self.root.after(EXPORT_MS, self.export)

    def export(self, *, closing=False):
        if self.export_timer:
            self.root.after_cancel(self.export_timer)
            self.export_timer = None
        self.store.export()
        if not self.store.dirty:
            self.export_warning.pack_forget()
            self.retry_ms = EXPORT_MS
            return True
        if not closing:
            self.export_warning.pack(before=self.preview, side="bottom", fill="x")
            self.export_timer = self.root.after(self.retry_ms, self.export)
            self.retry_ms = min(self.retry_ms * 2, 60_000)
        return False

    def open_notes(self):
        if self.export():
            os.startfile(self.store.notes_file)

    def restored(self, event):
        """Catch up on copies made while the window was minimised."""
        if event.widget is self.root and self.stale:
            self.refresh(select=self.stale)

    def check_clipboard(self):
        seq = clipboard.sequence()
        if seq == self.last_seq:
            return
        if self.paused.get():
            self.last_seq = seq
            return
        clip = clipboard.read(self.hwnd)
        self.last_seq = seq
        self.current_id = None
        if clip is None:
            return
        clip_id = self.store.add(clip)
        self.current_id = clip_id
        if self.root.state() == "iconic":
            self.stale = clip_id  # nothing to draw until the window is opened
        else:
            self.refresh(select=clip_id)
        # Only strip if nothing newer has been copied in the meantime.
        if clip.formatted and not self.formatting.get() and clipboard.sequence() == seq:
            if not self._write(clip):
                return
            self.status.set("Saved. Ready to paste as plain text.")
        else:
            self.status.set("Saved.")

    def _write(self, clip, rich=None) -> bool:
        try:
            clipboard.write(self.hwnd, clip, self.formatting.get() if rich is None else rich)
            self.last_seq = clipboard.sequence()
            return True
        except clipboard.ClipboardBusy:
            self.status.set("Another program is using the clipboard. Try again.")
            return False

    def show(self):
        self.status.set("")
        for i, b in enumerate(self.modes):
            selected = i == self.formatting.get()
            b.base = GREEN if selected else BG
            b.paint(b.base)
            b.title.configure(fg=WHITE if selected else MUTED)
        clip = self.store.get(self.active) if self.active else None
        box = self.preview
        box.configure(state="normal")
        box.delete("1.0", "end")
        if clip is None:
            self.actions.pack_forget()
            self.meta.configure(text="COPYNOTES")
            title, hint = {
                "all": ("Your clipboard is ready", "Copy text in any app and it will appear here.\nYou can also write a new note with Ctrl+N."),
                "pin": ("Keep favourites close", "Select a clip and click Pin to keep it here."),
                "today": ("Nothing copied today", "New copies will appear here as you work."),
                "link": ("Save a link", "Copy a web address to find it here later.")
            }[self.filter]
            if self.search.get():
                title, hint = "No matching clips", "Try a shorter search or press Esc to clear it."
            box.insert("end", title+"\n", "empty")
            box.insert("end", hint, "hint")
        else:
            if not self.actions.winfo_manager():
                self.actions.pack(side="bottom", fill="x", before=self.divider)
            _, _, date, pinned, length = self.rows[self.active]
            stamp = datetime.fromisoformat(date).strftime("%d %b %Y   ·   %H:%M")
            self.meta.configure(text=f"{stamp}   ·   {length:,} characters")
            self.pin_button.title.configure(text="Unpin" if pinned else "Pin")
            self.pin_button.icon.configure(text=ICONS["unpin" if pinned else "pin"])
            pieces = []
            if self.formatting.get() and clip.html and len(clip.html) < 5*PREVIEW_CHARS:
                import richtext  # only loaded if a formatted preview is shown
                pieces = richtext.parse(clip.html)
            if pieces:
                for text, styles in pieces:
                    tags = set(styles)
                    if {"bold", "italic"} <= tags:
                        tags = tags - {"bold", "italic"} | {"bold-italic"}
                    box.insert("end", text, tuple(tags))
            else:
                box.insert("end", clip.text[:PREVIEW_CHARS].replace("\r\n", "\n"), "plain")
                if len(clip.text) > PREVIEW_CHARS:
                    box.insert("end", "\n\nPreview shortened. Copy still gives you all of it.", "hint")
        box.configure(state="disabled")
        box.yview_moveto(0)

    def editor(self, duplicate=False):
        clip = self.store.get(self.active) if duplicate and self.active else None
        win = tk.Toplevel(self.root, bg=WHITE, padx=20, pady=18)
        title = "Edit a copy" if clip else "New note"
        win.title(title)
        win.transient(self.root)
        win.grab_set()
        label(win, title, 16, INK, True).pack(anchor="w")
        label(win, "Save as plain text. The original stays in your history." if clip else
              "Save a plain text note to your history.", color=MUTED).pack(anchor="w", pady=(4,14))
        body = tk.Text(win, font=("Consolas", 12), width=54, height=13, bg=BG, fg=INK,
                       padx=12, pady=10, bd=0, wrap="word", undo=True)
        body.pack(fill="both", expand=True)
        if clip:
            body.insert("1.0", clip.text.replace("\r\n", "\n"))
        body.focus_set()
        def save(event=None):
            text = body.get("1.0", "end-1c")
            if not text.strip():
                win.bell()
                return
            key = self.store.add(clipboard.Clip(text.replace("\n", "\r\n")))
            win.destroy()
            self.filter = "all"
            self.search.set("")
            self.refresh(select=key)
            self.status.set("Note saved.")
        button(win, "Save note", save, "check", GREEN, WHITE, "#08624f").pack(side="right", pady=(14,0))
        button(win, "Cancel", win.destroy).pack(side="right", pady=(14,0), padx=8)
        win.bind("<Control-s>", save)
        win.bind("<Escape>", lambda e: win.destroy())

    def change_mode(self, value):
        self.formatting.set(value)
        self.store.set_setting("formatting", str(value))
        self.show()
        if self.current_id and not self.paused.get() and clipboard.sequence() == self.last_seq:
            clip = self.store.get(self.current_id)
            if clip and clip.formatted:
                self._write(clip)

    def change_pause(self):
        self.paused.set(not self.paused.get())
        self.last_seq = clipboard.sequence()
        self.current_id = None
        paused = self.paused.get()
        self.pause_btn.title.configure(text="Resume saving" if paused else "Pause saving")
        self.pause_btn.icon.configure(text=ICONS["play" if paused else "pause"])
        self.pause_btn.base = "#6c432c" if paused else NAV
        self.pause_btn.paint(self.pause_btn.base)
        self.update_capture_status()
        self.status.set("Saving paused." if paused else "Saving resumed.")

    def copy(self):
        clip = self.store.get(self.active) if self.active else None
        if clip and self._write(clip):
            self.current_id = self.store.add(clip)
            self.refresh(select=self.active)
            self.status.set("Copied with formatting." if self.formatting.get() and clip.formatted
                            else "Copied as plain text.")

    def pin(self):
        if self.active:
            self.store.toggle_pin(self.active)
            self.refresh()

    def delete(self):
        if self.active:
            self.store.delete(self.active)
            self.export()
            self.refresh()
            self.status.set("Deleted.")

    def change_retention(self, event=None):
        days = list(Store.RETENTION)[self.retention.current()]
        if days == self.store.days:
            return
        if days and not messagebox.askyesno(
                "Limit clipboard history",
                f"Delete unpinned clips last saved at least {Store.RETENTION[days]} ago?\n\n"
                "This applies across all views now, on startup and when saving. "
                "Pinned clips are kept. Deletion cannot be undone.",
                parent=self.root, default=messagebox.NO):
            self.retention.set(Store.RETENTION[self.store.days])
            return
        removed = self.store.set_retention(days)
        if removed:
            self.export()
            self.refresh()
        self.status.set(f"Expired {removed} unpinned clips." if days else "Automatic expiry off.")

    def clear(self):
        if messagebox.askyesno("Clear unpinned", "Delete all unpinned clips across every view?\n"
                               "This cannot be undone."):
            self.store.clear_unpinned()
            self.export()
            self.refresh()
            self.status.set("Cleared.")


def main():
    # Two copies running at once would both rewrite the clipboard.
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    minimised = "--minimised" in sys.argv[1:]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, "CopyNotes.SingleInstance")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        if not minimised:
            user = quickpaste.user
            user.FindWindowW.restype = ctypes.c_void_p
            user.ShowWindowAsync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            hwnd = user.FindWindowW("TkTopLevel", "CopyNotes")
            if hwnd:
                user.ShowWindowAsync(hwnd, 9)  # SW_RESTORE
                user.SetForegroundWindow(hwnd)
        return
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    root = tk.Tk()
    if minimised:
        root.withdraw()
    app = App(root, Store(DATA))
    root.update_idletasks()
    app.start()
    if minimised:
        root.iconify()
        root.after_idle(root.iconify)
    root.mainloop()
    del app, mutex


if __name__ == "__main__":
    main()

