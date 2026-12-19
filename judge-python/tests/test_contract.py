"""Reading a verifier's entry point from its source text."""

from __future__ import annotations

import pytest

from judge.core.types import ContractError, Direction
from judge.python.contract import entry_point, read_direction


@pytest.mark.parametrize(
    ("src", "expected"),
    [
        ("def verify(s, rng): return True", None),
        ("def minimize(s, rng): return 1.0", Direction.MIN),
        ("def maximize(s, rng): return 1", Direction.MAX),
        ("x = 1", None),
        ("", None),
        # Only a top-level `def` counts: anything else leaves the verifier boolean.
        ("minimize = lambda s, rng: 1.0", None),
        ("from scoring import maximize", None),
        ("if True:\n    def maximize(s, rng): return 1\n", None),
        ("def verify(s, rng):\n    def minimize(): pass\n    return True\n", None),
        ("class K:\n    def maximize(self): pass\n", None),
    ],
)
def test_direction_follows_the_top_level_def(src: str, expected: Direction | None) -> None:
    assert read_direction(src) is expected


@pytest.mark.parametrize(
    "src",
    [
        "def minimize(s, r): return 1\ndef maximize(s, r): return 1\n",
        "def verify(s, r): return True\ndef minimize(s, r): return 1\n",
    ],
)
def test_more_than_one_entry_point_is_a_contract_error(src: str) -> None:
    with pytest.raises(ContractError, match="exactly one"):
        read_direction(src)


def test_unparseable_source_is_left_to_the_harness() -> None:
    assert read_direction("def minimize(:\n") is None
    assert read_direction("x = 1\0") is None


def test_entry_point_names() -> None:
    assert entry_point(None) == "verify"
    assert entry_point(Direction.MIN) == "minimize"
    assert entry_point(Direction.MAX) == "maximize"
