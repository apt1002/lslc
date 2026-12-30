# Compiler and Source Checker

Status: working design; the source checker, compiler, and their correspondence
proofs are specified below. The source language itself is described in
[`lambda-calculus.md`](lambda-calculus.md), the target in
[`continuations.md`](continuations.md), and the underlying heap model in
[`heap.md`](heap.md).

## Scope and boundary

The lambda-calculus source checker is also its compiler. It accepts a parsed
source program only by producing a continuation-calculus program, and it
checks the generated program with the continuation loan checker before
returning. There is no separate "type-correct by assumption" step: every
source rule below is implemented by emitting target operations whose
preconditions are checked against an exact target binding context.

The compilation pipeline is:

1. Build object capture shapes, method signatures, method symbols, invocation
   frame shapes, and return-frame shapes from the declarations.
2. Compile each method body from its invocation-frame context into a method
   case.
3. Compile the top-level term from the empty context into the entry command.
4. Check the resulting continuation program with the continuation loan
   checker.

The source language and target language live in different worlds:

| Source item | Static form | Run-time form |
|:---|:---|:---|
| variable `x` | entry in ρ | active-mutator edge |
| mode μ | field of a `Binding` | heap edge label |
| lender `x` | resolved runtime name | lender edge in Fₘ |
| object `C` | capture shape `C` | node symbol `C` |
| method `C.M` | method symbol and case | frame symbol and jump |
| branch annotation | `Binding.branch` | active edge's branch label |
| loan path hint | `LiveBinding.path` | absent; used for splicing/restoration |

No source syntax tree or source identifier exists in the heap. The heap sees
only continuation-level names, shapes, nodes, edges, and control cases.

## Declarations and generated symbols

### Capture shapes

For a source object declaration with capture binders `c₁; ...; cₙ`, for
example `object C (*c₁; &c₂ from c₁)`, the compiler validates that capture
names are distinct, none is `self`, and every loan lender is an earlier
capture. It declares the continuation shape for `C` using the same slot order
and the concrete prefix markers of the continuation calculus. The shape order
is the source capture order, so the lender-before-borrower requirement of
`validate_shape` is met.

### Method signatures and symbols

A method declaration has a source name `M`, a mode-prefixed receiver and
parameter list, and a persistent return prefix `*` or `$` giving return mode
ρ. The compiler canonicalizes the signature as:

- the ordered list of mode kinds for `self` and each parameter; and
- the return mode kind.

A method-signature loan binder, such as `&self` or `&*x`, must omit its `from`
clause; every such loan borrows directly from the frame's `ret` slot. Explicit
lenders such as `&self from self` or `&x from pᵢ` are rejected, so no lender
position appears in the signature.

Equal signatures share one generated method symbol `m = %Mk`. The first
declaration with that signature creates a method-frame shape with `*ret` as
its first slot, followed by `self` and `arg0`, ..., using each source mode
prefix and adding `from ret` to every loan slot. It also creates a
return-frame shape `%Returnm` with `*ret` and a slot `result` carrying the
return prefix. For each slot `self` or `argi`, a persistent source mode is
placed directly in the shape and a loan source mode gets lender `ret`. Since
`ret` is the first slot and has mode `mutates`, `validate_shape` accepts every
such loan slot.

Every object-independent `(M, signature)` pair used by a declaration or call
site has exactly one method symbol. For each object `C` declaring a method
with that signature, the compiler adds

    case m.self is C { compiled method body }

If two objects declare different signatures for the same source method name,
they receive different method symbols. An object may not declare the same
source method name twice. Because the call's operand modes and return prefix
are explicit and no lender position belongs to the signature, a call site can
compute its method symbol without knowing the receiver's object symbol. A
signature with no declaration still has method-frame and return-frame shapes,
but no implementation cases; jumping through it enters a stuck state.

### Compiler-generated control shapes

The compiler uses the following generated symbols in addition to source object
symbols and method symbols. Generated symbol names start with `%`, generated
continuation-local names start with `~`, and both are disjoint from source
identifiers (which start with a letter or underscore).

- `%Empty` has no slots. It is the reverse-mutator shape used after a pivot.
- `%Unset` has no slots. It is the placeholder initially stored in every
  call-site `retval` slot.
- `%Mk` is a method symbol described above.
- `%Returnm` is the return-frame shape described above.
- `%Matchk` is a fresh match-frame symbol. Its slots are the active bindings at
  the match point, expanded in lender-first order with their exact modes.
- `%Callk` is a fresh call-site return-continuation symbol. Its slots are the
  source bindings captured across the call, again lender-first, followed by a
  persistent leaf slot `retval` with the method's return mode.

Every generated shape is validated when declared. Every generated symbol and
every generated runtime name is fresh, so generated slots cannot collide with
source names that are still live.

## Source environments and path hints

