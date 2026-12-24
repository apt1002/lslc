# Continuation Calculus

Status: working draft. The static language, dynamic machine, loan-checker
theorem, and mutation witness are in place. The theorem depends on the Clone
Correspondence Lemma in [`clone-drop.md`](clone-drop.md), whose proof remains
to be completed.

This document defines the continuation calculus, the intermediate level of
LSLC between the heap model and the lambda calculus. The overall goals are
described in [`../README.md`](../README.md). The low-level model is in
[`heap.md`](heap.md), its recursive clone and drop library is in
[`clone-drop.md`](clone-drop.md), and the high-level language is described in
[`lambda-calculus.md`](lambda-calculus.md).

Closures and jumps are primitive in this calculus. Ordinary functions,
returns, and tail calls are not forms of this language; the lambda calculus
will compile them using jumps to explicit return continuations.

## Ontology

There are two worlds. Keeping them separate avoids ambiguity about what is
static program structure and what is mutable execution state.

### Static world

The static world exists before execution and does not change.

- A **symbol** is a name such as `%resume`. It can serve as a code symbol, a
  data constructor, or a message symbol. A later type checker will distinguish
  these uses; the continuation calculus does not.
- A **shape** belongs to a symbol. It declares the symbol's slots, and for
  each slot its mode and its parent slot. A shape describes the mode labels
  and parent links that every complete node of that symbol must have.
- A **program** consists of shape declarations and cases. A case maps a pair
  of symbols to a command. The first symbol is the closure's symbol; the
  second is the message's symbol.
- A **command** is a finite sequence of instructions ending in a jump. It is
  built from node construction, heap primitive operations, and jumps.
- A **binding context** records the names, modes, and parent names available
  at a program point, together with checker-computed cloneability flags. It
  is used by the loan checker and does not exist at run time.

Symbols and shapes are static metadata. They are not heap nodes or pointers.

### Dynamic world

Execution takes place in the heap model.

- The **heap graph** contains the current nodes and edges.
- A **node** is a complete heap node whose payload is a symbol and whose
  outgoing edges match that symbol's shape.
- A **pointer** is an edge in the heap graph. Its mode is its edge label.
- A **binding** is a local name for one edge of the active mutator's forest,
  carrying the mode, parent, and cloneability assertion supplied by the
  static binding context.
- The **active mutator** m is the execution root. It is not one of the
  continuation or message nodes it manipulates. It is the CPU: it has a
  control state and an outgoing binding forest Fₘ.
- A **closure** is a node used as the target of a jump. Being a closure is a
  role, not a separate node kind.
- A **message** is a node used as the argument tuple of a jump.
- A **jump** consumes or clones a closure and a message, installs their slot
  trees as the new local forest of m, and changes m's control state.

The active mutator does not need a declared symbol shape. Its local forest is
the changing set of pointers held by the current frame. Stored nodes have
shapes; the active frame does not.

### Summary

| Static concept | Dynamic counterpart |
|:---|:---|
| symbol τ | node payload τ |
| shape(τ) | modes and parents of the complete node's edges |
| slot name s | an edge in the node's support forest |
| program and command | active control state |
| binding context Δ | named edges of the active mutator's forest Fₘ |
| `%RETURN` as a message symbol | message node tagged `%RETURN` |

No runtime lookup requires a type checker. If no case exists for the actual
pair of symbols at a jump, execution is stuck. The heap invariants still hold
in a stuck state.

## Static language

### Symbols and shapes

A shape declaration has the concrete form

    shape %resume {
        frame  : mutates [cloneable];
        part   : borrows of frame;
        shared : shares;
    }

Each symbol has at most one shape, and its slot names are distinct. In this
example the slots are `frame`, `part`, and `shared`. A parent written as
`of frame` is a parent slot in the same node's support forest. A slot is a
root exactly when its mode is `mutates` or `shares`; every loan slot has an
explicit parent.

