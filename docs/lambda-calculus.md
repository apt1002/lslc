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
explicitly annotated core with object declarations, object construction,
method calls, case selection, local bindings, and primitive ownership
operations. An object declaration packages capture slots with named methods.
An object node's symbol therefore selects both its capture shape and the
implementations of its methods. Method calls compile to persistent invocation
frames and jumps, and returns compile to jumps to an explicit return
continuation.

## Design commitments

1. **No mode or lender inference.** Every source binding, capture slot, method
   receiver, method parameter, and invocation-frame slot states its mode. A
   loan mode also states its lender, except that borrowing from the invocation
   frame's return continuation is written by omitting the `from` clause.
2. **Objects unify data and code.** An object declaration `object C (...)` has
   explicit capture slots and named methods. An object value is a heap node
   whose symbol is `C` and whose slots are its captures.
3. **Methods have no hidden captures.** A method body can use only `self`, its
   declared parameters, local bindings, and capture slots reached as
   `self.name`. A capture slot is not copied into a separate local binding.
4. **Loans are always explicit.** A loan capture is supported by another
   capture in the same object, and a loan in a method signature is supported
   by the invocation frame's return-continuation slot or an earlier parameter.
5. **Calls retain identities without cloning.** A method call constructs a
   persistent invocation frame whose symbol is the method name. The frame has
   a persistent slot pointing to the return continuation, followed by slots
   for `self` and the declared parameters. Entering the frame pivots into it
   and jumps on `self`, dispatching on the receiver's object symbol. A shared
   or borrowed receiver keeps its identity and is not cloned for dispatch.
6. **The compiler generates control continuations, not user-visible
   functions.** Return continuations and intermediate evaluation
   continuations are compiler-generated nodes with explicit shapes.

## Static world

### Modes and binders

A mode annotation is one of

    mutates
    shares
    borrows from x
    borrows+mutates from x
    borrows+shares from x

The first two modes are persistent and have no lender. The final three are
loans whose lender is the binding `x`. A binder is written `x : μ`. Within a
method signature, the `from x` clause may be omitted for a loan; the omitted
lender is the invocation frame's compiler-generated return-continuation slot,
called `ret` in this document. Thus `borrows`, `borrows+mutates`, and
`borrows+shares` in a method signature have that implicit lender. Elsewhere a
loan mode must name its lender explicitly.

In an object's capture list, a loan's lender must be an earlier capture slot in
the same list. In a method signature, the implicit invocation-frame order is
`ret : mutates`, then `self`, then the declared parameters. A loan's lender
is therefore the implicit return-continuation slot or an earlier method
parameter. In particular `self` may borrow from the return continuation by
omitting `from`; a later parameter may do the same, or borrow from `self` or
an earlier parameter by writing `from x`. Here `ret` is explanatory notation
for the return-continuation slot, not a reserved source identifier. A user
binder may be named `ret`; an explicit `from ret` then names that user binder,
while omitting `from` always means the implicit return-continuation slot.

A local binding's lender may be any earlier binding in scope.

A **binding context** maps local names to modes and lenders. It is the source
analogue of the continuation calculus context Δ. A loan binding contributes a
loan in the context; a persistent binding contributes a persistent edge.

### Objects and methods

An object declaration has the form

    object C ( capture-decl; ... ) {
        fn M ( self : mode , parameter-decl, ... ) : mode { term }
        ...
    }

Here `C` is an object name, `M` is a method name, and each `capture-decl` and
`parameter-decl` is a binder. The receiver `self` and ordinary parameters are
separated by commas. For example, a schematic declaration is

    object C ( field : mutates; view : borrows from field ) {
        fn method(self : borrows,
                  x : mutates,
                  y : borrows from x) : mutates { ... }
    }

The capture slots declare the shape of every `C` node. Their modes and lender
links form the node's slot lending forest. Construction and pattern matching
use the object name `C` as a data tag, while methods use the capture slots
through `self`.

Each method declaration has an explicit receiver `self`, explicit parameters,
and a return mode. The return mode is the mode of the value passed to the
return continuation. A method body does not have a separate capture list: its
free data must come from `self`, its parameters, or local bindings, and the
captures of `self` are accessed as `self.name`.

