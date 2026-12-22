# Continuation Calculus

Status: placeholder.

This document will define the continuation calculus, the intermediate level of
LSLC between the heap model and the lambda calculus. The overall goals are
described in [`../README.md`](../README.md). The low-level model is in
[`../docs/heap.md`](../docs/heap.md), and the high-level language is described
in [`../docs/lambda-calculus.md`](../docs/lambda-calculus.md).

## Role

Closures are primitive in the continuation calculus. It is intended to
represent the subroutine return stack, function closures, coroutines,
generators, and similar control structures. Its operational semantics must be
an instance of the heap model: every step must satisfy the heap invariants and
the mode-checking rules on operations.

Values in the continuation calculus carry modes corresponding to the five heap
pointer modes. Mode checking is responsible for ensuring that a checked term
only performs operations permitted by the current heap state. Features not
expressible directly in the calculus are written in the heap model and exposed
as built-in primitives.

## Planned contents

- Values, closures, continuations, and control states.
- The syntax and mode-checking rules of the continuation calculus.
- Operational semantics and its relationship to the heap model.
- A proof that every well-moded execution obeys the heap mode rules and
  preserves the heap invariants.
- Built-in primitives for allocation, mutation, sharing, and other operations
  not expressible in the calculus itself.
- The interface used by the lambda calculus compiler.

## Open questions

- What is the smallest term language that makes closures, returns, coroutines,
  and generators primitive without collapsing into the heap model?
- How are continuations represented and how do their modes interact with
  stored pointer modes?
- Which heap operations should be built-in primitives, and what are their
  exact mode signatures?
- How are function calls, returns, and tail calls represented in the heap?
- Which parts of the heap support forest are visible to mode checking?

