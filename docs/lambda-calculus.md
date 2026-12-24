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

1. **No mode or parent inference.** Every source binding and every slot of a
   closure or argument tuple states its mode. A loan mode also states its
   parent binding.
2. **Loans are always explicit.** A loan capture is supported by another
   capture in the same closure. Capturing a bare loan whose persistent support
   remains outside the closure is deferred.
3. **Closures are heap nodes.** A lambda site determines a code symbol and a
   closure shape. Its explicit captures are the slots of that shape.
4. **Messages are heap nodes.** A call constructs a tagged message node whose
   slots contain the return continuation and the arguments.
5. **Calls and returns consume unique closures.** As in the continuation
   calculus, a jump consumes two distinct leaf `mutates` roots. A shared
   closure or message must be cloned or otherwise made uniquely owned before
   it can be used.
6. **The compiler generates control continuations, not user-visible
   functions.** Return continuations and intermediate evaluation
   continuations are compiler-generated closure nodes with explicit shapes.

## Static world

### Modes and binders

A mode annotation is one of

    mutates
    shares
    borrows of x
    borrows+mutates of x
    borrows+shares of x

The first two modes are persistent and have no parent. The final three are
loans whose parent is the binding `x`. A binder is written `x : μ`.

Within a capture list or a parameter list, a loan's parent must be an earlier
binder in the same list. This gives every closure and message shape an
acyclic parent forest that can be checked directly. A local binding's parent
may be any earlier binding in scope.

A **binding context** maps local names to modes and parents. It is the source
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
same parent-ordering rule applies. Payload types, arithmetic, and ground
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
variables of the body, together with the modes and parents they have inside
the closure. Parameters are the slots of the call message received by the
function body.

A lambda expression evaluates by moving the selected capture trees from the
current context into a fresh closure node. The captures must be a disjoint
union of whole trees: if a capture is a loan, its parent capture is included,
and so is every descendant needed to preserve the tree. This is why a loan
capture whose persistent support remains outside the closure is excluded
from the initial core.

The expression forms have the following intended roles:

- A variable denotes the current binding of that name, or a use that moves an
  affine binding.
- A constructor expression allocates a fresh constructor node and moves the
  argument trees into its slots.
- A lambda expression allocates a fresh closure node with its captures.
- An application consumes a mutable closure and evaluates its argument
  expressions into a fresh call-message node.
- `match` selects a constructor case and exposes its slot trees to the selected
  branch.
- `clone` produces a fresh mutable copy when its source mode permits cloning.
- `drop`, `fix`, and `share` expose the corresponding heap ownership changes.
- `borrow` introduces an explicit loan of the selected mode.
- `write` mutates through a leaf `borrows+mutates` binding.
- `return` sends the result to the current return continuation.

The exact typing and mode-checking judgements for these forms are the next
part of the design. In particular, every form must make clear whether its
operands are moved, copied, borrowed, or derived from a parent, and whether
it produces one new binding or a ground result.

### Lambda sites

Every lambda expression has a distinct **function symbol**, even if several
source lambdas have the same text. Its closure shape is determined by the
capture list, and its call-message shape is determined by the parameter list
plus the compiler-supplied return continuation. The function symbol is static
metadata; the closure node carries it as its payload.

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
- A **message value** is a node carrying a compiler-generated call or return
  message symbol. A call message contains the return continuation and the
  arguments. A return message contains the result. Each distinct message
  shape receives its own symbol so that continuation symbol shape
  declarations remain unambiguous.
- A **constructor value** is a node whose payload is a constructor symbol and
  whose slots are its fields.
- A **ground computation** is deferred; the first version has no scalar
  payloads or built-in arithmetic.

The active mutator owns a local forest of named values. Evaluating a term
transforms that forest and the heap while preserving H1–H5 and the three
continuation cloneability invariants. The source language does not expose the
active mutator as a first-class value.

### Evaluation order

