import Lean
import Lean.Replay

/-!
# `judge-lean-check` -- the trusted half of a Lean verification

Everything that runs *before* this program is untrusted: `lean` elaborating the
verifier and the solution executes arbitrary code (`run_cmd`, macros, `#eval`,
`initialize`) with full `IO`. Nothing decided in those processes is believed.
This program runs afterwards, in a container with nothing writable, and treats
the two `.olean` files they produced as **data**: every declaration of the two
untrusted modules is sent back through the Lean kernel (`Kernel.Environment.replay`,
as `lean4checker` does), and only then is the question "is `answer : Spec`?"
asked -- again of the kernel, via `addDecl` of a fresh declaration.

Two modes, both printing exactly one framed JSON line on stdout and exiting 0
whether the answer is positive or negative. A nonzero exit means *this program*
failed (bad arguments, no toolchain), never "the solution is wrong".

* `--mode verifier`: import `Verifier` and replay it. `Spec` must exist at the
  root, be safe, have no universe parameters, and its type must reduce to a
  `Sort` (a boolean problem) or to `T → Prop` with `T` one of `Nat`, `Int`,
  `Rat` (a numeric problem). A numeric verifier must also prove exactly one of
  `Spec.mono : ∀ a b : T, a ≤ b → Spec a → Spec b` (minimise) or
  `Spec.anti : ∀ a b : T, a ≤ b → Spec b → Spec a` (maximise); the checker
  builds that statement itself and asks the kernel to accept the lemma at it.
  Every axiom any of the verifier's declarations depends on must be on
  the allowlist, and every allowlisted name must be an axiom of the *imported*
  (trusted) environment -- so a verifier cannot allowlist a name a solution
  could then declare for itself.
* `--mode solution`: import the trusted imports of both modules, replay
  `Verifier` then `Solution`, and check `answer`: it must exist at the root,
  be declared by `Solution`, be safe, have no universe parameters. Then a fresh
  theorem (if `Spec : Prop`) or definition (otherwise), named after the per-run
  nonce, of type `Spec` with value `answer` is sent to the kernel. If the
  kernel accepts it and its transitive axioms are all allowlisted, `ok` is
  true. For a numeric `Spec`, the solution also declares `value : T`; the
  kernel checks its type, reduces it to a literal (reported as `value`), and
  the fresh theorem has type `Spec value`.

Only the two untrusted modules are replayed. Mathlib and the core library are
trusted as part of the digest-pinned image.

Depends on Lean core only -- never Mathlib -- so it builds in seconds and the
trusted surface stays small.
-/

open Lean

/-- What the checker reports back; serialised as one framed JSON line. -/
structure Report where
  ok : Bool
  why : String
  axioms : Array String
  specIsProp : Bool := false
  /-- `"min"` / `"max"` for a numeric `Spec`, `""` for a boolean one. -/
  direction : String := ""
  /-- `"Nat"` / `"Int"` / `"Rat"` for a numeric `Spec`, `""` otherwise. -/
  valueType : String := ""
  /-- The literal `value` reduced to: decimal, or `num/den` for `Rat`. -/
  value : String := ""
  deriving ToJson

structure Args where
  mode : String
  nonce : String
  allow : Array Name

def SENTINEL := "@@JUDGE-VERDICT@@"

def usage : String :=
  "usage: judge-lean-check --mode verifier|solution --nonce NONCE --allow a,b,c"

def parseArgs : List String → Except String Args
  | args => go args none none none
