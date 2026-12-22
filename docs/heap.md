# Lightly-Soiled Lambda Calculus: Design

Status: working draft; heap model and invariants under development.

This document records the mathematical model and invariants of LSLC. It begins
with the heap graph and its loan invariants. The continuation calculus and
lambda calculus are documented separately in
[`../continuations/docs.md`](../continuations/docs.md) and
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

**Definition 1 (Heap graph).** A heap graph \(H\) consists of:

- a finite set \(V\) of nodes;
- a distinguished set \(\mathrm{Mutator} \subseteq V\);
- for every node \(u \in V\), a finite set \(E_u\) of outgoing edges; an edge is
  identified by its source \(u\) and an outgoing slot \(\operatorname{slot}(e)\),
  and carries a target \(\operatorname{tgt}(e) \in V\) and a label drawn from
  the five modes below; and
- for every node \(u \in V\), a forest \(F_u\) on \(E_u\), called the **support
  forest** at \(u\). The vertices of \(F_u\) are the edge identities in \(E_u\);
  each edge has at most one parent in \(E_u\), there are no cycles, and the
  roots of \(F_u\) are exactly the persistent pointers from \(u\).

Distinct edges in \(E_u\) may have the same target. Let
\(E = \bigcup_{u \in V} E_u\). For \(e \in E_u\), write
\(\operatorname{src}(e) = u\). The edge identity is its source-slot pair, so
parallel edges from \(u\) to the same target are distinguished and can carry
different labels and different positions in the forest.

The forest structure is on edge identities. An edge \(e\) is a **descendant**
of \(f\) if \(e \neq f\) and repeated parent steps from \(e\) reach \(f\); then
\(f\) is an **ancestor** of \(e\). We write **ancestor-or-self** when equality
is permitted. A pointer is a **leaf** of \(F_u\) if it has no descendants in
\(F_u\).
Every root is persistent, so every loan pointer is a descendant of a
persistent pointer. In particular, a persistent pointer is never a descendant
of another pointer.

Parallel edges from \(u\) to the same target are distinct vertices of \(F_u\).
They may lie in different branches or one may be an ancestor of the other, but
they are never the same vertex.

The heap graph must be acyclic. Mutator nodes have no incoming edges.

An edge \(u \to v\) represents a pointer stored in \(u\) and referring to \(v\).
The label belongs to the pointer, not to the target node.

| Label | Notation | Persistent? | Meaning |
|---|---:|---:|---|
| `mutates` | \(*\) | yes | Mutable ownership pointer. An all-`mutates` path from a mutator grants unique ownership; under a shared ancestor it confers no mutation permission. |
| `shares` | \(\$\) | yes | Persistent shared ownership. It can be used to create read-only and shared loans. |
| `borrows` | \(\&\) | no | Temporary read-only access. It is sufficient to clone the value and produce a `mutates` pointer to the copy. |
| `borrows+mutates` | \(\&*\) | no | Temporary exclusive access used to mutate a value. It must eventually be repaid according to the loan's protocol. |
| `borrows+shares` | \(\&$\) | no | Temporary access sufficient to increment the reference count and obtain a persistent `shares` pointer. |

Call `mutates` and `shares` edges **persistent**, and call the other three
labels **loans**. A **persistent path** contains no loan edges. An
**`mutates`-path** consists entirely of `mutates` edges. A **`shares`-path**
is a persistent path containing at least one `shares` edge.

The support forests induce a lexicographic relation on paths from the same
source node to the same target. Compare two distinct paths from a node \(u\) to
the same target at the first edge where they differ; if one of those edges is a
descendant of the other, the path through the descendant edge is the
**descendant** of the other path, and otherwise the paths are incomparable.

Access permission depends on the whole path, not just the final edge. In
particular, in a path \(u \xrightarrow{\text{shares}} v
\xrightarrow{\text{mutates}} w\), the second pointer behaves like a `shares`
pointer for read-only access when the value is reached from \(u\): it conveys
no mutation permission. It remains a `mutates` edge in the graph, while the
whole path is a `shares`-path because it contains a `shares` edge. This is the
lazy interpretation of `fix`; the heap graph does not need to be rewritten
recursively when a node becomes shared.