The compiler's static state is a triple `Σ = (Δ, ρ, π)`.

- `Δ` is the target binding context: runtime names mapped to continuation
  `Binding` records. It records mode, lender, optional branch annotation, and
  optional symbol annotation.
- `ρ` is the source environment: source names in scope mapped to runtime names
  in `Δ`. Two source names can share a runtime name only when a `match` binder
  aliases its scrutinee. Consuming an affine runtime name removes all source
  aliases to it.
- `π` is a partial map from runtime loan names to path hints. A hint for a
  loan `x` with lender `l` is either absent or a finite sequence
  `[(s₁, τ₁), ..., (sₖ, τₖ)]` such that, starting at the target of
  `l`, following slot `s₁` in a node of symbol `τ₁`, then `s₂` in a node
  of symbol `τ₂`, and so on, reaches the target of `x`. A hint can be
  empty, which means `x` targets the same node as its lender.

Path hints are compile-time metadata only. They are recorded when a source
slot selection dereferences a loan and are spliced when a loan is discarded.
They are saved and restored across match and call pivots, so a caller loan
keeps its relative path when execution resumes. Invocation-frame loans do not
need path replay: every method-signature loan is rebuilt directly under `ret`
by dereferencing the captured support slot in the return continuation. A hint
is never trusted as a run-time fact; S3 requires the recorded path to denote a
real slot path, and symbol annotations are restored only when S4 guarantees
them.

Branch annotations in `Δ` are the first-step branch labels maintained by the
target operations described in [`continuations.md`](continuations.md). The
separate path hints in `π` are compiler-side full-path bookkeeping and are
never consulted instead of the target checker's branch rules.

The source compiler maintains the following static invariants:

- **S1 (binding validity).** `Δ` passes `validate_context`: modes and lenders
  are well formed, branch annotations occur only on loans, lender chains are
  acyclic, and mutable-loan ancestry is mutable.
- **S2 (environment correspondence).** Every runtime name in `ρ` is in `Δ`,
  and `ρ` maps each source name to the binding it currently denotes. Consuming
  an affine binding removes every source alias to its runtime name. Consuming
  a `borrows` or `borrows+shares` loan emits `copy` and gives the consumer a
  fresh runtime name, leaving the original source binding and its aliases
  intact.
- **S3 (path soundness).** Every present path hint for a loan `x` denotes a
  real slot path from the target of `x`'s lender to the target of `x` in the
  current heap state, and each step's recorded symbol is the immutable symbol
  of the node at that step's source position.
- **S4 (symbol soundness).** Every symbol annotation in `Δ` is correct on the
  heap when execution reaches that boundary. A compiler-generated
  symbol-recovery `guess`, emitted only to restore an annotation copied from a
  previously correct state, therefore succeeds.

Static checking uses an `Expected` condition on a value: an optional exact
mode, an optional exact runtime lender, a persistent-only requirement, and
whether an automatic borrow of a persistent value is allowed. Automatic
borrowing of a source value is restricted to temporary receiver loans inside
slot selection and `swap`; method-call operands never use it. An explicit
source `&`, `&*`, or `&$` expression emits the corresponding target `borrow`.
An invocation-frame loan is likewise a target operation built by borrowing
`ret` and dereferencing its captured support from the return continuation.
Automatic borrowing never silently changes a binding's mode field.

## Lowering judgements

The compiler is written in continuation-passing style. For a source expression
`e`, `lower_expr(Σ, e, E, c, F)` evaluates `e` from state `Σ` with expected
condition `E` and consumption flag `c`. It returns a target command obtained by
prepending the operations required for `e` to `F(v, Σ′)`, where `v` is the
result value and `Σ′` is the exact post-expression state. The callback `F` is
where the rest of the source expression or term is compiled.

Likewise, `lower_term(Σ, t, B)` compiles a term under boundary `B`, which is
either the top-level boundary or a particular method declaration. A term ends
in a jump or `halt`, so callers do not return a normal value through
`lower_term`; they use the continuation callback of `lower_expr` instead.

Every target operation is applied to `Δ` with `apply_op` before it is appended
to the command. Thus a lowering branch that would violate a target
precondition fails immediately as a source-check error. The final
`check_continuation_program` call is still necessary: it checks every generated
case from its own initial shape context, including cases whose entry was
reached through a jump rather than through a direct callback.

## Term lowering

### `let`

`let binder = e; t`, with a persistent prefix such as `*x` or `$x`, requires
`x` to be fresh in `ρ`; its expected condition is the exact mode with no
lender. For a loan binder such as `&x from l`, the source must name an explicit
lender `l` in `ρ`, and the expected condition is the binder's mode with the
runtime binding of `l` as lender. The initializer is evaluated with consumption
enabled. On success, `x` is entered in `ρ` pointing at the resulting runtime
name, and `t` is compiled in the extended state. No source binding is copied
unless the initializer is a variable use of a copyable loan in the consuming
position (S2); a fresh expression result is moved directly into the binder.

