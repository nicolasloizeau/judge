# Python verifiers

A verifier is a Python module — handed to `judge` as a string — defining
`verify(solution, rng)` at the top level. An optional `DIRECTION` line says which
kind it is:

| Kind | The module has | Accepted when |
| --- | --- | --- |
| [Boolean](#boolean-verifiers-verify) | no `DIRECTION` | `verify` returns `True` |
| [Numeric](#numeric-verifiers-direction) | `DIRECTION = "min"` or `DIRECTION = "max"` | `verify` returns an `int` or a `float`, which becomes `verdict.value` |

`solution` is a `str` and `rng` a `numpy.random.Generator`. Anything else the
function does — a different return value, an exception, a hang, a crash — is a
non-acceptance. The rules that hold for every language, including what a numeric
verdict means, are on the [overview](index.md); this page is the Python specifics.

## Boolean verifiers: `verify`

```python
def verify(solution: str, rng: numpy.random.Generator) -> bool: ...
```

Return `True` to accept.

### Example: check an answer

```python
def verify(solution: str, rng) -> bool:
    return solution.strip() == "42"
```

### Example: run the submitted solution

The common case. The solution is code; the verifier executes it and spot-checks
the results against a reference.

```python
import types


def reference(n: int) -> int:
    return sum(range(n + 1))


def verify(solution: str, rng) -> bool:
    module = types.ModuleType("submission")
    exec(compile(solution, "<solution>", "exec"), module.__dict__)

    solve = module.__dict__.get("solve")
    if not callable(solve):
        return False

    for _ in range(50):
        n = int(rng.integers(1, 1000))
        if solve(n) != reference(n):
            return False
    return True
```

A solution defining `def solve(n): return n * (n + 1) // 2` is `ACCEPTED`; one
returning the wrong number is `REJECTED`.

!!! warning "The solution runs in your process"

    A solution that raises takes the verifier down with it, and the verdict reads
    `VERIFIER_FAULT` — attributed to *you*. Catch it if you want a crashing
    solution to count as a wrong answer:

    ```python
        try:
            got = solve(n)
        except Exception:
            return False     # REJECTED instead of VERIFIER_FAULT
    ```

    You cannot defend against the solution burning the clock or the memory; those
    are enforced from outside and come back as `TIMEOUT` or `OOM`. Leave it room.

### Example: probabilistic check

`rng` is a `numpy.random.Generator`, seeded per verification from the platform's
CSPRNG. The seed is recorded in the verdict, so the same inputs replay to the same
draws.

```python
def verify(solution: str, rng) -> bool:
    n = int(solution.strip())
    if n < 5:
        return False
    for _ in range(64):
        a = int(rng.integers(2, n - 1))
        if pow(a, n - 1, n) != 1:     # Fermat witness
            return False
    return True
```

Use `rng` and nothing else. `random.random()`, `numpy.random.rand()` and
`os.urandom()` draw entropy that is not recorded, so a verdict that depended on
them cannot be replayed.

### Return `True`, exactly

`judge` checks `result is True`, not `bool(result)`:

```python
return 1                     # REJECTED  (1 == True, but is not True)
return np.all(a == b)        # REJECTED  (np.True_ is truthy, not True)
return bool(np.all(a == b))  # correct
```

`bool(x)` on an untrusted object calls untrusted `__bool__`, and an array of the
wrong shape should not accept a submission by accident. Wrap computed results in
`bool(...)`.

## Numeric verifiers: `DIRECTION`

For an optimisation problem, `verify` scores the solution instead of accepting or
rejecting it. Declare which way is better, once, at the top level:

```python
DIRECTION = "min"   # smaller is better; "max": larger is better

def verify(solution: str, rng: numpy.random.Generator) -> int | float | None: ...
```

The number you return becomes `verdict.value`, and `DIRECTION` becomes
`verdict.direction`. `judge` never compares the value with a threshold — the
caller does. See [Boolean or numeric](index.md#boolean-or-numeric).

### Example: minimise a cost

```python
# Pack the given weights into two bins; minimise the heavier bin.
WEIGHTS = [8, 7, 6, 5, 4]

DIRECTION = "min"

def verify(solution: str, rng):
    picked = {int(i) for i in solution.split(",")}   # raises on junk: infeasible
    if not picked <= set(range(len(WEIGHTS))):
        return None                                  # infeasible
    left = sum(WEIGHTS[i] for i in picked)
    return max(left, sum(WEIGHTS) - left)
```

The solution `"0,1"` is `ACCEPTED` with `value = 15` and `direction = min`.

### What to return

| The function… | Verdict |
| --- | --- |
| returns an `int` or a finite `float` | `ACCEPTED`, `value` = that number |
| returns a numpy integer or floating scalar | `ACCEPTED`, converted to `int` / `float` |
| returns `None` or `False` | `REJECTED` — the solution is infeasible |
| raises | `REJECTED` — the solution is infeasible (unlike a boolean verifier, where raising is `VERIFIER_FAULT`) |
| returns `True`, a numpy bool, NaN, ±inf, a `str`, `Fraction`, `Decimal`, an array, an int over 8192 bits | `VERIFIER_FAULT` |

A float score is what your code computed in the pinned image. If the thresholds a
caller will use sit close to achievable values, round inside the verifier (or
leave a margin): a different CPU can change the last bits of a floating-point
computation.

`True == 1` in Python, so a score of 1 must be returned as `1`, never `True`.

### The direction, read from the source

The kind is decided by **parsing** the source, before anything runs. It must be a
single top-level `DIRECTION = "min"` or `DIRECTION = "max"` with a string literal.
Any other binding of the name — assigned twice, another value, a computed one, an
annotated one, an import, one inside an `if` or a function — is `VERIFIER_FAULT`
before any sandbox starts. The harness is told the direction by the host and never
reads `DIRECTION` itself.

Nothing the verifier or the solution does at runtime can therefore change the
direction, and you can ask for it without running anything:

```python
from judge.python import read_direction

read_direction(verifier_src)   # None (boolean), Direction.MIN or Direction.MAX
```

### Fixed seeds

A score that uses `rng` depends on the seed. By default every run draws a fresh
one, so a solver could resubmit the same solution until the draws favour it. Fix
the seed instead — typically one secret seed per problem, so every submission sees
the same draws:

```python
verdict = run(verifier_src, solution, budget, seed=problem_seed)
```

`seed` must be an int in `[0, 2**64)`. It is recorded in the verdict either way,
and `(verifier_src, solution, budget, image_digest, seed)` replays the score
exactly. The same parameter works for a `verify` verifier.

## What is available

Python 3.12.7, the standard library, and a pinned scientific stack:

| Package | Version |
| --- | --- |
| `numpy` | 2.1.3 |
| `scipy` | 1.14.1 |
| `sympy` | 1.13.3 |
| `mpmath` | 1.3.0 |

An import of anything else is a `VERIFIER_FAULT`. BLAS and OpenMP are pinned to one
thread, so parallel NumPy will not help you.

## What will not work

| Attempt | What happens |
| --- | --- |
| Sockets, DNS | Fail — the sandbox has no network |
| Writing any file | Fails — read-only filesystem, no `/tmp`, `RLIMIT_FSIZE=0` |
| `print()` | Succeeds, goes to `/dev/null`. The return value is the only channel out |
| Spawning processes | Starts, achieves nothing — same restrictions, capped at 64 pids |
| Caching between runs | Nothing persists. One fresh container per verification |

There is also no way to attach a message to a `REJECTED` verdict.
`Verdict.detail` carries a diagnostic, but it is derived from untrusted output —
log it, never branch on it.

## Iterate quickly

The local backend skips Docker, so a run takes ~0.2 s instead of ~1.4 s. It does
**not** sandbox anything, so only point it at code you wrote yourself:

```python
from judge.python import local_backend, run

verdict = run(verifier_src, solution, budget, backend=local_backend())
```

Then confirm against the real backend before publishing — the local one cannot
tell you whether your verifier accidentally relies on a writable `/tmp` or a
reachable network:

```bash
judge verify --verifier verifier.py --solution solution.txt
```

## Checklist

Every verifier:

- [ ] `verify` as a top-level `def`
- [ ] Randomness comes from `rng`
- [ ] Setup leaves the solution enough budget to run
- [ ] Passes against the gVisor backend, not just the local one

Boolean:

- [ ] Accepting path returns `True` exactly — `bool(...)`-wrapped if computed
- [ ] Solution exceptions caught, if they should read as `REJECTED`

Numeric:

- [ ] One top-level `DIRECTION`: `"max"` for a score, `"min"` for a cost
- [ ] Infeasible solutions return `None` (or `False`, or raise)
- [ ] A score is never returned as a `bool`
- [ ] Randomised scores: the caller passes a fixed `seed`
- [ ] Float scores: rounded, or thresholds with a margin
