# Plan

Repository layout:
- `README.md` describes the overall goals.
- `docs/heap.md` contains the heap model, invariants, and operational rules.
- `docs/continuations.md` is for the continuation calculus.
- `docs/lambda-calculus.md` is for the lambda calculus.

## Heap model
- [in progress] Finish the local operational definitions and check the invariants in `docs/heap.md`.
- [open] Settle how local steps determine an effective supporting path's mode and final label; see `docs/heap.md`.
- [open] Classify which conflict checks can be discharged from modes and invariants; see `docs/heap.md`.

## Continuation calculus
- [todo] Define the calculus, its mode checking, and its relationship to the heap model; see `docs/continuations.md`.

## Lambda calculus
- [todo] Define the language, its mode checking, and compilation; see `docs/lambda-calculus.md`.

## Later
- [todo] Explore high-level language features and their interaction with mode checking.
