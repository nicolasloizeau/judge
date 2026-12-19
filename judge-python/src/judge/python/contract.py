"""Which entry point a Python verifier defines. Pure; reads source text only.

A Python verifier defines exactly one of three top-level functions:

``verify(solution, rng) -> bool``
    boolean: ``ACCEPTED`` iff it returns the ``True`` singleton.
``minimize(solution, rng) -> int | float``
    numeric, smaller is better: the returned number is the verdict's ``value``.
``maximize(solution, rng) -> int | float``
    numeric, larger is better.

The choice is made here, on the host, by parsing the source *before anything
runs* -- like the ``-- judge: allow`` header of a Lean verifier. The harness is
then told which function to call. Nothing the verifier (or a solution it
``exec``\\ s) does at runtime can change the direction, and a platform can
learn the direction of a problem at posting time without running its verifier.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable

from judge.core.types import ContractError, Direction

ENTRY_POINTS: dict[str, Direction | None] = {
    "verify": None,
    "minimize": Direction.MIN,
    "maximize": Direction.MAX,
}
"""Entry-point name -> the direction it declares (``None``: boolean)."""


def entry_point(direction: Direction | None) -> str:
    """The function a verifier with this direction must define."""
    for name, value in ENTRY_POINTS.items():
        if value is direction:
            return name
    raise AssertionError(f"no entry point for {direction!r}")  # pragma: no cover


def read_direction(verifier_src: str) -> Direction | None:
    """``None`` for a ``verify`` verifier, else the direction it declares.

    Looks at the names bound at the top level of the module -- by ``def``,
    assignment or import, including inside top-level ``if``/``try``/``with``
    blocks, but not inside functions or classes. Raises :class:`ContractError`
    when more than one entry point is bound.

    A source that does not parse is reported as boolean: the harness then
    fails to compile it and reports ``VERIFIER_FAULT``, as it always has.
    """
    try:
        tree = ast.parse(verifier_src)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    bound = [name for name in ENTRY_POINTS if name in _top_level_names(tree.body)]
    if len(bound) > 1:
        names = " and ".join(f"{n}()" for n in bound)
        raise ContractError(
            f"verifier defines {names}; define exactly one of verify(), minimize(), maximize()"
        )
    return ENTRY_POINTS[bound[0]] if bound else None


def _top_level_names(body: Iterable[ast.stmt]) -> set[str]:
    names: set[str] = set()
    for stmt in body:
        match stmt:
            case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name):
                names.add(name)
            case ast.ClassDef(name=name):
                names.add(name)
            case ast.Assign(targets=targets):
                for target in targets:
                    names |= _target_names(target)
            case ast.AnnAssign(target=target) | ast.AugAssign(target=target):
                names |= _target_names(target)
            case ast.Import(names=aliases) | ast.ImportFrom(names=aliases):
                for alias in aliases:
                    names.add(alias.asname or alias.name.split(".")[0])
            case ast.If(body=b, orelse=o) | ast.For(body=b, orelse=o) | ast.While(body=b, orelse=o):
                names |= _top_level_names([*b, *o])
            case ast.With(body=b):
                names |= _top_level_names(b)
            case (
                ast.Try(body=b, handlers=h, orelse=o, finalbody=f)
                | ast.TryStar(body=b, handlers=h, orelse=o, finalbody=f)
            ):
                inner = [s for handler in h for s in handler.body]
                names |= _top_level_names([*b, *inner, *o, *f])
    return names


def _target_names(target: ast.expr) -> set[str]:
    match target:
        case ast.Name(id=name):
            return {name}
        case ast.Tuple(elts=elts) | ast.List(elts=elts):
            return {n for elt in elts for n in _target_names(elt)}
        case ast.Starred(value=value):
            return _target_names(value)
    return set()
