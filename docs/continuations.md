# Continuation Calculus

Status: working draft. The static language, dynamic machine, loan-checker
theorem, and mutation witness are in place.

This document defines the continuation calculus, the intermediate level of
LSLC between the heap model and the lambda calculus. The overall goals are
described in [`../README.md`](../README.md). The low-level model is in
[`heap.md`](heap.md), its recursive clone and drop library is in
[`clone-drop.md`](clone-drop.md), and the high-level language is described in
[`lambda-calculus.md`](lambda-calculus.md). Unless stated otherwise, the
terminology of [`heap.md`](heap.md) is in scope throughout this document,
including concepts such as **mutator**, **slot**, **loan**,
**lending forest**, and **lender**.

## Overview

The continuation calculus is a layer on top of the heap model. It inherits:

- the loan-safety theorems and their preservation proofs;
- the recursive clone and drop algorithms; and
- the property of being cloneable.

It adds:

- an execution model in which jumps are primitive, control flow selects a case
  from a slot of the current mutator, and mutators switch explicitly with
  `pivot`, while `swap` exchanges persistent leaf-slot trees through
  whole-tree `take` and `give`;
- symbols and shapes; and
- a static/dynamic boundary and a loan checker that prevents a class of
  runtime errors.

It omits:

- functions and calls: ordinary functions, returns, and tail calls are not
  forms of this language; the lambda calculus will compile them using jumps to
  explicit return continuations;
- a type-checker.

The loan checker statically prevents loan- and ownership-related errors, as
well as failed heap-operation preconditions and partial execution of composite
operations. The only run-time failures left are wrong guesses and jumps that
find no matching case. In future, these could be prevented using a type
checker.

## Ontology

There are two worlds. Keeping them separate avoids ambiguity about what is
static program structure and what is mutable execution state.

### Static world

The static world exists before execution and does not change.

- A **symbol** is a name such as `%resume`. Symbols label nodes and select
  cases; the calculus assigns them no separate code or message roles.
- A **shape** belongs to a symbol. It declares the symbol's slots, and for
  each slot its mode and its lender slot.
- A **program** consists of shape declarations and top-level cases. A case
  `case τ.s is σ` attaches a command to a mutator symbol τ, the selector slot
  s of shape(τ), and a target symbol σ.
- A **command** is a finite sequence of instructions ending in a jump. It is
  built from node construction, heap primitive operations, slot swaps, pivot
  operations, and jumps.
- A **binding context** records the names, modes, lender names, and optional
  target-symbol annotations available at a program point, together with
  checker-computed cloneability flags. It is used by the loan checker and does
  not exist at run time.

Symbols and shapes are static metadata. They are not heap nodes or pointers.

### Dynamic world

Execution takes place in the heap model.

- The **heap graph** contains the current nodes and edges.
- A **pointer** is an edge in the heap graph. Its mode is its edge label.
- The **mutator** is the heap node currently executing. It has a control
  state and no symbol. At an operation boundary, its outgoing edges are the
  **bindings** named by the binding context and form a lending forest Fₘ.
- A **node** is a heap node other than the mutator. It has a symbol, and its
  outgoing edges match that symbol's shape.

### Summary

| Static concept | Dynamic counterpart |
|:---|:---|
| symbol τ | node symbol τ |
| shape(τ) | modes and lenders of a node's edges |
| slot name s | an edge in the node's lending forest |
| symbol annotation @ τ | target node's symbol |
| program and command | current control state |
| binding context Δ | named edges of the mutator's lending forest Fₘ |

No runtime lookup requires a type checker. If no matching `case τ.s is σ`
exists, execution is stuck. The heap invariants still hold in a stuck state.

## Static language

### Symbols and shapes

A shape declaration has the concrete form

    shape %resume {
        cont   : mutates [cloneable];
        part   : borrows from cont;
        shared : shares;
    }

Each symbol has at most one shape, and its slot names are distinct. In this
example the slots are `cont`, `part`, and `shared`.

Each slot has a mode; a slot is **persistent** exactly when its mode is
`mutates` or `shares`, otherwise it is a loan.

Every loan slot has an explicit lender, and persistent slots do not. The
clause `from cont` makes `cont` the lender of `part`. The lender must be an
earlier slot in the declaration's listed order. The shape must also satisfy
the static part of H4: every indirect lender of a `borrows+mutates` slot has
mode `mutates` or `borrows+mutates`.

Each slot has an optional `[cloneable]` marker. A slot is **cloneable**
when it has this marker or its mode is `shares` or `borrows+shares`; the
`[cloneable]` marker is unnecessary for shared slots. A shape is cloneable when
it has no `borrows+mutates` slot and every `mutates` slot is a cloneable slot.

