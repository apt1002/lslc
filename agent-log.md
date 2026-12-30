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

### Continuation calculus: initial core design

- Reviewed `~/continuations.zip` for motivation and scope. Kept its separation
  of static symbols and tags from runtime values, with closures eta-expanded
  to symbols and jumps selecting cases by tag.
- Adopted one uniform node representation for closures, argument tuples, and
  data: a static symbol payload with an explicit slot forest. Mode and parent
  slot are declared for every slot; there is no inference at this level.
- Decided that every node is built from whole support trees. This permits a
  closure to own a persistent root together with a supported loan below it,
  such as a return closure capturing a data structure and a loan into that
  structure. Capturing a bare loan whose support remains outside the closure
  is deferred.
- Invocation uses a tagged message node. A node under a local `mutates` root
  is consumed; any other pointer mode is cloned through `borrows` and the
  clone is consumed. Existing first-class message tuples follow the same rule.
- Defined consumption as mutable leaf access, taking each root tree from the
  node, discarding the access loan, and freeing the empty node. Construction
  is its reverse using whole-tree `give`.
- Defined a mode-dependent recursive clone: clone `mutates` trees, retain
  `shares` by adding a share, and duplicate supported loan structure with the
  corresponding target in the clone.
- Recorded a limitation discovered during the design pass: a suspended tree
  whose persistent root has a loan child is not a leaf and cannot be
  traversed through a borrowed pointer by the existing heap primitives. Such
  a node can be built and consumed when uniquely owned, but not cloned
  through `borrows` without a new heap primitive.
- Deferred the semantic type checker. The mode checker uses only explicit
  slot shapes and does not need to distinguish code symbols from data
  constructors; a missing dispatch case is simply stuck. Some target-node
  leaf conditions can remain runtime local side conditions initially.

### Generalized read-only dereference

- Discovered that clone cannot traverse a suspended support forest if every
  used pointer must be a leaf. Agreed to relax dereference for read-only
  results: when producing `borrows` or `borrows+shares`, the two pointers need
  not be leaves, but they must have no `borrows+mutates` child. By H4's
  ancestor condition this is equivalent to having no `borrows+mutates`
  descendant. Mutable dereference still requires leaf pointers.
- Rejected the still wider rule that only the destination pointer must lack a
  mutable child. A non-leaf destination with a plain `borrows` child plus a
  newly created `borrows+mutates` child would violate H4 when the targets
  overlap.
- Also rejected allowing f to have a `borrows+mutates` child even for a
  read-only result. That child may mutate an overlapping place, so a read
  pointer cannot safely be created. A source tree containing such a loan is
  therefore simply not cloneable.
- Updated `docs/heap.md` with the generalized rule and the H3/H4/H5 proof
  arguments. A read-only insertion can use a non-leaf mutably-clear parent;
  H4 forces every conflicting mutable pointer to be an ancestor, while H5's
  leaf premise is either discharged or contradicted by mutability clearance.
- Repeated read-only dereference adds only read loans, so clone's working
  pointers remain mutably clear. Rebuilding the clone forest can still use the
  ordinary leaf-constrained construction operations in a fresh tree.
- Confirmed that a tree with an outstanding `borrows+mutates` loan under a
  visited pointer is deliberately not cloneable. Cloning a place while it is
  being mutated is forbidden; this is a settled restriction, not an open
  design issue or a reason to add a cloning primitive.
- Clarified the abstraction boundary: the continuation calculus has closures
  and jumps, not ordinary function syntax. Functions, returns, and tail calls
  belong to the lambda calculus and will be compiled into explicit return
  continuations and generated message symbols.
- Clarified that in the basic jump model the active mutator m is a third
  node, distinct from the continuation and message nodes. A jump replaces its
  control state and local forest while retaining m's identity; it does not
  pivot into the continuation node.

### Modularised clone and drop as heap-library operations

- Created `docs/clone-drop.md` for recursive `clone` and `drop`. Both are
  composite algorithms built only from heap primitives and avoid continuation
  or lambda-calculus concepts.
- Kept the heap model's primitive clone step, which copies one empty node, and
  removed recursive clone/drop descriptions from `docs/heap.md`. Heap proofs
  now state that finite composites of atomic operations preserve H1–H5.
- Moved the drop construction into the library: take each root tree from the
  target node under a mutable loan, discard its loans, recursively drop a
  `mutates` tree or discard/share-drop a `shares` root, then free the empty
  target node.
- Moved the mode-aware recursive clone specification and the settled rule that
  cloning is forbidden under an outstanding `borrows+mutates` loan.
- Reduced the continuation calculus clone discussion to its use of the library
  and moved clone construction/proof work to the heap-library section of
  `plan.md`.
- Expanded the clone documentation to explain lazy-shared support paths with
  the example `v →ₘ a →ₘ b →ₛ c →ₘ d`: copying follows `mutates` edges until
  the first `shares` edge, duplicates that share, and leaves later targets
  uncopied. Replaced “crosses a `shares` edge” with “contains a `shares` edge”.

### Continuation calculus: ontology, machine, checker, and mutation witness

- Replaced the informal continuation draft with a concrete two-world
  ontology. Static symbols, shapes, cases, commands, and binding contexts are
  separated from dynamic heap nodes, edges, bindings, closures, messages, and
  the active mutator.
- Added concrete syntax for shape declarations, case declarations, commands,
  pointer-producing operations, and in-place operations. Modes and parent
  links are always explicit.
- Clarified whole-tree node construction: selected bindings must be closed
  under descendants and match the complete declared shape, so construction
  moves whole support trees rather than independently copying slots.