For now, edges refer to whole nodes. Mutable slices may later require pointers
to ranges or places within a node; the invariants should be written so that
this refinement can be made without changing their meaning.

## Reference counts

**Definition 2 (Reference count).** The reference count of a node \(v\) is the
number of incoming persistent pointers:

\[
\operatorname{rc}(v)
  = \left|\{\, e \in E \;\mid\; \operatorname{tgt}(e) = v \text{ and }
       \operatorname{label}(e) \in \{\text{mutates}, \text{shares}\} \,\}\right|.
\]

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
every node \(v\),

\[
\operatorname{rc}(v) = 0 \iff v \in \mathrm{Mutator}.
\]

### H2: Unique mutation ownership

If there is a non-empty `mutates`-path from a mutator to a node \(v\), then
\(v\) has no incoming persistent edges other than the final edge of that path,
and \(\operatorname{rc}(v) = 1\).

Thus such a node has neither an incoming `shares` edge nor any other incoming
`mutates` edge. A `mutates` edge whose source is reached only through a shared
ancestor does not by itself trigger H2; for example, the target of a `mutates`
edge below a shared node may have a larger reference count.

### H3: Support forest and local loan support

For every node \(u\) and every pair of pointers \(e, f \in E_u\) with \(f\) an
ancestor of \(e\) in \(F_u\), there is a persistent path from
\(\operatorname{tgt}(f)\) to \(\operatorname{tgt}(e)\). This is the strong
support condition supplied by the forest.

In addition, for every loan edge \(e\) from a node \(u\) to a node \(v\), let
\(r\) be the root of the tree of \(F_u\) containing \(e\). Then \(r\) is a
persistent pointer, and there is a supporting persistent path from \(u\) to
\(v\) that starts with \(r\) and continues with a persistent path from
\(\operatorname{tgt}(r)\) to \(v\). The mode of this path is determined by the
label of \(e\):

- if \(e\) is `borrows`, the supporting path is any persistent path;
- if \(e\) is `borrows+mutates`, the supporting path is a `mutates`-path; and
- if \(e\) is `borrows+shares`, the supporting path is a `shares`-path.

The supporting path starts at the source of the loan and has the same end node
as the loan edge; H3 does not depend on how \(u\) itself is reached. The loan
edge is a descendant of the first edge of its supporting path in \(F_u\). In
particular, the supporting path for a `borrows+mutates` pointer contains only
`mutates` edges and no loan edges, so a mutable loan can only be taken from a
node with an exclusively mutable path to the target.

### H4: Loan-path support

Every path from a node \(u\) to a node \(v\) that contains a loan pointer has at
least one persistent supporting path from \(u\) to \(v\) of which it is a
descendant.

Other persistent paths from \(u\) to \(v\) are unrelated and need not be
comparable with the loan path. This is the path-level consequence of H3:
replacing each loan edge in a path by a supporting persistent path produces a
persistent path whose first difference from the original is at its first loan
edge. That loan edge is a descendant of the first edge of its support by H3, so
the original path is a descendant of the supporting path.

### Node classes

A node is **mutable** if it is a mutator or is reachable from a mutator by a
non-empty `mutates`-path. A node is **shared** if it is reachable from a mutator
by a `shares`-path.

**Lemma 1 (partition).** Every node is either mutable or shared, and no node is
both.

*Proof.* A mutator is mutable by definition. Any other node \(v\) has
\(\operatorname{rc}(v) > 0\) by H1, so it has an incoming persistent edge.
Following incoming persistent edges backwards terminates at a mutator because
the graph is finite and acyclic. The resulting persistent path is either a
`mutates`-path or contains a `shares` edge, so \(v\) is mutable or shared.

