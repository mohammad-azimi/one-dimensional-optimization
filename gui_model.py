"""Inputs, numerical runs and exports for the desktop interface.

This module has no Tk or Matplotlib dependency. The GUI can run it on a worker
thread while the original command-line interface keeps using the same solvers.
"""
import ast
from dataclasses import asdict, dataclass
import csv
import json
import math
import operator
from pathlib import Path
import re
from typing import Callable

from algorithms import (
    Result,
    dichotomy_search,
    fibonacci_search,
    golden_section_search,
    restarted_fibonacci,
    sequential_search,
    uniform_search,
)


WIDTH_MODE = "Final interval width (epsilon)"
X_ERROR_MODE = "Absolute x error (delta)"
SEARCH_METHODS = {
    "Uniform search": uniform_search,
    "Sequential scan": sequential_search,
    "Dichotomy": dichotomy_search,
    "Golden section": golden_section_search,
    "Fibonacci": fibonacci_search,
}

# Keep the accepted expression vocabulary small and fully deterministic.
FUNCTIONS = {name: getattr(math, name) for name in (
    "sin", "cos", "tan", "asin", "acos", "atan", "exp", "sqrt", "log",
    "log10", "log2", "sinh", "cosh", "tanh",
)}
FUNCTIONS.update(abs=abs, ln=math.log)
CONSTANTS = {"pi": math.pi, "e": math.e}
BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: math.pow,
}
UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
RESERVED = {"x", "math", *FUNCTIONS, *CONSTANTS}


class RunCancelled(Exception):
    """Raised when the user stops a run before it produces a complete result."""


@dataclass(frozen=True)
class Settings:
    expression: str
    parameters: dict[str, float]
    a: float
    b: float
    tolerances: tuple[float, ...]
    tolerance_mode: str
    methods: tuple[str, ...]
    restart_indices: tuple[int, ...]
    plot_points: int
    reference_x: float | None

    def solver_delta(self, tolerance):
        # The existing solvers guarantee width <= 2*delta. Use the same
        # strict-width conversion as the recorded class example (2% margin).
        return 0.49 * tolerance if self.tolerance_mode == WIDTH_MODE else tolerance


@dataclass(frozen=True)
class Experiment:
    settings: Settings
    rows: dict[float, tuple[Result, ...]]
    sample_x: tuple[float, ...]
    sample_y: tuple[float, ...]
    reference_f: float | None
    sampled_rise_then_fall: bool


def _number(value, label):
    """Read one finite decimal or scientific-notation input."""
    try:
        number = float(value)
    except (ValueError, OverflowError) as error:
        raise ValueError(f"{label} must be a number.") from error
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite.")
    return number


def _split(field):
    """Accept comma, semicolon or whitespace separators for number lists."""
    return tuple(filter(None, re.split(r"[,;\s]+", field.strip())))


def parse_parameters(field):
    """Read optional name=value pairs so constants can be changed independently."""
    parameters = {}
    for pair in filter(None, map(str.strip, re.split(r"[,;\n]+", field))):
        name, sep, value = pair.partition("=")
        name = name.strip()
        if not sep or re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*", name) is None:
            raise ValueError("Use name=value for each parameter, e.g. center=0.37.")
        if name in RESERVED or name in parameters:
            raise ValueError(f"Parameter name {name!r} is reserved or repeated.")
        parameters[name] = _number(value, f"Parameter {name}")
    return parameters


def parse_advanced(plot_points, restart_indices, reference_x):
    """Validate the optional controls before the settings dialog is closed."""
    try:
        points = int(plot_points)
    except ValueError as error:
        raise ValueError("Plot samples must be an integer from 101 to 4001.") from error
    if not 101 <= points <= 4001:
        raise ValueError("Plot samples must be an integer from 101 to 4001.")

    try:
        indices = tuple(dict.fromkeys(int(item) for item in _split(restart_indices)))
    except ValueError as error:
        raise ValueError("Fibonacci restart indices must be integers.") from error
    if len(indices) > 4 or any(not 3 <= n <= 200 for n in indices):
        raise ValueError("Enter up to four Fibonacci restart indices from 3 to 200.")

    reference = _number(reference_x, "Reference x") if reference_x.strip() else None
    return points, indices, reference


