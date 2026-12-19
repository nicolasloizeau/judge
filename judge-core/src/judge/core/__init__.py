"""``judge.core`` -- language-agnostic sandboxed verification.

Stdlib only. Language packages (``judge.python``, ``judge.lean`` and future
siblings) supply an image, an in-sandbox harness and a fixture set; everything
about *policy*, *verdicts* and *containment* lives here.
"""

from __future__ import annotations

from judge.core.backend import Backend
from judge.core.backends.gvisor import GvisorBackend
from judge.core.backends.local import LocalInsecureBackend, ProcessLimits, run_process
from judge.core.policy import (
    DEFAULT_POLICY,
    BindMount,
    SandboxPolicy,
    describe_policy,
    docker_run_args,
)
from judge.core.protocol import (
    SENTINEL,
    RawOutcome,
    Request,
    Result,
    extract_frame,
    extract_result,
    frame_line,
    new_nonce,
    new_seed,
    read_contract,
    resolve_seed,
    verdict_from_outcome,
)
from judge.core.selftest import (
    DEFAULT_BUDGET,
    CaseResult,
    Fixture,
    SelftestReport,
    run_selftest,
)
from judge.core.types import (
    MAX_VALUE_BITS,
    Budget,
    BudgetError,
    ContractError,
    ContractReader,
    Direction,
    Reason,
    Value,
    Verdict,
    check_value,
    decode_value,
    encode_value,
    format_value,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_BUDGET",
    "DEFAULT_POLICY",
    "MAX_VALUE_BITS",
    "SENTINEL",
    "Backend",
    "BindMount",
    "Budget",
    "BudgetError",
    "CaseResult",
    "ContractError",
    "ContractReader",
    "Direction",
    "Fixture",
    "GvisorBackend",
    "LocalInsecureBackend",
    "ProcessLimits",
    "RawOutcome",
    "Reason",
    "Request",
    "Result",
    "SandboxPolicy",
    "SelftestReport",
    "Value",
    "Verdict",
    "__version__",
    "check_value",
    "decode_value",
    "describe_policy",
    "docker_run_args",
    "encode_value",
    "extract_frame",
    "extract_result",
    "format_value",
    "frame_line",
    "new_nonce",
    "new_seed",
    "read_contract",
    "resolve_seed",
    "run_process",
    "run_selftest",
    "verdict_from_outcome",
]