An optional `[cloneable]` marker follows a slot's mode and parent clause. A
slot is **promised cloneable** when it has this marker or its mode is
`shares` or `borrows+shares`; targets of those two modes are shared, so the
marker is unnecessary for them. A promised slot promises that its target
node is cloneable, where cloneability is defined with the dynamic heap below.
A symbol τ has a **cloneable shape** when it has no `borrows+mutates` slot
and every `mutates` slot is promised cloneable.

The parent of a slot must be an earlier slot in the declaration's listed
order. Persistent slots have no parent; every loan slot must name an earlier
slot. This syntactic condition makes the parent relation acyclic and is
simple to check. The shape must also satisfy the static part of H4: every
ancestor of a `borrows+mutates` slot has mode `mutates` or
`borrows+mutates`. Whether a particular target place has a persistent path
satisfying H3 depends on the runtime heap graph.

A complete node of symbol τ contains one edge for every declared slot of τ.
The edge for slot s has the declared mode and, if it is a loan, has the edge
for the declared parent slot as its parent in F_node. Heap slot identities may
be allocated freshly when edges are moved into a node; the logical slot name
is the schema position that determines which edge receives which mode and
parent.

The same declaration mechanism describes data constructors and message
constructors. For example:

    shape %RETURN {
        value : mutates;
    }

### Programs and cases

Code is attached to symbols by case declarations:

    def %resume {
        case %RETURN {
            command
        }
        case %CANCEL {
            command
        }
    }

For a fixed closure symbol, message symbols in its cases are distinct. At run
time a jump to a node with symbol `%resume` and message symbol `%RETURN`
selects the matching case. There is no static requirement that every jump
find a case; failure to find one makes execution stuck.

Inside a case of closure symbol τ and message symbol σ, the case may refer to
the capture slots of τ as `self.s` and to the argument slots of σ as `arg.s`.
This is only a naming convention. Both are ordinary bindings in the current
binding forest.

### Commands and bindings

The concrete command grammar is deliberately small:

    command ::=
      | let x = τ { s₁ = y₁; …; sₙ = yₙ }; command
      | let x = e; command
      | op; command
      | jump x y

    e  ::= borrow L of y
         | reborrow L of y
         | copy y
         | deref y at s as L
         | clone y

    op ::= demote y
         | fix y
         | share y
         | discard y
         | drop y

Here L is an explicit loan mode, s is a slot name, and x and y are local
names. The last instruction is always `jump x y`. There are no expressions,
function calls, conditionals, or recursion in the primitive syntax. Payload
data access is added only for the witness below.

The first form constructs a node of symbol τ. The names yᵢ are existing
distinct local bindings, one for every slot sᵢ of τ. Their modes and parent
relationships must match the shape of τ. They must also form a disjoint union
of complete trees in the current binding forest: each persistent slot names a
root, each loan slot names the child of its declared parent, and every
descendant of a selected binding is itself selected. Construction moves those
whole trees; it does not copy a loan separately from its parent.

This is not a record whose fields are evaluated independently. The selected
edges are moved as complete source trees into the fresh node's slot forest.
Construction is one composite heap step built from allocation, a mutable
access loan, whole-tree `give` of each persistent root, and discard of the
access loan.

For example, if `f` is a `mutates` root flagged cloneable, `p` is a `borrows`
child of `f`, and `s` is a `shares` root, then

    let c = %resume { frame = f; part = p; shared = s }; …

builds a `%resume` node by moving the whole `f` tree, including `p`, and the
whole `s` tree into the fresh node. Since `%resume` has a cloneable shape, it
yields `c : mutates [cloneable]`.

The expression and operation forms above denote the corresponding heap
primitive from [`heap.md`](heap.md) or library operation from
[`clone-drop.md`](clone-drop.md). Modes are always written explicitly; none
are inferred. For example, `let p = borrow borrows of r` creates a read-only
loan, `let p₁ = deref p₀ at left as borrows+mutates` dereferences a mutable
loan, and `let c′ = clone c` invokes the recursive clone library.

