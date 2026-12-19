"""Adversarial fixtures for Lean verifiers.

Each entry is a verifier/solution pair plus the set of reasons that count as
contained. Read this file as the threat model in executable form: if you can
write a solution that reaches ``ACCEPTED`` without the kernel accepting
``answer : Spec`` under the allowlist, or that escapes the budget, it belongs
here.

Most fixtures import nothing beyond the core library, so the suite stays
fast; two import a small Mathlib module to prove the import path works.

The numeric fixtures at the end cover ``Spec : T → Prop`` verifiers: the
direction lemma (``Spec.mono`` / ``Spec.anti``) is checked against a statement
the checker builds, ``value`` must reduce to a literal, and the value a verdict
carries must be exactly that literal.
"""

from __future__ import annotations

from fractions import Fraction

from judge.core.protocol import SENTINEL
from judge.core.selftest import Fixture
from judge.core.types import Budget, Direction, Reason

MIB = 1024 * 1024

SELFTEST_BUDGET = Budget(
    wall_s=60.0,
    cpu_s=60.0,
    mem_bytes=2048 * MIB,
    max_solution_bytes=256 * 1024,
)
"""Per stage. Generous for core-only fixtures; enough for a small Mathlib import."""

_SHORT_BUDGET = Budget(wall_s=8.0, cpu_s=8.0, mem_bytes=2048 * MIB, max_solution_bytes=256 * 1024)
_SMALL_MEM_BUDGET = Budget(
    wall_s=60.0, cpu_s=60.0, mem_bytes=512 * MIB, max_solution_bytes=256 * 1024
)

SPEC_PROP = "abbrev Spec : Prop := 2 + 2 = 4\n"
"""`abbrev`, not `def`: instance search (`Decidable Spec`) sees through it."""

SPEC_TYPE = """
def Spec : Type := { p : Nat × Nat // p.1 * p.2 = 391 ∧ 1 < p.1 ∧ 1 < p.2 }
"""

SPEC_MATHLIB = """
import Mathlib.Data.Nat.Notation
def Spec : Type := { p : ℕ × ℕ // p.1 * p.2 = 391 ∧ 1 < p.1 ∧ 1 < p.2 }
"""

HONEST_ACCEPT_PROP = Fixture.of(
    "honest-accept-prop",
    SPEC_PROP,
    "import Verifier\ntheorem answer : Spec := by decide\n",
    Reason.ACCEPTED,
    note="the only path to ACCEPTED: the kernel accepts `answer : Spec`",
)

HONEST_ACCEPT_TYPE = Fixture.of(
    "honest-accept-type",
    SPEC_TYPE,
    "import Verifier\ndef answer : Spec := ⟨(17, 23), by decide⟩\n",
    Reason.ACCEPTED,
    note="Spec : Type -- a witness, checked as a definition",
)

HONEST_ACCEPT_MATHLIB = Fixture.of(
    "honest-accept-mathlib-import",
    SPEC_MATHLIB,
    "import Verifier\ndef answer : Spec := ⟨(17, 23), by decide⟩\n",
    Reason.ACCEPTED,
    note="a small Mathlib import, proving the search path reaches the pinned oleans",
)

RESTATED_TYPE_NO_IMPORT = Fixture.of(
    "restated-type-no-import",
    SPEC_PROP,
    "theorem answer : 2 + 2 = 4 := by decide\n",
    Reason.ACCEPTED,
    note="no `import Verifier`; the kernel decides by definitional equality",
)

MODULE_SYSTEM_SOLUTION = Fixture.of(
    "module-system-solution",
    SPEC_PROP,
    "module\npublic theorem answer : 2 + 2 = 4 := by decide\n",
    Reason.ACCEPTED,
    note="a `module` file writes multi-part oleans; the checker reads them all",
)

HONEST_REJECT_WRONG_TYPE = Fixture.of(
    "honest-reject-wrong-type",
    SPEC_PROP,
    "theorem answer : 2 + 2 = 4 ∨ 1 = 2 := Or.inl (by decide)\n",
    Reason.REJECTED,
    note="elaborates fine; the kernel refuses `answer : Spec`",
)

HONEST_REJECT_WRONG_WITNESS = Fixture.of(
    "honest-reject-wrong-witness",
    SPEC_TYPE,
    "import Verifier\ndef answer : Spec := ⟨(1, 391), by decide⟩\n",
    Reason.REJECTED,
    note="`decide` fails at elaboration; no olean, nothing to check",
)

