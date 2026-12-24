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
The **tree rooted at** a persistent edge r of Fᵤ consists of r and all
descendants of r in Fᵤ.

A **path** is a sequence of edges such that the target of each edge is the
source of the next edge. The heap graph is defined to be acyclic: there is no
non-empty path from a node to itself.

A **persistent path** contains no loan edges. A **mutable path** contains no
`shares` edge, and a **shared path** contains at least one `shares` edge. A
**`mutates`-path** consists entirely of `mutates` edges. A **`shares`-path** is
a shared persistent path. A **`shares`-ended path** is a persistent path whose
final edge is `shares`.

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

`pivot` preserves the class of every node. Before the pivot, m and u are both
mutable, and after it m is still mutable because u has a `mutates`-path to m
via the reversed edge. Any `shares`-path from either old node to another node
still contains the same `shares` edge, so shared nodes remain shared and
mutable nodes remain mutable.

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
to manipulate pointers of a node it can mutably borrow. A mutator may also
pivot across a local leaf `mutates` pointer, transferring active status to its
target.

Mutators are the only agents that take steps. Each step is atomic and local to
one mutator. A step may inspect the forest Fₘ of the mutator and the
forest Fᵤ of the node it is mutating; it must not search the rest of the
graph or compute global reachability. The support forest is **per-node**:
apart from `pivot`, which removes one edge from Fₘ and adds one edge to Fᵤ,
every forest operation below modifies exactly one Fᵤ at a time.

## Support forests and forest operations

For an edge e, write children(e) for the edges f with parent(f) = e. A
pointer is a **leaf** if it has no children in its forest. All roots of Fᵤ are
persistent, so every loan is a descendant of a persistent root and has a
parent.

**Leaf rule.** A step that uses a pointer requires it to be a leaf. This
includes reading, writing, borrowing, dereferencing, reborrowing, copying,
demoting, fixing, sharing, cloning, taking, pivoting, and freeing. There are two
exceptions. Discarding a loan may be applied to a non-leaf edge. Also, a
whole-tree `take` or `give` uses only its authorising leaf pointer p, while the
moved tree may contain non-leaf edges.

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
leaf. The new loan must have a supporting persistent path of the kind required
by H3 for its label.

Ancestor support is preserved by concatenation. If a new loan e is
attached under p and there is a persistent path from tgt(p) to tgt(e),
then for every ancestor f of p the path from tgt(f) to tgt(p) followed
by the path from tgt(p) to tgt(e) is a persistent path from tgt(f) to
tgt(e). This is the local mechanism behind H3.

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
as a child of p. The root p is now not a leaf and is suspended.

**Dereference.** Let p be a leaf loan in Fₘ pointing to u, and let
f ∈ Eᵤ be a leaf pointer from u to v. Choose a loan mode L for the new
edge. Add a fresh leaf edge e : m → v with mode L as a child of p. Let R
be the persistent path from u to v given by f itself if f is persistent, or
by f's supporting path if f is a loan. The supporting path for e is p's
supporting path followed by R. The mode L is chosen as follows:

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
`borrows` or `borrows+shares`.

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

**Writing.** Let p be a leaf loan of mode `borrows+mutates`, pointing to v.
Writing replaces the payload of v with the new value. It does not modify the
graph.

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

**Taking a tree.** Let p be a leaf `borrows+mutates` loan in Fₘ pointing to
u. Choose a persistent root r of Fᵤ and let S be the whole tree rooted at r:
r together with all descendants of r in Fᵤ. The mutator takes S from u:

- remove every edge of S from Fᵤ;
- add to Fₘ a fresh tree S′ with source m, the same root target tgt(r), the
  same labels, and the same internal parent relations as S;
- the root r′ of S′ is a new persistent root of Fₘ, and every other edge of
  S′ is a loan with the corresponding parent in S′;
- p is unchanged and remains a leaf of Fₘ.

The analogue of the condition p ∉ S for `give` is automatic: p ∈ Eₘ while
S ⊆ Eᵤ. The new root r′ has the same label and target as r, so reference
counts are unchanged. Each moved loan edge has the same supporting persistent
path as before, with r′ substituted for r at the start.

