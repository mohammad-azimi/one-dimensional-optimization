# One Dimensional Derivative Free Optimization

Individual programming project for **Methods of Optimization and Decision Making**.

The project implements uniform search, a sequential grid scan, dichotomy,
golden section, and Fibonacci search. All five receive an arbitrary Python
function, interval, and tolerance. No optimizer library or derivative is used.

## Desktop interface on Windows CMD

Open CMD in the project folder (the folder containing `main.py`). For a new
environment, install the plotting dependency once:

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If the project already has a working `.venv`, launch the interface directly:

```bat
.venv\Scripts\python.exe run_gui.py
```

The interface opens with the original course case. Choose **Class exercise 3**
for `1/x + exp(x)` on `[0.5, 1]`, or enter the next objective yourself:

1. Edit the expression in `x` and the interval endpoints. For named constants,
   write an expression such as `(x - center)^2 + offset` and enter
   `center=0.37, offset=2` in **Parameters**. Open **Syntax** for supported
   operators and functions. Use radians and decimal points.
2. Select the stopping criterion. Use **Final interval width (epsilon)** for
   the classroom condition `b_final - a_final < epsilon`. The desktop passes
   `delta = 0.49 * epsilon` to the existing solvers and checks the final width.
   Use **Absolute x error (delta)** to reproduce the original report.
   Enter several tolerances separated by commas to compare accuracy levels.
3. Select methods and click **Run optimization**. **Advanced settings** also
   accepts a comparison point, a plot sample count, and optional indices for
   Fibonacci restarts. A reference point has no effect on the search and is
   cleared when the objective or its parameters change.
4. Choose the displayed tolerance above the table. Click a method and
   open **Step history** to see its retained intervals and actual search
   counts. **Updates** counts recorded bracket changes; for grid methods it
   does not count individual grid samples.
5. Use the other tabs for the objective with estimates, final brackets,
   convergence, and function evaluation counts. The toolbar can zoom, pan,
   or save the active plot as a PNG. **Export data** saves all tolerances to
   CSV or JSON. JSON retains the full bracket history.

For class exercise 3, the Golden section row should show 13 updates, 14 search
calls, and 15 total calls. The final width is about `0.000959689`. The extra
call reports the objective value at the midpoint. Plot samples and reference
comparisons are excluded from both counters.

## Command-line runs

The CLI, its output format, and the original algorithms remain available:

```bat
.venv\Scripts\python.exe main.py
.venv\Scripts\python.exe research.py
.venv\Scripts\python.exe -m unittest -v
```

Python 3.10 or newer is required. Tkinter is included in the standard Python
installer for Windows. Matplotlib is needed for the desktop and plots. The
solvers and unit tests use the standard library.

For numerical results without installing plotting packages:

```bat
.venv\Scripts\python.exe main.py --no-plots
```

## What to open for the presentation

- `report/Optimization_Report.pdf` or the editable Word version.
- `results/objective.png` for the graph.
- `results/results.txt` for both experiment tables.
- `algorithms.py` for the five methods, bracket logic, and evaluation counter.
- `run_gui.py` for the desktop interface and its result views.
- `gui_model.py` for expressions, input validation, and numerical runs.
- `gui_plots.py` for the desktop charts.
- `problem.py` for the CLI's replaceable problem definition.

## Live change in class

In the desktop interface, enter the new inputs and run again. For a CLI
demonstration, edit `problem.py`: `objective_function`, `A`, `B`, `DELTAS`, and the
display label `DESCRIPTION`. Set `REFERENCE_X` and `REFERENCE_F` to `None`
unless the exact answer for the new objective is known. These two values are
used only for validation and figures; the algorithms never read them.

Save the file and run:

```bat
.venv\Scripts\python.exe main.py --output results_live
```

You may also change the interval or requested accuracies from CMD:

```bat
.venv\Scripts\python.exe main.py --a -2 --b 5 --delta 0.1 0.01 0.001 --output results_live
```