Evaluation is call-by-value and left-to-right. For an application
`f(e₁, ..., eₙ)`, evaluate the arguments in order while preserving the
bindings needed for the call, construct the call message, then jump. The
compiler makes the extent of every temporary value explicit through generated
continuations, so no temporary binding is silently duplicated.

### Calls and returns

At a call of a function with parameters `(x₁: μ₁; ...; xₙ: μₙ)` and
return mode `ρ`, the compiler gives that lambda site a call-message symbol
and produces a shape equivalent to

    %CALL_f {
        ret : mutates;
        x₁  : μ₁;
        ...
        xₙ  : μₙ;
    }

where `f` is the lambda site's function symbol and `ret` is a
compiler-generated return-continuation closure. A parameter's parent may name
`ret` or an earlier parameter. The closure and the message must be distinct
leaf `mutates` roots. The jump installs the closure's capture slots and the
message's argument slots as the new local forest. The body may refer to
captures and parameters with exactly the modes declared in the source.

On `return e`, the compiler constructs a return message with a slot for the
result and jumps to the binding `ret`. The return-message symbol is chosen
for the annotated result mode `ρ`, so its single slot has that mode. The
return continuation's closure captures the values needed by the original
continuation and restores them when the jump consumes `ret` and the return
message. Thus a return continuation that holds a persistent data structure
and a loan into it is simply a closure whose capture list contains both the
persistent root and the supported loan.

## Compilation sketch

A straight-line or branching term compiles to a continuation command that
constructs nodes, performs heap operations, and eventually jumps. The
compiler-generated continuations have the following roles:

- **Argument continuation:** after evaluating one argument, save the already
  evaluated arguments, evaluate the next, and finally construct the call
  message.
- **Return continuation:** stand for the continuation of a call. It captures
  the live source bindings at the call site with explicit modes and parents.
- **Case continuation:** stand for the branches of a `match`, selecting the
  constructor symbol before any destructive step.
- **Top-level halt continuation:** the final consumer of the program result.

The compilation is structured as follows:

1. Resolve every source mode and parent to a slot of a continuation shape or
   to a binding in the current Δ.
2. Give each lambda site a distinct code symbol, closure shape, and call
   message shape; give each return mode or return site a matching return
   message shape.
3. Compile expressions in evaluation order. Building a node or closure is a
   composite continuation step that moves whole trees into a fresh node and
   discards its temporary access loan.
4. Compile calls and returns to `jump` instructions with distinct leaf
   `mutates` operands. If a shared closure must be called, the source program
   must explicitly clone it or otherwise make it uniquely owned first.
5. Dispose of the remaining bindings in each command by the continuation
   calculus cleanup procedure before jumping to the next continuation.

## Mode-checking goals

The source-mode checker must establish all of the following:

1. Every mode and parent in a closure, message, or constructor shape agrees
   with the declared shape and satisfies the heap parent rules.
2. A loan capture is supported within the same closure by its declared parent
   tree. No loan outlives its supporting persistent root.
3. Affine bindings are consumed at most once. Copying is permitted only for
   `borrows` and `borrows+shares`, and through the explicit `clone` or `share`
   operations where required.
4. Every call supplies a uniquely owned closure and constructs a disjoint,
   uniquely owned call message. Every return supplies a uniquely owned return
   continuation and return message.
5. Every operation whose heap primitive requires a leaf, mutably-clear
   target, or cloneable value has that requirement checked at source level,
   except for target-node guards deliberately left to runtime.
6. The compiled continuation program is well-moded and preserves the
   continuation invariants, including I1–I3.

## Proof obligations

The first proof obligation is a **compilation correspondence**: a well-moded
source term and context compile to a continuation command and Δ such that heap
realizations preserve symbols, slots, modes, parents, and cloneability flags.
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
  without disturbing the explicit mode and parent discipline?
- Which cloneability annotations must be written at source level and which
  can be computed by the source checker?