### `drop e; t`

`drop` is a sequencing term, not an expression that yields a value. If `e` is a
variable, the compiler emits `discard` directly when its mode is a loan and
`drop` when it is persistent, then removes every source alias to that runtime
binding and compiles `t`. Direct `discard` is deliberately used for a loan even
if it is not a leaf: the target operation splices its borrowers onto its
lender.

For a general expression `e`, the compiler evaluates `e` with consumption
enabled, emits `discard` for a resulting loan or `drop` for a resulting
persistent value, and then compiles `t`. A persistent drop requires the
resulting binding to be a leaf of the current lending forest; an outstanding
local loan derived from it must be discarded first. The continuation-level
`drop` then removes only the local owner or recursively disposes of the target
when it was the unique persistent owner, according to the heap library.

### Final expressions and `return`

At the top level, both a final expression `e` and `return e` evaluate `e` with
the persistent-only requirement. The result is consumed, every remaining local
binding is discarded or dropped, and the command ends in `halt`. A top-level
loan result is rejected.

Inside a method with return mode ρ, both `return e` and an implicit final
expression evaluate `e` with exact expected mode ρ and no lender. The resulting
binding must be a persistent leaf after cleanup. The compiler cleans up every
binding except `ret` and the result, then emits

    jump %Returnm.ret

where `ret` is the invocation frame's persistent return-continuation slot and
the result is the realization of `%Returnm`'s `result` slot.

The cleanup disposes of every other loan and persistent binding. It makes
`ret` a leaf and leaves only the two persistent edges required by the return
shape. In particular, no call-local loan can escape a return.

### `match e as x { C₁ -> t₁; ... }`

The compiler requires `x` to be fresh, every arm tag to be a declared object
symbol, arm tags to be distinct, and no requirement that the arms cover every
object symbol. It evaluates `e` once with consumption enabled. Let the current
runtime forest be `Δ`; the scrutinee result is one of its bindings. The
compiler:

1. creates a fresh `%Matchk` shape from all current bindings, in lender-first
   order;
2. constructs a frame node with that shape and moves every binding into it;
3. pivots into the frame, using `%Empty` for the unused reverse binding, and
   drops that reverse binding;
4. restores path hints for persistent and captured bindings;
5. selects the scrutinee binding as slot `v` and jumps on that slot.

For each arm `C -> t`, the compiler constructs an arm state in which the
scrutinee slot `v` has symbol annotation `C` and all other bindings retain
their modes and lenders. It emits symbol-recovery guesses for every
other binding that had a known symbol before the match, then compiles `t` and
adds

    case %Matchk.v is C { recovery guesses; compilation of t }

The jump to the selector dispatches on the scrutinee's object symbol. If no arm
matches, the continuation machine has no case and becomes stuck. Within a
matching arm, slot selection such as `v.name` is an ordinary loan dereference;
the captures are not moved out or copied.

### `guess x is C; t`

`guess` requires `x` to be in `ρ`, `C` to be a declared object symbol, and the
current binding for `x` to have no symbol annotation. It emits one target
`GuessOp(x, C)` and compiles `t` in the state in which `x` is annotated `@ C`.
No edge or reference count changes. A wrong run-time guess sticks without
changing the heap.

## Expression lowering

### Variables

A variable lookup resolves `x` through `ρ` to a runtime binding `v`. If the use
is consuming and `v` has mode `borrows` or `borrows+shares`, the compiler emits
`copy v` and returns the fresh co-borrower; the original source binding remains
in `ρ`. Otherwise the expression result is `v` itself.

After a consuming use of an affine binding, every source alias to `v` is
removed. For a copied loan no source alias is removed: the copy is a fresh
co-borrower and the original remains available. This is a genuine copy rather
than a hidden duplication of an affine binding.

### Object construction

For `C(e₁, ..., eₙ)`, the compiler checks that the object shape has exactly
`n` slots. It evaluates the operands left to right, retaining every earlier
result in the current state. For a persistent slot it requires the exact
persistent mode. For a loan slot it requires the exact loan mode and a lender
equal to the runtime binding selected by the earlier lender slot. Each
operand is evaluated without consuming so it remains available until the
whole object is built.

After all operands have been evaluated, every prior result must still be in
`Δ`; otherwise a later effect consumed an earlier operand and the construction
is rejected. The compiler then emits one `ConstructOp` with the slot mapping.
The target checker enforces that the selected bindings are distinct, are a
disjoint union of complete lending trees, and have matching modes and lenders.
The result is a fresh `mutates @ C` binding.

### Slot selection

Slot selection `e.s` requires an expected loan mode; the default is `borrows`,
and a persistent expected mode is rejected because selection returns a loan.
The compiler evaluates `e` once without consuming it, requires a known object
symbol `C`, and resolves `s` in shape `C`.

