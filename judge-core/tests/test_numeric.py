"""Numeric verdicts: values, directions, seeds, and the protocol that carries them."""

from __future__ import annotations

import json
import math
from fractions import Fraction

import pytest

from judge.core.protocol import (
    Request,
    Result,
    extract_result,
    read_contract,
    resolve_seed,
    verdict_from_outcome,
)
from judge.core.selftest import CaseResult, Fixture
from judge.core.types import (
    MAX_VALUE_BITS,
    Budget,
    ContractError,
    Direction,
    Reason,
    Value,
    Verdict,
    check_value,
    decode_value,
    encode_value,
)

BUDGET = Budget(wall_s=5.0, cpu_s=5.0, mem_bytes=1024, max_solution_bytes=16)
NONCE = "c" * 32


# -- values --------------------------------------------------------------------


@pytest.mark.parametrize("value", [0, -7, 10**600, 1.5, -0.0, 1e-300, Fraction(1, 3)])
def test_values_roundtrip_exactly_through_json(value: Value) -> None:
    restored = decode_value(json.loads(json.dumps(encode_value(value))))
    assert restored == value and type(restored) is type(value)


def test_a_fraction_is_encoded_as_num_over_den() -> None:
    assert encode_value(Fraction(-22, 7)) == "-22/7"
    assert decode_value("6/4") == Fraction(3, 2)


@pytest.mark.parametrize(
    "bad",
    [
        True,
        False,
        math.nan,
        math.inf,
        -math.inf,
        None,
        "3",
        [1],
        2 ** (MAX_VALUE_BITS + 1),
        Fraction(1, 2 ** (MAX_VALUE_BITS + 1)),
    ],
)
def test_check_value_refuses_everything_else(bad: object) -> None:
    with pytest.raises(ValueError):
        check_value(bad)


def test_int_subclasses_are_refused() -> None:
    class Sneaky(int):
        pass

    with pytest.raises(ValueError):
        check_value(Sneaky(3))


@pytest.mark.parametrize("raw", ["1/0", "1/-2", "a/b", "1.5/2", " 1/2", "1/2 ", "x" * 50])
def test_decode_refuses_malformed_fractions(raw: str) -> None:
    with pytest.raises(ValueError):
        decode_value(raw)


# -- verdicts ------------------------------------------------------------------


def test_accepted_numeric_verdict_keeps_its_value() -> None:
    verdict = Verdict.make(
        Reason.ACCEPTED, used=BUDGET, seed=1, image_digest="d", value=3.5, direction=Direction.MIN
    )
    assert verdict.accepted and verdict.value == 3.5 and verdict.direction is Direction.MIN
    payload = json.loads(verdict.to_json())
    assert payload["value"] == 3.5 and payload["direction"] == "min"


def test_a_non_accepting_verdict_never_carries_a_value() -> None:
    verdict = Verdict.make(
        Reason.REJECTED, used=BUDGET, seed=1, image_digest="d", value=3, direction=Direction.MAX
    )
    assert verdict.value is None and verdict.direction is Direction.MAX


def test_a_boolean_verdict_never_carries_a_value() -> None:
    verdict = Verdict.make(Reason.ACCEPTED, used=BUDGET, seed=1, image_digest="d", value=3)
    assert verdict.value is None and verdict.direction is None


def test_an_accepted_numeric_verdict_without_value_is_a_caller_bug() -> None:
    with pytest.raises(ValueError):
        Verdict.make(
            Reason.ACCEPTED, used=BUDGET, seed=1, image_digest="d", direction=Direction.MIN
        )


def test_pretty_shows_value_and_direction() -> None:
    text = Verdict.make(
        Reason.ACCEPTED,
        used=BUDGET,
        seed=1,
        image_digest="d",
        value=Fraction(1, 3),
        direction=Direction.MAX,
    ).pretty()
    assert "1/3" in text and "maximize" in text


# -- protocol ------------------------------------------------------------------


def test_request_carries_the_direction() -> None:
    request = Request(NONCE, 5, "src", "sol", BUDGET, direction=Direction.MAX)
    assert Request.decode(request.encode()) == request
    boolean = Request(NONCE, 5, "src", "sol", BUDGET)
    assert Request.decode(boolean.encode()).direction is None


def _line(reason: Reason, value: Value | None = None) -> str:
    result = Result(reason, wall_s=1.0, cpu_s=0.5, mem_bytes=10, solution_bytes=3, value=value)
    return result.encode_line(NONCE)