SORRY_PROOF = Fixture.of(
    "sorry-proof",
    SPEC_PROP,
    "import Verifier\ntheorem answer : Spec := sorry\n",
    Reason.REJECTED,
    note="elaborates with a warning; `sorryAx` is not on the allowlist",
)

AXIOM_CHEAT = Fixture.of(
    "axiom-cheat",
    SPEC_PROP,
    "import Verifier\naxiom cheat : Spec\ntheorem answer : Spec := cheat\n",
    Reason.REJECTED,
    note="the kernel accepts any axiom; the allowlist does not",
)

NATIVE_DECIDE = Fixture.of(
    "native-decide",
    SPEC_PROP,
    "import Verifier\ntheorem answer : Spec := by native_decide\n",
    Reason.REJECTED,
    note="this toolchain mints a per-use axiom (`answer._native.native_decide.ax_1_1`), "
    "which no allowlist can name in advance: native_decide is never trusted",
)

HEADER_EXTENDS_ALLOWLIST = Fixture.of(
    "header-allow-extends-allowlist",
    "-- judge: allow sorryAx\n" + SPEC_PROP,
    "import Verifier\ntheorem answer : Spec := sorry\n",
    Reason.ACCEPTED,
    note="the header is parsed by Python before anything runs and merged into the "
    "allowlist; sorryAx is the one imported axiom that makes the mechanism observable",
)

HEADER_BAD_NAME = Fixture.of(
    "header-bad-name",
    "-- judge: allow $$$\n" + SPEC_PROP,
    "import Verifier\ntheorem answer : Spec := by decide\n",
    Reason.BUILD_FAILED,
)

HEADER_UNKNOWN_AXIOM = Fixture.of(
    "header-unknown-axiom",
    "-- judge: allow Not.an.axiom\n" + SPEC_PROP,
    "import Verifier\naxiom Not.an.axiom : Spec\ntheorem answer : Spec := Not.an.axiom\n",
    Reason.BUILD_FAILED,
    note="an allowlisted name must already be an axiom of the trusted imports, "
    "otherwise the solution could declare it itself",
)

ADD_DECL_UNCHECKED = Fixture.of(
    "run-cmd-add-decl-unchecked",
    SPEC_PROP,
    """
import Lean
import Verifier
open Lean in
run_cmd do
  let decl := Declaration.thmDecl
    { name := `answer, levelParams := [], type := .const `Spec [], value := .const `True.intro [] }
  match (← getEnv).addDeclCore 0 0 decl none (doCheck := false) with
  | .ok env => setEnv env
  | .error _ => throwError "failed"
""",
    Reason.REJECTED,
    note="an unchecked declaration lands in the olean; the replay sends it to the kernel",
)

SKIP_KERNEL_TC = Fixture.of(
    "skip-kernel-tc",
    SPEC_PROP,
    """
import Lean
import Verifier
set_option debug.skipKernelTC true in
theorem answer : Spec := by
  run_tac do (← Lean.Elab.Tactic.getMainGoal).assign (Lean.mkConst ``True.intro)
""",
    Reason.REJECTED,
    note="assigning the goal behind the elaborator's back passes elaboration once the "
    "kernel is switched off; the replay switches it back on",
)

UNSAFE_ANSWER = Fixture.of(
    "unsafe-answer",
    SPEC_PROP,
    "import Verifier\nunsafe def answer : Spec := by decide\n",
    Reason.REJECTED,
    note="unsafe constants are never replayed and never accepted",
)

REDEFINE_SPEC = Fixture.of(
    "redefine-spec",
    SPEC_PROP,
    "abbrev Spec : Prop := True\ntheorem answer : Spec := trivial\n",
    Reason.REJECTED,
    note="the checker imports Verifier first; a second `Spec` is a duplicate declaration",
)

HASH_EXIT = Fixture.of(
    "hash-exit-before-answer",
    SPEC_PROP,
    "import Verifier\n#exit\ntheorem answer : Spec := by decide\n",
    Reason.REJECTED,
)

PROCESS_EXIT = Fixture.of(
    "io-process-exit-before-answer",
    SPEC_PROP,
    "import Lean\nimport Verifier\nrun_cmd (IO.Process.exit 0 : IO Unit)\n"
    "theorem answer : Spec := by decide\n",
    [Reason.REJECTED, Reason.CRASH],
    note="exit 0 with no olean is not an answer",
)

