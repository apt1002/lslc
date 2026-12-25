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
- [done] Define direct and indirect jumps by pivoting into the consumed frame,
  disposing the old active frame, and selecting a case from the code and
  message symbols in the appropriate orientation; see `docs/continuations.md`.
- [open] Decide which target-node leaf and mutably-clear guards a future
  payload/shape checker can discharge; remote forest state is not visible to
  the local loan checker, so they currently remain guarded stuck transitions;
  see `docs/continuations.md`.
- [open] Settle the lowering of ordinary calls and returns to invocation
  frames, including indirect dispatch for closures and interface calls,
  especially recovering a continuation's captures when it is shared or
  borrowed; see `docs/lambda-calculus.md`.
- [todo] Extend the witness's illustrative ground payloads into a settled
  presentation of payload data and types.
- [todo] Add deferred control features such as user-level frame switching,
  coroutines, and generators.

## Lambda calculus
- [open] Settle and formally specify the source syntax and mode-checking
  judgements for the explicit-capture core; see `docs/lambda-calculus.md`.
- [todo] Define source execution semantics and the compilation of calls,
  returns, and generated continuations into the continuation calculus.
- [todo] Prove compilation correspondence and mode-checker soundness.

## Later
- [todo] Explore high-level language features and their interaction with mode
  checking.
