# Continuation Calculus

Status: working draft. The static language, dynamic machine, loan-checker
theorem, and mutation witness are in place. The theorem uses the proved Clone
Correspondence Lemma in [`clone-drop.md`](clone-drop.md).

This document defines the continuation calculus, the intermediate level of
LSLC between the heap model and the lambda calculus. The overall goals are
described in [`../README.md`](../README.md). The low-level model is in
[`heap.md`](heap.md), its recursive clone and drop library is in
[`clone-drop.md`](clone-drop.md), and the high-level language is described in
[`lambda-calculus.md`](lambda-calculus.md). Unless stated otherwise, the
terminology of [`heap.md`](heap.md) is in scope throughout this document,
including concepts such as **mutator**, **slot**, **loan**,
**lending forest**, and **lender**. These terms are not redefined here; a
reader who encounters an unfamiliar term should first look in
[`heap.md`](heap.md).

## Overview

The continuation calculus is a layer on top of the heap model. It inherits:

- the loan-safety theorems and their preservation proofs;
- the recursive clone and drop algorithms; and
- the property of being cloneable.

It adds:

- an execution model in which jumps are primitive, control flow selects a case
  from a slot of the current mutator, and mutators switch explicitly with
  `pivot`;
- symbols and shapes; and
- a static/dynamic boundary and a loan checker that prevents a class of
  runtime errors.

It omits:

- functions and calls: ordinary functions, returns, and tail calls are not
  forms of this language; the lambda calculus will compile them using jumps to
  explicit return continuations;
- a type-checker.

The checker's ambition is not full type safety. It statically prevents loan,
mode, affine-ownership, lender-link, cloneability, and known-shape errors, as
well as failed heap-operation preconditions and partial execution of composite
operations. Unknown target symbols can be checked with explicit guesses. The
only run-time failures left are wrong guesses and jumps that find no matching
case. Type errors are not ruled out statically, but they can only manifest
through those two operations; either failure leaves the heap invariants
intact.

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
  built from node construction, heap primitive operations, pivot operations,
  and jumps.
- A **binding context** records the names, modes, lender names, and optional
  target-symbol annotations available at a program point, together with
  checker-computed cloneability flags. It is used by the loan checker and does
  not exist at run time.

Symbols and shapes are static metadata. They are not heap nodes or pointers.

### Dynamic world

Execution takes place in the heap model.

- The **heap graph** contains the current nodes and edges.
- A **node** is a heap node other than the current mutator. It has a payload
  symbol, and its outgoing edges match that symbol's shape.
- A **pointer** is an edge in the heap graph. Its mode is its edge label.
- A **binding** is a local name for one edge of the mutator's lending forest,
  carrying the mode, lender, optional symbol assertion, and cloneability
  assertion supplied by the static binding context.
- A **mutator** m is the heap node currently executing. It has a control
  state and an outgoing binding forest Fₘ. Its shape is irrelevant and does
  not determine its slots; its outgoing edges are its bindings. Its payload
  symbol is also irrelevant until a pivot makes it a node and assigns one.

### Summary

| Static concept | Dynamic counterpart |
|:---|:---|
| symbol τ | node payload τ |
| shape(τ) | modes and lenders of a node's edges |
| slot name s | an edge in the node's lending forest |
| symbol annotation @ τ | target node's payload symbol |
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
example the slots are `cont`, `part`, and `shared`. The clause `from cont`
makes `cont` the lender of `part`; lending links stay within the same node's
lending forest. A slot is a root exactly when its mode is `mutates` or
`shares`; every loan slot has an explicit lender.

An optional `[cloneable]` marker follows a slot's mode and lender clause. A
slot is a **cloneable slot** when it has this marker or its mode is `shares`
or `borrows+shares`; targets of those two modes are shared, so the marker is
unnecessary for them. A cloneable slot guarantees that its target node is
cloneable, where cloneability is defined with the dynamic heap below. Other
slots may also be cloneable at run time; they are not flagged as such. A
symbol τ has a **cloneable shape** when it has no `borrows+mutates` slot and
every `mutates` slot is a cloneable slot.

The lender of a slot must be an earlier slot in the declaration's listed
order. Persistent slots have no lender; every loan slot must name an earlier
slot. This syntactic condition makes the lending relation acyclic and is
simple to check. The shape must also satisfy the static part of H4: every
indirect lender of a `borrows+mutates` slot has mode `mutates` or
`borrows+mutates`. Whether a particular target place has a persistent path
satisfying H3 depends on the runtime heap graph.

A node of symbol τ contains one edge for every declared slot of τ. The edge
for slot s has the declared mode and, if it is a loan, has the edge for the
declared lender slot as its lender in F_node. Heap slot identities may be
allocated freshly when edges are moved into a node; the logical slot name is
the schema position that determines which edge receives which mode and lender.

The same declaration mechanism describes data constructors and all other
nodes, including nodes that jumps can target. For example:

    shape %RETURN {
        value : mutates;
    }

### Programs and cases

Cases are top-level declarations; the calculus has no linker to group them
per symbol. Each case has the form

    case %resume.cont is %RETURN {
        command
    }

    case %CALL_1.fun is %Closure_1 {
        command
    }

In `case τ.s is σ`, τ is the symbol annotating the mutator, s is a selector
slot of shape(τ), and σ is the symbol of the target of that slot. At most one
case has each triple `(τ, s, σ)`, and the dotted symbol must have a shape
containing the named selector slot.

