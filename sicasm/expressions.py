"""Operand expression evaluation.

Supports decimal numbers, hexadecimal numbers written with an ``H`` suffix
(``1000H``) or ``0x`` prefix, symbols, ``*`` (current location counter) and
the operators ``+ - * /`` with the usual precedence (no parentheses).

Each value carries a *relative* flag (Beck, section 2.3.3): label addresses
are relative (they move when the program is relocated) while numbers and
symbols defined by EQU on absolute expressions are absolute. A legal
expression is either absolute (relative terms cancel in pairs) or relative
(exactly one unpaired positive relative term). Multiplication and division
are only allowed on absolute terms.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


class ExpressionError(ValueError):
    pass


class UndefinedSymbol(ExpressionError):
    def __init__(self, name: str):
        super().__init__(f"Undefined symbol '{name}'")
        self.name = name


@dataclass(frozen=True)
class Value:
    value: int
    relative: bool


_TOKEN_RE = re.compile(r"\s*(?:(0[xX][0-9A-Fa-f]+)|(\d[0-9A-Fa-f]*[Hh])|(\d+)|([A-Za-z_][A-Za-z0-9_]*)|([-+*/]))")


def _tokens(expr: str) -> list[str]:
    pos = 0
    out: list[str] = []
    expr = expr.strip()
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if not m or m.end() == pos:
            raise ExpressionError(f"Invalid character in expression '{expr}' at position {pos + 1}")
        out.append(m.group(0).strip())
        pos = m.end()
    return out


def parse_number(text: str) -> int | None:
    t = text.strip()
    if re.fullmatch(r"[-+]?\d+", t):
        return int(t, 10)
    if re.fullmatch(r"0[xX][0-9A-Fa-f]+", t):
        return int(t, 16)
    if re.fullmatch(r"\d[0-9A-Fa-f]*[Hh]", t):
        return int(t[:-1], 16)
    return None


def evaluate(expr: str, symbols: dict, locctr: int | None = None) -> Value:
    """Evaluate ``expr``.

    ``symbols`` maps a name to an object exposing ``.value`` and
    ``.relative`` (e.g. :class:`sicasm.assembler.Symbol`).
    ``locctr`` is the value of ``*``; None means ``*`` is not allowed.
    """
    toks = _tokens(expr)
    if not toks:
        raise ExpressionError("Empty expression")

    # Recursive descent: expr := term (('+'|'-') term)*, term := atom (('*'|'/') atom)*.
    # A '*' in atom position is the location counter; after an atom it multiplies.
    i = 0

    def atom() -> Value:
        nonlocal i
        if i >= len(toks):
            raise ExpressionError(f"Expression '{expr}' ends unexpectedly")
        t = toks[i]
        i += 1
        if t == "*":
            if locctr is None:
                raise ExpressionError("'*' (current location) is not allowed here")
            return Value(locctr, True)
        if t in "+-":
            inner = atom()
            if t == "-":
                if inner.relative:
                    raise ExpressionError(f"Cannot negate relative term in '{expr}'")
                return Value(-inner.value, False)
            return inner
        num = parse_number(t)
        if num is not None:
            return Value(num, False)
        if t == "/":
            raise ExpressionError(f"Unexpected operator '{t}' in '{expr}'")
        name = t.upper()
        sym = symbols.get(name)
        if sym is None:
            raise UndefinedSymbol(name)
        return Value(sym.value, sym.relative)

    def term() -> Value:
        nonlocal i
        left = atom()
        while i < len(toks) and toks[i] in ("*", "/"):
            op = toks[i]
            i += 1
            right = atom()
            if left.relative or right.relative:
                raise ExpressionError(f"'{op}' is only allowed between absolute terms in '{expr}'")
            if op == "*":
                left = Value(left.value * right.value, False)
            else:
                if right.value == 0:
                    raise ExpressionError(f"Division by zero in '{expr}'")
                q = abs(left.value) // abs(right.value)
                left = Value(q if (left.value >= 0) == (right.value >= 0) else -q, False)
        return left

    first = term()
    total = first.value
    rel_count = 1 if first.relative else 0
    while i < len(toks):
        op = toks[i]
        if op not in ("+", "-"):
            raise ExpressionError(f"Expected '+' or '-' in '{expr}', found '{op}'")
        i += 1
        t = term()
        if op == "+":
            total += t.value
            rel_count += 1 if t.relative else 0
        else:
            total -= t.value
            rel_count -= 1 if t.relative else 0
    if rel_count not in (0, 1):
        raise ExpressionError(f"Illegal combination of relative terms in '{expr}'")
    return Value(total, rel_count == 1)
