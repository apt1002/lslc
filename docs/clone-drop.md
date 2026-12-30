# Heap Library: Recursive Clone and Drop

Status: working draft. The algorithms, their preconditions, and the Clone
Correspondence Lemma are specified and proved below.

This document specifies two reusable composite algorithms for the heap model:
recursive `clone` and recursive `drop`. They are built entirely from the
atomic operations in [`heap.md`](heap.md). They are not part of the heap model
itself and do not depend on any higher-level calculus.

The heap model's primitive `clone` copies the payload of one empty node. The
operations here copy or destroy complete outgoing lending forests recursively.
For now every node type supports both operations. A later language model may
restrict which payload types are cloneable or droppable.

## Disposing a root tree

Let r be a persistent root of the active mutator's lending forest Fₘ. To
dispose of the whole tree rooted at r:

1. Discard every loan edge in the tree. A leaf loan is removed directly; a
   non-leaf loan is spliced onto its lender and removed. Repeating this leaves
   r as a leaf with no loan edges below it.
2. Recursively `drop` the tree rooted at r as described below.

Because step 1 leaves r as a leaf persistent root, the `drop` operation below
handles `mutates` and `shares` roots uniformly.

## Dropping a persistent root

Let p be a leaf persistent root of Fₘ pointing to a node v. The operation
`drop(p)` removes p and, if no other persistent owner of v remains, destroys v
and every tree uniquely owned through v:

1. If p is labelled `shares`, apply the heap operation for discarding a
   `shares` pointer. If rc(v) > 1, p is removed and the operation ends. If
   rc(v) = 1, p is relabelled `mutates` and the operation continues.
2. Attach a leaf `borrows+mutates` loan q to v below p. Pointer p is
   suspended while q exists.
3. While v has outgoing persistent roots, choose one root r of Fᵥ and use
   whole-tree `take` through q to move the tree rooted at r into Fₘ. Dispose
   of that moved tree using the procedure above.
4. When v has no outgoing roots, discard q. Pointer p is now a leaf again.
5. Free v using p.

All steps use heap primitives in their permitted modes. In particular,
discarding a loan is allowed on a non-leaf edge, while the heap primitive that
discards a `shares` root requires a leaf. The target of a retained `shares`
pointer is not recursively destroyed because another owner remains.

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
a recursive copy of v's outgoing lending forest.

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
- A supported loan tree is duplicated with the same labels and lender links.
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
intended correspondence maps v and every other node of R(v) to a fresh copy.
For a copied edge whose target w lies in R(v), the copy targets the copy of
w; for a copied edge whose target w lies outside R(v), the target remains w.
Thus a duplicated `shares` edge retains the original shared target, as does a
duplicated loan whose target lies beyond a `shares` boundary.

A node v is **cloneable**, written K(v), if every lending forest Fᵤ with u
reachable from v by zero or more persistent edges contains no
`borrows+mutates` edge. Equivalently, Fᵥ contains no `borrows+mutates` edge
and every persistent edge in Fᵥ targets a cloneable node. This recursion is
well founded because H1 makes the persistent graph finite and acyclic.

This is a structural condition, separate from whether a payload type supports
cloning; in this model every payload type does.

### Clone precondition

A pointer is **mutably clear** if it has no `borrows+mutates` borrower in its
lending forest. By H4's condition on indirect lenders, this is equivalent to
having no `borrows+mutates` indirect borrower.

The precondition for `clone(p)` is K(v). It implies that every edge in every
lending forest Fᵤ with u persistent-reachable from v is mutably clear: a
`borrows+mutates` borrower would itself be a `borrows+mutates` edge in Fᵤ,
which K(v) forbids. The algorithm uses generalized read-only dereference,
so those pointers need not be leaves. Repeated read loans created by cloning
are `borrows` or `borrows+shares`, so the working pointers remain mutably
clear as borrowers accumulate.

In particular, a tree containing an outstanding `borrows+mutates` loan
anywhere in the visited mutable region is not cloneable. Cloning a place while
it is being mutated is forbidden. The caller must finish and repay that
mutable loan before cloning.

### Precondition safety

Assume K(v). The source p is a leaf `borrows` loan. Every lending forest Fᵤ
with u persistent-reachable from v contains no `borrows+mutates` edge, so H4
makes every slot pointer in those lending forests mutably clear. Read-only
dereference along any supporting persistent path is therefore permitted even
when a source slot is not a leaf. Copying a `mutates` slot recurses into its
target, which lies in R(v) and again satisfies K. Duplicating a `shares` slot
uses read-only dereference and sharing; duplicating a `borrows+shares` slot
uses read-only dereference with mode `borrows+shares`; duplicating a `borrows`
slot uses read-only dereference with mode `borrows`. Fresh nodes are populated
by whole-tree primitive construction. None of these steps needs a
`borrows+mutates` pointer, and a source slot is never required to be a leaf;
the only leaf pointers are fresh access loans on fresh nodes.

Thus K(v) guarantees that every heap primitive used by clone is applicable
and no precondition can fail after the operation starts.

