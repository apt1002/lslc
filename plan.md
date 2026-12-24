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
- [open] Complete the recursive clone target correspondence and proof, and
  formalise its construction from heap primitives; this is the remaining
  dependency of the continuation soundness theorem; see
  `docs/clone-drop.md`.

## Continuation calculus
- [open] Generalize jump operands beyond distinct leaves and decide which
  target-node runtime checks a future type checker can discharge; see
  `docs/continuations.md`.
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