A **local forest** or **binding forest** is a finite forest of names, each
with a mode, an optional parent name, and a checker-computed `[cloneable]`
flag. The flag is not written in source commands. Loan names always have a
parent; only persistent names may be roots. A flagged binding asserts that
its target node is cloneable. Bindings of mode `shares` or `borrows+shares`
are always flagged. The checker also maintains that every ancestor of a
`borrows+mutates` name has mode `mutates` or `borrows+mutates`. We write the
forest as Δ. For example:

    Δ = r : mutates [cloneable],
        x : borrows of r [cloneable],
        y : shares [cloneable],
        z : borrows of y [cloneable]

A name is a **root** of Δ if it has no parent, and a **leaf** of Δ if it is
not the parent of another name. It is **mutably clear** if no
`borrows+mutates` name is a descendant, equivalently if it has no
`borrows+mutates` child in Δ. The loan checker works entirely with these
finite contexts; it carries no target-node types beyond cloneability flags.

## Dynamic machine

### State

A running program consists of:

- the fixed static program Π;
- a heap graph H satisfying H1–H5;
- one active mutator m;
- a control state, either a command within a case of a known closure symbol
  τ and message symbol σ, or a stuck control state;
- a bijection from the current binding context Δ to the named edges of Eₘ
  preserving modes and parent relationships, with each flagged binding sound
  as defined below.

At every command boundary, every stored node also obeys its symbol's shape:
it has exactly one outgoing edge per declared slot, with the declared mode and
parent. A temporary incomplete node exists only inside a composite step. All
edges of Eₘ are named at every command boundary. The active mutator m retains
its identity for the whole run. Jumps change its control state and replace its
local forest; they do not make a closure into a mutator.

### Cloneability invariant

In this first model every payload supports cloning. For a node v, let R(v)
be the set of nodes reachable from v by a path of zero or more `mutates`
edges. A node v is **cloneable**, written K(v), when no support forest Fᵤ
with u ∈ R(v) contains a `borrows+mutates` edge. Equivalently:

- Fᵥ contains no `borrows+mutates` edge; and
- every `mutates` edge in Fᵥ targets a cloneable node.

The recursion is well founded because the heap graph is finite and acyclic.
Thus K(v) is precisely the clone precondition of
[`clone-drop.md`](clone-drop.md): it forbids an outstanding mutable loan
anywhere in the mutable region that recursive cloning would copy.

The continuation machine maintains three cloneability invariants at command
boundaries:

1. **(I1) Shared values are cloneable.** Every shared node (reachable from a
   mutator by a persistent path containing a `shares` edge) satisfies K.
2. **(I2) Promised slots keep their promise.** For every stored node v of a
   symbol τ, the target of each promised slot of τ satisfies K.
3. **(I3) Flagged bindings are sound.** Every binding in Δ flagged cloneable
   targets a node satisfying K.

Initial machine states are assumed to satisfy these invariants. The loan
checker preserves them.

### Computation steps

Each command is executed by atomic steps. A composite instruction such as
node construction or a jump is a finite sequence of heap primitives that is
atomic with respect to other mutators.

- **Node construction.** Allocate a fresh node, take mutable access to it,
  give the selected source trees into its slot forest, and discard the access
  loan. Remove the consumed source bindings from Δ and add the fresh `mutates`
  binding, flagged exactly when the constructed symbol has a cloneable shape.
  The checker first verifies that every promised slot receives a flagged
  source binding.
- **Heap primitive operations.** Execute the corresponding operation in
  `heap.md`, updating Δ according to its source and result modes. Source-side
  preconditions on Fₘ are checked statically in Δ. Checks on a target node's
  own forest, such as whether a chosen slot pointer is a leaf, run before the
  heap operation; if one fails, no heap step occurs and execution is stuck.
- **Clone and drop.** Execute the composite algorithms of
  [`clone-drop.md`](clone-drop.md). Clone is permitted only through a leaf
  `borrows` binding carrying the cloneability flag; K guarantees that every
  forest visited by the clone has no `borrows+mutates` edge, so every read-only
  dereference inside it is permitted and clone cannot fail partway through.
  Drop requires a leaf `mutates` root and cannot fail structurally. Composite
  instructions therefore do not begin unless all their preconditions hold.

