# Python verifiers

A verifier is a Python module — handed to `judge` as a string — defining **exactly
one** of these functions at the top level:

| Kind | The module defines | Accepted when |
| --- | --- | --- |
| [Boolean](#boolean-verifiers-verify) | `verify(solution, rng) -> bool` | it returns `True` |
| [Numeric](#numeric-verifiers-minimize-maximize) | `minimize(solution, rng)` or `maximize(solution, rng)`, returning an `int` or a `float` | it returns a number, which becomes `verdict.value` |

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

## Numeric verifiers: `minimize` / `maximize`

For an optimisation problem, score the solution instead of accepting or rejecting
it. Define one of:

```python
def minimize(solution: str, rng: numpy.random.Generator) -> int | float: ...   # smaller is better
def maximize(solution: str, rng: numpy.random.Generator) -> int | float: ...   # larger is better
```

The number you return becomes `verdict.value`, and the function you chose becomes
`verdict.direction`. `judge` never compares the value with a threshold — the
caller does. See [Boolean or numeric](index.md#boolean-or-numeric).

### Example: minimise a cost

```python
# Pack the given weights into two bins; minimise the heavier bin.
WEIGHTS = [8, 7, 6, 5, 4]

def minimize(solution: str, rng):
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
| returns `None` | `REJECTED` — the solution is infeasible |
| raises | `REJECTED` — the solution is infeasible (unlike `verify`, where raising is `VERIFIER_FAULT`) |
| returns `bool`, NaN, ±inf, a `str`, `Fraction`, `Decimal`, an array, an int over 8192 bits | `VERIFIER_FAULT` |

A float score is what your code computed in the pinned image. If the thresholds a
caller will use sit close to achievable values, round inside the verifier (or
leave a margin): a different CPU can change the last bits of a floating-point
computation.

### One entry point, read from the source

Which function a module has is decided by **parsing** its source, before anything
runs: only a top-level `def minimize` / `def maximize` makes a verifier numeric. One
bound any other way — `minimize = ...`, an import, a `def` inside an `if` — is not
seen, and the verifier is treated as a `verify` verifier. Defining more than one of
`verify`, `minimize`, `maximize` is `VERIFIER_FAULT` before any sandbox starts.

Nothing the verifier or the solution does at runtime can therefore change the
direction, and you can ask for it without running anything:

```python
from judge.python import read_direction

read_direction(verifier_src)   # None (verify), Direction.MIN or Direction.MAX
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

- [ ] Exactly one of `verify`, `minimize`, `maximize`, as a top-level `def`
- [ ] Randomness comes from `rng`
- [ ] Setup leaves the solution enough budget to run
- [ ] Passes against the gVisor backend, not just the local one

Boolean:

- [ ] Accepting path returns `True` exactly — `bool(...)`-wrapped if computed
- [ ] Solution exceptions caught, if they should read as `REJECTED`

Numeric:

- [ ] The direction is the one your problem means: `maximize` for a score, `minimize` for a cost
- [ ] Infeasible solutions return `None` (or raise)
- [ ] Randomised scores: the caller passes a fixed `seed`
- [ ] Float scores: rounded, or thresholds with a margin
