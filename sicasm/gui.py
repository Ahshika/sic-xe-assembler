"""Tkinter desktop interface: editor, pass 1 / pass 2 tables, object program,
and a step-by-step execution tracer with registers and a memory view."""

from __future__ import annotations

import json
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .assembler import SIC, SICXE, AssemblyResult, assemble, h
from .report import format_register, object_program_explained, write_all
from .simulator import ALL_REGISTERS, SimulationError, Simulator

MONO = ("Consolas", 10)
MONO_B = ("Consolas", 10, "bold")
UI = ("Segoe UI", 10)
BYTES_PER_ROW = 16
MAX_MEMORY_ROWS = 4096        # memory view shows at most 64 KB around the program

THEMES = {
    "light": {
        "bg": "#f7f7fb", "panel": "#ffffff", "alt": "#f4f6fb", "fg": "#1f2328", "muted": "#667085",
        "accent": "#3b5bdb", "accent_active": "#2f4ac0", "accent_fg": "#ffffff",
        "button": "#e9ecf2", "button_active": "#dde2ec", "border": "#c9ced8", "select": "#c9d6ff",
        "gutter": "#eef0f6", "select_line": "#e7ecff", "heading": "#e9ecf2",
        "changed": "#ffe08a", "read": "#cfe8ff", "pc": "#c3f0c8", "error": "#ffd6d6", "warn": "#c92a2a",
        "comment": "#2f9e44", "h": "#c2255c", "t": "#1c7ed6", "m": "#e8590c", "e": "#7048e8",
    },
    "dark": {
        "bg": "#2f3238", "panel": "#3a3d45", "alt": "#41454e", "fg": "#f3f4f6", "muted": "#c0c5ce",
        "accent": "#5c7cfa", "accent_active": "#748ffc", "accent_fg": "#ffffff",
        "button": "#4a4e58", "button_active": "#575c68", "border": "#626875", "select": "#4f63a0",
        "gutter": "#34373e", "select_line": "#48517a", "heading": "#474b55",
        "changed": "#85711f", "read": "#2f6390", "pc": "#317548", "error": "#7a3238", "warn": "#ff9a9a",
        "comment": "#69db7c", "h": "#f783ac", "t": "#74c0fc", "m": "#ffa94d", "e": "#b197fc",
    },
}
# Active palette; mutated in place by App.apply_theme so module helpers see the current colours.
COLORS: dict[str, str] = dict(THEMES["light"])

# Text-widget tags and how each one is coloured: (option, palette key).
_TAG_COLORS = {
    "comment": ("foreground", "comment"), "error": ("background", "error"), "exec": ("background", "pc"),
    "select_line": ("background", "select_line"), "title": ("foreground", "accent"),
    "chg": ("background", "changed"), "warn": ("foreground", "warn"), "pc": ("background", "pc"),
    "changed": ("background", "changed"), "read": ("background", "read"),
    "h": ("foreground", "h"), "t": ("foreground", "t"), "m": ("foreground", "m"), "e": ("foreground", "e"),
}


def system_theme() -> str:
    """'dark' when Windows apps are set to dark mode, otherwise 'light'."""
    if sys.platform != "win32":
        return "light"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "light"


def settings_path() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "SIC Assembler", "settings.json")


