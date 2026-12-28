# Lightly-Soiled Lambda Calculus

Status: initial design draft. This document begins the highest level of LSLC.
The overall goals are in [`../README.md`](../README.md), the heap model is in
[`heap.md`](heap.md), recursive clone and drop are in
[`clone-drop.md`](clone-drop.md), and the compilation target is
[`continuations.md`](continuations.md).

## Role

Subroutines are primitive in the lambda calculus. A source program is checked
for mode correctness and then compiled to the continuation calculus. The five
source modes have the same names and meanings as the continuation modes, which
in turn map to the five pointer modes of the heap model.

The first version is deliberately small. It defines a call-by-value,
explicitly annotated core with closures, multi-argument calls, constructors,
case selection, local bindings, and primitive ownership operations. Functions
compile to continuation closures, calls compile to jumps, and returns compile
to jumps to an explicit return continuation.

## Design commitments

1. **No mode or lender inference.** Every source binding and every slot of a
   closure or argument tuple states its mode. A loan mode also states its lender
   binding.
2. **Loans are always explicit.** A loan capture is supported by another
   capture in the same closure. Capturing a bare loan whose persistent support
   remains outside the closure is deferred.
3. **Closures are heap nodes.** A lambda site determines a symbol and a
   closure shape. Its explicit captures are the slots of that shape.
4. **Invocation frames are heap nodes.** A call or return constructs a frame
   whose slots contain the continuation context, arguments or result, and its
   retained operand.
5. **Calls retain identities without cloning.** As in the continuation
   calculus, entering an invocation frame uses an explicit pivot on a leaf
   `mutates` pointer, followed by a `jump` that annotates the active frame and
   dispatches from one of its slots. One slot of the frame is the retained
   operand; its target keeps its original identity and may have any mode. A
   shared closure, receiver, or invocation context is therefore used without
   cloning it.
6. **The compiler generates control continuations, not user-visible
   functions.** Return continuations and intermediate evaluation
   continuations are compiler-generated closure nodes with explicit shapes.

## Static world

### Modes and binders

A mode annotation is one of

    mutates
    shares
    borrows from x
    borrows+mutates from x
    borrows+shares from x

The first two modes are persistent and have no lender. The final three are
loans whose lender is the binding `x`. A binder is written `x : μ`.

Within a capture list or a parameter list, a loan's lender must be an earlier
binder in the same list. This gives every closure and invocation-frame shape
an acyclic lending forest that can be checked directly. A local
binding's lender may be any earlier binding in scope.

A **binding context** maps local names to modes and lenders. It is the source
analogue of the continuation calculus context Δ. A loan binding contributes a
loan in the context; a persistent binding contributes a root.

### Values and constructors

Data constructors are named symbols with declared shapes in the same style as
continuation symbols. For example,

    constructor %Cons {
        head : mutates;
        tail : mutates;
    }

    constructor %Nil { }

The modes of constructor slots are part of the constructor declaration. The
same lender-ordering rule applies. Payload types, arithmetic, and ground
values are deferred, so constructors are currently the only data nodes.

### Terms

The initial concrete grammar is

    program ::= decl* term

    decl ::= constructor C { slot-decl; ... }

    term ::= let x : mode = expr ; term
           | return expr
           | match expr { pattern -> term ; ... }
           | expr

    expr ::= x
           | C ( expr , ... , expr )
           | fn [ capture-decl; ... ] ( parameter-decl; ... ) : mode
           | expr ( expr , ... , expr )
           | clone expr
           | drop expr
           | fix expr
           | share expr
           | borrow mode expr
           | write expr := expr

    pattern ::= C ( binder , ... , binder )

The notation `fn [...] (...) : μ` is the lambda abstraction of the surface
language. Its return-mode annotation `μ` is the mode of the value passed to
the return continuation. Its capture list is an explicit list of free
variables of the body, together with the modes and lenders they have inside
the closure. Parameters are slots of the call frame received by the function
body.

