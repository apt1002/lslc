# Plan

Repository layout:
- `README.md` describes the overall goals.
- `docs/heap.md` contains the heap model, invariants, and operational rules.
- `docs/clone-drop.md` contains the reusable recursive clone and drop library.
- `docs/continuations.md` is for the continuation calculus.
- `docs/lambda-calculus.md` is for the lambda calculus source language.
- `docs/compiler.md` specifies the source checker, compiler, and
  correspondence proofs.
- `docs/prior-work.md` records related work.

## Heap model
- [open] Refine overlap and ownership to ranges or places inside nodes for
  array slices; see `docs/heap.md`.
- [todo] Allow multiple mutable loan paths that begin with the same edge when
  their targets do not overlap, instead of forbidding more than one such
  mutable descent; see `docs/heap.md`, `docs/continuations.md`, and
  `docs/compiler.md`.

## Heap library
- [done] Prove the Clone Correspondence Lemma, including preservation of
  structural cloneability, and formalise the recursive clone construction from
  heap primitives; see `docs/clone-drop.md`.

## Continuation calculus
- [done] Remove invariant I1 and explore removing built-in clone above the
  heap; see `docs/continuations.md` and `agent-log.md`.
- [done] Restore indirect dispatch by selecting method symbols from the method
  name, exact operand modes, and return mode, then dispatching on the
  receiver's run-time object symbol at `jump m.self`; unmatched signatures
  have no implementation cases and get stuck at run time; see
  `docs/lambda-calculus.md` and `docs/compiler.md`.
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
- [done] Use prefix mode markers in continuation-calculus shapes and commands,
  and move compiler-generated continuation-local names to `~` so `$` denotes
  sharing; see `docs/continuations.md`, `docs/compiler.md`, and
  `agent-log.md`.
- [todo] Revisit return lowering if a simpler protocol than the persistent
  `retval` slot emerges; see `docs/lambda-calculus.md`.
- [todo] Turn the witness's illustrative ground data into a settled
  presentation of data values and types.
- [todo] Add multiple active continuation mutators and coroutine/generator
  scheduling built on `pivot`; see `docs/continuations.md`.

## Lambda calculus
- [done] Choose the `no-clone` design for `main`: remove built-in clone and
  cloneability annotations from the source language; higher levels provide
  cloning through ordinary methods or a `Clone` trait, using indirect
  dispatch for receivers whose symbol is not statically known; see
  `docs/lambda-calculus.md` and `agent-log.md`.
- [done] Specify source mode checking, generated continuation shapes and
  symbols, CPS lowering, left-to-right effect sequencing, slot swaps, and the
  method-call/return protocol; see `docs/compiler.md`.
- [done] Implement the source checker and compiler, and prove compilation
  correspondence, source-checker soundness, and allocation and cleanup safety;
  see `docs/compiler.md`.
- [done] Restrict every method-signature loan to borrow directly from the
  invocation frame's return continuation, removing lender positions and
  frame-supported loan lowering; see `docs/lambda-calculus.md`,
  `docs/compiler.md`, and `agent-log.md`.
- [done] Use prefix mode markers (`*`, `$`, `&`, `&*`, `&$`) for lambda
  calculus binders, method returns, loan expressions, and `$` sharing without
  changing continuation-calculus syntax; see `docs/lambda-calculus.md` and
  `agent-log.md`.
- [done] Require lambda-calculus method calls to state their persistent return
  mode as `receiver.*M(...)` or `receiver.$M(...)`, checked against the
  selected method declaration; see `docs/lambda-calculus.md`,
  `docs/compiler.md`, and `agent-log.md`.
- [done] Require explicit borrowing for lambda-calculus method-call operands,
  with exact slot modes and parenthesized loan receivers such as
  `(&*x).*M(...)`; see `docs/lambda-calculus.md`, `docs/compiler.md`, and
  `agent-log.md`.
- [todo] Design a richer static type checker for method resolution, match
  exhaustiveness, inferred symbol facts, and deep cloneability; see
  `docs/lambda-calculus.md`.

## Later
- [todo] Explore high-level language features and their interaction with mode
  checking.