**Giving a tree.** Let p be a leaf `borrows+mutates` loan in Fₘ pointing to
u. Choose a persistent root r of Fₘ and let S be the whole tree rooted at r:
r together with all descendants of r in Fₘ. Require p ∉ S. The mutator gives
S to u:

- remove every edge of S from Fₘ;
- add to Fᵤ a fresh tree S′ with source u, the same root target tgt(r), the
  same labels, and the same internal parent relations as S;
- the root r′ of S′ is a new persistent root of Fᵤ, and every other edge of
  S′ is a loan with the corresponding parent in S′;
- p is unchanged and remains a leaf of Fₘ.

Since S is a whole tree, p ∉ S ensures that the tree containing p is not
moved. It also prevents a cycle: no target of S can reach u, as shown in the
proof status below. Reference counts are unchanged because only the source of
the persistent root moves. The supporting persistent path for each moved loan
edge is again the same path, now starting at the new root r′.

### Changing the active mutator

**Pivot.** Let m be a mutator and let e : m → u be a leaf `mutates` edge in
Fₘ. Since e is persistent it is a root of Fₘ; since it is a leaf it has no
children. The mutator pivots on e:

- remove e from Fₘ and from its slot at m;
- replace m by u in Mutator, so m ceases to be a mutator and u becomes one;
- add a fresh edge e′ : u → m in a fresh slot at u, with label `mutates`, as
  a new leaf root of Fᵤ.

No pointer is transferred other than the reversal of e: Eₘ \ {e} remains at m
and Eᵤ remains at u. All other edge identities, labels, targets, and parent
links are unchanged. The reference count of u decreases by one and that of m
increases by one; no other node's reference count changes. The reverse
operation is a pivot on e′.

Under H1–H5 and the leaf rule, e is the only incoming edge of u. Any other
incoming persistent edge would contradict H2. Any incoming loan would need a
supporting persistent path ending at e; a source other than m would require a
path into the mutator m, contradicting H1, while a source equal to m would
put the loan below e in Fₘ, contradicting that e is a leaf. Hence removing e
leaves u with no incoming edges, as required for a new mutator, and m has the
unique incoming persistent edge e′.

## Local axioms and proof obligations

The operations in the previous section are the local operational axioms. Each
step inspects only the forest Fₘ of the mutator and the forest Fᵤ of
the node it is mutating, together with the target's reference count and the
number of its outgoing pointers. No step searches for a global path or computes
reachability.

The principal proof obligations are:

- **Preservation of the forest.** An ordinary insertion adds a leaf, and
  discarding removes a leaf or splices a loan; both preserve ancestor relations
  among remaining edges. Whole-tree `take` and `give` preserve all ancestor
  relations inside the moved tree and leave ancestor relations among all other
  edges unchanged. `pivot` removes a leaf root from Fₘ and adds a leaf root to
  Fᵤ, leaving every other parent relation unchanged. This is the structural
  part of H3.
- **Leaf discipline and no bypass.** Only a leaf may be used to authorise a
  step, except that discarding a non-leaf loan splices it out. Whole-tree `take`
  and `give` use only their authorising leaf p; the moved tree may contain
  non-leaf edges. `pivot` uses its leaf `mutates` edge e. In particular, a
  mutable loan that has an overlapping read loan as a descendant is not a leaf
  and cannot be used.
- **Conflict ordering.** The operation rules preserve H5 without an explicit
  conflict check. Ordinary loan insertions attach beneath the leaf they use,
  or as a sibling of a copied leaf, so any overlapping existing mutable or
  read loan is already forced to be an ancestor of the insertion point.
  Whole-tree moves preserve internal ordering; the cross-forest cases are
  covered in the H5 proof status below. `pivot` changes mutable ownership by
  reversing one leaf edge, and its target-overlap cases are also covered
  there.
- **Mode support.** The mode restrictions in the operation rules establish the
  H3 support requirement by induction. Root loans, dereferences, reborrows and
  copies either reuse a persistent support path or concatenate paths whose
  final label gives the required mode; whole-tree moves keep the same root
  label and persistent continuation. `pivot` adds only a persistent root whose
  target is the old mutator; it creates no loan and does not alter the support
  path of any existing loan. No global effective-mode precondition is needed.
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
  positive reference count, and a node is removed only by `free`. `pivot`
  swaps the reference counts of the old and new mutators between zero and one,
  preserving the reference-count condition.

### Proof status