A case `case τ.s is σ` is checked under shape(τ). Thus the selected case
context is always the slot forest of the mutator symbol, with slot names used
directly as binding names. The target symbol σ is recorded by annotating the
selector binding `s` with `@ σ`.

At run time, `jump τ.s` annotates the current mutator with τ and observes the
symbol σ of the target of slot s. It selects the unique matching case
`case τ.s is σ`. There is no static requirement that every jump find a case;
a missing matching case makes execution stuck.

Inside a selected case, the current mutator's bindings are named by the slots
t of shape(τ). Only the selector binding `s` is annotated, with `@ σ`; all
other initial bindings are unannotated. The target of the selector slot is an
ordinary node. Its own slots are not unpacked automatically; they remain in
that node and are reached through ordinary heap operations. In particular,
when that target is a closure or receiver, its captures or fields remain in
the node and are reached by dereferencing the annotated `s`.

### Commands and bindings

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

    op ::= demote y
         | fix y
         | share y
         | guess y is τ
         | pivot y as z is τ
         | discard y
         | drop y

Here L is an explicit loan mode, s is a slot name, τ is a symbol, and x, y,
and z are local names. There are no expressions, conditionals, or recursion in
the primitive syntax. Payload data access is added only for the witness below.

A **binding forest** is a finite lending forest of names, each with a mode,
an optional lender name, an optional symbol annotation `@ τ`,
and a checker-computed `[cloneable]` flag. The annotation and flag are checker
state, not written in source binding syntax. Loan names always have a lender;
only persistent names may be roots. An annotated binding asserts that its
target has payload symbol τ; without an annotation the symbol is unknown. A
flagged binding asserts that its target node is cloneable. Bindings of mode
`shares` or `borrows+shares` are always flagged. The checker also maintains
that every indirect lender of a `borrows+mutates` name has mode `mutates` or
`borrows+mutates`. We write the lending forest as Δ. For example:

    Δ = r : mutates @ %Branch [cloneable],
        x : borrows from r @ %Branch [cloneable],
        y : shares @ %Leaf [cloneable],
        z : borrows from y @ %Leaf [cloneable]

A name is a **root** of Δ if it has no lender, and a **leaf** of Δ if it is
not the lender of another name. It is **mutably clear** if no
`borrows+mutates` name is an indirect borrower, equivalently if it has no
`borrows+mutates` borrower in Δ. The loan checker works entirely with these
finite contexts and static shapes; it does not carry payload types beyond
symbol annotations and cloneability flags.

A binding forest Δ **realizes** shape(τ), written Δ ⊨ τ, when there is a
bijection π from the slots of shape(τ) to the names in Δ such that:

- π(s) has the mode declared for slot s;
- if slot s is a loan with declared lender p, π(s) has lender π(p), while
  persistent slots map to roots of Δ; and
- every cloneable slot s maps to a flagged binding π(s).

The bijection π is part of the realization; write Δ ⊨_π τ when it is
needed. Symbol annotations in Δ are ignored by this relation. The realization
is chosen by the static judgement and is not inferred at run time. A selected
case uses the identity realization, in which slot t is named `t`.

The last instruction is a jump. `jump τ.s` annotates the mutator with τ,
requires Δ ⊨ τ, and dispatches on the symbol of the target of slot s.
`guess y is τ` observes the immutable payload symbol of y's target and gets
stuck if it is not τ. `pivot y as z is τ` makes the target of y the mutator
and gives the old mutator symbol τ under the new reverse binding z. The only
run-time failures are a wrong guess or a jump with no matching case; all
other instruction preconditions are checked statically.

The `discard` and `drop` operations are explicit cleanup instructions, not
implicit side effects of a jump. `discard` removes a loan, splicing any loan
borrowers onto its lender; `drop` removes a leaf persistent root and destroys
its target only when uniquely owned. To discharge a complete tree, a compiler
first discards its loan edges and then drops its persistent root. Before a
jump, it inserts such cleanup for every binding outside the declared shape.

The first form constructs a node of symbol τ. The names yᵢ are
existing distinct local bindings, one for every slot sᵢ of τ. Their modes
and lending relations must match the shape of τ. They must also form a
disjoint union of complete trees in the current binding forest: each
persistent slot names a root, each loan slot names the borrower of its
declared lender, and every indirect borrower of a selected binding is itself
selected. Construction moves those whole trees; it does not copy a loan
separately from its lender.

This is not a record whose fields are evaluated independently. The selected
edges are moved as complete source trees into the fresh node's slot forest.
Construction is one composite heap step built from allocation, a mutable
access loan, whole-tree `give` of each persistent root, and discard of the
access loan.

For example, if `f` is a `mutates` root flagged cloneable, `p` is a `borrows`
borrower of `f`, and `s` is a `shares` root, then

    let c = %resume { cont = f; part = p; shared = s }; …

builds a `%resume` node by moving the whole `f` tree, including `p`, and the
whole `s` tree into the fresh node. Since `%resume` has a cloneable shape, it
yields `c : mutates @ %resume [cloneable]`.

The expression and operation forms above denote the corresponding heap
primitive from [`heap.md`](heap.md) or library operation from
[`clone-drop.md`](clone-drop.md). Modes are always written explicitly; none
are inferred. For example, `let p = borrow borrows from r` creates a read-only
loan below the leaf binding `r`, `let p₁ = deref p₀ at left as
borrows+mutates` dereferences a mutable loan, and `let c′ = clone c` invokes
the recursive clone library.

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
  target's payload symbol and every flagged binding sound as defined below.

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