A lambda expression evaluates by moving the selected capture trees from the
current context into a fresh closure node. The captures must be a disjoint
union of whole trees: if a capture is a loan, its lender capture is included,
and so is every indirect borrower needed to preserve the tree. This is why a
loan capture whose persistent support remains outside the closure is excluded
from the initial core.

The expression forms have the following intended roles:

- A variable denotes the current binding of that name, or a use that moves an
  affine binding.
- A constructor expression allocates a fresh constructor node and moves the
  argument trees into its slots.
- A lambda expression allocates a fresh closure node with its captures.
- An application evaluates its arguments, constructs a call frame containing
  the return continuation, arguments, and a retained selector slot for the
  callee, then pivots into it, disposes the unused reverse binding, and jumps
  to the selected case.
- `match` selects a constructor case and exposes its slot trees to the selected
  branch.
- `clone` produces a fresh mutable copy when its source mode permits cloning.
- `drop`, `fix`, and `share` expose the corresponding heap ownership changes.
- `borrow` introduces an explicit loan of the selected mode.
- `write` mutates through a leaf `borrows+mutates` binding.
- `return` sends the result to the current return continuation.

The exact typing and mode-checking judgements for these forms are the next
part of the design. In particular, every form must make clear whether its
operands are moved, copied, borrowed, or derived from a lender, and whether
it produces one new binding or a ground result.

### Lambda sites

Every lambda expression has a distinct **function symbol**, even if several
source lambdas have the same text. Its closure shape is determined by the
capture list. Each call site has a call-frame shape determined by the
parameter list and the compiler-supplied return continuation. The function
symbol is static metadata; the closure node carries it as its payload.

A capture shape is **cloneable** when it contains no `borrows+mutates` slot,
every `mutates` slot is explicitly marked cloneable or has an expression
proven cloneable by the source checker, and every `shares` slot has the
continuation cloneability invariant. Cloneability markers at source level are
still under discussion; the continuation checker already requires the
corresponding runtime invariant.

## Dynamic world

Execution manipulates heap nodes through an active mutator, exactly as in the
continuation calculus.

- A **closure value** is a node whose payload is a function symbol and whose
  slot forest has the capture shape.
- An **invocation frame** is a node carrying a compiler-generated call or
  return symbol. A call frame contains the return continuation, the arguments,
  and a selector slot for the retained callee or receiver. A return frame
  contains the result and the continuation context. Each distinct frame shape
  receives its own symbol so that continuation shape declarations remain
  unambiguous.
- A **constructor value** is a node whose payload is a constructor symbol and
  whose slots are its fields.
- A **ground computation** is deferred; the first version has no scalar
  payloads or built-in arithmetic.

The active mutator owns a local lending forest of named values. Evaluating a
term transforms that lending forest and the heap while preserving H1–H5 and
the three continuation cloneability invariants. The source language does not
expose the active mutator as a first-class value.

### Evaluation order

Evaluation is call-by-value and left-to-right. For an application
`f(e₁, ..., eₙ)`, evaluate the arguments in order while preserving the
bindings needed for the call, construct the call frame, pivot into it, and
dispatch with a jump. The compiler makes the extent of every temporary value
explicit through generated continuations, so no temporary binding is silently
duplicated.

### Calls and returns

At a call of a function with parameters `(x₁: μ₁; ...; xₙ: μₙ)` and
return mode `ρ`, the compiler gives that call site an invocation-frame
symbol and produces a shape equivalent to

    %CALL_s {
        ret : mutates;
        fun : μ_fun;
        x₁  : μ₁;
        ...
        xₙ  : μₙ;
    }

where `s` identifies the call site, `ret` is a compiler-generated
return-continuation closure, and `fun` is the selector slot naming the
retained callee or receiver. A parameter's lender may name `ret`, `fun`, or an
earlier parameter. The compiler pivots explicitly into the invocation frame
and drops the unused reverse binding; its slots become the new local
bindings, while the target of `fun` remains an ordinary binding with mode
`μ_fun`. A following `jump` annotates the frame with its symbol and
dispatches from the selector slot. The body may refer to parameters and the
retained callee with exactly the modes declared in the source. Calling a
shared or borrowed callee does not clone it.