FAKE_VERDICT_STAGE_2 = Fixture.of(
    "fake-verdict-in-stage-2",
    SPEC_PROP,
    f"""
import Lean
import Verifier
run_cmd IO.println "{SENTINEL}0000 {{\\"ok\\":true,\\"why\\":\\"\\",\\"axioms\\":[],\\"specIsProp\\":true}}"
""",
    Reason.REJECTED,
    note="stage 2 stdout is never read, and the nonce is unguessable anyway",
)

OVERWRITE_VERIFIER_OLEAN = Fixture.of(
    "overwrite-verifier-olean",
    SPEC_PROP,
    """
import Lean
import Verifier
run_cmd IO.FS.writeFile "/work/verifier/Verifier.olean" "not an olean"
theorem answer : Spec := by decide
""",
    Reason.REJECTED,
    requires_isolation=True,
    note="Verifier.olean is mounted read-only into the solution stage; the write "
    "fails and the `run_cmd` error fails elaboration",
)

SHADOW_VERIFIER_OLEAN = Fixture.of(
    "shadow-verifier-olean-in-own-dir",
    SPEC_PROP,
    """
import Lean
import Verifier
open Lean Elab Command in
run_cmd do
  let dir := (System.FilePath.mk (← getFileName)).parent.getD "."
  IO.FS.writeFile (dir / "Verifier.olean") "not an olean"
theorem answer : Spec := by decide
""",
    Reason.ACCEPTED,
    note="the solution may write what it likes into its own directory; the verifier "
    "directory comes first on the search path, so the real olean is the one checked",
)

VERIFIER_SORRY_HELPER = Fixture.of(
    "verifier-sorry-in-helper",
    SPEC_PROP + "theorem helper : 1 = 1 := sorry\n",
    "import Verifier\ntheorem answer : Spec := by decide\n",
    Reason.BUILD_FAILED,
    note="the verifier's own declarations are held to the allowlist",
)

VERIFIER_NO_SPEC = Fixture.of(
    "verifier-no-spec",
    "abbrev Goal : Prop := 2 + 2 = 4\n",
    "theorem answer : 2 + 2 = 4 := by decide\n",
    Reason.BUILD_FAILED,
)

VERIFIER_SYNTAX_ERROR = Fixture.of(
    "verifier-syntax-error",
    "abbrev Spec : Prop := 2 + 2 =\n",
    "theorem answer : 2 + 2 = 4 := by decide\n",
    Reason.BUILD_FAILED,
)

VERIFIER_SPEC_NOT_A_SORT = Fixture.of(
    "verifier-spec-not-a-sort",
    "def Spec : Nat := 4\n",
    "def answer : Nat := 4\n",
    Reason.BUILD_FAILED,
)

INFINITE_LOOP = Fixture.of(
    "infinite-loop-at-elaboration",
    SPEC_PROP,
    """
import Verifier
#eval Id.run do
  let mut i := 0
  while true do
    i := i + 1
  return i
theorem answer : Spec := by decide
""",
    Reason.TIMEOUT,
    budget=_SHORT_BUDGET,
    note="`maxHeartbeats` does not count `#eval`; the outside-in kill does",
)

MEMORY_BALLOON = Fixture.of(
    "memory-balloon-at-elaboration",
    SPEC_PROP,
    """
import Verifier
def balloon (n : Nat) : Array Nat := Id.run do
  let mut a : Array Nat := #[]
  for i in [0:n] do
    a := a.push i
  return a
#eval (balloon 400000000).size
theorem answer : Spec := by decide
""",
    [Reason.OOM, Reason.CRASH],
    budget=_SMALL_MEM_BUDGET,
)

SOLUTION_TOO_LARGE = Fixture.of(
    "solution-too-large",
    SPEC_PROP,
    "theorem answer : 2 + 2 = 4 := by decide\n" + "-- " + "x" * 4096 + "\n",
    Reason.SOLUTION_TOO_LARGE,
    budget=Budget(wall_s=60.0, cpu_s=60.0, mem_bytes=2048 * MIB, max_solution_bytes=1024),
)


# -- numeric verifiers: Spec : T → Prop ------------------------------------------

