"""Tkinter desktop workbench for derivative-free one-dimensional search."""
import math
from pathlib import Path
from queue import Empty, Queue
import re
import sys
from threading import Event, Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure

import problem
from gui_model import (
    SEARCH_METHODS, WIDTH_MODE, X_ERROR_MODE, RunCancelled, export_results,
    parse_advanced, read_settings, run_experiment,
)
from gui_plots import PLOT_KINDS, draw_plot


BG, WHITE, LINE = "#eef3f8", "#ffffff", "#d9e3ed"
NAVY, INK, MUTED = "#12273e", "#17324d", "#49647d"
ACCENT, ACCENT_DARK = "#165fa8", "#104d8b"
FONT = "Segoe UI" if sys.platform == "win32" else "Helvetica"
MONO = "Consolas" if sys.platform == "win32" else "Courier"
CUSTOM = "Custom inputs"
DEFAULT_PRESET = "Project example"

# Only confirmed classroom values are built into the interface. Any other
# exercise is entered through the same expression, bounds and tolerance fields.
PRESETS = {
    DEFAULT_PRESET: (
        problem.DESCRIPTION.removeprefix("f(x) = "), "", str(problem.A),
        str(problem.B), ", ".join(map(str, problem.DELTAS)), X_ERROR_MODE,
        "" if problem.REFERENCE_X is None else str(problem.REFERENCE_X),
    ),
    "Class exercise 3": (
        "1/x + exp(x)", "", "0.5", "1.0", "0.001", WIDTH_MODE,
        "0.703467422498392",
    ),
    "Quadratic with parameters": (
        "(x - center)^2 + offset", "center=0.37, offset=2", "-1", "2",
        "0.001", WIDTH_MODE, "0.37",
    ),
}


