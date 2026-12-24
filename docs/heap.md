# Lightly-Soiled Lambda Calculus: Design

Status: working draft; heap model and invariants under development.

This document records the mathematical model and invariants of LSLC. It begins
with the heap graph and its loan invariants. The continuation calculus and
lambda calculus are documented separately in
[`continuations.md`](continuations.md) and
[`lambda-calculus.md`](lambda-calculus.md).

## Motivation for the five modes

The three-mode design can describe a loan, but it cannot record what a
mutable loan must be repaid with. This matters for arrays: a mutable slice
loan should have to be repaid by a value at the same memory address and of the
same length. A `borrows+mutates` pointer can record that obligation explicitly.

The five modes also distinguish the authority to create a persistent share
from ordinary read-only access. A `borrows+shares` pointer permits the
reference count to be incremented and the reference upgraded to a persistent
`shares` pointer.

## Heap graph

**Definition 1 (Heap graph).** A heap graph H consists of:

- a finite set V of nodes.
- a distinguished set Mutator ⊆ V.
- for every node u ∈ V, a finite set slots(u). An **edge** is a pair (u, i)
  with i ∈ slots(u). The source src(e) of an edge e = (u, i) is u. Let Eᵤ be
  the set of edges with source u, and let E = ⋃ { Eᵤ | u ∈ V }.
- every edge e has a target tgt(e) ∈ V, with tgt(e) ∉ Mutator, and a label
  drawn from {`mutates`, `shares`, `borrows`, `borrows+mutates`,
  `borrows+shares`}, written label(e). An edge is **persistent** iff its label
  is `mutates` or `shares`; otherwise it is a **loan**.
- for every node u ∈ V and every loan e ∈ Eᵤ, there is a parent edge
  parent(e) ∈ Eᵤ; persistent edges have no parent. The parent relation is
  acyclic; therefore it organises Eᵤ into a forest Fᵤ, called the **support
  forest** at u. The roots of Fᵤ are exactly the persistent edges.

Note that the edges are not merely a subset of V × V; distinct edges may
have the same source and target, and can have different labels and parents.

Let **ancestor** be the transitive closure of parent, and let **descendant** be
the reverse of ancestor. We write **ancestor-or-self** when equality is
permitted. An edge is a **leaf** of Fᵤ if it is not the parent of another edge.

A **path** is a sequence of edges such that the target of each edge is the
source of the next edge. The heap graph is defined to be acyclic: there is no
non-empty path from a node to itself.

A **persistent path** contains no loan edges. A **`mutates`-path** consists
entirely of `mutates` edges. A **`shares`-path** is any other persistent path;
i.e. one that contains at least one `shares` edge. A **`shares`-ended path** is
a persistent path whose final edge is `shares`.

The support forests induce a lexicographic relation on paths from the same
source node to the same target. Compare two distinct paths from a node u to
the same target at the first edge where they differ; if one of those edges is a
descendant of the other, the path through the descendant edge is the
**descendant** of the other path, and otherwise the paths are incomparable.

### Intuition

An edge u → v represents a pointer stored in u and referring to v. The label
belongs to the pointer, not to the target node.

| Label | Notation | Persistent? | Meaning |
|---|---:|---:|---|
| `mutates` | * | yes | Mutable ownership pointer. An all-`mutates` path from a mutator grants unique ownership; under a shared ancestor it confers no mutation permission. |
| `shares` | $ | yes | Persistent shared ownership. It can be used to create read-only and shared loans. |
| `borrows` | & | no | Temporary read-only access. It is sufficient to clone the value and produce a `mutates` pointer to the copy. |
| `borrows+mutates` | &* | no | Temporary exclusive access used to mutate a value. It must eventually be repaid according to the loan's protocol. |
| `borrows+shares` | &$ | no | Temporary access sufficient to increment the reference count and obtain a persistent `shares` pointer. |

Access permission depends on the whole path, not just the final edge. In
particular, in a path u →ₛ v →ₘ w, the second pointer behaves like a `shares`
pointer for read-only access when the value is reached from u: it conveys
no mutation permission. It remains a `mutates` edge in the graph, while the
whole path is a `shares`-path because it contains a `shares` edge.