A cloneable slot promises that its target node is cloneable. Cloneability is
defined dynamically below; the targets of other slots are not statically known
to be cloneable.

### Bindings

A **binding forest** is a finite lending forest Δ of names, each with a mode,
an optional lender name, an optional symbol annotation `@ τ`, and a
checker-computed `[cloneable]` flag. For example:

    Δ = r : mutates @ %Branch [cloneable],
        x : borrows from r @ %Branch [cloneable],
        y : shares @ %Leaf [cloneable],
        z : borrows from y @ %Leaf [cloneable]

A binding annotated `@ τ` asserts that its target node has symbol τ; without
an annotation the symbol is unknown.

As in a shape:

- Loan names always have a lender, and persistent names never do.
- A binding flagged `[cloneable]` asserts that its target node is cloneable.
  Bindings of mode `shares` or `borrows+shares` are always flagged.
- Every indirect lender of a `borrows+mutates` name has mode `mutates` or
  `borrows+mutates`.

A name is a **leaf** of Δ if it is not the lender of another name. It is
**mutably clear** if no `borrows+mutates` name is an indirect borrower,
equivalently if it has no `borrows+mutates` borrower in Δ.

The checker uses only these finite contexts, static shapes, symbol annotations,
and cloneability flags.

### Realization

A binding forest Δ **realizes** shape(τ), written Δ ⊨ τ, when there is a
bijection π from the slots of shape(τ) to the names in Δ such that:

- π(s) has the mode declared for slot s;
- if slot s is a loan with declared lender p, π(s) has lender π(p); and
- every cloneable slot s maps to a flagged binding π(s).

The bijection π is part of the realization; write Δ ⊨_π τ when it is
needed. Symbol annotations in Δ are ignored by this relation. The realization
is chosen by the static judgement and is not inferred at run time. A selected
case uses the identity realization, in which slot t is named `t`.

### Programs and cases

Cases are top-level declarations. Each case has the form `case τ.s is σ`, e.g.

    case %resume.cont is %RETURN {
        command
    }

At most one case has each triple `(τ, s, σ)`, and the dotted symbol must have
a shape containing the named selector slot.

### Commands

The concrete command grammar is deliberately small:

    command ::=
      | let x = τ { s₁ = y₁; …; sₙ = yₙ }; command
      | let x = e; command
      | op; command
      | jump τ.s

    e  ::= borrow L from y
         | copy y
         | deref y at s as L
         | clone y
         | swap y at s with z

    op ::= demote y
         | fix y
         | share y
         | guess y is τ
         | pivot y as z is τ
         | discard y
         | drop y

Here L is an explicit loan mode, s is a slot name, τ is a symbol, and x, y,
and z are local names. There are no expressions, conditionals, or recursion in
the primitive syntax.

#### Jumps and guesses

The last instruction of a command is `jump τ.s`. It requires Δ ⊨ τ and
dispatches on the symbol of the slot's target. `guess y is τ` observes an
immutable node symbol without changing the heap, and gets stuck if the symbol
is not τ. These are the only run-time symbol comparisons; all other
preconditions are checked statically.

#### Node construction

`let x = τ { s₁ = y₁; …; sₙ = yₙ }; ...` constructs a node of
symbol τ.
The names yᵢ are existing distinct local bindings, one for every slot sᵢ of
τ. Their modes and lending relations must match the shape of τ. They must also
form a disjoint union of complete trees in the current binding forest: each
persistent slot names a persistent binding, each loan slot names the borrower
of its declared lender, and every indirect borrower of a selected binding is
itself selected. Construction moves those whole trees; it does not copy a
loan separately from its lender.

This is not a record whose fields are evaluated independently. The selected
edges are moved as complete source trees into the fresh node's slot forest.
Construction is one composite heap step built from allocation, a mutable
access loan, whole-tree `give` of each persistent binding, and discard of the
access loan.

For example, if `f` is a `mutates` binding flagged cloneable, `p` is a
`borrows` borrower of `f`, and `s` is a `shares` binding, then

    let c = %resume { cont = f; part = p; shared = s }; …

builds a `%resume` node by moving the whole `f` tree, including `p`, and the
whole `s` tree into the fresh node. Since `%resume` has a cloneable shape, it
yields `c : mutates @ %resume [cloneable]`.

#### Slot swaps

`let x = swap y at s with z; ...` exchanges the tree stored in one persistent
slot of a node with a persistent tree held locally, returning the displaced
tree in the fresh binding x. The receiver y must be a leaf
`borrows+mutates` binding annotated `@ τ`; slot s must be a persistent leaf
slot of shape(τ) with mode μ; and z must be a leaf persistent binding of mode
μ. The complete static conditions and context update are given below.