def read_settings(*, expression, parameters, a, b, tolerances, mode, methods,
                  plot_points, restart_indices, reference_x):
    """Validate one snapshot of the form before starting the numerical work."""
    expression = expression.strip()
    if not expression:
        raise ValueError("Enter an objective function of x.")
    left, right = _number(a, "Lower bound a"), _number(b, "Upper bound b")
    if left >= right or not math.isfinite(right - left):
        raise ValueError("The interval must have a finite length and a < b.")
    accuracy = tuple(dict.fromkeys(_number(s, "Tolerance") for s in _split(tolerances)))
    if not 1 <= len(accuracy) <= 8 or any(value <= 0 for value in accuracy):
        raise ValueError("Enter one to eight positive tolerances.")
    if mode not in (WIDTH_MODE, X_ERROR_MODE):
        raise ValueError("Select how the tolerance should be interpreted.")
    if any(name not in SEARCH_METHODS for name in methods):
        raise ValueError("Select one of the listed search methods.")

    points, indices, reference = parse_advanced(plot_points, restart_indices, reference_x)
    if not methods and not indices:
        raise ValueError("Select at least one search method or Fibonacci restart.")
    if reference is not None and not left <= reference <= right:
        raise ValueError("Reference x must lie inside [a, b].")
    return Settings(expression, parse_parameters(parameters), left, right,
                    accuracy, mode, tuple(methods), indices, points, reference)


