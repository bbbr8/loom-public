"""Named rational equations in one real variable. All algebra uses QQ[x]."""
import ast
import json
import keyword
import os
import re
import subprocess
import sys


def _precision(digits):
    if type(digits) is not int or not 1 <= digits <= 100:
        raise ValueError("digits must be an integer from 1 through 100")
    return digits


def run_sheet(definitions, equation, digits=8):
    return _worker("solve", definitions, equation, _precision(digits))


def verify_sheet(definitions, equation, result, digits=None):
    if not isinstance(result, dict):
        raise ValueError("Supply the worksheet result map")
    recorded = _precision(result.get("digits", 8))
    required = recorded if digits is None else max(recorded, _precision(digits))
    return _worker("verify", definitions, equation, required, result)


def _worker(mode, definitions, equation, digits, result=None):
    """Bound symbolic work in a child process even when the host has SymPy."""
    if (not isinstance(definitions, list) or len(definitions) > 128
            or not isinstance(equation, str) or not all(isinstance(s, str) for s in definitions)):
        raise ValueError("Supply up to 128 definition strings and one equation string")
    if sum(map(len, definitions)) + len(equation) > 32000:
        raise ValueError("Worksheet exceeds 32000 characters")
    python = os.environ.get("QULAP_MATH_PYTHON") or sys.executable
    try:
        result = subprocess.run([python, "-B", "-X", "utf8", __file__, mode],
                                input=json.dumps([definitions, equation, digits] + ([result] if mode == "verify" else [])), capture_output=True,
                                encoding="utf8", timeout=20)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Worksheet exceeded the 20-second algebra budget") from exc
    except OSError as exc:
        raise ValueError("Set QULAP_MATH_PYTHON to a Python interpreter with SymPy") from exc
    if result.returncode:
        raise ValueError(result.stderr.strip()[-600:] or "Equation worker failed")
    return json.loads(result.stdout)


def _compile_sheet(definitions, equation):
    import sympy as sp
    x = sp.Symbol("x")
    def poly(n):
        return sp.Poly(n, x, domain=sp.QQ)

    one = poly(1)
    values = {"x": (poly(x), one)}
    excluded = one
    reads = 0

    def bounded(p):
        if p.degree() > 64 or any(max(int(a.p).bit_length(), int(a.q).bit_length()) > 512
                                  for a in p.all_coeffs()):
            raise ValueError("Intermediate polynomial exceeds degree 64 or 512-bit coefficients")
        return p

    def normalized(n, d):
        bounded(n)
        bounded(d)
        if d.is_one:
            return n, d
        common = n.gcd(d)
        n, d = n.exquo(common), d.exquo(common)
        lead = d.LC()
        return bounded(n.mul_ground(1/lead)), bounded(d.mul_ground(1/lead))

    def expression(text):
        nonlocal excluded, reads
        text = text.strip().replace("^", "**")
        if not text or not re.fullmatch(r"[A-Za-z0-9_+*/().\s-]+", text):
            raise ValueError("Use names, integers, decimals, parentheses and arithmetic operators")
        try:
            tree = ast.parse(text, mode="eval")
        except (SyntaxError, RecursionError) as exc:
            raise ValueError("Malformed expression") from exc
        if sum(1 for _ in ast.walk(tree)) > 512:
            raise ValueError("Split long expressions into named definitions")

        def visit(node):
            nonlocal excluded, reads
            if isinstance(node, ast.Name) and node.id in values:
                if node.id != "x":
                    reads += 1
                return values[node.id]
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                raw = ast.get_source_segment(text, node)
                if len(raw) > 150 or not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", raw):
                    raise ValueError("Use a bounded base-ten integer or decimal literal")
                return bounded(poly(sp.Rational(raw))), one
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
                n, d = visit(node.operand)
                return (-n if isinstance(node.op, ast.USub) else n), d
            if not isinstance(node, ast.BinOp):
                raise ValueError("Unknown name or unsupported expression")
            a, b = visit(node.left)
            if isinstance(node.op, ast.Pow):
                exponent = node.right
                if not isinstance(exponent, ast.Constant) or type(exponent.value) is not int or not 0 <= exponent.value <= 64:
                    raise ValueError("Powers require an integer literal from 0 to 64")
                k = exponent.value
                if max(a.degree(), b.degree()) * k > 64:
                    raise ValueError("Power exceeds degree 64")
                return bounded(a**k), bounded(b**k)
            c, d = visit(node.right)
            if isinstance(node.op, (ast.Add, ast.Sub)):
                return normalized(a*d + b*c if isinstance(node.op, ast.Add) else a*d - b*c, b*d)
            if isinstance(node.op, ast.Mult):
                return normalized(a*c, b*d)
            if isinstance(node.op, ast.Div):
                if c.is_zero:
                    raise ValueError("Division by an identically zero expression")
                if c.degree() > 0:
                    excluded = bounded(excluded.lcm(c.sqf_part()).monic())
                return normalized(a*d, b*c)
            raise ValueError("Unsupported binary operator")
        return visit(tree.body)

    for row, definition in enumerate(definitions, 1):
        name, sep, body = definition.partition("=")
        name = name.strip()
        if not sep or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", name) or name in values or keyword.iskeyword(name):
            raise ValueError(f"Definition {row} needs a fresh name")
        try:
            values[name] = expression(body)
        except ValueError as exc:
            raise ValueError(f"Definition {row} ({name}): {exc}") from exc
    if equation.count("=") != 1:
        raise ValueError("The final equation needs exactly one equals sign")
    (a,b), (c,d) = [expression(side) for side in equation.split("=")]
    numerator, _ = normalized(a*d - b*c, b*d)
    return numerator, excluded, reads