If the receiver is already a loan, the compiler emits

    let r = <loan-prefix>e.s

for the expected loan mode `L`--for example, `let r = &*e.s` when `L` is
`borrows+mutates`--and records path hint `[(s, C)]` for `r`. If `e` was an
unreferenced temporary loan, the compiler discards it, splicing `r` onto its
lender. If the receiver is persistent, the compiler first emits a temporary
receiver loan: `borrows+mutates` for a mutable dereference and `borrows`
otherwise; it dereferences that loan, then discards the temporary receiver loan
so the result is spliced onto the persistent receiver. The result is a loan
with mode `L` and lender equal to the receiver's runtime binding, and is checked
against the original expected condition.

### Loan prefixes, `fix`, and `$`

- `&e`, `&*e`, and `&$e` require loan modes `borrows`, `borrows+mutates`, and
  `borrows+shares`, respectively. Each evaluates `e` without consuming, passes
  the expected mode to a slot selection if `e` is one, and emits a leaf
  borrower of `e` with that mode. If `e` was an unreferenced temporary loan,
  it is discarded after the new borrower is attached so the new borrower is
  spliced onto the temporary's lender.
- `fix e` requires expected mode `shares`. It evaluates `e` with consumption,
  requires exact mode `mutates` with no lender, and emits `fix`. The target
  rule requires a leaf persistent mutates binding.
- `$e` requires expected mode `shares`. It evaluates `e` with consumption,
  requires exact mode `borrows+shares`, and emits `share`. The target rule
  requires a leaf borrows+shares loan.

The compiler does not expose a source `demote` operation. Read-only access to a
mutable context is written as an explicit `&e`.

There is no source `clone` operation. A program that needs copying defines an
ordinary method such as `clone`; a higher-level language can give that method
a uniform trait interface.

### `swap`

`swap e₀ at s with e₁` is the only source mutation form. It evaluates the
receiver `e₀` without consuming, with expected mode `borrows+mutates` and with
automatic borrowing of a persistent `mutates` receiver permitted. After the
receiver is evaluated, the compiler requires:

- a known object symbol `C`;
- shape `C` has a slot `s`;
- `s` is persistent; and
- no slot of shape `C` names `s` as a lender, so `s` is a persistent leaf
  slot of the shape.

If the receiver was persistent, the compiler emits an explicit temporary
`borrows+mutates` loan to it. It then evaluates the replacement `e₁` with
consumption enabled, requiring exact persistent mode equal to the slot mode
with no lender. The receiver binding must still be alive after evaluating the
replacement; otherwise the replacement consumed the receiver and the swap is
rejected.

The compiler emits

    let old = swap receiver at s with replacement

The target rule checks that the receiver is a `borrows+mutates` loan with
known symbol and is clear on branch `s`, that `s` is a persistent leaf slot,
and that the replacement is a leaf persistent binding of the same mode. The
displaced tree becomes `old`, with mode equal to the slot mode. If the receiver
was a temporary loan, it is discarded after the swap; a persistent receiver
used through an automatic loan remains a persistent binding in the caller.
Thus `swap` does not require copying the receiver or its captures, and an
existing loan in a disjoint branch does not prevent the swap.

## Method calls

### Evaluation and frame selection

For a call `e₀.*M(e₁, ..., eₙ)` or
`e₀.$M(e₁, ..., eₙ)`, the compiler evaluates `e₀` once without consuming
it, then evaluates the arguments left to right without consuming, retaining
all earlier values. No operand is automatically borrowed; passing a loan
therefore uses an explicit `&`, `&*`, or `&$` expression at the call site.
Method-call lowering does not inspect the receiver's symbol. Once all operands
have been evaluated and are still live, the compiler reads their exact modes,
forms the signature
`(M, (self mode, argument modes...), return mode)` using the call's explicit
return prefix, and looks up or registers its method target. The frame symbol
`m` is fixed before frame construction.

### Constructing the return continuation and invocation frame

Call setup is the largest composite lowering step. Its inputs are the method
target selected from the call signature, the evaluated receiver and arguments,
and the current state. It first verifies that every operand is still live and
has the required mode.

The call-frame slots are divided into two groups:

1. **Persistent slots.** Each operand must be persistent with the exact slot
   mode, and distinct slots must receive distinct roots. The compiler
   calculates, for each root, its complete descendant tree in the current
   binding forest. Because every loan slot borrows from `ret`, the union of all
   persistent operand trees must equal exactly the set of persistent roots.
   This is the disjoint-union-of-whole-trees check: a persistent operand may
   not carry outstanding loans into the frame, since those loans could not be
   attached below the persistent slot in the new shape.
