"""Default problem for CLI runs and the desktop's project example preset."""
import math


def objective_function(x):
    """A nonquadratic, strictly unimodal example."""
    # Both nonconstant terms increase with |t|, so t=0 is the unique minimum.
    t = x - math.sqrt(2.0)
    return 1.0 + t**2 + 0.2 * t**4


# CLI defaults: interval endpoints and absolute midpoint-error tolerances.
A = -2.0
B = 5.0
DELTAS = (0.1, 0.01, 0.001)
DESCRIPTION = "f(x) = 1 + (x - sqrt(2))^2 + 0.2*(x - sqrt(2))^4"

# Reference values are used to validate the results and annotate plots.
# Set both to None when the new problem's exact answer is unknown.
REFERENCE_X = math.sqrt(2.0)
REFERENCE_F = 1.0
