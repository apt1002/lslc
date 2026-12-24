# Continuation Calculus

Status: working draft. The core node representation, ownership rules, and
jump model are proposed. The heap correspondence still needs complete proofs.

This document defines the continuation calculus, the intermediate level of
LSLC between the heap model and the lambda calculus. The overall goals are
described in [`../README.md`](../README.md). The low-level model is in
[`heap.md`](heap.md), its recursive clone and drop library is in
[`clone-drop.md`](clone-drop.md), and the high-level language is described in
[`lambda-calculus.md`](lambda-calculus.md).

## Scope and design choices

The continuation calculus makes tagged nodes, closures, and control transfer
primitive. It does not yet provide ordinary function syntax or source-level
mode inference.

The following choices define the first version.

- Every heap node is a tagged tuple: a static symbol together with slots.
  Closures, argument tuples, and ordinary data all use the same node
  representation. A later type checker distinguishes their roles.
- Every symbol has an explicit slot forest. For each slot, both its mode and
  its parent slot are written down. Nothing is inferred.
- The mode of a slot is the label of the corresponding heap edge. A slot of
  mode `mutates` or `shares` is a root; a slot of loan mode has a parent slot.
- A node is built by moving whole trees into its slot forest. A closure may
  therefore own a persistent root together with loans below it, but a loan
  cannot be stored in a closure without persistent support in that same
  closure.
- A continuation pointer is consumed if it is a `mutates` root of the active
  mutator. Otherwise the continuation is cloned through a `borrows` pointer
  using the heap library and the clone is consumed. The original is left
  unchanged.
- Existing tagged tuples used as jump messages follow the same consume-or-
  clone rule as continuations.
- The first version has one mutator. Coroutines, generators, and `pivot` are
  deferred until the basic jump and proof are complete.

## Symbols and slot forests

Let Tag be a finite set of static symbols. A symbol may identify code, a data
constructor, or an argument constructor. Tags are payload constants, not
values and not heap edges, so they have no mode.

Every symbol τ has a finite set slots(τ) and, for each slot i ∈ slots(τ):

- a mode μτ(i), drawn from the five heap pointer modes;
- a parent pτ(i) ∈ slots(τ) ∪ {⊥}.

The parent relation must be acyclic. It defines a forest, called the **slot
forest** of τ. A slot has pτ(i) = ⊥ exactly when its mode is persistent
(`mutates` or `shares`). A loan slot has a parent slot.

The static slot forest must also obey the label part of H4. If
μτ(i) = `borrows+mutates`, every ancestor slot has mode `mutates` or
`borrows+mutates`. The target-path conditions of H3 involve the heap graph,
not merely the schema, and are maintained by node construction and movement.

We write a complete runtime node as τ(i₀ … iₙ), meaning a heap node whose
payload is τ and whose outgoing edge in slot i is present and has mode
μτ(i) and, when i is a loan slot, parent pτ(i). Every complete node has one
edge for every declared slot. A construction or cloning step may pass through
an incomplete node internally, but the node is complete before control can
observe it.

## Programs and cases

A program gives each symbol τ a shape as above and a finite set of cases. A
case is indexed by a message symbol σ and contains a command:

    τ receives σ { command }

The slots of τ supply the captured values of the case. The slots of σ supply
the arguments. The distinctions between captures and arguments are therefore
entirely syntactic: both are just slots of tagged nodes.

The mode checker does not need to know whether τ represents code or data. It
uses only the declared shapes. At a jump, execution looks for a case of the
target node's symbol indexed by the message node's symbol. If no such case
exists, execution is stuck. A later type checker is responsible for proving
that a well-typed jump always finds a case and that data has the expected
payload type.

This separation is intentional. Mode checking concerns which pointers may be
used, copied, shared, or moved. It does not require a semantic type system for
the payloads.

## Runtime bindings

At any point the local pointers of the active mutator m are its outgoing
edges Eₘ, with support forest Fₘ. We keep every edge of Eₘ named. A
**binding forest** is a finite forest whose nodes are names, each carrying a
mode and an optional parent name. It must match the static slot forest of the
current closure and message:

- persistent bindings are roots;
- each loan binding has the declared parent binding;
- labels match the declared modes.

A binding names an edge in Fₘ. Naming an edge does not add a pointer. The
binding forest records the structure that must already be present in Fₘ.