In this first model every payload supports cloning. A node v is
**cloneable**, written K(v), when no lending forest Fᵤ with u reachable from
v by zero or more persistent edges contains a `borrows+mutates` edge.
Equivalently:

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
   of each cloneable slot of its symbol satisfies K. The same holds for the
   slot-name bindings interpreted for a selected case or produced by a pivot.
3. **(I3) Flagged bindings are sound.** Every binding in Δ flagged cloneable
   targets a node satisfying K.

Initial machine states are assumed to satisfy these invariants. The loan
checker preserves them.

### Computation steps

Each command is executed by atomic steps. A composite instruction such as
node construction or clone is a finite sequence of heap primitives that is
atomic with respect to other mutators. A jump is a single control transfer
that inspects only symbol metadata.

- **Node construction.** Allocate a fresh node, take mutable access to it,
  give the selected source trees into its slot forest, and discard the access
  loan. Remove the selected source bindings from Δ and add the fresh `mutates`
  binding annotated `@ τ`, and flagged exactly when the constructed symbol
  has a cloneable shape. The checker first verifies that every cloneable slot
  receives a flagged source binding.
- **Heap primitive operations.** Execute the corresponding operation in
  `heap.md`, updating Δ according to its source and result modes. Source-side
  preconditions on Fₘ and target-node shape conditions are checked statically
  in Δ. Where an operation inspects a slot of a target node, a symbol
  annotation supplies the shape; the heap invariants make that static check
  exact, so these operations have no remaining target-node guard and cannot
  fail at run time.
- **Pivot.** For `pivot y as z is τ`, assign τ to the old mutator, apply the
  heap pivot primitive to y, and bind the new reverse edge to z. The old
  mutator's remaining bindings must realize shape(τ), and hence are its slots
  after it becomes a node. The new mutator's existing slots become bindings
  named by the slots of shape(σ), so the new context is those bindings
  together with `z : mutates`. All these conditions were checked statically,
  so pivot cannot fail.
- **Jump.** For `jump τ.s`, require Δ ⊨_π τ for the realization π chosen
  by the checker, observe the payload symbol σ of the target of binding π(s),
  and select the matching top-level case `case τ.s is σ`. The jump changes no
  edge or reference count. A missing case leaves the heap unchanged and the
  state stuck.
- **Guess.** For `guess y is τ`, observe the immutable payload symbol of the
  target node of y. If it is τ, continue without changing the heap and record
  the annotation `@ τ` on y in the checker context. Otherwise execution is
  stuck with no heap change.
- **Clone and drop.** Execute the composite algorithms of
  [`clone-drop.md`](clone-drop.md). Clone is permitted only through a leaf
  `borrows` binding carrying the cloneability flag; K guarantees that every
  lending forest visited by the clone has no `borrows+mutates` edge, so every
  read-only dereference inside it is permitted and clone cannot fail partway
  through.
  Drop requires a leaf persistent root of mode `mutates` or `shares`. A
  `mutates` root recursively destroys its target tree. A `shares` root is
  removed when its target still has another persistent owner; when it is the
  last owner, the heap primitive relabels the root `mutates` and the target is
  recursively destroyed. In both cases the dropped binding is gone. Drop
  cannot fail structurally, and composite instructions therefore do not begin
  unless all their preconditions hold.

### Pivot

`pivot y as z is τ` exposes the heap pivot operation as a nonterminal
continuation instruction. Let m be the current mutator, and let y be a leaf
`mutates` root targeting a node u. Its symbol annotation is `@ σ`, so u has
symbol σ; if the symbol is not known yet, it must first be established with
`guess`. The operation assigns τ to m as m ceases to be a mutator and
becomes a node of symbol τ. It then applies the heap pivot primitive to y: u
becomes the mutator, and a fresh leaf `mutates` edge z : u → m is added to
Fᵤ. The local name z is fresh and distinct from every slot name of shape(σ).
No slot of shape(σ) names z as a lender, so z is a leaf and can itself be
used for a reverse pivot.

The old mutator's remaining outgoing lending forest, formerly the local
bindings other than y, becomes Fₘ and realizes shape(τ) under a mapping π.
Their modes and lending relations match the slots of τ by definition, and
every cloneable slot maps to a flagged binding. Their local names and symbol
annotations are discarded: the new node stores only its symbol τ, from which
shape(τ) is known. Conversely, u's existing outgoing lending forest still
matches shape(σ). Those slot edges become bindings named by the slots of
shape(σ), with the declared modes, lenders, lender-first flags, and no symbol
annotations. The new binding context is therefore those slot-name bindings
together with the root `z : mutates @ τ`. The binding z is flagged cloneable
exactly when τ has a cloneable shape.

The operation cannot fail once its static preconditions hold: y is known to
be a leaf `mutates` root, its annotation guarantees u's symbol σ, and the
remaining lending forest realizes shape(τ). The heap pivot primitive preserves
H1–H5. No existing node's symbol changes: m was not a node, and u ceases to
be one. The operation is reversible by pivoting on z and assigning σ to the
old mutator u.

For example, suppose `shape %Frame` has one slot `local : mutates`, and
`shape %Saved` has one slot `state : mutates`. If the current context has a
root `v : mutates` and a leaf root `y : mutates @ %Saved` targeting u, then
the singleton lending forest {v} realizes shape(`%Frame`) and

    pivot y as saved is %Frame;

is accepted. It makes u the mutator, exposes u's `state` slot as
`state`, and adds `saved : mutates @ %Frame` pointing to the old mutator,
whose `local` slot is the old binding `v`. Executing

    pivot saved as old is %Saved;

