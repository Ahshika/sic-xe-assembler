"""SIC/XE 48-bit floating-point format (Beck, section 1.3.2).

    | s (1) | exponent (11) | fraction (36) |
    value = (-1)^s * f * 2^(e - 1024),  0.5 <= f < 1 when normalised, 0 = all zero bits
"""

from __future__ import annotations

import math

FRACTION_BITS = 36
EXP_BIAS = 1024


class FloatRangeError(ArithmeticError):
    pass


def decode(raw: int) -> float:
    raw &= (1 << 48) - 1
    sign = raw >> 47
    exp = (raw >> FRACTION_BITS) & 0x7FF
    frac = raw & ((1 << FRACTION_BITS) - 1)
    if frac == 0:
        return -0.0 if sign else 0.0
    value = math.ldexp(frac / (1 << FRACTION_BITS), exp - EXP_BIAS)
    return -value if sign else value


def encode(value: float) -> int:
    if math.isnan(value) or math.isinf(value):
        raise FloatRangeError(f"Cannot represent {value} in SIC/XE floating point")
    if value == 0:
        return 0
    sign = 1 if value < 0 else 0
    m, e = math.frexp(abs(value))          # abs(value) = m * 2^e, 0.5 <= m < 1
    frac = round(m * (1 << FRACTION_BITS))
    if frac == 1 << FRACTION_BITS:         # rounding carried out of the fraction
        frac >>= 1
        e += 1
    exp = e + EXP_BIAS
    if exp > 0x7FF:
        raise FloatRangeError(f"Floating-point overflow ({value})")
    if exp < 0:
        return 0                           # underflow -> zero
    return (sign << 47) | (exp << FRACTION_BITS) | frac