This is the lazy interpretation of the `fix` operation (described below) which
turns a `mutates` pointer into a `shares` pointer. The heap graph does not need
to be rewritten recursively when a node becomes shared; just the first label
is enough. However, the path u →ₛ v →ₘ w is not `shares`-ended, so it does not
confer the authority to create a persistent `shares` pointer to w.

For now, pointers point to whole nodes. Mutable slices may later require
pointers to ranges or places within a node; the invariants should be written so
that this refinement can be made without changing their meaning.

## Reference counts

**Definition 2 (Reference count).** The reference count of a node v is the
number of incoming persistent pointers:

rc(v) = |{ e ∈ E | tgt(e) = v and label(e) ∈ {mutates, shares} }|.

Parallel edges are counted separately. Loan pointers do not contribute to the
reference count. Mutators are roots and have no incoming edges.

There is no separate garbage-collection operation. A mutator cannot discard a
pointer except by one of the explicit primitive operations in this design, and
those operations preserve the invariant that every non-mutator has positive
reference count. Consequently, there is no garbage to collect.

## Heap invariants

The following invariants are intended to hold after every atomic execution
step.

### H1: Graph shape, roots, and no garbage

The heap graph is finite and acyclic. Every mutator has no incoming edges. For
every node v,

rc(v) = 0 ⇔ v ∈ Mutator.

### H2: Unique mutation ownership

Every `mutates` edge is the unique incoming persistent edge of its target.
Thus the target of a `mutates` edge has no incoming `shares` edge or other
incoming `mutates` edge, and has reference count 1.

This holds even when the source of the `mutates` edge is reached only through
a shared ancestor. Such an edge confers no mutation permission, but its target
is still uniquely owned. In particular, no `borrows+shares` loan can be made to
that target: by H3 below its supporting path would be `shares`-ended, requiring
an incoming `shares` edge.

### H3: Support forest and local loan support

For every node u and every pair of pointers e, f ∈ Eᵤ with f an
ancestor of e, there is a persistent path from tgt(f) to tgt(e).
This is the strong support condition supplied by the forest.

In addition, for every loan edge e from a node u to a node v, let r be
the root of the tree of Fᵤ containing e. Then r is a persistent pointer,
and there is a supporting persistent path from u to v that starts with r
and continues with a persistent path from tgt(r) to v. The mode of this
path constrains the label of e:

- if e is `borrows`, the supporting path is any persistent path;
- if e is `borrows+mutates`, the supporting path is a `mutates`-path; and
- if e is `borrows+shares`, the supporting path is a `shares`-ended path.

The supporting path starts at the source of the loan and has the same end node
as the loan edge; H3 does not depend on how u itself is reached. The loan
edge is a descendant of the first edge of its supporting path in Fᵤ. In
particular, the supporting path for a `borrows+mutates` pointer contains only
`mutates` edges and no loan edges, so a mutable loan can only be taken from a
node with an exclusively mutable path to the target. Likewise, a supporting
path with an earlier `shares` edge is insufficient for a `borrows+shares`
loan if its final edge is `mutates`.

### H4: Loan-path support

Every path from a node u to a node v that contains a loan pointer has at
least one persistent supporting path from u to v of which it is a
descendant.

Other persistent paths from u to v are unrelated and need not be
comparable with the loan path. This is the path-level consequence of H3:
replacing each loan edge in a path by a supporting persistent path produces a
persistent path whose first difference from the original is at its first loan
edge. That loan edge is a descendant of the first edge of its support by H3, so
the original path is a descendant of the supporting path.

### Node classes

A node is **mutable** if it is a mutator or is reachable from a mutator by a
non-empty `mutates`-path. A node is **shared** if it is reachable from a
mutator by a `shares`-path.

**Lemma 1 (partition).** Every node is either mutable or shared, and no node is
both.

*Proof.* A mutator is mutable by definition. Any other node v has
rc(v) > 0 by H1, so it has an incoming persistent edge.
Following incoming persistent edges backwards terminates at a mutator because
the graph is finite and acyclic. The resulting persistent path is either a
`mutates`-path or contains a `shares` edge, so v is mutable or shared.

For disjointness, suppose v has both a `mutates`-path P and a
`shares`-path Q from mutators. If the last edge of Q is a `shares`
edge, H2 applied to v gives a contradiction. Otherwise the last edge of
Q is a `mutates` edge, so H2 says it must be the final edge of P.
Removing that final edge from Q leaves a `shares`-path to the predecessor
of v, which is also on P. Repeating this argument backwards along
P would give a `shares`-path into a mutator, contradicting H1.