For disjointness, suppose \(v\) has both a `mutates`-path \(P\) and a
`shares`-path \(Q\) from mutators. If the last edge of \(Q\) is a `shares`
edge, H2 applied to \(v\) gives a contradiction. Otherwise the last edge of
\(Q\) is a `mutates` edge, so H2 says it must be the final edge of \(P\).
Removing that final edge from \(Q\) leaves a `shares`-path to the predecessor
of \(v\), which is also on \(P\). Repeating this argument backwards along
\(P\) would give a `shares`-path into a mutator, contradicting H1.

These classes are respected by loans:

- If \(u\) borrows+mutates \(v\), then \(u\) and \(v\) are both mutable or both
  shared.
- If \(u\) borrows+shares \(v\), then \(v\) is shared.
- If \(u\) borrows \(v\) and \(u\) is shared, then \(v\) is shared. If \(u\) is
  mutable, \(v\) may be mutable or shared.

Each follows by concatenating a path from a mutator to \(u\) with the supporting
path from \(u\) to \(v\) supplied by H3. In particular, a `borrows+mutates`
edge in the shared class lies below a shared path and does not confer mutation
permission; it can only be an effective mutation in the mutable class. These
facts narrow the cases that H5 needs to consider, but do not replace it.

### H5: Overlapping loans and mutable access

Two pointers overlap when their target places overlap. Initially the target is
a whole node; the definition will later be refined to cover ranges and places
inside nodes, such as slices.

For any two loan pointers that overlap and are held from the same mutator:

- if one is `borrows+mutates` and the other is `borrows` or `borrows+shares`,
  the read-only/shared loan must be a descendant of the mutable loan; and
- if both are `borrows+mutates`, they must be comparable in the support
  forest. One is then a descendant of the other, and the nested loan is the
  descendant of the mutable loan from which it was obtained.

Consequently, two overlapping `borrows+mutates` pointers cannot both be leaves,
and a `borrows+mutates` pointer cannot be a leaf while an overlapping
read-only or shared loan is present: the mutable pointer has that loan as a
descendant, so it is not a leaf.

Thus an overlapping read-only or shared loan is a descendant of the mutable
loan, while two overlapping mutable loans are merely required to be comparable,
with the inner loan the descendant. Requiring each of two mutable loans to be
an ancestor of the other would be contradictory.

## Mutator model

A mutator is an active root node. Its state consists of a control state and
its local pointers, which are its outgoing edges \(E_m\); their support
structure is the forest \(F_m\). In addition, the mutator has an implicit
`borrows+mutates` pointer to itself. This virtual pointer is not an edge of
\(E_m\), and does not appear in \(F_m\). It gives the mutator authority to
borrow from its local persistent pointers, to dereference its local loans, and
to manipulate pointers of a node it can mutably borrow.

Mutators are the only agents that take steps. Each step is atomic and local to
one mutator. A step may inspect the forest \(F_m\) of the mutator and the
forest \(F_u\) of the node it is mutating; it must not search the rest of the
graph or compute global reachability. The support forest is **per-node**:
every forest operation below modifies exactly one \(F_u\) at a time.

## Support forests and forest operations

For an edge \(e \in E_u\), write \(\operatorname{parent}_u(e)\) for its parent
in \(F_u\) (undefined when \(e\) is a root), and
\(\operatorname{children}_u(e)\) for its children in \(F_u\). A pointer is a
**leaf** if it has no children in its forest. All roots of \(F_u\) are
persistent, so every loan is a descendant of a persistent root and has a
parent.

**Leaf rule.** A step that uses a pointer requires it to be a leaf. This
includes reading, writing, borrowing, dereferencing, reborrowing, copying,
demoting, fixing, sharing, cloning, taking, giving, and freeing. The explicit
exception is discarding a loan, which may be applied to a non-leaf edge.

**Splicing a loan.** To discard a loan \(e \in E_u\):

- if \(e\) is a leaf, remove it from \(F_u\);
- if \(e\) is not a leaf, let \(p = \operatorname{parent}_u(e)\) and replace
  every child \(c\) of \(e\) in \(F_u\) by a child of \(p\). Then remove \(e\).

