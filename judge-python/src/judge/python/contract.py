"""Which entry point a Python verifier defines. Pure; reads source text only.

A Python verifier defines exactly one of three top-level functions:

``verify(solution, rng) -> bool``
    boolean: ``ACCEPTED`` iff it returns the ``True`` singleton.
``minimize(solution, rng) -> int | float``
    numeric, smaller is better: the returned number is the verdict's ``value``.
``maximize(solution, rng) -> int | float``
    numeric, larger is better.

The choice is made here, on the host, from the top-level ``def`` statements
of the source -- *before anything runs*, like the ``-- judge: allow`` header of
a Lean verifier. The harness is then told which function to call, so nothing
the verifier (or a solution it ``exec``\\ s) does at runtime can change the
direction, and a platform can learn a problem's direction without running it.
"""

from __future__ import annotations

import ast

from judge.core.types import ContractError, Direction

ENTRY_POINTS: dict[str, Direction | None] = {
    "verify": None,
    "minimize": Direction.MIN,
    "maximize": Direction.MAX,
}
"""Entry-point name -> the direction it declares (``None``: boolean)."""


def entry_point(direction: Direction | None) -> str:
    """The function a verifier with this direction must define."""
    return next(name for name, value in ENTRY_POINTS.items() if value is direction)


def read_direction(verifier_src: str) -> Direction | None:
    """``None`` for a ``verify`` verifier, else the direction it declares.

    Only a top-level ``def minimize`` / ``def maximize`` makes a verifier
    numeric; one bound any other way (assignment, import) is not seen, and the
    verifier is then treated as boolean. Raises :class:`ContractError` when
    more than one entry point is defined.

    A source that does not parse is reported as boolean: the harness then
    fails to compile it and reports ``VERIFIER_FAULT``, as it always has.
    """
    try:
        tree = ast.parse(verifier_src)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    defined = {stmt.name for stmt in tree.body if isinstance(stmt, ast.FunctionDef)}
    found = [name for name in ENTRY_POINTS if name in defined]
    if len(found) > 1:
        names = " and ".join(f"{n}()" for n in found)
        raise ContractError(
            f"verifier defines {names}; define exactly one of verify(), minimize(), maximize()"
        )
    return ENTRY_POINTS[found[0]] if found else None