The swap is atomic at the continuation level. Its heap realization takes the
single-edge tree in slot s from the target node using y and then gives the
single-edge tree rooted at z into the now-vacant slot s using the same y. No
other slot or lending relation moves.

#### Other expressions and ops

Except for `swap`, described above, the expression and operation forms above
denote the corresponding heap primitive from [`heap.md`](heap.md) or library
operation from [`clone-drop.md`](clone-drop.md). Modes are always written
explicitly; none are inferred. For example, `let p = borrow borrows from r`
creates a read-only loan below the leaf binding `r`, `let p₁ = deref p₀ at
left as borrows+mutates` dereferences a mutable loan, and `let c′ = clone c`
invokes the recursive clone library.

The `discard` and `drop` operations are explicit cleanup instructions. `discard`
removes a loan, splicing any loan borrowers onto its lender; `drop` removes a
leaf persistent binding and destroys its target only when uniquely owned. To
discharge a complete tree, a compiler first discards its loan edges and then
drops the persistent binding. Before a jump, it inserts such cleanup for every
binding outside the declared shape.

`pivot y as z is τ` makes the target of y the mutator and gives the old mutator
symbol τ under the new reverse binding z.

## Dynamic machine

### State

A running program consists of:

- the fixed static program Π;
- a heap graph H satisfying H1–H5;
- one mutator m;
- a control state, either a command within a selected case together with the
  mutator annotation and target symbol that selected it, or a stuck control
  state;
- a bijection from the current binding context Δ to the named edges of Eₘ
  matching modes and lenders, with every symbol annotation matching its
  target's symbol and every flagged binding sound as defined below.

At every continuation-level operation boundary, every node has exactly one
outgoing edge per declared slot, with the declared mode and lender. Every
command instruction is indivisible at this level. In particular, node
construction, the heap-library operations, pivots, and jumps are single
continuation-level steps; their realizations as primitive heap operations may
pass through incomplete temporary nodes, but no continuation-level state
observes them. All edges of Eₘ are named at every operation boundary.
At a jump, the binding forest realizes shape(τ) under the realization chosen
by the static judgement. Instructions in the case may then add temporary
bindings. A jump changes control flow and annotations but leaves the mutator
and heap unchanged. A pivot changes the mutator, turns the old mutator into a
node of the specified symbol, and exposes the reverse edge as a fresh binding.

### Cloneability invariant

A node v is **cloneable**, written K(v), when no lending forest Fᵤ with u
reachable from v by zero or more persistent edges contains a `borrows+mutates`
edge. Equivalently:

- Fᵥ contains no `borrows+mutates` edge; and
- every persistent edge in Fᵥ targets a cloneable node.

The recursion is well founded because the heap graph is finite and acyclic.
Thus K(v) is precisely the clone precondition of
[`clone-drop.md`](clone-drop.md): it forbids an outstanding mutable loan
anywhere in the mutable region that recursive cloning would copy and along
any supporting persistent path that crosses a `shares` boundary.

The continuation machine maintains three cloneability invariants at command
boundaries:

1. **(I1) Shared values are cloneable.** Every shared node (reachable from a
   mutator by a persistent path containing a `shares` edge) satisfies K.
2. **(I2) Cloneable slots target cloneable nodes.** For every node, the target
   of each cloneable slot of its symbol satisfies K.
3. **(I3) Flagged bindings are sound.** Every binding in Δ flagged cloneable
   targets a node satisfying K.

Initial machine states are assumed to satisfy these invariants. The loan
checker preserves them.

### Computation steps

Every command instruction is atomic at this level. Node construction moves the
selected complete trees into a fresh node as described above, and swap
exchanges two leaf persistent trees as described below.

Every primitive expression or operation other than construction, clone, drop,
swap, guess, pivot, and jump performs its corresponding heap operation in
[`heap.md`](heap.md). The checker verifies its source-side and target-node
preconditions, so none can fail once execution reaches it.

`clone` and `drop` execute the algorithms of
[`clone-drop.md`](clone-drop.md). Clone requires a flagged leaf `borrows`
binding, and K ensures that all its dereferences are permitted. Drop requires
a leaf persistent binding of mode `mutates` or `shares`, removes that binding,
and reclaims its target only when no other persistent owner remains. Neither
can fail partway through.

`guess y is τ` observes the symbol of y's target. If it is τ, execution
continues and binding y is annotated `@ τ`; otherwise execution becomes stuck.
The heap is unchanged either way. Pivot and jump are specified below.

