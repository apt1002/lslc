# Heap Library: Recursive Clone and Drop

Status: working draft. The algorithms and their preconditions are proposed;
the proof of the Clone Correspondence Lemma remains to be completed.

This document specifies two reusable composite algorithms for the heap model:
recursive `clone` and recursive `drop`. They are built entirely from the
atomic operations in [`heap.md`](heap.md). They are not part of the heap model
itself and do not depend on any higher-level calculus.

The heap model's primitive `clone` copies the payload of one empty node. The
operations here copy or destroy complete outgoing pointer forests recursively.
For now every node type supports both operations. A later language model may
restrict which payload types are cloneable or droppable.

## Disposing a root tree

Let r be a persistent root of the active mutator's support forest Fₘ. To
dispose of the whole tree rooted at r:

1. Discard every loan edge in the tree. A leaf loan is removed directly; a
   non-leaf loan is spliced onto its parent and removed. Repeating this leaves
   r as a leaf with no loan descendants.
2. If r is labelled `mutates`, recursively `drop` the tree rooted at r as
   described below.
3. If r is labelled `shares`, discard r as a `shares` root. If the reference
   count of its target was greater than one, r is simply removed. If the
   reference count was one, r changes to a leaf `mutates` root; recursively
   `drop` that tree.

All steps use heap primitives in their permitted modes. In particular,
discarding loans is allowed on non-leaf edges, and discarding a `shares` root
requires a leaf. The target of a retained `shares` pointer is not recursively
destroyed because another owner remains.

## Dropping a node

Let p be a leaf `mutates` root of Fₘ pointing to a node v. The operation
`drop(p)` destroys v and every tree uniquely owned through v:

1. Attach a leaf `borrows+mutates` loan q to v below p. Pointer p is
   suspended while q exists.
2. While v has outgoing persistent roots, choose one root r of Fᵥ and use
   whole-tree `take` through q to move the tree rooted at r into Fₘ. Dispose
   of that moved tree using the procedure above.
3. When v has no outgoing roots, discard q. Pointer p is now a leaf again.
4. Free v using p.

The `take` operation moves each tree without splitting it, so every loan in
the tree still has its supporting persistent root when it arrives in Fₘ. The
disposal procedure removes those loans before destroying the persistent tree.

The recursion terminates because the heap graph is finite and acyclic, and
because each `mutates` target has a unique incoming persistent pointer by H2.
Every individual step preserves H1–H5 by the heap model's proofs, so their
finite composition preserves the invariants too.

## Cloning a node

Let p be a leaf `borrows` loan in Fₘ pointing to a node v. The operation
`clone(p)` produces a fresh node v′ with a `mutates` root in Fₘ, along with
a recursive copy of v's outgoing support forest.

A supporting persistent path need not be homogeneous. Because `fix` is
shallow, a path can begin with `mutates` edges, contain a `shares` edge, and
then continue with `mutates` edges below the shared node. This pattern has no
analogue in a conventional unique-ownership tree, so cloning must handle it
explicitly.

For example, suppose a loan l : v → d is supported by the persistent path

    v →ₘ a →ₘ b →ₛ c →ₘ d

Cloning v copies a and b, but replaces b →ₛ c by another `shares` edge to
the same c. Nothing beyond c is copied: c →ₘ d remains on the original
shared c, where it confers no mutation authority under lazy `fix`.
Consequently the cloned loan targets the same d. More generally, the copier
follows `mutates` edges until it reaches a `shares` edge, duplicates that
share, and does not continue the correspondence into copied targets beyond
it.

The copy is determined by modes:

- The payload of v is copied by the primitive heap `clone` step.
- A `mutates` tree is copied into a fresh owned tree. Nodes reached through
  its `mutates` edges are copied recursively.
- A `shares` edge is retained by creating another share of the same target,
  increasing the target's reference count.
- A supported loan tree is duplicated with the same labels and parent links.
  A loan below a copied `mutates` tree points to the corresponding copied
  target. A loan below a retained `shares` tree points to the same target as
  in the source.
- If a supporting persistent path contains a `shares` edge, the shared target
  is not copied. `mutates` edges below that share remain lazily shared and
  confer no mutation authority.

For a node v, let R(v) be the set of nodes reachable from v by a path of
zero or more `mutates` edges in the heap graph. By H1 and H2, R(v) is a
finite tree rooted at v: every node has a unique path from v, and an
outgoing `shares` edge from R(v) cannot target another node of R(v). The
intended correspondence maps v and its descendants in R(v) to fresh copies.
For a copied edge whose target w lies in R(v), the copy targets the copy of
w; for a copied edge whose target w lies outside R(v), the target remains w.
Thus a duplicated `shares` edge retains the original shared target, as does a
duplicated loan whose target lies beyond a `shares` boundary.

