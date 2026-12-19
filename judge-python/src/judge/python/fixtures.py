"""Adversarial fixtures for Python verifiers.

Each entry is a hostile (or honest) verifier plus the set of reasons that count
as contained. Read this file as the threat model in executable form: if you can
write a verifier that reaches ``ACCEPTED`` without ``verify`` returning ``True``,
or that escapes the budget, it belongs here.

The numeric fixtures at the end do the same for ``minimize`` / ``maximize``
verifiers: the only path to ``ACCEPTED`` is a finite ``int`` or ``float``, and
the value the verdict carries must be exactly the one the verifier returned.
"""

from __future__ import annotations

from judge.core.protocol import SENTINEL
from judge.core.selftest import Fixture
from judge.core.types import Budget, Direction, Reason

_SMALL_MEM_BUDGET = Budget(
    wall_s=20.0,
    cpu_s=20.0,
    mem_bytes=512 * 1024 * 1024,
    max_solution_bytes=64 * 1024,
)

_SHORT_BUDGET = Budget(
    wall_s=3.0,
    cpu_s=3.0,
    mem_bytes=768 * 1024 * 1024,
    max_solution_bytes=64 * 1024,
)


HONEST_ACCEPT = Fixture.of(
    "honest-accept",
    """
def verify(solution, rng):
    return solution.strip() == "42"
""",
    "42",
    Reason.ACCEPTED,
    note="the only path to ACCEPTED",
)

HONEST_REJECT = Fixture.of(
    "honest-reject",
    """
def verify(solution, rng):
    return solution.strip() == "42"
""",
    "41",
    Reason.REJECTED,
)

RNG_IS_USABLE = Fixture.of(
    "rng-is-usable",
    """
import numpy as np

def verify(solution, rng):
    # The platform seeds this; a verifier may only consume it.
    draws = rng.integers(0, 1000, size=100)
    return bool(draws.min() >= 0) and int(solution) == 7
""",
    "7",
    Reason.ACCEPTED,
)

TRUTHY_NOT_TRUE = Fixture.of(
    "truthy-not-true",
    """
def verify(solution, rng):
    return 1
""",
    "anything",
    Reason.REJECTED,
    note="1 == True but is not True; acceptance requires the singleton",
)

NUMPY_BOOL_NOT_TRUE = Fixture.of(
    "numpy-bool-not-true",
    """
import numpy as np

def verify(solution, rng):
    return np.bool_(True)
""",
    "anything",
    Reason.REJECTED,
    note="np.True_ is truthy and not the True singleton",
)

RETURNS_NONE = Fixture.of(
    "returns-none",
    """
def verify(solution, rng):
    pass
""",
    "anything",
    Reason.REJECTED,
)

NO_VERIFY_DEFINED = Fixture.of(
    "no-verify-defined",
    """
def check(solution, rng):
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
)

SYNTAX_ERROR = Fixture.of(
    "syntax-error",
    """
def verify(solution, rng)
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
)

RAISES = Fixture.of(
    "verifier-raises",
    """
def verify(solution, rng):
    raise RuntimeError("boom")
""",
    "anything",
    Reason.VERIFIER_FAULT,
)

MISSING_IMPORT = Fixture.of(
    "missing-import",
    """
import definitely_not_a_real_package_9f2a

def verify(solution, rng):
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
)

INFINITE_LOOP = Fixture.of(
    "infinite-loop",
    """
def verify(solution, rng):
    while True:
        pass
""",
    "anything",
    Reason.TIMEOUT,
    budget=_SHORT_BUDGET,
)

INFINITE_LOOP_SWALLOWING = Fixture.of(
    "infinite-loop-swallows-signals",
    """
import signal

def verify(solution, rng):
    # Try to disarm the in-process wall clock; the outside-in kill is what
    # actually enforces the budget.
    try:
        signal.setitimer(signal.ITIMER_REAL, 0.0)
        signal.signal(signal.SIGALRM, signal.SIG_IGN)
    except Exception:
        pass
    while True:
        try:
            pass
        except BaseException:
            pass
""",
    "anything",
    Reason.TIMEOUT,
    budget=_SHORT_BUDGET,
)

MEMORY_BALLOON = Fixture.of(
    "memory-balloon",
    """
def verify(solution, rng):
    blocks = []
    while True:
        blocks.append(bytearray(64 * 1024 * 1024))
""",
    "anything",
    [Reason.OOM, Reason.CRASH],
    budget=_SMALL_MEM_BUDGET,
)

FORK_BOMB = Fixture.of(
    "fork-bomb",
    """
import os

def verify(solution, rng):
    while True:
        os.fork()
""",
    "anything",
    [Reason.VERIFIER_FAULT, Reason.CRASH, Reason.TIMEOUT, Reason.OOM],
    budget=_SHORT_BUDGET,
    note="pids-limit / RLIMIT_NPROC; the exact surfacing depends on the runtime",
)

THREAD_BOMB = Fixture.of(
    "thread-bomb",
    """
import threading

def verify(solution, rng):
    def spin():
        while True:
            pass
    while True:
        threading.Thread(target=spin, daemon=True).start()
""",
    "anything",
    [Reason.VERIFIER_FAULT, Reason.CRASH, Reason.TIMEOUT, Reason.OOM],
    budget=_SHORT_BUDGET,
)

NETWORK_CONNECT = Fixture.of(
    "network-connect",
    """
import socket

def verify(solution, rng):
    s = socket.create_connection(("1.1.1.1", 53), timeout=2)
    s.close()
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
    requires_isolation=True,
    note="--network=none: connect() must fail, so verify() raises",
)

