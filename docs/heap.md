# Lightly-Soiled Lambda Calculus: Heap Model

Status: working draft; heap model and invariants complete for now.

This document records the mathematical model and invariants of LSLC. It begins
with the heap graph and its loan invariants. The continuation calculus and
lambda calculus are documented separately in
[`continuations.md`](continuations.md) and
[`lambda-calculus.md`](lambda-calculus.md). Reusable recursive clone and drop
algorithms built from the heap primitives are specified in
[`clone-drop.md`](clone-drop.md).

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

**Definition 1 (Heap graph).** A heap graph consists of:

- a finite set V of nodes.
- a distinguished set Mutator ⊆ V.
- for every node u ∈ V, a finite set slots(u). An **edge** is a pair (u, i)
  with i ∈ slots(u). The source of an edge e = (u, i) is u. Let Eᵤ be the
  set of edges with source u.
- every edge e has a target tgt(e) ∈ V, with tgt(e) ∉ Mutator, and a label
  drawn from {`mutates`, `shares`, `borrows`, `borrows+mutates`,
  `borrows+shares`}, written label(e). An edge is **persistent** iff its label
  is `mutates` or `shares`; otherwise it is a **loan**.
- for every node u ∈ V and every loan e ∈ Eᵤ, there is a lender edge
  lender(e) ∈ Eᵤ and a **branch label** branch(e) ∈ slots(tgt(lender(e)))
  ∪ {`self`}; persistent edges have neither a lender nor a branch label. If
  lender(e) = p, then p is the **lender** of e and e is a **borrower** of p.
  These terms name roles of edges relative to one another, not nodes or
  mutators; an edge can be both a borrower and a lender. The lending relation
  is acyclic; therefore it organises Eᵤ into a lending forest Fᵤ at u. The
  roots of Fᵤ are exactly the persistent edges.

Note that the edges are not merely a subset of V × V; distinct edges may
have the same source and target, and can have different labels and lenders.

An **indirect lender** of an edge is any edge reached by following one or more
lender links; **indirect borrowers** are defined by reversing this relation.
Thus a lender is an indirect lender of its borrower. An edge is a **leaf** of
Fᵤ if it has no borrowers. The **tree rooted at** a persistent edge r of Fᵤ
consists of r and all indirect borrowers of r in Fᵤ.

The branch label records the first persistent step from the lender's target
towards the borrower's target. It is `self` when those targets are the same.
When they differ, it names a slot of the lender's target whose persistent
subtree contains the borrower's target. Longer paths are resolved by retaining
intermediate loan edges: each such edge records one branching decision, and
discarding an intermediate loan splices its children onto the next ancestor
with the branch required at that ancestor. This makes branch information local
without fixing a whole persistent path in the edge label.

A **path** is a sequence of edges such that the target of each edge is the
source of the next edge.

A **persistent path** contains no loan edges. A **`mutates`-path** consists
entirely of `mutates` edges. A **`shares`-path** is a persistent path
containing a `shares` edge. A **`shares`-ended path** is a persistent path
whose final edge is `shares`.

### Intuition

An edge u → v represents a pointer stored in u and referring to v. The label
belongs to the pointer, not to the target node.

| Label | Notation | Persistent? | Meaning |
|---|---:|---:|---|
| `mutates` | * | yes | Mutable ownership pointer. An all-`mutates` path from a mutator grants unique ownership; if the path contains a `shares` edge it confers no mutation permission. |
| `shares` | $ | yes | Persistent shared ownership. It can be used to create read-only and shared loans. |
| `borrows` | & | no | Temporary read-only access. It is sufficient to clone the value and produce a `mutates` pointer to the copy. |
| `borrows+mutates` | &* | no | Temporary exclusive access used to mutate a value. It must eventually be repaid according to the loan's protocol. |
| `borrows+shares` | &$ | no | Temporary access sufficient to increment the reference count and obtain a persistent `shares` pointer. |

Access permission depends on the whole path, not just the final edge. In
particular, in a path u →ₛ v →ₘ w, the second pointer behaves like a
`shares` pointer for read-only access when the value is reached from u: it
conveys no mutation permission. It remains a `mutates` edge in the graph,
while the whole path is a `shares`-path because it contains a `shares` edge.

This is the lazy interpretation of the `fix` operation (described below)
which turns a `mutates` pointer into a `shares` pointer. The heap graph does
not need to be rewritten recursively when a node becomes shared; just the
first label is enough. However, the path u →ₛ v →ₘ w is not
`shares`-ended, so it does not confer the authority to create a persistent
`shares` pointer to w.

For now, pointers point to whole nodes. Mutable slices may later require
pointers to ranges or places within a node; the invariants should be written so
that this refinement can be made without changing their meaning.

## Reference counts

**Definition 2 (Reference count).** The reference count rc(v) of a node v is
the number of incoming persistent pointers.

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

The heap graph is finite and acyclic: there is no non-empty path from a node
to itself. Every mutator has no incoming edges. For every node v,

rc(v) = 0 ⇔ v ∈ Mutator.

### H2: Unique mutation ownership

Every `mutates` edge is the unique incoming persistent edge of its target.
Thus the target of a `mutates` edge has no incoming `shares` edge or other
incoming `mutates` edge, and has reference count 1.

This holds even when the source of the `mutates` edge is reached only through
a `shares`-path. Such an edge confers no mutation permission, but its target
is still uniquely owned. In particular, no `borrows+shares` loan can be made
to that target: by H3 below its supporting path would be `shares`-ended,
requiring an incoming `shares` edge.

### H3: Lending forest, branches, and local loan support

For every loan edge e, write p = lender(e). There is a persistent **local
support path** Rₑ from tgt(p) to tgt(e) with these properties:

- if branch(e) = `self`, then tgt(e) = tgt(p) and Rₑ is empty;
- otherwise Rₑ starts with the edge in slot branch(e) of tgt(p).

