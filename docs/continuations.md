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

The continuation calculus is a layer on top of the heap model. It uses:

- the loan-safety theorems and their preservation proofs;
- the recursive drop algorithm; and
- the heap primitives that a higher-level language may use to implement
  cloning and other operations.

The recursive clone algorithm remains a reusable heap-library specification,
but this calculus has no built-in clone operation. Cloning is left to
programs or language features above this level, such as a `Clone` trait.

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
  target-symbol and branch annotations available at a program point. It is
  used by the loan checker and does not exist at run time.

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
| branch annotation | first persistent step beyond a loan's lender |
| program and command | current control state |
| binding context Δ | named edges of the mutator's lending forest Fₘ |

No runtime lookup requires a type checker. If no matching `case τ.s is σ`
exists, execution is stuck. The heap invariants still hold in a stuck state.

## Static language

### Symbols and shapes

A shape declaration has the concrete form

    shape %resume {
        *cont;
        &part from cont;
        $shared;
    }

Each symbol has at most one shape, and its slot names are distinct. In this
example the slots are `cont`, `part`, and `shared`. The slot prefixes denote
the five modes (`*` mutates, `$` shares, `&` borrows, `&*` borrows+mutates,
and `&$` borrows+shares).

Each slot has a mode; a slot is **persistent** exactly when its mode is
`mutates` or `shares`, otherwise it is a loan.

Every loan slot has an explicit lender, and persistent slots do not. The
clause `from cont` makes `cont` the lender of `part`. The lender must be an
earlier slot in the declaration's listed order. The shape must also satisfy
the static part of H4: every indirect lender of a `borrows+mutates` slot has
mode `mutates` or `borrows+mutates`.

### Bindings

A **binding forest** is a finite lending forest Δ of names, each with a mode,
an optional lender name, an optional branch annotation, and an optional symbol
annotation `@ τ`. For example:

    Δ = *r @ %Branch,
        &p from r.self @ %Branch,
        &x from p.left @ %Leaf,
        $s @ %Leaf,
        &z from s.self @ %Leaf

In this binding-context notation, `p.left` means that the lender is `p` and
the branch annotation is the slot `left`; `p.self` means that the loan targets
the same node as `p`; and `p.?` denotes an unknown branch. The lender itself is
still `p` in each case; the suffix displays the branch annotation. Persistent
bindings carry no branch suffix. This is display shorthand for the static
context, not additional concrete-command syntax.

Assume the node targeted by `r` and `p` is a `%Branch` with a `left` slot
leading to a `%Leaf`. Then `p` targets the same node as `r`, so it is written
`from r.self`; `x` is reached from `p` through the `left` slot, so it is
written `from p.left`; and `z` targets the same node as `s`, so it is written
`from s.self`.

A binding annotated `@ τ` asserts that its target node has symbol τ; without
an annotation the symbol is unknown.

As in a shape:

- Loan names always have a lender, and persistent names never do.
- Every indirect lender of a `borrows+mutates` name has mode `mutates` or
  `borrows+mutates`.

The branch annotation of a loan name is either `self`, meaning that it targets
the same node as its lender, or the name of a slot of its lender's target. It
is the first persistent step from the lender's target towards the loan's
target, as defined by H3 in [`heap.md`](heap.md). A shape declaration cannot
name this slot in general, because it does not record the target symbol of the
lender. Accordingly, a binding obtained directly from a shape has an **unknown**
branch annotation, written `from p.?` for a lender named `p`; operations that
create or copy loans record the branch when it is known. An unknown branch is
never assumed to be disjoint from a chosen slot.

Only the first step is stored in a binding. Deeper disjoint paths are resolved
by retaining the relevant intermediate loan bindings: each intermediate loan
records how its own target is reached from its lender, so it distinguishes the
branches below that target. Discarding the intermediate loan splices its
borrowers upwards and deliberately loses that extra resolution.

A name is a **leaf** of Δ if it is not the lender of another name. It is
**mutably clear** if no `borrows+mutates` name is an indirect borrower,
equivalently if it has no `borrows+mutates` borrower in Δ. For a slot s of the
target of a loan name p, p is **s-clear** if no borrower of p lies below
branch s or targets the whole same node as p, and **s-mutably-clear** if no
`borrows+mutates` borrower does so. The resolved branch of an indirect
borrower is the first non-`self` branch annotation on its lender chain below p;
an unknown annotation on that prefix makes the side condition fail
conservatively.

The checker uses only these finite contexts, static shapes, symbol annotations,
and branch annotations.

### Realization

