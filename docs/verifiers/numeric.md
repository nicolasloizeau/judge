# Numeric verifiers

A boolean verifier answers *is this solution right?* A **numeric** verifier answers
*how good is this solution?* It reports a number `y` for every feasible solution,
together with a **direction**: smaller is better (`min`) or larger is better (`max`).

```python
verdict.accepted     # True: the solution is feasible and was scored
verdict.value        # y: int or float (Python), int or Fraction (Lean)
verdict.direction    # Direction.MIN or Direction.MAX
```

`judge` does not compare `y` with anything. Whoever consumes the verdict holds the
thresholds, e.g. a bid that pays for a solution with `y ≤ τ` on a minimisation
problem. One verifier then serves every threshold, and the comparison stays out of
code that runs inside the sandbox.

Both languages support it; the rules that hold for every language are on the
[overview](index.md).

## What is common

**The direction is declared by the verifier, never chosen at runtime.** Python reads
it from the source text before anything runs; Lean reads it from which lemma the
verifier proves. A platform can learn it when a problem is posted.

**`ACCEPTED` means feasible and scored.** `verdict.value` is set on an `ACCEPTED`
verdict only. Every non-accepting verdict — infeasible, crashed, timed out — has
`value = None`, and keeps its `direction` so you can tell what kind of problem it was.