def solve(definitions, equation, digits=8):
    import sympy as sp
    digits = _precision(digits)
    numerator, excluded, reads = _compile_sheet(definitions, equation)
    factors = []
    if not numerator.is_zero:
        for f, multiplicity in numerator.sqf_list()[1]:
            admissible = f.exquo(f.gcd(excluded))
            if admissible.degree() > 0:
                factors.append((admissible, multiplicity))
    # Joint isolation separates every admissible root from every domain hole.
    union = excluded
    for f, _ in factors:
        union *= f
    # The simultaneous-intersection API honors strict separation even when
    # an exact rational root borders another root's initial interval.
    intervals = sp.intervals([union], eps=sp.Rational(1,10**digits), strict=True) if union.degree() > 0 else []
    # A separate Sturm sign-variation count over the full real line checks completeness.
    def variations(signs):
        return sum(a != b for a,b in zip(signs, signs[1:]))
    chain = union.sturm() if union.degree() > 0 else []
    right = [sp.sign(f.LC()) for f in chain]
    left = [s * (-1)**f.degree() for f,s in zip(chain,right)]
    count = variations(left) - variations(right)
    if count != len(intervals):
        raise ArithmeticError("Global Sturm count disagrees with isolation")
    roots, holes = [], []
    previous = None
    for (lo,hi), _ in intervals:
        if hi-lo > sp.Rational(1,10**digits):
            raise ArithmeticError("Interval exceeds requested width")
        if previous is not None and lo <= previous:
            raise ArithmeticError("Overlapping isolating intervals")
        previous = hi
        def contains(f):
            return f.eval(lo) == 0 if lo == hi else f.eval(lo)*f.eval(hi) < 0
        owners = [m for f,m in factors if contains(f)]
        hole = bool(contains(excluded))
        if len(owners) + int(hole) != 1:
            raise ArithmeticError("Interval could not be assigned to one square-free factor")
        item = {"lo":str(lo), "hi":str(hi)}
        if hole:
            holes.append(item)
        else:
            roots.append(dict(item, multiplicity=owners[0]))
    kind = "ALL_DEFINED_REALS" if numerator.is_zero else "FINITE"
    return {"solution_kind":kind, "domain":"real", "variable":"x", "roots":roots, "digits":digits,
            "distinct_root_count":None if numerator.is_zero else len(roots),
            "excluded_real_points":holes, "sturm_count_including_holes":int(count),
            "residual_numerator_desc":[str(c) for c in numerator.all_coeffs()],
            "domain_polynomial_desc":[str(c) for c in excluded.all_coeffs()],
            "definitions_evaluated":len(definitions), "named_references":reads,
            "verified":True, "proof_effect":"NONE"}