The symbol of a method invocation frame is the method name. Since a
continuation-calculus symbol has only one shape, every declaration of a
method named `M` must have the same **method signature shape**: the ordered
list of modes and lender positions for `self` and the parameters, with `ret`
as the implicit preceding slot. Parameter names are local to each method
body; the compiler maps them onto canonical invocation-frame slots. An object
may declare at most one method with a given name.

If object `C` declares method `M`, compilation generates the dispatch case
`case M.self is C` for that method. If a method call reaches an object that
does not declare `M`, the jump has no matching case and execution is stuck
until a future type checker rules out that situation.

An object may have no captures or no methods. For example,

    object Nil () { }

is a nullary data tag. Payload types, arithmetic, and ground values are
deferred.

### Terms

The initial concrete grammar is

    program ::= decl* term

    decl ::= object C ( capture-decl; ... ) {
                 method-decl*
             }

    method-decl ::= fn M ( self : mode ,
                           parameter-decl , ... ) : mode { term }

    term ::= let x : mode = expr ; term
           | return expr
           | match expr as x { arm; ... }
           | expr

    arm ::= C -> term

    expr ::= x
           | C ( expr , ... , expr )
           | expr . M ( expr , ... , expr )
           | expr . s
           | clone expr
           | drop expr
           | fix expr
           | share expr
           | borrow mode expr
           | write expr := expr

In the grammar, `C` ranges over object names, `M` over method names, `s` over
capture-slot names, and `x` over binders. A method call is receiver-first:
`receiver.M(arg₁, ..., argₙ)`. A slot selection `object.s` borrows from the
receiver as required by the heap rules and dereferences its capture slot `s`.
Thus inside a method body a capture is accessed as `self.name`, and inside a
`match` arm the selected object's captures are accessed as `x.name`, where `x`
is the arm's fresh discriminant binder.

The expression forms have the following intended roles:

- A variable denotes the current binding of that name, or a use that moves an
  affine binding.
- An object construction `C(expr, ...)` allocates a fresh `C` node and moves
  the selected capture trees into its slots.
- A method call `expr.M(expr, ...)` evaluates the receiver and arguments,
  constructs a method frame with symbol `M`, pivots into it, and dispatches to
  the selected object's method implementation.
- A slot selection `expr.name` borrows from the receiver object and dereferences
  its capture slot `name`, subject to the heap dereference and lending rules.
- `match expr as x` preserves the scrutinee's identity and mode in `x`,
  observes its object symbol, and enters the matching object case without
  unpacking or cloning the capture slots.
- `clone` produces a fresh mutable copy when its source mode permits cloning.
- `drop`, `fix`, and `share` expose the corresponding heap ownership changes.
- `borrow` introduces an explicit loan of the selected mode.
- `write` mutates through a leaf `borrows+mutates` binding.
- `return` sends the result to the current return continuation.

There is no standalone lambda expression in this core. A function value is
represented by an object with captures and an invocation method. The exact
typing and mode-checking judgements for these forms are the next part of the
design. In particular, every form must make clear whether its operands are
moved, copied, borrowed, or derived from a lender, and whether it produces one
new binding or a ground result.

### Object and method shapes

Every object declaration `C` determines one capture shape, whose slots are the
declared captures. Every object value has symbol `C`, and its outgoing slot
forest realizes that capture shape. A capture shape is **cloneable** when it
contains no `borrows+mutates` slot, every `mutates` slot is explicitly marked
cloneable or has an expression proven cloneable by the source checker, and
every `shares` slot has the continuation cloneability invariant. Cloneability
markers at source level are still under discussion; the continuation checker
already requires the corresponding runtime invariant.

Every method name `M` determines one invocation-frame shape. Its slots, in
order, are `ret`, `self`, and the declared parameters, with the modes and
lender links of the method signature. A method frame's symbol is `M`. The
compiler generates one implementation case `case M.self is C` for each object
`C` declaring `M`.

The return continuation pointed to by `ret` is a compiler-generated node. Its
captures include the live source bindings at the call site and any persistent
trees needed to support loan slots of the invocation frame. This is what
makes a method-signature slot such as `self : borrows+mutates` well formed:
the omitted lender is `ret`, and the supporting persistent path starts at
`ret` and continues inside the return continuation to the receiver's
persistent tree.

