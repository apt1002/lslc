# Agent log

## 2026-12-22

### Workspace

- `DESIGN.md` was moved to `docs/heap.md`.
- Added placeholders `docs/continuations.md` and `docs/lambda-calculus.md`.
- Added `plan.md` and this log after the user pointed out `~/AGENTS.md`.
- Mathematical notation in Markdown uses plain Unicode rather than LaTeX/MathJax
  (for example Eᵤ and u →ₛ v →ₘ w).

### Heap model state

- The support forest is per-node: each Fᵤ is a forest on the outgoing edge
  identities Eᵤ.
- Roots of Fᵤ are persistent (`mutates` and `shares`); loans are
  descendants. Leaves are the only pointers that may be used, except when
  discarding a loan.
- Definition 1 was tightened so edges are source-slot pairs and parent is
  authoritative; H2 was strengthened so every `mutates` edge uniquely owns its
  target, including below a `shares` edge.
- Discarding a non-leaf loan splices its children onto its parent.
- H2's wording was corrected: a `mutates`-path from a mutator implies no other
  incoming persistent edges and `rc = 1`.
- The local operational definitions are now written in `docs/heap.md`:
  allocation, free, loan, dereference, reborrow, copy, demote, read, write,
  clone, fix, share, discard loan, discard `shares`, take, and give.
- The conflict check rejects creating an overlapping `borrows+mutates` loan
  while any read loan exists. A read loan may instead be nested under a
  mutable loan, which suspends the mutable loan by the leaf rule.
- Resolved the last-`shares` H2 gap by requiring a `borrows+shares` loan to
  be supported by a `shares`-ended persistent path (whose final edge is
  `shares`), rather than merely by a path containing a `shares` edge. An
  outgoing `mutates` edge below a shared node therefore cannot carry separate
  share authority, so converting the last `shares` pointer back to `mutates`
  preserves H2.

### Open issues recorded

- Effective mode is not yet stored in the forest. Deciding whether a
  `mutates`/`borrows+mutates` edge lies below a `shares` edge is needed for
  `write`, dereference mode, `give` support, and checking `shares`-ended
  support. Options: a per-pointer effective mode or a mode-checker obligation.
- `give` of a loan takes a parent witness in the destination forest rather
  than searching for a supporting path; the rules producing that witness are
  still to be written.
- Acyclicity of `give` in the general shared case needs a proof or a local
  condition.
- Overlap is defined by mutable-ownership reachability: two pointers overlap
  when there is a possibly empty `mutates`-path from either target to the
  other. Arbitrary graph reachability is too strong, because a `shares` edge
  does not give mutation authority over its target. Slices and ranges still
  need a place-level refinement.
- H5 was simplified to ancestor-label monotonicity for `borrows+mutates`
  pointers, plus comparability of overlapping pointers labelled from
  {`mutates`, `borrows`, `borrows+mutates`}. Pairs of two `borrows` pointers
  are exempt because copying deliberately creates sibling read loans.
- Dereference mode now depends only on the labels of the traversed pointer f
  and the parent loan p: `shares`/`borrows+shares` permit `borrows+shares`,
  and `mutates`/`borrows+mutates` permit `borrows+mutates` when p is
  `borrows+mutates`; `borrows` is always permitted.
- Loaning a pointer to its parent is restricted to the target of the loan's
  forest parent, and the two targets must differ. Giving can move a non-leaf
  and its whole support subtree.
- Initial conflict-check analysis: under H2, H3, H5, and the leaf rule, the
  conflict check appears unable to fail for root loans, dereference, reborrow,
  take, or copy. Shared targets cannot overlap mutable targets, and for a
  mutable-reachability path an existing overlapping loan is forced to be an
  ancestor of the leaf parent. `give` still needs a separate argument because
  it inserts into another node's forest and can move a subtree.