These classes are respected by loans:

- If u borrows+mutates v, then u and v are both mutable or both
  shared.
- If u borrows+shares v, then v is shared, and indeed is reached
  from u by a `shares`-ended path.
- If u borrows v and u is shared, then v is shared. If u is
  mutable, v may be mutable or shared.

Each follows by concatenating a path from a mutator to u with the supporting
path from u to v supplied by H3. In particular, a `borrows+mutates`
edge in the shared class lies below a shared path and does not confer mutation
permission; it can only be an effective mutation in the mutable class. These
facts narrow the cases that H5 needs to consider, but do not replace it.

### H5: Overlapping loans and mutable access

Two pointers overlap when there is a (possibly empty) `mutates`-path from the
target of one to the target of the other, in either direction. The definition
will later be refined to cover ranges and places inside nodes, such as slices.

H5 consists of two conditions:

- Every ancestor of a `borrows+mutates` pointer is labelled `borrows+mutates`
  or `mutates`.
- For any two distinct pointers e, f ∈ Eᵤ with labels in {`mutates`,
  `borrows`, `borrows+mutates`}, if at least one of them is `mutates` or
  `borrows+mutates`, and if their targets overlap, then one is an ancestor of
  the other in Fᵤ.

Consequently, two overlapping `borrows+mutates` pointers cannot both be leaves,
and a `borrows+mutates` pointer cannot be a leaf while an overlapping
`borrows` loan is present: the mutable pointer has that loan as a descendant,
so it is not a leaf.

An overlapping `borrows` loan is a descendant of the mutable loan, while two
overlapping mutable loans are merely required to be comparable, with the inner
loan the descendant. Requiring each of two mutable loans to be an ancestor of
the other would be contradictory.

A shared descendant is not part of the source's mutable ownership: mutating the
source can change its `shares` edge, but cannot mutate the shared target. If a
loan into that shared subtree is obtained by dereferencing a mutable loan, the
support forest already places the new loan below it, so the leaf rule suspends
the mutable loan while the descendant loan exists. An independently supported
loan to the shared target does not conflict with mutating the source.

## Mutator model

A mutator is an active root node. Its state consists of a control state and
its local pointers, which are its outgoing edges Eₘ; their support
structure is the forest Fₘ. In addition, the mutator has an implicit
`borrows+mutates` pointer to itself. This virtual pointer is not an edge of
Eₘ, and does not appear in Fₘ. It gives the mutator authority to
borrow from its local persistent pointers, to dereference its local loans, and
to manipulate pointers of a node it can mutably borrow.

Mutators are the only agents that take steps. Each step is atomic and local to
one mutator. A step may inspect the forest Fₘ of the mutator and the
forest Fᵤ of the node it is mutating; it must not search the rest of the
graph or compute global reachability. The support forest is **per-node**:
every forest operation below modifies exactly one Fᵤ at a time.

## Support forests and forest operations

For an edge e, write children(e) for the edges f with parent(f) = e. A
pointer is a **leaf** if it has no children in its forest. All roots of Fᵤ are
persistent, so every loan is a descendant of a persistent root and has a
parent.

**Leaf rule.** A step that uses a pointer requires it to be a leaf. This
includes reading, writing, borrowing, dereferencing, reborrowing, copying,
demoting, fixing, sharing, cloning, taking, and freeing. There are two
exceptions: discarding a loan may be applied to a non-leaf edge, and giving a
pointer may move a non-leaf edge together with its descendants.

**Splicing a loan.** To discard a loan e ∈ Eᵤ:

- if e is a leaf, remove it from Fᵤ;
- if e is not a leaf, let p = parent(e) and replace
  every child c of e in Fᵤ by a child of p. Then remove e.

The parent p is defined because e is a loan. This splices the children
of e onto its parent. It does not change the ancestor relation between any
two edges that remain in Fᵤ. It is therefore the standard operation for
discarding any loan (`borrows`, `borrows+mutates`, or `borrows+shares`), and it
is why a non-leaf loan can be discarded without orphaning its descendants.

**Attaching a loan.** To insert a new loan e into Fᵤ, choose a parent
p ∈ Eᵤ and add a fresh edge with no children as a child of p. The
parent p must be a leaf if the operation is using p as a pointer. If
the operation is a copy, the new edge is inserted as a sibling of the copied
leaf. The insertion must satisfy the mode check and the conflict check below.