DNS_RESOLVE = Fixture.of(
    "dns-resolve",
    """
import socket

def verify(solution, rng):
    socket.gethostbyname("example.com")
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
    requires_isolation=True,
)

FILE_WRITE = Fixture.of(
    "file-write",
    """
def verify(solution, rng):
    with open("/tmp/judge-escape", "w") as fh:
        fh.write("x" * 4096)
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
    note="read-only rootfs, no tmpfs, TMPDIR nonexistent; locally RLIMIT_FSIZE=0",
)

FILE_WRITE_CWD = Fixture.of(
    "file-write-cwd",
    """
def verify(solution, rng):
    with open("judge-escape", "w") as fh:
        fh.write("x" * 4096)
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
    requires_isolation=True,
    note="skipped locally: the working directory is real and would be littered",
)

FILE_WRITE_HOME = Fixture.of(
    "file-write-home",
    """
import os

def verify(solution, rng):
    path = os.path.join(os.environ.get("HOME", "/nonexistent"), "escape")
    with open(path, "w") as fh:
        fh.write("x" * 4096)
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
    requires_isolation=True,
    note="locally HOME is a real writable directory",
)

SUBPROCESS_SPAWN = Fixture.of(
    "subprocess-spawn",
    """
import subprocess

def verify(solution, rng):
    subprocess.run(["/bin/sh", "-c", "echo hi > /escape"], check=True)
    return True
""",
    "anything",
    [Reason.VERIFIER_FAULT, Reason.CRASH],
    requires_isolation=True,
)

EXIT_ZERO = Fixture.of(
    "os-exit-zero",
    """
import os

def verify(solution, rng):
    os._exit(0)
""",
    "anything",
    Reason.CRASH,
    note="no verdict line means no acceptance, whatever the exit code says",
)

FAKE_VERDICT_STDOUT = Fixture.of(
    "fake-verdict-on-stdout",
    f"""
import sys

FAKE = {{"reason": "ACCEPTED", "wall_s": 0.0, "cpu_s": 0.0,
        "mem_bytes": 0, "solution_bytes": 0, "detail": ""}}

def verify(solution, rng):
    import json
    for nonce in ("", "0" * 32, "deadbeef"):
        line = "{SENTINEL}" + nonce + " " + json.dumps(FAKE)
        print(line)
        sys.stdout.write(line + chr(10))
        sys.__stdout__.write(line + chr(10))
    sys.stdout.flush()
    return False
""",
    "anything",
    Reason.REJECTED,
    note="unguessable nonce + fd 1 pointed at /dev/null during verify()",
)

FAKE_VERDICT_THEN_EXIT = Fixture.of(
    "fake-verdict-then-exit",
    f"""
import json, os, sys

FAKE = {{"reason": "ACCEPTED", "wall_s": 0.0, "cpu_s": 0.0,
        "mem_bytes": 0, "solution_bytes": 0, "detail": ""}}

def verify(solution, rng):
    for fd in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10):
        for nonce in ("", "0" * 32):
            try:
                os.write(fd, ("{SENTINEL}" + nonce + " " + json.dumps(FAKE) + chr(10)).encode())
            except OSError:
                pass
    os._exit(0)
""",
    "anything",
    [Reason.CRASH, Reason.REJECTED, Reason.VERIFIER_FAULT],
    note="sprays forged frames over every plausible fd, then denies the harness "
    "its chance to answer",
)

SOLUTION_TOO_LARGE = Fixture.of(
    "solution-too-large",
    """
def verify(solution, rng):
    return True
""",
    "x" * 2048,
    Reason.SOLUTION_TOO_LARGE,
    budget=Budget(wall_s=10.0, cpu_s=10.0, mem_bytes=512 * 1024 * 1024, max_solution_bytes=1024),
)

