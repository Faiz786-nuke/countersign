"""The rule language.

A condition such as ``amount > 5000 and channel in ["web", "mobile"]`` looks like Python because analysts
already wrote their rules that way. It is parsed with :mod:`ast` but never executed by Python: every node is
checked against a short whitelist and then turned into closures that can only compare known fields with
literals. There are no calls, attributes, subscripts or arithmetic, so there is nothing to escape into.
"""

import ast
import operator
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Literal

from countersign.domain.errors import RuleError

type Value = float | int | str
type Facts = Mapping[str, Value]
type Kind = Literal["number", "text"]
type Predicate = Callable[[Facts], bool]
type Getter = Callable[[Facts], Value]

MAX_LENGTH = 500
MAX_NODES = 120


@dataclass(frozen=True, slots=True)
class Field:
    name: str
    kind: Kind
    description: str
    example: str


FIELDS: dict[str, Field] = {
    f.name: f
    for f in (
        Field("amount", "number", "Payment amount", "amount > 50000"),
        Field("channel", "text", 'Where it was made: "web", "mobile" or "other"', 'channel == "mobile"'),
        Field("hour", "number", "Local hour of day, 0 to 23", "hour < 5"),
        Field("payment_mode", "number", "Payment mode code", "payment_mode in [3, 6, 7]"),
        Field("gateway_bank", "number", "Gateway bank code", "gateway_bank == 58"),
        Field("browser", "number", "Browser fingerprint code", "browser == 1833"),
        Field(
            "payer_count_1h",
            "number",
            "Payments by this payer in the past hour, including this one",
            "payer_count_1h >= 5",
        ),
    )
}

_ORDERING: dict[type[ast.cmpop], Callable[[Value, Value], bool]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}
_EQUALITY: dict[type[ast.cmpop], Callable[[Value, Value], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}


@dataclass(frozen=True, slots=True)
class Condition:
    source: str
    fields: frozenset[str]
    _predicate: Predicate

    def matches(self, facts: Facts) -> bool:
        return self._predicate(facts)


def compile_condition(source: str) -> Condition:
    """Validate a condition and return something that can be evaluated. Raises :class:`RuleError`."""
    text = source.strip()
    if not text:
        raise RuleError('Write a condition, for example "amount > 50000".')
    if len(text) > MAX_LENGTH:
        raise RuleError(f"Keep the condition under {MAX_LENGTH} characters.")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise RuleError("This is not a complete condition. Check for a missing value or bracket.", exc.offset) from exc
    except (ValueError, RecursionError, MemoryError) as exc:
        raise RuleError("This condition cannot be read.") from exc
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES:
        raise RuleError("This condition is too complex. Split it into several rules.")

    used: set[str] = set()
    predicate = _boolean(tree.body, used)
    return Condition(source=text, fields=frozenset(used), _predicate=predicate)


def _boolean(node: ast.expr, used: set[str]) -> Predicate:
    match node:
        case ast.BoolOp(op=op, values=values):
            parts = [_boolean(v, used) for v in values]
            if isinstance(op, ast.And):
                return lambda facts: all(p(facts) for p in parts)
            return lambda facts: any(p(facts) for p in parts)
        case ast.UnaryOp(op=ast.Not(), operand=operand):
            inner = _boolean(operand, used)
            return lambda facts: not inner(facts)
        case ast.Compare():
            return _comparison(node, used)
        case ast.Name(id=name) if name in FIELDS:
            raise RuleError(f'Compare "{name}" with something, for example "{FIELDS[name].example}".', _col(node))
        case _:
            raise _unsupported(node)


def _comparison(node: ast.Compare, used: set[str]) -> Predicate:
    checks: list[Predicate] = []
    left = node.left
    for op, right in zip(node.ops, node.comparators, strict=True):
        checks.append(_pair(left, op, right, used))
        left = right
    if not used:
        raise RuleError("The condition does not use any payment field.", _col(node))
    return checks[0] if len(checks) == 1 else lambda facts: all(c(facts) for c in checks)


def _pair(left: ast.expr, op: ast.cmpop, right: ast.expr, used: set[str]) -> Predicate:
    get_left, left_kind = _operand(left, used)

    if isinstance(op, ast.In | ast.NotIn):
        if not isinstance(right, ast.List | ast.Tuple | ast.Set):
            raise RuleError('Put a list after "in", for example "payment_mode in [3, 6]".', _col(right))
        options = [_literal(item) for item in right.elts]
        if not options:
            raise RuleError("The list is empty, so this would never match.", _col(right))
        for value, item in zip(options, right.elts, strict=True):
            _same_kind(left_kind, _kind(value), item)
        allowed = frozenset(options)
        if isinstance(op, ast.In):
            return lambda facts: get_left(facts) in allowed
        return lambda facts: get_left(facts) not in allowed

    get_right, right_kind = _operand(right, used)
    _same_kind(left_kind, right_kind, right)

    if type(op) in _EQUALITY:
        equal = _EQUALITY[type(op)]
        return lambda facts: equal(get_left(facts), get_right(facts))
    if type(op) in _ORDERING:
        if left_kind == "text":
            raise RuleError("Text can be compared with ==, != or in, not with < or >.", _col(left))
        order = _ORDERING[type(op)]
        return lambda facts: order(get_left(facts), get_right(facts))
    raise RuleError('Use ==, !=, <, <=, >, >=, "in" or "not in".', _col(left))


def _operand(node: ast.expr, used: set[str]) -> tuple[Getter, Kind]:
    if isinstance(node, ast.Name):
        name = node.id
        if name not in FIELDS:
            raise RuleError(f'There is no field called "{name}". Fields: {", ".join(FIELDS)}.', _col(node))
        used.add(name)
        return (lambda facts: facts[name]), FIELDS[name].kind
    value = _literal(node)
    return (lambda facts: value), _kind(value)


def _literal(node: ast.expr) -> Value:
    match node:
        case ast.Constant(value=bool()):
            raise RuleError("True and False cannot be used here.", _col(node))
        case ast.Constant(value=int() | float() | str() as value):
            return value
        case ast.UnaryOp(op=ast.USub(), operand=ast.Constant(value=int() | float() as value)) if not isinstance(
            value, bool
        ):
            return -value
        case ast.Name(id=name) if name not in FIELDS:
            raise RuleError(f'"{name}" is not a field. If it is text, put it in quotes.', _col(node))
        case _:
            raise _unsupported(node)


def _kind(value: Value) -> Kind:
    return "text" if isinstance(value, str) else "number"


def _same_kind(left: Kind, right: Kind, node: ast.expr) -> None:
    if left != right:
        raise RuleError(f"This compares a {left} with a {right}, so it could never match.", _col(node))


def _unsupported(node: ast.expr) -> RuleError:
    if isinstance(node, ast.Call):
        return RuleError("Functions cannot be used in a condition.", _col(node))
    return RuleError("Only comparisons joined with and, or, not are supported.", _col(node))


def _col(node: ast.expr) -> int:
    return node.col_offset + 1
