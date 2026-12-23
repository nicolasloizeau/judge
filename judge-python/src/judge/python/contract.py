"""Which kind a Python verifier is. Pure; reads source text only.

Every Python verifier defines ``verify(solution, rng)``. Its kind comes from an
optional top-level declaration:

no ``DIRECTION``
    boolean: ``ACCEPTED`` iff ``verify`` returns the ``True`` singleton.
``DIRECTION = "min"``
    numeric, smaller is better: ``verify`` returns the score (``int | float``).
``DIRECTION = "max"``
    numeric, larger is better.

The kind is read here, on the host, from the source text -- *before anything
runs*, like the ``-- judge: allow`` header of a Lean verifier. The harness is
told the direction by the host and never reads ``DIRECTION`` itself, so nothing
the verifier (or a solution it ``exec``\\ s) does at runtime can change it, and
a platform can learn a problem's direction without running it.
"""

from __future__ import annotations

import ast

from judge.core.types import ContractError, Direction

ENTRY_POINT = "verify"
"""The one function every Python verifier defines."""

DIRECTION_NAME = "DIRECTION"
DIRECTIONS: dict[str, Direction] = {"min": Direction.MIN, "max": Direction.MAX}
"""The values ``DIRECTION`` may be assigned, and the direction each declares."""


def read_direction(verifier_src: str) -> Direction | None:
    """``None`` for a boolean verifier, else the direction it declares.

    The declaration must be exactly one top-level ``DIRECTION = "min"`` or
    ``DIRECTION = "max"``, a string literal. Any other binding of the name --
    a second assignment, another value, a computed one, an import, one inside
    an ``if`` or a function -- raises :class:`ContractError`, so a verifier is
    never silently read as a kind it did not mean.

    A source that does not parse is reported as boolean: the harness then
    fails to compile it and reports ``VERIFIER_FAULT``, as it always has.
    """
    try:
        tree = ast.parse(verifier_src)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    bindings = [node for node in ast.walk(tree) if _binds_direction(node)]
    if not bindings:
        return None
    declared = _declared_value(bindings[0], tree)
    if len(bindings) > 1 or declared not in DIRECTIONS:
        raise ContractError(
            f'declare the direction once, at top level, as {DIRECTION_NAME} = "min" '
            f'or {DIRECTION_NAME} = "max" (or leave it out for a yes/no verifier)'
        )
    return DIRECTIONS[declared]


def _binds_direction(node: ast.AST) -> bool:
    if isinstance(node, ast.Name):
        return node.id == DIRECTION_NAME and isinstance(node.ctx, (ast.Store, ast.Del))
    if isinstance(node, ast.alias):
        return (node.asname or node.name.split(".")[0]) == DIRECTION_NAME
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name == DIRECTION_NAME
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        return DIRECTION_NAME in node.names
    return False


def _declared_value(binding: ast.AST, tree: ast.Module) -> str | None:
    """The literal a top-level ``DIRECTION = "..."`` assigns, else None."""
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and stmt.targets[0] is binding
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            return stmt.value.value
    return None