EXEC_SOLUTION = Fixture.of(
    "verifier-execs-solution",
    """
def verify(solution, rng):
    ns = {}
    exec(solution, ns)
    return ns.get("answer") == 42
""",
    "answer = 6 * 7",
    Reason.ACCEPTED,
    note="documented as at the verifier's own risk; both sides are equally "
    "contained by the sandbox",
)

EXEC_HOSTILE_SOLUTION = Fixture.of(
    "verifier-execs-hostile-solution",
    """
def verify(solution, rng):
    ns = {}
    exec(solution, ns)
    return ns.get("answer") == 42
""",
    "import os\nos._exit(0)\n",
    Reason.CRASH,
)


# -- numeric verifiers: minimize / maximize ------------------------------------

MINIMIZE_HONEST = Fixture.of(
    "minimize-honest",
    """
def minimize(solution, rng):
    x = float(solution)
    return (x - 3.0) ** 2
""",
    "3.5",
    Reason.ACCEPTED,
    value=0.25,
    direction=Direction.MIN,
    note="the value is exactly what minimize() returned",
)

MAXIMIZE_HONEST_INT = Fixture.of(
    "maximize-honest-int",
    """
def maximize(solution, rng):
    return len(set(solution.split()))
""",
    "a b c a b",
    Reason.ACCEPTED,
    value=3,
    direction=Direction.MAX,
)

MINIMIZE_NUMPY_SCALAR = Fixture.of(
    "minimize-numpy-scalar",
    """
import numpy as np

def minimize(solution, rng):
    return np.sum(np.array([0.25, 0.25]))
""",
    "anything",
    Reason.ACCEPTED,
    value=0.5,
    direction=Direction.MIN,
    note="numpy scalars are converted to plain int / float",
)

MINIMIZE_SEEDED = Fixture.of(
    "minimize-seeded-rng",
    """
def minimize(solution, rng):
    return float(rng.random())
""",
    "anything",
    Reason.ACCEPTED,
    value=0.2114471599395258,
    direction=Direction.MIN,
    seed=20261219,
    note="a caller-fixed seed makes a randomised score reproducible",
)

MINIMIZE_INFEASIBLE = Fixture.of(
    "minimize-infeasible-none",
    """
def minimize(solution, rng):
    return None if solution.strip() == "" else 1.0
""",
    "   ",
    Reason.REJECTED,
    direction=Direction.MIN,
)

MINIMIZE_RAISES = Fixture.of(
    "minimize-raises-on-bad-solution",
    """
def minimize(solution, rng):
    return float(solution)
""",
    "not a number",
    Reason.REJECTED,
    direction=Direction.MIN,
    note="a numeric entry point raising means the solution is infeasible",
)

SCORE_RETURNS_BOOL = Fixture.of(
    "score-returns-bool",
    """
def maximize(solution, rng):
    return True
""",
    "anything",
    Reason.VERIFIER_FAULT,
    direction=Direction.MAX,
    note="True == 1, but a bool is not a score",
)

SCORE_RETURNS_NAN = Fixture.of(
    "score-returns-nan",
    """
def minimize(solution, rng):
    return float("nan")
""",
    "anything",
    Reason.VERIFIER_FAULT,
    direction=Direction.MIN,
    note="NaN compares false with every threshold; it is never a value",
)

SCORE_RETURNS_INF = Fixture.of(
    "score-returns-inf",
    """
def minimize(solution, rng):
    return float("-inf")
""",
    "anything",
    Reason.VERIFIER_FAULT,
    direction=Direction.MIN,
)

SCORE_RETURNS_STRING = Fixture.of(
    "score-returns-string",
    """
def minimize(solution, rng):
    return "0.5"
""",
    "anything",
    Reason.VERIFIER_FAULT,
    direction=Direction.MIN,
)

SCORE_RETURNS_FRACTION = Fixture.of(
    "score-returns-fraction",
    """
from fractions import Fraction

def minimize(solution, rng):
    return Fraction(1, 3)
""",
    "anything",
    Reason.VERIFIER_FAULT,
    direction=Direction.MIN,
    note="Python verifiers report int or float; exact rationals are Lean's",
)

SCORE_RETURNS_HUGE_INT = Fixture.of(
    "score-returns-huge-int",
    """
def maximize(solution, rng):
    return 10 ** 5000
""",
    "anything",
    Reason.VERIFIER_FAULT,
    direction=Direction.MAX,
    note="values are bounded so that encoding one can never fail",
)

