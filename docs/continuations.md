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
including concepts such as **mutator**, **slot**, **loan**, **forest**, and
**parent**. These terms are not redefined here; a reader who encounters an
unfamiliar term should first look in [`heap.md`](heap.md).

## Overview

The continuation calculus is a layer on top of the heap model. It inherits:

- the loan-safety theorems and their preservation proofs;
- the recursive clone and drop algorithms; and
- the property of being cloneable.

It adds:

- an execution model in which jumps are primitive, control flow is decided by
  the meeting of two nodes, and mutators switch explicitly with `pivot`;
- symbols and shapes; and
- a static/dynamic boundary and a loan checker that prevents a class of
  runtime errors.

It omits:

- functions and calls: ordinary functions, returns, and tail calls are not
  forms of this language; the lambda calculus will compile them using jumps to
  explicit return continuations;
- a type-checker.

The checker's ambition is not full type safety. It statically prevents loan,
mode, affine-ownership, parent-link, cloneability, and known-shape errors, as
well as failed heap-operation preconditions and partial execution of composite
operations. Unknown target symbols can be checked with explicit guesses. The
only run-time failures left are wrong guesses and jumps that find no selector
slot or dispatch case. Type errors are not ruled out statically, but they can
only manifest through those two operations; either failure leaves the heap
invariants intact.

## Ontology

There are two worlds. Keeping them separate avoids ambiguity about what is
static program structure and what is mutable execution state.

### Static world

The static world exists before execution and does not change.

- A **symbol** is a name such as `%resume`. It can serve as a code symbol, a
  message symbol, or a data constructor. A later type checker will distinguish
  these uses; the continuation calculus does not.
- A **shape** belongs to a symbol. It declares the symbol's slots, and for
  each slot its mode and its parent slot.
- A **program** consists of shape declarations and two case tables. A case
  maps a pair of symbols `(κ, μ)` to a command: κ is a code symbol and μ is
  a message symbol. A direct case and an indirect case use separate tables.
  The direct table is consulted when the target node of a jump supplies κ;
  the indirect table is consulted when the target of the slot selected by the
  jump supplies κ. A symbol may declare at most one of the two tables.
- A **command** is a finite sequence of instructions ending in a jump. It is
  built from node construction, heap primitive operations, pivot operations,
  and jumps.
- A **binding context** records the names, modes, parent names, and optional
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
- A **binding** is a local name for one edge of the mutator's forest,
  carrying the mode, parent, optional symbol assertion, and cloneability
  assertion supplied by the static binding context.
- A **mutator** m is the heap node currently executing. It has a control
  state and an outgoing binding forest Fₘ. Its shape is irrelevant and does
  not determine its slots; its outgoing edges are its bindings. Its payload
  symbol is also irrelevant until a pivot makes it a node and assigns one.

### Summary

| Static concept | Dynamic counterpart |
|:---|:---|
| symbol τ | node payload τ |
| shape(τ) | modes and parents of a node's edges |
| slot name s | an edge in the node's support forest |
| symbol annotation @ τ | target node's payload symbol |
| program and command | current control state |
| binding context Δ | named edges of the mutator's forest Fₘ |

No runtime lookup requires a type checker. If the target node has no slot
named by the jump, or no case exists for the appropriate symbol pair and
orientation, execution is stuck. The heap invariants still hold in a stuck
state.

## Static language

### Symbols and shapes

A shape declaration has the concrete form

    shape %resume {
        cont   : mutates [cloneable];
        part   : borrows of cont;
        shared : shares;
    }

Each symbol has at most one shape, and its slot names are distinct. In this
example the slots are `cont`, `part`, and `shared`. A parent written as
`of cont` is a parent slot in the same node's support forest. A slot is a
root exactly when its mode is `mutates` or `shares`; every loan slot has an
explicit parent.

An optional `[cloneable]` marker follows a slot's mode and parent clause. A
slot is a **cloneable slot** when it has this marker or its mode is `shares`
or `borrows+shares`; targets of those two modes are shared, so the marker is
unnecessary for them. A cloneable slot guarantees that its target node is
cloneable, where cloneability is defined with the dynamic heap below. Other
slots may also be cloneable at run time; they are not flagged as such. A
symbol τ has a **cloneable shape** when it has no `borrows+mutates` slot and
every `mutates` slot is a cloneable slot.

The parent of a slot must be an earlier slot in the declaration's listed
order. Persistent slots have no parent; every loan slot must name an earlier
slot. This syntactic condition makes the parent relation acyclic and is
simple to check. The shape must also satisfy the static part of H4: every
ancestor of a `borrows+mutates` slot has mode `mutates` or
`borrows+mutates`. Whether a particular target place has a persistent path
satisfying H3 depends on the runtime heap graph.