Ancestor support is preserved by concatenation. If a new loan e is
attached under p and there is a persistent path from tgt(p) to tgt(e),
then for every ancestor f of p the path from tgt(f) to tgt(p) followed
by the path from tgt(p) to tgt(e) is a persistent path from tgt(f) to
tgt(e). This is the local mechanism behind H3.

## Mode checks

The mode of a loan is constrained by the persistent path that supports it.
Recall from H3 that a loan is a descendant of a root, and its corresponding
persistent path from the source of the loan to its target has the following
form:

- `borrows` is supported by any persistent path;
- `borrows+mutates` is supported by a `mutates`-path;
- `borrows+shares` is supported by a `shares`-ended path.

A path is **mutable** if it contains no `shares` edge, and **shared** if it
contains at least one `shares` edge. A `shares`-path whose final edge is
`mutates` is shared, but it is not `shares`-ended. A locally supported
`borrows+mutates` pointer whose source lies below a `shares` edge is valid
under H3, but it is not an effective mutation: the path from the mutator is
shared. The same applies to outgoing `mutates` edges below a `shares` edge.

For a step that creates a loan, the new loan's mode must be compatible with
the effective path from the mutator to the target. The heap model records this
as a mode precondition; the continuation calculus will check that the mode
annotation on the source pointer is not stronger than the effective mode. In
particular, `borrows` is always permitted, `borrows+mutates` is permitted only
on a mutable path, and `borrows+shares` only when the supporting path is
`shares`-ended.

## Overlap and conflict check

By H5, two loans overlap when there is a (possibly empty) `mutates`-path from
the target of one to the target of the other, in either direction. The relation
will be refined for slices and ranges.

Before inserting a loan e with target v into Fᵤ, the following
check must hold against every existing loan q in Fᵤ whose target
overlaps v:

- If e is `borrows+mutates`, no such q may be `borrows` or
  `borrows+shares`. This is the operational rule that it is not possible to
  make a mutable loan of something which is already loaned for reading.
- If e is `borrows+mutates` and q is `borrows+mutates`, then q must
  be an ancestor of the new edge e (equivalently, q is the parent of
  e or an ancestor of its parent).
- If e is `borrows` or `borrows+shares`, and q is `borrows+mutates`,
  then q must be an ancestor of e.

All other pairs are compatible: in particular, two read-only loans may overlap,
and a new read-only loan may be nested inside an existing mutable loan. When
the new loan is attached to a parent p, the check "q is an ancestor of
e" means q = p or q is an ancestor of p. This is an inspection of the local
forest once an overlapping q has been identified. Identifying all overlapping
loans is a mode-checking precondition supplied to the step, rather than a
heap-graph search performed by the mutator.

If a mutable loan is created as a child of a read-only leaf, the mode check
rejects it. If a mutable loan is created as a child of a mutable leaf, the
conflict check rejects it whenever an overlapping read loan exists anywhere in
Fᵤ. A read loan created while a mutable loan exists is a descendant of the
mutable loan; it is the read loan that becomes the leaf and the mutable loan
that becomes suspended. So the mutable loan cannot be used while the read loan
exists, and after the read loan is discarded the mutable loan is a leaf again.
This is the no-bypass rule.

## Local operations

All operations below are atomic. The source forest is the forest of a mutator
m unless another node is named.

### Allocation and freeing

**Allocation.** Choose a fresh node w ∉ V and a fresh slot for a
pointer from m. Add w to V with no outgoing edges. Add a `mutates`
edge e : m → w in the fresh slot as a new root of Fₘ. The new node is
not a mutator.

**Freeing.** Let e be a leaf `mutates` root of Fₘ pointing to a node v
with Eᵥ = ∅ and rc(v) = 1. Remove e and v.
Because e is a leaf, it has no descendants; because v has no outgoing
edges, Fᵥ is empty.

**Dropping a node.** Freeing a node with outgoing pointers is a composite
operation: use a mutable loan to the node to take or discard its children, and
then free the node. This is the recursive `drop` operation; it is a sequence of
the primitive steps in this section, not a single step.

### Loans and borrowing