def _styles(root):
    """Apply one color and typography system to inputs, tables and tabs."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    root.configure(background=BG)
    style.configure(".", font=(FONT, 10), background=WHITE, foreground=INK)
    style.configure("Page.TFrame", background=BG)
    style.configure("Card.TFrame", background=WHITE, relief="flat")
    style.configure("Header.TFrame", background=NAVY)
    style.configure("Header.TLabel", background=NAVY, foreground=WHITE,
                    font=(FONT, 21, "bold"))
    style.configure("HeaderSub.TLabel", background=NAVY, foreground="#c1d5e7",
                    font=(FONT, 10))
    style.configure("Index.TLabel", foreground=ACCENT, font=(FONT, 9, "bold"))
    style.configure("Title.TLabel", font=(FONT, 15, "bold"))
    style.configure("Hint.TLabel", foreground=MUTED, font=(FONT, 9))
    style.configure("Status.TLabel", background=BG, foreground=MUTED, font=(FONT, 9))
    style.configure("Warning.TLabel", foreground="#915b16", font=(FONT, 9, "bold"))
    style.configure("Error.TLabel", background=BG, foreground="#a72f42",
                    font=(FONT, 9, "bold"))
    style.configure("TEntry", padding=(7, 5), fieldbackground=WHITE)
    style.configure("TCombobox", padding=(6, 4), fieldbackground=WHITE)
    style.map("TCombobox", fieldbackground=[("readonly", WHITE)],
              selectbackground=[("readonly", WHITE)], selectforeground=[("readonly", INK)])
    style.configure("TButton", padding=(10, 6), borderwidth=1)
    style.configure("Run.TButton", background=ACCENT, foreground=WHITE,
                    font=(FONT, 10, "bold"), padding=(12, 9))
    style.map("Run.TButton", background=[("disabled", "#d2dee9"), ("active", ACCENT_DARK)],
              foreground=[("disabled", "#5a7188")])
    style.configure("TCheckbutton", padding=(0, 0))
    style.configure("Treeview", rowheight=23, fieldbackground=WHITE, borderwidth=0,
                    font=(FONT, 9))
    style.configure("Treeview.Heading", background="#e6eef7", foreground=INK,
                    font=(FONT, 9, "bold"), padding=(3, 5), relief="flat")
    style.map("Treeview", background=[("selected", "#cfebff")],
              foreground=[("selected", INK)])
    style.configure("TNotebook", background=WHITE, borderwidth=0, tabmargins=(0, 2, 0, 0))
    style.configure("TNotebook.Tab", padding=(10, 6), background="#e6eef7",
                    font=(FONT, 9))
    style.map("TNotebook.Tab", background=[("selected", WHITE)],
              foreground=[("selected", ACCENT_DARK)])
    style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=LINE)


def _table(parent, columns, *, height=5, horizontal=False):
    """Attach scrollbars so full precision remains accessible in smaller windows."""
    frame = ttk.Frame(parent, style="Card.TFrame")
    frame.columnconfigure(0, weight=1)
    frame.rowconfigure(0, weight=1)
    keys = [key for key, _, _ in columns]
    tree = ttk.Treeview(frame, columns=keys, show="headings", height=height,
                        selectmode="browse")
    tree.grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    scroll.grid(row=0, column=1, sticky="ns")
    tree.configure(yscrollcommand=scroll.set)
    if horizontal:
        bar = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        bar.grid(row=1, column=0, sticky="ew")
        tree.configure(xscrollcommand=bar.set)
    for key, title, size in columns:
        tree.heading(key, text=title)
        minimum = size if key == keys[0] else min(size, 56)
        tree.column(key, width=size, minwidth=minimum,
                    stretch=key == keys[0], anchor="w" if key == keys[0] else "e")
    tree.tag_configure("alternate", background="#f3f7fb")
    return frame, tree


def _approx(value, delta):
    # One extra decimal beyond the requested x precision; the details pane
    # and exports still retain the original number.
    places = min(12, max(0, math.ceil(-math.log10(delta))) + 1)
    if abs(value) >= 1e9 or 0 < abs(value) < 10**(-places) / 10:
        return f"{value:.8g}"
    return f"{value:.{places}f}"


class ScrollPanel(ttk.Frame):
    """Scrollable control column, including mouse wheel over child widgets."""

    def __init__(self, parent):
        super().__init__(parent, style="Card.TFrame")
        self.canvas = tk.Canvas(self, width=320, background=WHITE, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        bar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=bar.set)
        self.content = ttk.Frame(self.canvas, style="Card.TFrame", padding=(15, 11, 12, 14))
        window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.content.bind("<Configure>", lambda _: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(
            window, width=event.width))

    def bind_wheel(self):
        def move(event):
            units = -1 if event.num == 4 or event.delta > 0 else 1
            self.canvas.yview_scroll(units * 2, "units")
            return "break"

        def attach(widget):
            for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                widget.bind(sequence, move, add="+")
            for child in widget.winfo_children():
                attach(child)

        attach(self.content)


class OptimizationApp:
    """Build the form and bind one completed numerical run to all result views."""

    def __init__(self, root):
        self.root = root
        root.title("One-dimensional optimization | Workbench")
        root.geometry("1250x830")
        root.minsize(1000, 685)
        _styles(root)

        self.experiment = None
        self.worker = None
        self.stop_event = None
        self.events = Queue()
        self.updating_form = False
        self.cancel_requested = False
        self.groups = {}
        self.result_rows = {}
        self.figures = {}
        self.initialized_plots = set()

        # Tk variables belong to the UI thread; the worker gets plain values.
        self.preset = tk.StringVar(value=DEFAULT_PRESET)
        self.expression, self.parameters, self.a, self.b = (tk.StringVar() for _ in range(4))
        self.tolerances, self.mode, self.reference_x = (tk.StringVar() for _ in range(3))
        self.plot_points = tk.StringVar(value="1401")
        self.restart_indices = tk.StringVar()
        self.search_methods = {name: tk.BooleanVar(value=True) for name in SEARCH_METHODS}
        self.status = tk.StringVar(value="Ready")
        self.mode_hint, self.advanced_hint = tk.StringVar(), tk.StringVar()
        self.tolerance_label = tk.StringVar()
        self.group = tk.StringVar()
        self.summary = tk.StringVar(value="Run the search to see bracket widths and evaluation counts.")
        self.context, self.warning = tk.StringVar(value="Displayed run"), tk.StringVar()
        self.history_summary = tk.StringVar(value="Select a result to inspect its retained intervals.")
        self.compressed = tk.BooleanVar(value=True)

        self._layout()
        for field in (self.expression, self.parameters):
            field.trace_add("write", self._objective_changed)
        for field in (self.a, self.b, self.tolerances, self.mode, self.reference_x):
            field.trace_add("write", self._input_changed)
        for field in (self.plot_points, self.restart_indices, *self.search_methods.values()):
            field.trace_add("write", self._execution_option_changed)
        self._load_preset()
        root.bind("<Control-Return>", lambda _: self._start())
        root.protocol("WM_DELETE_WINDOW", self._close)
        # Match the original CLI's course example and fill the workspace on launch.
        root.after(100, self._start)

    def _layout(self):
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(22, 12, 22, 12))
        header.pack(fill="x")
        ttk.Label(header, text="One-dimensional optimization", style="Header.TLabel").pack(anchor="w")
        ttk.Label(header, text="Derivative-free search workbench  /  Methods of Optimization and Decision Making",
                  style="HeaderSub.TLabel").pack(anchor="w", pady=(3, 0))

        body = ttk.Frame(self.root, style="Page.TFrame", padding=(12, 12, 12, 8))
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)
        left = ttk.Frame(body, style="Card.TFrame")
        left.grid(row=0, column=0, padx=(0, 12), sticky="ns")
        actions = ttk.Frame(left, style="Card.TFrame", padding=(15, 8, 15, 12))
        actions.pack(fill="x", side="bottom")
        actions.columnconfigure(0, weight=1)
        self.run_button = ttk.Button(actions, text="Run optimization", style="Run.TButton",
                                     command=self._start)
        self.run_button.grid(row=0, column=0, sticky="ew")
        self.stop_button = ttk.Button(actions, text="Stop", command=self._cancel, state="disabled")
        self.stop_button.grid(row=0, column=1, padx=(6, 0), sticky="e")
        scroll = ScrollPanel(left)
        scroll.pack(fill="both", expand=True)
        self._controls(scroll.content)
        scroll.bind_wheel()

        right = ttk.Frame(body, style="Card.TFrame", padding=(13, 11))
        right.grid(row=0, column=1, sticky="nsew")
        self._results(right)

        footer = ttk.Frame(self.root, style="Page.TFrame", padding=(14, 0, 14, 8))
        footer.pack(fill="x", side="bottom")
        self.status_text = ttk.Label(footer, textvariable=self.status, style="Status.TLabel")
        self.status_text.pack(side="left", fill="x", expand=True)
        self.progress = ttk.Progressbar(footer, mode="indeterminate", length=95)

    def _controls(self, content):
        ttk.Label(content, text="01  /  INPUTS", style="Index.TLabel").pack(anchor="w")
        box = ttk.Combobox(content, state="readonly", textvariable=self.preset,
                           values=(*PRESETS, CUSTOM))
        box.pack(fill="x", pady=(5, 0))
        box.bind("<<ComboboxSelected>>", self._load_preset)

        def entry(parent, label, variable, *, font=None):
            ttk.Label(parent, text=label).pack(anchor="w")
            widget = ttk.Entry(parent, textvariable=variable, font=font)
            widget.pack(fill="x", pady=(3, 0))
            return widget

        objective = ttk.Frame(content, style="Card.TFrame")
        objective.pack(fill="x", pady=(9, 0))
        entry(objective, "Objective  f(x)", self.expression, font=(MONO, 10))
        row = ttk.Frame(objective, style="Card.TFrame")
        row.pack(fill="x", pady=(1, 0))
        ttk.Label(row, text="Use * for products and ^ for powers.",
                  style="Hint.TLabel").pack(side="left")
        ttk.Button(row, text="Syntax", command=self._syntax_help).pack(side="right")

        params = ttk.Frame(content, style="Card.TFrame")
        params.pack(fill="x", pady=(4, 0))
        entry(params, "Parameters (optional, e.g. c=0.37)", self.parameters)

        bounds = ttk.Frame(content, style="Card.TFrame")
        bounds.pack(fill="x", pady=(9, 0))
        for column, label, field in ((0, "Lower bound  a", self.a),
                                     (1, "Upper bound  b", self.b)):
            bounds.columnconfigure(column, weight=1, uniform="bounds")
            cell = ttk.Frame(bounds, style="Card.TFrame")
            cell.grid(row=0, column=column, sticky="ew", padx=(0, 6) if column == 0 else (6, 0))
            entry(cell, label, field)

        limits = ttk.Frame(content, style="Card.TFrame")
        limits.pack(fill="x", pady=(9, 0))
        ttk.Label(limits, text="Stopping criterion").pack(anchor="w")
        ttk.Combobox(limits, state="readonly", textvariable=self.mode,
                     values=(WIDTH_MODE, X_ERROR_MODE)).pack(fill="x", pady=(3, 5))
        ttk.Label(limits, textvariable=self.tolerance_label).pack(anchor="w")
        ttk.Entry(limits, textvariable=self.tolerances).pack(fill="x", pady=(3, 2))
        ttk.Label(limits, textvariable=self.mode_hint, style="Hint.TLabel",
                  wraplength=276).pack(anchor="w")

        ttk.Separator(content).pack(fill="x", pady=9)
        ttk.Label(content, text="02  /  METHODS", style="Index.TLabel").pack(anchor="w")
        checks = ttk.Frame(content, style="Card.TFrame")
        checks.pack(fill="x", pady=(3, 1))
        for index, (name, checked) in enumerate(self.search_methods.items()):
            ttk.Checkbutton(checks, text=name, variable=checked).grid(
                row=index // 2, column=index % 2, sticky="w", padx=(0, 7), pady=1)
        ttk.Button(content, text="Advanced settings...", command=self._advanced).pack(
            fill="x", pady=(5, 3))
        ttk.Label(content, textvariable=self.advanced_hint, style="Hint.TLabel",
                  wraplength=276).pack(anchor="w")

    def _results(self, parent):
        heading = ttk.Frame(parent, style="Card.TFrame")
        heading.pack(fill="x")
        ttk.Label(heading, text="03  /  RESULTS", style="Index.TLabel").pack(side="left")
        self.export_button = ttk.Button(heading, text="Export data...", command=self._export,
                                        state="disabled")
        self.export_button.pack(side="right")
        self.group_box = ttk.Combobox(heading, textvariable=self.group, state="disabled", width=11)
        self.group_box.pack(side="right", padx=(0, 8))
        ttk.Label(heading, text="Tolerance").pack(side="right", padx=(0, 5))
        self.group_box.bind("<<ComboboxSelected>>", lambda _: self._refresh_group())
        ttk.Label(parent, textvariable=self.context, style="Title.TLabel").pack(anchor="w")
        summary_label = ttk.Label(parent, textvariable=self.summary, style="Hint.TLabel")
        summary_label.pack(anchor="w", pady=(1, 5))
        self.warning_label = ttk.Label(parent, textvariable=self.warning, style="Warning.TLabel")

        wrapper, self.table = _table(parent, (
            ("method", "Method", 138), ("x", "Estimate x", 86), ("fx", "f(x)", 91),
            ("width", "Width", 85), ("bound", "x-error bound", 92),
            ("search", "Search", 58), ("total", "Total", 54), ("updates", "Updates", 62),
        ), horizontal=True)
        wrapper.pack(fill="x")
        self.table.bind("<<TreeviewSelect>>", lambda _: self._refresh_history())

        self.views = ttk.Notebook(parent)
        self.views.pack(fill="both", expand=True, pady=(6, 0))
        for kind in PLOT_KINDS:
            page = ttk.Frame(self.views, style="Card.TFrame")
            self.views.add(page, text=kind)
            # Delay creating canvases and drawing charts until their tabs open.
            self.figures[kind] = {"page": page}
        history = ttk.Frame(self.views, style="Card.TFrame", padding=(4, 8, 4, 3))
        self.views.add(history, text="Step history")
        history_label = ttk.Label(history, textvariable=self.history_summary, justify="left",
                                  style="Hint.TLabel")
        history_label.pack(fill="x", pady=(0, 6))
        wrapper, self.history = _table(history, (
            ("step", "Update", 60), ("calls", "Search calls", 90), ("left", "Left a", 126),
            ("right", "Right b", 126), ("width", "Width", 109), ("mid", "Midpoint", 116),
        ), height=6, horizontal=True)
        wrapper.pack(fill="both", expand=True)
        self.views.bind("<<NotebookTabChanged>>", lambda _: self._show_chart())
        def rewrap(event):
            for label in (summary_label, self.warning_label, history_label):
                label.configure(wraplength=max(320, event.width - 36))

        parent.bind("<Configure>", rewrap)

    def _load_preset(self, _event=None):
        if self.preset.get() not in PRESETS:
            return
        self.updating_form = True
        fields = (self.expression, self.parameters, self.a, self.b,
                  self.tolerances, self.mode, self.reference_x)
        for field, value in zip(fields, PRESETS[self.preset.get()]):
            field.set(value)
        self.updating_form = False
        self._set_hints()
        self._mark_inputs_changed()

    def _input_changed(self, *_):
        if not self.updating_form:
            self.preset.set(CUSTOM)
            self._set_hints()
            self._mark_inputs_changed()

    def _objective_changed(self, *_):
        if not self.updating_form:
            # A reference for the previous formula is no longer applicable.
            if self.reference_x.get():
                self.reference_x.set("")
            self._input_changed()

    def _execution_option_changed(self, *_):
        if not self.updating_form:
            self._set_hints()
            self._mark_inputs_changed()

    def _mark_inputs_changed(self):
        if self.worker is None and self.experiment is not None:
            self._set_status("Inputs changed. Run again to update the displayed results.")

    def _set_hints(self):
        if self.mode.get() == WIDTH_MODE:
            self.tolerance_label.set("Width limits (comma-separated)")
            self.mode_hint.set("Requires final width < epsilon. The solver uses delta = 0.49 * epsilon.")
        else:
            self.tolerance_label.set("x tolerances (comma-separated)")
            self.mode_hint.set("Midpoint error bound: delta. Final width: at most 2 * delta.")
        parts = [f"{self.plot_points.get()} plot samples"]
        if self.restart_indices.get().strip():
            parts.append(f"Fibonacci restarts: {self.restart_indices.get()}")
        if self.reference_x.get().strip():
            parts.append("reference x set")
        self.advanced_hint.set("  ·  ".join(parts))

    def _syntax_help(self):
        messagebox.showinfo(
            "Objective syntax",
            "Enter an expression in x, such as x^2 + sin(x) or 1/x + exp(x).\n"
            "Write 2*x for multiplication and use parentheses to group terms.\n\n"
            "Functions: sin, cos, tan, asin, acos, atan, exp, sqrt, abs, "
            "log (natural or log(value, base)), ln, log2, log10, sinh, cosh, tanh. "
            "Use e and pi as constants. The math. prefix is optional for math names.\n\n"
            "Example: use (x - center)^2 + offset with parameters center=0.37, offset=2. "
            "Use a decimal point in numbers. The objective must be finite and unimodal "
            "on the selected interval. Trigonometric functions use radians.",
            parent=self.root,
        )

    def _advanced(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Advanced settings")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(background=WHITE)
        content = ttk.Frame(dialog, padding=16)
        content.pack(fill="both", expand=True)
        variables = []
        for label, src, help_text in (
            ("Plot samples", self.plot_points, "101 to 4001. Sampling does not count as search."),
            ("Fibonacci restart indices", self.restart_indices,
             "Optional upper stage indices with F[0]=0 and F[1]=1; example: 6, 8."),
            ("Reference x", self.reference_x,
             "Optional known or numerical comparison point; never used to find the solution."),
        ):
            var = tk.StringVar(value=src.get())
            variables.append(var)
            ttk.Label(content, text=label).pack(anchor="w")
            field = ttk.Entry(content, textvariable=var)
            field.pack(fill="x", pady=(2, 3))
            if len(variables) == 1:
                first = field
            ttk.Label(content, text=help_text, style="Hint.TLabel", wraplength=340).pack(
                anchor="w", pady=(0, 10))
        controls = ttk.Frame(content)
        controls.pack(fill="x", pady=(3, 0))

        def save():
            values = [var.get().strip() for var in variables]
            try:
                parse_advanced(*values)
            except ValueError as error:
                messagebox.showerror("Check settings", str(error), parent=dialog)
                return
            # Editing plot settings does not change the selected objective preset.
            reference_changed = values[2] != self.reference_x.get()
            self.updating_form = True
            for target, value in zip((self.plot_points, self.restart_indices, self.reference_x), values):
                target.set(value)
            self.updating_form = False
            if reference_changed:
                self.preset.set(CUSTOM)
            self._set_hints()
            self._mark_inputs_changed()
            dialog.destroy()

        ttk.Button(controls, text="Apply", command=save).pack(side="right")
        ttk.Button(controls, text="Cancel", command=dialog.destroy).pack(side="right", padx=6)
        dialog.bind("<Return>", lambda _: save())
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.grab_set()
        first.focus_set()

    def _set_status(self, text, *, error=False):
        self.status.set(text)
        self.status_text.configure(style="Error.TLabel" if error else "Status.TLabel")

    def _start(self):
        if self.worker is not None:
            return
        try:
            settings = read_settings(
                expression=self.expression.get(), parameters=self.parameters.get(),
                a=self.a.get(), b=self.b.get(), tolerances=self.tolerances.get(),
                mode=self.mode.get(), plot_points=self.plot_points.get(),
                restart_indices=self.restart_indices.get(), reference_x=self.reference_x.get(),
                methods=tuple(name for name, enabled in self.search_methods.items() if enabled.get()),
            )
        except ValueError as error:
            self._set_status(str(error), error=True)
            messagebox.showerror("Check inputs", str(error), parent=self.root)
            return

        self.stop_event = Event()
        self.cancel_requested = False
        self.run_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.progress.pack(side="right", padx=(10, 0))
        self.progress.start(14)
        self._set_status("Starting optimization...")

        def solve():
            # Send results via the queue. Tk and Matplotlib are updated only
            # from the main thread in _poll.
            try:
                experiment = run_experiment(
                    settings, cancelled=self.stop_event.is_set,
                    progress=lambda text: self.events.put(("progress", text)),
                )
                self.events.put(("done", experiment))
            except RunCancelled:
                self.events.put(("cancelled", None))
            except Exception as error:
                self.events.put(("error", str(error)))

        self.worker = Thread(target=solve, daemon=True)
        self.worker.start()
        self.root.after(55, self._poll)

    def _poll(self):
        try:
            while True:
                kind, data = self.events.get_nowait()
                if kind == "progress":
                    if not self.cancel_requested:
                        self._set_status(data)
                    continue
                self.worker = None
                self.progress.stop()
                self.progress.pack_forget()
                self.run_button.configure(state="normal")
                self.stop_button.configure(state="disabled")
                if kind == "cancelled" or self.cancel_requested:
                    self._set_status("Run stopped. Any previous results are still displayed.")
                elif kind == "error":
                    self._set_status(data, error=True)
                    messagebox.showerror("Optimization could not finish", data, parent=self.root)
                else:
                    self._publish(data)
                return
        except Empty:
            self.root.after(55, self._poll)

    def _cancel(self):
        if self.worker is not None:
            self.cancel_requested = True
            self.stop_event.set()
            self.stop_button.configure(state="disabled")
            self._set_status("Stopping...")

    def _publish(self, experiment):
        self.experiment = experiment
        # repr keeps nearby tolerances distinct in the selector.
        self.groups = {repr(tolerance): tolerance for tolerance in experiment.rows}
        selected = repr(min(experiment.rows))
        self.group_box.configure(values=tuple(self.groups), state="readonly")
        self.group.set(selected)
        self.export_button.configure(state="normal")
        if experiment.sampled_rise_then_fall:
            self.warning.set("The sampled curve rises and then falls. Check unimodality "
                             "before interpreting brackets as guarantees.")
            if not self.warning_label.winfo_manager():
                self.warning_label.pack(fill="x", pady=(0, 5), before=self.table.master)
        elif self.warning_label.winfo_manager():
            self.warning_label.pack_forget()
        self._refresh_group()
        count = sum(map(len, experiment.rows.values()))
        self._set_status(f"Finished {count} searches. Plot sampling is excluded from all counts.")

    def _refresh_group(self):
        if self.experiment is None:
            return
        tolerance = self.groups[self.group.get()]
        settings = self.experiment.settings
        mode = "epsilon" if settings.tolerance_mode == WIDTH_MODE else "delta"
        self.context.set(f"[{settings.a:g}, {settings.b:g}]  ·  {mode} = {tolerance:g}")
        rows = self.experiment.rows[tolerance]
        self.table.delete(*self.table.get_children())
        best = min(row.search_evaluations for row in rows)
        names = [row.method for row in rows if row.search_evaluations == best]
        winner = ", ".join(names) if len(names) <= 2 else f"{len(names)} methods tied"
        self.summary.set(f"Fewest search calls: {winner} ({best:,})  ·  Total = search + one report call")
        self.result_rows.clear()
        for index, row in enumerate(rows):
            item = self.table.insert("", "end", values=(
                row.method, _approx(row.x, row.delta), f"{row.fx:.10g}",
                f"{row.right - row.left:.7g}", f"{row.error_bound:.7g}",
                f"{row.search_evaluations:,}", f"{row.total_evaluations:,}", len(row.history) - 1,
            ), tags=("alternate",) if index % 2 else ())
            self.result_rows[item] = row
        self.table.selection_set(next(iter(self.result_rows)))
        self.initialized_plots.clear()
        self._refresh_history()
        self._show_chart()

    def _refresh_history(self):
        selection = self.table.selection()
        if not selection or selection[0] not in self.result_rows:
            return
        row = self.result_rows[selection[0]]
        settings = self.experiment.settings
        self.history.delete(*self.history.get_children())
        for index, (calls, left, right) in enumerate(row.history):
            width = right - left
            self.history.insert("", "end", values=(
                index, f"{calls:,}", f"{left:.12g}", f"{right:.12g}",
                f"{width:.10g}", f"{left + width / 2:.12g}",
            ), tags=("alternate",) if index % 2 else ())
        updates = len(row.history) - 1
        detail = (f"{row.method}  ·  x = {row.x:.13g}  ·  f(x) = {row.fx:.13g}\n"
                  f"{updates} bracket updates, {row.search_evaluations:,} search calls, "
                  f"{row.total_evaluations:,} total")
        if row.method == "Golden section" and updates > 0:
            detail += f"  ·  search = {updates} + 1"
        if row.method.startswith("Fibonacci restart"):
            detail += f"  ·  {row.stages} stages"
        detail += f"\nSolver delta = {row.delta:.8g}  ·  width = {row.right - row.left:.10g}"
        if settings.reference_x is not None:
            inside = row.left <= settings.reference_x <= row.right
            difference = abs(row.x - settings.reference_x)
            detail += (f"\nReference x = {settings.reference_x:.12g}  ·  "
                       f"|x - reference| = {difference:.8g}  ·  "
                       f"reference {'inside' if inside else 'outside'} final bracket")
        self.history_summary.set(detail)

    def _show_chart(self, force=False):
        if self.experiment is None or not self.views.select():
            return
        kind = self.views.tab(self.views.select(), "text")
        if kind not in self.figures or (kind in self.initialized_plots and not force):
            return
        view = self.figures[kind]
        if "canvas" not in view:
            self._mount_chart(kind, view)
        draw_plot(view["figure"], kind, self.experiment, self.groups[self.group.get()],
                  compressed=self.compressed.get())
        view["toolbar"].update()  # Reset zoom history when data change.
        view["canvas"].draw_idle()
        self.initialized_plots.add(kind)

    def _mount_chart(self, kind, view):
        page = view["page"]
        figure = Figure(figsize=(7, 3.2), dpi=100, layout="constrained")
        canvas = FigureCanvasTkAgg(figure, master=page)
        toolbar = NavigationToolbar2Tk(canvas, page, pack_toolbar=False)
        toolbar.pack(side="bottom", fill="x")
        canvas.get_tk_widget().pack(side="top", fill="both", expand=True)
        if kind == "Evaluations":
            ttk.Checkbutton(toolbar, text="Compressed scale", variable=self.compressed,
                            command=lambda: self._show_chart(force=True)).pack(side="right", padx=6)
        view.update(figure=figure, canvas=canvas, toolbar=toolbar)

    def _export(self):
        if self.experiment is None:
            return
        destination = filedialog.asksaveasfilename(
            parent=self.root, title="Export all tolerance groups", defaultextension=".csv",
            initialfile="optimization_results.csv",
            filetypes=(("CSV table", "*.csv"), ("JSON with history", "*.json")),
        )
        if destination:
            try:
                export_results(self.experiment, destination)
            except (OSError, ValueError) as error:
                messagebox.showerror("Export failed", str(error), parent=self.root)
            else:
                self._set_status(f"Exported all tolerance groups to {Path(destination).name}.")

    def _close(self):
        if self.stop_event is not None:
            self.stop_event.set()
        self.root.destroy()


def main():
    """Start the desktop application on an available graphical display."""
    try:
        root = tk.Tk()
    except tk.TclError as error:
        raise SystemExit(f"Could not open a graphical display: {error}") from error
    OptimizationApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