reverses the operation: the old mutator becomes the mutator again, its `local`
slot becomes `local`, and `old : mutates @ %Saved` points to u.

### Jumps

`jump τ.s` is the only jump instruction. It requires shape(τ) to exist and s
to be a slot of shape(τ), and the current binding forest to realize shape(τ)
under a chosen realization π, written Δ ⊨_π τ. The jump supplies τ as the
annotation of the mutator. This annotation is control metadata, not a
payload-symbol assignment. Slot s is the **selector slot**; its binding is
π(s), whose target is the **retained operand**, with payload symbol σ. The
mode and lender of the retained operand are the declared mode and lender of
slot s in shape(τ). In particular, the retained operand can be a loan
supported by another slot of shape(τ) without any ambiguity about its support
path.

The mutator is not moved or changed: a jump performs no implicit pivot and
frees no node. To make a stored node the mutator, a program first uses the
explicit `pivot` instruction. A reverse binding left by that pivot can be
dropped when no longer needed, or matched by a slot of the jump symbol's shape
when it must remain accessible.

A node's payload symbol is immutable metadata. Dispatch observes σ before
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
operand is a closure or receiver, its captures or fields are not unpacked
into Δ but remain slots of that node, reachable through ordinary dereferences
of the annotated `s`. Because a jump never returns to the old command,
returning behaviour is represented by an explicit continuation node among
the slots of shape(τ).

## Loan checker

The loan checker is a static analysis of the commands in a program. It checks
modes, lender links, leaf access in the current binding forest, affine use,
cloneability flags, and known target symbols. Using symbol annotations and
shapes, it discharges every target-node shape check. It does not inspect full
payload types or prove that every jump finds a matching case.

### Goals

For every program accepted by the loan checker:

1. Every instruction satisfies its source-side, target-shape, and cloneability
   preconditions statically. Only the symbol comparison in `guess` and the
   case match in a jump are decided at run time. No composite instruction
   begins with an unmet precondition and none fails partway through.
2. At every operation boundary, the current binding context describes exactly
   the named edges of Fₘ with matching modes and lenders; every symbol
   annotation is correct; every node matches its symbol's shape; and at every
   jump the binding forest realizes the jump symbol's shape under the chosen
   realization. The jump leaves the heap and binding forest unchanged and
   enters the selected case with the selector binding annotated by the
   observed target symbol. Immediately after a pivot it is the slot-name
   bindings of the target's symbol together with the reverse binding z.
3. There is no implicit duplication or cleanup of affine pointers. Every loan
   remains represented in a lending forest, is explicitly discarded, or moves
   as part of a whole tree. A jump is permitted only when the current
   bindings realize its declared shape; every other binding has already been
   consumed, explicitly discarded, or explicitly dropped. In a stuck state,
   outstanding bindings remain visible in the heap rather than being silently
   discharged.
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
through an explicit guess. It does not inspect payload types; its static
summary of a symbol is its slot shape together with the cloneability flags on
those slots.

### Static judgement

The central judgement is

    Δ ⊢ command

meaning that the command is mode-correct when entered with the explicit
binding forest Δ. A program is well-moded when no two cases have the same
`(τ, s, σ)` triple and every case satisfies the rule below. A case
`case τ.s is σ` is checked under the identity realization of shape(τ), and
its selector slot s must exist. For each slot t of τ, the binding `t` has the
declared mode and lender. The selector binding `s` is annotated `@ σ`; every
other initial binding has no symbol annotation. The retained operand's symbol
σ does not contribute slots to Δ; it is the symbol of the target of the
selector slot. In this initial context a slot binding is flagged when the slot
is a cloneable slot or its declared lender slot's binding is flagged; lenders
precede borrowers in declaration order, so the rule is well founded. Flags and
symbol annotations are checker state and are not written in commands. A
binding y is a root, leaf, or mutably clear in Δ by the definitions above.
Newly introduced names must be fresh, and every rule preserves lending forest
structure and the flag rules below. Write flag(y) for the checker-computed
cloneability annotation and sym(y) for the optional symbol annotation on
binding y.

The judgement is syntax-directed. Its rules are:

- **Construction.** The slot assignments map every slot of τ to a distinct
  binding, with matching modes and lender links. The selected bindings are
  closed under indirect borrowers in Δ, so they form whole trees; persistent
  slots name roots of Δ. Every cloneable slot of τ must receive a flagged
  binding. The rule removes the selected bindings and adds a fresh
  `x : mutates @ τ` root, flagged exactly when τ has a cloneable shape.
- **Borrow.** `let x = borrow L from y` requires y to be a leaf persistent root
  or a leaf loan. `L` may always be `borrows`; it may additionally be
  `borrows+mutates` when y has mode `mutates` or `borrows+mutates`, and
  `borrows+shares` when y has mode `shares` or `borrows+shares`. Add `x : L`
  as a leaf borrower of y. Set flag(x) = flag(y) and copy y's symbol annotation,
  if any, to x; both bindings have the same target.
- **Copy.** `let x = copy y` requires y to be a leaf loan of mode `borrows`
  or `borrows+shares`. Add a leaf co-borrower x with the same mode and lender as
  y, with flag(x) = flag(y) and y's symbol annotation, if any. The source y
  remains a leaf.