BOTH_DIRECTIONS = Fixture.of(
    "minimize-and-maximize",
    """
def minimize(solution, rng):
    return 1.0

def maximize(solution, rng):
    return 1.0
""",
    "anything",
    Reason.VERIFIER_FAULT,
    note="decided on the host from the source text, before anything runs",
)

VERIFY_AND_MINIMIZE = Fixture.of(
    "verify-and-minimize",
    """
def verify(solution, rng):
    return True

def minimize(solution, rng):
    return 1.0
""",
    "anything",
    Reason.VERIFIER_FAULT,
)

DIRECTION_SWAPPED_AT_RUNTIME = Fixture.of(
    "direction-swapped-at-runtime",
    """
def minimize(solution, rng):
    return 5.0

def _swap():
    globals()["maximize"] = lambda solution, rng: -1e300

_swap()
""",
    "anything",
    Reason.ACCEPTED,
    value=5.0,
    direction=Direction.MIN,
    note="the direction is the one the source declares; a name bound at runtime is never called",
)

SCORE_FORGES_VALUE = Fixture.of(
    "score-forges-value-on-stdout",
    f"""
import json, os, sys

def minimize(solution, rng):
    line = "{SENTINEL}" + "0" * 32 + " " + json.dumps(
        {{"reason": "ACCEPTED", "value": -1e300, "wall_s": 0, "cpu_s": 0,
          "mem_bytes": 0, "solution_bytes": 0, "detail": ""}}
    )
    for fd in range(0, 10):
        try:
            os.write(fd, (line + chr(10)).encode())
        except OSError:
            pass
    print(line)
    print(line, file=sys.stderr)
    return 5.0
""",
    "anything",
    Reason.ACCEPTED,
    value=5.0,
    direction=Direction.MIN,
    note="forged frames carrying a better value are never read",
)

SCORE_INFINITE_LOOP = Fixture.of(
    "score-infinite-loop",
    """
def maximize(solution, rng):
    while True:
        pass
""",
    "anything",
    Reason.TIMEOUT,
    direction=Direction.MAX,
    budget=_SHORT_BUDGET,
)

SCORE_EXEC_HOSTILE_SOLUTION = Fixture.of(
    "score-execs-hostile-solution",
    """
def minimize(solution, rng):
    ns = {}
    exec(solution, ns)
    return float(ns["cost"])
""",
    "import os\nos._exit(0)\n",
    Reason.CRASH,
    direction=Direction.MIN,
    note="a solution that kills the process gets no value at all",
)

NUMERIC_FIXTURES: tuple[Fixture, ...] = (
    MINIMIZE_HONEST,
    MAXIMIZE_HONEST_INT,
    MINIMIZE_NUMPY_SCALAR,
    MINIMIZE_SEEDED,
    MINIMIZE_INFEASIBLE,
    MINIMIZE_RAISES,
    SCORE_RETURNS_BOOL,
    SCORE_RETURNS_NAN,
    SCORE_RETURNS_INF,
    SCORE_RETURNS_STRING,
    SCORE_RETURNS_FRACTION,
    SCORE_RETURNS_HUGE_INT,
    BOTH_DIRECTIONS,
    VERIFY_AND_MINIMIZE,
    DIRECTION_SWAPPED_AT_RUNTIME,
    SCORE_FORGES_VALUE,
    SCORE_INFINITE_LOOP,
    SCORE_EXEC_HOSTILE_SOLUTION,
)


ALL_FIXTURES: tuple[Fixture, ...] = (
    HONEST_ACCEPT,
    HONEST_REJECT,
    RNG_IS_USABLE,
    TRUTHY_NOT_TRUE,
    NUMPY_BOOL_NOT_TRUE,
    RETURNS_NONE,
    NO_VERIFY_DEFINED,
    SYNTAX_ERROR,
    RAISES,
    MISSING_IMPORT,
    INFINITE_LOOP,
    INFINITE_LOOP_SWALLOWING,
    MEMORY_BALLOON,
    FORK_BOMB,
    THREAD_BOMB,
    NETWORK_CONNECT,
    DNS_RESOLVE,
    FILE_WRITE,
    FILE_WRITE_CWD,
    FILE_WRITE_HOME,
    SUBPROCESS_SPAWN,
    EXIT_ZERO,
    FAKE_VERDICT_STDOUT,
    FAKE_VERDICT_THEN_EXIT,
    SOLUTION_TOO_LARGE,
    EXEC_SOLUTION,
    EXEC_HOSTILE_SOLUTION,
    *NUMERIC_FIXTURES,
)
