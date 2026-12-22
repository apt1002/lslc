# Plan

Repository layout:
- `README.md` describes the overall goals.
- `docs/heap.md` contains the heap model, invariants, and operational rules.
- `continuations/docs.md` is for the continuation calculus.
- `docs/lambda-calculus.md` is for the lambda calculus.

## Heap model
- [in progress] Finish the local operational definitions and check the invariants in `docs/heap.md`.
- [open] Resolve the last-share-to-mutates conversion and effective-mode questions in `docs/heap.md`.

## Continuation calculus
- [todo] Define the calculus, its mode checking, and its relationship to the heap model; see `continuations/docs.md`.

## Lambda calculus
- [todo] Define the language, its mode checking, and compilation; see `docs/lambda-calculus.md`.

## Later
- [todo] Explore high-level language features and their interaction with mode checking.