- **Dereference.** `let x = deref y at s as L` requires y to be a loan with a
  symbol annotation `@ τ`. Using shape(τ), the checker verifies that slot s
  exists and that its edge f satisfies the shape side of the heap dereference
  rule: f is mutably clear for read-only L, or is a leaf for
  `borrows+mutates`; and f's mode permits L. Thus `borrows` permits any mode,
  `borrows+shares` additionally requires `shares` or `borrows+shares`, and
  `borrows+mutates` requires `mutates` or `borrows+mutates`. Independently,
  y must be mutably clear in Δ for `borrows` or `borrows+shares`, and must be
  a leaf loan of mode `borrows+mutates` for `borrows+mutates`. Add `x : L` as
  a borrower of y with no symbol annotation, flagged when flag(y) holds or L is
  `borrows+shares`.
- **Demote, fix, and share.** `demote y` requires a leaf loan of mode
  `borrows+mutates` or `borrows+shares`, changes it to `borrows`, and
  preserves its flag and symbol annotation. `fix y` requires a leaf `mutates`
  root flagged cloneable and changes it to a `shares` root; the flag and
  symbol annotation stay. `share y` requires a leaf `borrows+shares` loan and
  changes it to a `shares` root, removing its lender link; its flag and symbol
  annotation stay.
- **Discard.** `discard y` requires y to be a loan of any loan mode. It removes
  y and splices its borrowers onto its lender, whether or not y is a leaf; the
  borrowers keep their flags and symbol annotations. The rule has no resulting
  binding for y. It does not apply to a `shares` pointer.
- **Drop and clone.** `drop y` requires y to be a leaf persistent root, of
  mode either `mutates` or `shares`, and removes y from Δ. If y is `mutates`,
  the heap-library drop recursively destroys its target tree. If y is
  `shares`, the target is destroyed only when y is its last persistent owner;
  otherwise only y is removed. The reference-count outcome is internal to
  drop and no resulting binding is introduced, so no flag is needed and the
  continuation does not branch on `rc`. `let x = clone y` requires a leaf
  `borrows` loan flagged cloneable, adds a fresh flagged `x : mutates` root
  carrying y's symbol annotation, if any, and leaves y unchanged. Its
  recursive precondition is the cloneability of y's target.
- **Guess.** `guess y is τ` requires y to have no symbol annotation. It adds
  the annotation `@ τ` to y without changing its mode, lender, or flag. It may
  apply to any binding, regardless of leaf status or mutably-clear status,
  because observing an immutable payload symbol is not a heap read or write.
- **Pivot.** `pivot y as z is τ` requires y to be a leaf `mutates` root
  annotated `@ σ`, where shape(σ) and shape(τ) exist, and z to be fresh in Δ
  and distinct from every slot name of shape(σ). Let Γ = Δ\{y}. There must
  be a realization π with Γ ⊨_π τ. Annotations on Γ are ignored. The
  resulting context consists of the bindings named by the slots of shape(σ),
  flagged by the same lender-first rule as case entry and carrying no symbol
  annotations, together with a root `z : mutates @ τ`, flagged exactly when τ
  has a cloneable shape. The remaining command is checked under that context.
- **Jumps.** `jump τ.s` requires shape(τ) to exist and contain s, and there
  must be a realization π with Δ ⊨_π τ. The jump annotates the mutator
  with τ, observes the target symbol σ of binding π(s) at run time, and
  matches the top-level case `case τ.s is σ`. It is terminal, so it has no
  resulting Δ. On a match, the selected case context uses the identity
  realization of τ with binding `s` annotated `@ σ`; with no match, execution
  is stuck.
- **Sequencing.** After each statement's Δ update, the remaining command is
  checked. No affine binding is duplicated or silently cleaned up. A terminal
  jump is permitted only when Δ realizes its declared shape; any other
  binding must have been consumed, explicitly discarded, or explicitly
  dropped earlier.

The check is local and uses only Δ and static shapes; it does not inspect the
heap graph. Every target-node slot check is discharged from a symbol
annotation and its shape, so the only runtime symbol inspections are `guess`
and dispatch at jumps. Pivot uses y's annotation to obtain shape(σ) and
checks the old mutator's remaining lending forest against shape(τ) directly
in Δ. Every other precondition is statically certified, so in particular clone
needs no recursive runtime precondition check beyond its flagged source.

### Soundness proof

We prove the following theorem by induction over execution.

**Theorem (Loan-checker soundness).** By the Clone Correspondence Lemma of
[`clone-drop.md`](clone-drop.md), let Π be a well-moded program. Start
execution at an operation boundary whose heap satisfies H1–H5, shape
correspondence, and the three cloneability invariants, and whose binding
context Δ maps bijectively to Eₘ matching modes and lenders, with every
symbol annotation correct and every flagged binding targeting a cloneable
node. Then at every later operation boundary H1–H5, shape and context
correspondence, and all three cloneability invariants hold; every instruction
satisfies all of its static source-side, target-shape, and cloneability
preconditions; every completed heap-changing step is permitted; only guesses
and missing jump cases may get stuck; and any stuck state satisfies the same
invariants.

**Proof.** Call the map from Δ to the named edges of Fₘ the context
invariant; call the condition that every node has exactly its symbol's shape
the shape invariant; and call the condition that every annotated binding
targets a node with its annotated symbol the symbol invariant. We first record
a consequence of H1–H5 and invariant I1.

**Lemma (cloneability propagation).** If K(u) and there is a persistent path
from u to v, then K(v). In particular, if K(u) and f ∈ Fᵤ, then K(tgt(f)).