2. **`ret`-supported loan slots.** Every loan slot borrows directly from
   `ret`. Its operand must already be an existing loan of the matching mode,
   either a named loan binding or a temporary produced by an explicit loan
   expression. The operand's target is captured in the return continuation as
   a slot of `%Callk`, and the frame loan is rebuilt by borrowing `ret` and
   dereferencing that captured slot. No operand of a `ret`-supported slot may
   also be moved into a persistent frame slot.

One conservative restriction applies to mutable `ret`-supported loan operands:
each such operand must have no descendant loans in the caller's binding
context. The captured support slot must be a leaf when dereferenced mutably
from `ret`, so the compiler rejects a mutable operand that still has a local
borrower. For a persistent operand, any outstanding descendant loan is
likewise rejected by the whole-tree check. Multiple loan slots are allowed,
including more than one `borrows+mutates` slot. Whether their targets are
compatible is decided by the branch-clear checks when the frame loans are
rebuilt.

Next the compiler allocates a fresh `%Unset` node, fixes it to `shares` when the
method return mode is `shares`, and reserves a fresh runtime name for the
return continuation's `retval` slot. The bindings not belonging to the moved
persistent call trees and not the placeholder become the captured slots of a
fresh `%Callk` shape, in lender-first order, followed by `retval`. The compiler
records the captured source environment (the names that survive across the
call), their path hints, and their known symbols, then constructs the return
continuation node with symbol `%Callk`, moving those captured bindings and the
placeholder into it. These captured bindings include the persistent trees and
loan chains that support `ret`-supported slots. At this point the caller's
forest contains exactly the return continuation and the persistent trees for
the call.

The invocation frame is then assembled with these slots:

- `ret` points to the return continuation;
- each persistent frame slot receives its operand root;
- each loan slot is rebuilt below `ret`.

For any nonempty collection of loan slots, the compiler borrows `ret` once as
`borrows+mutates` when at least one slot is mutable and as `borrows`
otherwise. It dereferences each captured support slot through that single
access loan, then discards the access loan once, splicing all resulting frame
loans directly onto `ret`. The target checker's branch-clear conditions allow
read-only frame loans to share support branches, while mutable frame loans
must use distinct branches from all earlier rebuilt loans. The mutable-operand
leaf restriction ensures that every mutably dereferenced captured slot is a
leaf in `%Callk`.

Finally the compiler constructs the invocation frame node with symbol `m`,
checks that the processed bindings are exactly the frame's slot bindings,
pivots into the frame using `%Empty` as the old-mutator symbol, drops the
reverse binding, and emits

    jump m.self

The method declaration compiled to `case m.self is C` is selected by the
receiver's immutable run-time object symbol. If no such case exists, the jump
gets stuck before entering a method body. The receiver is not copied or
replaced.

### Call-site return case

For every call, the compiler generates a fresh return-continuation case

    case %Returnm.ret is %Callk { return resumption }

Its initial target context is the initial context of shape `%Returnm`, with
`ret` annotated `@ %Callk` because it is the selector. The resumption performs:

1. `let out = &*ret` to obtain a temporary output loan `out`;
2. `swap out at retval with result`, storing the method result in the return
   continuation's persistent `retval` slot and producing the `%Unset`
   placeholder as the displaced value;
3. `drop` the placeholder and `discard` `out`;
4. `pivot ret as old_return_frame is %Empty` to return to the continuation;
5. drop the reverse binding;
6. restore captured path hints;
7. discard any temporary loan operands that were captured only to support
   frame loans and are not retained in the resumed source environment;
8. recover known symbols with compiler-generated guesses; and
9. continue compiling the caller's resumption from the restored environment.

The swap needs no run-time shape check because the `ret` jump annotated the
return continuation with `%Callk`, `out` inherits that annotation, and
`%Callk` has a persistent leaf `retval` slot. The returned node keeps its
identity and mode; only the `retval` binding is fresh in the resumed caller.
Its symbol annotation is absent, so a caller needing the symbol must use
`guess` or `match`. A further method call needs no symbol, because its dispatch
is performed by the method jump.

## Compiler implementation map

The reference implementation mirrors the design directly:

- `src/lslc/continuation.py` defines shapes, bindings, target operations,
  `apply_op`, and `check_continuation_program`.
- `src/lslc/checker.py` defines the source checker and compiler. Declaration
  construction is in `_build_declarations`; expression and term lowering are in
  `_compile_term` and `_eval_expr`; signature-based method selection and call
  lowering are in `_eval_method_call` and `_finish_call`; return lowering is in
  `_finish_method_return`, with direct `ret`-supported frame-loan construction
  in `_finish_call`.
- `src/lslc/compiler.py` parses, calls `check_source`, and wraps the resulting
  continuation program in a `Compilation` object.

## Compiler correspondence and checker soundness

### Definitions

