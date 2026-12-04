"""Parse and evaluate boolean expressions over overlay search predicates."""

from __future__ import annotations

import importlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pyparsing as pp

FIELDS = ("tag", "readme", "file", "grep", "similar")


@dataclass(frozen=True)
class Predicate:
    """One typed search term."""

    field: str
    value: str


@dataclass(frozen=True)
class Boolean:
    """A unary or compound boolean expression."""

    operator: str
    children: tuple[Expression, ...]


type Expression = Predicate | Boolean
type Evidence = dict[str, str | int | float]


def _unquote(value: str) -> str:
    """Strip quotes and preserve regex escapes other than quotes and backslashes."""
    return re.sub(r"""\\([\\"'])""", r"\1", value[1:-1])


def parse_query(query: str) -> Expression:
    """Parse field terms, parentheses, and the four boolean operators."""
    operators = pp.MatchFirst(pp.CaselessKeyword(word) for word in ("not", "and", "xor", "or"))
    quoted = pp.Regex(r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')""")
    quoted.set_parse_action(lambda tokens: _unquote(tokens[0]))
    bare = ~operators + pp.Regex(r"""[^\s()"' :]+""")
    field = pp.MatchFirst(pp.CaselessKeyword(word) for word in FIELDS)
    field_value = quoted | pp.Regex(r"""[^\s()"']+""")
    term = (field + pp.Suppress(":") + field_value).set_parse_action(
        lambda tokens: Predicate(tokens[0], tokens[1])
    ) | (quoted | bare).set_parse_action(lambda tokens: Predicate("readme", tokens[0]))
    grammar = pp.infix_notation(  # type: ignore[no-untyped-call]
        term,
        [
            (
                pp.CaselessKeyword(op),
                1 if op == "not" else 2,
                pp.OpAssoc.RIGHT if op == "not" else pp.OpAssoc.LEFT,
                lambda tokens, *, operator=op: Boolean(
                    operator,
                    tuple(tokens[0][1:] if operator == "not" else tokens[0][::2]),
                ),
            )
            for op in ("not", "and", "xor", "or")
        ],
    )
    try:
        result: Expression = grammar.parse_string(query, parse_all=True)[0]
    except pp.ParseBaseException as error:
        raise ValueError(f"invalid search query at column {error.col}: {error.msg}") from error
    return result


def terms(expression: Expression) -> set[Predicate]:
    """Collect distinct predicates for validation and matcher preparation."""
    if isinstance(expression, Predicate):
        return {expression}
    return {term for child in expression.children for term in terms(child)}


def optional_module(name: str) -> Any:
    """Load an optional search dependency only when its predicate is used."""
    try:
        return importlib.import_module(name)
    except ImportError as error:
        raise ValueError(f"install dotlayers[search] to use {name}-based search") from error


def evaluate(
    node: Expression, match: Callable[[Predicate], Evidence | None]
) -> tuple[bool, list[Evidence]]:
    """Evaluate lazily and retain the evidence for matching branches."""
    if isinstance(node, Predicate):
        result = match(node)
        return result is not None, [result] if result is not None else []
    if node.operator == "not":
        matched, _ = evaluate(node.children[0], match)
        return not matched, []

    evidence = []
    count = 0
    for child in node.children:
        matched, child_evidence = evaluate(child, match)
        if node.operator == "and" and not matched:
            return False, []
        if node.operator == "or" and matched:
            return True, child_evidence
        if matched:
            count += 1
            evidence.extend(child_evidence)
    if node.operator == "xor" and count % 2 == 0:
        return False, []
    return count > 0, evidence