## Dynamic world

Execution manipulates heap nodes through an active mutator, exactly as in the
continuation calculus.

- An **object value** is a node whose symbol is an object name `C` and whose
  slots realize the capture shape of `C`.
- An **invocation frame** is a persistent node whose symbol is a method name
  `M` and whose slots are the method signature: `ret`, `self`, and the
  parameters. It exists to enter the method, and after a pivot it becomes the
  active mutator. Its `ret` slot points persistently to a return-continuation
  node.
- A **return frame** is a compiler-generated node containing the result and
  the continuation context. Each distinct frame shape receives its own symbol
  so that continuation shape declarations remain unambiguous.
- A **ground computation** is deferred; the first version has no scalar
  payloads or built-in arithmetic.

The active mutator owns a local lending forest of named values. Evaluating a
term transforms that lending forest and the heap while preserving H1–H5 and
the three continuation cloneability invariants. The source language does not
expose the active mutator as a first-class value.

### Evaluation order

Evaluation is call-by-value and left-to-right. For an object construction
`C(e₁, ..., eₙ)`, the operands must identify a disjoint union of whole
capture trees, so no loan capture is evaluated or moved separately from its
lender; the selected trees move into the fresh object node as a composite
step.

For a method call `e₀.M(e₁, ..., eₙ)`, evaluate the receiver `e₀` first,
then the arguments `e₁, ..., eₙ` from left to right, preserving the bindings
needed for the call. Build the return continuation and the persistent method
frame, pivot into the frame, and dispatch with a jump. The compiler makes the
extent of every temporary value explicit through generated continuations, so
no temporary binding is silently duplicated.

For `match e as x`, evaluate `e` once and bind `x` to the resulting object
without changing its mode or identity. Inspect the object symbol and enter
the matching arm. The arm accesses capture slots through `x.name`; it does
not clone the object or move its captures into separate binders.

### Calls and returns

At a call of method `M` with signature `(self : μ_s, p₁ : μ₁, ...,
pₙ : μₙ)` and return mode `ρ`, the compiler gives the call-frame shape the
method's name `M` and produces the equivalent shape

    shape M {
        ret  : mutates;
        self : μ_s;
        p₁   : μ₁;
        ...
        pₙ   : μₙ;
    }

where `ret` points persistently to the compiler-generated return
continuation. The slots after `ret` are the method parameters, including
`self`. Any omitted lender in the source signature has been resolved to
`ret`; an explicit lender names an earlier slot. Thus any of those slots may
borrow from `ret` or from an earlier slot, as declared by the method
signature. Because the lender order is `ret`, `self`, `p₁`, ..., every loan
has a statically known earlier lender.

Before the pivot, the source-level call must supply a receiver and arguments
compatible with those slot modes. Persistent slots are moved or shared into
the frame; a loan slot is supplied by a binding whose persistent support is
retained in the return continuation or in an earlier frame slot. In
particular, a receiver borrowed as `self` remains the same node whose
supporting persistent tree is captured by the return continuation; it is not
cloned.

The compiler pivots explicitly into the invocation frame and drops the unused
reverse binding. Its slots become the new bindings `ret`, `self`, and the
parameters, while the target of `self` remains the receiver object with exactly
the mode declared by the method. A following `jump M.self` annotates the
frame with `M` and dispatches on the receiver's object symbol `C`, selecting
the case `case M.self is C` compiled from object `C`'s method `M`. The method
body may refer to `self`, its parameters, and `self.name` capture selections
with exactly the declared modes. Method dispatch never clones or replaces the
receiver.

On `return e`, the compiler constructs a return frame containing the result
and the return-continuation context, with a selector slot for the result or
for the retained continuation. The selected return case must recover the
captures of the original return continuation while preserving the result's
node identity and mode. If the continuation is uniquely owned, its slot trees
can be unpacked and combined with the result before frame entry. If it is
shared or borrowed, it can be retained as a frame slot and its captures
reached through ordinary dereferences. The exact normal form for this
lowering is still open.

## Compilation sketch

A straight-line or branching term compiles to a continuation command that
constructs nodes, performs heap operations, and eventually jumps. The
compiler-generated continuations have the following roles:

- **Argument continuation:** after evaluating one argument, save the already
  evaluated receiver and arguments, evaluate the next, and finally construct
  the method frame.
- **Return continuation:** stand for the continuation of a method call. It
  captures the live source bindings at the call site, including the persistent
  trees that support loan slots of the method frame.
- **Case continuation:** stand for the branches of a `match`, selecting the
  object symbol before any destructive step while preserving the discriminant.
- **Method case:** compiles the body of a declared method into
  `case M.self is C`, with `self` and the parameters bound by the method
  signature and capture access lowered to ordinary dereferences.
- **Top-level halt continuation:** the final consumer of the program result.

The compilation is structured as follows:

1. Resolve every source mode and lender to a slot of a continuation shape or
   to a binding in the current Δ. A method's `ret` lender resolves to the
   invocation frame's `ret` slot.
2. Give each object declaration `C` its capture shape, each method name `M` its
   method-frame shape, and each call site the generated continuations needed
   to evaluate the receiver and arguments.
3. Compile object construction as a composite step that moves whole capture
   trees into a fresh node of symbol `C` and discards temporary access loans.
4. Compile method calls by evaluating receiver and arguments, constructing the
   return continuation and a persistent frame of symbol `M`, pivoting into the
   frame, disposing the unused reverse binding, and executing
   `jump M.self`. The receiver is retained with its declared mode and is never
   cloned merely for dispatch.
5. Compile `match` by preserving the discriminant, dispatching on its object
   symbol, and lowering each arm's `x.name` access to dereferences of the
   preserved object.
6. Dispose of the remaining bindings in each command by the continuation
   calculus cleanup procedure before jumping to the next continuation.

## Mode-checking goals

The source-mode checker must establish all of the following:

1. Every mode and lender in an object capture shape, method signature,
   invocation-frame shape, or compiler-generated continuation shape agrees
   with its declaration and satisfies the heap lender rules.
2. Every loan capture is supported within its object by its declared lender
   tree. Every loan in a method signature is supported by `ret` or an earlier
   frame slot, and no loan outlives its supporting persistent tree.
3. Affine bindings are consumed at most once. Copying is permitted only for
   `borrows` and `borrows+shares`, and through the explicit `clone` or `share`
   operations where required.
4. Object construction moves a disjoint union of whole capture trees. A
   method call constructs exactly the declared frame with a persistent `ret`
   slot, `self`, and the parameters; a `match` binds its discriminant without
   cloning or moving captures. Retaining a shared or borrowed value does not
   require ownership of that value.
5. Every operation whose heap primitive requires a leaf, mutably-clear target,
   or cloneable value has that requirement checked statically, using known
   symbol shapes where target structure is needed. Only the symbol check in
   an explicit guess and the case lookup at a jump remain run-time checks; a
   failed method lookup or unmatched object arm gets stuck.
6. The compiled continuation program is well-moded and preserves the
   continuation invariants, including I1–I3.

## Proof obligations

The first proof obligation is a **compilation correspondence**: a well-moded
source term and context compile to a continuation command and Δ such that heap
realizations preserve object symbols, capture slots, method-frame shapes,
modes, lenders, and cloneability flags. The second is **mode-checker
soundness**: every source reduction step corresponds to a sequence of
permitted continuation steps and preserves the continuation invariants. The
third is **allocation and cleanup safety**: composite construction, including
object construction and method-frame construction, cannot fail after its
source-side preconditions have been checked.

## Open questions

- Should method signatures be declared explicitly once for a method name, or
  merely checked for agreement across object declarations? How should a future
  type checker represent method availability and match exhaustiveness?
- Which primitive ownership operations (`clone`, `drop`, `fix`, `share`,
  `borrow`, mutation) should be surface syntax and which should be library
  functions?
- Should the first core include recursion through a `let rec` or a designated
  recursive-method declaration?
- How should ground values, arithmetic, and payload types be introduced
  without disturbing the explicit mode and lender discipline?
- Which cloneability annotations must be written at source level and which
  can be computed by the source checker?
- What is the normal form for return frames when the continuation is uniquely
  owned, shared, or borrowed, so that its captures and the returned value can
  be combined without cloning either?