A **source state** is a well-formed triple `Σ = (Δ, ρ, π)` satisfying
S1–S4. A **source configuration** is a heap graph H satisfying H1–H5, a
current mutator m, a source term or continuation with state `Σ`, and a
realization of `Δ` by the named edges of `Eₘ`. The **target configuration**
represented by `Σ` is the same heap and mutator with binding context `Δ`.

A **continuation-level operation boundary** is a point before a command
instruction, a jump, or a halt. The source compiler's lowering callbacks are
all at such boundaries. The **symbol invariant** for a source state says that
every symbol annotation in `Δ` matches the target node's immutable symbol.
The **path invariant** is S3.

### Lemma 1: emitted operations preserve target well-modedness

Every operation emitted by the compiler is first passed through
`apply_op(Δ, op, shapes)`, and every shape is passed through
`validate_shape`. Thus every emitted operation meets the continuation static
rule from its exact preceding state. The operation's result is exactly the
state passed to the continuation callback. Consequently, whenever a source
lowering branch succeeds, its emitted prefix is a valid continuation command
prefix from the source state.

**Proof.** Immediate by induction over emitted operations and the definition of
`apply_op`; the source compiler never edits the binding context except through
`apply_op` and never suppresses an error from `validate_shape` or `apply_op`.
∎

### Lemma 2: source-state correspondence

Suppose a source state `Σ = (Δ, ρ, π)` corresponds to a heap state and the
compiler successfully runs a lowering branch from `Σ`. Then the resulting
state `Σ′` has the same S1–S4 invariants, its `ρ′` maps exactly the
source names still in scope to live bindings in `Δ′`, and the target
configuration satisfies the target context, shape, symbol, and path
invariants.

**Proof.** We check the cases that change the static state.

- Variable lookup does not create an edge except when a consuming copyable loan
  is copied. In that case `CopyOp` adds a fresh leaf co-borrower with the same
  mode, lender, symbol, and path, leaving the original source binding
  untouched. A move removes aliases from `ρ` but creates no heap edge; the
  continuation callback cannot refer to a removed source name.
- Construction evaluates operands without consuming them, so all prior results
  remain named. The final `ConstructOp` checks distinctness, modes, lenders,
  and whole-tree selection. It removes exactly the selected trees and adds one
  fresh `mutates` binding with the object's symbol.
- Slot selection emits `DerefOp` with the expected loan kind and a path step
  `(s, C)`. The target preconditions require a known source symbol, a loan
  source, a valid slot, source clearance on the selected branch, and a
  mutably-clear or leaf target slot. Discarding a temporary receiver loan
  splices the result onto the receiver's lender and concatenates its path
  hints. For a persistent receiver, an explicit temporary borrow is created
  first, so the receiver remains a persistent edge and the result is a loan
  supported below it.
- `borrow`, `copy`, `fix`, `share`, and `swap` are target operations
  whose preconditions are exactly the source-side requirements checked before
  emission. Their result bindings, symbol annotations, and branch annotations
  are obtained directly from `apply_op`; `swap` leaves the receiver binding in
  place and replaces only the requested persistent leaf slot.
- `guess` adds no edge and only annotates the existing binding after the
  symbol was observed. When execution reaches the guarded continuation, the
  observed symbol is immutable, so any later use of the annotation is sound.
- `match` moves all bindings into a `%Match` frame and pivots, making the
  frame's slot forest the new `Δ`; that frame has exactly the old bindings as
  slots. Its arm case annotates the selector with the arm's tag and recovers
  the other previously known symbols by guesses. The jump's selector check
  remains the only run-time object-symbol decision.