where
  go : List String → Option String → Option String → Option (Array Name) → Except String Args
    | [], some mode, some nonce, allow =>
      if mode == "verifier" || mode == "solution" then
        pure { mode, nonce, allow := allow.getD #[] }
      else
        throw s!"unknown mode {mode}\n{usage}"
    | [], _, _, _ => throw usage
    | "--mode" :: m :: rest, _, nonce, allow => go rest (some m) nonce allow
    | "--nonce" :: n :: rest, mode, _, allow => go rest mode (some n) allow
    | "--allow" :: a :: rest, mode, nonce, _ =>
      let names := (a.splitOn ",").filterMap fun s =>
        let s := s.trimAscii.copy
        if s.isEmpty then none else some s.toName
      go rest mode nonce (some names.toArray)
    | arg :: _, _, _, _ => throw s!"unexpected argument {arg}\n{usage}"

/-- Name of a declaration the kernel is asked to accept. Reserved and
per-run, so an untrusted module cannot pre-declare it. -/
def judgeName (what nonce : String) : Name :=
  Name.mkStr (Name.mkStr .anonymous "_judge") s!"{what}_{nonce}"

def checkName (nonce : String) : Name := judgeName "check" nonce

/-- Read every part of a module's `.olean` from the search path, without
importing it. Mirrors the private `readModuleDataPartsOfMod` in core. -/
def readParts (mod : Name) : IO (Array (ModuleData × CompactedRegion)) := do
  let mFile ← findOLean mod
  unless (← mFile.pathExists) do
    throw <| IO.userError s!"module {mod}: object file '{mFile}' does not exist"
  let mut fnames := #[mFile]
  let main ← readModuleData mFile
  if main.1.isModule then
    let sFile := OLeanLevel.server.adjustFileName mFile
    let pFile := OLeanLevel.private.adjustFileName mFile
    unless (← sFile.pathExists) && (← pFile.pathExists) do
      throw <| IO.userError s!"module {mod}: `module` olean is missing its parts"
    fnames := fnames ++ #[sFile, pFile]
  readModuleDataParts fnames

/-- The constants a module contributes. The last ("most private") part
subsumes the earlier ones. -/
def constantsOf (parts : Array (ModuleData × CompactedRegion)) :
    Std.HashMap Name ConstantInfo := Id.run do
  let mut m := {}
  if h : parts.size > 0 then
    let data := parts[parts.size - 1].1
    for name in data.constNames, ci in data.constants do
      m := m.insert name ci
  return m

/-- Axioms a constant transitively depends on, computed over the *kernel*
environment, i.e. over what was actually type-checked. Same traversal as
`Lean.collectAxioms`, without the elaborator-side caches it needs. -/
partial def collectAxioms (env : Kernel.Environment) (root : Name) : Array Name := Id.run do
  let mut visited : NameSet := {}
  let mut axioms : NameSet := {}
  let mut stack : Array Name := #[root]
  while h : stack.size > 0 do
    let c := stack[stack.size - 1]
    stack := stack.pop
    if visited.contains c then continue
    visited := visited.insert c
    let push (s : Array Name) (e : Expr) : Array Name := s ++ e.getUsedConstants
    match env.find? c with
    | some (.axiomInfo v)  => axioms := axioms.insert c; stack := push stack v.type
    | some (.defnInfo v)   => stack := push (push stack v.type) v.value
    | some (.thmInfo v)    => stack := push (push stack v.type) v.value
    | some (.opaqueInfo v) => stack := push (push stack v.type) v.value
    | some (.quotInfo _)   => pure ()
    | some (.ctorInfo v)   => stack := push stack v.type
    | some (.recInfo v)    => stack := push stack v.type
    | some (.inductInfo v) => stack := push stack v.type ++ v.ctors.toArray
    | none                 => pure ()
  return axioms.toArray.qsort Name.lt

def kernelMessage (env : Kernel.Environment) (ex : Kernel.Exception) : IO String := do
  let msg ← (ex.toMessageData {}).toString
  let _ := env
  return msg

/-! ## Numeric problems -/

/-- The number types a numeric `Spec` may be a predicate on. -/
inductive NumTy where
  | nat | int | rat
  deriving BEq, Inhabited

def NumTy.typeName : NumTy → Name
  | .nat => ``Nat | .int => ``Int | .rat => ``Rat

/-- The core `LE` instance the checker's own statements use. A verifier
written against Mathlib's order on these types is accepted as long as the
kernel finds its instance definitionally equal to this one. -/
def NumTy.leInst : NumTy → Name
  | .nat => ``instLENat | .int => ``Int.instLEInt | .rat => ``Rat.instLE

def NumTy.label : NumTy → String
  | .nat => "Nat" | .int => "Int" | .rat => "Rat"

/-- What `Spec` states: a sort (boolean problem) or a predicate on a number. -/
inductive SpecKind where
  | sort (u : Level)
  | numeric (ty : NumTy)

def SpecKind.isProp : SpecKind → Bool
  | .sort u => u.normalize.isZero
  | .numeric _ => false

def whnf? (env : Kernel.Environment) (e : Expr) : Option Expr :=
  match Kernel.whnf (.ofKernelEnv env) {} e with
  | .ok e => some e
  | .error _ => none

def numTy? (env : Kernel.Environment) (e : Expr) : Option NumTy :=
  match whnf? env e with
  | some (.const n []) =>
    if n == ``Nat then some .nat
    else if n == ``Int then some .int
    else if n == ``Rat then some .rat
    else none
  | _ => none

/-- What `Spec`'s type reduces to, or an explanation. -/
def kindOfSpec (kenv : Kernel.Environment) (spec : ConstantInfo) : Except String SpecKind := do
  match Kernel.whnf (.ofKernelEnv kenv) {} spec.type with
  | .error _ => throw "the type of `Spec` does not reduce"
  | .ok (.sort u) => pure (.sort u)
  | .ok (.forallE _ dom body _) =>
    let some ty := numTy? kenv dom
      | throw "a numeric `Spec` must be a predicate `T → Prop` with T one of ℕ, ℤ, ℚ"
    if body.hasLooseBVars then
      throw "a numeric `Spec` must be a plain predicate `T → Prop`"
    match whnf? kenv body with
    | some (.sort u) =>
      if u.normalize.isZero then pure (.numeric ty)
      else throw "a numeric `Spec` must be a predicate `T → Prop`, not `T → Type`"
    | _ => throw "a numeric `Spec` must be a predicate `T → Prop`"
  | .ok _ =>
    throw "`Spec` must be a type, a proposition, or a predicate `T → Prop` on ℕ, ℤ or ℚ"

/-- `a ≤ b` at `ty`, with the core instance. -/
def leExpr (ty : NumTy) (a b : Expr) : Expr :=
  mkApp4 (.const ``LE.le [.zero]) (.const ty.typeName []) (.const ty.leInst []) a b

/-- The statement a direction lemma must prove, built here rather than read
from the verifier, so the verifier cannot get the inequality the wrong way
round:

* minimise (`Spec.mono`): `∀ a b : T, a ≤ b → Spec a → Spec b`
* maximise (`Spec.anti`): `∀ a b : T, a ≤ b → Spec b → Spec a` -/
def directionStatement (ty : NumTy) (maximise : Bool) : Expr :=
  let T := Expr.const ty.typeName []
  let spec (e : Expr) := Expr.app (.const `Spec []) e
  -- de Bruijn: under `a b h`, a = #2, b = #1; under `a b h ha`, a = #3, b = #2.
  let hyp := spec (.bvar (if maximise then 1 else 2))
  let concl := spec (.bvar (if maximise then 3 else 2))
  .forallE `a T
    (.forallE `b T
      (.forallE `h (leExpr ty (.bvar 1) (.bvar 0))
        (.forallE `ha hyp concl .default) .default) .default) .default

partial def natLit? (env : Kernel.Environment) (e : Expr) : Option Nat := do
  match ← whnf? env e with
  | .lit (.natVal n) => some n
  | .const ``Nat.zero [] => some 0
  | .app (.const ``Nat.succ []) a => (· + 1) <$> natLit? env a
  | _ => none

def intLit? (env : Kernel.Environment) (e : Expr) : Option Int := do
  match ← whnf? env e with
  | .app (.const ``Int.ofNat []) a => Int.ofNat <$> natLit? env a
  | .app (.const ``Int.negSucc []) a => Int.negSucc <$> natLit? env a
  | _ => none

/-- `value` reduced by the kernel to a literal, rendered as the report shows it. -/
def literal? (env : Kernel.Environment) (ty : NumTy) (e : Expr) : Option String := do
  match ty with
  | .nat => toString <$> natLit? env e
  | .int => toString <$> intLit? env e
  | .rat =>
    let r ← whnf? env e
    guard (r.isAppOfArity ``Rat.mk' 4)
    let args := r.getAppArgs
    let num ← intLit? env args[0]!
    let den ← natLit? env args[1]!
    pure s!"{num}/{den}"

/-- Axioms outside the allowlist, or outside the trusted imported environment. -/
def disallowed (base : Kernel.Environment) (allow : Array Name) (axioms : Array Name) :
    Array Name :=
  axioms.filter fun a =>
    !allow.contains a || !(base.find? a matches some (.axiomInfo _))

/-- Shared setup: import the trusted modules, then replay the untrusted ones. -/
structure Loaded where
  base : Kernel.Environment
  env : Kernel.Environment
  verifierConsts : Std.HashMap Name ConstantInfo
  solutionConsts : Std.HashMap Name ConstantInfo

def load (withSolution : Bool) : IO Loaded := do
  let vParts ← readParts `Verifier
  let sParts ← if withSolution then readParts `Solution else pure #[]
  let untrusted : NameSet := NameSet.empty.insert `Verifier |>.insert `Solution
  let mut imports : Array Import := #[]
  for part in vParts ++ sParts do
    for imp in part.1.imports do
      if !untrusted.contains imp.module && !imports.any (·.module == imp.module) then
        imports := imports.push { module := imp.module }
  let env ← withImporting do
    let (_, s) ← importModulesCore imports |>.run
    finalizeImport s imports {} (trustLevel := 0) (leakEnv := false) (loadExts := false)
  let base := env.toKernelEnv
  let verifierConsts := constantsOf vParts
  let solutionConsts := constantsOf sParts
  let mut kenv ← base.replay verifierConsts
  if withSolution then
    kenv ← kenv.replay solutionConsts
  return { base, env := kenv, verifierConsts, solutionConsts }

def checkSpec (l : Loaded) : Except String (ConstantInfo × SpecKind) := do
  let some spec := l.env.find? `Spec
    | throw "verifier defines no root-level constant `Spec`"
  unless l.verifierConsts.contains `Spec do
    throw "`Spec` is not declared by the Verifier module itself"
  if spec.isUnsafe then throw "`Spec` must not be `unsafe`"
  unless spec.levelParams.isEmpty do
    throw "`Spec` must not be universe-polymorphic"
  let kind ← kindOfSpec l.env spec
  return (spec, kind)

/-- Which direction lemma the *verifier* declares: `false` for `Spec.mono`
(minimise), `true` for `Spec.anti` (maximise). Exactly one is required. A
solution declaring either name changes nothing: only the verifier's count. -/
def directionOf (l : Loaded) : Except String Bool := do
  let mono := l.verifierConsts.contains `Spec.mono
  let anti := l.verifierConsts.contains `Spec.anti
  match mono, anti with
  | true, false => pure false
  | false, true => pure true
  | true, true => throw "verifier declares both `Spec.mono` and `Spec.anti`; declare exactly one"
  | false, false =>
    throw "a numeric `Spec` needs `Spec.mono` (minimise) or `Spec.anti` (maximise)"

def directionLabel (maximise : Bool) : String := if maximise then "max" else "min"

/-- The kernel accepts the verifier's direction lemma at the statement the
checker built, or an explanation of why not. -/
def checkDirection (l : Loaded) (nonce : String) (ty : NumTy) (maximise : Bool) :
    IO (Except String Unit) := do
  let lemmaName : Name := if maximise then `Spec.anti else `Spec.mono
  let some lem := l.env.find? lemmaName
    | return .error s!"`{lemmaName}` is missing"
  if lem.isUnsafe then return .error s!"`{lemmaName}` must not be `unsafe`"
  unless lem.levelParams.isEmpty do
    return .error s!"`{lemmaName}` must not be universe-polymorphic"
  let name := judgeName "direction" nonce
  let decl : Declaration := .thmDecl
    { name, levelParams := [], type := directionStatement ty maximise,
      value := .const lemmaName [], all := [name] }
  match l.env.addDeclCore 0 0 decl none with
  | .ok _ => return .ok ()
  | .error ex =>
    let msg ← kernelMessage l.env ex
    let want := if maximise then "∀ a b, a ≤ b → Spec b → Spec a"
      else "∀ a b, a ≤ b → Spec a → Spec b"
    return .error s!"`{lemmaName}` does not prove `{want}` at {ty.label}: {msg}"

def checkVerifier (nonce : String) (allow : Array Name) : IO Report := do
  let l ← load (withSolution := false)
  match checkSpec l with
  | .error why => return { ok := false, why, axioms := #[] }
  | .ok (_, kind) =>
    let mut direction := ""
    let mut valueType := ""
    if let .numeric ty := kind then
      match directionOf l with
      | .error why => return { ok := false, why, axioms := #[] }
      | .ok maximise =>
        match ← checkDirection l nonce ty maximise with
        | .error why => return { ok := false, why, axioms := #[] }
        | .ok () =>
          direction := directionLabel maximise
          valueType := ty.label
    for a in allow do
      unless l.base.find? a matches some (.axiomInfo _) do
        return { ok := false, axioms := #[]
                 why := s!"allowlisted name `{a}` is not an axiom of the imported environment" }
    let mut used : NameSet := {}
    for (n, _) in l.verifierConsts.toList do
      for a in collectAxioms l.env n do
        used := used.insert a
    let axioms := used.toArray.qsort Name.lt
    let bad := disallowed l.base allow axioms
    let specIsProp := kind.isProp
    if bad.isEmpty then
      return { ok := true, why := "", axioms := axioms.map toString, specIsProp,
               direction, valueType }
    return { ok := false, axioms := axioms.map toString, specIsProp, direction, valueType
             why := s!"verifier depends on disallowed axioms: {bad}" }

/-- The solution's `value : ty`, type-checked by the kernel and reduced to a
literal, or an explanation. -/
def readValue (l : Loaded) (nonce : String) (ty : NumTy) : IO (Except String String) := do
  let some v := l.env.find? `value
    | return .error "solution defines no root-level constant `value`"
  unless l.solutionConsts.contains `value do
    return .error "`value` is not declared by the Solution module itself"
  if v.isUnsafe then return .error "`value` must not be `unsafe`"
  unless v.levelParams.isEmpty do return .error "`value` must not be universe-polymorphic"
  let name := judgeName "value" nonce
  let decl : Declaration := .defnDecl
    { name, levelParams := [], type := .const ty.typeName [], value := .const `value [],
      hints := .opaque, safety := .safe, all := [name] }
  match l.env.addDeclCore 0 0 decl none with
  | .error ex =>
    let msg ← kernelMessage l.env ex
    return .error s!"`value` is not a {ty.label}: {msg}"
  | .ok _ => pure ()
  match literal? l.env ty (.const `value []) with
  | some lit => return .ok lit
  | none => return .error s!"`value` does not reduce to a {ty.label} literal"

def checkSolution (nonce : String) (allow : Array Name) : IO Report := do
  let l ← load (withSolution := true)
  let (_, kind) ← match checkSpec l with
    | .error why => return { ok := false, why, axioms := #[] }
    | .ok r => pure r
  let specIsProp := kind.isProp
  -- For a numeric `Spec`: the direction (already checked against its lemma in
  -- the verifier stage, whose olean has been read-only since) and `value`.
  let mut direction := ""
  let mut valueType := ""
  let mut value := ""
  let mut specType : Expr := .const `Spec []
  if let .numeric ty := kind then
    match directionOf l with
    | .error why => return { ok := false, why, axioms := #[] }
    | .ok maximise => direction := directionLabel maximise
    valueType := ty.label
    match ← readValue l nonce ty with
    | .error why => return { ok := false, why, axioms := #[], direction, valueType }
    | .ok lit => value := lit
    specType := .app (.const `Spec []) (.const `value [])
  let fail (why : String) (axioms : Array String := #[]) : Report :=
    { ok := false, why, axioms, specIsProp, direction, valueType, value }
  let some answer := l.env.find? `answer
    | return fail "solution defines no root-level constant `answer`"
  unless l.solutionConsts.contains `answer do
    return fail "`answer` is not declared by the Solution module itself"
  if answer.isUnsafe then
    return fail "`answer` must not be `unsafe`"
  unless answer.levelParams.isEmpty do
    return fail "`answer` must not be universe-polymorphic"
  let name := checkName nonce
  let val : ConstantVal := { name, levelParams := [], type := specType }
  -- `Spec value` is a proposition, so a numeric answer is a theorem too.
  let decl : Declaration :=
    if specIsProp || !direction.isEmpty then
      .thmDecl { val with value := .const `answer [], all := [name] }
    else
      .defnDecl { val with value := .const `answer [], hints := .opaque, safety := .safe,
                           all := [name] }
  let stated := if direction.isEmpty then "Spec" else "Spec value"
  match l.env.addDeclCore 0 0 decl none with
  | .error ex =>
    let msg ← kernelMessage l.env ex
    return fail s!"kernel rejected `answer : {stated}`: {msg}"
  | .ok env' =>
    let axioms := collectAxioms env' name
    let bad := disallowed l.base allow axioms
    if bad.isEmpty then
      return { ok := true, why := "", axioms := axioms.map toString, specIsProp,
               direction, valueType, value }
    return fail s!"`answer` depends on disallowed axioms: {bad}" (axioms.map toString)

def emit (nonce : String) (r : Report) : IO Unit := do
  let out ← IO.getStdout
  out.putStrLn s!"{SENTINEL}{nonce} {(toJson r).compress}"
  out.flush

def main (argv : List String) : IO UInt32 := do
  let args ← match parseArgs argv with
    | .ok a => pure a
    | .error e => IO.eprintln e; return 2
  initSearchPath (← findSysroot)
  -- Anything the untrusted inputs can cause -- an olean that will not load, an
  -- import that is not there, a declaration the kernel rejects -- is a negative
  -- *result*, reported on stdout with exit 0. Only this program's own failures
  -- (above) exit nonzero.
  let report ← try
      if args.mode == "verifier" then checkVerifier args.nonce args.allow
      else checkSolution args.nonce args.allow
    catch e =>
      pure { ok := false, why := s!"{e}", axioms := #[] }
  emit args.nonce report
  return 0
