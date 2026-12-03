"""Searchable, local method notes. Source links are references, never fetched by a query."""
import re


CARDS = [
    ("Rational equations", "pole poles cancel cancellation rational denominator denominators domain hole holes identity",
     "real_equation", "For rational expressions in real x, retain the zeros of each divisor before reducing the fraction.",
     "Compare (x²−1)/(x−1)=2 with x+1=2. The first has no admissible root.",
     "https://docs.sympy.org/latest/modules/solvers/solveset.html#sympy.solvers.solveset.domain_check"),
    ("Repeated or clustered polynomial roots", "polynomial roots multiplicity repeated clustered wilkinson quintic factor sturm",
     "real_equation", "Split by multiplicity, isolate the square-free roots, then count distinct real roots independently.",
     "Perturbing a coefficient changes the equation. Verify with the original exact coefficients and disjoint intervals.",
     "https://docs.sympy.org/latest/modules/polys/reference.html#sympy.polys.polytools.Poly.intervals"),
    ("Chebyshev recurrence", "chebyshev recurrence long repeated definitions reuse subexpressions horner",
     "real_equation", "Name T0=1 and T1=x. Build each later polynomial once from the two previous ones.",
     "For Tn=0 compare the count with n and the locations with cos((2k−1)π/(2n)).",
     "https://dlmf.nist.gov/3.11"),
    ("Pell equations", "pell integer integers diophantine convergent convergents period fundamental",
     "pell", "For nonsquare positive D and right side ±1, use convergents of the periodic continued fraction for √D.",
     "Test both signs. An even period rules out the negative equation. For returned coordinates check x²−Dy² exactly.",
     "https://isa-afp.org/entries/Continued_Fractions.html"),
    ("Exact linear systems", "matrix matrices linear system systems rank singular bareiss circuit kirchhoff",
     "planned", "Clear row denominators and compare fraction-free elimination with rational elimination, measuring coefficient growth.",
     "Check a particular solution by multiplication and every null direction against the original matrix.",
     "https://docs.sympy.org/latest/modules/polys/domainmatrix.html"),
    ("Kepler and bounded transcendental equations", "kepler transcendental nonlinear interval newton trigonometric sine",
     "planned", "First bound the real root and its derivative. Refine inside the bracket and retain unresolved subintervals.",
     "Split singular or stationary intervals before making a uniqueness claim. Use interval evaluation of the original function.",
     "https://flintlib.org/doc/arb_calc/isolate_roots.html"),
    ("Airy and other differential equations", "airy bessel ode differential derivative taylor boundary",
     "planned", "State the initial or boundary data. Use a local power series at an ordinary point and control the truncation tail.",
     "Verify the coefficient recurrence and both initial values. Check the error bound over the entire requested interval.",
     "https://dlmf.nist.gov/3.7"),
]


def methods(query):
    if not isinstance(query, str) or len(query) > 200 or not query.strip():
        raise ValueError("Supply a method topic of 1 through 200 characters or 'all'")
    terms = set(re.findall(r"[a-z0-9]+", query.lower()))
    matches = []
    for title, tags, operation, tactic, check, url in CARDS:
        score = len(terms.intersection(tags.split()))
        if score or query.strip().lower() == "all":
            matches.append((score, {"title":title,"operation":operation,"tactic":tactic,
                                    "check":check,"source":url}))
    matches.sort(key=lambda item: -item[0])
    return {"count":len(matches), "methods":[entry for _,entry in matches],
            "catalog_date":"2026-12-02", "proof_effect":"NONE"}