*Proof.* The first claim follows directly from the definition of K, because
every persistent node reachable from v is also persistent-reachable from u.
For f ∈ Fᵤ, use f itself when f is persistent, or H3's supporting persistent
path from u to tgt(f) when f is a loan. ∎

**Invariant I1.** Only `fix` can make a previously mutable node shared.
`share` upgrades a `borrows+shares` loan whose target is already shared by
H3. Construction moves existing `shares` edges and clone duplicates them,
but their targets were already shared. Dropping a `shares` root either removes
it while another persistent owner remains, or destroys the target when it is
the last owner; neither outcome makes a previously mutable node shared. For
`fix y`, the rule requires flag(y), so I3 gives K(v) for the target v. Every
node newly made shared is reachable from v by a persistent path, and K(v) says
that all such nodes and their lending forests satisfy K. Nodes reached through
a `shares` edge were already shared, and the new shared node itself is
reachable from v by the newly relabelled edge, so K(v) applies to it as well.
`pivot` replaces one `mutates` edge by its reverse and leaves every other
edge and label unchanged, so no node becomes shared or ceases to be shared.
Thus I1 is preserved.

**Invariant I2.** Construction requires a flagged binding for every cloneable
`mutates` slot; I3 gives K for those targets, while every `shares` slot
targets a shared node and therefore satisfies K by I1. The clone
correspondence preserves the payload, slot structure, and K on every copied
node. A copied persistent edge whose target is left uncopied is a `shares`
edge to an existing shared node, and all other copied persistent targets lie
inside the copied set and satisfy K by item 5 of the Clone Correspondence
Lemma. No other instruction changes the outgoing lending forest of an
existing node: operations such as `fix`, `share`, and `deref` modify Fₘ rather
than Fᵥ, while `give` inside construction and clone targets only a fresh node.
Pivot also leaves the outgoing lending forests of both mutators unchanged; it
changes only which lending forest belongs to the mutator. When the old mutator
becomes a node of symbol τ, the static pivot rule requires a flagged source
binding for every cloneable slot of τ, so I3 gives K for each such target and
the new node satisfies I2. The new mutator's slot-name bindings come from its
previous shape(σ), so they satisfied I2 before the pivot. Immediately before a
jump, the static rule requires every cloneable slot of τ to come from a
flagged binding, so I3 gives K for the corresponding targets in the selected
context.
A jump changes no node or edge, so I2 for nodes is unchanged. Thus I2 holds
at the next operation boundary.

**Invariant I3.** We check each flag rule. Borrow, copy, and demote preserve
the target, so a flagged source gives a flagged result. For `deref y at s as
L`, if flag(y) holds then the propagation lemma gives K for the target of slot
s; if L is `borrows+shares`, H3 says that target is shared, so I1 gives K.
Construction checks every cloneable slot, and its new `mutates` root is
flagged only for a cloneable shape: there is no
`borrows+mutates` slot, every `mutates` slot is a cloneable slot and hence
targets a cloneable node, and every `shares` slot targets a shared node and
satisfies K by I1, so the new root satisfies K. `clone` requires a
flagged source, so K(v) holds; item 5 of the Clone Correspondence Lemma gives
K for the fresh copy. `fix` keeps its required flag, `share` has an already
flagged `borrows+shares` source, and `drop` removes its root binding without
introducing a new one. When dropping a last `shares` owner, the internal
relabelled `mutates` root is consumed immediately by recursive drop and is
never exposed in Δ. A jump changes no target. Its static rule requires every
cloneable slot of τ to come from a flagged binding, and its selected context
is flagged lender-first. The cloneable-slot case therefore uses I3 for the
source flag, and the lender case uses the propagation lemma on the H3 support
path to the slot target. At a pivot, the slot-name bindings from the new
mutator's shape(σ) obey the same argument. The reverse binding z is flagged
only when τ has a cloneable shape: then the old mutator's new node has no
`borrows+mutates` slot, every `mutates` slot comes from a flagged binding and
hence targets a K node, and every `shares` slot targets a shared node that
satisfies K by I1. Therefore the target of z satisfies K.
Discarding a loan preserves the targets and flags of its borrowers, and `drop`
removes a leaf persistent root. Thus every flagged binding at the next
boundary targets a cloneable node.

**Symbol invariant.** If a binding y in Δ carries `@ τ`, its target node has
payload symbol τ. Construction annotates the fresh x with the constructed
symbol τ. Borrow and copy create bindings with the same target as their source
and copy its symbol annotation; demote, fix, and share retain both target and
annotation. Dereference creates x without an annotation.
Clone copies the source payload symbol, so it preserves any source annotation
on the fresh binding. Discard removes only the named edge and preserves the
annotations of its borrowers; drop removes its binding. A guess continues only
after observing `τ`. At a jump, the realization and matching case identify the
selector slot, so its binding is annotated with the observed target symbol σ
and every other annotation is discarded. At a pivot, y's `@ σ` annotation
gives the target u its symbol σ before u becomes the mutator. The old mutator
is assigned τ, so the new reverse binding z is correctly annotated `@ τ`;
annotations on the remaining old bindings are discarded, and the slot-name
bindings of shape(σ) have no annotations. Hence every annotation at the next
boundary is sound.