### Clone Correspondence Lemma

**Lemma (Clone Correspondence).** Let the heap graph satisfy H1–H5, let p
be a leaf `borrows` loan in Fₘ pointing to v, and suppose K(v). Then
`clone(p)` terminates using only permitted heap primitives and produces:

1. a fresh node v′ with a leaf `mutates` root x in Fₘ;
2. a bijection φ : R(v) → R′ onto a set R′ of fresh nodes, with
   φ(v) = v′ and with each φ(u) having the same payload as u;
3. for each u ∈ R(v), an edge bijection between Fᵤ and the lending forest
   of φ(u) preserving modes, lender-to-borrower structure, and branch labels,
   with each target mapped by φ when it lies in R(v) and left unchanged
   otherwise; in particular, copied `shares` edges retain their original
   targets and increase their reference counts;
4. all pre-existing edges retain their source, target, label, and lender; x
   is the only new edge of Fₘ at completion;
5. every φ(u) with u ∈ R(v) satisfies K; in particular v′ is cloneable; and
6. H1–H5 hold after the clone.

The edge and target correspondence preserves H3 support, local branch labels,
and local support paths for every duplicated loan.

If K(v) does not hold, the operation is not available: a machine attempting
it stops without performing an invalid heap step, H1–H5 remain true, and no
clone correspondence is claimed.

### Constructing the copy

The clone is assembled in Fₘ as fresh trees matching the source lending
forest, then given as whole trees to the fresh node v′. It uses only the heap
primitives listed in [`heap.md`](heap.md).

The construction proceeds in two passes over the finite `mutates`-tree R(v).
First, traverse R(v) from v and use primitive cloning through a leaf
`borrows` loan to allocate every fresh node φ(u). Each φ(u) initially has a
leaf `mutates` root xᵤ in Fₘ and an empty outgoing lending forest. The
source loans needed for the traversal are temporary read-only dereferences
and are discarded after use.

Then populate the fresh nodes in postorder, so the copy of every owned node is
complete before it is attached to the node that owns it. To populate φ(u),
attach a leaf `borrows+mutates` access loan qᵤ below xᵤ. On the staging
lending forest Fₘ, construct one tree for each root edge r of Fᵤ, then use
whole-tree `give` through qᵤ to move it into F_{φ(u)}:

- If r is `mutates` to w, then w lies in R(v). Its copy φ(w) has already
  been populated, and the still-leaf root x_w is the copy of r. Attach the
  copies of the loan edges below r to x_w and give the whole resulting tree to
  φ(u).
- If r is `shares` to w, then w lies outside R(v). Dereference a source
  read loan at r with mode `borrows+shares`, obtain a leaf
  `borrows+shares` loan to w, and apply `sharing`. This produces a fresh
  `shares` root r′ to the original w. Attach the copies of the loan edges
  below r to r′ and give the whole tree to φ(u).

Finally discard qᵤ. The root xᵤ is a leaf again, and the only remaining
roots created by the clone are the root x_v for v′ and the roots x_w that
have not yet been placed in their owning nodes.

To attach copies of the loan edges below a source edge, first create leaf
placeholders for all its direct borrowers before extending any of them. A
copied loan receives the same branch label as its source edge. This is done by
following the first edge of the source loan's local support path before
extending further; any temporary intermediate loans are discarded afterwards,
so the final splice preserves that first branch at the destination lender.
When the destination lender is still a leaf, create a temporary leaf
`borrows` anchor with the same target, or a `borrows+shares` anchor when a
same-target loan needs that mode. A co-borrower with the lender's target is
made by copying the anchor and, when necessary, demoting a copied
`borrows+shares` edge to `borrows`. A co-borrower with a different target is
made by copying the anchor, following a persistent path from the lender's
target to the borrower's target with read-only dereferences, and then
discarding the intermediate loans to splice the final loan onto the desired
lender. The final dereference has mode `borrows+shares` exactly when the
source loan has that mode; H3 supplies a `shares`-ended path in that case.
When a copied `borrows` edge needs a same-target `borrows+shares` borrower, the
copied lender is made provisionally as `borrows+shares`, its borrower
placeholders are created, and the lender is then demoted to `borrows`.
Once all borrower placeholders exist, recurse on each borrower and remove every
temporary anchor and intermediate loan.

K(v) makes every pointer used in these paths mutably clear, so each
dereference is permitted. Temporary anchors are never carried into the final
lending forest. The construction terminates because R(v), each lending
forest, and every copied tree are finite.

### Proof of the Clone Correspondence Lemma

The proof is by induction on |R(v)| in postorder, with an inner induction on
the size of each source lending tree as the loan edges below it are copied.
The construction above performs every step with a permitted heap primitive,
so termination establishes the opening claim of the lemma.