### Slot swaps

Let m be the current mutator, y a leaf `borrows+mutates` binding annotated
`@ τ` targeting u, s a persistent leaf slot of shape(τ) with mode μ, and z a
leaf persistent binding of mode μ in Fₘ. The instruction
`let x = swap y at s with z` performs one composite step:

1. Use `take` with y to remove the edge in slot s from Fᵤ and add a fresh
   persistent root x′ with target equal to the old slot target and mode μ in
   Fₘ. Since s is a leaf slot of shape(τ), its tree is this single edge.
2. Use `give` with y to remove z from Fₘ and add a fresh persistent edge with
   target equal to z's old target and mode μ into the now-vacant slot s of
   Fᵤ. Since z is a leaf, its tree is this single edge.

The fresh local binding x denotes x′; z is gone from Δ. The binding y is
unchanged and remains a leaf. The target nodes and their outgoing slots are
unchanged, as are all other slots of u. Both exchanged edges have mode μ, so
the reference count of each target is unchanged. Since `take` and `give`
preserve H1–H5, their composition does too, and no continuation-level state
observes the transiently vacant slot s.

### Pivot

Let m be the current mutator and let y be a leaf persistent `mutates` binding
annotated `@ σ`, targeting a node u. The instruction `pivot y as z is τ`
assigns τ to m, applies the heap pivot primitive to y, and exposes the reverse
edge z : u → m as a fresh leaf persistent binding. Thus u becomes the mutator.
Its existing outgoing lending forest matches shape(σ) and becomes bindings
named by the slots of shape(σ), while m's remaining lending forest realizes
shape(τ) and becomes the slot forest of m as a node of symbol τ. The name z is
fresh and is not used by shape(σ), so z can itself be used for a reverse pivot.

For example, suppose `shape %Frame` has one slot `local : mutates`, and
`shape %Saved` has one slot `state : mutates`. If the current context has a
persistent binding `v : mutates` and a leaf persistent binding
`y : mutates @ %Saved` targeting u, then the singleton lending forest {v}
realizes shape(`%Frame`) and

    pivot y as saved is %Frame;

is accepted. It makes u the mutator, exposes u's `state` slot as
`state`, and adds `saved : mutates @ %Frame` pointing to the old mutator,
whose `local` slot is the old binding `v`. Executing

    pivot saved as old is %Saved;

reverses the operation: the old mutator becomes the mutator again, its `local`
slot becomes `local`, and `old : mutates @ %Saved` points to u.

### Jumps

`jump τ.s` is the only control-flow instruction. It requires shape(τ) to exist
and s to be a slot of shape(τ), and the current binding forest to realize
shape(τ) under a chosen realization π, written Δ ⊨_π τ. The jump supplies
τ as the annotation of the mutator. This annotation is control metadata, not
a node-symbol assignment. Slot s is the **selector slot**; its binding is
π(s), whose target is the **retained operand**, with symbol σ. The mode and
lender of the retained operand are the declared mode and lender of slot s in
shape(τ). In particular, the retained operand can be a loan supported by
another slot of shape(τ) without any ambiguity about its support path.

A node's symbol is immutable metadata. Dispatch observes σ before
making any control change. This observation creates no edges and changes no
reference count; it is not a heap read of the retained operand's contents
and does not require the selector binding to be a leaf or mutably clear. The
jump selects the unique matching top-level case `case τ.s is σ`. If no
matching case exists, execution enters a stuck state with no heap or binding
change.

On success, the same mutator and binding forest continue in the selected
case. For each slot t of shape(τ), the edge of π(t) is named `t` in the
selected case. The selector binding `s` is annotated `@ σ`, because the
realization and matching case identify s; every other initial binding has no
symbol annotation. Dispatch has observed σ, so this annotation is sound and
the case needs no initial guess to inspect the retained operand's shape. Any
node reached later by dereference remains unannotated unless its symbol is
given by a further case or a `guess`, since shape declarations do not record
target symbols.

No node is cloned, no node is replaced, and the retained operand's slot,
mode, lender, and target identity are unchanged. In particular, mutations
through the retained operand affect the original node. When the retained
operand is an object or callable value, its capture slots are not unpacked
into Δ but remain slots of that node, reachable through ordinary dereferences
of the annotated `s`. Because a jump never returns to the old command,
returning behaviour is represented by an explicit continuation node among
the slots of shape(τ).

## Loan checker

The loan checker is a static analysis of the commands in a program. It checks
modes, lender links, leaf access in the current binding forest, affine use,
cloneability flags, and known target symbols. Using symbol annotations and
shapes, it discharges every target-node shape check. It does not inspect data
types or prove that every jump finds a matching case.