- Defined the dynamic machine with one active execution-root mutator, atomic
  composite instructions, and explicit stuck states. At a jump, dispatch
  happens before heap mutation; operands must be distinct leaves; each operand
  is consumed directly when it is a leaf `mutates` root or is cloned and the
  clone consumed; cleanup disposes of all old bindings.
- Specified loan-checker goals and syntax-directed rules for every command
  form. Made the runtime-dependent `discard` outcome on a leaf `shares` root
  explicit: the continuation must check under both removal and relabelling to
  `mutates`.
- Stated and proved loan-checker soundness with a shape-correspondence
  invariant. The proof is currently conditional on the clone correspondence
  lemma in `docs/clone-drop.md`.
- Added an in-place mutation witness on a binary tree using an illustrative
  ground-integer payload extension. A path of mutable loans updates a leaf in
  O(k) pointer operations without cloning or traversing untouched subtrees.
- Fixed terminology (`loan` rather than noun `borrow`, `leaf`/`ancestor`) and
  wrapped the new prose to 80 columns.
- Added the explicit Clone Correspondence Lemma to `docs/clone-drop.md`
  between the clone precondition and construction sections. It defines the
  mutable copy region `R(v)`, the source-to-copy node and edge maps, and the
  required preservation of H1–H5 and H3 support.
- Updated continuation, plan, and issue references to name the stated lemma
  and distinguish its statement from its still-outstanding proof.
- Required each shape slot's parent to be an earlier slot in concrete
  declaration order, replacing the abstract acyclicity requirement with a
  directly checkable syntactic rule.

### Structural cloneability and runtime-safety invariant

- Defined a structural cloneability predicate K on heap nodes: no support
  forest Fᵤ with u ∈ R(v) contains a `borrows+mutates` edge. This is exactly
  the recursive clone precondition and correctly forbids an outstanding
  mutable loan even when that loan is itself a leaf.
- Reworked `clone-drop.md` to use K as the clone precondition. Under K every
  visited forest is free of `borrows+mutates` edges, so all its slot pointers
  are mutably clear and the read-only dereferences used by clone cannot fail.
  Added a precondition-safety argument and required the Clone Correspondence
  Lemma to preserve K on copied nodes.
- Added optional `[cloneable]` flags to shape slots. A slot is a cloneable
  slot when marked or when its mode is `shares` or `borrows+shares`; a shape
  is cloneable when it has no `borrows+mutates` slot and every `mutates` slot
  is a cloneable slot. Binding flags are checker annotations, not source
  syntax.
- Established three continuation-level invariants: shared nodes are K (I1),
  cloneable-slot targets are K (I2), and flagged bindings target K (I3).
  Proved a propagation lemma that K extends along persistent paths and hence
  to the targets of all slots of a cloneable node.
- Extended the syntax-directed loan checker: construction verifies cloneable
  slot flags and flags a cloneable shape; dereference propagates a source
  flag or recognises a `borrows+shares` result; `fix` now requires a flagged
  `mutates` root so sharing cannot create a non-cloneable shared value;
  clone and non-`mutates` jump operands require flagged leaves; and the
  rc = 1 outcome of discarding a `shares` root keeps the flag.
- Updated the soundness theorem and proof to preserve I1–I3 as well as
  H1–H5 and shape/context correspondence. `fix` is the only operation that
  creates newly shared nodes, and its flag requirement makes all of them K.
  Clone now has no failed recursive precondition; atomic target-node guards
  and missing dispatch cases remain safe stuck transitions before mutation.

### Mutable-only jumps and constant-space in-place update

- Restricted `jump c a` to two distinct leaf `mutates` roots. A jump no
  longer derives loans or clones non-`mutates` operands; the programmer must
  clone or otherwise make a shared value uniquely owned before passing it to
  a jump. By H2 the two mutable ownership trees are disjoint, so the former
  disjoint-operand open issue and the deferred overlapping-operand item are
  resolved.
- Simplified the static jump rule, machine transition, and soundness proof
  accordingly. Dispatch still reads payload symbols before any destructive
  step, and consumption of both mutable nodes preserves H1–H5.
- Reworked the in-place mutation witness to discard each intermediate
  mutable loan immediately after deriving the next pointer. Discarding a
  non-leaf loan splices its child onto the owned root `r`, so at most two
  loan edges exist transiently and only one leaf loan persists at a command
  boundary. This gives O(1) live pointer space and removes the need for a
  saved parent stack, unlike a pure functional update.
- Renamed the flagged-slot terminology to **cloneable slots**. Other slots
  may also be cloneable at run time without being flagged as such.

### Clone correspondence proof and initial lambda calculus

- Corrected the initial structural cloneability definition K, which considered
  only the `mutates`-reachable region R(v). That formulation was insufficient:
  a duplicated loan can be supported through a shared descendant whose forest
  contains an outstanding mutable loan, so recursive reconstruction can need
  read-only dereference beyond R(v). K now covers every support forest
  persistent-reachable from a node, including across `shares` boundaries.
- Added a two-pass recursive clone construction using primitive cloning,
  whole-tree `give`, temporary read-only anchors, dereference chains, and
  splicing. Completed the proof of all six clauses of the Clone
  Correspondence Lemma, including original H1–H5 support, overlap, reference
  count, and K preservation.
- Updated the continuation cloneability definition and soundness proof to use
  the strengthened K and removed the former dependency on an outstanding clone
  proof.
- Replaced the lambda-calculus placeholder with an initial explicit-capture,
  call-by-value design: static and dynamic ontology, modes and parent
  annotations, core syntax, lambda sites and shapes, call/return messages,
  compilation sketch, mode-checking goals, proof obligations, and open
  questions.
- Updated `plan.md` to record the completed heap library proof and the new
  lambda-calculus work items.

