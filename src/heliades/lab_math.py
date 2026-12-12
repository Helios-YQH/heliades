"""Image formulas written in a small subset of Python, interpreted without eval."""

import ast
import operator

import cv2
import numpy as np
from scipy import ndimage

cv2.setNumThreads(1)
Y, X = (np.indices((300, 300), dtype=np.float64) - 149.5) / 150
R = np.hypot(X, Y)
DISK = R <= 0.85
INNER = R <= 0.95
BINS = np.floor(R * 150).astype(int)
INDEX = [np.where(BINS == j) for j in range(143)]


def fields(img):
    if img.shape != (300, 300) or not np.isfinite(img).all():
        raise ValueError("require finite 300 x 300 image")
    median = np.median(img[DISK])
    if median <= 0:
        raise ValueError("invalid disk")
    intensity = img.astype(float) / median
    profile = np.array([np.median(intensity[idx]) for idx in INDEX])
    if min(profile) <= 0:
        raise ValueError("invalid radial profile")
    contrast = intensity / profile[np.minimum(BINS, 142)] - 1
    return {"I": intensity, "z": contrast, "r": R, "x": X, "y": Y, "disk": DISK}


def scalar(x, lo, hi):
    if not np.isscalar(x) or not lo <= x <= hi:
        raise ValueError(f"expected scalar in [{lo},{hi}]")
    return float(x)


def plane(a):
    if not isinstance(a, np.ndarray) or a.shape != DISK.shape:
        raise ValueError("need a 2D map")
    return a.astype(float)


def morphology(mask, radius, method):
    n = int(scalar(radius, 1, 12))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * n + 1, 2 * n + 1))
    return cv2.morphologyEx(plane(mask).astype(np.uint8), method, kernel) > 0


def areas(mask, minimum):
    _, _, stats, _ = cv2.connectedComponentsWithStats(
        (plane(mask) > 0).astype(np.uint8), connectivity=8
    )
    a = stats[1:, cv2.CC_STAT_AREA]
    return a[a >= scalar(minimum, 1, 50000)]


FUNCTIONS = {
    "mean": np.mean,
    "median": np.median,
    "std": np.std,
    "sum": np.sum,
    "abs": np.abs,
    "sqrt": np.sqrt,
    "log1p": np.log1p,
    "maximum": np.maximum,
    "minimum": np.minimum,
    "quantile": lambda a, q: np.quantile(a, scalar(q, 0, 1)),
    "clip": lambda a, lo, hi: np.clip(a, lo, hi),
    "where": np.where,
    "gauss": lambda a, s: ndimage.gaussian_filter(plane(a), scalar(s, 0.25, 15)),
    "grad": lambda a: ndimage.generic_gradient_magnitude(plane(a), ndimage.sobel),
    "laplace": lambda a: ndimage.laplace(plane(a)),
    "open_mask": lambda m, r: morphology(m, r, cv2.MORPH_OPEN),
    "close_mask": lambda m, r: morphology(m, r, cv2.MORPH_CLOSE),
    "count": lambda m, k: len(areas(m, k)),
    "area": lambda m, k: np.sum(areas(m, k)),
    "largest": lambda m, k: np.max(areas(m, k), initial=0),
}
ARITY = {k: 1 for k in FUNCTIONS}
ARITY.update(
    {
        k: 2
        for k in (
            "maximum",
            "minimum",
            "quantile",
            "gauss",
            "open_mask",
            "close_mask",
            "count",
            "area",
            "largest",
        )
    }
)
ARITY.update(clip=3, where=3)
BIN = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.BitAnd: np.logical_and,
    ast.BitOr: np.logical_or,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
}


def node(expr, env):
    child = lambda n: node(n, env)
    if isinstance(expr, ast.Name) and expr.id in env:
        return env[expr.id]
    if isinstance(expr, ast.Constant) and type(expr.value) in (float, int):
        return scalar(expr.value, -1e6, 1e6)
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, (ast.USub, ast.Invert)):
        return (
            -child(expr.operand)
            if isinstance(expr.op, ast.USub)
            else np.logical_not(child(expr.operand))
        )
    if isinstance(expr, ast.BinOp):
        a, b = child(expr.left), child(expr.right)
        if isinstance(expr.op, ast.Pow) and np.isscalar(b) and b == 2:
            return np.square(a)
        if type(expr.op) in BIN:
            return BIN[type(expr.op)](a, b)
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and type(expr.ops[0]) in BIN:
        return BIN[type(expr.ops[0])](child(expr.left), child(expr.comparators[0]))
    if isinstance(expr, ast.Subscript):
        a, index = child(expr.value), child(expr.slice)
        if isinstance(index, np.ndarray) and index.dtype == bool and index.shape == DISK.shape:
            return plane(a)[index]
    # Interpret only the literal cast. Never dispatch a user-selected method.
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Attribute)
        and expr.func.attr == "astype"
        and len(expr.args) == 1
        and isinstance(expr.args[0], ast.Name)
        and expr.args[0].id == "float"
        and not expr.keywords
    ):
        value = child(expr.func.value)
        if not isinstance(value, np.ndarray):
            raise ValueError("astype(float) requires an array")
        return np.asarray(value, dtype=float)
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name):
        key = expr.func.id
        if key in FUNCTIONS and len(expr.args) == ARITY[key] and not expr.keywords:
            return FUNCTIONS[key](*(child(n) for n in expr.args))
    raise ValueError("unsupported expression: " + ast.unparse(expr)[:75])


def compile_formula(code):
    if not isinstance(code, str) or not 0 < len(code.encode()) <= 1600:
        raise ValueError("invalid formula size")
    try:
        tree = ast.parse(code)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("invalid Python assignments") from exc
    if len(tree.body) > 12 or len(list(ast.walk(tree))) > 180:
        raise ValueError("formula exceeds operation limit")
    statements = []
    for s in tree.body:
        if (
            not isinstance(s, ast.Assign)
            or len(s.targets) != 1
            or not isinstance(s.targets[0], ast.Name)
        ):
            raise ValueError("only simple assignments")
        name = s.targets[0].id
        if name.startswith("_") or name in {"I", "z", "x", "y", "r", "disk"} or name in FUNCTIONS:
            raise ValueError("invalid or reserved variable")
        statements.append((name, s.value))
    if not statements or statements[-1][0] != "result":
        raise ValueError("end the program with result = scalar")

    def apply(inputs):
        env = inputs.copy()
        with np.errstate(all="raise"):
            try:
                for key, expr in statements:
                    env[key] = node(expr, env)
                    if not np.isfinite(env[key]).all():
                        raise ValueError("nonfinite intermediate")
                return scalar(env["result"], -1e12, 1e12)
            except (ArithmeticError, TypeError, IndexError, cv2.error) as exc:
                raise ValueError("invalid numerical operation: " + str(exc)[:100]) from None

    return apply


def scope(question):
    """Flag known overclaims. Silence is never a physical validation."""
    import re

    question = question.lower()
    flags = []
    for match in re.finditer(
        r"(\d+(?:\.\d+)?)\s*(?:arcsec(?:onds?)?|arc[ -]?seconds?|角秒|″)", question
    ):
        if float(match[1]) < 6.29:
            flags.append("below_development_pixel_scale")
    if re.search("curvature|perimeter|chirality|曲率|周长|手性", question):
        flags.append("requires_separate_shape_validation")
    if re.search("mottle|filament|plage|暗条|谱斑", question):
        flags.append("no_object_annotations")
    return {"claim": "order_of_numeric_proxy_only", "flags": sorted(set(flags))}