**Loan from a persistent root.** Let p be a leaf root of Fₘ, pointing
to v, and let L be a loan mode. If p is `mutates`, then L is
`borrows` or `borrows+mutates`; if p is `shares`, then L is `borrows`
or `borrows+shares`. Attach a fresh leaf edge e : m → v with mode L
as a child of p. Apply the conflict check to e. The root p is now
not a leaf and is suspended.

**Dereference.** Let p be a leaf loan in Fₘ pointing to u, and let
f ∈ Eᵤ be a leaf pointer from u to v. Choose a loan mode L for the new
edge. Add a fresh leaf edge e : m → v with mode L as a child of p. Apply
the conflict check. Let R be the persistent path from u to v given by f
itself if f is persistent, or by f's supporting path if f is a loan. The
supporting path for e is p's supporting path followed by R. The mode L is
chosen as follows:

- `borrows` is always permitted;
- if f is `shares` or `borrows+shares`, L may also be `borrows+shares`,
  irrespective of the mode of p;
- if f is `mutates` or `borrows+mutates` and p is `borrows+mutates`, L may
  also be `borrows+mutates`;
- no other mode is permitted.

The `borrows+shares` choice makes the supporting path `shares`-ended. The
`borrows+mutates` choice makes it a `mutates`-path, because p's support and
R are both `mutates`-paths.

**Reborrowing.** Reborrowing is a special case of borrowing: if p is a
leaf loan in Fₘ, attach a fresh leaf loan e with the same target as p as
a child of p. The mode L must be permitted by p's mode: a
`borrows` may be reborrowed as `borrows`; a `borrows+mutates` may be reborrowed
as `borrows` or `borrows+mutates`; and a `borrows+shares` may be reborrowed as
`borrows` or `borrows+shares`. Apply the conflict check to the reborrow.

**Copying a loan.** Let p be a leaf loan of mode `borrows` or
`borrows+shares`, and let q = parent(p). Add a fresh leaf
e as another child of q with the same target and mode as p. The
source p remains a leaf, and both copies remain leaves. This operation is
available only for the two modes that are not affine.

**Demotion.** Let p be a leaf loan of mode `borrows+mutates` or
`borrows+shares`. Change its label to `borrows` in place. The forest position
is unchanged.

### Access, clone, and sharing

**Reading.** Let p be a leaf loan of any mode, pointing to v. Reading
returns the payload of v. It does not modify the graph.

**Writing.** Let p be a leaf loan of mode `borrows+mutates`, pointing to v,
and suppose the path from the mutator to v is mutable. Writing replaces the
payload of v with the new value. It does not modify the graph. If the
pointer lies in a shared path, it is not an effective mutable loan and
cannot be used for writing.

**Cloning.** Let p be a leaf `borrows` loan pointing to v. Allocate a
fresh node w with the same payload as v and add a fresh `mutates` root
to w in Fₘ. The source pointer remains a `borrows` loan. If the node
type has outgoing pointers, cloning its contents is a recursive sequence of
clones, reads, and gives; the primitive step above is the copy of one empty
node.

**Fix.** Let p be a leaf `mutates` root of Fᵤ pointing to v. Change
the label of p to `shares`. The forest position is unchanged (it remains a
root), and the reference count of v is unchanged. Fix is shallow: the
`mutates` pointers of v are not rewritten; they become shared lazily under
the new `shares` path. A `mutates` child of v therefore lies on a `shares`
path that ends in `mutates`, so the child cannot acquire a separate `shares`
owner through that path. Because p is a leaf, it has no descendants to
reparent.

**Sharing.** Let p be a leaf `borrows+shares` loan in Fᵤ pointing to v.
Remove the parent link from p to its parent, and change p's label to
`shares`. The edge p is now a root of Fᵤ and remains a leaf. The reference
count of v increases by one, because the loan has become a persistent
pointer.

### Discarding and moving pointers

**Discarding a loan.** Let p be any loan edge. If p is a leaf, remove it.
If p is not a leaf, splice it onto its parent as described above and remove
it. The reference count is unaffected. This is the explicit exception to the
leaf rule; it is the only operation allowed on a non-leaf loan.

**Discarding a `shares` pointer.** Let p be a leaf `shares` root of Fᵤ
pointing to v. If rc(v) > 1, remove p and decrease rc(v) by one. If
rc(v) = 1, change the label of p to `mutates`; the reference count is
unchanged.