### Frame-entry jumps and retained selector slots

- Rejected copying a non-`mutates` jump operand. Cloning both breaks place
  identity and makes mutation through a borrowed discriminant useless.
- Replaced two-root jumps by frame-entry jumps `jump x at s`. The leaf
  `mutates` root x points to a frame node X. The jump pivots into X, making X
  the active mutator, and the retained operand is the target of X's slot s.
- The retained operand's mode and parent are exactly the declarations for
  slot s in X's symbol shape. If slot s is a loan, its support is therefore
  another slot of the same frame; no support-path witness or rebasing is
  needed, and the target node keeps its identity.
- The old active frame becomes a temporary child of X after the pivot. The
  jump takes and disposes all its remaining root trees, then frees the empty
  old frame. At case entry X's outgoing edges are again precisely its original
  shape slots, and Δ is exactly the slot forest of the frame symbol.
- Cases are selected by the frame symbol and the selector slot target's
  symbol. Dispatch observes these immutable payload symbols before changing
  the heap, so a missing selector slot or missing case is an unchanged stuck
  state. Symbol observation is treated as shape-metadata inspection, not a
  heap read of storage.
- Updated the witness with a `%Descend` frame whose selector slot is the
  current `borrows+mutates` tree pointer. Dispatch and in-place mutation use
  that same pointer without cloning the tree.
- Revised the lambda-calculus draft from two-operand mutable-only calls to
  invocation frames with retained selector slots. The exact return-frame
  lowering for owned, shared, and borrowed continuations remains open.

### Dual dispatch tables for direct and indirect jumps

- Distinguished two jump orientations. In direct dispatch the consumed frame
  supplies the code symbol and the retained operand supplies the message
  symbol; this covers `match`, returns, and statically known calls. In
  indirect dispatch the retained operand supplies the code symbol and the
  consumed frame supplies the message symbol; this covers closures and
  interface calls with dynamic code selection.
- Added `indirect_jump x at s`. Both jump forms consume the same leaf
  `mutates` root and perform the identical pivot, old-frame disposal, and
  retained-slot transition. `jump` looks up the direct table at `(τ, σ)` and
  `indirect_jump` looks up the indirect table at `(σ, τ)`, where τ is the
  consumed frame symbol and σ is the retained operand symbol.
- Kept separate direct and indirect case tables grouped by code symbol. A
  direct case `(κ, μ)` is checked under `shape(κ)`; an indirect case
  `(κ, μ)` is checked under `shape(μ)`. In both orientations the selected
  command is checked under the consumed frame's shape, so the loan checker,
  pivot, and soundness proof otherwise remain unchanged.
- Retained code nodes are ordinary frame slots. Indirect dispatch does not
  unpack or clone their captures; the selected case reaches them through
  ordinary dereferences of `self.s`.
- Forbade a symbol from declaring both a direct and an indirect table. A
  direct code symbol supplies a frame shape with a discriminant slot, while
  an indirect code symbol labels a retained code node whose slots describe
  captures or fields, so the two roles do not naturally share a shape. This
  restriction also ensures that a symbol pair cannot occur in both tables.

### Separate discarding loans from dropping persistent roots

- Restricted the continuation command `discard` to loan bindings only. It
  removes the loan and splices any loan descendants onto its parent, and never
  applies to a `shares` binding.
- Extended `drop` to any leaf persistent root, of mode `mutates` or `shares`.
  Dropping a `mutates` root recursively destroys its target tree. Dropping a
  `shares` root uses the heap primitive for releasing a share: if the target's
  reference count exceeds one, only the root is removed; if it is one, the
  root is relabelled `mutates` internally and the target tree is recursively
  dropped. Either way the dropped binding is removed from Δ and no residual
  `mutates` binding is exposed to the continuation.
- Updated the static judgement and soundness proof accordingly. The former
  reference-count branching in the `discard` rule is gone; it now occurs
  entirely inside the composite `drop` operation.

### Consolidate frame terminology into mutators

- Replaced "frame", "active mutator", and "consumed frame/node" in the
  continuation calculus with "mutator" and a local "target node X" at a jump.
  A jump replaces the mutator by its target node, which becomes the new
  mutator.
- Defined stored nodes as complete non-mutator nodes whose payload symbol's
  shape determines their outgoing edges. The mutator's shape is irrelevant
  and does not determine its slots, which are its bindings.
- Before a jump, the target node X is a stored node whose outgoing edges match
  shape(τ). The pivot preserves those edges as the initial bindings of the new
  mutator; subsequent instructions may add temporary bindings.
- Renamed the example slot `frame` to `cont` and removed frame-specific
  wording from the state, loan checker, soundness proof, witness, plan, and
  deferred features.

### Remove "stored node" terminology

- Removed "stored node" from the continuation calculus. A "node" is a heap
  node other than the current mutator, and the mutator is the heap node
  currently executing. The symbol/direct-mutation distinction was not useful
  enough to justify a separate node category.
- Treat every command instruction as indivisible at the continuation level,
  including node construction, heap-library operations, and jumps. Shape
  correspondence therefore holds at every operation boundary. Primitive
  realizations may still pass through incomplete temporary nodes, but those
  states are internal to an indivisible operation and are not observed by the
  continuation machine.

### Localize jump terminology

- Removed retained operand, selector slot, direct jump, indirect jump, and the
  dispatch-transition description from the Dynamic world list.
- Defined direct and indirect jumps, the selector slot, and the retained
  operand at the start of the Jumps section.
- Removed the jump-specific Summary row and reworded earlier references so
  the static language does not depend on terms defined later.

### Require explicit cleanup before jumps

- Required Fₘ = {x} at every jump, so the mutator has no binding other than
  the jump target. A jump no longer disposes leftover bindings implicitly.
