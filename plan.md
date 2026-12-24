# Plan

Repository layout:
- `README.md` describes the overall goals.
- `docs/heap.md` contains the heap model, invariants, and operational rules.
- `docs/continuations.md` is for the continuation calculus.
- `docs/lambda-calculus.md` is for the lambda calculus.

## Heap model
- [open] Refine overlap and ownership to ranges or places inside nodes for array slices; see `docs/heap.md`.

## Continuation calculus
- [open] Complete the core draft of explicit node shapes, clone/consume
  ownership, jumps, and mode checking; see `docs/continuations.md`.
- [todo] Formalise cloning and prove construction, consumption, and jump
  preservation of the heap invariants.
- [todo] Add deferred control features such as shared invocation, `pivot`,
  coroutines, and generators.

## Lambda calculus
- [todo] Define the language, its mode checking, and compilation, including
  the encoding of functions, returns, and tail calls; see
  `docs/lambda-calculus.md`.

## Later
- [todo] Explore high-level language features and their interaction with mode checking.