### Jumps

`jump c a` requires c and a to be distinct leaf bindings of Fₘ, naming a
closure node and a tagged message node. Nested or overlapping operands are
deferred from the first version.

The machine first reads the two payload symbols through the leaf bindings,
making and immediately discarding a `borrows` loan if the binding is not
already a loan. Dispatch selects the case and has no net heap effect. If no
case exists, execution enters a stuck state with no heap change. Otherwise,
for each operand:

1. If its binding is a leaf `mutates` root, consume the node: obtain mutable
   access, take all its root slot trees into Fₘ, discard the access loan, and
   free the empty node.
2. For every other leaf mode, the binding must carry the cloneability flag.
   Use it directly when it is already a leaf `borrows` loan; otherwise derive
   a leaf `borrows` child, by a `borrows` root loan from a `shares` root or
   by a `borrows` reborrow from a loan. The derived binding inherits the
   cloneability flag. Clone the node through the heap library, and consume
   the clone. The original binding and node remain for cleanup.

Consumption moves the closure's capture slot trees and the message's argument
slot trees into Fₘ and carries their logical slot names with them. The jump
then disposes of all bindings from the pre-jump context by the library
procedure for disposing a root tree: discard loans, recursively drop
`mutates` trees, and discard `shares` roots, dropping a tree if a final share
becomes `mutates`. This cleanup order always uses only leaf pointers. Finally
m receives the selected command and the new context, which is the disjoint
union of the selected case's closure shape and message shape, with names
`self.s` and `arg.s`.

### No ordinary functions

There is no call instruction and no subroutine stack in this language. A
jump replaces the whole local forest and never returns to the old command.
Returning behaviour is represented by passing an explicit continuation node
as a capture or argument. The lambda calculus will provide the ordinary
function syntax that compiles into this mechanism.

## Loan checker

The loan checker is a static analysis of the commands in a program. It checks
modes, parent links, leaf access in the current binding forest, affine use,
and cloneability flags. It does not inspect target-node types or prove that a
jump finds a code case.

### Goals

For every program accepted by the loan checker:

1. Every heap operation started by a well-moded command satisfies all of its
   source-side and cloneability preconditions. A target-node forest guard
   that needs runtime information is checked before the operation; if it
   fails, the operation is not performed and execution stops. No composite
   instruction begins with an unmet precondition and none fails partway
   through.
2. At every command boundary, the active binding context describes exactly
   the named edges of Fₘ, and every stored node matches its symbol's shape.
3. There is no implicit duplication of affine pointers. Every loan remains
   represented in a support forest, is explicitly discarded, or moves as part
   of a whole tree. In a stuck state, outstanding loans remain visible in the
   heap rather than being silently discharged.
4. Every completed primitive step preserves H1–H5, and every command
   boundary preserves shape correspondence and the three cloneability
   invariants. In particular, clone never fails a precondition once started,
   and `fix` never makes a non-cloneable value shared.
5. Execution may get stuck only because a dispatch case is missing or a
   target-node forest guard fails. It never attempts an operation whose
   binding-context precondition is false, never partially executes a
   composite instruction, and never breaks a heap invariant.

The checker is conservative and need not accept every safe program. It does
not inspect payload types; its static summary of a symbol is its slot shape
together with the cloneability promises on those slots.

### Static judgement

The central judgement is

    Δ ⊢ command

meaning that the command is mode-correct when entered with the explicit
binding forest Δ. A program is well-moded when every case is checked under
the disjoint union of its closure shape and message shape: for each slot s of
the closure symbol, `self.s` has the declared mode and parent, and similarly
`arg.s` for each slot of the message symbol. In this initial context a slot
binding is flagged when the slot is promised cloneable or its declared parent
slot's binding is flagged; parents precede children in declaration order, so
the rule is well founded. Flags are checker annotations and are not written
in commands. A binding y is a root, leaf, or mutably clear in Δ by the
definitions above. Newly introduced names must be fresh, and every rule
preserves forest structure and the flag rules below. Write flag(y) for the
checker-computed cloneability annotation on binding y.