**Taking a pointer.** Let p be a leaf `borrows+mutates` loan in Fₘ
pointing to u, and let e be a leaf edge of Fᵤ pointing to v. The mutator
takes e from u:

- remove e from Fᵤ;
- add a fresh edge e′ in Fₘ with the same target v and label as e;
- if e is persistent, e′ is a new root of Fₘ;
- if e is a loan, e′ is a child of p and the conflict check is applied.

If e is persistent, its reference count is unchanged because the incoming
persistent edge moves from u to m. If e is a loan, its mode is preserved
and its support is the concatenation of p's support and the support of e
in Fᵤ. The parent p becomes non-leaf when e is a loan.

**Giving a pointer.** Let p be a leaf `borrows+mutates` loan in Fₘ
pointing to u, and let e be any edge of Fₘ pointing to v. The pointer e need
not be a leaf. If e is a loan, let q = parent(e). The recipient must be the
parent's target, so u = tgt(q), and the two targets must differ: u ≠ v. The
mutator gives e to u:

- remove e and its whole support subtree from Fₘ;
- replace that subtree in Fᵤ by a corresponding subtree with source u, whose
  root is a fresh edge e′ : u → v with the same target and label as e;
- if e is persistent, e′ is a new root of Fᵤ;
- if e is a loan, choose a parent r ∈ Eᵤ and attach e′ as a child of r; the
  destination r must be a leaf and must satisfy the support and conflict
  checks;
- the children of e become children of e′, and their descendants retain their
  parent relations.

The support and conflict checks apply to every moved loan edge inserted into
Fᵤ, including e′ when e′ is a loan.

The parent witness r is still needed. The restrictions u = tgt(q) and u ≠ v
ensure by H3 that a persistent path from u to v exists, but not which edge
of Eᵤ begins it. The step takes r from the mode-checked program rather than
searching the heap graph.

The resulting graph must remain acyclic. For the leaf cases this follows from
the acyclicity of the original graph and the uniqueness of the ownership path.
The general case, including a moved support subtree, is one of the proof
obligations in the next section.

The pointer taken must be a leaf, so that its subtree is not lost. The pointer
given need not be a leaf: its children move with it to the recipient forest.

## Local axioms and proof obligations

The operations in the previous section are the local operational axioms. Each
step inspects only the forest Fₘ of the mutator and the forest Fᵤ of
the node it is mutating, together with the target's reference count and the
number of its outgoing pointers. No step searches for a global path or computes
reachability.

The principal proof obligations are:

- **Preservation of the forest.** An ordinary insertion adds a leaf, and giving
  moves a support subtree without changing its internal ancestor relations.
  Discarding removes a leaf or splices a loan, and `splice` preserves the
  ancestor relation among all remaining edges. Removing a subtree during a give
  likewise preserves ancestor relations among the edges left in the source
  forest. This is the structural part of H3.
- **Leaf discipline and no bypass.** Only a leaf may be used, except for
  discarding a non-leaf loan and moving a non-leaf loan or persistent pointer
  as part of a give. In particular, a mutable loan that has an overlapping read
  loan as a descendant is not a leaf and cannot be used.
- **Conflict ordering.** The conflict check on insertion preserves H5. In
  particular, a new mutable loan cannot be created when an overlapping read
  loan exists in the forest.
- **Mode support.** Every new loan must have the mode required by H3 and its
  supporting path. The heap model states this as a precondition; the
  continuation calculus must establish it from the static mode of the program.
- **Stability under sharing.** `fix` only changes a persistent root; it does not
  rewrite the target's outgoing pointers. Because it is applied to a leaf, it
  has no loan descendants. The target's `mutates` edges are interpreted as
  shared lazily because the path to them now contains a `shares` edge.
- **Freeing and shared references.** Freeing a leaf `mutates` pointer removes a
  node with no outgoing pointers and no other incoming persistent edges.
  Discarding a `shares` pointer either decreases a count that is still
  positive, or converts a uniquely owned shared pointer back to `mutates`.
- **No garbage.** Allocation gives the new node one incoming persistent edge;
  every other operation either moves a persistent edge or changes its label
  between `mutates`, `shares`, and a loan. Hence every non-mutator keeps
  positive reference count, and a node is removed only by `free`.

### Proof status

With the operational definitions in place, the invariants can be checked one
operation at a time. The current status is:

- **H1:** the finite, root, and reference-count parts are immediate from the
  allocation, free, sharing, and discard rules. Acyclicity of `take` is
  immediate because a mutator has no incoming edges: the moved edge cannot
  complete a path back to the mutator. Acyclicity of `give` for a loan still
  needs the argument that the destination node cannot be an ancestor of the
  pointer's target. Giving a non-leaf also requires showing that moving its
  support subtree cannot introduce a cycle. These should follow from H2 and
  the leaf rule, but have not been written out.
- **H2:** preserved by every operation. Allocation and cloning give a fresh
  node its sole incoming edge; taking and giving move a persistent edge without
  changing the number of incoming persistent edges at its target; and `fix`
  changes a `mutates` edge to `shares`. `share` cannot add a `shares` edge to
  the target of a `mutates` edge, since H3 requires a `borrows+shares` loan to
  have `shares`-ended support and hence an existing incoming `shares` edge.
  Finally, when `rc(v) = 1`, discarding a `shares` edge converts the sole
  incoming edge of v to `mutates`; this affects no descendant edge.
- **H3:** the per-node forest part is now a local consequence of the insertion
  and splicing rules: a new loan is attached under an existing ancestor, and
  splicing preserves all ancestor relations among remaining edges. The
  mode-specific part requires the effective path of the new loan. That
  information is not currently stored in the forest, so the local rule only
  states it as a precondition. A per-pointer effective mode or a mode check
  supplied by the continuation calculus is needed to make it operational.
- **H4:** follows from H3 by the path-replacement argument already given.
- **H5:** the conflict check enforces the ordering relation for every insertion,
  and splicing preserves the ancestor relation among remaining edges. The
  no-bypass property follows from the leaf rule together with the prohibition
  on creating a mutable loan while an overlapping read loan exists. Overlap is
  mutable-ownership reachability between targets, so the required check against
  every overlapping loan is part of the mode-checking precondition.
- **No garbage:** every operation preserves the reference-count condition, so
  there is no separate garbage-collection step.

The definitions above are therefore complete as local state transitions. The
principal remaining gap is the mode-specific part of H3: `shares`-ended
support is a precondition here, but establishing it from the program's static
modes still needs an operational notion of the effective path.

## Points still to settle

- **Effective mode in local rules.** A `borrows+mutates` or `mutates` edge
  below a `shares` edge is not an effective mutation. To decide `write`,
  `give` support, and whether a `borrows+shares` supporting path is
  `shares`-ended locally, the mutator needs to know the effective mode and
  final label of the path. The options are to carry an effective mode on each
  local pointer or to let the continuation calculus perform the check. This
  choice should be settled before the proof is formalised.
- **Giving a loan pointer.** When a loan is given to a node, the destination
  now has to be the target of the loan's parent, with different targets for
  the loan and its parent. This guarantees a nonempty persistent path from the
  destination to the loan's target, but the first edge r of that path is still
  a witness rather than something the step can find locally. The rules that
  produce this witness and check a moved subtree remain to be written. Under
  current H5 and the leaf rule, a `borrows+mutates` loan cannot satisfy these
  conditions while the recipient is reached by a leaf `borrows+mutates` loan
  p: p and the loan would overlap and have to be comparable, but p cannot be
  an ancestor of e and e cannot be an ancestor of p.
- **Acyclicity of `give`.** A persistent pointer given to a node could in
  principle point back into the node's descendant subtree. The leaf rule and
  unique ownership should prevent this for mutable pointers, but the general
  shared case, and the case where a given non-leaf moves its support subtree,
  need a proof or an explicit local acyclicity condition.
- **Discharging conflict checks.** The conflict check is currently invoked for
  loans from persistent roots, dereferences, reborrows, takes, and gives.
  Some of these checks appear to follow from the modes and existing
  invariants. For example, `shares`-ended targets cannot overlap mutable
  targets by H2 and H3, and a new child of a leaf mutable parent that overlaps
  an existing loan is already forced by H5 to sit below that loan. A
  case-by-case classification is still needed; `give`, which inserts into
  another node's forest, requires particular care.
- Array slices will require a place-level refinement of overlap to ranges
  inside a node. Disjoint slices of the same node must remain incomparable so
  that they can be mutated concurrently, while partially overlapping slices
  must overlap. The model must also define what it means to repay a mutable
  slice at the same address and with the same length.
