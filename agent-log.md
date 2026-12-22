# Agent log

## 2026-12-22

### Workspace

- `DESIGN.md` was moved to `docs/heap.md`.
- Added placeholders `continuations/docs.md` and `docs/lambda-calculus.md`.
- Added `plan.md` and this log after the user pointed out `~/AGENTS.md`.

### Heap model state

- The support forest is per-node: each \(F_u\) is a forest on the outgoing edge
  identities \(E_u\).
- Roots of \(F_u\) are persistent (`mutates` and `shares`); loans are
  descendants. Leaves are the only pointers that may be used, except when
  discarding a loan.
- Discarding a non-leaf loan splices its children onto its parent.
- H2's wording was corrected: a `mutates`-path from a mutator implies no other
  incoming persistent edges and `rc = 1`.
- The local operational definitions are now written in `docs/heap.md`:
  allocation, free, loan, dereference, reborrow, copy, demote, read, write,
  clone, fix, share, discard loan, discard `shares`, take, and give.
- The conflict check rejects creating an overlapping `borrows+mutates` loan
  while any read loan exists. A read loan may instead be nested under a
  mutable loan, which suspends the mutable loan by the leaf rule.

### Open issues recorded

- `docs/heap.md`: dropping the last `shares` pointer when `rc(v)=1` converts it
  to `mutates`. If a `mutates` descendant has since acquired another incoming
  `shares` edge, the conversion violates H2. Example: fix a pointer to `v`
  which has a `mutates` edge to `w`; take a `borrows+shares` loan through `v`
  to `w`; share `w`; then drop `v`'s last `shares` pointer. Need a local
  condition or per-node state.
- Effective mode is not yet stored in the forest. Deciding whether a
  `mutates`/`borrows+mutates` edge lies below a `shares` edge is needed for
  `write`, dereference mode, and `give` support. Options: a per-pointer
  effective mode or a mode-checker obligation.
- `give` of a loan takes a parent witness in the destination forest rather
  than searching for a supporting path; the rules producing that witness are
  still to be written.
- Acyclicity of `give` in the general shared case needs a proof or a local
  condition.
- Overlap is currently whole-node equality; slices and ranges still need a
  place model.