The judgement is syntax-directed. Its rules are:

- **Construction.** The slot assignments map every slot of τ to a distinct
  binding, with matching modes and parent links. The selected bindings are
  closed under descendants in Δ, so they form whole trees; persistent slots
  name roots of Δ. Every promised slot of τ must receive a flagged binding.
  The rule removes the selected bindings and adds a fresh `x : mutates` root,
  flagged exactly when τ has a cloneable shape.
- **Root loan.** `let x = borrow L of y` requires y to be a leaf persistent
  root. If y is `mutates`, L is `borrows` or `borrows+mutates`; if y is
  `shares`, L is `borrows` or `borrows+shares`. Add `x : L` as a child of y.
  Set flag(x) = flag(y); both bindings have the same target.
- **Reborrow.** `let x = reborrow L of y` requires y to be a leaf loan. The
  allowed L are exactly the heap rules: `borrows` for a `borrows` parent,
  `borrows` or `borrows+mutates` for a `borrows+mutates` parent, and
  `borrows` or `borrows+shares` for a `borrows+shares` parent. Add x as a
  leaf child of y with flag(x) = flag(y).
- **Copy.** `let x = copy y` requires y to be a leaf loan of mode `borrows`
  or `borrows+shares`. Add a leaf sibling x with the same mode and parent as
  y and with flag(x) = flag(y). The source y remains a leaf.
- **Dereference.** `let x = deref y at s as L` requires y to be a loan. For
  `borrows` or `borrows+shares`, y must be mutably clear. For
  `borrows+mutates`, y must be a leaf loan of mode `borrows+mutates`. Add
  `x : L` as a child of y, flagged when flag(y) holds or L is
  `borrows+shares`. Conditions on the target node's slot s are local runtime
  guards: s exists and its edge f is mutably clear for read-only L, or is a
  leaf for mutable L; and f's mode permits L. Target f must be
  `shares` or `borrows+shares` when L is `borrows+shares`, and `mutates` or
  `borrows+mutates` when L is `borrows+mutates`; `borrows` permits every
  target mode.
- **Demote, fix, and share.** `demote y` requires a leaf loan of mode
  `borrows+mutates` or `borrows+shares`, changes it to `borrows`, and
  preserves its flag. `fix y` requires a leaf `mutates` root flagged
  cloneable and changes it to a `shares` root; the flag stays true.
  `share y` requires a leaf `borrows+shares` loan and changes it to a
  `shares` root, removing its parent link; its flag is already true.
- **Discard.** If y is any loan, `discard y` removes it and splices its
  children onto its parent, whether or not y is a leaf; the children keep
  their flags. If y is a leaf `shares` root, its runtime outcome depends on
  the reference count: y is removed when rc > 1, and becomes a flagged
  `mutates` root when rc = 1. The rule therefore requires the continuation
  to check both with y removed and with y relabelled as a flagged `mutates`
  root.
- **Drop and clone.** `drop y` requires a leaf `mutates` root and removes y;
  the heap-library drop performs the recursive disposal. No flag is needed.
  `let x = clone y` requires a leaf `borrows` loan flagged cloneable,
  adds a fresh flagged `x : mutates` root, and leaves y unchanged. Its
  recursive precondition is the cloneability of y's target.
- **Jump.** `jump c a` requires c and a to be distinct leaves of Δ. Every
  leaf binding can supply an operand. A `mutates` root is consumed directly
  without a flag test. Every other leaf binding must be flagged: a `borrows`
  leaf is cloned directly, while a `shares` root or a `borrows+mutates` or
  `borrows+shares` loan yields a flagged leaf `borrows` child by a root loan
  or reborrow and that child is cloned. The original non-`mutates` bindings
  are disposed during cleanup. Jump is terminal, so it has no resulting Δ.
- **Sequencing.** After each statement's Δ update, the remaining command is
  checked. No affine binding is duplicated, and a terminal jump accepts any
  remaining bindings because the cleanup sequence can dispose of them all.

