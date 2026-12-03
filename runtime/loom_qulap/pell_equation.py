"""Positive integral solutions of x^2 - D*y^2 = ±1 via periodic continued fractions."""
from math import isqrt


def pell(d, rhs, index=1):
    if type(d) is not int or not 2 <= d <= 1_000_000 or isqrt(d)**2 == d:
        raise ValueError("D must be a nonsquare integer from 2 through 1000000")
    if type(rhs) is not int or rhs not in (-1, 1):
        raise ValueError("The supported right side is +1 or -1")
    if type(index) is not int or not 1 <= index <= 1_000_000:
        raise ValueError("The solution index must be an integer from 1 through 1000000")
    a0 = isqrt(d)
    m, denominator, a = 0, 1, a0
    period = []
    while True:
        m = denominator*a - m
        denominator = (d - m*m) // denominator
        a = (a0 + m) // denominator
        period.append(a)
        if a == 2*a0:
            break
    length = len(period)
    result = {"D":d, "rhs":rhs, "period_length":length, "index":index, "proof_effect":"NONE"}
    if rhs == -1 and length % 2 == 0:
        return dict(result, solution_kind="NO_POSITIVE_INTEGER_SOLUTION",
                    convergents_used=0, x=None, y=None, verified=True)
    terms = 2*length if rhs == 1 and length % 2 else length
    p0, p, q0, q = 0, 1, 1, 0
    for k in range(terms):
        term = a0 if k == 0 else period[(k-1) % length]
        p0, p, q0, q = p, term*p + p0, q, term*q + q0
    if p*p - d*q*q != rhs or p <= 0 or q <= 0:
        raise ArithmeticError("Pell convergent failed exact substitution")
    # Positive-norm solutions use every power of their generator. For a
    # negative-norm generator, exactly the odd powers have negative norm.
    exponent = index if rhs == 1 else 2*index-1
    def multiply(u, v):
        a, b = u
        c, e = v
        pair = (a*c + d*b*e, a*e + b*c)
        if max(pair[0].bit_length(), pair[1].bit_length()) > 12000:
            raise ValueError("Indexed solution exceeds the 12000-bit coordinate budget")
        return pair
    base = (p,q)
    value = (1,0)
    remaining = exponent
    while remaining:
        if remaining & 1:
            value = multiply(value, base)
        remaining >>= 1
        if remaining:
            base = multiply(base, base)
    x, y = value
    if x*x-d*y*y != rhs:
        raise ArithmeticError("Indexed Pell solution failed exact substitution")
    return dict(result, solution_kind="LEAST_POSITIVE_SOLUTION" if index == 1 else "INDEXED_POSITIVE_SOLUTION",
                convergents_used=terms, generator_exponent=exponent, x=str(x), y=str(y), verified=True)