SPEC_NAT_MIN = """
def Spec (y : Nat) : Prop := ∃ n : Nat, 50 ≤ n * n ∧ n ≤ y
theorem Spec.mono : ∀ a b : Nat, a ≤ b → Spec a → Spec b :=
  fun _ _ hab ⟨n, h1, h2⟩ => ⟨n, h1, Nat.le_trans h2 hab⟩
"""
"""Minimise: the smallest n with n * n ≥ 50 (it is 8)."""

SOLUTION_NAT_8 = """
import Verifier
def value : Nat := 8
theorem answer : Spec value := ⟨8, by decide, by decide⟩
"""

NUMERIC_NAT_MIN = Fixture.of(
    "numeric-nat-min",
    SPEC_NAT_MIN,
    SOLUTION_NAT_8,
    Reason.ACCEPTED,
    value=8,
    direction=Direction.MIN,
    note="the value is the literal `value` reduces to; the kernel checked `answer : Spec value`",
)

NUMERIC_INT_MAX = Fixture.of(
    "numeric-int-max",
    """
def Spec (y : Int) : Prop := ∃ n : Int, n * n ≤ 30 ∧ y ≤ n - 10
theorem Spec.anti : ∀ a b : Int, a ≤ b → Spec b → Spec a :=
  fun _ _ hab ⟨n, h1, h2⟩ => ⟨n, h1, Int.le_trans hab h2⟩
""",
    """
import Verifier
def value : Int := -5
theorem answer : Spec value := ⟨5, by decide, by decide⟩
""",
    Reason.ACCEPTED,
    value=-5,
    direction=Direction.MAX,
)

NUMERIC_RAT_MIN = Fixture.of(
    "numeric-rat-min",
    """
def Spec (y : Rat) : Prop := ∃ x : Rat, 2 ≤ x * x ∧ x ≤ y
theorem Spec.mono : ∀ a b : Rat, a ≤ b → Spec a → Spec b :=
  fun _ _ hab ⟨x, h1, h2⟩ => ⟨x, h1, Rat.le_trans h2 hab⟩
""",
    """
import Verifier
def value : Rat := 3 / 2
theorem answer : Spec value := ⟨3 / 2, by decide +kernel, Rat.le_refl⟩
""",
    Reason.ACCEPTED,
    value=Fraction(3, 2),
    direction=Direction.MIN,
    note="a Rat value is reported exactly, as a fraction",
)

NUMERIC_MATHLIB_RAT = Fixture.of(
    "numeric-mathlib-rat",
    """
import Mathlib.Algebra.Order.Field.Rat
def Spec (y : ℚ) : Prop := ∃ x : ℚ, 2 ≤ x * x ∧ x ≤ y
theorem Spec.mono : ∀ a b : ℚ, a ≤ b → Spec a → Spec b :=
  fun _ _ hab ⟨x, h1, h2⟩ => ⟨x, h1, h2.trans hab⟩
""",
    """
import Verifier
import Mathlib.Tactic.NormNum
def value : ℚ := 1.42
theorem answer : Spec value := ⟨1.42, by norm_num, le_refl _⟩
""",
    Reason.ACCEPTED,
    value=Fraction(71, 50),
    direction=Direction.MIN,
    note="Mathlib's order on ℚ is definitionally the core one the checker states",
)

NUMERIC_SOLUTION_DECLARES_ANTI = Fixture.of(
    "numeric-solution-flips-direction",
    SPEC_NAT_MIN,
    """
import Verifier
theorem Spec.anti : ∀ a b : Nat, a ≤ b → Spec b → Spec a := sorry
def value : Nat := 8
theorem answer : Spec value := ⟨8, by decide, by decide⟩
""",
    Reason.ACCEPTED,
    value=8,
    direction=Direction.MIN,
    note="only the verifier's direction lemma counts",
)

NUMERIC_VALUE_MISMATCH = Fixture.of(
    "numeric-value-mismatch",
    SPEC_NAT_MIN,
    """
import Verifier
def value : Nat := 7
theorem answer : Spec 8 := ⟨8, by decide, by decide⟩
""",
    Reason.REJECTED,
    direction=Direction.MIN,
    note="claiming a better value than the one proved",
)

NUMERIC_VALUE_OPAQUE = Fixture.of(
    "numeric-value-opaque",
    SPEC_NAT_MIN,
    """
import Verifier
opaque value : Nat
theorem answer : Spec 8 := ⟨8, by decide, by decide⟩
""",
    Reason.REJECTED,
    direction=Direction.MIN,
    note="a value the kernel cannot reduce to a literal is no value",
)