**Values are plain and exact.** Never `bool`, never NaN or an infinity, never a
subclass. Integers (and a fraction's numerator and denominator) are bounded at
8192 bits, about 2,500 digits. In JSON an `int` or `float` is a number and a
`Fraction` is the string `"num/den"`.

**Boolean verifiers are unchanged.** `value` and `direction` are `None` for them.

## Python: `minimize` / `maximize`

Instead of `verify`, define exactly one of:

```python
def minimize(solution: str, rng: numpy.random.Generator) -> int | float: ...
def maximize(solution: str, rng: numpy.random.Generator) -> int | float: ...
```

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

The solution `"0,1"` is `ACCEPTED` with `value = 15`.

| The entry point… | Verdict |
| --- | --- |
| returns an `int` or a finite `float` | `ACCEPTED`, `value` = that number |
| returns a numpy integer or floating scalar | `ACCEPTED`, converted to `int` / `float` |
| returns `None` | `REJECTED` — the solution is infeasible |
| raises | `REJECTED` — the solution is infeasible (`verify` raising is `VERIFIER_FAULT`) |
| returns `bool`, NaN, ±inf, a `str`, `Fraction`, `Decimal`, an array, an int over 8192 bits | `VERIFIER_FAULT` |

Which entry point a module has is decided by **parsing** it, before anything runs:
only a top-level `def minimize` / `def maximize` makes a verifier numeric. One bound
any other way — `minimize = ...`, an import, a `def` inside an `if` — is not seen, and
the verifier is treated as a `verify` verifier. Defining more than one of `verify`,
`minimize`, `maximize` is `VERIFIER_FAULT` before any sandbox starts. Ask the same
question yourself with:

```python
from judge.python import read_direction

read_direction(verifier_src)   # None (verify), Direction.MIN or Direction.MAX
```

Python reports `int` and `float` only. A float score is what your code computed in
the pinned image; if your thresholds sit close to achievable values, round inside the
verifier (or leave a margin), because a different CPU can change the last bits of a
floating-point computation.

### Seeds

A score that uses `rng` depends on the seed. By default every run draws a fresh one,
so a solver could resubmit the same solution until the draws favour it. Fix the seed
instead — typically one secret seed per problem, so every submission sees the same
draws:

```python
verdict = run(verifier_src, solution, budget, seed=problem_seed)
```

`seed` must be an int in `[0, 2**64)`. It is recorded in the verdict either way, and
`(verifier_src, solution, budget, image_digest, seed)` replays the score exactly.

## Lean: `Spec : T → Prop`

In Lean nothing is *computed* and reported: the kernel only checks proofs. So the
number becomes part of the statement. The verifier defines `Spec` as a predicate on a
number, and the solution supplies a number together with a proof about it:

```lean
-- Verifier.lean   (minimise: the smallest n with n * n ≥ 50)
def Spec (y : Nat) : Prop := ∃ n : Nat, 50 ≤ n * n ∧ n ≤ y

theorem Spec.mono : ∀ a b : Nat, a ≤ b → Spec a → Spec b :=
  fun _ _ hab ⟨n, h1, h2⟩ => ⟨n, h1, Nat.le_trans h2 hab⟩
```

```lean
-- Solution.lean
import Verifier
def value : Nat := 8
theorem answer : Spec value := ⟨8, by decide, by decide⟩
```

`ACCEPTED`, `value = 8`, `direction = min`.

`T` is `Nat`, `Int` or `Rat` (Mathlib's `ℕ`, `ℤ`, `ℚ` are the same types). The
verdict's value is an `int` for `Nat` / `Int` and a `Fraction` for `Rat`, even when
its denominator is 1. `ℝ` may appear *inside* `Spec` — `Spec (y : ℚ) := ∃ x, energy x ≤ y`
— but the reported number itself must be rational. `Float` is refused: the kernel can
prove nothing about it.

### The direction lemma

The verifier must prove exactly one of:

```lean
theorem Spec.mono : ∀ a b : T, a ≤ b → Spec a → Spec b   -- minimise
theorem Spec.anti : ∀ a b : T, a ≤ b → Spec b → Spec a   -- maximise
```

It does two jobs:

- **It declares the direction.** Which lemma exists is the direction.
- **It makes threshold comparisons sound.** The solver proved `Spec y`. A bid at
  `τ ≥ y` on a minimisation problem wants `Spec τ`, which nobody checked; `Spec.mono`
  is exactly what turns one into the other. It also catches the most dangerous
  verifier bug: an inequality written the wrong way round
  (`∃ n, 50 ≤ n * n ∧ y ≤ n`) makes `Spec 0` provable by any junk solution — and
  makes `Spec.mono` false, so the verifier is `BUILD_FAILED` before any solution
  exists.

The checker builds the lemma's statement itself and asks the kernel to accept the
verifier's lemma at it; a lemma that proves something else, uses `sorry`, or is
missing is `BUILD_FAILED`, and so is declaring both. A lemma stated with Mathlib's
`≤` on `ℚ` is fine: it is definitionally the core one. Only the verifier's lemma
counts — a solution declaring its own `Spec.anti` changes nothing.

### `value`

The solution declares a root-level `value : T` of its own, and the checker:

1. reduces `value` **in the kernel** to a literal of `T` — that literal is the
   verdict's value;
2. asks the kernel to accept `answer : Spec value`, with the usual axiom allowlist
   (which also fails if `value` is not a `T`).

So the reported number is exactly the one the proof is about. A solver gains nothing
by reporting a looser bound than they can prove.

| Solution | Verdict |
| --- | --- |
| `value` reduces to a literal and the kernel accepts `answer : Spec value` | `ACCEPTED` |
| `answer` proves `Spec 8` but `value` is `7` | `REJECTED` |
| no `value`, or `value` taken from the verifier | `REJECTED` |
| `value` of the wrong type (`Int` for a `Nat` spec) | `REJECTED` |
| `value` that does not reduce (`opaque`, `sorry`, `Classical.choose`) | `REJECTED` |
| `value` beyond 8192 bits | `REJECTED` |

Write `value` as something the kernel can evaluate: a literal, or arithmetic on
literals (`3 / 2`, `1.42`, `2 ^ 64`). Kernel reduction is fast for `Nat` and fine for
`Int` and `Rat`.

### What fits

Discrete and exact objectives fit naturally: gate counts, numbers of satellites, code
distances, CRC weights, rational bounds. Continuous objectives over `ℝ` work in
principle, but the solver must *prove* a real-number inequality about their design in
Mathlib — feasible for polynomial bounds with `norm_num` and `nlinarith`, hard for
anything with `sqrt` or transcendental functions. For those, a Python `minimize`
verifier is usually the practical choice.

## Checklist

- [ ] Exactly one entry point: a top-level `def minimize` or `def maximize` (Python); `Spec.mono` or `Spec.anti` (Lean)
- [ ] The direction is the one your problem means — maximising a score needs `maximize` / `Spec.anti`, or `minimize` of its negation
- [ ] Infeasible solutions return `None` (Python) or cannot prove `Spec value` (Lean)
- [ ] Randomised scores: the platform passes a fixed `seed`
- [ ] Float scores: rounded, or thresholds with a margin
- [ ] Tried an honest solution *and* a junk one, against the gVisor backend