**Persistent-path convexity of R(v).** No persistent path enters R(v) from
outside it. A persistent path starting in R(v) either stays in R(v) and
uses only `mutates` edges, or leaves R(v) through a `shares` edge and never
returns. To see this, every node w ∈ R(v) other than v has a unique incoming
persistent edge, namely its incoming `mutates` edge, by H2. Entering such a
w by another persistent edge would contradict H2. The only possible first
entry at v would close a persistent cycle with the path from v to the
starting point, contradicting H1. Similarly, relabelling a `shares` edge to
return into R(v) would give a second incoming persistent edge or a cycle.

We now verify the six conclusions.

1. Primitive cloning creates v′, and the final discard of qᵥ leaves exactly
   the fresh `mutates` root x : m → v′ in Fₘ. All staging roots have been
   either given to a fresh node or removed.
2. The first pass creates one fresh node for each u ∈ R(v), in bijection
   with R(v), and primitive cloning copies the payload of every u. Thus
   φ(v) = v′ and payloads match.
3. Root-by-root construction preserves every slot's mode, lender link, and
   branch label. Each copied loan follows its source local support path from
   the target of its lender, so the first branch beyond the copied lender is
   the source branch; discarding temporary anchors splices that branch onto
   the final lender.
   A source `mutates` edge is copied as a new `mutates` edge to φ(w); a
   source `shares` edge is duplicated as a `shares` edge to the unchanged
   target w; and a loan is duplicated with its label and lending relation.
   If a loan's target w lies in R(v), convexity says its supporting
   persistent path stays in R(v) and maps under φ, so its copy targets
   φ(w). If w lies outside R(v), the shared suffix of its supporting path is
   not copied, so the duplicated loan targets w. This is a bijection of
   edges and of lenders for each u ∈ R(v). Copied `shares` edges increase
   rc(w) exactly once per copied edge.
4. The construction only adds fresh edges and loops, removes only temporary
   anchors and intermediate loans, and gives those fresh trees into fresh
   nodes. Every pre-existing edge keeps its source, target, label, and
   lender. Only x remains as a new edge of Fₘ.
5. Let u ∈ R(v). F_{φ(u)} has no `borrows+mutates` edge because it is a
   copy of Fᵤ and K(v) forbids such an edge in Fᵤ. For each persistent edge
   e in F_{φ(u)}, either e is copied from a `mutates` edge of Fᵤ, whose
   target φ(w) satisfies K by induction because w ∈ R(v) is strictly closer
   to a leaf of R(v), or e is copied from a `shares` edge whose unchanged
   target w satisfies K because w is persistent-reachable from v. Hence
   every φ(u) satisfies K, and in particular K(v′).
6. We check H1–H5:
   - **H1.** The fresh nodes and copied edges form a finite acyclic family
     attached to the unchanged graph only by duplicate `shares` edges and
     loans; no pre-existing node points to a fresh node, so no cycle can
     return to fresh nodes. The fresh copy of R(v) is itself a tree. Every
     fresh node has rc = 1 from its unique incoming `mutates` edge, roots
     retain their mutators, and shared targets only gain incoming `shares`
     edges.
   - **H2.** Every copied `mutates` edge targets a fresh node and is its
     unique incoming persistent edge. Duplicated `shares` edges target nodes
     that already had an incoming `shares` edge and therefore no incoming
     `mutates` edge by H2. No existing `mutates` edge changes target.
   - **H3.** Lender links and branch labels in each copied lending forest
     match the source. For a copied loan, take its source supporting path. Its
     portion in R(v) maps by φ and its portion outside R(v) is unchanged, by
     convexity and the construction. The copied path starts at the
     corresponding copied root, has the same first branch after the copied
     lender's target, and retains the required final edge: `borrows` accepts
     the persistent path as copied, and `borrows+shares` retains the
     `shares`-ended final edge. This also preserves H3's strong support clause
     for indirect lenders, since every indirect-lending relation and
     corresponding target path is preserved.
   - **H4.** The condition on indirect lenders in H4 is unchanged because
     labels and lender links are copied. For two relevant pointers in the same
     copied lending forest, a `mutates`-path between their targets maps under
     φ when both targets lie in R(v), is unchanged when both lie outside, and
     is impossible in the mixed case by convexity. Thus overlap is preserved
     on corresponding targets, and the copied indirect-lending relation gives
     the same comparability among overlapping mutable pointers as in the
     source.
   - **H5.** A new loan occurs only in a copied lending forest. Its supporting
     path is the copied counterpart of the source loan's support path,
     constructed above. No mutator can have a branch-clear
     `borrows+mutates` access to a fresh node: no such edge existed before the
     clone and the construction creates none. Thus a leaf persistent edge f of
     a mutably borrowed node
     lies in an unchanged lending forest. The portion of a new loan's support
     path outside R(v) is unchanged from the source path; any persistent edge
     f in it would already have occurred in that source path, contradicting
     H5 before the clone. Hence every new loan has a supporting path avoiding
     f.

This completes the proof. ∎

## Relationship to higher levels

Higher-level specifications may use `clone` and `drop` as library operations
instead of repeating recursive heap sequences. Their only interface with the
heap model is a leaf pointer of the appropriate mode, the target's outgoing
lending forest, and the heap invariants. No higher-level concept is needed.