A node of symbol τ contains one edge for every declared slot of τ.
The edge for slot s has the declared mode and, if it is a loan, has the edge
for the declared parent slot as its parent in F_node. Heap slot identities may
be allocated freshly when edges are moved into a node; the logical slot name
is the schema position that determines which edge receives which mode and
parent.

The same declaration mechanism describes data constructors and all other
nodes, including nodes that jumps can target. For example:

    shape %RETURN {
        value : mutates;
    }

### Programs and cases

Code is attached to symbols by two case tables, written with distinct
`direct` and `indirect` declarations:

    direct %resume {
        case %RETURN {
            command
        }
        case %CANCEL {
            command
        }
    }

    indirect %Closure_1 {
        case %CALL_1 {
            command
        }
    }

In both forms the declaration symbol is a **code symbol** and each `case`
symbol is a **message symbol**. For a fixed table and code symbol, message
symbols are distinct. A symbol may be the declaration symbol of at most one
table, so it cannot have both direct and indirect cases; in particular, a
symbol pair cannot occur in both tables.

A direct case `(κ, μ)` is checked under `shape(κ)`. An indirect case
`(κ, μ)` is checked under `shape(μ)`. Thus the selected case context is
always the slot forest of the target node's symbol, never that of the
target of the slot selected by the jump: in direct dispatch the target node
supplies κ, while in indirect dispatch it supplies μ.

At run time, `jump x at s` selects the direct case for `(τ, σ)`, where τ is
the target node's symbol and σ is the symbol of the target of slot s.
`indirect_jump x at s` selects the indirect case for `(σ, τ)`. There is no
static requirement that every jump find a case; failure to find one makes
execution stuck.

Inside a selected case whose target node has symbol τ, the case may refer to
the slots of shape(τ) as `self.s`. These become the initial bindings of the
new mutator. The target of the selected slot is one of these slot bindings.
Its own slots are not unpacked automatically; they remain in its node and are
reached through ordinary heap operations. This matters in particular for
`indirect_jump x at s`, where that target is the code node: its captured
fields stay in that node and are reached by dereferencing `self.s`.

### Commands and bindings

The concrete command grammar is deliberately small:

    command ::=
      | let x = τ { s₁ = y₁; …; sₙ = yₙ }; command
      | let x = e; command
      | op; command
      | jump x at s
      | indirect_jump x at s

    e  ::= borrow L of y
         | reborrow L of y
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
and z are local names. The last instruction is one of the two jump forms. The
binding x names the target node; s names one of that node's slots, whose
target supplies one of the two symbols. `guess y is τ` observes the immutable
payload symbol of y's target and gets stuck if it is not τ; outside jumps it
is the only instruction that can fail. `pivot y as z is τ` makes the target
of y the mutator and gives the old mutator symbol τ under the new reverse
binding z. `jump` uses the direct case table and `indirect_jump` uses the
indirect table. There are no expressions, conditionals, or recursion in the
primitive syntax. Payload data access is added only for the witness below.

The `discard` and `drop` operations are explicit cleanup instructions, not
implicit side effects of a jump. `discard` removes a loan, splicing any loan
children onto its parent; `drop` removes a leaf persistent root and destroys
its target only when uniquely owned. To discharge a complete tree, a compiler
first discards its loan edges and then drops its persistent root. Before a
jump, it inserts such cleanup for every binding except the jump target x.

The first form constructs a node of symbol τ. The names yᵢ are
existing distinct local bindings, one for every slot sᵢ of τ. Their modes
and parent relationships must match the shape of τ. They must also form a
disjoint union of complete trees in the current binding forest: each
persistent slot names a root, each loan slot names the child of its declared
parent, and every descendant of a selected binding is itself selected.
Construction moves those whole trees; it does not copy a loan separately from
its parent.

This is not a record whose fields are evaluated independently. The selected
edges are moved as complete source trees into the fresh node's slot forest.
Construction is one composite heap step built from allocation, a mutable
access loan, whole-tree `give` of each persistent root, and discard of the
access loan.

For example, if `f` is a `mutates` root flagged cloneable, `p` is a `borrows`
child of `f`, and `s` is a `shares` root, then

    let c = %resume { cont = f; part = p; shared = s }; …

builds a `%resume` node by moving the whole `f` tree, including `p`, and the
whole `s` tree into the fresh node. Since `%resume` has a cloneable shape, it
yields `c : mutates @ %resume [cloneable]`.

The expression and operation forms above denote the corresponding heap
primitive from [`heap.md`](heap.md) or library operation from
[`clone-drop.md`](clone-drop.md). Modes are always written explicitly; none
are inferred. For example, `let p = borrow borrows of r` creates a read-only
loan, `let p₁ = deref p₀ at left as borrows+mutates` dereferences a mutable
loan, and `let c′ = clone c` invokes the recursive clone library.