- Made `discard` and `drop` explicit compiler-inserted cleanup operations.
  The compiler clears remaining trees by discarding loan edges and dropping
  leaf persistent roots before the jump.
- Simplified the jump transition: after pivoting on x, the old mutator has no
  outgoing edges and rc 1, so the heap freeing rule removes it directly
  through the reversal edge.
- Updated the checker goals and rules, soundness proof, and witness.

### Add continuation calculus overview

- Added an Overview before Ontology summarizing what the continuation
  calculus inherits from the heap model, adds, omits, and guarantees through
  static checking.
- Moved the functions-and-calls scope note into the Overview so it is not
  repeated later.
- Removed the separate "No ordinary functions" section and the duplicate
  functions-and-returns note under Deferred features. Preserved the useful
  return-continuation detail in the Jumps section.
- Shortened the soundness-theorem closing paragraph so it no longer repeats
  the Overview's list of permitted stuck states.

### Symbol annotations and explicit guesses

- Added optional target-symbol annotations `@ τ` to binding contexts and local
  forests. They record static knowledge about a binding's target, not fields
  of heap nodes or edge labels. Construction introduces `@ τ`; target-
  preserving operations copy it, clone copies it to the fresh binding, and
  dereference deliberately starts unannotated because shape declarations say
  nothing about a slot target's symbol.
- Added `guess y is τ`. It observes the immutable payload symbol of y's target,
  succeeds without changing the heap, and gets stuck if the symbol differs.
  It imposes no leaf or mutably-clear restriction because observing metadata
  is neither a heap read nor a heap write.
- Required dereference sources to carry a symbol annotation. The checker now
  uses that annotation and `shape(τ)` to discharge slot existence, mode, leaf,
  and mutably-clear premises statically. No target-node guard remains in an
  atomic primitive, so wrong guesses and failed jump selector/dispatch checks
  are the only run-time failures.
- Left every `self.s` binding immediately after a jump unannotated. Dispatch
  observes the retained operand's symbol σ, but the case table is indexed only
  by the symbol pair and does not identify which slot `s` supplied σ. A case
  that needs the retained node's shape must therefore guess it explicitly.
- Updated the in-place mutation witness to guess `%Branch` before each
  shape-dependent dereference and `%Leaf` before reading and writing. Updated
  the lambda-calculus mode-checking goal and removed the obsolete target-node
  guard item from `plan.md`.

### Explicit `pivot` operation

- Added the nonterminal continuation operation `pivot y as z is τ`. Here y
  is a leaf `mutates` root pointing to the new mutator u, z is a fresh local
  name for the reverse binding to the old mutator, and τ is assigned as the
  old mutator's payload symbol when it becomes a node.
- Required y to carry `@ σ`, so shape(σ) is known statically for u's existing
  slots. Required Δ\{y} to realize shape(τ) by a mode- and parent-preserving
  bijection, with flagged bindings for every cloneable slot of τ. Local names
  and symbol annotations on Δ\{y} are discarded because the old mutator is now
  a node whose symbol determines its slots.
- Defined the new context as the `self.s` bindings from shape(σ), using the
  same parent-first flag rule as case entry, plus `z : mutates @ τ`. Flagged z
  exactly when τ has a cloneable shape. Choosing a fresh explicit name z
  avoids collisions with the generated `self.s` bindings.
- Proved pivot preserves H1–H5 because it is the heap pivot primitive, and
  preserves shape correspondence, cloneability invariants I1–I3, and the
  symbol invariant. Since y's annotation and all shape matches are checked
  statically, pivot cannot fail at run time.
- Documented that jumps use the heap pivot primitive and immediately free the
  old mutator, so they need no symbol assignment, whereas the explicit pivot
  keeps the old mutator as a node. Added a reversible two-pivot example and
  updated the heap realization, open issues, deferred features, and plan.

### Top-level cases and unified symbols

- Removed the distinction between code and message symbols and replaced the
  per-symbol case tables with top-level `case τ.s is σ` declarations, since
  there is no linker to collect tables per symbol. Here τ is the current
  mutator symbol, s is a selector slot of shape(τ), and σ is the symbol of
  the target of slot s. Each triple `(τ, s, σ)` has at most one case, and
  shape(τ) must contain s.
- This made the direct/indirect orientations redundant, so removed the
  separate `indirect_jump` instruction and the restriction that a symbol be a
  code symbol in only one orientation. A single `jump τ.s` requires the
  mutator's binding forest to realize shape(τ), observes the symbol of slot s,
  and selects `case τ.s is σ`.
- Because a case identifies its selector slot, a successful jump annotates
  `self.s` with the observed target symbol. Updated the checker, symbol
  invariant, soundness proof, and witness accordingly; nodes reached by later
  dereferences remain unannotated and still need guesses.

### Separate jump dispatch from pivot

- Removed the implicit pivot and old-mutator freeing from `jump τ.s`. A jump
  now annotates the active mutator with τ, requires its existing bindings to
  realize shape(τ), inspects the target symbol of slot s, and selects the
  matching case. It changes no heap edge or reference count.
- Entry into a frame node now uses explicit `pivot` followed by explicit
  disposal of the reverse binding when it is not part of the frame shape.
  Updated the in-place mutation witness to pivot explicitly, drop the empty
  reverse node, and then execute `jump %Descend.at`.
- Checked all jump shape, mode, parent, and cloneability premises statically.
  The only jump run-time failure is a missing case; all other instructions
  have static preconditions apart from wrong guesses. Updated the goals,
  static rule, soundness proof, heap-realization notes, `plan.md`, and
  `docs/lambda-calculus.md`.

### Unified borrowing

