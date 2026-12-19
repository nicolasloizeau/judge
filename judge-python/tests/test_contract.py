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
        ("minimize = lambda s, rng: 1.0", Direction.MIN),
        ("from scoring import maximize", Direction.MAX),
        ("from scoring import score as minimize", Direction.MIN),
        ("import maximize", Direction.MAX),
        ("if True:\n    def maximize(s, rng): return 1\n", Direction.MAX),
        ("try:\n    pass\nexcept Exception:\n    minimize = None\n", Direction.MIN),
        ("a, (minimize, b) = 1, (2, 3)", Direction.MIN),
        ("x = 1", None),
        ("", None),
    ],
)
def test_direction_follows_the_top_level_binding(src: str, expected: Direction | None) -> None:
    assert read_direction(src) is expected


def test_names_inside_functions_and_classes_do_not_count() -> None:
    src = (
        "def verify(s, rng):\n"
        "    def minimize(): pass\n"
        "    return True\n"
        "class K:\n"
        "    def maximize(self): pass\n"
    )
    assert read_direction(src) is None


def test_attribute_assignment_does_not_bind_a_name() -> None:
    assert read_direction("import types\nm = types.SimpleNamespace()\nm.minimize = 1\n") is None


@pytest.mark.parametrize(
    "src",
    [
        "def minimize(s, r): return 1\ndef maximize(s, r): return 1\n",
        "def verify(s, r): return True\ndef minimize(s, r): return 1\n",
        "def verify(s, r): return True\nmaximize = verify\n",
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
