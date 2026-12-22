# Lightly-Soiled Lambda Calculus

Status: placeholder.

This document will define the Lightly-Soiled Lambda Calculus (LSLC), the
highest level of the project. The overall goals are described in
[`../README.md`](../README.md), the low-level model is in
[`heap.md`](heap.md), and the target calculus is described in
[`../continuations/docs.md`](../continuations/docs.md).

## Role

Subroutines are primitive in the lambda calculus. Programs are written in LSLC,
checked for mode correctness, and compiled to the continuation calculus. The
lambda calculus annotates values with the five shnam modes; those annotations
map onto the modes of the continuation calculus, which in turn maps onto the
five pointer modes of the heap model. Features not expressible in the lambda
calculus itself are written in the continuation calculus and exposed to LSLC
as built-in primitives.

## Planned contents

- Syntax and values of the lambda calculus.
- Mode annotations and mode-checking rules.
- Operational semantics.
- Compilation into the continuation calculus.
- A proof that compiled, well-moded terms satisfy the continuation calculus
  mode-checking rules.
- Built-in operations for language features such as structs, algebraic data
  types, functions, objects, coroutines, generators, threads, synchronisation
  primitives, and panicking.

## Open questions

- What forms of functions, recursion, and binding should be primitive?
- How should clone, drop, share, fix, and mutation appear at the source level?
- How are mode variables or mode annotations inferred and checked?
- Which high-level features should compile into the continuation calculus and
  which must be exposed as primitives?
- How should errors and panics behave with respect to outstanding loans?
