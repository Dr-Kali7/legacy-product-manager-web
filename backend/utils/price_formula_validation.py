"""
Validate and evaluate channel min/max price formulas: only + - * / ( ), floats,
and variables VAT, Price, Commission.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

Token = tuple[Literal["op", "num", "var"], str]

# Longer names first (no overlap between these three).
_VARIABLES = ("Commission", "Price", "VAT")
# No ^ anchor: Pattern.match(s, pos) searches from pos; ^ would wrongly anchor to start of string.
_NUMBER_RE = re.compile(r"(\d+\.\d*|\.\d+|\d+)")


@dataclass(frozen=True)
class Num:
    value: float


@dataclass(frozen=True)
class Var:
    name: str


@dataclass(frozen=True)
class Unary:
    op: str
    operand: Expr


@dataclass(frozen=True)
class Binary:
    left: Expr
    op: str
    right: Expr


Expr = Num | Var | Unary | Binary


def _tokenize(s: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c.isspace():
            i += 1
            continue
        if c in "+-*/()":
            tokens.append(("op", c))
            i += 1
            continue
        m = _NUMBER_RE.match(s, i)
        if m:
            tok = m.group(1)
            tokens.append(("num", tok))
            i += len(tok)
            continue
        for var in _VARIABLES:
            if s.startswith(var, i):
                tokens.append(("var", var))
                i += len(var)
                break
        else:
            raise ValueError(f"Invalid character or unknown word near position {i + 1}")
    return tokens


def _evaluate(node: Expr, variables: Mapping[str, float]) -> float:
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Var):
        if node.name not in variables:
            raise KeyError(f"Missing value for variable '{node.name}'")
        return float(variables[node.name])
    if isinstance(node, Unary):
        v = _evaluate(node.operand, variables)
        return v if node.op == "+" else -v
    if isinstance(node, Binary):
        left = _evaluate(node.left, variables)
        right = _evaluate(node.right, variables)
        if node.op == "+":
            return left + right
        if node.op == "-":
            return left - right
        if node.op == "*":
            return left * right
        if node.op == "/":
            return left / right
    raise TypeError(f"Unknown expression node: {type(node)!r}")


class FormulaParser:
    """Parse a tokenized formula into an AST; validate structure; evaluate with variable values."""

    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.pos = 0
        self._root: Expr | None = None

    def peek(self) -> Token | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def consume(self) -> Token | None:
        t = self.peek()
        if t is not None:
            self.pos += 1
        return t

    def parse(self) -> Expr:
        """Build expression tree and ensure all tokens are consumed."""
        self.pos = 0
        if not self.tokens:
            raise ValueError("Empty expression")
        self._root = self._parse_expression()
        if self.pos != len(self.tokens):
            raise ValueError("Unexpected extra characters in expression")
        return self._root

    def calculate(self, variables: Mapping[str, float]) -> float:
        """
        Evaluate the parsed formula.

        ``variables`` must include a float for each variable name used in the formula
        (keys: ``'VAT'``, ``'Price'``, ``'Commission'`` as they appear in the expression).
        """
        if self._root is None:
            self.parse()
        assert self._root is not None
        return _evaluate(self._root, variables)

    def _parse_expression(self) -> Expr:
        left = self._parse_term()
        while True:
            tok = self.peek()
            if tok is None or tok[0] != "op" or tok[1] not in "+-":
                break
            op = self.consume()
            assert op is not None
            right = self._parse_term()
            left = Binary(left, op[1], right)
        return left

    def _parse_term(self) -> Expr:
        left = self._parse_factor()
        while True:
            tok = self.peek()
            if tok is None or tok[0] != "op" or tok[1] not in "*/":
                break
            op = self.consume()
            assert op is not None
            right = self._parse_factor()
            left = Binary(left, op[1], right)
        return left

    def _parse_factor(self) -> Expr:
        t = self.peek()
        if t is None:
            raise ValueError("Incomplete expression")
        if t[0] == "op" and t[1] in "+-":
            op = self.consume()
            assert op is not None
            operand = self._parse_factor()
            return Unary(op[1], operand)
        if t[0] == "num":
            self.consume()
            return Num(float(t[1]))
        if t[0] == "var":
            self.consume()
            return Var(t[1])
        if t[0] == "op" and t[1] == "(":
            self.consume()
            inner = self._parse_expression()
            t2 = self.peek()
            if t2 is None or t2[0] != "op" or t2[1] != ")":
                raise ValueError("Expected closing ')'")
            self.consume()
            return inner
        raise ValueError(f"Unexpected '{t[1]}' in expression")


def validate_price_formula(value: str | None) -> tuple[bool, str | None]:
    """
    Returns (True, normalized_string) if valid or empty.
    normalized is stripped input, or None if value was None.
    Returns (False, error_message) on invalid non-empty input.
    """
    if value is None:
        return True, None
    s = value.strip()
    if not s:
        return True, ""
    try:
        tokens = _tokenize(s)
    except ValueError as e:
        return False, str(e)
    if not tokens:
        return True, ""
    try:
        FormulaParser(tokens).parse()
    except ValueError as e:
        return False, str(e)
    return True, s


def evaluate_price_formula(formula: str, variables: Mapping[str, float]) -> float:
    """
    Tokenize, parse, and evaluate a formula in one step.

    Raises:
        ValueError: invalid formula syntax or empty (after strip).
        KeyError: a variable used in the formula is missing from ``variables``.
    """
    s = formula.strip()
    if not s:
        raise ValueError("Cannot evaluate empty formula")
    tokens = _tokenize(s)
    parser = FormulaParser(tokens)
    parser.parse()
    return parser.calculate(variables)


# Usage:
# Validation:
# from utils.price_formula_validation import validate_price_formula
# ok, result = validate_price_formula("(Price + VAT) / Commission")
# print(ok, result)

# Evaluation:
# from utils.price_formula_validation import FormulaParser, _tokenize, evaluate_price_formula
# vars_ = {"Price": 100.0, "VAT": 20.0, "Commission": 10.0}
# # Option A
# tokens = _tokenize("(Price + VAT) / Commission")
# parser = FormulaParser(tokens)
# parser.parse()
# result = parser.calculate(vars_)  # 12.0

# # Option B
# result = evaluate_price_formula("(Price + VAT) / Commission", vars_)
