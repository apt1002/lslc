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

## 2026-12-24

### Whole-tree moves and removal of explicit checks

- Replaced single-edge `take` and `give` with whole-tree moves. The
  authorising pointer p must be a leaf `borrows+mutates` loan; the moved unit
  is an entire tree consisting of a persistent root and all of its descendants.
- `give` moves a whole tree from Fₘ to Fᵤ, with p ∉ S to prevent a cycle.
  `take` moves a whole tree from Fᵤ to Fₘ; the corresponding exclusion is
  automatic because p ∈ Eₘ and S ⊆ Eᵤ.
- Persistent pointers can again be moved, as whole trees: the persistent root
  changes source while its target, label, reference count, and descendants
  are preserved.
- Removed the separate "Mode checks" and "Overlap and conflict check"
  sections and the conflict-check preconditions from the operations. The
  proof status now records why each operation preserves H3 and H5 without
  them: ordinary insertions attach a fresh leaf below a leaf parent, while
  whole-tree moves preserve internal ancestry and H2/H3/the mutable/shared
  partition exclude forbidden cross-forest overlaps.
- Acyclicity of whole-tree `give` is proved from p ∉ S: any moved target
  reaching u would force p into S or contradict the mutable/shared partition.
  Acyclicity of `take` follows because moved edges acquire source m and no
  edge targets a mutator.
- H3 mode support is now established directly by induction from the operation
  rules, so the local effective-mode precondition is no longer needed. A leaf
  `borrows+mutates` loan in Fₘ necessarily has a `mutates` root and is an
  effective mutable loan.
- Confirmed that converting the sole incoming `shares` root p to `mutates`
  preserves H3: a `borrows+shares` loan from the same mutator supported by p
  would have to be a descendant of p, contradicting p being a leaf; another
  mutator has no supporting path to p's source. For p in Fᵤ with u ≠ m,
  deriving such a loan through p makes the mutator's leaf pointer to u
  non-leaf, so u is no longer mutably accessible while the loan exists.

### Pivot operation

- Added `pivot`: when a mutator m has a leaf `mutates` edge e : m → u, m
  removes e from Fₘ, ceases to be a mutator, and adds a fresh `mutates` edge
  e′ : u → m as a leaf root of Fᵤ, making u the new mutator. The operation is
  self-inverse by pivoting on e′.
- No pointers stored at m or u move except the reversed edge: Eₘ \ {e} stays
  at m and Eᵤ stays at u. This supports growing and shrinking stack frames and
  switching between coroutines or generators.
- Recorded the consequence that e is the only incoming edge of u: another
  incoming persistent edge would violate H2, and an incoming loan would give
  a supporting path through e, either reaching the mutator m or placing the
  loan below the leaf e. Pivot therefore leaves u with no incoming edges and
  gives m the unique incoming persistent edge e′.
- Updated the per-node forest scope statement: pivot is the sole operation that
  touches two forests, Fₘ and Fᵤ.
- Followed through the invariants: H1 acyclicity and rc, H2 unique ownership,
  H3 support paths, H5 conflict ordering, and the mutable/shared partition are
  all preserved. Pivot creates no new overlap among pre-existing targets; its
  only new target is m in Fᵤ, and no pre-existing Fᵤ target can overlap m.

### Leaf-support lemma and systematic preservation proofs

- Replaced the "Proof status" section in `docs/heap.md` with "Local axioms
  and preservation proofs", organized as an induction over atomic steps:
  graph-preserving, node creation/removal, loan insertion, relabelling/removal,
  whole-tree moves, and pivot. Dropping a node is handled as a composite
  sequence of primitive steps.
- Recorded the leaf-support lemma as an auxiliary operational invariant:
  if a mutator has a leaf `borrows+mutates` pointer to u (or is u itself via
  its implicit pointer), and f is a leaf persistent edge of Fᵤ, then no loan
  edge has a supporting persistent path containing f.
- The lemma is not a consequence of H1–H5 alone; it follows by induction over
  operations. It is needed when `fix` relabels a leaf `mutates` root or when
  discarding a `shares` root removes or relabels it, because existing loan
  support paths may otherwise pass through that persistent edge.
- Reorganized the H1–H5 arguments as preservation proofs covering every
  operation group, preserving the existing detailed acyclicity, `give`,
  `take`, and `pivot` arguments. Added the leaf-support argument for the
  discard-sole-`shares` relabelling case in H5.
- Updated `docs/heap.md` status wording and removed the completed heap-proof
  item from `plan.md`; only the array-slice place refinement remains open.
- Moved the `Node classes` material out from between H4 and H5, restoring the
  uninterrupted H1–H5 sequence, and placed Lemma 1 and the loan-class
  consequences at the start of the proofs section before the leaf-support
  lemma.
- Promoted the leaf-support property to H6 immediately after H5, using the
  existential form "every loan has a supporting persistent path avoiding f"
  instead of asserting a universal property of all support paths. Converted
  the former Lemma 2 into `Preservation of H6`, updated H3/H5 citations, and
  made the H5 sole-`shares` relabelling proof use H6 plus unique incoming
  persistent edges.
- Renamed the title of `docs/heap.md` from "Design" to "Heap Model".
- Removed unused definitions from `docs/heap.md`: the global edge set `E`
  (inlining reference counts), the path-level lexicographic order, and the
  now-inlined H4 loan-path-support invariant. Also removed unused `src(e)`,
  `ancestor-or-self`, `children(e)`, the unused heap-graph name `H`,
  duplicate leaf and root statements, and the unused `mutable path` and
  `shared path` terms. Renumbered the former H5/H6 to H4/H5 and updated all
  proof references.