A **local forest** or **binding forest** is a finite forest of names, each
with a mode, an optional parent name, an optional symbol annotation `@ τ`,
and a checker-computed `[cloneable]` flag. The annotation and flag are checker
state, not written in source binding syntax. Loan names always have a parent;
only persistent names may be roots. An annotated binding asserts that its
target has payload symbol τ; without an annotation the symbol is unknown. A
flagged binding asserts that its target node is cloneable. Bindings of mode
`shares` or `borrows+shares` are always flagged. The checker also maintains
that every ancestor of a `borrows+mutates` name has mode `mutates` or
`borrows+mutates`. We write the forest as Δ. For example:

    Δ = r : mutates @ %Branch [cloneable],
        x : borrows of r @ %Branch [cloneable],
        y : shares @ %Leaf [cloneable],
        z : borrows of y @ %Leaf [cloneable]

A name is a **root** of Δ if it has no parent, and a **leaf** of Δ if it is
not the parent of another name. It is **mutably clear** if no
`borrows+mutates` name is a descendant, equivalently if it has no
`borrows+mutates` child in Δ. The loan checker works entirely with these
finite contexts and static shapes; it does not carry payload types beyond
symbol annotations and cloneability flags.

## Dynamic machine

### State

A running program consists of:

- the fixed static program Π;
- a heap graph H satisfying H1–H5;
- one mutator m;
- a control state, either a command within a selected case together with the
  symbols that selected it, or a stuck control state;
- a bijection from the current binding context Δ to the named edges of Eₘ
  matching modes and parents, with every symbol annotation matching its
  target's payload symbol and every flagged binding sound as defined below.

At every continuation-level operation boundary, every node has exactly one
outgoing edge per declared slot, with the declared mode and parent. Every
command instruction is indivisible at this level. In particular, node
construction, the heap-library operations, pivots, and jumps are single
continuation-level steps; their realizations as primitive heap operations may
pass through incomplete temporary nodes, but no continuation-level state
observes them. All edges of Eₘ are named at every operation boundary.
Immediately after either jump form, the mutator's outgoing forest is exactly
the slot forest of the target node's symbol. Instructions in the case may then
add temporary bindings. Jumps replace the mutator by the target node. A pivot
instead makes the target node the mutator, turns the old mutator into a node
of the specified symbol, and exposes the reverse edge as a fresh binding.

### Cloneability invariant

In this first model every payload supports cloning. A node v is
**cloneable**, written K(v), when no support forest Fᵤ with u reachable from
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
   slot bindings `self.s` introduced immediately after either jump form or a
   pivot.
3. **(I3) Flagged bindings are sound.** Every binding in Δ flagged cloneable
   targets a node satisfying K.

Initial machine states are assumed to satisfy these invariants. The loan
checker preserves them.

### Computation steps

Each command is executed by atomic steps. A composite instruction such as
node construction or either jump form is a finite sequence of heap primitives
that is atomic with respect to other mutators.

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
  after it becomes a node. The new mutator's existing slots become `self.s`
  bindings, so the new context is those bindings together with `z : mutates`.
  All these conditions were checked statically, so pivot cannot fail.
- **Guess.** For `guess y is τ`, observe the immutable payload symbol of the
  target node of y. If it is τ, continue without changing the heap and record
  the annotation `@ τ` on y in the checker context. Otherwise execution is
  stuck with no heap change.
- **Clone and drop.** Execute the composite algorithms of
  [`clone-drop.md`](clone-drop.md). Clone is permitted only through a leaf
  `borrows` binding carrying the cloneability flag; K guarantees that every
  forest visited by the clone has no `borrows+mutates` edge, so every read-only
  dereference inside it is permitted and clone cannot fail partway through.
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
Fᵤ. The local name z is fresh and distinct from all `self.s` bindings
introduced from shape(σ). No slot of shape(σ) names z as a parent, so z is a
leaf and can itself be used for a reverse pivot.

The old mutator's remaining outgoing forest, formerly the local bindings
other than y, becomes Fₘ and must realize shape(τ). Their modes and parent
relations must match the slots of τ, and every cloneable slot of τ must come
from a flagged binding. Their local names and symbol annotations are
discarded: the new node stores only its symbol τ, from which shape(τ) is
known. Conversely, u's existing outgoing forest still matches shape(σ).
Those slot edges become local bindings `self.s` with the declared modes,
parents, parent-first flags, and no symbol annotations. The new binding
context is therefore those `self.s` bindings together with the root
`z : mutates @ τ`. The binding z is flagged cloneable exactly when τ has a
cloneable shape.