### Goals

For every program accepted by the loan checker:

1. Every instruction satisfies its source-side, target-shape, and cloneability
   preconditions statically. Only the symbol comparison in `guess` and the
   case match in a jump are decided at run time. No composite instruction
   begins with an unmet precondition and none fails partway through.
2. At every operation boundary, the current binding context describes exactly
   the edges of Fₘ with matching modes and lenders; every symbol
   annotation is correct; every node matches its symbol's shape; and at every
   jump the binding forest realizes the jump symbol's shape under the chosen
   realization. Immediately after a pivot it describes the edges of the new
   mutator.
3. There is no implicit duplication or cleanup of affine pointers. Every loan
   remains represented in a lending forest, is explicitly discarded, is
   explicitly copied when non-affine, or moves as part of a whole tree. A jump
   is permitted only when the current bindings realize its declared shape;
   every other binding has already been consumed, explicitly discarded, or
   explicitly dropped. In a stuck state, outstanding bindings remain visible
   in the heap rather than being silently discharged.
4. Every completed primitive step preserves H1–H5, and every operation
   boundary preserves shape correspondence, sound annotations and flags, and
   the three cloneability invariants. In particular, clone never fails a
   precondition once started, and `fix` never makes a non-cloneable value
   shared.
5. Execution may get stuck only because `guess` observes a different symbol
   from the one guessed, or because a jump finds no matching case. It never
   attempts an operation whose binding-context precondition is false, never
   partially executes a composite instruction, and never breaks a heap
   invariant.

The checker is conservative and need not accept every safe program. It does
not infer unknown symbols; they become known through construction, through an
operation that copies a known target symbol, through selection of a case, or
through an explicit guess. For the purposes of the checker, the static meaning
of a symbol is its shape.

### Static judgement

The central judgement is

    Δ ⊢ command

meaning that `command` is accepted from the binding forest Δ. A program is
well-moded when no two cases have the same `(τ, s, σ)` triple and every case
is accepted from its initial context.

For `case τ.s is σ`, the initial context contains one binding named by each
slot t of shape(τ). Binding t has the slot's declared mode and lender and is
annotated `@ σ` exactly when t = s, so the case uses the identity realization.
It is flagged exactly when slot t is cloneable or the binding of its declared
lender is flagged; lender-first declaration order makes this rule well founded.
Every name introduced by a rule must be fresh. Write flag(y) and sym(y) for
the flag and optional symbol annotation on binding y.

The judgement is syntax-directed. After each nonterminal statement, the rest of
the command is checked in the updated Δ. The rules are:

- **Construction.** The selected bindings must satisfy the node-construction
  rule above, and every cloneable slot of τ must name a flagged binding.
  Remove them and add a fresh binding `x : mutates @ τ`, flagged exactly when
  shape(τ) is cloneable.
- **Borrow.** `let x = borrow L from y` requires y to be a leaf persistent
  binding or a leaf loan, and the modes of y and L must be permitted by the
  heap borrowing or reborrowing rule. Add a fresh leaf borrower `x : L` of y,
  with `flag(x) = flag(y)` and `sym(x) = sym(y)`.
- **Copy.** `let x = copy y` requires y to be a leaf `borrows` or
  `borrows+shares` loan. Add a leaf co-borrower x with y's mode and lender,
  with `flag(x) = flag(y)` and `sym(x) = sym(y)`. The source y remains a leaf.
- **Dereference.** `let x = deref y at s as L` requires y to be a loan
  annotated `@ τ`, and shape(τ) to have slot s. The modes of y and s and their
  mutably-clear or leaf conditions must satisfy the heap dereference rule for
  L. Add a borrower `x : L` of y with no symbol annotation, flagged when
  flag(y) holds, slot s is cloneable, or L is `borrows+shares`. The slot case
  uses invariant I2: a cloneable slot targets a cloneable node.
- **Swap.** `let x = swap y at s with z` requires y to be a leaf
  `borrows+mutates` binding annotated `@ τ`, and s to be a persistent leaf
  slot of shape(τ), with mode μ. It also requires z to be a leaf persistent
  binding of mode μ. If slot s is cloneable or y is flagged cloneable, z must
  be flagged cloneable. Remove z and add a fresh binding `x : μ` with no
  symbol annotation, flagged exactly when slot s is cloneable or y is flagged
  cloneable. Binding y is unchanged.
- **Demotion, fix, and share.** Each requires the corresponding heap
  primitive's precondition and makes the same change to y, preserving y's
  flag and symbol annotation. In addition, `fix y` requires y to be flagged
  cloneable.