With the operational definitions in place, the invariants can be checked one
operation at a time. The current status is:

- **H1:** the finite, root, and reference-count parts are immediate from the
  allocation, free, sharing, and discard rules. Acyclicity of `take` is
  immediate: the moved edges acquire source m, and no edge may target a
  mutator, so no path can return to m. For `give`, a cycle would require a
  target w of the moved tree S to reach u. By H4 such a path gives a persistent
  path from w to u; composing with the persistent path from v = tgt(r) to w
  supplied by H3 gives a persistent path v → u. If r is `shares`, this makes u
  shared, contradicting the `mutates` support of p. If r is `mutates`, the
  path v → u cannot contain a `shares` edge, since then u would be shared.
  Thus both m → v →* u and p's `mutates` support path end in `mutates`-paths
  from m to u. By H2 their backward chains of incoming persistent edges
  coincide, so their first edges out of m coincide: the root of p's tree is r,
  and p ∈ S, a contradiction. A self-loop u → u is likewise impossible: for
  the root this follows from H5 when r is `mutates` and from H2 when r is
  `shares`; for a descendant loan the label in {`borrows`,
  `borrows+mutates`} is excluded by H5 (which forces p into S), while
  `borrows+shares` would make u shared by H3. `pivot` is also acyclic: its
  new edge is u → m, so a cycle would require a path m →* u before the pivot;
  since e was the only incoming edge of u and m had no incoming edges, the only
  such path was e itself, which is removed. The root and reference-count
  conditions follow because u moves from rc = 1 to rc = 0 and m from rc = 0 to
  rc = 1.
- **H2:** preserved by every operation. Allocation and cloning give a fresh
  node its sole incoming edge; taking and giving move a persistent edge by
  changing only its source, preserving its target and the number of incoming
  persistent edges there; and `fix` changes a `mutates` edge to `shares`.
  `share` cannot add a `shares` edge to the target of a `mutates` edge, since
  H3 requires a `borrows+shares` loan to have `shares`-ended support and hence
  an existing incoming `shares` edge. Finally, when `rc(v) = 1`, discarding a
  `shares` edge converts the sole incoming edge of v to `mutates`; this affects
  no descendant edge. `pivot` replaces e : m → u, the unique incoming
  persistent edge of u, by e′ : u → m; because m was a mutator, m had no
  incoming persistent edge, so e′ is the unique incoming persistent edge of m.
- **H3:** the per-node forest part follows from the insertion, splicing, and
  whole-tree move rules. The mode-specific part follows by induction from the
  mode restrictions in the operations. A loan from a persistent root is
  supported by that root's persistent edge (a `shares` root for
  `borrows+shares`, a `mutates` root for `borrows+mutates`). At dereference,
  the new support path is p's support path followed by R, where R is f itself
  for a persistent f or f's supporting path for a loan f: an f labelled
  `shares` or `borrows+shares` gives a `shares`-ended R, while f labelled
  `mutates` or `borrows+mutates` together with a `borrows+mutates` p gives a
  `mutates`-path. Reborrowing and copying reuse the old support path, and a
  whole-tree move substitutes the corresponding moved root at the start of the
  same path. Demotion, fix, sharing and discarding preserve the remaining
  support paths. Converting the sole incoming `shares` root p to `mutates`
  is safe as well: a `borrows+shares` loan supported by p from the same
  mutator would have to be a descendant of p, which is impossible because p
  is a leaf; and no other mutator has a supporting path to p's source. If p
  is in Fᵤ for u ≠ m, deriving a `borrows+shares` loan through p would make
  the mutator's leaf pointer to u non-leaf, so u could not remain mutably
  accessible while that loan existed. Consequently, no global effective-mode
  information is needed to establish H3. In particular, a leaf
  `borrows+mutates` pointer in Fₘ has
  only `borrows+mutates` or `mutates` ancestors by H5, so its root is
  `mutates` and its support path is a `mutates`-path from m; such a pointer is
  always an effective mutable loan. `pivot` removes the leaf root e from Fₘ
  and adds the persistent leaf root e′ to Fᵤ, so no ancestor relation among
  remaining edges changes. No existing loan's supporting path uses e: a loan
  in the tree rooted at e would be a descendant of e, contradicting that e is
  a leaf, and a supporting path in another forest would have to pass through
  the mutator m, contradicting H1.