def verify(definitions, equation, digits, claim):
    """Check a submitted answer without invoking the isolator or comparing with a new solve."""
    import sympy as sp
    numerator, excluded, reads = _compile_sheet(definitions, equation)
    layers = []
    p = numerator
    while not p.is_zero and p.degree() > 0:
        repeated = p.gcd(p.diff())
        layers.append(p.exquo(repeated))
        p = repeated
    union = excluded.lcm(layers[0]) if layers else excluded
    total = int(union.count_roots(-sp.oo, sp.oo)) if union.degree() > 0 else 0
    roots = claim.get("roots")
    holes = claim.get("excluded_real_points")
    if not isinstance(roots, list) or not isinstance(holes, list) or len(roots)+len(holes) != total:
        raise ValueError("Wrong total number of real roots and excluded points")
    if numerator.is_zero and roots:
        raise ValueError("An identity must describe all defined reals")
    expected = {"solution_kind":"ALL_DEFINED_REALS" if numerator.is_zero else "FINITE",
                "variable":"x", "domain":"real", "proof_effect":"NONE", "verified":True,
                "definitions_evaluated":len(definitions), "named_references":reads,
                "residual_numerator_desc":[str(c) for c in numerator.all_coeffs()],
                "domain_polynomial_desc":[str(c) for c in excluded.all_coeffs()],
                "sturm_count_including_holes":total,
                "distinct_root_count":None if numerator.is_zero else len(roots)}
    for field, val in expected.items():
        if field not in claim or type(claim[field]) is not type(val) or claim[field] != val:
            raise ValueError("Incorrect certificate field: " + field)
    for field, val in (("schema","qulap.alien.v1"), ("kind","real_equation"), ("state","COMPLETE")):
        if field in claim and claim[field] != val:
            raise ValueError("Incorrect result envelope: " + field)

    def endpoint(value):
        if not isinstance(value,str) or len(value)>8500 or not re.fullmatch(r"-?[0-9]+(?:/[1-9][0-9]*)?", value):
            raise ValueError("Expected an exact rational endpoint")
        return sp.Rational(value)

    width = sp.Rational(1, 10**_precision(digits))
    boxes = []
    for entries, is_hole in ((roots, False), (holes, True)):
        previous = None
        for row in entries:
            keys = {"lo","hi"} if is_hole else {"lo","hi","multiplicity"}
            if not isinstance(row,dict) or set(row) != keys:
                raise ValueError("Invalid interval record")
            lo, hi = endpoint(row["lo"]), endpoint(row["hi"])
            if hi < lo or hi-lo > width or (previous is not None and lo <= previous):
                raise ValueError("Intervals must be ordered, disjoint, and within the requested width")
            previous = hi
            boxes.append((lo,hi))
            # A square-free sign change witnesses at least one distinct root.
            # Disjointness and the global count then force exactly one per interval.
            def present(f):
                if lo == hi:
                    return f.eval(lo) == 0
                left, right = f.eval(lo), f.eval(hi)
                return left == 0 or right == 0 or left*right < 0
            if not present(union) or bool(present(excluded)) != is_hole:
                raise ValueError("Interval fails its root or domain-exclusion claim")
            if not is_hole:
                multiplicity = sum(1 for layer in layers if present(layer))
                if type(row["multiplicity"]) is not int or row["multiplicity"] != multiplicity or multiplicity < 1:
                    raise ValueError("Incorrect root multiplicity")
    boxes.sort()
    if any(a[1] >= b[0] for a,b in zip(boxes,boxes[1:])):
        raise ValueError("Root and exclusion intervals overlap")
    return {"verified":True, "checked_intervals":total, "digits_checked":digits,
            "solution_kind":expected["solution_kind"], "proof_effect":"NONE"}


if __name__ == "__main__":
    try:
        operation = verify if sys.argv[1:] == ["verify"] else solve
        print(json.dumps(operation(*json.load(sys.stdin))))
    except ModuleNotFoundError as exc:
        sys.exit("Install SymPy or set QULAP_MATH_PYTHON to an interpreter with SymPy" if exc.name == "sympy" else str(exc))
    except (ValueError, ArithmeticError, ImportError, RecursionError) as exc:
        sys.exit(str(exc))
