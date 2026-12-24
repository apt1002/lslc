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
- [open] Prove the Clone Correspondence Lemma, including preservation of
  structural cloneability, and finish formalising the recursive clone
  construction from heap primitives; this is the remaining dependency of the
  continuation soundness theorem; see `docs/clone-drop.md`.

## Continuation calculus
- [open] Generalize jump operands beyond distinct leaves using an explicit
  ancestry condition; see `docs/continuations.md`.
- [open] Decide which target-node leaf and mutably-clear guards a future
  payload/shape checker can discharge; remote forest state is not visible to
  the local loan checker, so they currently remain guarded stuck transitions;
  see `docs/continuations.md`.
- [todo] Extend the witness's illustrative ground payloads into a settled
  presentation of payload data and types.
- [todo] Add deferred control features such as shared invocation, `pivot`,
  coroutines, and generators.

## Lambda calculus
- [todo] Define the language, its mode checking, and compilation, including
  the encoding of functions, returns, and tail calls; see
  `docs/lambda-calculus.md`.

## Later
- [todo] Explore high-level language features and their interaction with mode
  checking.