def compile_expression(expression, parameters):
    """Build a numeric function from a mathematical expression.

    Interpret only the listed syntax rather than executing the user's text as
    Python. Each accepted AST node becomes a small numeric function of x.
    """
    if len(expression) > 500:
        raise ValueError("Keep the objective expression within 500 characters.")
    try:
        tree = ast.parse(expression.replace("^", "**"), mode="eval")
    except (SyntaxError, ValueError, RecursionError) as error:
        raise ValueError("Check the objective syntax; use * for multiplication.") from error
    if sum(1 for _ in ast.walk(tree)) > 150:
        raise ValueError("The objective expression is too complex.")
    values = {**CONSTANTS, **parameters}

    def name_of(node):
        # Allow either exp(x) or math.exp(x) without exposing a Python object.
        if isinstance(node, ast.Name):
            return node.id
        if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "math"):
            return node.attr
        return None

    def build(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = _number(node.value, "Objective constant")
            return lambda x: value
        if isinstance(node, ast.Name):
            if node.id == "x":
                return lambda x: x
            if node.id not in values:
                raise ValueError(f"Unknown symbol {node.id!r}; define it as a parameter.")
            value = values[node.id]
            return lambda x: value
        if isinstance(node, ast.Attribute) and name_of(node) in CONSTANTS:
            value = CONSTANTS[name_of(node)]
            return lambda x: value
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
            left, right = build(node.left), build(node.right)
            operation = BINARY[type(node.op)]
            return lambda x: operation(left(x), right(x))
        if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY:
            operand, operation = build(node.operand), UNARY[type(node.op)]
            return lambda x: operation(operand(x))
        if isinstance(node, ast.Call) and not node.keywords:
            name = name_of(node.func)
            if name in FUNCTIONS and len(node.args) == 1:
                function, argument = FUNCTIONS[name], build(node.args[0])
                return lambda x: function(argument(x))
            if name == "log" and len(node.args) == 2:
                argument, base = map(build, node.args)
                return lambda x: math.log(argument(x), base(x))
            raise ValueError("Use a supported math function, e.g. sin(x) or exp(x).")
        raise ValueError("Use numbers, x, parameters, arithmetic and supported math functions.")

    evaluate = build(tree.body)

    def objective(x):
        try:
            value = evaluate(x)
            if math.isfinite(value):
                return value
        except (ValueError, ArithmeticError):
            pass
        raise ValueError(f"The objective is not real and finite at x = {x:.12g}.")

    return objective


def run_experiment(settings, *, cancelled: Callable[[], bool] = lambda: False,
                   progress: Callable[[str], None] = lambda message: None):
    """Run each requested method and tolerance, keeping all raw bracket histories."""
    evaluate = compile_expression(settings.expression, settings.parameters)

    def objective(x):
        if cancelled():
            raise RunCancelled()
        return evaluate(x)

    # Plot and reference calls use the objective directly, outside solver counters.
    progress("Sampling the objective…")
    a, b = settings.a, settings.b
    n = settings.plot_points - 1
    xs = (a, *(min(b, a + (b - a) * (i / n)) for i in range(1, n)), b)
    ys = tuple(objective(x) for x in xs)
    reference_f = (None if settings.reference_x is None
                   else objective(settings.reference_x))

    # A sampled rise followed by a fall is a reason to check the assumption.
    # Tiny changes at the level of floating-point rounding do not count.
    seen_rise = rise_then_fall = False
    for previous, current in zip(ys, ys[1:]):
        slack = 8 * max(math.ulp(previous), math.ulp(current))
        if current > previous + slack:
            seen_rise = True
        if seen_rise and current < previous - slack:
            rise_then_fall = True
            break

    jobs = [(name, SEARCH_METHODS[name], ()) for name in settings.methods]
    jobs += [(f"Fibonacci restart F{n}", restarted_fibonacci, (n,))
             for n in settings.restart_indices]
    results = {}
    for tolerance in settings.tolerances:
        delta = settings.solver_delta(tolerance)
        rows = []
        for name, method, extra in jobs:
            progress(f"{name} · tolerance {tolerance:g}")
            try:
                row = method(objective, a, b, delta, *extra)
            except (ValueError, ArithmeticError) as error:
                raise ValueError(f"{name}, tolerance {tolerance:g}: {error}") from error
            if settings.tolerance_mode == WIDTH_MODE and not row.right - row.left < tolerance:
                raise ValueError(f"{name} did not reach the requested strict interval width.")
            rows.append(row)
        results[tolerance] = tuple(rows)

    return Experiment(settings, results, xs, ys, reference_f, rise_then_fall)


def export_results(experiment, destination):
    """Export all tolerance groups; JSON also retains the full search histories."""
    path = Path(destination)
    settings = experiment.settings
    data = asdict(settings)
    csv_metadata = {
        "expression": settings.expression,
        "parameters": json.dumps(settings.parameters),
        "initial_a": settings.a, "initial_b": settings.b,
        "tolerance_mode": settings.tolerance_mode, "reference_x": settings.reference_x,
    }
    records = []
    for tolerance, rows in experiment.rows.items():
        for row in rows:
            record = {"requested_tolerance": tolerance, **row.to_dict()}
            record["width"] = row.right - row.left
            record["bracket_updates"] = len(row.history) - 1
            if settings.reference_x is not None:
                record["absolute_reference_difference"] = abs(row.x - settings.reference_x)
            records.append(record)
    if path.suffix.lower() == ".json":
        payload = {"settings": data, "reference_f": experiment.reference_f,
                   "sampled_rise_then_fall": experiment.sampled_rise_then_fall,
                   "results": records}
        path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    elif path.suffix.lower() == ".csv":
        flat = [{**csv_metadata, **{k: v for k, v in record.items() if k != "history"}}
                for record in records]
        # The BOM lets Windows spreadsheet applications recognize UTF-8.
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=list(flat[0]))
            writer.writeheader()
            writer.writerows(flat)
    else:
        raise ValueError("Choose a .csv or .json file.")