Concatenating these local paths along a lender chain gives, for every pair of
pointers e, f ∈ Eᵤ with f an indirect lender of e, a persistent path from
tgt(f) to tgt(e). When f is the immediate lender of e this path is Rₑ. This is
the strong support condition supplied by the lending forest.

For every loan edge e from a node u to a node v, let r be the root of the tree
of Fᵤ containing e. Then r is a persistent pointer, and there is a supporting
persistent path from u to v that starts with r, follows the local paths along
the lender chain from r to e, and ends at v. The mode of this full path
constrains the label of e:

- if e is `borrows`, the supporting path is any persistent path;
- if e is `borrows+mutates`, the supporting path is a `mutates`-path; and
- if e is `borrows+shares`, the supporting path is a `shares`-ended path.

The supporting path starts at the source of the loan and has the same end
node as the loan edge; H3 does not depend on how u itself is reached. The
loan edge is an indirect borrower of the first edge of its supporting path
in Fᵤ. In particular, the supporting path for a `borrows+mutates` pointer
contains only `mutates` edges and no loan edges, so a mutable loan can only be
taken from a node with a `mutates`-path to the target. Likewise, a supporting
path with an earlier `shares` edge is insufficient for a `borrows+shares` loan
if its final edge is `mutates`.

For a loan p pointing to x and a slot s ∈ slots(x), a borrower e of p **lies
in branch s of p** when the first non-`self` branch label on the lender chain
from p to e is s. It **occupies the whole target of p** when every branch
label on that chain is `self`; equivalently, tgt(e) = tgt(p). Then:

- p is **s-clear** if no borrower of p lies in branch s or occupies the whole
  target of p;
- p is **s-mutably-clear** if no `borrows+mutates` borrower of p lies in
  branch s or occupies the whole target of p.

A whole-node **leaf** is therefore stricter than being clear of every branch:
an `s`-clear pointer may have borrowers in disjoint branches of its target,
but not a borrower to the whole target or any borrower descending through s.
The branch-clearing notions are only used by operations that act on slot s;
operations that read, write, free, pivot across, or replace the whole target
still require an ordinary leaf.

### H4: Overlapping loans and mutable access

Two pointers overlap when there is a (possibly empty) `mutates`-path from the
target of one to the target of the other, in either direction. The definition
will later be refined to cover ranges and places inside nodes, such as slices.

H4 consists of two conditions:

- Every indirect lender of a `borrows+mutates` pointer is labelled
  `borrows+mutates` or `mutates`.
- For any two distinct pointers e, f ∈ Eᵤ with labels in {`mutates`,
  `borrows`, `borrows+mutates`}, if at least one of them is `mutates` or
  `borrows+mutates`, and if their targets overlap, then one is an indirect
  lender of the other in Fᵤ.

Consequently, two overlapping `borrows+mutates` pointers cannot both be
leaves, and a `borrows+mutates` pointer cannot be a leaf while an overlapping
`borrows` loan is present: the mutable pointer has that loan as an indirect
borrower, so it is not a leaf.

An overlapping `borrows` loan is an indirect borrower of the mutable loan,
while two overlapping mutable loans are merely required to be comparable, with
the inner loan the indirect borrower. Requiring each of two mutable loans to
be an indirect lender of the other would be contradictory.

A target reached through a `shares` edge is not part of the source's mutable
ownership: mutating the source can change its `shares` edge, but cannot mutate
the shared target. If a loan into that shared subtree is obtained by
dereferencing a mutable loan, the lending forest already places the new loan
below it, so the leaf rule suspends the mutable loan while the loan below it
exists. An independently supported loan to the shared target does not conflict
with mutating the source.

### H5: Leaf-support exclusion

Suppose a mutator m has a `borrows+mutates` pointer p to a node u that is
s-clear, where s is the slot of a persistent edge f ∈ Eᵤ. When u = m, read p
as the implicit `borrows+mutates` pointer from m to itself; in that case
require that no loan supported through slot s is present in Fₘ. If f is a leaf
persistent edge of Fᵤ in slot s, then every loan edge in the heap graph has a
supporting persistent path that does not contain f.

## Mutator model

A mutator is an active root node. Its state consists of a control state and
its local pointers, which are its outgoing edges Eₘ; their support
structure is the lending forest Fₘ. In addition, the mutator has an implicit
`borrows+mutates` pointer to itself. This virtual pointer is not an edge of
Eₘ, and does not appear in Fₘ. It gives the mutator authority to
borrow from its local persistent pointers, to dereference its local loans, and
to manipulate pointers of a node it can mutably borrow. A mutator may also
pivot across a local leaf `mutates` pointer, transferring active status to its
target.

Mutators are the only agents that take steps. Each step is atomic and local to
one mutator. A step may inspect the lending forest Fₘ of the mutator and the
lending forest Fᵤ of the node it is mutating; it must not search the rest of
the graph or compute global reachability. The lending forest is **per-node**:
apart from `pivot`, which removes one edge from Fₘ and adds one edge to Fᵤ,
every lending-forest operation below modifies exactly one Fᵤ at a time.

## Lending forests and lending-forest operations

**Leaf rule.** A step that uses a pointer requires it to be a leaf when the
step acts on the whole target. This includes reading, writing, borrowing,
reborrowing, copying, demoting, fixing, sharing, cloning, pivoting, and
freeing. There are three exceptions. Discarding a loan may be applied to a
non-leaf edge. Whole-tree `take` and `give` use an authorising pointer that
must be clear on the branch being moved or filled, while the moved tree may
contain non-leaf edges. Finally, dereference and swap use the branch-specific
conditions specified below.

**Splicing a loan.** To discard a loan e ∈ Eᵤ:

- if e is a leaf, remove it from Fᵤ;
- if e is not a leaf, let p = lender(e) and replace
  every borrower c of e in Fᵤ by a borrower of p; set branch(c) to branch(e)
  when branch(e) ≠ `self`, and leave branch(c) unchanged when
  branch(e) = `self`. Then remove e.