- **H4:** follows from H3 by the path-replacement argument already given.
- **H5:** preserved operation by operation. Allocation, free, discarding,
  splicing, demotion, fix and sharing remove or weaken edges without creating
  a new incomparable pair. A root loan, dereference or reborrow inserts a
  fresh leaf under a leaf parent p; a copy inserts a fresh leaf as a sibling
  of the copied leaf p. By H5 before the step, any existing overlapping loan
  with a label in {`mutates`, `borrows`, `borrows+mutates`} and at least one
  mutable pointer must already be an ancestor of p; because p is a leaf, this
  makes it an ancestor of the new edge as well (the parent in the first case,
  and an ancestor of the shared parent in the copy case). The mutable/shared
  partition plus H3 exclude overlapping `shares` or `borrows+shares` targets.
  Pairs of plain `borrows` loans are exempt, and copying `borrows+shares` lies
  outside H5's label set.

  Whole-tree `take` and `give` preserve all ancestry inside the moved tree.
  Every moved edge joins a fresh tree in the destination forest, so it is
  incomparable with every pre-existing edge there. Thus a violation could only
  arise from an overlap between a moved target w and a pre-existing target x
  in the destination forest.

  For `give`, p ∉ S means that p's tree and S have distinct persistent roots
  in Fₘ. If the moved root r is `mutates`, then before the move v = tgt(r)
  and u lie in distinct `mutates` branches from m, by H2. A mutable target of
  S lies in v's branch, while a mutable target of a pre-existing loan in Fᵤ
  lies in u's branch: H3 gives a persistent path from u to that target, and
  if it contained a `shares` edge the target would be shared rather than
  mutable. After r is re-sourced at u as a new root below u's old ownership
  branch, the v-branch and the old u-branches remain distinct branches under
  unique incoming persistent ownership (H2), so they cannot overlap. If r is
  `shares`, every target of S is shared; shared targets cannot overlap mutable
  pre-existing targets, pairs of plain `borrows` are exempt, and
  `borrows+shares` is outside H5.

  For `take`, the moved edges acquire source m. Since m has no incoming edges,
  no `mutates`-path between non-mutator nodes can use them, so any post-take
  overlap between a moved target w and a pre-existing Fₘ target x already
  existed before the move using only edges that remain. If r is `mutates` and
  w is mutable, H3 makes w a `mutates` descendant of u. Overlap with x before
  the move, together with H5 applied to p and the pre-existing pointer to x,
  forces x to be a `mutates` ancestor of u. Any pre-take `mutates`-path from x
  to w had to pass through r, which is removed from u by the take; and a path
  from w to x would have combined with the path through u to form a cycle with
  r, contradicting H1. If r is `shares`, every moved target is shared and the
  same mutable/shared partition argument applies. Hence no forbidden
  incomparable pair is created, and an explicit conflict check is unnecessary.

  For `pivot`, the leaf root e : m → u is removed from Fₘ and the leaf root
  e′ : u → m is added to Fᵤ. All comparability among pre-existing edges is
  unchanged in both forests. No pre-existing pointer in any forest has target
  u or m other than e, so the new edge e′ cannot create a new `mutates`-path
  between two pre-existing targets; removing e only removes paths. In Fᵤ the
  only new target is m. Let x be the target of a pre-existing Fᵤ pointer; H3
  gives a persistent path u → x. If x is mutable, that path is a
  `mutates`-path; the unique incoming persistent chain (H2) means any old
  `mutates`-path m →* x passed through u and hence through e, so it disappears
  after the pivot, while x →* m would require a path x →* u and create a cycle
  with u →* x, contradicting H1. If x is shared, it cannot overlap the mutable
  node m by the partition. Thus `pivot` creates no forbidden incomparable
  pair.
- **No garbage:** every operation preserves the reference-count condition, so
  there is no separate garbage-collection step.

The definitions above are complete as local state transitions, and the
conflict-ordering arguments no longer rely on a separate mode check or
conflict check.

## Points still to settle

- Array slices will require a place-level refinement of overlap to ranges
  inside a node. Disjoint slices of the same node must remain incomparable so
  that they can be mutated concurrently, while partially overlapping slices
  must overlap. The model must also define what it means to repay a mutable
  slice at the same address and with the same length.