A binding forest Δ **realizes** shape(τ), written Δ ⊨ τ, when there is a
bijection π from the slots of shape(τ) to the names in Δ such that:

- π(s) has the mode declared for slot s;
- if slot s is a loan with declared lender p, π(s) has lender π(p).

The bijection π is part of the realization; write Δ ⊨_π τ when it is
needed. Symbol and branch annotations in Δ are ignored by this relation. The
realization is chosen by the static judgement and is not inferred at run time.
A selected case uses the identity realization, in which slot t is named `t`.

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

    e  ::= &y | &*y | &$y
         | &y.s | &*y.s | &$y.s
         | copy y
         | swap y at s with z

    op ::= demote y
         | fix y
         | $y
         | guess y is τ
         | pivot y as z is τ
         | discard y
         | drop y

Here the `&` prefixes select `borrows`, `borrows+mutates`, and
`borrows+shares`; a trailing `.s` selects slot s by dereferencing y, while
`&y` borrows y itself. Also, s is a slot name, τ is a symbol, and x, y, and z
are local names. There are no expressions, conditionals, or recursion in the
primitive syntax.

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

For example, if `f` is a `mutates` binding, `p` is a `borrows` borrower of
`f`, and `s` is a `shares` binding, then

    let c = %resume { cont = f; part = p; shared = s }; …

builds a `%resume` node by moving the whole `f` tree, including `p`, and the
whole `s` tree into the fresh node, yielding
`*c @ %resume`.

#### Slot swaps

`let x = swap y at s with z; ...` exchanges the tree stored in one persistent
slot of a node with a persistent tree held locally, returning the displaced
tree in the fresh binding x. The receiver y must be an s-clear
`borrows+mutates` binding annotated `@ τ`; slot s must be a persistent leaf
slot of shape(τ) with mode μ; and z must be a leaf persistent binding of mode
μ. The complete static conditions and context update are given below.

The swap is atomic at the continuation level. Its heap realization takes the
single-edge tree in slot s from the target node using the s-clear pointer y
and then gives the single-edge tree rooted at z into the now-vacant slot s
using the same y. No other slot or lending relation moves, and loans of y in
other branches remain attached to y.

#### Other expressions and ops

Except for `swap`, described above, the expression and operation forms above
denote the corresponding heap primitive from [`heap.md`](heap.md). Modes are
always written explicitly; none are inferred. For example,
`let p = &r` creates a read-only loan below the leaf binding `r`, and
`let p₁ = &*p₀.left` dereferences a mutable loan.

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
  matching modes, lenders, and known branch labels, with every symbol
  annotation matching its target's symbol.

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

### Computation steps

Every command instruction is atomic at this level. Node construction moves the
selected complete trees into a fresh node as described above, and swap
exchanges two leaf persistent trees as described below.

Every primitive expression or operation other than construction, drop, swap,
guess, pivot, and jump performs its corresponding heap operation in
[`heap.md`](heap.md). The checker verifies its source-side and target-node
preconditions, so none can fail once execution reaches it.

`drop` executes the recursive drop algorithm of
[`clone-drop.md`](clone-drop.md). It requires a leaf persistent binding of
mode `mutates` or `shares`, removes that binding, and reclaims its target only
when no other persistent owner remains. It cannot fail partway through.

`guess y is τ` observes the symbol of y's target. If it is τ, execution
continues and binding y is annotated `@ τ`; otherwise execution becomes stuck.
The heap is unchanged either way. Pivot and jump are specified below.

### Slot swaps

Let m be the current mutator, y an s-clear `borrows+mutates` binding annotated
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
unchanged and remains s-clear. The target nodes and their outgoing slots are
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

For example, suppose `shape %Frame` has one slot `*local`, and
`shape %Saved` has one slot `*state`. If the current context has a
persistent binding `*v` and a leaf persistent binding `*y @ %Saved` targeting
u, then the singleton lending forest {v}
realizes shape(`%Frame`) and

    pivot y as saved is %Frame;

is accepted. It makes u the mutator, exposes u's `state` slot as
`state`, and adds `*saved @ %Frame` pointing to the old mutator,
whose `local` slot is the old binding `v`. Executing

    pivot saved as old is %Saved;

reverses the operation: the old mutator becomes the mutator again, its `local`
slot becomes `local`, and `*old @ %Saved` points to u.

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

No node is copied or replaced, and the retained operand's slot, mode, lender,
and target identity are unchanged. In particular, mutations through the
retained operand affect the original node. When the retained
operand is an object or callable value, its capture slots are not unpacked
into Δ but remain slots of that node, reachable through ordinary dereferences
of the annotated `s`. Because a jump never returns to the old command,
returning behaviour is represented by an explicit continuation node among
the slots of shape(τ).