Example of a different problem to rehearse:

```python
def objective_function(x):
    return (x - 0.37)**2 + 2.0

A = -1.0
B = 2.0
DELTAS = (0.1, 0.01, 0.001)
DESCRIPTION = "f(x) = (x - 0.37)^2 + 2"
REFERENCE_X = 0.37
REFERENCE_F = 2.0
```

Restore the original example before presenting the supplied report. Running
the program regenerates numerical outputs and plots, but does not rewrite
the Word/PDF report automatically.

## Accuracy and counting conventions

`delta` is an absolute tolerance in the **location x**, not in the objective
value. Each method returns a bracket `[left, right]` of width at most
`2*delta`, then reports its midpoint. Under strict unimodality and reliable
function comparisons, the midpoint error is at most `delta`.

Uniform and sequential search use a grid step no larger than `delta`.
Dichotomy uses two probes separated by `0.1*delta`. Fibonacci uses
`F[0]=0, F[1]=1` and a final perturbation of `0.01*initial_width/F[n]`;
the selected horizon includes this extra width in its stopping guarantee.

`N search` counts actual objective evaluations during the search.
`N total = N search + 1` includes one final evaluation at the reported
midpoint, consistently for every method. This reporting call is deliberately
counted even when the midpoint was sampled earlier. Plotting, validation,
and independent runs use separate evaluations outside these counters.
Golden and Fibonacci reuse stored values inside their search loops.

The output rounds x according to delta, with one guard decimal. The
guarantee applies to the unrounded midpoint. `results.json` retains full
precision for reproducibility. Printed equal values of f(x) can hide small
differences; consult the error or bracket before drawing a conclusion.

## Sequential search convention

Here, "sequential scan" means a left-to-right scan of the same grid as
uniform search, stopping at the first non-decreasing value and retaining
the neighboring bracket. It is not an expanding-step bracketing algorithm.
Check this definition against the lecturer's exact slide or pseudocode.

## Additional research

`python main.py` compares one long Fibonacci run with restarted searches
whose maximum stage indices are 6 and 8. A restart continues on the retained
interval and discards previously stored values. The last stage can use a
shorter horizon. Only the final midpoint is evaluated for reporting.

`python research.py` compares golden section, one F15 pass, and two F8
passes, each with exactly 14 search evaluations. Results are stored in
`results/fixed_budget.json`. This separates interval efficiency from lucky
closeness of an estimate to the exact answer.

## Validation and limits

`python -m unittest -v` checks accuracy and accounting, Fibonacci budgets,
boundary minima, ties, invalid inputs, and already small intervals. The
desktop tests also check expression handling, strict interval width for the
class example, and export of bracket history.

The guarantees assume a deterministic, finite, strictly unimodal objective.
A graph supports the example but cannot prove an arbitrary function is
unimodal. Multimodal or noisy functions need a different analysis. Extremely
small tolerances can fail because different function values become
indistinguishable in floating-point arithmetic. The desktop flags a sampled
rise followed by a fall as a reason to check unimodality. An evaluation cap
limits the number of grid samples.

## Sources

1. University of Illinois Urbana-Champaign, CS 357, *Optimization*, Spring 2023.
   https://courses.physics.illinois.edu/cs357/sp2023/notes/ref-15-opt_nd.html
2. E. Bertolazzi, University of Trento, *One-Dimensional Minimization*, May 2008.
   https://e.bertolazzi.dii.unitn.it/corso-PHD/AA2007_2008_UOPT/lucidi/slides-m1D-1x2.pdf
3. M. Avriel and D. J. Wilde, *Optimality Proof for the Symmetric Fibonacci
   Search Technique*, The Fibonacci Quarterly 4(3), 1966, pp. 265-269.
   https://www.fq.math.ca/Scanned/4-3/avriel.pdf

The formulas for the selected objective, the error convention, the terminal
perturbation bound, and all numerical tables are derived or computed in this
project. The implementation is written directly in Python, without copying
an optimizer library implementation.