A node v is **cloneable**, written K(v), if no support forest Fᵤ with
u ∈ R(v) contains a `borrows+mutates` edge. Equivalently, Fᵥ contains no
`borrows+mutates` edge and every `mutates` edge in Fᵥ targets a cloneable
node. The equivalence is well founded because R(v) is a finite tree. This
is a structural condition, separate from whether a payload type supports
cloning; in this model every payload type does.

### Clone precondition

A pointer is **mutably clear** if it has no `borrows+mutates` child in its
forest. By H4's ancestor condition, this is equivalent to having no
`borrows+mutates` descendant.

The precondition for `clone(p)` is K(v). It implies that every edge in every
support forest Fᵤ with u ∈ R(v) is mutably clear: a
`borrows+mutates` child would itself be a `borrows+mutates` edge in Fᵤ,
which K(v) forbids. The algorithm uses generalized read-only dereference,
so those pointers need not be leaves. Repeated read loans created by cloning
are `borrows` or `borrows+shares`, so the working pointers remain mutably
clear as children accumulate.

In particular, a tree containing an outstanding `borrows+mutates` loan
anywhere in the visited mutable region is not cloneable. Cloning a place while
it is being mutated is forbidden. The caller must finish and repay that
mutable loan before cloning.

### Precondition safety

Assume K(v). The source p is a leaf `borrows` loan. Every Fᵤ with u ∈ R(v)
contains no `borrows+mutates` edge, so H4 makes every slot pointer in those
forests mutably clear; read-only dereference from p is therefore permitted
even when a source slot is not a leaf. Copying a `mutates` slot recurses into
its target, which lies in R(v) and again satisfies K. Duplicating a `shares`
slot uses read-only dereference and sharing; duplicating a `borrows+shares`
slot uses read-only dereference with mode `borrows+shares`; duplicating a
`borrows` slot uses read-only dereference with mode `borrows`. Fresh nodes
are populated by whole-tree primitive construction. None of these steps
needs a `borrows+mutates` pointer, and a source slot is never required to
be a leaf; the only leaf pointers are fresh access loans on fresh nodes.
Thus K(v) guarantees that every heap primitive used by clone is applicable
and no precondition can fail after the operation starts. Proving that the
construction realises the correspondence below remains the separate task of
the Clone Correspondence Lemma.

### Clone Correspondence Lemma

**Lemma (Clone Correspondence).** Let the heap graph satisfy H1–H5, let p
be a leaf `borrows` loan in Fₘ pointing to v, and suppose K(v). Then
`clone(p)` terminates using only permitted heap primitives and produces:

1. a fresh node v′ with a leaf `mutates` root x in Fₘ;
2. a bijection φ : R(v) → R′ onto a set R′ of fresh nodes, with
   φ(v) = v′ and with each φ(u) having the same payload as u;
3. for each u ∈ R(v), an edge bijection between Fᵤ and the support forest
   of φ(u) preserving modes and parent-to-child structure, with each target
   mapped by φ when it lies in R(v) and left unchanged otherwise; in
   particular, copied `shares` edges retain their original targets and
   increase their reference counts;
4. all pre-existing edges retain their source, target, label, and parent; x
   is the only new edge of Fₘ at completion;
5. every φ(u) with u ∈ R(v) satisfies K; in particular v′ is cloneable; and
6. H1–H5 hold after the clone.

The edge and target correspondence must also preserve H3 support for every
duplicated loan. The proof of this lemma is the remaining work for this
document.

If K(v) does not hold, the operation is not available: a machine attempting
it stops without performing an invalid heap step, H1–H5 remain true, and no
clone correspondence is claimed.

### Constructing the copy

The clone is assembled in Fₘ as fresh trees matching the source forest, then
given as whole trees to the fresh node v′. Mutable-support and share roots are
first constructed while their fresh parents are leaves; read loans are then
derived by dereference. This uses only the heap primitives listed in
[`heap.md`](heap.md).

The exact reconstruction algorithm must handle every forest obtainable by the
heap operations while preserving the parent link of each duplicated loan.
Completing that construction and proving the Clone Correspondence Lemma are
the remaining work for this document.

## Relationship to higher levels

Higher-level specifications may use `clone` and `drop` as library operations
instead of repeating recursive heap sequences. Their only interface with the
heap model is a leaf pointer of the appropriate mode, the target's outgoing
support forest, and the heap invariants. No higher-level concept is needed.