When a node is consumed by a jump, its complete slot trees are moved into
Fₘ. Their roots become persistent root bindings and their descendants retain
their modes and parent links. Thus the binding forest of a command is obtained
by disjoint union of the capture forest and the argument forest.

No unnamed edge should remain in Fₘ when a command starts. Before a jump, all
edges of the old binding forest must be consumed, discarded, or placed inside
the continuation or message being invoked. This is a linear resource
discipline, not a garbage-collection convention.

## Node construction

A node is built from a selection of whole trees already present in the active
mutator's forest. For each persistent slot of the destination shape, the
selected tree must have the same mode, and its internal slots must match the
corresponding part of the destination slot forest. All descendants of a
selected root move with it; a tree cannot be split during a move.

Construction is a composite operation made from heap primitives:

1. Allocate a fresh empty node n.
2. Create a fresh `mutates` root from m to n.
3. Take a leaf `borrows+mutates` loan to n.
4. Use whole-tree `give` operations to move the selected trees from m into n.
5. Discard the loan. The `mutates` root is now a leaf again.

The result is a binding to the fresh node whose mode is `mutates`. Other
modes for referring to the node are obtained later by the ordinary loan,
sharing, and ownership operations. The same construction is used for closure
nodes, tagged data, and jump messages.

Construction never creates a loan inside the new node. Loans already present
in a moved tree remain below the same support root, and their H3 support is
preserved by the move. This is why a closure can hold a persistent data
structure and a supported loan into that structure, but cannot capture a bare
loan whose support remains in the caller.

For example, a return closure may declare one `mutates` root slot and one
`borrows` slot below it. The caller derives the loan from the persistent root,
then gives the whole root-plus-loan tree to the closure node. The persistent
data structure and its supported loan now both live in the closure. Consuming
the closure later takes that whole tree back into the active frame.

## Cloning

The continuation calculus uses the recursive mode-aware `clone` operation
specified in [`clone-drop.md`](clone-drop.md). It is a library operation over
the heap primitives, not a continuation-calculus primitive.

Starting from a leaf `borrows` pointer to a tagged node, `clone` produces a
fresh uniquely owned node with the same symbol and structurally matching slot
forest. Every visited pointer of the source must be mutably clear, as defined
in the library. In particular, cloning a tree with an outstanding
`borrows+mutates` loan under a visited pointer is forbidden while that tree is
being mutated.

The clone's payload and support-forest correspondence, its construction from
heap primitives, and its proof obligations are all specified in
[`clone-drop.md`](clone-drop.md). The continuation calculus only relies on the
fact that a clone has the same symbol and slot forest and is independently
owned.

## Consuming a node

Consuming a node means taking all of its slot trees and then destroying the
empty node. Let n be a node to which the mutator has a `mutates` root. To
consume n:

1. Make the root a leaf by disposing of any old boundary loans if necessary.
2. Take a leaf `borrows+mutates` loan to n.
3. For each persistent root of n's slot forest, use whole-tree `take` to move
   that tree from n into Fₘ.
4. Discard the loan to n.
5. Free n using its now-leaf `mutates` root.

The moved trees become bindings in Fₘ. Their labels and internal parent links
are unchanged. If n has no slots, only the freeing steps are needed.

For a node reached through a `shares`, `borrows`, `borrows+shares`, or
`borrows+mutates` pointer, the node is not consumed in place. It is cloned by
a `borrows` pointer and the clone is consumed. In particular, a mutable loan
does not give permission to destroy the loaned node; it only permits mutation
of the node while the loan is repaid.

## Jumps

A jump supplies two nodes: a continuation c and a tagged message a. The
target node c supplies the capture slots. The message symbol supplies the
case tag, and the message slots supply the arguments.

The active mutator m is a third node, distinct from both c and a. It is the
execution root: a jump changes its control state and replaces its local
pointer forest, but m retains its identity and is never consumed. The
continuation and message nodes are values held in Fₘ; they are consumed or
cloned and their trees are transplanted into Fₘ. A pivot-based model in which
the continuation itself becomes the active node is a different control
mechanism and is deferred with the other `pivot` features.

For each of c and a, determine whether the active mutator has unique mutable
ownership through a leaf `mutates` root. If so, obtain the node's trees by
consumption. Otherwise obtain a `borrows` pointer to the node, clone it, and
consume the clone. The original remains unchanged in that case.

The jump then:

1. selects the case of the symbol of c indexed by the symbol of a;
2. moves the capture trees and argument trees into Fₘ as the new binding
   forest;