The parent \(p\) is defined because \(e\) is a loan. This splices the children
of \(e\) onto its parent. It does not change the ancestor relation between any
two edges that remain in \(F_u\). It is therefore the standard operation for
discarding any loan (`borrows`, `borrows+mutates`, or `borrows+shares`), and it
is why a non-leaf loan can be discarded without orphaning its descendants.

**Attaching a loan.** To insert a new loan \(e\) into \(F_u\), choose a parent
\(p \in E_u\) and add a fresh edge with no children as a child of \(p\). The
parent \(p\) must be a leaf if the operation is using \(p\) as a pointer. If
the operation is a copy, the new edge is inserted as a sibling of the copied
leaf. The insertion must satisfy the mode check and the conflict check below.

Ancestor support is preserved by concatenation. If a new loan \(e\) is attached
under \(p\) and there is a persistent path from \(\operatorname{tgt}(p)\) to
\(\operatorname{tgt}(e)\), then for every ancestor \(f\) of \(p\) the path from
\(\operatorname{tgt}(f)\) to \(\operatorname{tgt}(p)\) followed by the path
from \(\operatorname{tgt}(p)\) to \(\operatorname{tgt}(e)\) is a persistent
path from \(\operatorname{tgt}(f)\) to \(\operatorname{tgt}(e)\). This is the
local mechanism behind H3.

## Mode checks

The mode of a loan is constrained by the persistent path that supports it.
Recall from H3 that a loan is a descendant of a root, and its corresponding
persistent path from the source of the loan to its target has the following
form:

- `borrows` is supported by any persistent path;
- `borrows+mutates` is supported by a `mutates`-path;
- `borrows+shares` is supported by a `shares`-path.

A path is **mutable** if it contains no `shares` edge, and **shared** if it
contains at least one `shares` edge. A `borrows+mutates` pointer that lies
below a `shares` ancestor is still a valid loan pointer in H3, but it is not an
effective mutation: its path is shared. The same applies to outgoing `mutates`
edges below a `shares` edge.

For a step that creates a loan, the new loan's mode must be compatible with
the effective path from the mutator to the target. The heap model records this
as a mode precondition; the continuation calculus will check that the mode
annotation on the source pointer is not stronger than the effective mode. In
particular, `borrows` is always permitted, `borrows+mutates` is permitted only
on a mutable path, and `borrows+shares` only on a shared path.

## Overlap and conflict check

Two loans overlap when their target places overlap. For the whole-node model,
two loans overlap when their targets are equal. The relation will be refined
for slices and ranges.

Before inserting a loan \(e\) with target \(v\) into \(F_u\), the following
local check must hold against every existing loan \(q\) in \(F_u\) whose target
overlaps \(v\):

- If \(e\) is `borrows+mutates`, no such \(q\) may be `borrows` or
  `borrows+shares`. This is the operational rule that it is not possible to
  make a mutable loan of something which is already loaned for reading.
- If \(e\) is `borrows+mutates` and \(q\) is `borrows+mutates`, then \(q\) must
  be an ancestor of the new edge \(e\) (equivalently, \(q\) is the parent of
  \(e\) or an ancestor of its parent).
- If \(e\) is `borrows` or `borrows+shares`, and \(q\) is `borrows+mutates`,
  then \(q\) must be an ancestor of \(e\).

All other pairs are compatible: in particular, two read-only loans may overlap,
and a new read-only loan may be nested inside an existing mutable loan. When
the new loan is attached to a parent \(p\), the check "\(q\) is an ancestor of
\(e\)" means \(q=p\) or \(q\) is an ancestor of \(p\). This is an inspection of
the local forest, not a search of the heap graph.

If a mutable loan is created as a child of a read-only leaf, the mode check
rejects it. If a mutable loan is created as a child of a mutable leaf, the
conflict check rejects it whenever an overlapping read loan exists anywhere in
\(F_u\). A read loan created while a mutable loan exists is a descendant of the
mutable loan; it is the read loan that becomes the leaf and the mutable loan
that becomes suspended. So the mutable loan cannot be used while the read loan
exists, and after the read loan is discarded the mutable loan is a leaf again.
This is the no-bypass rule.