In all cases, `ρ` is updated only by removing aliases of moved values or by
adding a fresh source name for the returned runtime value. Since `apply_op`
preserves binding validity and every generated shape is validated, S1, S2, and
S4 hold. For S3, a dereference records a step from a node whose symbol is known
and correct, and splicing a discarded loan concatenates the parent path with
the borrower's relative path, joining at the same target. Copying preserves a
path. Pivot discards hints, and match or call resumption restores only hints
saved for the same unchanged targets. A swap changes only a persistent leaf
slot of the receiver target. Any other active loan whose hint crossed that
slot would overlap the receiver without being its descendant, contradicting
H4 (or, at a shared slot, H5's branch-clear exclusion), while the receiver's
own hint ends at the target rather than crossing an outgoing slot. Thus every
present hint remains valid with its recorded step symbols. ∎

### Lemma 3: expression lowering is adequate

Let `lower_expr(Σ, e, E, c, F)` succeed in producing command `C`. If execution
of `C` from the target configuration corresponding to `Σ` reaches an operation
boundary without getting stuck, then it reaches the operation boundary of
`F(v, Σ′)` with the result `v` and state `Σ′` described by the lowering
rule, and every intervening target instruction meets its precondition.

**Proof.** Structural induction on the expression form, using Lemma 1 and
Lemma 2.

- A variable either emits a copy (copyable and consumed) or is already the
  named binding. The expected condition is checked against that value; a moved
  binding has all source aliases removed before `F`.
- Construction emits the argument evaluations in order, then one `ConstructOp`
  over the retained results. Since each later argument is lowered from the
  state retaining all earlier results, a conflict or consumption of an earlier
  result is rejected before `ConstructOp` is emitted. The final operation is
  exactly the heap whole-tree construction rule.
- Slot selection emits a temporary borrow when the receiver is persistent, a
  `DerefOp` with the selected mode, and temporary-loan cleanup. The resulting
  binding is the selected borrower; its path hint is the single selected slot.
- The loan prefixes, `fix`, `$`, and `swap` each lower to the corresponding
  target operation after evaluating their operands in the required order. The
  target operation's preconditions are the exact preconditions stated in the
  lowering rule, so execution cannot fail partway through the composition.
- A method call evaluates receiver and arguments left to right, then runs call
  setup described in the next lemma. The resumption is installed as the
  call-site return case, not executed inline, so the command ends in the
  invocation jump.

The only run-time symbol decisions in these reductions are the `guess` checks
and the case lookups made by jumps; no other branch in a lowered command can
get stuck after the source checker accepts it. ∎

### Lemma 4: call setup and return sites are well-moded

For every compiled method call, (a) the invocation frame constructed in the
call setup realizes the method symbol selected from its call signature, (b)
the following `jump m.self` either selects the case for the receiver's
run-time object symbol or becomes stuck without changing the heap, and (c) the
call-site return case is accepted from `%Returnm` and resumes with the
method's return mode.

**Proof.**

**(a) Invocation frame.** Before frame construction, the compiler has checked
that every persistent operand is an exact leaf with no descendant loans and
that distinct persistent slots receive distinct roots. Every loan operand is
already a loan of its slot's exact mode, and every loan slot borrows directly
from `ret`; for each such slot, the operand's support was captured in `%Callk`.
The compiler borrows `ret` once, mutably when any slot is mutable and as
`borrows` otherwise, dereferences every captured support slot through that
access loan, and discards the access loan once so the frame loans splice onto
`ret`. `apply_op` checks every borrow, branch-clear dereference, and splice;
in particular, multiple mutable frame loans are accepted only when their
support branches are disjoint, and the mutable-operand check ensures each
mutably dereferenced captured slot is a leaf. Because frame loans are built
directly from a single intermediate access loan, no path replay is needed.
The captured `retval` placeholder is a valid persistent leaf.
The final binding-set checks ensure that the frame mapping names every slot
exactly once, and `ConstructOp` validates distinctness, lenders, and modes.
Thus the frame node has symbol `m` and realizes shape `m`. Pivoting into it
changes the mutator but does not change its outgoing edges; dropping the
`%Empty` reverse binding is valid because it is a leaf.

**(b) Jump.** The compiler computed `m` from the method name, operand modes,
and return prefix, then constructed an invocation frame of shape `m` with its
`self` slot holding the receiver's mode and target identity. At run time the
jump observes the receiver's immutable symbol `C`. If some object `C` declared
`M` with that signature, the compiler generated `case m.self is C`, and the
jump selects it. Otherwise no case exists and the jump becomes stuck before
any method-body operation. Dispatch copies no receiver and inspects no
captures; either outcome preserves H1–H5 and every binding invariant.

**(c) Return case.** The method return rule cleans up the invocation binding
forest to exactly `ret` and `result`, with the result in the method's return
mode. The `%Returnm.ret` jump therefore has a realization with selector `ret`,
whose target symbol is the fresh `%Callk` generated for this call site. In the
generated case, the initial context annotates `ret` with `%Callk`; borrowing
it as `borrows+mutates` produces `out`, and `swap out at retval with result`
is accepted because `%Callk` has a persistent leaf `retval` of the return
mode. The placeholder drop is valid because `%Unset` has no slots; the output
loan is then discarded. The pivot through `ret` restores the captured
bindings as the caller's forest, and the resumed source environment is exactly
the subset of the old environment represented by those captures. Captured
path hints and symbol annotations are restored; temporary unbound loan
operands are discarded, while named caller loans remain in `ρ`. A captured
hint remains sound across the call: a mutable callee loan can enter the
captured forest only through a mutable return-supported root, whose operand has
no descendant loans and whose rebuilt branch clears every active caller
borrower by H4 and the branch-specific part of H5. Read-only return-supported
roots permit no mutation, and persistent call operands leave the caller forest
altogether. Hence no slot crossed by a restored hint can be changed by the
call. The result is the fresh `retval` binding, so it has no symbol annotation
but does have the declared mode. ∎

### Lemma 5: method bodies and branches preserve correspondence

Each compiled method case is checked from the method frame's initial context,
which is exactly the context produced by a successful `jump m.self` with
selector symbol `C`; its body lowers by the same rules. A match arm is checked
from the `%Match` case context, and its recovery guesses restore exactly the
annotations that were known before the match moved the bindings into the
frame. A top-level term is compiled from the empty context. Consequently every
closed source run reaches either the next target operation boundary with the
state described by its lowering callback, or a generated jump case whose
initial context corresponds to the state at the jump. ∎

### Theorem 1: accepted source compiles to a well-moded continuation program

If `check_source(P)` returns `L`, then `L.program` contains valid, distinct
shapes; unique cases; a well-moded entry from the empty context; and a
well-moded method, match, and return case whenever one is generated.

**Proof.** Declaration construction rejects duplicate object/method/capture
names and non-earlier or non-mutable loan ladders; fresh-symbol generation
prevents collisions with source object names and with earlier generated
symbols. Each method case has a distinct target object `C` for its method
symbol, each match symbol is fresh and each match arm tag is unique, and each
call-site return case has a fresh `%Callk` target. Lemma 1 and Lemma 2 give
valid emitted prefixes; Lemmas 3–4 give the call, return, and branch cases;
the final `check_continuation_program` call in `_compile_program` independently
verifies every shape, case, jump, and entry command. ∎

### Theorem 2: source checker soundness and preservation

For any source program accepted by the checker, every source execution step is
realized by a permitted continuation-calculus step (or finite composite of
such steps), H1–H5 are preserved, no heap primitive precondition
can fail during execution, and no accepted source run can get stuck except at
an explicit source `guess` whose symbol assertion is false or a jump with no
case for the run-time selector symbol.

**Proof.** By Theorem 1 the generated continuation program is accepted by the
continuation loan checker, whose soundness theorem applies. The entry empty
heap and empty mutator forest satisfy H1–H5 vacuously. By Lemma 5,
execution of every source reduction corresponds to execution of the generated
command from the same heap configuration and target context. The only target
operations that can get stuck at run time are `GuessOp` and a missing jump
case. Source `guess` is the only source operation that introduces an
unverified run-time symbol comparison; compiler-generated symbol recovery
guesses are sound by S4 (they recover a previously observed immutable symbol),
and method returns have a generated case at every call site. A method jump can
be missing a case because the receiver may not implement the signature selected
at the call site, and a `match` jump can be missing a case because the source
checker does not require exhaustive matches. Both get stuck before any heap or
binding mutation. Every other target command is statically checked by Lemma 1
and the continuation loan checker, including all composite construction, drop,
call setup, and return-swap steps. Hence all heap preconditions are met, and
the heap and continuation invariants are preserved. ∎

## Conservative restrictions and non-progress

The checker is sound for its accepted language, but it is deliberately
incomplete and has explicit static restrictions:

- **Known symbols are required for shape-dependent operations.** Slot
  selection and `swap` reject an unannotated receiver rather than adding a
  run-time shape guard. Construction, case matching, and explicit `guess` are
  the ways to establish a symbol. Method calls do not require a known receiver
  symbol: the method name, operand modes, and return prefix determine the
  method symbol, and the method jump dispatches on the receiver's run-time
  symbol. A method result remains deliberately unannotated; a caller needs
  `guess` or `match` before shape-dependent capture access or `swap`, but not
  before another method call.
- **Method-signature loans are restricted to `ret`.** Every loan in a method
  signature must borrow directly from the return continuation; lenders such
  as `self` or another parameter are rejected. This keeps method symbols and
  call setup local, but it forbids parameter-to-parameter loans and means a
  persistent call operand cannot carry outstanding loans into the frame.
  Multiple loan slots may include `borrows+mutates`, provided their rebuilt
  support branches are disjoint; a mutable loan operand must still have no
  descendant loans because it is rebuilt by mutably dereferencing a leaf
  captured slot. Because frame loans are direct children of `ret`, an
  unsignatured intermediate loan cannot itself be retained across the call to
  distinguish deeper sibling branches. Temporary unbound loan operands are
  captured for the call and discarded on resumption; named caller loans are
  restored.
- **No static method-implementation checking or match exhaustiveness.** The
  source method name, operand modes, and return prefix determine the method
  symbol, while the receiver's run-time object symbol selects an implementation
  case at the method jump. A wrong method name, arity, mode, or return prefix,
  or a receiver that does not implement the selected signature, therefore
  compiles to a missing case and gets stuck. A missing match arm and a wrong
  explicit guess are also run-time stuck states. A richer type checker that
  reports these statically is future work.
- **No ground values, arithmetic, or general coroutine scheduling.** These are
  deferred to later levels. Returns are persistent-only, and call-local loans
  cannot escape a method return. `demote` exists in the continuation calculus
  but is not a source form; source read-only reborrowing is written explicitly
  as `&...`.

These restrictions are intentional proof boundaries, not hidden assumptions.
A rejected program may have a valid higher-level meaning, but it cannot be
given an unsafe compiled execution by this checker.