- Removed the separate `reborrow` expression and merged it into `borrow L of
  y`. The source binding y may now be any leaf persistent root or leaf loan;
  the permitted L values and resulting child binding follow the same rule as
  the heap model's treatment of reborrowing as a special case of borrowing.
- Collapsed the two static rules into one and updated the I3 and symbol
  invariant proofs. The existing heap proofs already cover the two source
  cases explicitly and needed no change.
- Removed the unintended "frame entry" wording from `plan.md` and replaced
  "frame node" in `docs/continuations.md` with "stored node"; frames are a
  lambda-calculus concept, not part of the continuation calculus.

### Shape realization and direct slot names

- Removed the `self.` prefix from case and pivot slot bindings. Since mutator
  slots are the only initial bindings of a case and new names are fresh, bare
  slot names are sufficient and avoid implying an object that does not exist.
- Defined shape realization: Δ realizes shape(τ), written Δ ⊨ τ, when a
  chosen bijection π maps the slots of shape(τ) to names in Δ while
  preserving declared modes and parent relations and mapping every cloneable
  slot to a flagged binding. Write Δ ⊨_π τ when the mapping matters;
  annotations are ignored.
- Replaced the repeated bijection prose in the static pivot and jump rules
  with this relation. The jump dispatches on the target of binding π(s), and
  the selected case uses the identity realization with bindings named by the
  slots. Updated the dynamic state, goals, soundness proof, witness, and
  plan.

### Cloneability scope

- Agreed to retain the shape-level cloneable markers and I1–I3 binding-flag
  machinery rather than trying to eliminate them. Cloneability is inductive
  over payload structure and ultimately needs deeper type information from a
  future type checker; the continuation calculus records only the shallow
  assertions that the checker can supply.

## 2026-12-28

### Lending terminology

- Replaced kinship terminology for the per-edge lending relation: `parent`
  became `lender`, a child edge became a `borrower`, ancestors and descendants
  became indirect lenders and indirect borrowers, and siblings became
  co-borrowers.
- Made the roles explicit in `heap.md`: lender and borrower are relations
  between edges, not nodes or mutators, and an edge can be both.
- Renamed the support forest to the lending forest while retaining `Fᵤ` for
  the per-node forest and keeping the specialisations binding forest and slot
  forest. Support paths and supporting persistent paths retain their H3
  meaning.
- Changed loan syntax from `of` to `from`, for example
  `borrows+mutates from x` and `borrow L from y`.
- Restored ordinary data-tree wording where the previous text used child or
  parent for an unrelated heap edge, notably the mutation witness's outgoing
  slots and upward tree pointers.

### Continuation calculus simplification

- Continued the user's editing pass from "Static judgement": removed
  restatements of heap borrowing, dereference, and primitive rules where a
  direct reference to `heap.md` is exact, and removed the duplicate closing
  paragraph of the static judgement.
- Condensed the soundness proof into cloneability propagation, I1-I3,
  symbol/correspondence, and heap/failure arguments. Clarified that pivot's
  reverse binding is sound because the pre-pivot realization maps cloneable
  slots to flagged bindings, and separated construction's static give premise
  from clone's K precondition.
- Replaced remaining continuation-level "payload" wording with node symbols,
  except for the witness's explicitly local ground data, and replaced
  persistent "root" wording with "persistent binding" except for an ordinary
  data-tree root.
- Removed the final "Heap realization and proof obligations" section because
  its content is already covered by the dynamic state, pivot, jump, and
  soundness sections. Updated the corresponding plan item to use ground-data
  terminology.

### Runtime-path mutation witness

- Replaced the fixed-depth tree update and the separate `%Descend` / `%Empty`
  example with a single witness that follows a run-time linked path whose
  node symbols are `%LEFT`, `%RIGHT`, and `%NIL`.
- Added control-flow shapes `%Walk` and `%Done`; neither symbol requires a heap
  node. `%Walk` holds the owned tree and path, direct mutable and read-only
  cursors, and the continuation. `%Done` returns the tree, path, and
  continuation after the leaf update.
- The loop cases splice new cursors onto the persistent roots, then re-enter
  `%Walk.cursor` with a non-identity shape realization. Updating the leaf
  uses at most three live loans in Fₘ, O(1) scratch space, and no stack of
  upward tree pointers.
- Malformed paths get stuck at the explicit `%Branch` or `%Leaf` guess before
  changing the heap: descending through a leaf fails the `%Branch` guess, and
  stopping at a branch fails the `%Leaf` guess.

### Object and method syntax

- Replaced standalone lambda expressions and data constructors in
  `docs/lambda-calculus.md` with object declarations containing capture slots
  and multiple named methods. Object construction is `C(expr, ...)`; method
  declarations have an explicit `self : mode` receiver; method calls are
  receiver-first `expr.M(arg, ...)`.
- Made method calls construct a persistent invocation frame whose symbol is
  the method name. The frame slots are an implicit persistent `ret` pointer to
  the return continuation, then `self` and the declared parameters. Frame
  slots may borrow from `ret` or an earlier slot, so `self` can borrow from
  `ret` while the continuation captures its supporting persistent tree; later
  parameters can also borrow from `self` or earlier parameters.
- Defined method dispatch as `jump M.self`, selecting `case M.self is C` for
  object `C`'s implementation of `M`. Required declarations sharing a method
  name to agree on one method-frame signature, since the continuation symbol
  has one shape, and recorded missing method cases as runtime-stuck until a
  future type checker.
- Replaced constructor patterns with named-discriminant matching
  `match expr as x { C -> ... }`. An arm preserves the discriminant's mode and
  identity and accesses capture slots as `x.name`, matching `self.name` in
  method bodies. Capture access is lowered as a borrow followed by a
  dereference, without unpacking or cloning the object.