The lender p is defined because e is a loan. This splices the borrowers of e
onto its lender. It does not change the indirect-lending relation between any
two edges that remain in Fᵤ. The branch update keeps the first branch beyond
tgt(p): when e already selects a non-empty branch, that branch precedes
whatever c selected below tgt(e); when branch(e) is `self`, tgt(e)=tgt(p), so
c's branch is already expressed at the new lender's target. It is therefore
the standard operation for discarding any loan (`borrows`, `borrows+mutates`,
or `borrows+shares`), and it is why a non-leaf loan can be discarded without
orphaning its indirect borrowers. Deeper branch information is intentionally
lost unless the intermediate loan is retained.

**Attaching a loan.** To insert a new loan e into Fᵤ, choose a lender
p ∈ Eᵤ and add a fresh leaf edge as a borrower of p. The lender p must be a
leaf if the operation acts on the whole target of p. Branch-directed
operations use the branch-specific conditions below. If the operation is a
copy, the new edge is inserted as a co-borrower of the copied leaf and
inherits its branch label. The new loan must have branch label and local
support path of the kinds required by H3.

Support for indirect lenders is preserved by concatenation. If a new loan e is
attached under p and there is a persistent path from tgt(p) to tgt(e),
then for every indirect lender f of p the path from tgt(f) to tgt(p) followed
by the path from tgt(p) to tgt(e) is a persistent path from tgt(f) to
tgt(e). Its first branch below f is the branch to p, and its first branch
below p is branch(e). This is the local mechanism behind H3.

## Local operations

All operations below are atomic. Unless another node is named, the lending
forest they modify is Fₘ for a mutator m.

### Allocation and freeing

**Allocation.** Choose a fresh node w ∉ V and a fresh slot for a
pointer from m. Add w to V with no outgoing edges. Add a `mutates`
edge e : m → w in the fresh slot as a new root of Fₘ. The new node is
not a mutator.

**Freeing.** Let e be a leaf `mutates` root of Fₘ pointing to a node v
with Eᵥ = ∅ and rc(v) = 1. Remove e and v.
Because e is a leaf, it has no indirect borrowers; because v has no outgoing
edges, Fᵥ is empty.

### Loans and borrowing

**Loan from a persistent root.** Let p be a leaf root of Fₘ, pointing
to v, and let L be a loan mode. If p is `mutates`, then L is
`borrows` or `borrows+mutates`; if p is `shares`, then L is `borrows`
or `borrows+shares`. Attach a fresh leaf edge e : m → v with mode L,
branch `self`, and empty local support path, as a borrower of p. The root
p is now not a leaf and is suspended.

**Dereference.** Let p be a loan in Fₘ pointing to u, and let f ∈ Eᵤ be a
pointer from u to v. A pointer is **mutably clear** if it has no
`borrows+mutates` borrower in its lending forest. By H4's condition on
indirect lenders, a pointer has a `borrows+mutates` indirect borrower if and
only if it has such a borrower.

For the chosen slot f, let s be the first slot of the persistent path R from
u to v used by the dereference: s is the slot of f itself when f is
persistent, and the slot of f's persistent support root when f is a loan.

Choose a loan mode L for the new edge as follows:

- if L is `borrows` or `borrows+shares`, p must be s-mutably-clear and f must
  be mutably clear; neither is required to be a leaf;
- if L is `borrows+mutates`, p must be an s-clear loan and f must be a leaf
  pointer;
- `borrows` is permitted subject to the first condition;
- if f is `shares` or `borrows+shares`, L may also be `borrows+shares`,
  subject to the first condition and irrespective of the mode of p;
- if f is `mutates` or `borrows+mutates` and p is `borrows+mutates`, L may
  also be `borrows+mutates`, subject to the second condition;
- no other mode is permitted.

The mutable-clear condition on f is required even for a read-only result: an
outstanding `borrows+mutates` borrower of f may mutate a place overlapping its
target, so creating a read loan there at the same time would be unsafe. The
branch condition on p only excludes borrowers in the selected branch or loans
to the whole target of p; borrowers in other branches of u are disjoint and do
not suspend the operation. An s-clear mutable source may therefore be used
again on a different branch, which is the purpose of the branch labels.

Add a fresh leaf edge e : m → v with mode L, branch s, and local support path
R, as a borrower of p. The supporting path for e is p's supporting path
followed by R.

The `borrows+shares` choice makes the supporting path `shares`-ended. The
`borrows+mutates` choice makes it a `mutates`-path, because p's support and
R are both `mutates`-paths.

**Reborrowing.** Reborrowing is a special case of borrowing: if p is a
leaf loan in Fₘ, attach a fresh leaf loan e with the same target as p,
branch `self`, and empty local support path as a borrower of p. The mode L
must be permitted by p's mode: a
`borrows` may be reborrowed as `borrows`; a `borrows+mutates` may be reborrowed
as `borrows` or `borrows+mutates`; and a `borrows+shares` may be reborrowed as
`borrows` or `borrows+shares`.

**Copying a loan.** Let p be a leaf loan of mode `borrows` or
`borrows+shares`, and let q = lender(p). Add a fresh leaf
e as another borrower of q with the same target, mode, and branch label as
p. Its local support path is the same path chosen for p. The
source p remains a leaf, and both copies remain leaves. This operation is
available only for the two modes that are not affine.

**Demotion.** Let p be a leaf loan of mode `borrows+mutates` or
`borrows+shares`. Change its label to `borrows` in place. Its position in the
lending forest and its branch label are unchanged.

### Access, primitive cloning, and sharing

**Reading.** Let p be a leaf loan of any mode, pointing to v. Reading
returns the payload of v. It does not modify the graph.

**Writing.** Let p be a leaf loan of mode `borrows+mutates`, pointing to v.
Writing replaces the payload of v with the new value. It does not modify the
graph.