The operation cannot fail once its static preconditions hold: y is known to
be a leaf `mutates` root, its annotation guarantees u's symbol σ, and the
remaining forest realizes shape(τ). The heap pivot primitive preserves
H1–H5. No existing node's symbol changes: m was not a node, and u ceases to
be one. The operation is reversible by pivoting on z and assigning σ to the
old mutator u.

For example, suppose `shape %Frame` has one slot `local : mutates`, and
`shape %Saved` has one slot `state : mutates`. If the current context has a
root `v : mutates` and a leaf root `y : mutates @ %Saved` targeting u, then
`v` realizes shape(`%Frame`) and

    pivot y as saved is %Frame;

is accepted. It makes u the mutator, exposes u's `state` slot as
`self.state`, and adds `saved : mutates @ %Frame` pointing to the old mutator,
whose `local` slot is the old binding `v`. Executing

    pivot saved as old is %Saved;

reverses the operation: the old mutator becomes the mutator again, its `local`
slot becomes `self.local`, and `old : mutates @ %Saved` points to u.

### Jumps

`jump x at s` is a **direct jump**, and `indirect_jump x at s` is an
**indirect jump**. Both require Fₘ = {x}, with x a leaf `mutates` root. Thus,
apart from the jump target x, the mutator is empty at a jump; any other
bindings must already have been removed by explicit `discard` or `drop`
instructions. Let X be the node targeted by x, let τ be its payload symbol,
and let s be its named slot. Slot s is the **selector slot**, and its target
is the **retained operand**; let σ be the retained operand's payload symbol.
If x carries a symbol annotation, it is necessarily `@ τ`. The rest of X's
slots supply the new local context. The mode of the retained operand is the
declared mode of the selector slot in shape(τ), and its parent, if it is a
loan, is the declared parent slot. In particular, the retained operand can be
a loan supported by another slot of the same target node without any
ambiguity about its support path.

A target node's payload symbol is immutable metadata. Dispatch observes τ and
σ before making any heap change. This observation creates no edges and changes
no reference count; it is not a heap read of the retained operand's contents
and does not require the slot to be a leaf or mutably clear.

The instruction chooses both the table and the roles of the two symbols:

| instruction | code symbol | message symbol | lookup | context |
|:---|:---|:---|:---|:---|
| `jump x at s` | τ | σ | direct `(τ, σ)` | shape(τ) |
| `indirect_jump x at s` | σ | τ | indirect `(σ, τ)` | shape(τ) |

If shape(τ) has no slot s, or if the selected case does not exist, execution
enters a stuck state with no heap change.

Otherwise, either jump form performs the same atomic composite step:

1. Apply the heap pivot primitive to x. X becomes the mutator, x is removed
   from the old mutator, and a fresh leaf `mutates` edge
   r : X → m_old is added to X in a fresh slot.
2. Free m_old using r. Because x was the old mutator's only binding, m_old
   has no outgoing edges after step 1. The edge r is therefore a leaf
   `mutates` root targeting an empty node of reference count 1, so the heap
   freeing rule removes r and m_old, including r's temporary slot at X. The
   outgoing edges of X are now exactly its original slot forest, shape(τ).

Jumps use the heap pivot primitive and immediately free the old mutator, so
the old mutator never becomes a node and needs no assigned symbol. The
explicit `pivot` instruction instead keeps the old mutator as a node of the
specified symbol.

The selected case command starts with the mutator X and binding
context Δ consisting of all slots of shape(τ), named `self.s` and carrying no
symbol annotations. Dispatch observed the retained operand's symbol σ, but the
case table does not identify which `self.s` slot supplied σ, so it cannot
annotate any particular binding. To inspect the shape of a retained or
captured node, the case must first `guess` its symbol. No node is cloned, no
target node is replaced, and the retained operand's slot, mode, parent, and
target identity are unchanged. In particular, mutations through the retained
operand affect the original node. For `indirect_jump`, the retained operand is
the code node; its captures are not unpacked into Δ but remain slots of that
node, reachable through ordinary dereferences of `self.s`. After dispatch, the
two jump forms have identical runtime behaviour. Because a jump replaces the
mutator and never returns to the old command, returning behaviour is
represented by an explicit continuation node in a slot of X, and hence among
the initial bindings of the new mutator.

## Loan checker

The loan checker is a static analysis of the commands in a program. It checks
modes, parent links, leaf access in the current binding forest, affine use,
cloneability flags, and known target symbols. Using symbol annotations and
shapes, it discharges every target-node shape check outside jumps. It does
not inspect full payload types or prove that every jump finds a dispatch case.

### Goals

For every program accepted by the loan checker:

1. Every instruction other than a guess or a jump satisfies all source-side,
   target-shape, and cloneability preconditions statically. Its heap
   realization therefore cannot fail. No composite instruction begins with an
   unmet precondition and none fails partway through.
2. At every operation boundary, the current binding context describes exactly
   the named edges of Fₘ with matching modes and parents; every symbol
   annotation is correct; every node matches its symbol's shape; and at every
   jump the binding context consists only of the jump target x. Immediately
   after either jump form the mutator's forest is exactly the slot forest of
   the target node's symbol.
   Immediately after a pivot it is the slot forest of the target's symbol
   together with the reverse binding z.
3. There is no implicit duplication or cleanup of affine pointers. Every loan
   remains represented in a support forest, is explicitly discarded, or moves
   as part of a whole tree. A jump is permitted only when every binding other
   than x has already been consumed, explicitly discarded, or explicitly
   dropped. In a stuck state, outstanding bindings remain visible in the heap
   rather than being silently discharged.
4. Every completed primitive step preserves H1–H5, and every operation
   boundary preserves shape correspondence, sound annotations and flags, and
   the three cloneability invariants. In particular, clone never fails a
   precondition once started, and `fix` never makes a non-cloneable value
   shared.
5. Execution may get stuck only because `guess` observes a different symbol
   from the one guessed, or because a jump finds no selector slot or no direct
   or indirect dispatch case. It never attempts an operation whose
   binding-context precondition is false, never partially executes a
   composite instruction, and never breaks a heap invariant.

The checker is conservative and need not accept every safe program. It does
not infer unknown symbols; they become known through construction, through an
operation that copies a known target symbol, or through an explicit guess. It
does not inspect payload types; its static summary of a symbol is its slot
shape together with the cloneability flags on those slots.

### Static judgement

The central judgement is

    Δ ⊢ command

meaning that the command is mode-correct when entered with the explicit
binding forest Δ. A program is well-moded when no symbol declares both a
direct and an indirect table, every direct case `(κ, μ)` is checked under the
slot forest of shape(κ), and every indirect case `(κ, μ)` is checked under
the slot forest of shape(μ). In either orientation the shape is that of the
target node's symbol τ: for each slot s of τ, `self.s` has the declared mode
and parent, and has no symbol annotation. The retained operand's symbol does
not itself contribute slots to Δ; the retained operand is one of the slots of
τ, but the case table does not identify which slot name a caller will select.
In this initial context a slot binding is flagged when the slot is a cloneable
slot or its declared parent slot's binding is flagged; parents precede children
in declaration order, so the rule is well founded. Flags and symbol
annotations are checker state and are not written in commands. A binding y is
a root, leaf, or mutably clear in Δ by the definitions above. Newly introduced
names must be fresh, and every rule preserves forest structure and the flag
rules below. Write flag(y) for the checker-computed cloneability annotation
and sym(y) for the optional symbol annotation on binding y.

The judgement is syntax-directed. Its rules are:

- **Construction.** The slot assignments map every slot of τ to a distinct
  binding, with matching modes and parent links. The selected bindings are
  closed under descendants in Δ, so they form whole trees; persistent slots
  name roots of Δ. Every cloneable slot of τ must receive a flagged binding.
  The rule removes the selected bindings and adds a fresh `x : mutates @ τ`
  root, flagged exactly when τ has a cloneable shape.
- **Root loan.** `let x = borrow L of y` requires y to be a leaf persistent
  root. If y is `mutates`, L is `borrows` or `borrows+mutates`; if y is
  `shares`, L is `borrows` or `borrows+shares`. Add `x : L` as a child of y.
  Set flag(x) = flag(y) and copy y's symbol annotation, if any, to x; both
  bindings have the same target.
- **Reborrow.** `let x = reborrow L of y` requires y to be a leaf loan. The
  allowed L are exactly the heap rules: `borrows` for a `borrows` parent,
  `borrows` or `borrows+mutates` for a `borrows+mutates` parent, and
  `borrows` or `borrows+shares` for a `borrows+shares` parent. Add x as a
  leaf child of y with flag(x) = flag(y) and the same symbol annotation as y.
- **Copy.** `let x = copy y` requires y to be a leaf loan of mode `borrows`
  or `borrows+shares`. Add a leaf sibling x with the same mode and parent as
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
  a child of y with no symbol annotation, flagged when flag(y) holds or L is
  `borrows+shares`.
- **Demote, fix, and share.** `demote y` requires a leaf loan of mode
  `borrows+mutates` or `borrows+shares`, changes it to `borrows`, and
  preserves its flag and symbol annotation. `fix y` requires a leaf `mutates`
  root flagged cloneable and changes it to a `shares` root; the flag and
  symbol annotation stay. `share y` requires a leaf `borrows+shares` loan and
  changes it to a `shares` root, removing its parent link; its flag and symbol
  annotation stay.