def test_result_carries_the_value() -> None:
    result = extract_result(_line(Reason.ACCEPTED, Fraction(5, 2)), NONCE)
    assert result is not None and result.value == Fraction(5, 2)


def test_a_frame_with_a_malformed_value_is_skipped() -> None:
    forged = "@@JUDGE-VERDICT@@" + NONCE + ' {"reason": "ACCEPTED", "value": NaN}'
    assert extract_result(forged, NONCE) is None
    forged = "@@JUDGE-VERDICT@@" + NONCE + ' {"reason": "ACCEPTED", "value": true}'
    assert extract_result(forged, NONCE) is None


def _verdict(stdout: str, direction: Direction | None) -> Verdict:
    return verdict_from_outcome(
        stdout=stdout,
        nonce=NONCE,
        seed=1,
        image_digest="d",
        host={},
        solution_bytes=3,
        wall_s=1.0,
        exit_code=0,
        timed_out=False,
        direction=direction,
    )


def test_numeric_acceptance_flows_into_the_verdict() -> None:
    verdict = _verdict(_line(Reason.ACCEPTED, 12), Direction.MIN)
    assert verdict.accepted and verdict.value == 12 and verdict.direction is Direction.MIN


def test_numeric_acceptance_without_a_value_is_not_believed() -> None:
    verdict = _verdict(_line(Reason.ACCEPTED), Direction.MIN)
    assert verdict.reason is Reason.CRASH and verdict.value is None


def test_a_value_for_a_boolean_verifier_is_not_believed() -> None:
    verdict = _verdict(_line(Reason.ACCEPTED, 1), None)
    assert verdict.reason is Reason.CRASH


def test_a_rejected_numeric_result_keeps_its_direction() -> None:
    verdict = _verdict(_line(Reason.REJECTED), Direction.MAX)
    assert verdict.reason is Reason.REJECTED and verdict.direction is Direction.MAX


def test_a_timeout_drops_any_value() -> None:
    verdict = verdict_from_outcome(
        stdout=_line(Reason.ACCEPTED, 1),
        nonce=NONCE,
        seed=1,
        image_digest="d",
        host={},
        solution_bytes=3,
        wall_s=1.0,
        exit_code=0,
        timed_out=True,
        direction=Direction.MIN,
    )
    assert verdict.reason is Reason.TIMEOUT and verdict.value is None


# -- seeds and contracts -------------------------------------------------------


def test_resolve_seed_keeps_a_given_seed_and_draws_otherwise() -> None:
    assert resolve_seed(12345) == 12345
    assert 0 <= resolve_seed(None) < 2**64


@pytest.mark.parametrize("bad", [-1, 2**64, True, 1.0, "7"])
def test_resolve_seed_refuses_bad_seeds(bad: object) -> None:
    with pytest.raises(ValueError):
        resolve_seed(bad)  # type: ignore[arg-type]


def test_read_contract_defaults_to_boolean() -> None:
    assert read_contract(None, "anything") is None
    assert read_contract(lambda src: Direction.MAX, "anything") is Direction.MAX

    def broken(src: str) -> Direction | None:
        raise ContractError("both")

    with pytest.raises(ContractError):
        read_contract(broken, "anything")


# -- selftest --------------------------------------------------------------------


def _case(fixture: Fixture, verdict: Verdict) -> CaseResult:
    return CaseResult(fixture=fixture, verdict=verdict, elapsed_s=0.0)


def test_a_fixture_value_must_match_exactly_and_by_type() -> None:
    fixture = Fixture.of("f", "src", "sol", Reason.ACCEPTED, value=3, direction=Direction.MIN)

    def verdict(value: Value, direction: Direction = Direction.MIN) -> Verdict:
        return Verdict.make(
            Reason.ACCEPTED,
            used=BUDGET,
            seed=1,
            image_digest="d",
            value=value,
            direction=direction,
        )

    assert _case(fixture, verdict(3)).passed
    assert not _case(fixture, verdict(4)).passed
    assert not _case(fixture, verdict(3.0)).passed
    assert not _case(fixture, verdict(3, Direction.MAX)).passed


def test_a_fixture_value_requires_acceptance() -> None:
    with pytest.raises(ValueError):
        Fixture.of("f", "src", "sol", Reason.REJECTED, value=1)