- Carried the object model through dynamic values, evaluation order, call and
  return lowering, compilation, mode-checking goals, and proof obligations,
  and updated `plan.md` accordingly.
- Changed method parameter lists to comma separation throughout the concrete
  syntax. A loan mode in a method signature now borrows from `ret` by
  omitting its `from <lender>` clause; explicit `from` clauses name another
  earlier slot, and loans outside method signatures still name their lenders
  explicitly. Clarified that `ret` is explanatory notation rather than a
  reserved identifier: user binders may be called `ret`, and `from ret` names
  that user binder.

## 2026-12-28

### Atomic slot swaps and evaluation order

- Added a chosen-vacant-slot option to heap `give`, so a composite operation
  can replace one slot tree without exposing an intermediate missing slot.
- Added continuation-calculus `let x = swap y at s with z`. Its receiver is a
  leaf `borrows+mutates` binding with known symbol; its target slot must be a
  persistent leaf slot of that shape; and its replacement must be a leaf
  persistent binding of the slot's mode. The operation is one whole-tree
  `take` followed by one whole-tree `give`; `y` remains a leaf, `z` is
  consumed, and the displaced value becomes `x`.
- Propagated cloneability to the swap and completed the I1-I3, symbol,
  correspondence, and composite-safety proof cases.
- Replaced source `write expr := expr` with `swap expr at s with expr` in the
  lambda calculus. Mutation goes through an explicit `borrows+mutates` loan;
  there is no implicit upgrade from `mutates` or `shares`.
- Made effect sequencing explicit: call-by-value left-to-right lowering into
  generated continuations, retaining the receiver and already evaluated
  operands with exact modes and lenders. A later effect that would conflict
  with a retained binding is rejected in the intermediate continuation
  context rather than by separate alias analysis.

### Return value slot

- Removed the compiler-generated return-frame concept from the lambda
  calculus. Each call-site return continuation now has a persistent leaf slot
  `retval` whose mode is the method's return mode, initialised with a fresh
  `%Unset` placeholder (fixed to `shares` first when required).
- Restricted source method return modes to the persistent modes `mutates` and
  `shares`. Loans acquired during a call are call-local and must be discharged
  before the return jump.
- Added an optional `[cloneable]` flag to source method return declarations.
  Effective return cloneability (the flag or automatic `shares` cloneability)
  is part of the method-signature identity, marks the `retval` slot and
  `%Return_m` result slot, is enforced on `return`, and is exposed to callers
  as the flag on the call result.
- Lowered `return` by evaluating the result, cleaning up every other method
  binding so that `ret` is a leaf, and jumping on `ret` with a generated
  shape containing `ret` and `result`. The call-site case then borrows `ret`
  as `borrows+mutates`, swaps the result into `retval` (displacing and dropping
  the placeholder), discards the output loan, pivots into the continuation,
  drops the reverse frame binding, and continues with the caller's resumption
  case. The returned node retains its identity and mode.
- Considered an inverse-of-construction `explode` operation for return
  lowering, but deferred it. The `retval` slot uses only existing continuation
  primitives and avoids adding a destructive node operation solely for
  returns; return lowering remains noted as something to revisit if a simpler
  protocol emerges.

## 2026-12-29

### Compiler, source checker, and correspondence proofs

- Implemented the source checker/compiler pipeline: parse source objects and
  methods, construct capture and method-frame shapes, canonicalise method
  signatures to symbols, lower terms and expressions in CPS order, and run
  `check_continuation_program` on the complete generated program.
- Generated explicit control shapes and symbols: `%Empty`, `%Unset`, `%Mk`
  method frames, `%Return%Mk` return frames, fresh `%Match` frames, and fresh
  `%Call` return continuations with a persistent `retval` slot. Each emitted
  source operation is checked with `apply_op` against the exact current Δ
  before it is appended to a command.
- Made source checking preserve S1–S4: target binding validity, environment
  correspondence (including copyable loan copies and affine alias removal),
  path-hint soundness, and known-symbol soundness. Path hints are updated on
  dereference, copy, splice, pivot, match resumption, and call resumption.
- Chose a conservative call protocol. Persistent call trees are moved as
  disjoint unions of whole trees; frame-supported loans must be represented
  in the signature; return-supported loans are rebuilt from `ret` only along
  recorded path hints. Mutable return-supported roots must be unique, allow
  no replayed descendants beyond the claimed slots, and are consumed and
  reconstructed rather than retained as caller bindings.
- Documented the compiler and its proofs in `docs/compiler.md`, including
  lowering judgements, a compiler implementation map, Lemmas 1–5, Theorems 1
  and 2, the shared-cloneability corollary, and explicit conservative
  restrictions and non-progress cases.
- Hardened the source checker and added broad continuation/source regression
  tests, including method-symbol separation by signature, loan/drop leaf
  errors, cloneability through method returns, and call/return replay cases.
  The earlier hardening commit recorded the checker's conflict check in
  `_recover_symbols`; that conflicting-symbol branch appears defensive for
  source programs accepted today, because recovery only restores annotations
  from prior immutable symbols. No artificial internal test was added for it.
- Simplified the consuming copyable-loan branch to emit `copy` for any
  consuming use of a `borrows` or `borrows+shares` binding, preserving the
  original source binding in `ρ`; affine uses still move and remove all
  aliases. Added source regression coverage for the surrounding behavior.
- Corrected `docs/continuations.md` cloneability propagation so a cloneable
  slot also flags a dereference result (by I2), and updated
  `docs/lambda-calculus.md` to distinguish persistent drops from loan
  discards, require a leaf persistent drop after outstanding loans are
  discarded, and point its compilation proof obligations at
  `docs/compiler.md`.