- **Discard.** `discard y` requires y to be a loan of any loan mode. It removes
  y and splices its children onto its parent, whether or not y is a leaf; the
  children keep their flags and symbol annotations. The rule has no resulting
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
  the annotation `@ τ` to y without changing its mode, parent, or flag. It may
  apply to any binding, regardless of leaf status or mutably-clear status,
  because observing an immutable payload symbol is not a heap read or write.
- **Pivot.** `pivot y as z is τ` requires y to be a leaf `mutates` root
  annotated `@ σ`, where shape(σ) and shape(τ) exist, and z to be fresh in Δ
  and distinct from every `self.s` introduced for shape(σ). Let Γ = Δ\{y}.
  There must be a bijection from the names in Γ to the slots of shape(τ)
  preserving modes and parent relations, with every cloneable slot of τ
  supplied by a flagged binding. Annotations on Γ are ignored. The resulting
  context consists of the `self.s` bindings for shape(σ), flagged by the same
  parent-first rule as case entry and carrying no symbol annotations, together
  with a root `z : mutates @ τ`, flagged exactly when τ has a cloneable
  shape. The remaining command is checked under that context.
- **Jumps.** Both `jump x at s` and `indirect_jump x at s` require Δ to consist
  solely of x, with x a leaf `mutates` root. The slot name s and the payload
  symbols determining the case are observed at run time; no cloneability flag
  is tested because X's slot forest is preserved intact. Either jump is
  terminal, so it has no resulting Δ. A direct jump looks up `(τ, σ)` in the
  direct table and an indirect jump looks up `(σ, τ)` in the indirect table,
  where τ is the target node's symbol and σ is the retained operand's symbol.
  In both cases the selected case context was checked under shape(τ).
- **Sequencing.** After each statement's Δ update, the remaining command is
  checked. No affine binding is duplicated or silently cleaned up. A terminal
  jump is permitted only when x is the sole binding; any other binding must
  have been consumed, explicitly discarded, or explicitly dropped earlier.

The check is local and uses only Δ and static shapes; it does not inspect the
heap graph. Every target-node slot check outside jumps is discharged from a
symbol annotation and its shape, so the only runtime symbol inspections are
`guess` and dispatch at jumps. Pivot uses y's annotation to obtain shape(σ)
and checks the old mutator's remaining forest against shape(τ) directly in Δ.
Every other precondition is statically certified, so in particular clone
needs no recursive runtime precondition check beyond its flagged source.

### Soundness proof

We prove the following theorem by induction over execution.

**Theorem (Loan-checker soundness).** By the Clone Correspondence Lemma of
[`clone-drop.md`](clone-drop.md), let Π be a well-moded program. Start
execution at an operation boundary whose heap satisfies H1–H5, shape
correspondence, and the three cloneability invariants, and whose binding
context Δ maps bijectively to Eₘ matching modes and parents, with every
symbol annotation correct and every flagged binding targeting a cloneable
node. Then at every later operation boundary H1–H5, shape and context
correspondence, and all three cloneability invariants hold; every instruction
other than a guess or a jump satisfies all of its source-side, target-shape,
and cloneability preconditions; every completed primitive step is permitted;
and any stuck state satisfies the same invariants.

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
that all such nodes and their support forests satisfy K. Nodes reached through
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
Lemma. No other instruction changes the outgoing forest of an existing node:
operations such as `fix`, `share`, and `deref` modify Fₘ rather than Fᵥ,
while `give` inside construction and clone targets only a fresh node. Pivot
also leaves the outgoing forests of both mutators unchanged; it changes only
which forest belongs to the mutator. When the old mutator becomes a node of
symbol τ, the static pivot rule requires a flagged source binding for every
cloneable slot of τ, so I3 gives K for each such target and the new node
satisfies I2. The new mutator's slot bindings `self.s` come from its previous
shape(σ), so they satisfied I2 before the pivot. Immediately before either
jump form, the target node X satisfies I2; the heap pivot leaves its original
outgoing edges unchanged, and freeing the old mutator does not alter them.
Hence I2 also holds for the initial bindings when X becomes the mutator. Thus
I2 holds at the next operation boundary.