- **Discard.** `discard y` requires a loan binding. Remove y, splice its
  borrowers onto its lender, and keep their flags and symbol annotations. It
  does not apply to a `shares` pointer.
- **Drop and clone.** `drop y` requires a leaf persistent binding of mode
  `mutates` or `shares` and removes it. `let x = clone y` requires a leaf
  `borrows` loan flagged cloneable; it adds a fresh flagged binding
  `x : mutates` with `sym(x) = sym(y)` and leaves y unchanged.
- **Guess.** `guess y is τ` requires sym(y) to be absent and adds `@ τ`
  without changing y's mode, lender, or flag. No other condition is needed
  because observing a symbol is not a heap access.
- **Pivot.** `pivot y as z is τ` requires y to be a leaf persistent `mutates`
  binding annotated `@ σ`, with shape(σ) and shape(τ) both existing, and z to
  be fresh and distinct from every slot name of shape(σ). Let Γ = Δ\{y};
  there must be a realization π with Γ ⊨_π τ. The new context contains
  bindings named by the slots of shape(σ), with their declared modes and
  lenders and no symbol annotations, flagged by the same lender-first rule as
  case entry, together with the fresh persistent binding `z : mutates @ τ`,
  flagged exactly when shape(τ) is cloneable.
- **Jump.** `jump τ.s` requires s to be a slot of shape(τ) and
  Δ ⊨_π τ for some π. It is terminal. On observing the target symbol σ of
  binding π(s), it enters `case τ.s is σ` in its initial context; if there
  is no such case, execution is stuck.

### Soundness proof

Let the **context invariant** say that Δ maps bijectively to Eₘ preserving
modes and lenders; let the **shape invariant** say that every node has exactly
the slots of its symbol; and let the **symbol invariant** say that every
annotated binding targets a node of its annotated symbol.

**Theorem (Loan-checker soundness).** Let Π be a well-moded program. Start at
an operation boundary satisfying H1–H5, the context, shape, and symbol
invariants, and I1–I3. Then every later boundary satisfies the same
invariants, every executed instruction meets its heap preconditions, and
execution can get stuck only at a wrong `guess` or a missing jump case.

**Proof.** We argue by induction on executed instructions. First we record a
consequence of H1–H5.

**Lemma (cloneability propagation).** If K(u) and there is a persistent path
from u to v, then K(v). In particular, if K(u) and f ∈ Fᵤ, then K(tgt(f)).

*Proof.* The first claim follows directly from the definition of K, because
every persistent node reachable from v is also persistent-reachable from u.
For f ∈ Fᵤ, use f itself when f is persistent, or H3's supporting persistent
path from u to tgt(f) when f is a loan. ∎

**Invariant I1.** Only `fix` can make a previously mutable node shared.
`share` upgrades a `borrows+shares` loan whose target H3 already makes shared.
Construction and clone move or duplicate `shares` edges to already shared
targets, swap replaces one persistent slot by another edge of the same mode,
`drop` never makes a node shared, and `pivot` only reverses a `mutates` edge.
For `fix y`, the rule requires flag(y), so I3 gives K(v). The propagation lemma
then gives K for every node persistent-reachable from v, which is exactly the
set newly reached through the new `shares` edge. Thus every shared node
satisfies K.

**Invariant I2.** Construction gives every cloneable slot of τ a flagged
binding, so I3 gives K for each such target. Clone preserves slot structure
and K on every copied node. A cloneable slot targeting an unchanged node
already satisfied K by I2, and one targeting a copied node satisfies K by
item 5 of the Clone Correspondence Lemma. Swap changes only slot s of the
target node u. If s is cloneable, the rule requires z to be flagged, so I3
gives K for the slot's new target; otherwise I2 imposes no condition on that
slot. No other outgoing edge changes. At a pivot, the old mutator becomes a
node whose forest realizes shape(τ). Before the pivot, every cloneable slot of
τ therefore maps to a flagged binding, so I3 gave K for its target. The new
mutator's edges already satisfied I2 when it was a node of symbol σ. Thus I2
holds.