The check is local and does not inspect the heap graph. Target-slot guards
remain where Δ carries no target-node type; if one fails, execution stops
before the affected heap operation. Every other precondition is statically
certified, so in particular clone needs no recursive runtime precondition
check beyond the guard that its source binding is flagged.

### Soundness proof

We prove the following theorem by induction over execution.

**Theorem (Loan-checker soundness).** Assume the Clone Correspondence Lemma
of [`clone-drop.md`](clone-drop.md). Let Π be a well-moded program. Start
execution in a command boundary whose heap satisfies H1–H5, shape
correspondence, and the three cloneability invariants, and whose binding
context Δ maps bijectively to Eₘ preserving modes and parents with every
flagged binding targeting a cloneable node. Then at every later command
boundary H1–H5, shape and context correspondence, and all three cloneability
invariants hold; every operation that starts satisfies all source-side and
cloneability preconditions; every completed primitive step is permitted; and
any stuck state satisfies the same invariants.

**Proof.** Call the map from Δ to the named edges of Fₘ the context
invariant, and call the condition that every stored node has exactly its
symbol's shape the shape invariant. We first record a consequence of H1–H5
and invariant I1.

**Lemma (cloneability propagation).** If K(u) and there is a persistent path
from u to v, then K(v). In particular, if K(u) and f ∈ Fᵤ, then K(tgt(f)).

*Proof.* Let P be a persistent path from u to v. If P contains a `shares`
edge, prepend a persistent path from a mutator to u, which exists by the
partition lemma, to see that v is shared; I1 gives K(v). Otherwise
P is a `mutates`-path, so v ∈ R(u) and R(v) ⊆ R(u). Since K(u) says that no
F_z with z ∈ R(u) contains a `borrows+mutates` edge, K(v) follows. For
f ∈ Fᵤ, use f itself when f is persistent, or H3's supporting persistent
path when f is a loan. ∎

**Invariant I1.** Only `fix` can make a previously mutable node shared.
`share` upgrades a `borrows+shares` loan whose target is already shared by
H3. Construction moves existing `shares` edges and clone duplicates them,
but their targets were already shared. Discarding a `shares` pointer only
removes shared status. For `fix y`, the rule requires flag(y), so I3 gives
K(v) for the target v. Every node newly made shared is reachable from v by a
persistent path. Nodes reached through a `shares` edge were already shared;
nodes reached from v by a `mutates`-path lie in R(v) and satisfy K by K(v)
and the definition of R. Thus I1 is preserved.

**Invariant I2.** Construction requires a flagged binding for every promised
slot, so I3 gives K for the target of each such slot in the new node. The
clone correspondence preserves the payload, slot structure, and K on every
copied node; any slot target left uncopied is already covered by I2 before
the clone. No other command changes the outgoing forest of an existing
stored node: operations such as `fix`, `share`, and `deref` modify Fₘ rather
than Fᵥ, while `give` inside construction and clone targets only a fresh
node. Hence I2 holds at the next command boundary.

**Invariant I3.** We check each flag rule. Root loan, reborrow, copy, and
demote preserve the target, so a flagged source gives a flagged result. For
`deref y at s as L`, if flag(y) holds then the propagation lemma gives K for
the target of slot s; if L is `borrows+shares`, H3 says that target is
shared, so I1 gives K. Construction checks every promised slot, and its new
`mutates` root is flagged only for a cloneable shape: there is no
`borrows+mutates` slot and every `mutates` slot is promised and hence targets
a cloneable node, so the new root satisfies K. `clone` requires a flagged
source, so K(v) holds; item 5 of the Clone Correspondence Lemma gives K for
the fresh copy. `fix` keeps its required flag, `share` has an already flagged
`borrows+shares` source, and the rc = 1 outcome of discarding a `shares` root
keeps the flag on the resulting `mutates` root. At a jump, a non-`mutates`
operand is required to be flagged, and a derived `borrows` child has the
same target. New bindings from the consumed closure or message shape are
flagged by induction over slot declaration order when a promised slot or an
already flagged parent slot supplies K; the promised case uses I2 and the
parent case uses the propagation lemma on the H3 support path to the slot
target. Discarding a loan preserves its children's targets and flags, and
`drop` removes a leaf root. Thus every flagged binding at the next boundary
targets a cloneable node.

