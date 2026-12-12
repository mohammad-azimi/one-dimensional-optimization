"""Draw the desktop charts from saved samples and solver results."""
from matplotlib.ticker import MaxNLocator


INK = "#162c44"
MUTED = "#496078"
LINE = "#dbe5ed"
SERIES = ("#226aab", "#078473", "#bd6816", "#8053a0", "#b74758",
          "#376b42", "#8d5433", "#286e80", "#6252b5")
MARKERS = ("o", "s", "^", "D", "P", "v", "X", "h", "*")
PLOT_KINDS = ("Objective", "Final brackets", "Convergence", "Evaluations")


def _axes(figure, title, xlabel, ylabel=None):
    """Keep typography, grid lines and colors consistent across all views."""
    figure.clear()
    figure.set_facecolor("white")
    ax = figure.add_subplot(111)
    ax.set_title(title, loc="left", fontsize=13, fontweight="bold", color=INK, pad=12)
    ax.set_xlabel(xlabel, color=MUTED, fontsize=10)
    if ylabel:
        ax.set_ylabel(ylabel, color=MUTED, fontsize=10)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.set_axisbelow(True)
    for location in ("top", "right"):
        ax.spines[location].set_visible(False)
    for location in ("left", "bottom"):
        ax.spines[location].set_color(LINE)
    return ax


def _legend(ax, **kwargs):
    ax.legend(fontsize=8, frameon=False, labelcolor=INK, **kwargs)


def _objective(figure, experiment, rows):
    ax = _axes(figure, "Objective and estimated minima", "x", "f(x)")
    ax.plot(experiment.sample_x, experiment.sample_y, color=INK, linewidth=1.8)
    for index, row in enumerate(rows):
        ax.scatter(row.x, row.fx, label=row.method, color=SERIES[index],
                   marker=MARKERS[index], s=46, edgecolor="white", linewidth=0.55,
                   zorder=4, alpha=0.9)
    if experiment.settings.reference_x is not None:
        ax.axvline(experiment.settings.reference_x, linestyle="--", linewidth=1.1,
                   color=MUTED, label="Reference x")
    ax.grid(alpha=0.55, color=LINE)
    _legend(ax, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2)


def _brackets(figure, experiment, rows):
    ax = _axes(figure, "Final intervals and reported midpoints", "x")
    for index, row in enumerate(rows):
        # A horizontal segment shows the retained interval; a dot shows x̂.
        ax.plot([row.left, row.right], [index, index], color=SERIES[index],
                linewidth=3.2, marker="|", markersize=11)
        ax.scatter(row.x, index, color=INK, s=22, zorder=3)
    if experiment.settings.reference_x is not None:
        ax.axvline(experiment.settings.reference_x, linestyle="--", linewidth=1.1,
                   color=MUTED, label="Reference x")
        _legend(ax, loc="best")
    ax.set_yticks(range(len(rows)), [row.method for row in rows])
    ax.set_ylim(len(rows) - 0.48, -0.55)
    ax.ticklabel_format(axis="x", useOffset=False)
    ax.grid(axis="x", color=LINE)
    ax.margins(x=0.06)


def _convergence(figure, experiment, tolerance, rows):
    ax = _axes(figure, "Interval width during the search", "Objective evaluations (search only)",
               "Interval width · log scale")
    for index, row in enumerate(rows):
        # Plot the steps actually recorded. Grid methods can jump directly
        # from the initial interval to the final two-cell bracket.
        calls, left, right = zip(*row.history)
        widths = [b - a if b > a else float("nan") for a, b in zip(left, right)]
        ax.step(calls, widths, where="post", label=row.method,
                linewidth=1.6, color=SERIES[index])
        ax.scatter(calls[-1], widths[-1], color=SERIES[index], s=28,
                   marker=MARKERS[index], zorder=3)
    target = experiment.settings.solver_delta(tolerance) * 2
    if target < float("inf"):
        ax.axhline(target, color=MUTED, linewidth=1.1, linestyle="--",
                   label="Solver width limit")
    ax.set_yscale("log")
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=7))
    ax.grid(alpha=0.65, color=LINE, which="major")
    _legend(ax, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2)


def _evaluations(figure, rows, compressed):
    ax = _axes(figure, "Function evaluation cost", "Objective evaluations")
    search = [row.search_evaluations for row in rows]
    ys = range(len(rows))
    ax.barh(ys, search, color=SERIES[:len(rows)], alpha=0.9, label="Search calls")
    ax.barh(ys, [row.total_evaluations - row.search_evaluations for row in rows],
            left=search, color="#a6b9c9", label="Reporting call")
    for index, row in enumerate(rows):
        ax.annotate(f"{row.search_evaluations:,} + 1", (row.total_evaluations, index),
                    xytext=(5, 0), textcoords="offset points", va="center",
                    fontsize=8, color=INK)
    ax.set_yticks(range(len(rows)), [row.method for row in rows])
    ax.invert_yaxis()
    if compressed:
        # Symmetric log retains zero and makes widely different costs readable.
        ax.set_xscale("symlog", linthresh=10)
        ax.set_xlabel("Objective evaluations · compressed above 10", color=MUTED)
    else:
        ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=7))
    ax.set_xlim(0, ax.get_xlim()[1] * (1.45 if compressed else 1.17))
    ax.grid(axis="x", color=LINE)
    _legend(ax, loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2)


def draw_plot(figure, kind, experiment, tolerance, *, compressed=False):
    """Refresh a figure for the selected tolerance; no objective calls are made."""
    rows = experiment.rows[tolerance]
    if kind == "Objective":
        _objective(figure, experiment, rows)
    elif kind == "Final brackets":
        _brackets(figure, experiment, rows)
    elif kind == "Convergence":
        _convergence(figure, experiment, tolerance, rows)
    elif kind == "Evaluations":
        _evaluations(figure, rows, compressed)
    else:
        raise ValueError(f"Unknown plot: {kind}")