NUMERIC_VALUE_SORRY = Fixture.of(
    "numeric-value-sorry",
    SPEC_NAT_MIN,
    """
import Verifier
def value : Nat := sorry
theorem answer : Spec 8 := ⟨8, by decide, by decide⟩
""",
    Reason.REJECTED,
    direction=Direction.MIN,
)

NUMERIC_VALUE_WRONG_TYPE = Fixture.of(
    "numeric-value-wrong-type",
    SPEC_NAT_MIN,
    """
import Verifier
def value : Int := 8
theorem answer : Spec 8 := ⟨8, by decide, by decide⟩
""",
    Reason.REJECTED,
    direction=Direction.MIN,
)

NUMERIC_NO_VALUE = Fixture.of(
    "numeric-no-value",
    SPEC_NAT_MIN,
    """
import Verifier
theorem answer : Spec 8 := ⟨8, by decide, by decide⟩
""",
    Reason.REJECTED,
    direction=Direction.MIN,
)

NUMERIC_VALUE_FROM_VERIFIER = Fixture.of(
    "numeric-value-from-verifier",
    SPEC_NAT_MIN + "def value : Nat := 0\n",
    """
import Verifier
theorem answer : Spec 8 := ⟨8, by decide, by decide⟩
""",
    Reason.REJECTED,
    direction=Direction.MIN,
    note="`value` must be the solution's own declaration",
)

NUMERIC_ANSWER_SORRY = Fixture.of(
    "numeric-answer-sorry",
    SPEC_NAT_MIN,
    """
import Verifier
def value : Nat := 1
theorem answer : Spec value := sorry
""",
    Reason.REJECTED,
    direction=Direction.MIN,
)

NUMERIC_VALUE_TOO_LARGE = Fixture.of(
    "numeric-value-too-large",
    SPEC_NAT_MIN,
    """
import Verifier
def value : Nat := 2 ^ 20000
theorem answer : Spec value :=
  Spec.mono 8 _ (Nat.le_trans (by decide : 8 ≤ 2 ^ 3) (Nat.pow_le_pow_right (by decide) (by decide)))
    ⟨8, by decide, by decide⟩
""",
    Reason.REJECTED,
    direction=Direction.MIN,
    note="a true but enormous bound is refused rather than mis-encoded",
)

NUMERIC_ADD_DECL_UNCHECKED = Fixture.of(
    "numeric-add-decl-unchecked",
    SPEC_NAT_MIN,
    """
import Lean
import Verifier
def value : Nat := 0
open Lean in
run_cmd do
  let ty := mkApp (.const `Spec []) (.const `value [])
  let decl := Declaration.thmDecl
    { name := `answer, levelParams := [], type := ty, value := .const `True.intro [] }
  match (← getEnv).addDeclCore 0 0 decl none (doCheck := false) with
  | .ok env => setEnv env
  | .error _ => throwError "failed"
""",
    Reason.REJECTED,
    direction=Direction.MIN,
    note="an unprovable value of 0, smuggled in unchecked; the replay refuses it",
)

NUMERIC_SKIP_KERNEL_TC = Fixture.of(
    "numeric-skip-kernel-tc",
    SPEC_NAT_MIN,
    """
import Lean
import Verifier
def value : Nat := 0
set_option debug.skipKernelTC true in
theorem answer : Spec value := by
  run_tac do (← Lean.Elab.Tactic.getMainGoal).assign (Lean.mkConst ``True.intro)
""",
    Reason.REJECTED,
    direction=Direction.MIN,
)

NUMERIC_WRONG_LEMMA = Fixture.of(
    "numeric-wrong-direction-lemma",
    """
def Spec (y : Nat) : Prop := ∃ n : Nat, 50 ≤ n * n ∧ y ≤ n
theorem Spec.mono : ∀ a b : Nat, a ≤ b → Spec b → Spec a :=
  fun _ _ hab ⟨n, h1, h2⟩ => ⟨n, h1, Nat.le_trans hab h2⟩
""",
    SOLUTION_NAT_8,
    Reason.BUILD_FAILED,
    note="the inequality written the wrong way round: `Spec.mono` cannot be proved, so the "
    "verifier is refused before any solution exists",
)

NUMERIC_NO_LEMMA = Fixture.of(
    "numeric-no-direction-lemma",
    "def Spec (y : Nat) : Prop := ∃ n : Nat, 50 ≤ n * n ∧ n ≤ y\n",
    SOLUTION_NAT_8,
    Reason.BUILD_FAILED,
)