**Invariant I3.** We check each flag rule. Root loan, reborrow, copy, and
demote preserve the target, so a flagged source gives a flagged result. For
`deref y at s as L`, if flag(y) holds then the propagation lemma gives K for
the target of slot s; if L is `borrows+shares`, H3 says that target is
shared, so I1 gives K. Construction checks every cloneable slot, and its new
`mutates` root is flagged only for a cloneable shape: there is no
`borrows+mutates` slot, every `mutates` slot is a cloneable slot and hence
targets a cloneable node, and every `shares` slot targets a shared node and
satisfies K by I1, so the new root satisfies K. `clone` requires a
flagged source, so K(v) holds; item 5 of the Clone Correspondence Lemma gives
K for the fresh copy. `fix` keeps its required flag, `share` has an already
flagged `borrows+shares` source, and `drop` removes its root binding without
introducing a new one. When dropping a last `shares` owner, the internal
relabelled `mutates` root is consumed immediately by recursive drop and is
never exposed in Δ. A jump preserves the target node X and its complete slot
forest, so changes no target and introduces no cloneability assertion of its
own. The initial bindings of the new mutator are the slots of shape(τ),
flagged by induction over slot declaration order when a cloneable slot or an
already flagged parent slot supplies K; the cloneable-slot case uses I2 and
the parent case uses the propagation lemma on the H3 support path to the slot
target. At a pivot, the `self.s` bindings from the new mutator's shape(σ)
obey the same argument. The reverse binding z is flagged only when τ has a
cloneable shape: then the old mutator's new node has no `borrows+mutates`
slot, every `mutates` slot comes from a flagged binding and hence targets a K
node, and every `shares` slot targets a shared node that satisfies K by I1.
Therefore the target of z satisfies K.
Discarding a loan preserves its children's targets and flags, and `drop`
removes a leaf persistent root. Thus every flagged binding at the next
boundary targets a cloneable node.

**Symbol invariant.** If a binding y in Δ carries `@ τ`, its target node has
payload symbol τ. Construction annotates the fresh x with the constructed
symbol τ. Root loan, reborrow, and copy create bindings with the same target
as their source and copy its symbol annotation; demote, fix, and share retain
both target and annotation. Dereference creates x without an annotation.
Clone copies the source payload symbol, so it preserves any source annotation
on the fresh binding. Discard removes only the named edge and preserves its
children's annotations; drop removes its binding. A guess continues only
after observing `τ`, and the slot bindings introduced by a jump have no
annotations. At a pivot, y's `@ σ` annotation gives the target u its symbol
σ before u becomes the mutator. The old mutator is assigned τ, so the new
reverse binding z is correctly annotated `@ τ`; annotations on the remaining
old bindings are discarded, and the `self.s` bindings of shape(σ) have no
annotations. Hence every annotation at the next boundary is sound.

For an atomic statement, the static rule checks exactly the source-side
preconditions in the mutator's forest Fₘ. Mode, parent, leaf, and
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
closure-under-descendants and shape premises ensure the selected bindings are
whole trees matching the declared shape, so the `give` proof applies and the
new node satisfies shape correspondence. The rule removes exactly those
bindings and adds the new `mutates` root annotated `@ τ`, with the flag
established above. Every selected tree is moved whole, so hitting a
precondition cannot fail partway through. The library `drop` is a finite
composition of valid primitives from a leaf persistent binding and removes
exactly that binding, destroying only its uniquely owned target tree without
an unchecked precondition.

The clone algorithm relies on the Clone Correspondence Lemma in
[`clone-drop.md`](clone-drop.md): a successful clone returns a fresh node with
the source payload, slots, modes, and parents, leaves the source unchanged,
preserves K on copied nodes, and uses only steps preserving H1–H5. Moreover,
the static rule supplies a flagged leaf `borrows` binding, so K(v) holds.
Thus every forest reachable from v by a persistent path contains no
`borrows+mutates` edge, every slot pointer along a supporting persistent path
is mutably clear, and the recursive read-only dereferences used by clone
cannot fail their precondition. The working loan remains mutably clear
because clone adds only `borrows` and `borrows+shares` children. Given the
lemma, the static clone rule adds precisely the fresh flagged `mutates`
binding produced at run time, with the source's symbol annotation when present.

For `pivot y as z is τ`, y's `@ σ` annotation and the symbol invariant give
the target node u symbol σ. The static bijection and flag premises say that
the old mutator's remaining edges realize shape(τ). The heap pivot primitive
removes y, makes u the mutator, and adds the fresh leaf `mutates` edge
z : u → m, preserving H1–H5. Assigning τ to m turns its unchanged remaining
edges into the slot forest of a τ node, so the shape invariant holds for m.
The outgoing forest of u was already shape(σ), and its edges therefore become
the `self.s` bindings; adding z gives exactly the new binding context. The
flag and symbol arguments above establish I2, I3, and the symbol invariant for
this new context, while the heap proof establishes I1. No heap precondition
is tested at run time and no step can fail partway through.

