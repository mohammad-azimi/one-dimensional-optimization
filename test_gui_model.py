"""Verify the desktop's inputs and data contract without needing a display."""
import csv
import json
import math
from pathlib import Path
import tempfile
import unittest

from gui_model import (
    SEARCH_METHODS, WIDTH_MODE, X_ERROR_MODE, RunCancelled, compile_expression,
    export_results, read_settings, run_experiment,
)


def class_settings(**overrides):
    """Use the verified classroom case as the starting point for each test."""
    data = dict(expression="1/x + exp(x)", parameters="", a="0.5", b="1",
                tolerances="0.001", mode=WIDTH_MODE, methods=tuple(SEARCH_METHODS),
                plot_points="101", restart_indices="", reference_x="0.703467422498392")
    return read_settings(**{**data, **overrides})


class DesktopModelTests(unittest.TestCase):
    def test_class_example_meets_professors_width_and_golden_count(self):
        settings = class_settings(restart_indices="6, 8")
        experiment = run_experiment(settings)
        rows = experiment.rows[0.001]
        self.assertEqual(len(rows), 7)
        for row in rows:
            with self.subTest(method=row.method):
                self.assertLess(row.right - row.left, 0.001)
                self.assertLessEqual(row.left, settings.reference_x)
                self.assertGreaterEqual(row.right, settings.reference_x)
                self.assertEqual(row.total_evaluations, row.search_evaluations + 1)
        golden = next(row for row in rows if row.method == "Golden section")
        ratio = (math.sqrt(5) - 1) / 2
        self.assertGreaterEqual(0.5 * ratio**12, 0.001)
        self.assertAlmostEqual(golden.right - golden.left, 0.5 * ratio**13)
        self.assertEqual(len(golden.history) - 1, 13)
        self.assertEqual(golden.search_evaluations, 14)

    def test_custom_parameters_and_export_across_tolerances(self):
        settings = class_settings(
            expression="(x-center)^2 + math.log(8, 2)", parameters="center=.37",
            a="-1", b="2", tolerances="0.01; 0.001", mode=X_ERROR_MODE,
            methods=("Golden section",), reference_x="0.37",
        )
        experiment = run_experiment(settings)
        with tempfile.TemporaryDirectory() as directory:
            json_path = Path(directory) / "run.json"
            csv_path = Path(directory) / "run.csv"
            export_results(experiment, json_path)
            export_results(experiment, csv_path)
            data = json.loads(json_path.read_text(encoding="utf-8"))
            with csv_path.open(encoding="utf-8-sig", newline="") as file:
                flat = list(csv.DictReader(file))
        self.assertEqual(data["settings"]["parameters"], {"center": 0.37})
        self.assertAlmostEqual(data["reference_f"], 3.0)
        self.assertEqual(len(flat), 2)
        for row, csv_row in zip(data["results"], flat):
            self.assertLessEqual(abs(row["x"] - 0.37), row["delta"])
            self.assertEqual(row["delta"], row["requested_tolerance"])
            self.assertEqual(row["history"][-1][0], row["search_evaluations"])
            self.assertEqual(float(csv_row["width"]), row["width"])
            self.assertNotIn("history", csv_row)

    def test_expression_and_domain_checks(self):
        for expression in ("missing + x", "unknown(x)", "math.pi.denominator", "x[0]",
                           "'x' * 3", "abs(x=2)", "True", "1e309 + x"):
            with self.subTest(expression=expression):
                with self.assertRaises(ValueError):
                    compile_expression(expression, {})
        with self.assertRaisesRegex(ValueError, "not real and finite"):
            run_experiment(class_settings(a="0", reference_x=""))
        with self.assertRaisesRegex(ValueError, "reserved or repeated"):
            class_settings(parameters="x=2")

    def test_cancelled_run_and_sampled_unimodality_check(self):
        with self.assertRaises(RunCancelled):
            run_experiment(class_settings(), cancelled=lambda: True)
        # This wave contains multiple valleys in the chosen interval.
        experiment = run_experiment(class_settings(
            expression="cos(4*x)", a="-2", b="2", reference_x="",
            methods=("Uniform search",), tolerances="0.05",
        ))
        self.assertTrue(experiment.sampled_rise_then_fall)