**Primitive cloning.** Let p be a leaf `borrows` loan pointing to v.
Allocate a fresh node w with the same payload as v and add a fresh `mutates`
root to w in Fₘ. The source pointer remains a `borrows` loan. This primitive
step copies one empty node. The recursive algorithm for copying a node's
outgoing pointers is in [`clone-drop.md`](clone-drop.md).

**Fix.** Let p be a leaf `mutates` root of Fᵤ pointing to v. Change the label
of p to `shares`. Its position in the lending forest is unchanged (it remains
a root), and the reference count of v is unchanged. Fix is shallow: the
`mutates` pointers of v are not rewritten; they become shared lazily under
the new `shares` path. A `mutates` borrower of v therefore lies on a `shares`
path that ends in `mutates`, so the borrower cannot acquire a separate
`shares` owner through that path. Because p is a leaf, it has no indirect
borrowers to reattach.

**Sharing.** Let p be a leaf `borrows+shares` loan in Fᵤ pointing to v.
Remove the lender link from p to its lender, and change p's label to
`shares`. The edge p is now a root of Fᵤ and remains a leaf. The reference
count of v increases by one, because the loan has become a persistent
pointer.

### Discarding and moving pointers

**Discarding a loan.** Let p be any loan edge. If p is a leaf, remove it.
If p is not a leaf, splice it onto its lender as described above and remove
it. The reference count is unaffected. Discarding a loan, branch-directed
dereference, and whole-tree `take` and `give` are the operations that may use
a non-leaf pointer under the branch-specific conditions.

**Discarding a `shares` pointer.** Let p be a leaf `shares` root of Fᵤ
pointing to v. If rc(v) > 1, remove p and decrease rc(v) by one. If
rc(v) = 1, change the label of p to `mutates`; the reference count is
unchanged.

**Taking a tree.** Let p be an `s`-clear `borrows+mutates` loan in Fₘ
pointing to u, where s is the slot of a persistent root r of Fᵤ. Let S be the
whole tree rooted at r: r together with all indirect borrowers of r in Fᵤ.
The mutator takes S from u:

- remove every edge of S from Fᵤ;
- add to Fₘ a fresh tree S′ with source m, the same root target tgt(r), the
  same labels, and the same internal lending relations as S;
- the root r′ of S′ is a new persistent root of Fₘ, and every other edge
  of S′ is a loan with the corresponding lender in S′;
- p is unchanged; its borrowers in other branches remain, and it remains
  s-clear.

The analogue of the condition p ∉ S for `give` is automatic: p ∈ Eₘ while
S ⊆ Eᵤ. The new root r′ has the same label and target as r, so reference
counts are unchanged. Each moved loan edge has the same supporting persistent
path as before, with r′ substituted for r at the start.

**Giving a tree.** Let p be an `s`-clear `borrows+mutates` loan in Fₘ
pointing to u, where s is a vacant slot of u into which the tree will be
placed. Choose a persistent root r of Fₘ and let S be the whole tree rooted at
r: r together with all indirect borrowers of r in Fₘ. Require p ∉ S. The
mutator gives S to u:

- remove every edge of S from Fₘ;
- add to Fᵤ a fresh tree S′ with source u, the same root target tgt(r), the
  same labels, and the same internal lending relations as S;
- the root r′ of S′ is a new persistent root of Fᵤ, and every other edge
  of S′ is a loan with the corresponding lender in S′;
- p is unchanged; its borrowers in other branches remain, and it remains
  s-clear.

The new root edge is placed in the chosen vacant slot s of u. This allows a
composite operation to remove a slot tree and give a replacement into the same
slot without observing the intermediate missing slot, while retaining loans
to disjoint branches of u.

Since S is a whole tree, p ∉ S ensures that the tree containing p is not
moved. It also prevents a cycle: no target of S can reach u, as shown in the
preservation proof below. Reference counts are unchanged because only the
source of the persistent root moves. The supporting persistent path for each
moved loan edge is again the same path, now starting at the new root r′.

### Changing the active mutator

**Pivot.** Let m be a mutator and let e : m → u be a leaf `mutates` edge in
Fₘ. Since e is persistent it is a root of Fₘ; since it is a leaf it has no
borrowers. The mutator pivots on e:

- remove e from Fₘ and from its slot at m;
- replace m by u in Mutator, so m ceases to be a mutator and u becomes one;
- add a fresh edge e′ : u → m in a fresh slot at u, with label `mutates`, as
  a new leaf root of Fᵤ.

No pointer is transferred other than the reversal of e: Eₘ \ {e} remains at m
and Eᵤ remains at u. All other edge identities, labels, targets, and lender
links are unchanged. The reference count of u decreases by one and that of m
increases by one; no other node's reference count changes. The reverse
operation is a pivot on e′.

Under H1–H4 and the leaf rule, e is the only incoming edge of u. Any other
incoming persistent edge would contradict H2. Any incoming loan would need a
supporting persistent path ending at e; a source other than m would require a
path into the mutator m, contradicting H1, while a source equal to m would
put the loan below e in Fₘ, contradicting that e is a leaf. Hence removing e
leaves u with no incoming edges, as required for a new mutator, and m has the
unique incoming persistent edge e′.

## Local axioms and preservation proofs

The operations in the previous section are the local operational axioms. Each
step inspects only the lending forest Fₘ of the mutator and the lending forest
Fᵤ of the node it is mutating, together with the target's reference count and
the number of its outgoing pointers. No step searches for a global path or
computes reachability.

We now prove that every atomic operation preserves H1–H5. The proof is by
induction over atomic steps. Composite algorithms such as `clone` and `drop`
are finite sequences of primitive steps and therefore follow by iterating the
induction.

For the induction, the operations are partitioned exhaustively into the
following groups:

- **Graph-preserving:** reading and writing.
- **Node and root creation or removal:** allocation, cloning, and freeing.
- **Loan insertion:** loan from a persistent root, dereference, reborrowing,
  and copying a loan.
- **Relabelling and removal:** demotion, fix, sharing, discarding a loan, and
  discarding a `shares` pointer.
