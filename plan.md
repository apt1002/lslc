# Plan

Repository layout:
- `README.md` describes the overall goals.
- `docs/heap.md` contains the heap model, invariants, and operational rules.
- `docs/clone-drop.md` contains the reusable recursive clone and drop library.
- `docs/continuations.md` is for the continuation calculus.
- `docs/lambda-calculus.md` is for the lambda calculus.

## Heap model
- [open] Refine overlap and ownership to ranges or places inside nodes for
  array slices; see `docs/heap.md`.

## Heap library
- [done] Prove the Clone Correspondence Lemma, including preservation of
  structural cloneability, and formalise the recursive clone construction from
  heap primitives; see `docs/clone-drop.md`.

## Continuation calculus
- [done] Define `jump <symbol>.<slot>` to annotate the active mutator and
  dispatch on the target symbol of the slot, with explicit `pivot` and explicit
  reverse-binding cleanup; see `docs/continuations.md`.
- [done] Unify root loans and reborrows into one `borrow` expression; see
  `docs/continuations.md`.
- [done] Name slot bindings directly and define the shape-realization judgement
  Δ ⊨ τ for pivot and jump; see `docs/continuations.md`.
- [done] Make the mutation witness traverse a run-time path list, with
  control-flow shapes; see `docs/continuations.md`.
- [done] Add an atomic persistent-slot `swap` expressed through whole-tree
  `take` and `give`, with preservation proofs; see `docs/continuations.md`.
- [done] Settle method-call and return lowering using invocation frames and a
  persistent `retval` slot on each return continuation; see
  `docs/lambda-calculus.md`.
- [todo] Revisit return lowering if a simpler protocol than the persistent
  `retval` slot emerges; see `docs/lambda-calculus.md`.
- [todo] Turn the witness's illustrative ground data into a settled
  presentation of data values and types.
- [todo] Add multiple active continuation mutators and coroutine/generator
  scheduling built on `pivot`; see `docs/continuations.md`.

## Lambda calculus
- [done] Add an optional `[cloneable]` return flag and propagate it through
  method symbols, return continuations, and the source checker; see
  `docs/lambda-calculus.md`.
- [open] Settle and formally specify the mode-checking judgements for the
  object-and-method core, including left-to-right effect sequencing and slot
  swaps; see `docs/lambda-calculus.md`.
- [todo] Define source execution semantics and complete the compilation of
  generated continuations into the continuation calculus.
- [todo] Prove compilation correspondence and mode-checker soundness.

## Later
- [todo] Explore high-level language features and their interaction with mode
  checking.