3. removes the old frame by consuming, discarding, or dropping every edge
   that is not part of the new capture and argument forest;
4. transfers control to the selected command.

The order in which the old frame is cleaned up may be chosen so that all
operations use leaf pointers. Loans are discarded, `shares` roots are
discarded, and remaining `mutates` trees are recursively dropped. This is a
derived cleanup sequence built from the heap primitives.

In the initial calculus, the trees supplying c and a are required to be
disjoint before the jump. This avoids having one operand nested inside the
other while still covering fresh messages and ordinary first-class
continuations. Nested or overlapping jump operands can be added later using
the support-forest ordering.

The jump establishes the call convention: captures and arguments retain the
modes declared by their symbol shapes. A jump through a shared node therefore
works only on the cloned copy; sharing the node does not grant mutable access
to its captures.

## Primitive operations and mode checking

The remaining commands correspond to the heap primitive operations. Each has
an explicit source mode and permitted result modes:

- borrowing a persistent root, dereferencing, reborrowing, and copying a
  `borrows` or `borrows+shares` loan;
- demoting a loan to `borrows`;
- fixing a leaf `mutates` root and sharing a leaf `borrows+shares` loan;
- reading and writing through a leaf loan, with writing requiring
  `borrows+mutates`;
- discarding a loan or a `shares` root and freeing an empty `mutates` node;
- construction and consumption as defined above;
- recursive `clone` and `drop` from the heap library;
- jumping as defined above.

A mode checker takes as input a binding forest and checks that each command's
required leaf pointers, labels, parent links, and mode transitions are
present. It can also check that affine bindings are used at most once, while
copyable loans are duplicated only by the permitted copy rule. At a jump it
checks that the old binding forest can be completely transferred or cleaned
up and that the new capture and argument forests match the target shapes.

The mode checker does not inspect payload types or the implementation of
symbols. Its only static information about a symbol is its slot forest. Some
heap operations also inspect the forest of a target node, for example to
check that a selected outgoing pointer there is a leaf. Those conditions are
local to the target node and can initially be runtime side conditions of the
operation. Proving that they hold statically would require an effect or type
system, not a mode checker over the current frame alone.

## Heap realization and proof obligations

The intended realization maps each complete calculus node to a heap node whose
payload is its symbol and whose edge in slot i has label μτ(i) and parent
pτ(i). A binding forest maps injectively to the edges of Fₘ, preserving modes
and parent links.

Every calculus step is a finite sequence of heap primitives and is atomic with
respect to other mutators. The following lemmas are required.

- **Construction.** Allocating and filling a node from whole trees preserves
  H1–H5 and produces a complete node of the declared shape.
- **Consumption.** Taking every root tree of a complete node and freeing the
  empty node preserves H1–H5 and exposes exactly the node's slot forest.
- **Jump.** Every jump consists only of valid heap steps, leaves the selected
  case's bindings in Fₘ, and leaves no old bindings behind.
- **Mode soundness.** If a command passes the mode checker, every heap
  primitive it invokes satisfies its local preconditions. The heap model's
  preservation proofs then establish all heap invariants.

Construction and consumption have direct proofs from the corresponding
whole-tree operations and H2/H3. Recursive clone and drop preserve the
invariants by the results in [`clone-drop.md`](clone-drop.md). The linear,
frame-cleaning discipline for jumps remains to be written in full.

## Open issues

- Decide whether the disjoint-operand restriction on jumps should remain in
  the first version or be replaced by an explicit ancestry condition.
- Determine which target-node leaf conditions the mode checker can establish
  statically and which remain local runtime checks.
- Give the concrete command syntax and judgement forms for mode checking; the
  present draft defines the semantic constraints and heap realization.

## Deferred features

The following are deliberately outside the first version:

- capturing a bare loan whose persistent support stays outside the closure;
- invoking a shared continuation without cloning it;
- overlapping or nested continuation and message operands;
- `pivot`, coroutines, generators, and multiple mutators;
- payload types and the distinction between code symbols and constructors;
- exceptions, ground values, and higher-level data types.

Ordinary functions are not forms of the continuation calculus. The lambda
calculus will compile functions, returns, and tail calls using explicit return
continuations and generated message symbols, as explored in the archive.
Control-flow features that cannot be expressed with jumps alone will be
exposed as built-in primitives whose implementations use heap operations such
as `pivot`.