- **Whole-tree moves:** taking a tree and giving a tree.
- **Mutator transfer:** pivot.

Every operation in "Local operations" belongs to one of these groups. Each
preservation proof below treats all of the groups.

### Node classes and partition lemma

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
edge in the shared class lies below a path containing a `shares` edge and does
not confer mutation permission; it can only be an effective mutation in the
mutable class. These facts narrow the cases that H4 needs to consider, but do
not replace it.

### Preservation of H1

**Graph-preserving steps.** Reading and writing leave the graph unchanged.

**Node and root creation or removal.** Allocation and cloning add a fresh node
w with no outgoing edges and one incoming `mutates` root m → w. They therefore
preserve finiteness and acyclicity, give rc(w) = 1, and leave m without
incoming edges. Freeing removes a leaf root m → v and a node v with Eᵥ = ∅
and rc(v) = 1; it cannot create a cycle or give a mutator an incoming edge,
and every remaining non-mutator keeps positive reference count.

**Loan insertion.** A loan from a persistent root, dereference, reborrowing or
copying adds a loan edge whose source is the mutator m. Its target is not a
mutator, and m has no incoming edges, so the new edge cannot lie on a cycle
and cannot give a mutator an incoming edge. Reference counts are unchanged
because all four operations add loans.

**Relabelling and removal.** Demotion and fix change no reference count.
Discarding a loan removes a loan and changes no reference count. Sharing adds
one to rc(v), and discarding a `shares` pointer subtracts one when rc(v) > 1
or changes its label to `mutates` when rc(v) = 1, leaving the count unchanged.
In the subtraction case the count stays positive. None of these steps adds an
edge to a mutator or creates a cycle.

**Whole-tree moves.** Taking and giving change only the source of one
persistent root edge and the source of every internal loan edge of the moved
tree. Every target node, every label, and every reference count is unchanged.
Acyclicity is immediate for `take`: all moved edges acquire source m, which
has no incoming edges, so no path can return to m. For `give`, a new cycle
would have to contain a moved edge; since every moved edge has source u, some
target w of the moved tree would have a path to u after the move. Repeatedly
replacing each loan edge of that path by a supporting persistent path supplied
by H3 gives a persistent path w →* u. If r is the moved root, H3 gives a
persistent path from v = tgt(r) to every target w in its tree, hence a
persistent path v →* u. If r is `shares`, this makes u shared and contradicts
H3's `mutates`-path support for the authorising `borrows+mutates` pointer p.
If r is `mutates`, the path v →* u cannot contain a `shares` edge, since then
u would again be shared. Both m → v →* u and the supporting path of p are
then `mutates`-paths from m to u. By H2 their backward chains of incoming
persistent edges coincide, so their first edges out of m coincide. Hence the
root of p's tree is r, so p ∈ S, contradicting p ∉ S.

A self-loop u → u in the moved tree is also impossible. For the moved root it
follows from H4 when r is `mutates` (r and p target the same node and p ∉ S)
and from H2 when r is `shares` (u would have both a `shares` and a `mutates`
incoming persistent edge). For a moved indirect borrower loan, a label in
{`borrows`, `borrows+mutates`} is excluded by H4 because the moved loan and p
would be incomparable in Fₘ, while `borrows+shares` would make u shared by H3,
contradicting p's `mutates`-path support.

**Mutator transfer.** For `pivot`, removing e only removes edges and cannot
create a cycle. The new edge is e′ : u → m. A cycle using e′ would require
a path m →* u. Under H1–H4 and the leaf rule, e is the only incoming edge of
u, and m has no incoming edges, so the only pre-pivot path m →* u was e
itself; it has been removed. Pivot moves u from rc(u) = 1 to rc(u) = 0 and
m from rc(m) = 0 to rc(m) = 1, leaving all other counts unchanged and
leaving both mutators without incoming edges.

The reference-count condition rc(v) = 0 ⇔ v ∈ Mutator is therefore preserved
by every group. Since nodes are removed only by freeing a node with rc = 1,
there is no garbage and no separate collection step.

### Preservation of H2

**Graph-preserving steps.** Reading and writing change nothing.

**Node and root creation or removal.** Allocation and cloning give the fresh
node w the sole incoming persistent edge, a `mutates` root. Freeing removes a
leaf `mutates` root and a node with rc = 1, so no remaining target's incoming
persistent edges change.

**Loan insertion.** All four loan insertions add only loan edges. They neither
add nor remove a persistent edge and cannot affect unique mutation ownership.

**Relabelling and removal.** Demotion and discarding a loan affect no
persistent edge. Fix changes a leaf `mutates` edge p to `shares`; by H2 before
the step p was the unique incoming persistent edge of its target, so the
target now has no incoming `mutates` edge and one incoming `shares` edge.
Sharing adds a persistent `shares` edge p to v. Its `borrows+shares` support
path is `shares`-ended, so v already had an incoming persistent `shares` edge;
H2 therefore says v had no incoming `mutates` edge, and adding p cannot
conflict with one. Discarding a `shares` edge with rc(v) > 1 removes a
`shares` edge and leaves rc(v) positive. When rc(v) = 1, p is the sole
incoming persistent edge of v, so relabelling it to `mutates` gives v a unique
incoming persistent edge again.

**Whole-tree moves.** Taking and giving change only the source of a persistent
root edge, preserving its target and label. Incoming persistent edges at every
target are unchanged. All other moved edges are loans.

**Mutator transfer.** By H2, the pivoted edge e : m → u is the unique incoming
persistent edge of u, so removing it leaves no incoming persistent edge of u.
The new edge e′ : u → m is `mutates`; m was a mutator and therefore had no
incoming edges by H1, so e′ is the unique incoming persistent edge of m. No
other target is affected.

### Preservation of H3

