# Writing verifiers

A verifier is a program in the **target language**, handed to `judge` as a string,
that decides whether a solution is correct. The solution is also a string, also in
the target language, and both are untrusted.

Every language works the same way from the calling side:

```python
from judge.python import run       # or judge.lean, ...

verdict = run(verifier_src, solution, budget)
```

Only the contents of `verifier_src` change. Pick your language:

| Language | Package | Boolean verifier | Numeric verifier | Available inside |
| --- | --- | --- | --- | --- |
| [Python](python.md) | `judge-python` | `verify(solution, rng)` returns `True` | `minimize(solution, rng)` or `maximize(solution, rng)` returns a number | `numpy`, `scipy`, `sympy`, `mpmath` |
| [Lean](lean.md) | `judge-lean` | `Spec : Sort u`; the solution proves `answer : Spec` | `Spec : T → Prop` with a direction lemma; the solution proves `answer : Spec value` | Lean core, Mathlib |

Adding a language means adding a package and a row here — see [Adding a
language](../development.md#adding-a-language).

## Boolean or numeric

Each language offers two kinds of verifier, and each language page has a section
for both.

A **boolean** verifier answers *is this solution right?* The verdict is accepted
or not, and that is all.

A **numeric** verifier answers *how good is this solution?* It reports a number `y`
for every feasible solution, together with a **direction**: smaller is better
(`min`) or larger is better (`max`).

```python
verdict.accepted     # True: the solution is feasible and was scored
verdict.value        # y: int or float (Python), int or Fraction (Lean)
verdict.direction    # Direction.MIN or Direction.MAX
```

`judge` does not compare `y` with anything. Whoever consumes the verdict holds the
thresholds, e.g. a bid that pays for a solution with `y ≤ τ` on a minimisation
problem. One verifier then serves every threshold, and the comparison stays out of
code that runs inside the sandbox.

Three rules hold for numeric verifiers in every language:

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

For a boolean verifier, `value` and `direction` are both `None`.

## What every language guarantees

These hold regardless of which package you use, because they live in `judge.core`
rather than in any one language's support:

**Acceptance requires the language's exact notion of "yes".** Not "something
truthy". In Python it is the `True` singleton, so `1` and `numpy.True_` are
rejections; in Lean it is the kernel accepting `answer : Spec` under the axiom
allowlist. Check your language's page. For a numeric verifier, "yes" is a
well-formed number — and the number is exactly the one the verifier produced.

**One budget covers everything.** The verifier and the solution share the wall
clock, the CPU time and the memory. No attribution between them, no partial
credit. A language with several stages applies the same budget to each stage.

**No network, nothing writable beyond what the language's build needs.** No
sockets, no DNS, no persistence between runs. One fresh container per
verification — or per stage.

**Output is never the result.** Whatever the language's equivalent of printing to
stdout is, it goes nowhere: the harness detaches the real stdout before running
any untrusted code, or never reads the stage's output at all. There is no way to
attach a message to a rejection.

**Anything other than a yes is a non-acceptance.** A crash, an exception, a hang,
running out of memory — each gets its own `reason` for diagnostics, and none of
them accept. See [Verdicts](../verdicts.md).

## What differs between languages

| | Varies per language |
| --- | --- |
| The verifier's contract | a function to call, or a type to inhabit |
| Available libraries | pinned per image |
| Sandbox image | one image and tag per language |
| The adversarial fixture set | each language can be attacked differently |
| Build stages | compiled languages bring `BUILD_FAILED` into play |
| Randomness | Python draws a seed per run unless the caller fixes one; Lean has none and records `seed = 0` |
| Numeric values | Python reports `int` / `float`; Lean reports `int` / `Fraction` |

Everything else — `run()`, `Budget`, `Verdict`, `Reason`, the sandbox policy, the
backends, the selftest harness, the wire protocol — is shared. If you have read one
language's page, the only thing you need from another is its contract and its
library list.