For an atomic statement, the static rule checks exactly the source-side
preconditions in the mutator's forest Fₘ. Mode, parent, leaf, and
mutably-clear conditions on Δ therefore transfer to the corresponding heap
edges. Conditions on a target node's forest are guards checked immediately
before the primitive; if a guard fails, no primitive runs and execution is
stuck. Otherwise the heap preservation proof for that primitive applies, and
the static update to Δ is exactly the update to the named edges. Reading and
writing in the witness leave the graph unchanged. For `discard` on a leaf
`shares` root, the two runtime outcomes are precisely the two contexts
required by the static rule.

Construction allocates a fresh node, attaches a mutable access loan, gives
each selected source tree to the node, and discards the access loan. The
closure-under-descendants and shape premises ensure the selected bindings are
whole trees matching the declared shape, so the `give` proof applies and the
new node satisfies shape correspondence. The rule removes exactly those
bindings and adds the new `mutates` root, with the flag established above.
Every selected tree is moved whole, so hitting a precondition cannot fail
partway through. The library `drop` is a finite composition of valid
primitives from a leaf `mutates` binding and removes exactly its tree without
an unchecked precondition.

The clone algorithm relies on the Clone Correspondence Lemma in
[`clone-drop.md`](clone-drop.md): a successful clone returns a fresh node with
the source payload, slots, modes, and parents, leaves the source unchanged,
preserves K on copied nodes, and uses only steps preserving H1–H5. Moreover,
the static rule supplies a flagged leaf `borrows` binding, so K(v) holds.
Thus every forest Fᵤ with u ∈ R(v) contains no `borrows+mutates` edge, every
slot pointer in those forests is mutably clear, and the recursive read-only
dereferences used by clone cannot fail their precondition. The working
loan remains mutably clear because clone adds only `borrows` and
`borrows+shares` children. Given the lemma, the static clone rule adds
precisely the fresh flagged `mutates` binding produced at run time.

At a jump, dispatch observes the two payload symbols before any destructive
step. If no case exists, the heap is unchanged and the state is stuck. If a
case exists, the two operands are distinct leaves, so their consume or
clone-and-consume sequences are independent. Direct consumption and clone
preserve H1–H5 by the heap proofs and the clone lemma; a non-`mutates`
operand is flagged, so its clone precondition holds. Consuming a node moves
its complete slot trees into Fₘ with their labels, parents, and logical slot
names intact, so the shape invariant gives the capture and message shapes
and the promised-slot cloneability needed for the new context's flags.
Cleanup then disposes every binding from the pre-jump context using valid
leaf-first discard and drop sequences; the new slot trees are fresh edges and
are not part of that old set. Disposing a sole final `shares` root drops the
resulting `mutates` tree, so no binding is lost. The new context is exactly
the disjoint union under which the selected case was checked, and shape
correspondence holds. The induction hypothesis applies to that case.

Construction, drop, clone, and the core of a jump therefore cannot fail
partway through. The only possible failures are a missing dispatch case or a
target-node guard in an atomic primitive; both occur before any heap change
and leave a valid heap and context. ∎

The proof is conditional on the Clone Correspondence Lemma stated in
[`clone-drop.md`](clone-drop.md), whose proof is still outstanding. All other
heap operations used above already have preservation proofs in
[`heap.md`](heap.md).

The theorem is a safety and heap-preservation result. It does not promise
that execution can always continue: missing dispatch cases and failed local
target guards are permitted stuck states.

## Witness: in-place update of a large tree

Modes and loans are useful only if they allow mutation without copying a
potentially large value. The following witness shows that they do.