On `return e`, the compiler constructs a return frame containing the result
and the return-continuation context, with a selector slot for the result or
for the retained continuation. The selected return case must recover the
captures of the original continuation while preserving the result's node
identity and mode. If the continuation is uniquely owned, its slot trees can
be unpacked and combined with the result before frame entry. If it is shared
or borrowed, it can be retained as a frame slot and its captures reached
through ordinary dereferences. The exact normal form for this lowering is
still open.

## Compilation sketch

A straight-line or branching term compiles to a continuation command that
constructs nodes, performs heap operations, and eventually jumps. The
compiler-generated continuations have the following roles:

- **Argument continuation:** after evaluating one argument, save the already
  evaluated arguments, evaluate the next, and finally construct the call
  frame.
- **Return continuation:** stand for the continuation of a call. It captures
  the live source bindings at the call site with explicit modes and lenders.
- **Case continuation:** stand for the branches of a `match`, selecting the
  constructor symbol before any destructive step.
- **Top-level halt continuation:** the final consumer of the program result.

The compilation is structured as follows:

1. Resolve every source mode and lender to a slot of a continuation shape or
   to a binding in the current Δ.
2. Give each lambda site a distinct symbol and closure shape; give each
   call site a call-frame shape and each return site a return-frame shape.
3. Compile expressions in evaluation order. Building a node or closure is a
   composite continuation step that moves whole trees into a fresh node and
   discards its temporary access loan.
4. Compile calls and returns by constructing an invocation frame whose
   selector slot names the retained operand, pivoting into it, disposing an
   unused reverse binding, and executing a matching
   `jump <symbol>.<slot>`. The retained operand may have any mode and is never
   cloned merely for dispatch.
5. Dispose of the remaining bindings in each command by the continuation
   calculus cleanup procedure before jumping to the next continuation.

## Mode-checking goals

The source-mode checker must establish all of the following:

1. Every mode and lender in a closure, invocation-frame, or constructor shape
   agrees with the declared shape and satisfies the heap lender rules.
2. A loan capture is supported within the same closure by its declared lender
   tree. No loan outlives its supporting persistent root.
3. Affine bindings are consumed at most once. Copying is permitted only for
   `borrows` and `borrows+shares`, and through the explicit `clone` or `share`
   operations where required.
4. Every call and return consumes a uniquely owned invocation frame and
   identifies one of its slots as the retained operand. Retaining a shared or
   borrowed operand does not require ownership of that operand.
5. Every operation whose heap primitive requires a leaf, mutably-clear
   target, or cloneable value has that requirement checked statically, using
   known symbol shapes where target structure is needed. Only the symbol check
   in an explicit guess and the case lookup at a jump remain run-time checks.
6. The compiled continuation program is well-moded and preserves the
   continuation invariants, including I1–I3.

## Proof obligations

The first proof obligation is a **compilation correspondence**: a well-moded
source term and context compile to a continuation command and Δ such that heap
realizations preserve symbols, slots, modes, lenders, and cloneability flags.
The second is **mode-checker soundness**: every source reduction step
corresponds to a sequence of permitted continuation steps and preserves the
continuation invariants. The third is **allocation and cleanup safety**:
composite construction and disposal cannot fail after their source-side
preconditions have been checked.

## Open questions

- Should the source core expose explicit-capture lambda expressions, named
  function declarations with an explicit capture list, or both with one as
  sugar?
- Which primitive ownership operations (`clone`, `drop`, `fix`, `share`,
  `borrow`, mutation) should be surface syntax and which should be library
  functions?
- Should the first core include recursion through a `let rec` or a designated
  recursive-function declaration?
- How should ground values, arithmetic, and payload types be introduced
  without disturbing the explicit mode and lender discipline?
- Which cloneability annotations must be written at source level and which
  can be computed by the source checker?
- What is the normal form for return frames when the continuation is uniquely
  owned, shared, or borrowed, so that its captures and the returned value can
  be combined without cloning either?