def load_settings() -> dict:
    try:
        with open(settings_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    try:
        os.makedirs(os.path.dirname(settings_path()), exist_ok=True)
        with open(settings_path(), "w", encoding="utf-8") as f:
            json.dump(data, f)
    except OSError:
        pass   # preferences are optional; never fail the app over them


def resource_path(*parts: str) -> str:
    """Path to a bundled resource (works from source and from a PyInstaller exe)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, *parts)


class LineNumbers(tk.Canvas):
    def __init__(self, master, text: tk.Text, **kw):
        super().__init__(master, width=44, highlightthickness=0, bg=COLORS["gutter"], **kw)
        self.text = text

    def redraw(self, *_):
        self.delete("all")
        i = self.text.index("@0,0")
        while True:
            d = self.text.dlineinfo(i)
            if d is None:
                break
            line = i.split(".")[0]
            self.create_text(38, d[1] + 1, anchor="ne", text=line, font=MONO, fill=COLORS["muted"])
            i = self.text.index(f"{i}+1line")


class SourceEditor(ttk.Frame):
    def __init__(self, master):
        super().__init__(master)
        self.text = tk.Text(self, wrap="none", font=MONO, undo=True, relief="flat", padx=6, pady=4)
        self.numbers = LineNumbers(self, self.text)
        ys = ttk.Scrollbar(self, orient="vertical", command=self._yview)
        xs = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=lambda *a: (ys.set(*a), self.numbers.redraw()),
                            xscrollcommand=xs.set)
        self.numbers.grid(row=0, column=0, sticky="ns")
        self.text.grid(row=0, column=1, sticky="nsew")
        ys.grid(row=0, column=2, sticky="ns")
        xs.grid(row=1, column=1, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)
        for tag in ("comment", "error", "exec", "select_line"):   # coloured by App.apply_theme
            self.text.tag_configure(tag)
        for ev in ("<KeyRelease>", "<Configure>", "<MouseWheel>", "<ButtonRelease-1>"):
            self.text.bind(ev, self._changed, add="+")

    def _yview(self, *args):
        self.text.yview(*args)
        self.numbers.redraw()

    def _changed(self, *_):
        self.numbers.redraw()
        self.highlight_comments()

    def get(self) -> str:
        return self.text.get("1.0", "end-1c")

    def set(self, content: str) -> None:
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.edit_reset()
        self._changed()

    def highlight_comments(self):
        self.text.tag_remove("comment", "1.0", "end")
        last = int(self.text.index("end-1c").split(".")[0])
        for ln in range(1, last + 1):
            s = self.text.get(f"{ln}.0", f"{ln}.end")
            if s.strip().startswith("."):
                self.text.tag_add("comment", f"{ln}.0", f"{ln}.end")

    def mark_line(self, tag: str, line_no: int | None, clear: bool = True):
        if clear:
            self.text.tag_remove(tag, "1.0", "end")
        if line_no:
            self.text.tag_add(tag, f"{line_no}.0", f"{line_no}.end+1c")
            self.text.see(f"{line_no}.0")
            self.numbers.redraw()


_SPLITTERS: list = []


def _initial_split(pw: ttk.PanedWindow, ratio: float) -> None:
    """Keep the first divider of ``pw`` at a fixed share of its width.

    The share starts at ``ratio`` and becomes wherever the user drags the
    divider to, so panes keep their proportions when the window is resized or
    when the content of a pane changes (Tk would otherwise shift the divider).
    """
    state = {"ratio": ratio}

    def place():
        width = pw.winfo_width()
        if width > 50 and len(pw.panes()) > 1:
            target = int(width * state["ratio"])
            if abs(pw.sashpos(0) - target) > 2:
                pw.sashpos(0, target)

    def remember(_event=None):
        width = pw.winfo_width()
        if width > 50 and len(pw.panes()) > 1:
            state["ratio"] = pw.sashpos(0) / width

    pw.bind("<Map>", lambda e: pw.after_idle(place), add="+")
    pw.bind("<Configure>", lambda e: pw.after_idle(place), add="+")
    pw.bind("<ButtonRelease-1>", remember, add="+")
    _SPLITTERS.append(place)


def _restore_splits() -> None:
    for place in _SPLITTERS:
        place()


def make_tree(master, columns: list[tuple[str, int]], height: int = 12) -> ttk.Treeview:
    frame = ttk.Frame(master)
    tree = ttk.Treeview(frame, columns=[c for c, _ in columns], show="headings", height=height)
    scale = max(1.0, master.winfo_fpixels("1i") / 96)    # widths are given for 100% display scaling
    for name, width in columns:
        tree.heading(name, text=name)
        tree.column(name, width=int(width * scale), minwidth=int(40 * scale), anchor="w", stretch=name == columns[-1][0])
    ys = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=ys.set)
    tree.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    tree.frame = frame
    return tree


def readonly_text(master, height=8, wrap="word") -> tk.Text:
    t = tk.Text(master, height=height, wrap=wrap, font=MONO, relief="flat", padx=8, pady=6)
    t.configure(state="disabled")
    return t


def set_text(widget: tk.Text, content: str) -> None:
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    widget.insert("1.0", content)
    widget.configure(state="disabled")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"SIC / SIC-XE Assembler & Tracer  v{__version__}")
        self.geometry("1400x860")
        self.minsize(1000, 640)
        self.settings = load_settings()
        choice = self.settings.get("theme", "System")
        self.theme_choice = choice if choice in ("System", "Light", "Dark") else "System"
        self.theme_name = "light"
        icon = resource_path("assets", "icon.ico")
        if sys.platform == "win32" and os.path.exists(icon):
            try:
                self.iconbitmap(icon)
            except tk.TclError:
                pass
        self.result: AssemblyResult | None = None
        self.sim: Simulator | None = None
        self.pos = 0                       # number of executed steps currently shown
        self.view_mem = bytearray()
        self.view_init = bytearray()
        self.mem_base = 0
        self.mem_rows = 0
        self.highlighted_rows: set[int] = set()
        self.current_file: str | None = None
        self._comboboxes: list[ttk.Combobox] = []
        self._style()      # select the ttk theme before any widget exists
        self._build()
        self.apply_theme(self.theme_choice, save=False)
        self._load_initial_example()

    # ------------------------------------------------------------------- theme
    def apply_theme(self, choice: str, save: bool = True) -> None:
        """Apply 'System', 'Light' or 'Dark' to every widget."""
        self.theme_choice = choice
        self.theme_var.set(choice)
        name = system_theme() if choice == "System" else choice.lower()
        COLORS.clear()
        COLORS.update(THEMES[name])
        self.theme_name = name
        self._style()
        self.configure(bg=COLORS["bg"])
        self._recolor(self)
        self.editor.numbers.redraw()
        for cb in self._comboboxes:
            self._style_combobox_popdown(cb)
        self._dark_title_bar(name == "dark")
        if self.sim:
            self._show_state()
        if save:
            self.settings["theme"] = choice
            save_settings(self.settings)

    def _style(self):
        c = COLORS
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", font=UI, background=c["bg"], foreground=c["fg"], bordercolor=c["border"],
                     lightcolor=c["bg"], darkcolor=c["bg"], troughcolor=c["bg"], focuscolor=c["accent"],
                     selectbackground=c["select"], selectforeground=c["fg"], fieldbackground=c["panel"],
                     insertcolor=c["fg"], arrowcolor=c["fg"])
        st.map(".", foreground=[("disabled", c["muted"])])
        st.configure("TFrame", background=c["bg"])
        st.configure("TLabel", background=c["bg"], foreground=c["fg"])
        st.configure("TButton", padding=(8, 3), background=c["button"], foreground=c["fg"],
                     bordercolor=c["border"], lightcolor=c["button"], darkcolor=c["button"])
        st.map("TButton", background=[("pressed", c["button_active"]), ("active", c["button_active"])],
               foreground=[("disabled", c["muted"])])
        st.configure("Accent.TButton", foreground=c["accent_fg"], background=c["accent"],
                     lightcolor=c["accent"], darkcolor=c["accent"], bordercolor=c["accent"])
        st.map("Accent.TButton", background=[("pressed", c["accent_active"]), ("active", c["accent_active"])],
               foreground=[("active", c["accent_fg"])])
        st.configure("TEntry", fieldbackground=c["panel"], foreground=c["fg"], insertcolor=c["fg"],
                     bordercolor=c["border"], lightcolor=c["panel"], darkcolor=c["panel"])
        st.configure("TCombobox", fieldbackground=c["panel"], foreground=c["fg"], background=c["button"],
                     arrowcolor=c["fg"], bordercolor=c["border"], lightcolor=c["panel"], darkcolor=c["panel"],
                     selectbackground=c["panel"], selectforeground=c["fg"])
        st.map("TCombobox", fieldbackground=[("readonly", c["panel"])], foreground=[("readonly", c["fg"])],
               background=[("active", c["button_active"])], selectbackground=[("readonly", c["panel"])],
               selectforeground=[("readonly", c["fg"])])
        st.configure("TNotebook", background=c["bg"], bordercolor=c["border"], lightcolor=c["bg"], darkcolor=c["bg"])
        st.configure("TNotebook.Tab", padding=(12, 5), background=c["button"], foreground=c["muted"],
                     bordercolor=c["border"], lightcolor=c["button"], darkcolor=c["button"])
        st.map("TNotebook.Tab", background=[("selected", c["panel"])], foreground=[("selected", c["fg"])],
               lightcolor=[("selected", c["panel"])])
        st.configure("Treeview", font=MONO, rowheight=22, background=c["panel"], fieldbackground=c["panel"],
                     foreground=c["fg"], bordercolor=c["border"], lightcolor=c["panel"], darkcolor=c["panel"])
        st.map("Treeview", background=[("selected", c["select"])], foreground=[("selected", c["fg"])])
        st.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background=c["heading"],
                     foreground=c["fg"], bordercolor=c["border"], lightcolor=c["heading"], darkcolor=c["heading"])
        st.map("Treeview.Heading", background=[("active", c["button_active"])])
        st.configure("TScrollbar", background=c["button"], troughcolor=c["bg"], bordercolor=c["bg"],
                     arrowcolor=c["fg"], lightcolor=c["button"], darkcolor=c["button"])
        st.map("TScrollbar", background=[("active", c["button_active"])])
        st.configure("TPanedwindow", background=c["bg"])
        st.configure("Sash", background=c["border"], lightcolor=c["border"], darkcolor=c["border"], gripcount=0)
        st.configure("Status.TLabel", foreground=c["muted"], background=c["bg"])
        st.configure("Reg.TLabel", font=MONO, background=c["panel"], foreground=c["fg"], padding=(6, 2))
        st.configure("RegChanged.TLabel", font=MONO_B, background=c["changed"], foreground=c["fg"], padding=(6, 2))
        st.configure("Head.TLabel", font=("Segoe UI", 10, "bold"), background=c["bg"], foreground=c["fg"])
        st.configure("StepTitle.TLabel", font=("Consolas", 15, "bold"), background=c["bg"], foreground=c["accent"])
        st.configure("Summary.TLabel", font=("Segoe UI", 10), background=c["bg"], foreground=c["muted"])
        st.configure("Banner.TFrame", background=c["error"])
        st.configure("Banner.TLabel", font=("Segoe UI", 10, "bold"), background=c["error"], foreground=c["fg"])
        st.configure("WarnBanner.TFrame", background=c["changed"])
        st.configure("WarnBanner.TLabel", font=("Segoe UI", 10, "bold"), background=c["changed"], foreground=c["fg"])
        st.configure("TMenubutton", background=c["button"], foreground=c["fg"], arrowcolor=c["fg"],
                     bordercolor=c["border"], lightcolor=c["button"], darkcolor=c["button"], padding=(8, 3))
        st.map("TMenubutton", background=[("active", c["button_active"]), ("pressed", c["button_active"])])
        st.configure("TCheckbutton", background=c["bg"], foreground=c["fg"], indicatorbackground=c["panel"],
                     indicatorforeground=c["fg"])
        st.map("TCheckbutton", background=[("active", c["bg"])],
               indicatorbackground=[("selected", c["accent"]), ("active", c["button_active"])])
        st.configure("Horizontal.TScale", background=c["accent"], troughcolor=c["button"],
                     bordercolor=c["border"], lightcolor=c["accent"], darkcolor=c["accent"])
        self.option_add("*TCombobox*Listbox.background", c["panel"])
        self.option_add("*TCombobox*Listbox.foreground", c["fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", c["select"])
        self.option_add("*TCombobox*Listbox.selectForeground", c["fg"])

    def _recolor(self, widget) -> None:
        """Colour the classic Tk widgets (ttk widgets follow the style)."""
        c = COLORS
        for w in widget.winfo_children():
            if isinstance(w, tk.Text):
                w.configure(bg=c["panel"], fg=c["fg"], insertbackground=c["fg"], selectbackground=c["select"],
                            selectforeground=c["fg"], highlightthickness=0, inactiveselectbackground=c["select"])
                for tag in w.tag_names():
                    if tag in _TAG_COLORS:
                        opt, key = _TAG_COLORS[tag]
                        w.tag_configure(tag, **{opt: c[key]})
                        if opt == "background":
                            w.tag_configure(tag, foreground=c["fg"])
            elif isinstance(w, tk.Canvas):
                w.configure(bg=c["gutter"])
            elif isinstance(w, tk.Menu):
                w.configure(bg=c["panel"], fg=c["fg"], activebackground=c["select"], activeforeground=c["fg"],
                            selectcolor=c["fg"], relief="flat", borderwidth=1)
            elif isinstance(w, tk.Label) and hasattr(w, "color_key"):
                w.configure(bg=c[w.color_key], fg=c["fg"])
            elif isinstance(w, ttk.Treeview):
                w.tag_configure("odd", background=c["alt"], foreground=c["fg"])
                w.tag_configure("error", background=c["error"], foreground=c["fg"])
                w.tag_configure("chg", background=c["changed"], foreground=c["fg"])
            self._recolor(w)

    def _style_combobox_popdown(self, cb: ttk.Combobox) -> None:
        try:
            pop = self.tk.call("ttk::combobox::PopdownWindow", cb)
            self.tk.call(f"{pop}.f.l", "configure", "-background", COLORS["panel"], "-foreground", COLORS["fg"],
                         "-selectbackground", COLORS["select"], "-selectforeground", COLORS["fg"])
        except tk.TclError:
            pass

    def _dark_title_bar(self, dark: bool) -> None:
        """Ask Windows 10/11 to draw the title bar dark or light (ignored elsewhere)."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            value = ctypes.c_int(1 if dark else 0)
            for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE (current / pre-20H1 builds)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value),
                                                              ctypes.sizeof(value)) == 0:
                    break
            # Nudge the frame so Windows repaints the title bar with the new colour.
            w, h = self.winfo_width(), self.winfo_height()
            if w > 1 and h > 1:
                self.geometry(f"{w + 1}x{h}")
                self.geometry(f"{w}x{h}")
        except (AttributeError, OSError):
            pass

    def _build(self):
        self.mode_var = tk.StringVar(value="Auto")
        self.style_var = tk.StringVar(value="Lecture (.)")
        self.theme_var = tk.StringVar(value=self.theme_choice)
        self.example_var = tk.StringVar()
        self.dev_var = tk.StringVar(value="F1=HELLO WORLD")
        self.max_var = tk.StringVar(value="10000")
        self.adv_var = tk.BooleanVar(value=False)
        self._syncing_scale = False

        # ---- toolbar: only the everyday actions; everything else lives in Settings
        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        ttk.Button(bar, text="Open", width=8, command=self.open_file).pack(side="left")
        ttk.Button(bar, text="Save", width=8, command=self.save_file).pack(side="left", padx=(6, 0))
        examples = ttk.Menubutton(bar, text="Examples", width=11)
        ex_menu = tk.Menu(examples, tearoff=False)
        for name in self._examples():
            ex_menu.add_command(label=name[:-4], command=lambda n=name: self.load_example(n))
        examples["menu"] = ex_menu
        examples.pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="▶  Assemble   (F5)", style="Accent.TButton",
                   command=self.assemble).pack(side="left", padx=(18, 0))
        self.summary = ttk.Label(bar, text="", style="Summary.TLabel")
        self.summary.pack(side="left", padx=14)

        settings = ttk.Menubutton(bar, text="⚙  Settings", width=12)
        menu = tk.Menu(settings, tearoff=False)
        machine = tk.Menu(menu, tearoff=False)
        for value in ("Auto", SIC, SICXE):
            machine.add_radiobutton(label=value, value=value, variable=self.mode_var, command=self.assemble)
        menu.add_cascade(label="Machine", menu=machine)
        hte = tk.Menu(menu, tearoff=False)
        for value in ("Lecture (.)", "Beck (^)"):
            hte.add_radiobutton(label=value, value=value, variable=self.style_var, command=self._show_object_program)
        menu.add_cascade(label="HTE style", menu=hte)
        theme = tk.Menu(menu, tearoff=False)
        for value in ("System", "Light", "Dark"):
            theme.add_radiobutton(label=value, value=value, variable=self.theme_var,
                                  command=lambda: self.apply_theme(self.theme_var.get()))
        menu.add_cascade(label="Theme", menu=theme)
        menu.add_command(label="Max run steps...", command=self._ask_max_steps)
        menu.add_separator()
        menu.add_command(label="Save as...", command=lambda: self.save_file(True))
        menu.add_command(label="Export all output files...", command=self.export)
        menu.add_separator()
        menu.add_command(label="Help", command=self.show_help)
        settings["menu"] = menu
        settings.pack(side="right")

        # ---- error banner (only visible when the program has problems)
        self.banner = ttk.Frame(self, style="Banner.TFrame", padding=(10, 6))
        self.banner_label = ttk.Label(self.banner, text="", style="Banner.TLabel")
        self.banner_label.pack(anchor="w")
        self.err_tree = make_tree(self.banner, [("Line", 60), ("Problem", 900)], 3)
        self.err_tree.frame.pack(fill="x", pady=(4, 0))
        self.err_tree.bind("<<TreeviewSelect>>", self._on_err_select)

        # ---- main area: program on the left, results on the right
        self.main = ttk.PanedWindow(self, orient="horizontal")
        self.main.pack(fill="both", expand=True, padx=10, pady=(0, 4))
        left = ttk.Frame(self.main)
        ttk.Label(left, text="Your program", style="Head.TLabel").pack(anchor="w", pady=(0, 3))
        self.editor = SourceEditor(left)
        self.editor.pack(fill="both", expand=True)
        self.main.add(left, weight=2)

        self.nb = ttk.Notebook(self.main)
        self.main.add(self.nb, weight=5)
        _initial_split(self.main, 0.32)
        self._build_pass1_tab()
        self._build_pass2_tab()
        self._build_run_tab()

        self.status = ttk.Label(self, text="Ready", style="Status.TLabel", padding=(12, 3))
        self.status.pack(fill="x")
        self.bind("<F5>", lambda e: self.assemble())
        self.bind("<F10>", lambda e: self.step_forward())
        self.bind("<F9>", lambda e: self.step_back())
        self.bind("<Control-s>", lambda e: self.save_file())
        self.bind("<Control-o>", lambda e: self.open_file())

    def _build_pass1_tab(self):
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="  1.  Pass 1  ")
        pw = ttk.PanedWindow(tab, orient="horizontal")
        pw.pack(fill="both", expand=True)
        _initial_split(pw, 0.56)

        left = ttk.Frame(pw)
        pw.add(left, weight=3)
        ttk.Label(left, text="Intermediate file", style="Head.TLabel").pack(anchor="w")
        ttk.Label(left, text="Click a row to see how its address was found.",
                  style="Status.TLabel").pack(anchor="w")
        self.p1_tree = make_tree(left, [("Line", 46), ("LOC", 60), ("LABEL", 90), ("OPCODE", 80), ("OPERAND", 170)], 16)
        self.p1_tree.frame.pack(fill="both", expand=True, pady=4)
        self.p1_note = readonly_text(left, 3)
        self.p1_note.pack(fill="x")
        self.p1_tree.bind("<<TreeviewSelect>>", self._on_p1_select)

        right = ttk.Frame(pw)
        pw.add(right, weight=2)
        ttk.Label(right, text="SYMTAB", style="Head.TLabel").pack(anchor="w")
        self.sym_tree = make_tree(right, [("SYMBOL", 80), ("ADDRESS", 66), ("TYPE", 70)], 7)
        self.sym_tree.frame.pack(fill="both", expand=True, pady=(2, 8))
        ttk.Label(right, text="OPTAB  (instructions used)", style="Head.TLabel").pack(anchor="w")
        self.op_tree = make_tree(right, [("NAME", 60), ("OPCODE", 62), ("FMT", 44), ("EFFECT", 150)], 6)
        self.op_tree.frame.pack(fill="both", expand=True, pady=(2, 8))
        self.lit_frame = ttk.Frame(right)
        ttk.Label(self.lit_frame, text="LITTAB", style="Head.TLabel").pack(anchor="w")
        self.lit_tree = make_tree(self.lit_frame, [("LITERAL", 100), ("VALUE", 90), ("LENGTH", 60), ("ADDRESS", 70)], 3)
        self.lit_tree.frame.pack(fill="both", expand=True, pady=(2, 8))
        self.prog_info = readonly_text(right, 4)
        self.prog_info.pack(fill="x", side="bottom")

    def _build_pass2_tab(self):
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="  2.  Pass 2  ")
        pw = ttk.PanedWindow(tab, orient="vertical")
        pw.pack(fill="both", expand=True)

        top = ttk.Frame(pw)
        pw.add(top, weight=4)
        ttk.Label(top, text="Object code", style="Head.TLabel").pack(anchor="w")
        ttk.Label(top, text="Click an instruction to see how its object code was built.",
                  style="Status.TLabel").pack(anchor="w")
        self.p2_tree = make_tree(top, [("Line", 46), ("LOC", 60), ("LABEL", 90), ("OPCODE", 80),
                                        ("OPERAND", 150), ("OBJECT CODE", 170)], 12)
        self.p2_tree.frame.pack(fill="both", expand=True, pady=4)
        self.p2_tree.bind("<<TreeviewSelect>>", self._on_p2_select)

        mid = ttk.Frame(pw)
        pw.add(mid, weight=2)
        self.p2_note = readonly_text(mid, 7, wrap="none")
        self.p2_note.pack(fill="both", expand=True)

        bottom = ttk.Frame(pw)
        pw.add(bottom, weight=2)
        ttk.Label(bottom, text="Object program  (H / T / M / E records)", style="Head.TLabel").pack(anchor="w", pady=(6, 2))
        self.obj_text = readonly_text(bottom, 6, wrap="none")
        self.obj_text.configure(font=("Consolas", 11))
        for k in ("h", "t", "m", "e"):
            self.obj_text.tag_configure(k)
        self.obj_text.pack(fill="both", expand=True)

    def _build_run_tab(self):
        tab = ttk.Frame(self.nb, padding=8)
        self.nb.add(tab, text="  3.  Run (trace)  ")
        self.trace_tab = tab

        ctl = ttk.Frame(tab)
        ctl.pack(fill="x")
        ttk.Button(ctl, text="⏮  Restart", command=lambda: self.goto_step(0)).pack(side="left")
        ttk.Button(ctl, text="◀  Back", command=self.step_back).pack(side="left", padx=(6, 0))
        ttk.Button(ctl, text="Step  ▶", style="Accent.TButton", width=10,
                   command=self.step_forward).pack(side="left", padx=(6, 0))
        ttk.Button(ctl, text="Run to end  ⏭",
                   command=lambda: self.goto_step(len(self.sim.steps) if self.sim else 0)).pack(side="left", padx=(6, 0))
        self.step_label = ttk.Label(ctl, text="Step 0 of 0", style="Head.TLabel")
        self.step_label.pack(side="left", padx=14)
        self.scale = ttk.Scale(ctl, from_=0, to=1, orient="horizontal", command=self._on_scale)
        self.scale.pack(side="left", fill="x", expand=True, padx=(0, 4))

        self.input_row = ttk.Frame(tab)
        ttk.Label(self.input_row, text="Input for RD  (device=text):").pack(side="left")
        ttk.Entry(self.input_row, textvariable=self.dev_var, width=34).pack(side="left", padx=6)
        ttk.Button(self.input_row, text="Apply", command=self.reset_sim).pack(side="left")
        ttk.Label(self.input_row, text="e.g.  F1=Hello", style="Status.TLabel").pack(side="left", padx=8)

        self.run_body = ttk.PanedWindow(tab, orient="horizontal")
        self.run_body.pack(fill="both", expand=True, pady=(8, 0))
        left = ttk.Frame(self.run_body)
        self.run_body.add(left, weight=3)
        self.step_title = ttk.Label(left, text="", style="StepTitle.TLabel")
        self.step_title.pack(anchor="w")
        self.step_sub = ttk.Label(left, text="", style="Status.TLabel")
        self.step_sub.pack(anchor="w", pady=(0, 4))
        self.step_text = readonly_text(left, 8, wrap="word")
        self.step_text.tag_configure("title", font=MONO_B)   # colours come from apply_theme
        self.step_text.tag_configure("chg")
        self.step_text.tag_configure("warn")
        self.step_text.pack(fill="both", expand=True)
        ttk.Label(left, text="Registers", style="Head.TLabel").pack(anchor="w", pady=(8, 2))
        regs = ttk.Frame(left)
        regs.pack(fill="x")
        self.reg_labels: dict[str, ttk.Label] = {}
        for idx, r in enumerate(ALL_REGISTERS):
            ttk.Label(regs, text=r, width=3, style="Head.TLabel").grid(row=idx // 2, column=(idx % 2) * 2,
                                                                      sticky="w", padx=(0, 2))
            lab = ttk.Label(regs, text="", style="Reg.TLabel", width=17)
            lab.grid(row=idx // 2, column=(idx % 2) * 2 + 1, sticky="w", padx=(0, 10), pady=1)
            self.reg_labels[r] = lab

        right = ttk.Frame(self.run_body)
        self.run_body.add(right, weight=2)
        _initial_split(self.run_body, 0.55)
        ttk.Label(right, text="Variables", style="Head.TLabel").pack(anchor="w")
        ttk.Label(right, text="Value right now. Yellow = changed in this step.",
                  style="Status.TLabel").pack(anchor="w")
        self.watch_tree = make_tree(right, [("NAME", 70), ("ADDR", 50), ("VALUE", 200)], 10)
        self.watch_tree.frame.pack(fill="both", expand=True, pady=(2, 0))
        self.watch_items: list[tuple[str, int, str, int]] = []
        self.output_frame = ttk.Frame(right)
        ttk.Label(self.output_frame, text="Output (WD)", style="Head.TLabel").pack(anchor="w", pady=(8, 2))
        self.io_text = readonly_text(self.output_frame, 2)
        self.io_text.configure(width=30)
        self.io_text.pack(fill="x")

        ttk.Checkbutton(tab, text="Show memory and the list of all steps (advanced)", variable=self.adv_var,
                        command=self._toggle_advanced).pack(anchor="w", pady=(8, 0))
        self.adv_frame = ttk.PanedWindow(tab, orient="horizontal")
        mem = ttk.Frame(self.adv_frame)
        self.adv_frame.add(mem, weight=3)
        legend = ttk.Frame(mem)
        legend.pack(fill="x")
        ttk.Label(legend, text="Memory", style="Head.TLabel").pack(side="left")
        for txt, key in (("next instruction", "pc"), ("written", "changed"), ("read", "read")):
            lab = tk.Label(legend, text=f" {txt} ", font=("Segoe UI", 9))
            lab.color_key = key
            lab.pack(side="left", padx=4)
        ttk.Label(legend, text="--  = empty", style="Status.TLabel").pack(side="left", padx=6)
        mf = ttk.Frame(mem)
        mf.pack(fill="both", expand=True, pady=(2, 0))
        self.mem_text = tk.Text(mf, wrap="none", font=MONO, relief="flat", height=9, padx=6)
        mys = ttk.Scrollbar(mf, orient="vertical", command=self.mem_text.yview)
        mxs = ttk.Scrollbar(mf, orient="horizontal", command=self.mem_text.xview)
        self.mem_text.configure(yscrollcommand=mys.set, xscrollcommand=mxs.set, state="disabled")
        self.mem_text.grid(row=0, column=0, sticky="nsew")
        mys.grid(row=0, column=1, sticky="ns")
        mxs.grid(row=1, column=0, sticky="ew")
        mf.rowconfigure(0, weight=1)
        mf.columnconfigure(0, weight=1)
        for tag in ("pc", "read", "changed"):     # later tags win: 'changed' shows above 'read'
            self.mem_text.tag_configure(tag)
        steps = ttk.Frame(self.adv_frame)
        self.adv_frame.add(steps, weight=2)
        ttk.Label(steps, text="All steps  (click to jump)", style="Head.TLabel").pack(anchor="w")
        self.steps_tree = make_tree(steps, [("#", 44), ("ADDR", 64), ("INSTRUCTION", 150), ("RESULT", 260)], 8)
        self.steps_tree.frame.pack(fill="both", expand=True, pady=(2, 0))
        self.steps_tree.bind("<<TreeviewSelect>>", self._on_steps_select)

    def _toggle_advanced(self):
        if self.adv_var.get():
            self.adv_frame.pack(fill="both", expand=True, pady=(4, 0))
        else:
            self.adv_frame.pack_forget()

    def _on_scale(self, value):
        if self._syncing_scale or not self.sim:
            return
        k = int(round(float(value)))
        if k != self.pos:
            self.goto_step(k)

    def _ask_max_steps(self):
        from tkinter import simpledialog
        n = simpledialog.askinteger("Max run steps", "Stop the run after this many steps:",
                                    initialvalue=int(self.max_var.get()), minvalue=1, maxvalue=1_000_000, parent=self)
        if n:
            self.max_var.set(str(n))
            self.reset_sim()

    # ----------------------------------------------------------------- files
    def _examples(self) -> list[str]:
        d = resource_path("examples")
        if not os.path.isdir(d):
            return []
        return sorted(f for f in os.listdir(d) if f.lower().endswith(".asm"))

    def _load_initial_example(self):
        ex = self._examples()
        if "strcpy_project.asm" in ex:
            self.load_example("strcpy_project.asm")

    def load_example(self, name: str):
        try:
            with open(resource_path("examples", name), encoding="utf-8") as f:
                self.editor.set(f.read())
        except OSError as exc:
            messagebox.showerror("Example", str(exc))
            return
        self.example_var.set(name)
        self.current_file = None
        self.assemble()

    def open_file(self, path: str | None = None):
        if path is None:
            path = filedialog.askopenfilename(filetypes=[("Assembly", "*.asm *.txt *.sic"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as f:
                self.editor.set(f.read())
        except OSError as exc:
            messagebox.showerror("Open", str(exc))
            return
        self.current_file = path
        self.title(f"SIC / SIC-XE Assembler & Tracer - {os.path.basename(path)}")
        self.assemble()

    def save_file(self, ask: bool = False):
        path = self.current_file
        if ask or not path:
            path = filedialog.asksaveasfilename(defaultextension=".asm",
                                                filetypes=[("Assembly", "*.asm"), ("Text", "*.txt")])
            if not path:
                return
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.editor.get())
        except OSError as exc:
            messagebox.showerror("Save", str(exc))
            return
        self.current_file = path
        self.status.configure(text=f"Saved {path}")

    def export(self):
        if not self.result:
            return
        d = filedialog.askdirectory(title="Folder for output files")
        if not d:
            return
        try:
            paths = write_all(self.result, d, self.sim, self._hte_style())
        except OSError as exc:
            messagebox.showerror("Export", str(exc))
            return
        messagebox.showinfo("Export", "Written:\n" + "\n".join(os.path.basename(p) for p in paths))

    def show_help(self):
        messagebox.showinfo("Help", (
            "1. Write your program on the left (or Open a file / pick one from Examples).\n"
            "2. Press  ▶ Assemble  (F5).\n"
            "3. Look at the tabs:\n"
            "     1. Pass 1   - addresses, SYMTAB, OPTAB, LITTAB\n"
            "     2. Pass 2   - object code and the H/T/M/E records\n"
            "     3. Run      - execute it step by step (Step = F10, Back = F9)\n\n"
            "Click any row to see how it was calculated.\n\n"
            "Line format:  LABEL  OPCODE  OPERAND  comment\n"
            "  - a line that starts with a space has no label\n"
            "  - a line that starts with '.' is a comment\n"
            "  - SIC/XE: +op, #value, @address, BUFFER,X, BASE\n\n"
            "Machine, HTE style, theme and export are in  ⚙ Settings."))

    def _hte_style(self) -> str:
        return "beck" if self.style_var.get().startswith("Beck") else "lecture"

    # -------------------------------------------------------------- assemble
    def assemble(self):
        mode = {"Auto": None, SIC: SIC, SICXE: SICXE}[self.mode_var.get()]
        try:
            self.result = assemble(self.editor.get(), mode)
        except Exception as exc:     # never let the GUI die on unexpected input
            messagebox.showerror("Assembler", f"Internal error: {exc}")
            return
        res = self.result
        self._fill_pass1()
        self._fill_tables()
        self._fill_pass2()
        self._show_object_program()
        self._fill_errors()
        self.editor.text.tag_remove("error", "1.0", "end")
        for d in res.errors:
            self.editor.mark_line("error", d.line_no, clear=False)
        n_err, n_warn = len(res.errors), len(res.warnings)
        if n_err:
            self.summary.configure(text=f"{res.mode}   •   {n_err} error(s) - fix them to continue")
        else:
            self.summary.configure(text=f"{res.mode}   •   no errors   •   length {h(res.length)}h "
                                        f"({res.length} bytes)")
        self.status.configure(text=f"Assembled: {len(res.symtab)} symbols, {n_err} error(s), {n_warn} warning(s)")

        used = {o.mnemonic for o in res.optab_used}
        if "RD" in used:
            self.input_row.pack(fill="x", pady=(8, 0), before=self.run_body)
        else:
            self.input_row.pack_forget()
        if "WD" in used:
            self.output_frame.pack(fill="x")
        else:
            self.output_frame.pack_forget()
        if res.littab:
            self.lit_frame.pack(fill="both", expand=True, before=self.prog_info)
        else:
            self.lit_frame.pack_forget()
        self.reset_sim()
        self.after_idle(_restore_splits)

    def _fill_pass1(self):
        t = self.p1_tree
        t.delete(*t.get_children())
        self._p1_rows = {}
        for k, ln in enumerate(l for l in self.result.lines if l.kind != "comment" or l.note):
            iid = t.insert("", "end", values=(ln.source.line_no if ln.kind != "literal" else "", h(ln.loc) if ln.loc is not None else "",
                                              ln.label, ln.mnemonic, ln.operand),
                           tags=("odd",) if k % 2 else ())
            self._p1_rows[iid] = ln
        set_text(self.p1_note, f"Program length = {h(self.result.start + self.result.length)} - "
                               f"{h(self.result.start)} = {h(self.result.length)}h")

    def _on_p1_select(self, _):
        sel = self.p1_tree.selection()
        if not sel:
            return
        ln = self._p1_rows[sel[0]]
        set_text(self.p1_note, ln.note or "(no address assigned)")
        if ln.kind != "literal":
            self.editor.mark_line("select_line", ln.source.line_no)

    def _fill_tables(self):
        res = self.result
        for tree in (self.sym_tree, self.op_tree, self.lit_tree):
            tree.delete(*tree.get_children())
        for k, s in enumerate(res.symtab.values()):
            self.sym_tree.insert("", "end", values=(s.name, h(s.value), "relative" if s.relative else "absolute"),
                                 tags=("odd",) if k % 2 else ())
        for k, o in enumerate(res.optab_used):
            fmt = "3/4" if o.fmt == 3 and res.mode == SICXE else str(o.fmt)
            self.op_tree.insert("", "end", values=(o.mnemonic, f"{o.opcode:02X}", fmt, o.effect),
                                tags=("odd",) if k % 2 else ())
        for l in res.littab:
            self.lit_tree.insert("", "end", values=(l.name, l.data.hex().upper(), l.length,
                                                    h(l.address) if l.address is not None else "?"))
        op = res.object_program
        set_text(self.prog_info,
                 f"Machine        : {res.mode}\n"
                 f"Program name   : {res.program_name or '(none)'}\n"
                 f"Start address  : {h(res.start)}\n"
                 f"Program length : {h(res.length)}h ({res.length} bytes)\n"
                 f"Execution entry: {h(res.entry)}\n"
                 f"Text records   : {len(op.text)}, modification records: {len(op.mods)}")

    def _fill_pass2(self):
        t = self.p2_tree
        t.delete(*t.get_children())
        self._p2_rows = {}
        err_lines = {d.line_no for d in self.result.errors}
        for k, ln in enumerate(l for l in self.result.lines if l.kind != "comment"):
            obj = ln.obj_hex or ("No obj. code" if ln.source.mnemonic in ("RESW", "RESB") else "")
            tags = ("error",) if ln.kind != "literal" and ln.source.line_no in err_lines else (("odd",) if k % 2 else ())
            iid = t.insert("", "end", values=(ln.source.line_no if ln.kind != "literal" else "",
                                              h(ln.loc) if ln.loc is not None else "",
                                              ln.label, ln.mnemonic, ln.operand, obj), tags=tags)
            self._p2_rows[iid] = ln
        set_text(self.p2_note, "Select an instruction to see: opcode bits, n i x b p e flags, "
                               "target address and displacement calculation.")

    def _on_p2_select(self, _):
        sel = self.p2_tree.selection()
        if not sel:
            return
        ln = self._p2_rows[sel[0]]
        head = f"{h(ln.loc) if ln.loc is not None else ''}  {ln.label} {ln.mnemonic} {ln.operand}".strip()
        errs = [str(d) for d in self.result.errors if ln.kind != "literal" and d.line_no == ln.source.line_no]
        body = "\n".join(f"  {i + 1}. {e}" for i, e in enumerate(ln.explanation)) or "  (no object code)"
        set_text(self.p2_note, head + "\n\n" + body + ("\n\n" + "\n".join(errs) if errs else ""))
        if ln.kind != "literal":
            self.editor.mark_line("select_line", ln.source.line_no)

    def _show_object_program(self):
        if not self.result:
            return
        style = self._hte_style()
        w = self.obj_text
        w.configure(state="normal")
        w.delete("1.0", "end")
        for line in self.result.object_program.format(style):
            w.insert("end", line + "\n", line[0].lower())
        w.insert("end", "\n\n" + object_program_explained(self.result, style, include_records=False))
        w.configure(state="disabled")

    def _fill_errors(self):
        """Show the problems bar above the editor, or hide it when there are none."""
        t = self.err_tree
        t.delete(*t.get_children())
        self._err_rows = {}
        diags = self.result.diagnostics
        for d in diags:
            label = "ERROR" if d.severity == "error" else "warning"
            iid = t.insert("", "end", values=(d.line_no or "", f"{label}: {d.message}"),
                           tags=("error",) if d.severity == "error" else ())
            self._err_rows[iid] = d
        if not diags:
            self.banner.pack_forget()
            return
        n_err = len(self.result.errors)
        kind = "Banner" if n_err else "WarnBanner"
        self.banner.configure(style=f"{kind}.TFrame")
        self.banner_label.configure(style=f"{kind}.TLabel", text=(
            f"{n_err} error(s) - click one to jump to its line" if n_err
            else f"{len(diags)} warning(s) - the program still assembles"))
        t.configure(height=min(len(diags), 4))
        self.banner.pack(fill="x", padx=10, pady=(0, 6), before=self.main)

    def _on_err_select(self, _):
        sel = self.err_tree.selection()
        if sel:
            self.editor.mark_line("select_line", self._err_rows[sel[0]].line_no)

    # -------------------------------------------------------------- simulator
    def _parse_devices(self):
        from .__main__ import parse_devices
        return parse_devices(self.dev_var.get())

    def reset_sim(self):
        self.sim = None
        self.pos = 0
        self.steps_tree.delete(*self.steps_tree.get_children())
        self.watch_tree.delete(*self.watch_tree.get_children())
        self.editor.mark_line("exec", None)
        if not self.result or not self.result.ok:
            set_text(self.step_text, "Fix the errors shown in the red bar first - the program cannot run yet.")
            self.step_label.configure(text="Step 0 of 0")
            self.step_title.configure(text="Not ready")
            self.step_sub.configure(text="")
            return
        try:
            max_steps = int(self.max_var.get())
            if max_steps <= 0:
                raise ValueError("Max steps must be positive")
            self.sim = Simulator(self.result, self._parse_devices(), max_steps)
            self.sim.run()
        except (SimulationError, ValueError) as exc:
            set_text(self.step_text, f"Cannot simulate: {exc}")
            self.sim = None
            return
        for st in self.sim.steps:
            summary = "; ".join(f"{k}={format_register(k, v[1]).split(' ')[0]}" for k, v in st.reg_changes.items() if k != "PC")
            if st.mem_writes:
                summary += ("; " if summary else "") + "; ".join(f"M[{h(a, 6)}]={n.hex().upper()}" for a, _, n in st.mem_writes)
            if st.halt:
                summary += ("; " if summary else "") + "HALT"
            self.steps_tree.insert("", "end", iid=str(st.index), values=(st.index, h(st.address, 6),
                                                                         st.source or st.mnemonic, summary))
        self.watch_items = self._collect_variables()
        self._setup_memory_view()
        self.scale.configure(to=max(len(self.sim.steps), 1))
        self.goto_step(0)

    def _collect_variables(self) -> list[tuple[str, int, str, int]]:
        """(name, address, kind, length) for every labelled data area.

        Unlabelled WORD/BYTE/RESW/RESB lines that follow a label belong to it,
        so ``ARR WORD 12`` followed by four ``WORD`` lines is one 5-word array.
        """
        items: list[list] = []
        current: list | None = None
        for ln in self.result.lines:
            if ln.kind == "comment":
                continue
            mn = ln.source.mnemonic
            is_data = ln.kind == "directive" and mn in ("WORD", "RESW", "BYTE", "RESB")
            if is_data and ln.source.label and ln.loc is not None:
                kind = "word" if mn in ("WORD", "RESW") else "byte"
                current = [ln.source.label, ln.loc, kind, ln.length]
                items.append(current)
            elif is_data and current is not None and ln.loc == current[1] + current[3]:
                current[3] += ln.length
                if mn in ("BYTE", "RESB"):
                    current[2] = "byte"
            else:
                current = None
        return [tuple(x) for x in items if x[3] > 0]

    def _variable_value(self, addr: int, kind: str, length: int) -> str:
        mem, init = self.view_mem, self.view_init
        if kind == "word" and length % 3 == 0:
            words = []
            for a in range(addr, addr + min(length, 3 * 8), 3):
                if all(init[a:a + 3]):
                    v = int.from_bytes(mem[a:a + 3], "big")
                    words.append(f"{v - (1 << 24) if v & 0x800000 else v}")
                else:
                    words.append("--")
            if length == 3:
                return "--" if words[0] == "--" else f"{words[0]}  ({h(int.from_bytes(mem[addr:addr + 3], 'big'), 6)})"
            more = " ..." if length > 3 * 8 else ""
            return ", ".join(words) + more
        shown = range(addr, addr + min(length, 16))
        hexes = " ".join(f"{mem[a]:02X}" if init[a] else "--" for a in shown)
        text = "".join(chr(mem[a]) if init[a] and 32 <= mem[a] < 127 else "." for a in shown)
        more = " ..." if length > 16 else ""
        return f"'{text}'{more}   {hexes}" if any(init[a] for a in shown) else "-- (not initialised)"

    def _fill_watch(self, st) -> None:
        t = self.watch_tree
        t.delete(*t.get_children())
        writes = [(a, len(n)) for a, _, n in st.mem_writes] if st else []
        for k, (name, addr, kind, length) in enumerate(self.watch_items):
            changed = any(a < addr + length and addr < a + n for a, n in writes)
            tags = ("chg",) if changed else (("odd",) if k % 2 else ())
            t.insert("", "end", values=(name, h(addr), self._variable_value(addr, kind, length)), tags=tags)

    def _setup_memory_view(self):
        res = self.result
        start = res.start - res.start % BYTES_PER_ROW
        end = res.start + max(res.length, 1)
        rows = min((end - start + BYTES_PER_ROW - 1) // BYTES_PER_ROW, MAX_MEMORY_ROWS)
        self.mem_base, self.mem_rows = start, rows
        self.view_mem = bytearray(self.sim.initial_memory)
        self.view_init = bytearray(self.sim.initial_initialized)
        self.mem_text.configure(state="normal")
        self.mem_text.delete("1.0", "end")
        self.mem_text.insert("end", "\n".join(self._mem_row(r) for r in range(rows)))
        self.mem_text.configure(state="disabled")
        self.highlighted_rows = set()

    def _mem_row(self, r: int) -> str:
        addr = self.mem_base + r * BYTES_PER_ROW
        cells, chars = [], []
        for a in range(addr, addr + BYTES_PER_ROW):
            if a >= len(self.view_mem):
                cells.append("  ")
                chars.append(" ")
            elif not self.view_init[a]:
                cells.append("--")
                chars.append(" ")
            else:
                v = self.view_mem[a]
                cells.append(f"{v:02X}")
                chars.append(chr(v) if 32 <= v < 127 else ".")
        return f"{addr:06X}  " + " ".join(cells) + "  |" + "".join(chars) + "|"

    def _mem_index(self, addr: int) -> str | None:
        r = (addr - self.mem_base) // BYTES_PER_ROW
        if not 0 <= r < self.mem_rows:
            return None
        c = 8 + 3 * ((addr - self.mem_base) % BYTES_PER_ROW)
        return f"{r + 1}.{c}"

    def _refresh_rows(self, rows: set[int]):
        self.mem_text.configure(state="normal")
        for r in sorted(rows):
            if 0 <= r < self.mem_rows:
                self.mem_text.delete(f"{r + 1}.0", f"{r + 1}.end")
                self.mem_text.insert(f"{r + 1}.0", self._mem_row(r))
        self.mem_text.configure(state="disabled")

    def _rows_of(self, addr: int, n: int) -> set[int]:
        return {(a - self.mem_base) // BYTES_PER_ROW for a in range(addr, addr + n)}

    def _apply(self, st, forward: bool):
        for addr, old, new in (st.mem_writes if forward else reversed(st.mem_writes)):
            self.view_mem[addr:addr + len(new)] = new if forward else old

    def _replay_to(self, k: int):
        self.view_mem = bytearray(self.sim.initial_memory)
        self.view_init = bytearray(self.sim.initial_initialized)
        for st in self.sim.steps[:k]:
            self._apply(st, True)
            for addr, _, new in st.mem_writes:
                self.view_init[addr:addr + len(new)] = b"\x01" * len(new)

    def step_forward(self):
        if self.sim and self.pos < len(self.sim.steps):
            self.goto_step(self.pos + 1)

    def step_back(self):
        if self.sim and self.pos > 0:
            self.goto_step(self.pos - 1)

    def goto_step(self, k: int):
        if not self.sim:
            return
        k = max(0, min(k, len(self.sim.steps)))
        changed_rows = set(self.highlighted_rows)
        if k == self.pos + 1:
            st = self.sim.steps[k - 1]
            self._apply(st, True)
            for addr, _, new in st.mem_writes:
                self.view_init[addr:addr + len(new)] = b"\x01" * len(new)
                changed_rows |= self._rows_of(addr, len(new))
        elif k != self.pos or k == 0:
            self._replay_to(k)
            changed_rows = set(range(self.mem_rows))
        self.pos = k
        self._refresh_rows(changed_rows)
        self._show_state()

    def _show_state(self):
        sim, k = self.sim, self.pos
        total = len(sim.steps)
        self.step_label.configure(text=f"Step {k} of {total}")
        self._syncing_scale = True
        self.scale.set(k)
        self._syncing_scale = False
        regs = sim.initial_registers if k == 0 else sim.steps[k - 1].registers
        st = sim.steps[k - 1] if k else None
        if st is None:
            self.step_title.configure(text="Ready to run")
            self.step_sub.configure(text="Press Step ▶ (F10) to execute the first instruction.")
        else:
            self.step_title.configure(text=st.source or st.mnemonic)
            done = f"   •   {st.halt}" if st.halt else ""
            self.step_sub.configure(text=f"address {h(st.address, 6)}   •   object code {st.raw_hex}{done}")
        changed = set(st.reg_changes) if st else set()
        for r, lab in self.reg_labels.items():
            lab.configure(text=format_register(r, regs[r]),
                          style="RegChanged.TLabel" if r in changed and r != "PC" else "Reg.TLabel")

        # memory highlights: bytes of the step just executed and of the next instruction
        for tag in ("pc", "changed", "read"):
            self.mem_text.tag_remove(tag, "1.0", "end")
        self.highlighted_rows = set()

        def mark(tag, addr, n):
            for a in range(addr, addr + n):
                idx = self._mem_index(a)
                if idx:
                    self.mem_text.tag_add(tag, idx, f"{idx}+2c")
            self.highlighted_rows |= self._rows_of(addr, n)

        nxt = sim.steps[k] if k < total else None
        if nxt:
            mark("pc", nxt.address, len(nxt.raw))
        if st:
            for addr, n in st.mem_reads:
                mark("read", addr, n)
            for addr, _, new in st.mem_writes:
                mark("changed", addr, len(new))
        focus = (st.mem_writes[0][0] if st and st.mem_writes else (nxt.address if nxt else None))
        idx = self._mem_index(focus) if focus is not None else None
        if idx:
            self.mem_text.see(idx)
            self.mem_text.xview_moveto(0)

        w = self.step_text
        w.configure(state="normal")
        w.delete("1.0", "end")
        if st is None:
            w.insert("end", "Program loaded - nothing executed yet\n", "title")
            for line in sim.load_log:
                w.insert("end", f"  {line}\n")
            if nxt:
                w.insert("end", f"\nNext instruction: {h(nxt.address, 6)}  {nxt.source}\n")
            elif sim.halt_reason:
                w.insert("end", f"\nPROGRAM STOPPED: {sim.halt_reason}\n", "warn")
            self.editor.mark_line("exec", self.result.line_at(nxt.address).source.line_no if nxt else None)
        else:
            for i, e in enumerate(st.explanation, 1):
                w.insert("end", f"  {i}. {e}\n")
            if st.reg_changes or st.mem_writes:
                w.insert("end", "\nChanges:\n")
            for name, (old, new) in st.reg_changes.items():
                w.insert("end", f"  {name:<3}: {format_register(name, old)}  ->  {format_register(name, new)}\n",
                         "chg" if old != new else ())
            for addr, old, new in st.mem_writes:
                w.insert("end", f"  M[{h(addr, 6)}..{h(addr + len(new) - 1, 6)}]: {old.hex().upper()}  ->  "
                                f"{new.hex().upper()}\n", "chg")
            for x in st.io:
                w.insert("end", f"  I/O: {x}\n")
            for x in st.warnings:
                w.insert("end", f"  Note: {x}\n", "warn")
            if st.halt:
                w.insert("end", f"\nPROGRAM STOPPED: {st.halt}\n", "warn")
            elif nxt:
                w.insert("end", f"\nNext: {h(nxt.address, 6)}  {nxt.source}\n")
            ln = self.result.line_at(st.address)
            self.editor.mark_line("exec", ln.source.line_no if ln else None)
        w.configure(state="disabled")

        written: dict[int, bytearray] = {}
        for s in sim.steps[:k]:
            for dev, byte in s.output:
                written.setdefault(dev, bytearray()).append(byte)
        out = []
        for dev, data in sorted(written.items()):
            out.append(f"Device {dev:02X}: {data.decode('latin-1')!r}   hex: {data.hex(' ').upper()}")
        set_text(self.io_text, "\n".join(out) or "(no output yet)")
        self._fill_watch(st)

        if k:
            self.steps_tree.selection_set(str(k))
            self.steps_tree.see(str(k))
        else:
            self.steps_tree.selection_remove(self.steps_tree.selection())

    def _on_steps_select(self, _):
        sel = self.steps_tree.selection()
        if sel and int(sel[0]) != self.pos:
            self.goto_step(int(sel[0]))


def run_gui(path: str | None = None):
    """Start the application; ``path`` opens a source file (e.g. double-clicked .asm)."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    app = App()
    if path:
        app.open_file(path)
    app.mainloop()