For an atomic statement, the static rule checks exactly the source-side
preconditions in the mutator's lending forest Fₘ. Mode, lender, leaf, and
mutably-clear conditions on Δ therefore transfer to the corresponding heap
edges. Where a primitive names a slot of a target node, as dereference does,
the static rule uses a symbol annotation and the corresponding shape to check
slot existence, mode, leaf status, and mutably-clear status in that node's
slot forest. The symbol and shape invariants make those checks exact, so no
target-node guard remains and the heap preservation proof for that primitive
applies. The static update to Δ is exactly the update to the named edges. A
successful guess leaves the heap unchanged and makes its new annotation sound;
a failed guess leaves both heap and context unchanged. Reading and writing in
the witness leave the graph unchanged. The reference-count outcomes of `drop`
on a `shares` root are internal to that composite step: both remove the
binding from Δ and neither branches the continuation.

Construction allocates a fresh node, attaches a mutable access loan, gives
each selected source tree to the node, and discards the access loan. The
closure under indirect borrowers and the shape premises ensure the selected
bindings are whole trees matching the declared shape, so the `give` proof
applies and the new node satisfies shape correspondence. The rule removes
exactly those bindings and adds the new `mutates` root annotated `@ τ`, with
the flag established above. Every selected tree is moved whole, so hitting a
precondition cannot fail partway through. The library `drop` is a finite
composition of valid primitives from a leaf persistent binding and removes
exactly that binding, destroying only its uniquely owned target tree without
an unchecked precondition.

The clone algorithm relies on the Clone Correspondence Lemma in
[`clone-drop.md`](clone-drop.md): a successful clone returns a fresh node with
the source payload, slots, modes, and lenders, leaves the source unchanged,
preserves K on copied nodes, and uses only steps preserving H1–H5. Moreover,
the static rule supplies a flagged leaf `borrows` binding, so K(v) holds.
Thus every lending forest reachable from v by a persistent path contains no
`borrows+mutates` edge, every slot pointer along a supporting persistent path
is mutably clear, and the recursive read-only dereferences used by clone
cannot fail their precondition. The working loan remains mutably clear
because clone adds only `borrows` and `borrows+shares` loan edges. Given the
lemma, the static clone rule adds precisely the fresh flagged `mutates`
binding produced at run time, with the source's symbol annotation when present.

For `pivot y as z is τ`, y's `@ σ` annotation and the symbol invariant give
the target node u symbol σ. The static realization premises say that the old
mutator's remaining edges realize shape(τ). The heap pivot primitive
removes y, makes u the mutator, and adds the fresh leaf `mutates` edge
z : u → m, preserving H1–H5. Assigning τ to m turns its unchanged remaining
edges into the slot forest of a τ node, so the shape invariant holds for m.
The outgoing lending forest of u was already shape(σ), and its edges
therefore become the slot-name bindings of shape(σ); adding z gives exactly
the new binding context. The flag and symbol arguments above establish I2, I3,
and the symbol invariant for this new context, while the heap proof
establishes I1. No heap precondition is tested at run time and no step can
fail partway through.

At a jump `τ.s`, the static rule ensures that Δ ⊨_π τ and that s is a
selector slot of that shape. The jump changes no heap edge or reference count,
so H1–H5 and the shape invariant persist. Dispatch observes only the payload
symbol σ of the target of binding π(s); this is metadata observation, not a
heap read or write. If no matching case `case τ.s is σ` exists, the heap and
binding forest are unchanged and the state is stuck. Otherwise, the selected
case uses the identity realization of shape(τ), with binding `s` annotated
`@ σ` and every other binding unannotated. Relabelling each edge π(t) as `t`
for the slots t of shape(τ) produces exactly that binding context without
changing the heap, so the induction hypothesis applies.

Construction, pivot, drop, clone, and explicit cleanup therefore cannot fail
partway through. All jump preconditions are static, so dispatch either
succeeds or enters a stuck state for want of a matching case. A guess enters
a stuck state only by observing a different symbol. These are the only
possible failures, and all leave a valid heap and context. ∎

The proof uses the Clone Correspondence Lemma proved in
[`clone-drop.md`](clone-drop.md). All other heap operations used above have
their preservation proofs in [`heap.md`](heap.md).

The theorem is a safety and heap-preservation result; it does not promise that
execution can always continue.

## Witness: in-place update of a large tree

Modes and loans are useful only if they allow mutation without copying a
potentially large value. The following witness shows that they do.

For this example only, extend a node payload from a symbol to a pair of a
symbol and optional ground data. Ground data are not pointers and carry no
modes. Let `%Leaf` payloads carry a ground integer, while `%Branch` payloads
carry no ground component. Add two payload operations: `let n = read p`
requires a leaf loan annotated `@ %Leaf` and reads its ground integer;
`write p := e` requires a leaf `borrows+mutates` loan annotated `@ %Leaf` and
updates it. Neither operation changes the node's symbol or slot forest, and
the loan checker checks only the symbol annotation and ignores the ground
component itself. The result n is a ground value, not a binding in Δ. These
extensions do not change any heap rule and, once the checker accepts them,
these operations cannot fail at run time.

Define two symbols with shapes:

    shape %Branch {
        left  : mutates;
        right : mutates;
    }

    shape %Leaf { }

Suppose the mutator owns a large binary tree through a leaf
`mutates` root `r` pointing to the root node. Every `%Branch` node has two
outgoing `mutates` slots. The tree may contain arbitrarily many nodes in
subtrees not on the chosen path. If `r`'s symbol is not already known, first
insert `guess r is %Branch`; otherwise assume `r` is annotated `@ %Branch`.

