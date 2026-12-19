"""Core value types: budgets, reasons, verdicts.

Pure stdlib. Everything here is JSON-round-trippable so the same types can cross
the sandbox boundary (harness -> backend) unchanged.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from fractions import Fraction
from typing import Any


class Reason(StrEnum):
    """Why a verification ended the way it did.

    ``ACCEPTED`` is the only accepting outcome. Everything else is a
    non-acceptance; the distinctions exist for diagnostics, not for policy.

    ``VERIFIER_FAULT`` is what ``judge-python`` reports for a verifier that
    raised or would not compile; ``BUILD_FAILED`` is the same situation for a
    language whose verifier is compiled first (``judge-lean``: the verifier
    module does not elaborate, or defines no ``Spec``).
    """

    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    TIMEOUT = "TIMEOUT"
    OOM = "OOM"
    CRASH = "CRASH"
    VERIFIER_FAULT = "VERIFIER_FAULT"
    BUILD_FAILED = "BUILD_FAILED"
    SOLUTION_TOO_LARGE = "SOLUTION_TOO_LARGE"
    INTERNAL_ERROR = "INTERNAL_ERROR"

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value


class BudgetError(ValueError):
    """Raised when a caller supplies a budget that cannot be enforced."""


class Direction(StrEnum):
    """Which way a numeric verifier's value is better.

    A verifier with a direction does not answer yes or no: it reports a number
    ``y`` for a feasible solution, and whoever consumes the verdict compares
    ``y`` with a threshold -- ``y <= tau`` for ``MIN``, ``y >= tau`` for
    ``MAX``. A boolean verifier has no direction (``None``).
    """

    MIN = "min"
    MAX = "max"

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value


Value = int | float | Fraction
"""What a numeric verifier reports: ``int`` or ``float`` from ``judge-python``,
``int`` (for ``Nat`` / ``Int``) or :class:`~fractions.Fraction` (for ``Rat``)
from ``judge-lean``. Never ``bool``, never NaN or an infinity."""

MAX_VALUE_BITS = 8192
"""Bound on the size of an integer value (or of a fraction's numerator and
denominator): about 2,500 decimal digits. Keeps every value well inside
Python's int/str conversion limit, so encoding one can never fail."""

ContractReader = Callable[[str], Direction | None]
"""Reads a verifier's source *as text, before anything runs* and says whether it
is boolean (``None``) or numeric, and in which direction. Raises
:class:`ContractError` for a source that declares no coherent contract."""


class ContractError(ValueError):
    """A verifier's source declares an incoherent contract (e.g. both
    ``minimize`` and ``maximize``). Folded into a non-accepting verdict."""


_FRACTION_RE = re.compile(r"^(-?[0-9]+)/([0-9]+)$")


def check_value(value: object) -> Value:
    """Return ``value`` if it is a well-formed :data:`Value`, else raise ``ValueError``.

    ``bool`` is refused even though it is an ``int`` subclass; floats must be
    finite; integers and fractions must fit in :data:`MAX_VALUE_BITS`.
    Subclasses are refused too, so the value is plain data.
    """
    kind = type(value)
    # `type(...) is` as well as isinstance: bool, numpy scalars and other
    # subclasses are refused; isinstance is what lets the type checker narrow.
    if isinstance(value, int) and kind is int:
        if value.bit_length() > MAX_VALUE_BITS:
            raise ValueError(f"integer value exceeds {MAX_VALUE_BITS} bits")
        return value
    if isinstance(value, float) and kind is float:
        if not math.isfinite(value):
            raise ValueError(f"value must be finite, got {value!r}")
        return value
    if isinstance(value, Fraction) and kind is Fraction:
        if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_VALUE_BITS:
            raise ValueError(f"fraction value exceeds {MAX_VALUE_BITS} bits")
        return value
    raise ValueError(f"value must be int, float or Fraction, got {kind.__name__}")


def encode_value(value: Value) -> int | float | str:
    """JSON-ready form: ints and floats as numbers, a fraction as ``"num/den"``."""
    value = check_value(value)
    if isinstance(value, Fraction):
        return f"{value.numerator}/{value.denominator}"
    return value


def decode_value(raw: object) -> Value:
    """Inverse of :func:`encode_value`; raises ``ValueError`` for anything else."""
    if isinstance(raw, str):
        match = _FRACTION_RE.match(raw)
        if match is None:
            raise ValueError(f"malformed fraction value {raw[:40]!r}")
        num, den = match.groups()
        if len(num) > 4000 or len(den) > 4000:
            raise ValueError("fraction value too long")
        if int(den) == 0:
            raise ValueError("fraction value has a zero denominator")
        return check_value(Fraction(int(num), int(den)))
    return check_value(raw)


def format_value(value: Value) -> str:
    """Human-readable rendering: ``repr`` for floats so no digit is lost."""
    if isinstance(value, Fraction):
        return f"{value.numerator}/{value.denominator}"
    return repr(value)