- Validation at the end of this work: `python3 -m py_compile src/lslc/*.py`
  and `python3 -m pytest -q` (81 tests) pass; documentation lines are wrapped
  where changed.

### Decoupling cloneability from sharing

- Created the first exploratory step shared by the `no-clone` and `all-clone`
  branches: removed invariant I1 ("shared values are cloneable").
- Cloneability is now an explicit `[cloneable]` flag independent of mode.
  `shares` and `borrows+shares` no longer imply cloneability, and `fix` no
  longer requires a cloneability flag. `fix` and `share` preserve the source
  binding's flag instead of forcing it to true.
- `Shape.cloneable` now requires every persistent slot, including `shares`
  slots, to be cloneable, because I1 no longer supplies K for shared targets.
  Dereference also no longer sets the cloneability flag merely because the
  result mode is `borrows+shares`.
- Updated the continuation, lambda-calculus, and compiler documents and their
  preservation proofs from I1–I3 to I2–I3. Added regressions showing that a
  shared binding without a flag is not cloneable and that `fix` preserves a
  true flag.

### Removing built-in clone (the `no-clone` experiment)

- Continued on branch `no-clone` by removing the built-in `clone` operation
  and cloneability annotations from the continuation calculus, lambda
  calculus, source checker, compiler, and their proofs. In this experiment,
  cloning is supplied above these levels, for example by ordinary source
  methods standing in for a `Clone` trait.
- Retained the reusable recursive clone and drop construction in
  `docs/clone-drop.md` and the heap model's primitive payload-copy operation.
  They are a heap-level library and implementation mechanism for a higher
  level that chooses to define cloning; they are no longer exposed as a
  built-in operation of either higher-level calculus.
- Made `clone` an ordinary, non-reserved source method name and rewrote source
  tests that relied on the built-in operation. Method-signature identity now
  contains only modes, lender positions, and the return mode, so it no longer
  varies with cloneability flags.

### Cloneability decision: adopt `no-clone`

- Compared the `no-clone` and `all-clone` experiments and selected `no-clone`
  for `main`. `no-clone` removes cloneability tracking from the continuation
  and lambda levels while retaining the heap-level clone/drop library and its
  Clone Correspondence Lemma.
- The `all-clone` alternative would have made every source value satisfy K,
  forcing source objects to reject `borrows+mutates` captures and retaining
  cloneability invariants in the continuation checker. The chosen design
  leaves cloning to a higher-level `Clone` trait or ordinary methods.
- The intended mechanism for invoking such a method without a statically
  known receiver symbol is indirect dispatch. The current core still requires
  a known receiver symbol for method calls; restoring indirect dispatch is
  recorded in `plan.md` and the open questions in `docs/lambda-calculus.md`.
- Fast-forwarded `main` to `no-clone` at `f71c6ed` and kept `all-clone` at
  `c465651` as an experiment branch.

### Restrict method-signature loans to `ret`

- Restricted every loan in a method signature to borrow directly from the
  invocation frame's return-continuation slot `ret`. Method-signature loans
  are now written by omitting the `from` clause, and explicit lenders such as
  `from self` or `from p` are rejected by the source checker.
- Removed lender positions from `MethodSignature`; a method symbol now
  depends only on the source method name, the ordered modes of `self` and the
  parameters, and the return mode. This removes a signature dependence on the
  receiver object's declaration and prepares the ground for dynamic dispatch
  without changing call syntax yet.
- Simplified method-call lowering in `_finish_call`: frame-supported loans,
  relative lender paths, path replay, and intermediate reconstruction are
  gone, along with `_loan_origin`, `_replay_path`, and `_loan_chain_to`. Every
  frame loan is rebuilt directly below `ret` by borrowing `ret` and
  dereferencing the operand's captured support slot in `%Callk`; multiple
  read-only loans share one borrowed access with copies.
- Recorded the resulting expressivity restrictions: parameter-to-parameter
  loans are forbidden; persistent call operands must be leaves (no descendant
  loans may cross into the frame); a signature with more than one loan slot
  cannot contain `borrows+mutates`; and a mutable loan operand must have no
  descendant loans in the caller's binding context. These remain deliberate
  static restrictions and can be revisited if later work needs them.
- Updated `docs/lambda-calculus.md`, `docs/compiler.md`, and the source tests
  for the new direct-`ret` protocol, including rejection tests for explicit
  method-signature lenders and call-level overlap checks.
- Validation: `python3 -m py_compile src/lslc/*.py` and
  `python3 -m pytest -q` (79 tests) pass.

## 2026-12-29

### Prefix mode abbreviations in the lambda calculus

- Replaced explicit long-form lambda-calculus mode annotations with the heap
  notation: `*x` for `mutates`, `$x` for `shares`, `&x` for `borrows`, `&*x`
  for `borrows+mutates`, and `&$x` for `borrows+shares`.
- Applied the prefixes consistently to object capture slots, method receivers
  and parameters, local `let` binders, and method return marks (`fn *M` or
  `fn $M`). Explicit non-signature loans retain `from lender`, for example
  `&view from field`.
- Replaced `borrow borrows from e`, `borrow borrows+mutates from e`, and
  `borrow borrows+shares from e` expressions with `&e`, `&*e`, and `&$e`, and
  replaced `share e` with `$e`. Continuation-calculus syntax remains
  unchanged.
- The change is purely syntactic: the parser still produces the same `Mode`,
  `Borrow`, and `Share` AST forms, so the source checker and compiler are
  unchanged. Updated parser and source-checker tests and both lambda-level
  design documents.

### Continuation-local name sigil