## Loan checker

The loan checker is a static analysis of the commands in a program. It checks
modes, lender links, whole-node and branch-specific access in the current
binding forest, affine use, and known target symbols. Using symbol annotations
and shapes, it discharges every target-node shape check. It does not inspect
data types or prove that every jump finds a matching case.

### Goals

For every program accepted by the loan checker:

1. Every instruction satisfies its source-side and target-shape preconditions
   statically. Only the symbol comparison in `guess` and the case match in a
   jump are decided at run time. No composite instruction begins with an
   unmet precondition and none fails partway through.
2. At every operation boundary, the current binding context describes exactly
   the edges of Fₘ with matching modes, lenders, and known branch labels;
   every symbol annotation is correct; every node matches its symbol's shape;
   and at every jump the binding forest realizes the jump symbol's shape under
   the chosen realization. Immediately after a pivot it describes the edges
   of the new mutator.
3. There is no implicit duplication or cleanup of affine pointers. Every loan
   remains represented in a lending forest, is explicitly discarded, is
   explicitly copied when non-affine, or moves as part of a whole tree. A jump
   is permitted only when the current bindings realize its declared shape;
   every other binding has already been consumed, explicitly discarded, or
   explicitly dropped. In a stuck state, outstanding bindings remain visible
   in the heap rather than being silently discharged.
4. Every completed primitive step preserves H1–H5, and every operation
   boundary preserves shape correspondence and sound annotations.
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
Loan bindings obtained from a shape have unknown branch annotations, because
shapes do not record target symbols. Every name introduced by a rule must be
fresh. Write sym(y) for the optional symbol annotation on binding y.

The judgement is syntax-directed. After each nonterminal statement, the rest of
the command is checked in the updated Δ. The rules are:

- **Construction.** The selected bindings must satisfy the node-construction
  rule above. Remove them and add a fresh binding `*x @ τ`.
- **Borrow.** `let x = &y`, `let x = &*y`, or `let x = &$y` requires y to be a
  leaf persistent binding or a leaf loan, and the selected loan mode must be
  permitted from y by the heap borrowing or reborrowing rule. Add a fresh leaf
  borrower x of y with that mode, `sym(x) = sym(y)`, and branch annotation
  `self`.
- **Copy.** `let x = copy y` requires y to be a leaf `borrows` or
  `borrows+shares` loan. Add a leaf co-borrower x with y's mode and lender,
  its branch annotation, and `sym(x) = sym(y)`. The source y remains a leaf.
- **Dereference.** `let x = &y.s`, `let x = &*y.s`, or `let x = &$y.s`
  requires y to be a loan annotated `@ τ`, and shape(τ) to have slot s. The
  first persistent step of the supporting path for slot s is s itself when s
  is persistent, and the persistent support root slot when s is a loan.
  Calling that branch b, a read-only dereference requires y to be
  b-mutably-clear and slot s to be mutably clear; a mutable dereference
  requires y to be b-clear and slot s to be a leaf. Add a borrower x of y with
  the selected mode, branch annotation b, and no symbol annotation.
- **Swap.** `let x = swap y at s with z` requires y to be an s-clear
  `borrows+mutates` binding annotated `@ τ`, and s to be a persistent leaf
  slot of shape(τ), with mode μ. It also requires z to be a leaf persistent
  binding of mode μ. Remove z and add a fresh binding x of mode μ with no
  symbol or branch annotation. Binding y is unchanged.
- **Demotion, fix, and `$`.** Each requires the corresponding heap
  primitive's precondition and makes the same change to y, preserving y's
  symbol annotation. Demotion preserves a loan's branch annotation; fix and
  `$` make the binding persistent and therefore remove its branch annotation.
- **Discard.** `discard y` requires a loan binding. Remove y, splice its
  borrowers onto its lender, and keep their symbol annotations. A spliced
  borrower's branch becomes y's branch when y's branch is not `self`; when it
  is `self`, the borrower's branch is unchanged. It does not apply to a
  `shares` pointer.
- **Drop.** `drop y` requires a leaf persistent binding of mode `mutates` or
  `shares` and removes it.
- **Guess.** `guess y is τ` requires sym(y) to be absent and adds `@ τ`
  without changing y's mode, lender, or branch annotation. No other condition
  is needed because observing a symbol is not a heap access.