**Invariant I3.** Borrow, copy, demote, fix, share, discard, drop, and guess
preserve the targets of flagged bindings, remove their binding, or copy an
existing flag, so their obligations follow directly from I3 before the step.
For `deref`, flag(y) gives K for y's target and hence, by H3 and propagation,
for slot s's target; a cloneable slot s gives the same conclusion directly by
I2; and if L is `borrows+shares`, that target is shared and I1 gives K.
Construction flags its fresh binding only for a cloneable shape: then
there is no `borrows+mutates` slot, every `mutates` slot has a flagged source
binding and hence a K target, and every `shares` slot has a shared target
satisfying K by I1. Thus the fresh node is K. Clone requires a flagged source,
so K(v) holds; item 5 of the Clone Correspondence Lemma gives K for the fresh
copy. Swap removes z and adds x while leaving y unchanged. If y is flagged,
the rule requires z to be flagged, so I3 gives K for the replacement target;
the other persistent targets of u already satisfied K by propagation from the
old K(u), and therefore K(u) survives the swap and y's flag stays sound. If x
is flagged, then either s is a cloneable slot, in which case I2 gave K for the
displaced target before the step, or y is flagged, in which case K(u) gives K
for that displaced target by propagation along persistent slot s. Thus x's
flag is sound too.

At a jump, the pre-jump realization maps every cloneable slot of τ to a
flagged binding, so I3 gives K for its target. For a context flag inherited
from a lender, induction on lender-first order and H3 propagation give K for
the borrower's target. At a pivot, the slot-name bindings from shape(σ)
follow the same argument, with I2 supplying K for the targets of cloneable
slots of the former node u. The reverse binding z is flagged only when
shape(τ) is cloneable. Then there is no `borrows+mutates` slot, every
`mutates` slot is cloneable, and every `shares` slot targets a shared node;
before the pivot, Γ ⊨ τ maps each cloneable slot to a flagged binding, so I3
gave K for its target. Hence the new node m satisfies K and z is sound.
`drop` removes its binding; any internal relabelling when it removes the last
share owner stays inside the composite operation and never enters Δ. Thus
every flagged binding remains sound.

**Symbol and correspondence invariants.** Construction annotates its fresh
binding with τ, borrow and copy copy the source annotation, dereference adds
none, and demote, fix, and share retain it. Clone copies the source symbol and
carries its annotation to the fresh binding. Discard and drop preserve or
remove annotations with their bindings; swap removes z and adds x without an
annotation while leaving y's annotation intact; guess succeeds only after
observing τ. A jump annotates its selector with the observed symbol and
discards all other annotations. At a pivot, y's annotation confirms u's
symbol σ before u becomes mutator, while the old mutator receives τ and its
reverse binding `@ τ`; other annotations are discarded.

Each static rule updates Δ exactly as its heap operation updates Eₘ, so
context correspondence is preserved. Construction and clone create fresh
nodes with their declared slot modes and lenders; `pivot` makes the old
mutator a node whose remaining edges realize shape(τ), and makes u a mutator
whose edges already match shape(σ). Swap replaces the target of one persistent
leaf slot by another persistent leaf edge of the same mode, so u keeps its
shape and its lending forest structure. No other instruction changes a node's
outgoing slots. Hence the shape invariant is preserved.

**Heap invariants and failures.** Every primitive operation has a preservation
proof in [`heap.md`](heap.md). Construction composes allocation, a mutable
access loan, whole-tree gives, and discard; its static premise ensures the
give conditions. Clone and drop are the finite compositions in
[`clone-drop.md`](clone-drop.md). Clone's recursive precondition is K, and the
Clone Correspondence Lemma establishes that it completes; drop requires only
a leaf persistent binding. Swap composes a whole-tree take from the target's
persistent leaf slot with a whole-tree give into the resulting vacant slot;
the static premises ensure that both authorising pointers are leaves and that
the given tree is distinct from the authorising loan. Thus no composite
instruction can begin with an unmet precondition or fail partway through. The
static rules check all source-side and target-node preconditions using the
shape and symbol invariants. `guess` and `jump` change no heap edge or
reference count; a failed guess or missing jump case leaves the heap and
context unchanged except that control is stuck. Therefore H1–H5 and all
operation-boundary invariants hold throughout execution. ∎

The theorem is a safety and heap-preservation result; it does not promise
progress.

## Witness: in-place update of a large tree

Modes and loans are useful only if they allow mutation without copying a
potentially large value. The following witness shows that they do.

For this example only, allow a node to carry optional ground data in addition
to its symbol. Ground data are not pointers and carry no modes. Let `%Leaf`
nodes carry a ground integer, while `%Branch` nodes carry none. Add two
ground-data operations: `let n = read p` requires a leaf loan annotated
`@ %Leaf` and reads its ground integer; `write p := e` requires a leaf
`borrows+mutates` loan annotated `@ %Leaf` and updates it. Neither operation
changes the node's symbol or slot forest, and the loan checker checks only the
symbol annotation and ignores the ground component itself. The result n is a
ground value, not a binding in Δ. These extensions do not change any heap rule
and, once the checker accepts them, these operations cannot fail at run time.