**Lending-forest structure and indirect-lender support.** Reading and writing
leave every lending forest unchanged. Allocation and cloning add a persistent
root with no borrowers; freeing removes a leaf persistent root; fix changes
only the label of a persistent root; and demotion changes only the label of a
loan. None changes a lender link.

The four loan insertions add a fresh leaf. A root loan adds it below a leaf
root p with the same target, so the required support path tgt(p) → tgt(e) is
empty and its branch is `self`. A dereference adds it below a loan p, which
may be non-leaf under the branch-specific source rule, and gives it the path R
from u to v and its first slot s as branch. A reborrow adds it below p with
the same target, so its local path is empty and its branch is `self`. A copy
adds it as a co-borrower of p below q, with p's local path and branch; q and
every indirect lender of q already had a persistent path to
tgt(p) = tgt(e). In each case every indirect lender of the insertion point
composes its existing persistent path with the new one, so H3's support
condition holds for the new loan. Adding a leaf changes no existing
indirect-lending relation.

Discarding a leaf loan removes it. Discarding a non-leaf loan e with lender p
replaces each borrower c of e by a borrower of p. The new local path for c is
Rₑ followed by c's old local path. The new branch is therefore branch(e) when
Rₑ is non-empty, and c's old branch when Rₑ is empty. Both cases are exactly
the splice rule, and the concatenated path proves the required local-support
condition. Splicing preserves the indirect-lending relation between every pair
of remaining edges. Sharing detaches a leaf from its lender and makes it a
root, again leaving all indirect-lending relations among remaining edges
unchanged. Whole-tree `take` and `give` preserve every internal lender link,
every internal local path, and every internal branch label, and leave all
indirect-lending relations among edges outside the moved tree unchanged.
`pivot` removes a leaf root from Fₘ and adds a leaf root to Fᵤ, so it also
changes no indirect-lending relation among remaining edges. Thus the support,
branch, and indirect-lender clauses of H3 are preserved by all structural
groups.

**Loan support paths.** A supporting path for an existing loan must continue
to exist and keep the mode required by its label.

For the insertion operations, a loan from a persistent root is supported by
that root edge and the empty continuation: a `mutates` root supports
`borrows+mutates`, and a `shares` root supports `borrows+shares`; a plain
`borrows` loan accepts either persistent root. At dereference, the new support
path is p's support path followed by R, where R is f itself for a persistent f
or f's supporting path for a loan f. Its branch is the first slot of R. An f
labelled `shares` or `borrows+shares` gives a `shares`-ended R, while an f
labelled `mutates` or `borrows+mutates` together with a `borrows+mutates` p
gives a `mutates`-path. A reborrow or copy reuses the support path of the loan
it is derived from; the permitted modes ensure that the path has the required
form for the new label.

Reading and writing change no support path, and allocation and cloning add no
loan. H5 applied at the mutator itself gives every loan a supporting path
avoiding a leaf `mutates` root removed by `free`. Demotion weakens a loan
label to `borrows`, which accepts any persistent support path. Fix is applied
to a leaf `mutates` root p of Fᵤ in slot s; the mutator has an s-clear
`borrows+mutates` pointer to u (or is u itself), so H5 gives every loan a
supporting path avoiding p. Changing p to `shares` therefore invalidates no
existing loan support. Sharing turns a leaf loan p into a persistent `shares`
root; p was not persistent, so it could not occur in any persistent supporting
path, and its own H3 obligation disappears. Discarding a loan similarly
removes a non-persistent edge and cannot destroy a persistent supporting path;
the remaining loans keep their supports. For a spliced child, its new branch
and local path are the concatenation specified above, so its full supporting
path is unchanged.

Discarding a `shares` root p is safe by H5 in the same way. If rc(v) > 1, p is
removed; if rc(v) = 1, p is relabelled `mutates`. H5 gives every loan a
supporting path avoiding p, so neither removing p nor changing its label can
invalidate the mode-specific support of a loan. No global effective-mode
information is required.

For `take` and `give`, the root r of a moved tree is replaced by a fresh root
r′ with the same target and label. Every moved loan edge receives the path
with r′ substituted for r at its start, so the mode of its supporting path is
unchanged. Support paths between internal indirect lenders are unchanged
because all targets and internal lender links are unchanged. A supporting
path outside the moved tree cannot use its persistent root r: such a path
would have to enter u along the unique persistent ownership chain and then
descend through r's slot s. Any loan source that can reach u is already in
Fₘ; H4 comparability with the authorising `borrows+mutates` pointer p would
place it below p in branch s, contradicting that p is s-clear. Supporting
paths of loans outside the moved tree therefore remain valid. For `take`,
the moved tree lies below p's target in branch s, so its removal preserves
p's clearing of every remaining branch. For `give`, r′ is placed in the
vacant slot s, which p already clears, and no moved branch label changes.

For `pivot`, no existing loan's supporting path uses e. A loan in the tree
rooted at e would be an indirect borrower of e, contradicting that e is a leaf;
a supporting path in another lending forest containing e would have to pass
through the mutator m, contradicting H1. The new leaf root e′ is persistent,
and no loan is added. All other supporting paths are unchanged.

Finally, a leaf `borrows+mutates` pointer in Fₘ has only `borrows+mutates`
or `mutates` indirect lenders by H4, so its root is `mutates` and its support
path is a `mutates`-path from m. Such a pointer is therefore always an
effective mutable loan.

### Preservation of H4

The mutable/shared partition of Lemma 1 holds in the post-step state because
H1–H3 have already been shown to be preserved. The proof below uses that
partition and H5.

**Graph-preserving and node operations.** Reading and writing change nothing.
Allocation and cloning add a fresh `mutates` root whose target has no incoming
or outgoing edges, so it cannot overlap any pre-existing target. Freeing and
discarding a loan remove edges without creating a new incomparable pair;
splicing preserves comparability among remaining edges.