To update a leaf at a fixed path, for example left, right, left, …, use the
following fragment before the continuation command's final jump:

    let p₀ = borrow borrows+mutates from r;
    let p₁ = deref p₀ at left as borrows+mutates;
    discard p₀;
    guess p₁ is %Branch;
    let p₂ = deref p₁ at right as borrows+mutates;
    discard p₁;
    guess p₂ is %Branch;
    let p₃ = deref p₂ at left as borrows+mutates;
    discard p₂;
    …                // repeat guess %Branch, deref, and discard to the leaf
    let pₖ = deref pₖ₋₁ at … as borrows+mutates;
    discard pₖ₋₁;
    guess pₖ is %Leaf;
    let n = read pₖ;
    write pₖ := n + 1;
    discard pₖ;

Each intermediate `discard pᵢ` discards a non-leaf loan, so its borrower
`pᵢ₊₁` is spliced onto `r`. After that discard, Fₘ contains only `r` and
the single leaf loan `pᵢ₊₁`; while deriving a successor from the current
leaf, there are at most two loan edges in Fₘ. Each dereference uses the
current leaf `borrows+mutates` pointer, whose target symbol must be known, and
checks a selected slot of shape(`%Branch`) that is a leaf `mutates` pointer.
Each `guess` establishes that annotation; if the tree has a different shape
at that point, execution gets stuck before the heap changes. The final
`guess pₖ is %Leaf` enables `read` and `write`. No node is cloned or freed,
and the subtrees not on the path are never traversed; they remain owned by
their original nodes. The payload update occurs in the existing `%Leaf` node.

Discarding the final `pₖ` restores `r` as a leaf. The loan checker accepts
the fragment: its context has a `mutates` root and at most one leaf
`borrows+mutates` borrower, each dereference uses a leaf, each intermediate
`discard` is permitted on a non-leaf loan and splices its borrower, each guess
annotates the current target symbol, and the final read and write use the
leaf `pₖ` annotated `@ %Leaf`. The sequence uses O(k) pointer operations and
guesses and O(1) live loan pointers, with no saved stack of upward tree
pointers. This is in contrast to a pure functional update, which must retain
the path in order to rebuild the tree.

The same jump rule also allows dispatch on a borrowed tree node
without copying it. For example, extend the shapes with

    shape %Descend {
        cont  : mutates;
        at    : borrows+mutates from cont;
        rest  : mutates;
    }

    shape %Empty { }

While `pₖ` is a leaf borrower of the owned root `r`, construct

    let d = %Descend { cont = r; at = pₖ; rest = k };
    pivot d as old is %Empty;
    drop old;
    jump %Descend.at;

where `k` is the continuation for the rest of the traversal. The tree node's
symbol σ selects the matching top-level case `case %Descend.at is σ`: a
`%Branch` tree selects `case %Descend.at is %Branch`, and a `%Leaf` tree
selects `case %Descend.at is %Leaf`. The construction moves `r` and `k` into
`d`, leaving `d` as the mutator's only binding, so the old mutator has no
slots and realizes `shape(%Empty)`. The explicit pivot makes `d` the mutator
and links the now-empty old mutator through `old`; `drop old` frees it. The
mutator's bindings now realize `shape(%Descend)`, so `jump %Descend.at` is
accepted. In the selected case, the original node targeted by `pₖ` is the
slot binding `at`, with mode `borrows+mutates` and the annotation
supplied by the case match, `@ %Branch` or `@ %Leaf`. The case can immediately
inspect or write that node, descend through one of its outgoing `mutates`
slots, or dispatch on it again. Nodes reached by a later dereference remain
unannotated and need the explicit guesses shown above. No tree node is copied,
and the update is made through the same heap node that the original tree owns.

This is the intended shnam pattern: unique ownership of the root permits
temporary mutable loans down a path, while the rest of the potentially very
large data structure remains in place.

## Heap realization and proof obligations

The realization maps every node to a heap node whose payload contains its
symbol and whose edges have the modes and lenders of its shape, and maps the
calculus mutator to a heap mutator whose outgoing edges are its bindings.
A binding context maps bijectively to the named edges of Fₘ, as in the
theorem above. Its symbol annotations and cloneability flags are static
assertions, not fields of heap nodes: an annotated binding is sound when its
target has that symbol, and a flagged binding is sound exactly when its target
satisfies K.

For pivot, assigning τ as the payload symbol of the old mutator changes no
heap edge or reference count. It is safe because a mutator has no incoming
edges and its previous symbol was not visible to any binding or annotation.
A jump's mutator annotation is control metadata, so it changes no node's
payload. A target node's payload symbol remains immutable while it is a
target.

The statement rules above have direct heap realizations; each heap-changing
step reduces to a proved heap primitive, while `guess` and `jump` inspect
symbol metadata without changing the heap. Recursive cloning is covered by
the Clone Correspondence Lemma in
[`clone-drop.md`](clone-drop.md): successful cloning preserves payload,
shape, support, and cloneability correspondence while leaving the source
unchanged.

## Open issues

- Decide whether payload-symbol inspection for `guess` and dispatch, and
  symbol assignment during `pivot`, should be recorded as heap metadata
  axioms.
- Decide how ground data and payload types should be presented at this level;
  they are used only as an illustrative extension in the witness.
- Settle the lambda-calculus lowering of ordinary calls and returns through
  node construction, explicit return-continuation slots, and jumps.

## Deferred features

The following are deliberately outside the first version:

- capturing a bare loan whose persistent support stays outside the closure;
  whole lending trees can be captured as node slots;
- multiple simultaneous mutators, and coroutine/generator scheduling built on
  `pivot`;
- payload types and higher-level symbol generation for lambda-calculus frames,
  closures, and constructors;
- exceptions, general ground values, and higher-level data types.