Define the tree, run-time path, and control-flow symbols with shapes:

    shape %Branch {
        left  : mutates;
        right : mutates;
    }

    shape %Leaf { }

    shape %LEFT  { tail : mutates; }
    shape %RIGHT { tail : mutates; }
    shape %NIL   { }

    shape %Walk {
        tree   : mutates;
        focus  : borrows+mutates from tree;
        path   : mutates;
        cursor : borrows from path;
        cont   : mutates;
    }

    shape %Done {
        tree : mutates;
        path : mutates;
        cont : mutates;
    }

The symbols `%Walk` and `%Done` are control-flow symbols: they name shapes
used to organise jumps, and no heap node need be allocated with either
symbol. A `%LEFT` or `%RIGHT` node has a `mutates` slot `tail`, and `%NIL`
ends the path list. The path is ordinary run-time data and can be built by
node construction. For example:

    let end = %NIL { };
    let p₁ = %LEFT { tail = end };
    let p = %RIGHT { tail = p₁ };

Suppose the mutator owns a large binary tree through a persistent `mutates`
binding `r` targeting the tree's root node, owns the path through the
persistent `mutates` binding `p`, and holds a continuation in `k`. The tree
may contain arbitrarily many nodes in subtrees not on the chosen path, and
the path may have any run-time length. Start the walk with two loans and a
dispatch on the first path node:

    let focus = borrow borrows+mutates from r;
    let cursor = borrow borrows from p;
    jump %Walk.cursor;

Here Δ realizes shape(`%Walk`) by mapping its `tree`, `path`, and `cont`
slots to `r`, `p`, and `k`, and its `focus` and `cursor` slots to the new
bindings of the same names. The jump observes the symbol of the first path
node and selects one of the following cases, annotating `cursor` with that
symbol. Every other initial binding is unannotated, so the tree symbol is
established explicitly in each case:

    case %Walk.cursor is %LEFT {
        guess focus is %Branch;
        let focus′ = deref focus at left as borrows+mutates;
        discard focus;
        let cursor′ = deref cursor at tail as borrows;
        discard cursor;
        jump %Walk.cursor;
    }

    case %Walk.cursor is %RIGHT {
        guess focus is %Branch;
        let focus′ = deref focus at right as borrows+mutates;
        discard focus;
        let cursor′ = deref cursor at tail as borrows;
        discard cursor;
        jump %Walk.cursor;
    }

    case %Walk.cursor is %NIL {
        guess focus is %Leaf;
        let n = read focus;
        write focus := n + 1;
        discard focus;
        discard cursor;
        jump %Done.cont;
    }

In a direction case, the guess establishes the shape needed to dereference
the current tree node. Dereferencing `focus` along the selected tree slot
produces `focus′`; discarding `focus` splices that new mutable loan directly
onto `tree`. Likewise, dereferencing `cursor` at `tail` advances the path
cursor, and discarding `cursor` splices the new read-only loan directly onto
`path`. The final jump re-enters `%Walk` with a non-identity realization that
maps the new loans to the `focus` and `cursor` slots, so the same cases handle
paths of arbitrary run-time length.

At `%NIL`, the guess verifies that the path reaches a leaf. The read and write
update the ground integer in the existing `%Leaf` node. Discarding both loans
restores `tree` and `path` as leaves; the context then realizes shape(`%Done`),
and `jump %Done.cont` dispatches on the continuation's symbol, handing the
tree, path, and continuation to the surrounding program's matching case.

Each iteration performs O(1) pointer operations and uses at most three live
loan pointers during its two successive dereferences. The tree and path are
not copied, the subtrees off the path are never traversed, and no stack of
upward tree pointers is saved. A path that attempts to descend through a leaf,
or to stop at a branch, causes the corresponding guess to get stuck before the
heap changes. This is the intended shnam pattern: unique ownership of the tree
root permits temporary mutable loans down a path chosen at run time, while
the rest of the potentially very large tree remains in place.

## Open issues

- Decide whether symbol inspection for `guess` and dispatch, and
  symbol assignment during `pivot`, should be recorded as heap metadata
  axioms.
- Decide how ground data and data types should be presented at this level;
  they are used only as an illustrative extension in the witness.
- Settle the lambda-calculus lowering of method calls and returns through
  node construction, explicit return-continuation slots, and jumps.

## Deferred features

The following are deliberately outside the first version:

- capturing a bare loan whose persistent support stays outside the object;
  whole lending trees can be captured as node slots;
- multiple simultaneous mutators, and coroutine/generator scheduling built on
  `pivot`;
- ground data types and higher-level symbol generation for lambda-calculus
  method frames and object values;
- exceptions, general ground values, and higher-level data types.