- Changed the compiler-generated continuation-local name sigil from `$` to
  `~` (`~t1`, `~retval1`). Continuation symbols continue to start with `%`.
- This frees `$` to denote `shares` and the `share` operation in concrete
  continuation syntax without making generated local names ambiguous.

### Prefix mode markers in continuation syntax

- Replaced explicit continuation-calculus mode annotations with the same
  prefix markers used by the lambda calculus: `*y` for `mutates`, `$y` for
  `shares`, `&y` for `borrows`, `&*y` for `borrows+mutates`, and `&$y` for
  `borrows+shares`.
- Shapes now spell slots as `*cont;`, `&part from cont;`, `$shared;`, and so
  on. Root loans use `let x = &y;`, `let x = &*y;`, or `let x = &$y;`;
  dereferences use `let x = &y.s;`, `let x = &*y.s;`, or `let x = &$y.s;`.
  The `share y` operation is written `$y;`.
- Updated the continuation formatter and its tests, the continuation and
  compiler specifications, the embedded continuation examples in the lambda
  calculus document, and the temporary-local sigil regression test so that
  `$` is not rejected when it legitimately denotes sharing.

### Explicit return mode in method calls

- Added `return_kind` to `MethodCall`. A lambda-calculus method call now has
  the form `receiver.*M(...)` or `receiver.$M(...)`; bare `receiver.M(...)`
  and loan-mode prefixes are parse errors.
- The source checker compares the call's return prefix with the selected
  method declaration's return mode and rejects mismatches before lowering.
- Updated all source examples, tests, and the lambda-calculus and compiler
  specifications. The remaining indirect-dispatch gap is the call-site
  argument modes, since the return mode is now explicit at the call.

### Explicit borrowing at method calls

- Added parenthesized expressions to the lambda-calculus parser so a loan
  expression can be the receiver of a postfix method call, as in
  `(&*x).*M(...)`.
- Changed method-call checking from "can supply" (exact mode or an automatic
  persistent-to-loan borrow) to an exact match against every invocation-frame
  slot. Persistent operands are no longer auto-borrowed into loan slots;
  callers write `&x`, `&*x`, or `&$x` explicitly.
- Updated source tests to use explicit loans and added rejection tests for
  implicit borrowing of a receiver and argument. Automatic borrowing remains
  internal to temporary receiver loans in slot selection and `swap`.
- This removes receiver-declaration-directed mode inference from call
  operands: the return mode and ordered operand modes together determine the
  call-site signature without consulting the receiver symbol. Only the
  receiver-symbol lookup remains as a barrier to indirect dispatch.
- Updated `docs/lambda-calculus.md`, `docs/compiler.md`, and `plan.md`.
- Validation: `python3 -m py_compile src/lslc/*.py`, `python3 -m pytest -q`
  (89 tests), and `git diff --check` pass.

### Signature-selected dynamic method dispatch

- Changed method-symbol selection to depend only on the source method name,
  the ordered exact operand modes, and the explicit return mode. Call lowering
  no longer consults the receiver's object symbol or a receiver-specific method
  declaration.
- Split call lowering around a `MethodTarget` shared by all declarations and
  call sites with the same signature. Each object declaring that signature
  still contributes `case m.self is C`; the method jump selects among those
  cases using the receiver's run-time object symbol.
- A signature with no matching declaration now receives method-frame and
  return-frame shapes but no implementation cases. Wrong method names,
  arities, operand modes, and return modes therefore compile to an unmatched
  jump and get stuck at run time, consistently with treating them as future
  type-checker errors rather than loan-safety errors.
- Removed the receiver-object method lookup map. Shape-dependent slot access
  and `swap` still require a known symbol, but a method result can be passed
  directly to another method call without `guess` or `match`.
- Updated the compiler and lambda-calculus specifications and added tests for
  exact-mode signature selection, unmatched signatures, repeated calls on
  unannotated results, shared dispatch cases across objects, and removal of
  the receiver-symbol requirement.
- Validation: `python3 -m py_compile src/lslc/*.py`, `python3 -m pytest -q`
  (95 tests), and `git diff --check` pass.

### Branch-labelled disjoint mutable paths

- Committed the heap-model change as `6e7a400`: every loan edge now records a
  first-step branch label (`self` or a slot of its lender's target). Retaining
  intermediate loans preserves deeper branch resolution, and discard composes
  branch labels when it splices borrowers onto the grandparent lender.
- Propagated the same representation to continuation `Binding` records,
  `resolved_branch`, branch-clear and branch-mutably-clear checks, branch-aware
  dereference and swap rules, and branch-composing discard. Shape-derived
  bindings start with an unknown branch and remain conservative.
- Added continuation tests for disjoint mutable sibling branches, a retained
  intermediate loan resolving a deeper branch, branch-rejecting persistent
  bindings, and label composition during discard.
- Relaxed source call setup to rebuild all `ret`-supported frame loans through
  one temporary access loan (mutable if any frame loan is mutable, otherwise
  read-only), then discard it once. Multiple mutable frame loans now compile
  when their rebuilt support branches are disjoint. A mutable operand still
  cannot have descendant loans because its captured support slot must be a leaf
  when rebuilt directly under `ret`; frame loans remain direct children of
  `ret`, so an unsignatured intermediate loan cannot be retained across a call.
- Propagated branch clearance and the revised call setup through
  `docs/continuations.md`, `docs/lambda-calculus.md`, and `docs/compiler.md`.
  Added source tests for two mutable return-supported operands, a mutable plus
  read-only call, and two swaps through disjoint branches of one retained
  mutable loan.
- Validation: `python3 -m py_compile src/lslc/*.py`, `python3 -m pytest -q`
  (98 tests), and `git diff --check` pass.
