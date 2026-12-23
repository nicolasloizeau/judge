"""Reading a verifier's kind from its source text."""

from __future__ import annotations

import pytest

from judge.core.types import ContractError, Direction
from judge.python.contract import read_direction

VERIFY = "\ndef verify(s, rng): return 1\n"


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("def verify(s, rng): return True", None),
        ('DIRECTION = "min"' + VERIFY, Direction.MIN),
        ("DIRECTION = 'max'" + VERIFY, Direction.MAX),
        ("x = 1", None),
        ("", None),
        # Other names, and a string that merely mentions it, declare nothing.
        ('direction = "min"' + VERIFY, None),
        ('def verify(s, rng):\n    return "DIRECTION"\n', None),
    ],
)
def test_direction_is_the_top_level_literal(src: str, expected: Direction | None) -> None:
    assert read_direction(src) is expected


@pytest.mark.parametrize(
    "src",
    [
        'DIRECTION = "min"\nDIRECTION = "max"\n',
        'DIRECTION = "minimize"\n',
        'DIRECTION = "m" + "in"\n',
        "DIRECTION = None\n",
        'DIRECTION: str = "min"\n',
        "from scoring import DIRECTION\n",
        'if True:\n    DIRECTION = "max"\n',
        'def verify(s, rng):\n    DIRECTION = "max"\n    return 1\n',
        'DIRECTION = "min"\ndef DIRECTION(): pass\n',
    ],
)
def test_any_other_binding_is_a_contract_error(src: str) -> None:
    with pytest.raises(ContractError, match="declare the direction once"):
        read_direction(src)


def test_unparseable_source_is_left_to_the_harness() -> None:
    assert read_direction('DIRECTION = "min"\ndef verify(:\n') is None
    assert read_direction("x = 1\0") is None