@dataclass(frozen=True, slots=True)
class Budget:
    """A blunt resource envelope for one verification.

    The same type is reused for *measured* usage in :attr:`Verdict.used`; in that
    role ``max_solution_bytes`` carries the actual solution size and the
    ``build_*`` fields stay ``None``.

    ``build_s`` / ``build_mem`` are reserved for a sibling that wants a separate
    build envelope. Neither ``judge-python`` nor ``judge-lean`` uses them:
    ``judge-lean`` applies one ``Budget`` to each of its stages independently
    and leaves both ``None``.
    """

    wall_s: float
    cpu_s: float
    mem_bytes: int
    max_solution_bytes: int
    build_s: float | None = None
    build_mem: int | None = None

    def validate(self) -> None:
        """Reject budgets that are not enforceable. Not called on ``used``."""
        for name in ("wall_s", "cpu_s"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or value <= 0:
                raise BudgetError(f"{name} must be a positive number, got {value!r}")
        for name in ("mem_bytes", "max_solution_bytes"):
            value = getattr(self, name)
            if not isinstance(value, int) or value <= 0:
                raise BudgetError(f"{name} must be a positive int, got {value!r}")
        for name in ("build_s", "build_mem"):
            value = getattr(self, name)
            if value is not None and value <= 0:
                raise BudgetError(f"{name} must be positive or None, got {value!r}")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Budget:
        return cls(
            wall_s=float(data["wall_s"]),
            cpu_s=float(data["cpu_s"]),
            mem_bytes=int(data["mem_bytes"]),
            max_solution_bytes=int(data["max_solution_bytes"]),
            build_s=None if data.get("build_s") is None else float(data["build_s"]),
            build_mem=None if data.get("build_mem") is None else int(data["build_mem"]),
        )


@dataclass(frozen=True, slots=True)
class Verdict:
    """The structured result of one verification.

    ``accepted`` is redundant with ``reason == Reason.ACCEPTED`` by construction:
    backends derive it rather than trusting anything that came out of the
    sandbox.

    ``detail`` is a short human-readable diagnostic (exception text, exit code,
    ...). It is advisory only and always derived from untrusted output, so never
    branch on it.
    """

    accepted: bool
    reason: Reason
    used: Budget
    seed: int
    """The RNG seed this run used. ``judge-python`` draws one per verification;
    ``judge-lean`` has no randomness and records ``0``."""
    image_digest: str
    host: dict[str, Any] = field(default_factory=dict)
    detail: str = ""
    value: Value | None = None
    """The number a numeric verifier reported for an accepted solution.
    ``None`` for boolean verifiers and for every non-accepting verdict."""
    direction: Direction | None = None
    """``MIN`` / ``MAX`` for a numeric verifier, ``None`` for a boolean one.
    Recorded whatever the reason, so a verdict says what kind of problem it is."""

    @classmethod
    def make(
        cls,
        reason: Reason,
        *,
        used: Budget,
        seed: int,
        image_digest: str,
        host: dict[str, Any] | None = None,
        detail: str = "",
        value: Value | None = None,
        direction: Direction | None = None,
    ) -> Verdict:
        """Build a verdict with ``accepted`` derived from ``reason``.

        ``value`` is kept only on an ``ACCEPTED`` verdict of a numeric verifier;
        an accepted numeric verdict without a value is a contradiction and
        raises ``ValueError`` (a bug in the caller, never hostile input).
        """
        accepted = reason is Reason.ACCEPTED
        if not accepted or direction is None:
            value = None
        elif value is None:
            raise ValueError("an accepted numeric verdict needs a value")
        else:
            value = check_value(value)
        return cls(
            accepted=accepted,
            reason=reason,
            used=used,
            seed=seed,
            image_digest=image_digest,
            host=dict(host or {}),
            detail=detail,
            value=value,
            direction=direction,
        )

    def as_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "reason": self.reason.value,
            "used": self.used.as_dict(),
            "seed": self.seed,
            "image_digest": self.image_digest,
            "host": self.host,
            "detail": self.detail,
            "value": None if self.value is None else encode_value(self.value),
            "direction": None if self.direction is None else self.direction.value,
        }

    def to_json(self, *, indent: int | None = None) -> str:
        return json.dumps(self.as_dict(), indent=indent, sort_keys=True)

    def pretty(self) -> str:
        """Multi-line human-readable rendering for the CLI."""
        mark = "ACCEPTED" if self.accepted else "NOT ACCEPTED"
        lines = [
            f"{mark}  ({self.reason.value})",
        ]
        if self.direction is not None:
            shown = "-" if self.value is None else format_value(self.value)
            lines.append(f"  value         : {shown}  ({self.direction.value}imize)")
        lines += [
            f"  seed          : {self.seed}",
            f"  image_digest  : {self.image_digest or '-'}",
            f"  wall_s        : {self.used.wall_s:.3f}",
            f"  cpu_s         : {self.used.cpu_s:.3f}",
            f"  mem_bytes     : {self.used.mem_bytes}",
            f"  solution_bytes: {self.used.max_solution_bytes}",
        ]
        if self.detail:
            lines.append(f"  detail        : {self.detail}")
        for key in sorted(self.host):
            lines.append(f"  host.{key:<9}: {self.host[key]}")
        return "\n".join(lines)