## Local operations

All operations below are atomic. The source forest is the forest of a mutator
\(m\) unless another node is named.

### Allocation and freeing

**Allocation.** Choose a fresh node \(w \notin V\) and a fresh slot for a
pointer from \(m\). Add \(w\) to \(V\) with no outgoing edges. Add a `mutates`
edge \(e : m \to w\) in the fresh slot as a new root of \(F_m\). The new node is
not a mutator.

**Freeing.** Let \(e\) be a leaf `mutates` root of \(F_m\) pointing to a node
\(v\) with \(E_v = \varnothing\) and \(rc(v)=1\). Remove \(e\) and \(v\).
Because \(e\) is a leaf, it has no descendants; because \(v\) has no outgoing
edges, \(F_v\) is empty.

**Dropping a node.** Freeing a node with outgoing pointers is a composite
operation: use a mutable loan to the node to take or discard its children, and
then free the node. This is the recursive `drop` operation; it is a sequence of
the primitive steps in this section, not a single step.

### Loans and borrowing

**Loan from a persistent root.** Let \(p\) be a leaf root of \(F_m\), pointing
to \(v\), and let \(L\) be a loan mode. If \(p\) is `mutates`, then \(L\) is
`borrows` or `borrows+mutates`; if \(p\) is `shares`, then \(L\) is `borrows`
or `borrows+shares`. Attach a fresh leaf edge \(e : m \to v\) with mode \(L\)
as a child of \(p\). Apply the conflict check to \(e\). The root \(p\) is now
not a leaf and is suspended.