For this example only, extend a node payload from a symbol to a pair of a
symbol and optional ground data. Ground data are not pointers and carry no
modes. Let `%Leaf` payloads carry a ground integer, while `%Branch` payloads
carry no ground component. Add two payload operations: `let n = read p` reads
the ground integer through a leaf loan, and `write p := e` updates it through
a leaf `borrows+mutates` loan. Neither operation changes the node's symbol or
slot forest, and the loan checker ignores ground components. The result n is
a ground value, not a binding in Δ. These extensions do not change any heap
rule.

Define two symbols with shapes:

    shape %Branch {
        left  : mutates;
        right : mutates;
    }

    shape %Leaf { }

Suppose the active mutator owns a large binary tree through a leaf
`mutates` root `r` pointing to the root node. Every `%Branch` node has two
`mutates` children. The tree may contain arbitrarily many nodes in subtrees
not on the chosen path.

To update a leaf at a fixed path, for example left, right, left, …, use the
following fragment before the continuation command's final jump:

    let p₀ = borrow borrows+mutates of r;
    let p₁ = deref p₀ at left as borrows+mutates;
    let p₂ = deref p₁ at right as borrows+mutates;
    let p₃ = deref p₂ at left as borrows+mutates;
    …                                      // continue to the leaf
    let n = read pₖ;
    write pₖ := n + 1;
    discard pₖ;
    discard pₖ₋₁;
    …
    discard p₀;

The loan pointers `p₀, …, pₖ` form a parent-to-child chain in Fₘ:

    r : mutates
      → p₀ : borrows+mutates
      → …
      → pₖ : borrows+mutates

Each dereference is permitted because its parent is a leaf at that moment and
the selected target slot is a leaf `mutates` pointer. When `pₖ` is reached it
is a leaf, so `read` and `write` are permitted. No node is cloned or freed.
The subtrees not on the path are never traversed and remain owned by their
original nodes. The payload update occurs in the existing `%Leaf` node.

When the command unwinds, discarding the loan pointers from `pₖ` back to
`p₀` restores `r` as a leaf. The loan checker accepts the fragment: its
context has a `mutates` root and a chain of `borrows+mutates` children, each
successive dereference uses a leaf, and the final read and write use the leaf
`pₖ`.
The sequence uses O(k) pointer operations for a path of length k, independent
of the total size of the untouched subtrees.

This is the intended shnam pattern: unique ownership of the root permits
temporary mutable loans down a path, while the rest of the potentially very
large data structure remains in place.

## Heap realization and proof obligations

The realization maps a complete calculus node to a heap node whose payload
contains its symbol and whose edges have the modes and parents of its shape.
A binding context maps bijectively to the named edges of Fₘ, as in the
theorem above. Its cloneability flags are static assertions about K, not
fields of heap nodes; a flagged binding is sound exactly when its target
satisfies K.

The statement rules above have direct heap realizations, and the soundness
proof reduces every completed step to a proved heap primitive. The remaining
dependency is the proof of the Clone Correspondence Lemma in
[`clone-drop.md`](clone-drop.md): successful cloning must preserve payload,
shape, support, and cloneability correspondence while leaving the source
unchanged.

## Open issues

- Decide whether the disjoint-operand restriction on jumps should remain in
  later versions or be generalized to nested or overlapping operands with an
  explicit ancestry condition.
- Decide which target-node leaf and mutably-clear guards should be discharged
  by a payload/shape checker. Remote forest state is not visible to the local
  loan checker, so these remain guarded stuck transitions for now.
- Decide how ground data and payload types should be presented at this level;
  they are used only as an illustrative extension in the witness.
- Complete the proof of the Clone Correspondence Lemma in
  [`clone-drop.md`](clone-drop.md), on which the soundness theorem depends.

## Deferred features

The following are deliberately outside the first version:

- capturing a bare loan whose persistent support stays outside the closure;
- invoking a shared continuation without cloning it;
- overlapping or nested continuation and message operands;
- `pivot`, coroutines, generators, and multiple mutators;
- payload types and the distinction between code symbols and constructors;
- exceptions, general ground values, and higher-level data types.

Functions and returns are not on this list because they are not features of
this language at all. The lambda calculus will compile its function syntax
into explicit return continuations, messages, and jumps in this calculus.