At a jump, dispatch observes the immutable payload symbol τ of the target node
X and the payload symbol σ of its selector slot's target before any
destructive step. `jump` looks up the direct case for `(τ, σ)`;
`indirect_jump` looks up the indirect case for `(σ, τ)`. If shape(τ) has no
slot s or the selected case does not exist, the heap is unchanged and the
state is stuck. Otherwise, X is the target node and x is the leaf `mutates`
root pointing to it. The heap pivot primitive on x preserves H1–H5 by the heap
proof and makes X the mutator. X's original slot forest is untouched; in
particular, the retained operand remains in exactly its declared slot with
its mode, parent, and target identity preserved.

By the static jump rule, Δ consists only of x, so Fₘ = {x} immediately before
the jump. After this heap pivot, the old mutator m_old has no outgoing edges,
and the temporary edge r : X → m_old is its only incoming edge. Thus
rc(m_old) = 1 and r is a leaf `mutates` root, so the heap freeing rule removes
r and m_old, including the temporary slot at X. Every step is a proved heap
primitive and no precondition can fail. X now has exactly its original
outgoing edges, so its forest is precisely the slot forest of shape(τ). By
well-modedness, the selected case was checked under shape(τ) in either
orientation, so the new binding context, including its absence of symbol
annotations, is exactly the context under which it was checked and the
induction hypothesis applies.

Construction, pivot, drop, clone, explicit cleanup, and the core of either
jump form therefore cannot fail partway through. A guess fails only by
observing a different symbol, and a jump fails only because its selector slot
or dispatch case is missing. These are the only possible failures, and all
leave a valid heap and context. ∎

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
`mutates` children. The tree may contain arbitrarily many nodes in subtrees
not on the chosen path. If `r`'s symbol is not already known, first insert
`guess r is %Branch`; otherwise assume `r` is annotated `@ %Branch`.

To update a leaf at a fixed path, for example left, right, left, …, use the
following fragment before the continuation command's final jump:

    let p₀ = borrow borrows+mutates of r;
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

Each intermediate `discard pᵢ` discards a non-leaf loan, so its child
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
`borrows+mutates` child, each dereference uses a leaf, each intermediate
`discard` is permitted on a non-leaf loan and splices its child, each guess
annotates the current target symbol, and the final read and write use the
leaf `pₖ` annotated `@ %Leaf`. The sequence uses O(k) pointer operations and
guesses and O(1) live loan pointers, with no saved stack of parent pointers.
This is in contrast to a pure functional update, which must retain the path
in order to rebuild the tree.

The same jump rule also allows dispatch on a borrowed tree node
without copying it. For example, extend the shapes with

    shape %Descend {
        cont  : mutates;
        at    : borrows+mutates of cont;
        rest  : mutates;
    }

While `pₖ` is a leaf child of the owned root `r`, construct

    let d = %Descend { cont = r; at = pₖ; rest = k };
    jump d at at;

where `k` is the continuation for the rest of the traversal. This is a direct
jump: `%Descend` supplies the code symbol and the tree node's symbol supplies
the message symbol. The construction moves `r` and `k` into `d`, leaving `d`
as the mutator's only binding, so the jump meets the empty-mutator condition.
The jump pivots into `d`, making it the mutator. The selected case has the
original node targeted by `pₖ` in the slot binding `self.at`, with mode
`borrows+mutates` and no initial symbol annotation. After guessing its symbol,
the case can inspect that node through a later direct dispatch, descend
through one of its children, or write its payload in place. No tree node is
copied, and the update is made through the same heap node that the original
tree owns.

This is the intended shnam pattern: unique ownership of the root permits
temporary mutable loans down a path, while the rest of the potentially very
large data structure remains in place.

## Heap realization and proof obligations

The realization maps every node to a heap node whose payload contains its
symbol and whose edges have the modes and parents of its shape, and maps the
calculus mutator to a heap mutator whose outgoing edges are its bindings.
A binding context maps bijectively to the named edges of Fₘ, as in the
theorem above. Its symbol annotations and cloneability flags are static
assertions, not fields of heap nodes: an annotated binding is sound when its
target has that symbol, and a flagged binding is sound exactly when its target
satisfies K.

For pivot, assigning τ as the payload symbol of the old mutator changes no
heap edge or reference count. It is safe because a mutator has no incoming
edges and its previous symbol was not visible to any binding or annotation.
A target node's payload symbol remains immutable while it is a target.

The statement rules above have direct heap realizations, and the soundness
proof reduces every completed step to a proved heap primitive. Recursive
cloning is covered by the Clone Correspondence Lemma in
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
  whole support trees can be captured as node slots;
- multiple simultaneous mutators, and coroutine/generator scheduling built on
  `pivot`;
- payload types and the distinction between code symbols and constructors;
- exceptions, general ground values, and higher-level data types.