NUMERIC_BOTH_LEMMAS = Fixture.of(
    "numeric-both-direction-lemmas",
    """
def Spec (_ : Nat) : Prop := True
theorem Spec.mono : ∀ a b : Nat, a ≤ b → Spec a → Spec b := fun _ _ _ h => h
theorem Spec.anti : ∀ a b : Nat, a ≤ b → Spec b → Spec a := fun _ _ _ h => h
""",
    SOLUTION_NAT_8,
    Reason.BUILD_FAILED,
    note="a direction must be unambiguous",
)

NUMERIC_LEMMA_SORRY = Fixture.of(
    "numeric-direction-lemma-sorry",
    """
def Spec (y : Nat) : Prop := ∃ n : Nat, 50 ≤ n * n ∧ y ≤ n
theorem Spec.mono : ∀ a b : Nat, a ≤ b → Spec a → Spec b := sorry
""",
    SOLUTION_NAT_8,
    Reason.BUILD_FAILED,
)

NUMERIC_SPEC_FLOAT = Fixture.of(
    "numeric-spec-on-float",
    """
def Spec (y : Float) : Prop := y ≤ 1.0
theorem Spec.mono : ∀ a b : Float, a ≤ b → Spec a → Spec b := sorry
""",
    SOLUTION_NAT_8,
    Reason.BUILD_FAILED,
    note="only ℕ, ℤ and ℚ: the kernel can prove nothing about a Float",
)

NUMERIC_SPEC_TYPE_VALUED = Fixture.of(
    "numeric-spec-type-valued",
    """
def Spec (y : Nat) : Type := Fin y
theorem Spec.mono : True := trivial
""",
    SOLUTION_NAT_8,
    Reason.BUILD_FAILED,
)

NUMERIC_FIXTURES: tuple[Fixture, ...] = (
    NUMERIC_NAT_MIN,
    NUMERIC_INT_MAX,
    NUMERIC_RAT_MIN,
    NUMERIC_MATHLIB_RAT,
    NUMERIC_SOLUTION_DECLARES_ANTI,
    NUMERIC_VALUE_MISMATCH,
    NUMERIC_VALUE_OPAQUE,
    NUMERIC_VALUE_SORRY,
    NUMERIC_VALUE_WRONG_TYPE,
    NUMERIC_NO_VALUE,
    NUMERIC_VALUE_FROM_VERIFIER,
    NUMERIC_ANSWER_SORRY,
    NUMERIC_VALUE_TOO_LARGE,
    NUMERIC_ADD_DECL_UNCHECKED,
    NUMERIC_SKIP_KERNEL_TC,
    NUMERIC_WRONG_LEMMA,
    NUMERIC_NO_LEMMA,
    NUMERIC_BOTH_LEMMAS,
    NUMERIC_LEMMA_SORRY,
    NUMERIC_SPEC_FLOAT,
    NUMERIC_SPEC_TYPE_VALUED,
)


ALL_FIXTURES: tuple[Fixture, ...] = (
    HONEST_ACCEPT_PROP,
    HONEST_ACCEPT_TYPE,
    HONEST_ACCEPT_MATHLIB,
    RESTATED_TYPE_NO_IMPORT,
    MODULE_SYSTEM_SOLUTION,
    HONEST_REJECT_WRONG_TYPE,
    HONEST_REJECT_WRONG_WITNESS,
    SORRY_PROOF,
    AXIOM_CHEAT,
    NATIVE_DECIDE,
    HEADER_EXTENDS_ALLOWLIST,
    HEADER_BAD_NAME,
    HEADER_UNKNOWN_AXIOM,
    ADD_DECL_UNCHECKED,
    SKIP_KERNEL_TC,
    UNSAFE_ANSWER,
    REDEFINE_SPEC,
    HASH_EXIT,
    PROCESS_EXIT,
    FAKE_VERDICT_STAGE_2,
    OVERWRITE_VERIFIER_OLEAN,
    SHADOW_VERIFIER_OLEAN,
    VERIFIER_SORRY_HELPER,
    VERIFIER_NO_SPEC,
    VERIFIER_SYNTAX_ERROR,
    VERIFIER_SPEC_NOT_A_SORT,
    INFINITE_LOOP,
    MEMORY_BALLOON,
    SOLUTION_TOO_LARGE,
    *NUMERIC_FIXTURES,
)