- **Pivot.** `pivot y as z is τ` requires y to be a leaf persistent `mutates`
  binding annotated `@ σ`, with shape(σ) and shape(τ) both existing, and z to
  be fresh and distinct from every slot name of shape(σ). Let Γ = Δ\{y};
  there must be a realization π with Γ ⊨_π τ. The new context contains
  bindings named by the slots of shape(σ), with their declared modes and
  lenders, unknown branch annotations for loans, and no symbol annotations,
  together with the fresh persistent binding `*z @ τ`.
- **Jump.** `jump τ.s` requires s to be a slot of shape(τ) and
  Δ ⊨_π τ for some π. It is terminal. On observing the target symbol σ of
  binding π(s), it enters `case τ.s is σ` in its initial context; if there
  is no such case, execution is stuck.

### Soundness proof

Let the **context invariant** say that Δ maps bijectively to Eₘ preserving
modes, lenders, and every known branch annotation; an unknown branch annotation
places no requirement on the edge. Let the **shape invariant** say that every
node has exactly the slots of its symbol; and let the **symbol invariant** say
that every annotated binding targets a node of its annotated symbol.

**Theorem (Loan-checker soundness).** Let Π be a well-moded program. Start at
an operation boundary satisfying H1–H5, the context, shape, and symbol
invariants. Then every later boundary satisfies the same invariants, every
executed instruction meets its heap preconditions, and execution can get stuck
only at a wrong `guess` or a missing jump case.

**Proof.** We argue by induction on executed instructions.

**Symbol and correspondence invariants.** Construction annotates its fresh
binding with τ, borrow and copy copy the source annotation, dereference adds
none, and demote, fix, and `$` retain it. Discard and drop preserve or
remove annotations with their bindings; swap removes z and adds x without an
annotation while leaving y's annotation intact; guess succeeds only after
observing τ. A jump annotates its selector with the observed symbol and
discards all other annotations. At a pivot, y's annotation confirms u's
symbol σ before u becomes mutator, while the old mutator receives τ and its
reverse binding `@ τ`; other annotations are discarded.

Each static rule updates Δ exactly as its heap operation updates Eₘ,
including known branch annotations: borrow creates `self`, copy inherits its
source branch, dereference records the first persistent branch of its selected
slot, demotion preserves the branch, and discard composes the discarded branch
with each spliced borrower as specified by H3. A binding introduced from a
shape receives an unknown branch, which is a valid conservative annotation.
Thus context correspondence is preserved. Construction creates a fresh node
with its declared slot modes and lenders and moves existing internal lender
and branch structure unchanged; `pivot` makes the old mutator a node whose
remaining edges realize shape(τ), and makes u a mutator whose edges already
match shape(σ). Swap replaces the target of one persistent leaf slot by
another persistent leaf edge of the same mode, so u keeps its shape and its
lending forest structure. No other instruction changes a node's outgoing
slots. Hence the shape invariant is preserved.

**Heap invariants and failures.** Every primitive operation has a preservation
proof in [`heap.md`](heap.md). Construction composes allocation, a mutable
access loan, whole-tree gives, and discard; its static premise ensures the
give conditions. Drop is the finite composition in
[`clone-drop.md`](clone-drop.md); it requires only a leaf persistent binding.
Swap composes a whole-tree take from the target's persistent leaf slot with a
whole-tree give into the resulting vacant slot; the static premise ensures
that the authorising pointer is clear on that slot and that the given tree is
distinct from the authorising loan. Thus no composite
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
        *left;
        *right;
    }

    shape %Leaf { }

    shape %LEFT  { *tail; }
    shape %RIGHT { *tail; }
    shape %NIL   { }

    shape %Walk {
        *tree;
        &*focus from tree;
        *path;
        &cursor from path;
        *cont;
    }

    shape %Done {
        *tree;
        *path;
        *cont;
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

    let focus = &*r;
    let cursor = &p;
    jump %Walk.cursor;

Here Δ realizes shape(`%Walk`) by mapping its `tree`, `path`, and `cont`
slots to `r`, `p`, and `k`, and its `focus` and `cursor` slots to the new
bindings of the same names. The jump observes the symbol of the first path
node and selects one of the following cases, annotating `cursor` with that
symbol. Every other initial binding is unannotated, so the tree symbol is
established explicitly in each case:

    case %Walk.cursor is %LEFT {
        guess focus is %Branch;
        let focus′ = &*focus.left;
        discard focus;
        let cursor′ = &cursor.tail;
        discard cursor;
        jump %Walk.cursor;
    }

    case %Walk.cursor is %RIGHT {
        guess focus is %Branch;
        let focus′ = &*focus.right;
        discard focus;
        let cursor′ = &cursor.tail;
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