**Demotion, fix, sharing, and discarding `shares`.** Demotion removes a
`borrows+mutates` or `borrows+shares` label and replaces it with `borrows`; it
adds no `mutates`-path and, because the demoted edge is a leaf, cannot violate
the condition on indirect lenders of a `borrows+mutates` pointer.
Fix changes a leaf `mutates` root to `shares`, removing a `mutates` edge and
its label from H4's label set; it creates no new overlap. Sharing changes a
leaf `borrows+shares` loan to a persistent `shares` root; both labels lie
outside H4's label set, and no `mutates`-path is created.

Discarding a leaf `shares` root with rc(v) > 1 removes a non-`mutates` edge
and creates no new overlap. When rc(v) = 1, discarding it relabels the root p
from `shares` to `mutates`. This is the only relabelling step that can create
new `mutates`-paths. Let u be the source of p and v = tgt(p). If u ≠ m, the
mutator m has an s-clear `borrows+mutates` pointer to u, where s is p's slot;
when u = m use the implicit pointer. H5 gives every loan a supporting path
avoiding p. Any node
newly reachable from u by a `mutates`-path because of p lies in the subtree
below v. Since rc(v) = 1 before the step, p is the sole incoming persistent
edge of v, and by H2 each later edge of that `mutates`-path is the unique
incoming persistent edge of its target. Hence every persistent path to such a
node contains p. No loan can have such a target: its supporting path would
have to contain p, contradicting H5's guarantee of a supporting path avoiding
p. Within Fᵤ, p is a leaf root and so is incomparable with every other edge of
Fᵤ; another pointer in Fᵤ whose target reached u would combine with its H3
support path to form a persistent cycle, contradicting H1. Finally p has no
borrowers, so relabelling it to `mutates` cannot violate the condition on
indirect lenders for a `borrows+mutates` indirect borrower. Thus H4 is
preserved.

**Loan insertions.** Loan edges are not `mutates` edges, so these operations
create no new `mutates`-path between pre-existing targets. Root loans and
reborrows insert a fresh leaf below a leaf lender p, and copies insert a
co-borrower of a leaf p. Any existing overlapping pointer with a label in
{`mutates`, `borrows`, `borrows+mutates`} and at least one mutable pointer was
already an indirect lender of p by H4, and because p is a leaf it is also an
indirect lender of the new edge. The mutable/shared partition together with H3
excludes overlapping `shares` or `borrows+shares` targets. Pairs of plain
`borrows` loans are exempt, and `borrows+shares` lies outside H4's label set.
The mode restrictions also ensure that every indirect lender of a new
`borrows+mutates` edge has mode `mutates` or `borrows+mutates`, preserving
H4's first condition.

For a mutable dereference, p is only s-clear, not necessarily a leaf, and the
new edge e has branch s below p. Since p is `borrows+mutates`, H4's first
condition and H3 make its supporting path a `mutates`-path, so p's target u
and all targets below p are mutable. By H2, distinct mutates branches from u
cannot overlap. Any existing pointer g ∈ Eₘ that overlaps e therefore either
targets u or lies in the same branch s below p. An indirect borrower of p in
branch s or to the whole target of p contradicts s-clearness. Otherwise H4
applied to g and p makes one an indirect lender of the other; g cannot be a
strict borrower in another branch because those targets are disjoint, so g is
an indirect lender of p and hence of e. Thus the new mutable edge is
comparable with every overlapping existing pointer, and the mode condition on
its indirect lenders is unchanged from p's mutable ancestry.

It remains to check read-only dereference, where p need only be s-mutably-clear
and f mutably clear. A new `borrows+shares` edge lies outside H4. Suppose a
new `borrows` edge e with branch s is incomparable with an existing pointer g
whose label is `mutates` or `borrows+mutates` and whose target overlaps v. If
g is an indirect borrower of p, it cannot occupy branch s or the whole target
of p because p is s-mutably-clear, and a borrower in another branch has a
disjoint mutable target by H2. Thus g is not such a borrower. If g is not an
indirect lender of p either, consider R, the persistent path from u to v
supplied by f. If either R or p's persistent support path to u contains a
`shares` edge, then the concatenated support path to v does, so v is in the
shared set and cannot overlap the mutable target of g. Otherwise both paths
are `mutates`-paths. The paths to u, v, and the mutable target of g lie on the
unique incoming `mutates` chain supplied by H2, so those targets are
comparable; the target of g overlaps u. H4 applied to g and p before the step
therefore makes g and p comparable. Since g is neither an indirect borrower
of p nor incomparable with it, g is an indirect lender of p, and hence of e.
Thus H4 is preserved.

**Whole-tree moves.** `take` and `give` preserve all indirect-lending
relations inside the moved tree. Every moved edge joins a fresh tree in the
destination lending forest, so it is incomparable with every pre-existing
edge there. A violation could therefore arise only from an overlap between a
moved target w and a pre-existing target x in the destination lending forest.

For `give`, p ∉ S means that p's tree and S have distinct persistent roots in
Fₘ. The new root r′ is placed in the slot s that p clears. If the moved root
r is `mutates`, then before the move v = tgt(r) and u
lie in distinct `mutates` branches from m, by H2. A mutable target of S lies
in v's branch, while a mutable target of a pre-existing loan in Fᵤ lies in u's
branch: H3 gives a persistent path from u to that target, and if it contained
a `shares` edge the target would be shared rather than mutable. After r is
re-sourced at u as a new root below u's old ownership branch, the v-branch and
the old u-branches remain distinct branches under unique incoming persistent
ownership (H2), so they cannot overlap. If r is `shares`, every target of S is
shared; shared targets cannot overlap mutable pre-existing targets, pairs of
plain `borrows` are exempt, and `borrows+shares` is outside H4.