**Dereference.** Let \(p\) be a leaf loan in \(F_m\) pointing to \(u\), and let
\(f \in E_u\) be a pointer from \(u\) to \(v\). Choose a loan mode \(L\) for the
new edge. Add a fresh leaf edge \(e : m \to v\) with mode \(L\) as a child of
\(p\). Apply the conflict check. The mode \(L\) must be compatible with the
persistent path obtained by concatenating \(p\)'s support path with the
persistent path of \(f\) (the edge \(f\) itself if \(f\) is persistent, and
\(f\)'s support path if \(f\) is a loan). If \(p\) is read-only, \(L\) must be
read-only. If \(p\) is `borrows+mutates`, \(L\) is `borrows` or
`borrows+mutates`, except that if the persistent path of \(f\) contains a
`shares` edge, then \(L\) must be `borrows` or `borrows+shares` (a mutable loan
is not valid through a shared path). If \(p\) is `borrows+shares`, then \(L\)
is `borrows` or `borrows+shares`.

**Reborrowing.** Reborrowing is a special case of borrowing: if \(p\) is a leaf
loan in \(F_m\), attach a fresh leaf loan \(e\) with the same target as \(p\)
as a child of \(p\). The mode \(L\) must be permitted by \(p\)'s mode: a
`borrows` may be reborrowed as `borrows`; a `borrows+mutates` may be reborrowed
as `borrows` or `borrows+mutates`; and a `borrows+shares` may be reborrowed as
`borrows` or `borrows+shares`. Apply the conflict check to the reborrow.

**Copying a loan.** Let \(p\) be a leaf loan of mode `borrows` or
`borrows+shares`, and let \(q = \operatorname{parent}_u(p)\). Add a fresh leaf
\(e\) as another child of \(q\) with the same target and mode as \(p\). The
source \(p\) remains a leaf, and both copies remain leaves. This operation is
available only for the two modes that are not affine.

**Demotion.** Let \(p\) be a leaf loan of mode `borrows+mutates` or
`borrows+shares`. Change its label to `borrows` in place. The forest position
is unchanged.

### Access, clone, and sharing

**Reading.** Let \(p\) be a leaf loan of any mode, pointing to \(v\). Reading
returns the payload of \(v\). It does not modify the graph.

**Writing.** Let \(p\) be a leaf loan of mode `borrows+mutates`, pointing to
\(v\), and suppose the path from the mutator to \(v\) is mutable. Writing
replaces the payload of \(v\) with the new value. It does not modify the graph.
If the pointer lies in a shared path, it is not an effective mutable loan and
cannot be used for writing.

**Cloning.** Let \(p\) be a leaf `borrows` loan pointing to \(v\). Allocate a
fresh node \(w\) with the same payload as \(v\) and add a fresh `mutates` root
to \(w\) in \(F_m\). The source pointer remains a `borrows` loan. If the node
type has outgoing pointers, cloning its contents is a recursive sequence of
clones, reads, and gives; the primitive step above is the copy of one empty
node.

**Fix.** Let \(p\) be a leaf `mutates` root of \(F_u\) pointing to \(v\). Change
the label of \(p\) to `shares`. The forest position is unchanged (it remains a
root), and the reference count of \(v\) is unchanged. Fix is shallow: the
`mutates` pointers of \(v\) are not rewritten; they become shared lazily under
the new `shares` path. Because \(p\) is a leaf, it has no descendants to
reparent.

**Sharing.** Let \(p\) be a leaf `borrows+shares` loan in \(F_u\) pointing to
\(v\). Remove the parent link from \(p\) to its parent, and change \(p\)'s label
to `shares`. The edge \(p\) is now a root of \(F_u\) and remains a leaf. The
reference count of \(v\) increases by one, because the loan has become a
persistent pointer.

### Discarding and moving pointers

**Discarding a loan.** Let \(p\) be any loan edge. If \(p\) is a leaf, remove it.
If \(p\) is not a leaf, splice it onto its parent as described above and remove
it. The reference count is unaffected. This is the explicit exception to the
leaf rule; it is the only operation allowed on a non-leaf loan.

**Discarding a `shares` pointer.** Let \(p\) be a leaf `shares` root of
\(F_u\) pointing to \(v\). If \(rc(v) > 1\), remove \(p\) and decrease \(rc(v)\)
by one. If \(rc(v) = 1\), change the label of \(p\) to `mutates`; the reference
count is unchanged. (The last case has an H2 caveat discussed below.)

**Taking a pointer.** Let \(p\) be a leaf `borrows+mutates` loan in \(F_m\)
pointing to \(u\), and let \(e\) be a leaf edge of \(F_u\) pointing to \(v\).
The mutator takes \(e\) from \(u\):

- remove \(e\) from \(F_u\);
- add a fresh edge \(e'\) in \(F_m\) with the same target \(v\) and label as
  \(e\);
- if \(e\) is persistent, \(e'\) is a new root of \(F_m\);
- if \(e\) is a loan, \(e'\) is a child of \(p\) and the conflict check is
  applied.

If \(e\) is persistent, its reference count is unchanged because the incoming
persistent edge moves from \(u\) to \(m\). If \(e\) is a loan, its mode is
preserved and its support is the concatenation of \(p\)'s support and the
support of \(e\) in \(F_u\). The parent \(p\) becomes non-leaf when \(e\) is a
loan.

**Giving a pointer.** Let \(p\) be a leaf `borrows+mutates` loan in \(F_m\)
pointing to \(u\), and let \(e\) be a leaf edge of \(F_m\) pointing to \(v\).
The mutator gives \(e\) to \(u\):

- remove \(e\) from \(F_m\);
- add a fresh edge \(e'\) in \(F_u\) with the same target \(v\) and label as
  \(e\);
- if \(e\) is persistent, \(e'\) is a new root of \(F_u\);
- if \(e\) is a loan, choose a parent \(r \in E_u\), and attach \(e'\) as a child
  of \(r\); the destination \(r\) must be a leaf and must satisfy the support
  and conflict checks. Here the source is \(u\), so the supporting path must
  start from \(u\) and reach \(v\). The step does not compute this path; it
  takes the witness \(r\) from the mode-checked program. The heap operation
  itself attaches the edge to \(r\) in the local forest.

The resulting graph must remain acyclic. For the leaf cases this follows from
the acyclicity of the original graph and the uniqueness of the ownership path;
the general case is one of the proof obligations in the next section.

The pointer taken or given must be a leaf, so that its subtree is not lost. A
pointer that has children can first be discarded (with splicing) or have its
loans discarded.

## Local axioms and proof obligations

The operations in the previous section are the local operational axioms. Each
step inspects only the forest \(F_m\) of the mutator and the forest \(F_u\) of
the node it is mutating, together with the target's reference count and the
number of its outgoing pointers. No step searches for a global path or computes
reachability.

The principal proof obligations are:

- **Preservation of the forest.** Every insertion adds a leaf, every removal
  removes a leaf or splices a loan, and `splice` preserves the ancestor relation
  among all remaining edges. This is the structural part of H3.
- **Leaf discipline and no bypass.** Only a leaf may be used. The only
  exception is discarding a loan. In particular, a mutable loan that has an
  overlapping read loan as a descendant is not a leaf and cannot be used.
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
  complete a path back to the mutator. Acyclicity of `give` for the general
  loan case still needs the argument that the destination node cannot be an
  ancestor of the pointer's target; this should follow from the leaf rule and
  H2, but it has not been written out.
- **H2:** preserved by allocation, borrowing, dereference, copy, demotion,
  `fix`, `share`, discarding a loan, taking, giving, and freeing. There is one
  open case: the conversion in **discarding a `shares` pointer** when
  \(rc(v)=1\). If \(v\) is shared and has a `mutates` descendant \(w\) that has
  meanwhile acquired another incoming `shares` edge (which H2 allows while
  \(v\) is shared), converting \(v\)'s last `shares` pointer to `mutates`
  creates a `mutates`-path to \(w\) while \(rc(w)>1\), violating H2. This
  needs a local condition or a richer per-node state. For example, a
  `borrows+shares` loan can be taken to \(v\), dereferenced along \(v\)'s
  `mutates` edge to \(w\), and then shared to give \(w\) a second owner before
  \(v\)'s last `shares` pointer is discarded.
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
  on creating a mutable loan while an overlapping read loan exists.
- **No garbage:** every operation preserves the reference-count condition, so
  there is no separate garbage-collection step.

The definitions above are therefore complete as local state transitions, but
the proof of H2 has the `shares`-to-`mutates` gap, and the mode-specific part of
H3 still needs an operational notion of the effective path.

## Points still to settle

- **Converting the last `shares` pointer to `mutates`.** As described under H2,
  dropping the last `shares` pointer can create a `mutates`-path into a shared
  subtree. A local rule is needed to prevent this, for example by recording for
  each node whether its `mutates` closure contains any separately shared node,
  or by restricting the conversion to subtrees with no extra incoming shares.
  The simple rule "if \(rc(v)=1\) convert to `mutates`" is not sufficient.
- **Effective mode in local rules.** A `borrows+mutates` or `mutates` edge
  below a `shares` edge is not an effective mutation. To decide `write`,
  `dereference` mode, and `give` support locally, the mutator needs to know
  whether the path is mutable or shared. The options are to carry an effective
  mode on each local pointer or to let the continuation calculus perform the
  check. This choice should be settled before the proof is formalised.
- **Giving a loan pointer.** When a loan is given to a node, the destination
  needs a persistent path to the loan's target. The current axiom takes a
  parent witness \(r\) in the destination forest rather than searching for the
  path, but the mode-checking rules that produce this witness are still to be
  written. It should be checked whether this witness can always be made local
  (for example, by requiring the loan to be moved only along an existing
  persistent tree).
- **Acyclicity of `give`.** A persistent pointer given to a node could in
  principle point back into the node's descendant subtree. The leaf rule and
  unique ownership should prevent this for mutable pointers, but the general
  shared case needs a proof or an explicit local acyclicity condition.
- The exact overlap relation for nested nodes and for array slices must be
  defined. In particular, whether a loan to a parent node conflicts with a loan
  to one of its descendants, and how disjoint slices remain incomparable so
  that they can be mutated concurrently.
- Array slices will require an account of *places* or ranges inside a node,
  including what it means to repay a mutable slice at the same address and with
  the same length.