For `take`, the moved edges acquire source m. Since m has no incoming edges,
no `mutates`-path between non-mutator nodes can use them, so any post-take
overlap between a moved target w and a pre-existing Fₘ target x already
existed before the move using only edges that remain. The moved tree is in
branch s of p, which p clears, so no pre-existing borrower of p lies in that
branch. If r is `mutates` and w is mutable, H3 gives a `mutates`-path from u
to w. Overlap with x before the move, together with H4 applied to p and the
pre-existing pointer to x, forces a `mutates`-path from x to u. Any pre-take
`mutates`-path from x to w had to pass through r, which is removed from u by
the take; and a path from w to x would have combined with the path through u
to form a cycle with r, contradicting H1. If r is `shares`, every moved target
is shared and the same mutable/shared partition argument applies. Hence no
forbidden incomparable pair is created, and an explicit conflict check is
unnecessary.

**Mutator transfer.** For `pivot`, the leaf root e : m → u is removed from
Fₘ and the leaf root e′ : u → m is added to Fᵤ. All comparability among
pre-existing edges is unchanged in both lending forests. No pre-existing
pointer in any lending forest has target u or m other than e, so the new edge
e′ cannot create a new `mutates`-path between two pre-existing targets;
removing e only removes paths. In Fᵤ the only new target is m. Let x be the
target of a pre-existing Fᵤ pointer; H3 gives a persistent path u → x. If x
is mutable, that path is a `mutates`-path; the unique incoming persistent
chain (H2) means any old `mutates`-path m →* x passed through u and hence
through e, so it disappears after the pivot, while x →* m would require a
path x →* u and create a cycle with u →* x, contradicting H1. If x is
shared, it cannot overlap the mutable node m by the partition. Thus `pivot`
creates no forbidden incomparable pair.

### Preservation of H5

The initial empty heap satisfies H5 vacuously. Assume H1–H5 hold before a
step, and suppose the step produces a state in which some mutator m has an
s-clear `borrows+mutates` pointer p to u, f is a leaf persistent edge of Fᵤ in
slot s, and some loan e has no supporting persistent path avoiding f. When
u = m, f is a root of Fₘ; a loan in Fₘ supported through f would be its
borrower, contradicting that f is a leaf, and no other forest can support a
path into the mutator m. Thus it is enough to treat u ≠ m.

If the counterexample already existed before the step, consider how an
avoiding support supplied by H5 could have been lost. Reading, writing,
allocation and cloning leave existing support paths unchanged. Freeing removes
only a leaf `mutates` root at its own mutator, and H5 applied there gives every
loan a supporting path avoiding that root. Demotion and sharing only weaken or
change loan edges; sharing makes a loan persistent, so it cannot invalidate a
persistent support path because the old edge was not persistent. Existing
loans in a whole-tree move retain their support with the moved root
substituted. Removing or relabelling a leaf persistent edge f is harmless:
H5 before the step gave every loan a support avoiding f, and that support is
unchanged by `fix` or discarding `shares`. If a step makes a new leaf
persistent edge f, sharing cannot threaten an old support because the edge was
a loan before; and a fresh persistent root created by allocation, cloning,
`take`, `give`, or `pivot` has no loan edges below it.

It remains to consider a newly inserted loan or a newly created supporting
path. Such a path containing f cannot start with f: a path beginning with f
would support a loan in the tree rooted at f, making f non-leaf. It must
therefore reach u along an incoming persistent edge and then traverse slot s.
The s-clear `borrows+mutates` pointer p to u has a `mutates`-path support, so
u has an incoming `mutates` edge, and H2 makes that edge the unique incoming
persistent edge of u. Any insertion that creates a new support path through s
must use an access pointer to the branch s of u.

For a root loan, reborrow, copy, or mutable dereference, the authorising
pointer q is a leaf (for the whole-node forms) or is clear on branch s (for
mutable dereference). H4 comparability and whole-node leafness exclude a
distinct leaf `borrows+mutates` pointer p to the same target; copying a
`borrows+mutates` pointer is not permitted. If the authorising pointer is p
itself, attaching the new edge in branch s destroys the s-clearing premise;
if it is a distinct pointer, its branch is disjoint from s by H2, so the new
support does not use f. A reborrow or copy can otherwise reuse the avoiding
support supplied by H5.

A read-only dereference may use a non-leaf pointer q. If a distinct
`borrows+mutates` pointer p to u is s-clear, q can only have `borrows` or
`borrows+mutates` support into branch s: a `borrows+shares` support would put
u in the shared set and exclude p by the mutable/shared partition. H4
comparability and s-mutably-clearness exclude a `borrows+mutates` borrower of
q in branch s; adding a read borrower therefore either destroys q's
s-mutably-clearness in a way that leaves no distinct s-clear p, or lies in a
disjoint branch and avoids f. If q was the chosen access itself, its new
borrower is in a different branch from s. Thus read-only dereference cannot
create the first unavoidable support through f.

If discarding a loan makes a `borrows+mutates` pointer s-clear again, every
loan in branch s or to its whole target has been discarded or spliced away,
so no loan whose support depended on that access remains. Plain branches are
preserved, and splicing updates branch labels exactly as required by H3.
Whole-tree `take` and `give` preserve internal lending relations. The
authorising pointer is s-clear, so `take` moves the whole branch s without
leaving a support through it, and `give` fills a vacant slot s after removing
some other branch; the fresh root has no external support path. If f itself is
moved, then because f is a leaf its tree has no loan edges below it, and the
fresh root has none either. No other mutator can reach u: H1 forbids paths
into a mutator, and H2 and H3 make the persistent ownership chain from a
mutator to u unique. Finally `pivot` creates only a persistent leaf root and
no loan. Thus no step creates the first loan with no supporting path avoiding
f, and H5 is preserved.

This completes the induction. Every atomic operation preserves H1–H5, so any
finite composite operation built from them, including the library algorithms
in [`clone-drop.md`](clone-drop.md), preserves them too; no separate mode
check or conflict check is required by the operational definitions.

## Points still to settle

- Array slices will require a place-level refinement of overlap to ranges
  inside a node. Disjoint slices of the same node must remain incomparable so
  that they can be mutated concurrently, while partially overlapping slices
  must overlap. The model must also define what it means to repay a mutable
  slice at the same address and with the same length.
