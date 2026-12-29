# Lightly-Soiled Lambda Calculus

Status: design draft. The source checker, compiler, and correspondence proofs
are in [`compiler.md`](compiler.md). The overall goals are in
[`../README.md`](../README.md), the heap model is in [`heap.md`](heap.md),
recursive clone and drop are in [`clone-drop.md`](clone-drop.md), and the
compilation target is [`continuations.md`](continuations.md).

## Role

Subroutines are primitive in the lambda calculus. A source program is checked
for mode correctness and then compiled to the continuation calculus. The five
source modes have the same names and meanings as the continuation modes, which
in turn map to the five pointer modes of the heap model.

The first version is deliberately small. It defines a call-by-value,
explicitly annotated core with object declarations, object construction,
method calls, case selection, local bindings, and primitive ownership
operations. Slot mutation is an atomic `swap`, so updating a persistent slot
does not require a separate store instruction or a clone of the containing
object. An object declaration packages capture slots with named methods. An
object node's symbol therefore selects both its capture shape and the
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
   persistent invocation frame whose symbol is the method symbol for the
   selected source method and signature. The frame has a persistent
   slot pointing to the return continuation, followed by slots for `self` and
   the declared parameters. Entering the frame pivots into it and jumps on
   `self`, dispatching on the receiver's object symbol. A shared or borrowed
   receiver keeps its identity and is not cloned for dispatch.
6. **The compiler generates control continuations, not user-visible
   functions.** Return continuations and intermediate evaluation
   continuations are compiler-generated nodes with explicit shapes.
7. **Effects are sequenced explicitly.** Evaluation is call-by-value and
   left-to-right. The compiler lowers every effectful expression and every
   multi-operand expression into generated continuation steps, binding each
   intermediate result before checking the next step. Loan conflicts are
   therefore checked against an ordinary continuation context after every
   side-effect; they are never inferred from an unspecified evaluation order.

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
and a return declaration: a persistent mode, either `mutates` or `shares`,
optionally followed by a `[cloneable]` marker. Loans acquired during a call
are discharged before the call returns, so a loan cannot be a result. The
return mode is the mode of the value placed in the return continuation's
`retval` slot. A return declaration is cloneable when it carries the marker or
its mode is `shares`; the marker on a `shares` return is redundant. A cloneable
return declaration requires the method body to return a flagged binding and
lets callers flag the method's result as cloneable. A method body does not
have a separate capture list: its free data must come from `self`, its
parameters, or local bindings, and the captures of `self` are accessed as
`self.name`.

The compiler assigns a distinct **method symbol** to every distinct
`(M, signature)` pair, where `M` is a source method name and the signature is
the ordered list of modes and lender positions for `self` and the parameters,
with `ret` as the implicit preceding slot, together with the return mode and
its effective cloneability. Different `[cloneable]` markers on `shares`
returns do not change the signature.
Different objects may therefore reuse the same source method name with
different signatures; their invocation frames use different method symbols.
An object still declares at most one method with a given source name.
Parameter names are local to each method body; the compiler maps them onto
canonical invocation-frame slots.

The compiler must select a method symbol before constructing an invocation
frame. Without a type checker, the receiver must carry a known object symbol,
established by construction, case dispatch, or an explicit `guess` (and
preserved by operations that copy a known value); this determines the
applicable declaration and signature. If `m` is the selected method symbol
for object `C`'s declaration of `M`, compilation generates the dispatch case
`case m.self is C`. The compiler rejects a call whose receiver symbol does
not declare `M`, so every accepted method call has a matching case; a missing
case at a jump can arise only from a non-exhaustive `match`.

All object and method declarations are top-level and mutually visible.
Recursion and mutual recursion therefore need no separate recursive binder:
a method body may call any declared method, including one of its own object.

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

    method-decl ::= fn M ( self : mode [cloneable] ,
                           parameter-decl , ... ) : return-decl { term }

    return-decl ::= mode
                  | mode [cloneable]

    term ::= let x : mode = expr ; term
           | drop expr ; term
           | return expr
           | match expr as x { arm; ... }
           | guess x is C ; term
           | expr

    arm ::= C -> term

    expr ::= x
           | C ( expr , ... , expr )
           | expr . M ( expr , ... , expr )
           | expr . s
           | clone expr
           | fix expr
           | share expr
           | borrow mode from expr
           | swap expr at s with expr

In the grammar, `C` ranges over object names, `M` over method names, `s` over
capture-slot names, and `x` over binders. A `capture-decl` or
`parameter-decl` is a binder with an optional trailing `[cloneable]` marker;
`self` also accepts the optional marker. A `return-decl` is a persistent mode
with the same optional marker, as described under object and method shapes.
Capture declarations are separated by semicolons and method parameters by
commas. A method call is receiver-first:
`receiver.M(arg₁, ..., argₙ)`. A slot selection `object.s` borrows from the
receiver as required by the heap rules and dereferences its capture slot `s`.
Thus inside a method body a capture is accessed as `self.name`, and inside a
`match` arm the selected object's captures are accessed as `x.name`, where `x`
is the arm's fresh discriminant binder.

The source has no separate `copy` form. A use of an affine binding moves it
and removes every source alias. A use of a `borrows` or `borrows+shares` loan
in a position that consumes its value is lowered to a `copy` and returns the
fresh co-borrower; the original source binding remains in scope. Thus explicit
`share q` or `clone q` acts on a copy of a copyable loan `q`, leaving `q`
available. `drop expr; term` is a term, not a value-producing expression. It
evaluates `expr`, discards the resulting loan if it is a loan, or drops the
resulting persistent binding if it is persistent. A persistent result must be
a leaf of the current lending forest, so an outstanding local loan below it
must be discarded first; a `shares` drop otherwise follows the recursive
heap-library rule. Both a top-level final `expr` and a top-level `return expr`
must produce a persistent value.

The expression forms have the following intended roles:

- A variable denotes the current binding of that name. A consuming use moves
  an affine binding or copies a `borrows`/`borrows+shares` loan.
- An object construction `C(expr, ...)` allocates a fresh node with known
  symbol `C` and moves the selected capture trees into its slots.
- A method call `expr.M(expr, ...)` uses the receiver's known object symbol to
  select the method symbol, evaluates the receiver and arguments, constructs a
  method frame with that symbol, pivots into it, and dispatches to the selected
  object's method implementation.
- A slot selection `expr.name` borrows from the receiver object and dereferences
  its capture slot `name`, subject to the heap dereference and lending rules.
- `match expr as x` preserves the scrutinee's identity and mode in `x`,
  observes its object symbol, and enters the matching object case without
  unpacking or cloning the capture slots. Within the arm for `C`, the checker
  knows that `x` has symbol `C`.
- `guess x is C; term` observes the symbol of binding `x`, whose symbol is
  not already known, and asserts that it is object symbol `C`. It preserves
  `x`'s identity, mode, lender, and cloneability; if the symbol is `C`, the
  checker knows it throughout `term`, and otherwise execution gets stuck. It
  supplies symbol knowledge for capture access, `swap`, and method calls when
  construction or case dispatch has not done so.
- `clone` produces a fresh mutable copy when its source mode permits cloning.
- `drop`, `fix`, and `share` expose the corresponding heap ownership changes;
  `drop` is a sequencing term rather than a value-producing expression.
- `borrow` introduces an explicit loan of the selected mode.
- `swap e at s with e′` replaces a persistent capture slot of the object
  selected by `e` with the persistent value supplied by `e′`, and returns the
  displaced value. The receiver must be a leaf `borrows+mutates` binding and
  the replacement a leaf persistent binding of the slot's mode; no clone of
  the receiver or its captures is involved.
- `return` sends a persistent result to the current return continuation after
  all call-local loans have been discharged.

The call result is the call-site continuation's `retval` binding. It has the
declared return mode and cloneability, but no symbol annotation: the swap into
`retval` does not preserve the returned node's symbol as static metadata. A
caller that needs the result's symbol must therefore use `guess` or `match`
before capture access, `swap`, or a further method call.

`clone`, `drop`, `fix`, `share`, `borrow`, and `swap` are primitive operations
in this core. `clone` and `drop` could later move into a library built from
lower-level operations; no other move to a library is currently proposed.

There is no standalone lambda expression in this core. A function value is
represented by an object with captures and an invocation method. The checker,
compiler, and correspondence proofs for these forms are in
[`compiler.md`](compiler.md). In particular, every form makes clear whether
its operands are moved, copied, borrowed, or derived from a lender, and whether
it produces one new binding or a ground result. The sequencing rules below fix
when each effectful subexpression is evaluated and which intermediate bindings
remain live while later operands are checked.

### Object and method shapes

Every object declaration `C` determines one capture shape, whose slots are the
declared captures. Every object value has symbol `C`, and its outgoing slot
forest realizes that capture shape. Capture slots and method parameters use
the continuation calculus's cloneability annotations: slots may carry the
optional `[cloneable]` marker, and `shares` and `borrows+shares` slots are
cloneable automatically. A slot is cloneable when it has the marker or its
mode is `shares` or `borrows+shares`. The source checker computes cloneability
flags on local bindings using the continuation-calculus rules. A capture
shape or invocation-frame shape is cloneable when it has no
`borrows+mutates` slot and every `mutates` slot is cloneable. As at the
continuation level, payload types do not determine cloneability: a marker or
flag is an obligation on the stored target.

A return declaration is cloneable when it carries `[cloneable]` or its mode is
`shares`. The generated `retval` slot of a return continuation is a cloneable
slot exactly when the method's return declaration is cloneable, and the method
body must return a flagged binding whenever that slot is cloneable.

Every distinct `(M, signature)` pair determines one method symbol and one
invocation-frame shape. Its slots, in order, are `ret`, `self`, and the
declared parameters, with the modes and lender links of the method signature.
A method frame's symbol is that method symbol. The compiler generates one
implementation case `case m.self is C` for each object `C` declaring a method
with that signature, where `m` is the method symbol.

The return continuation pointed to by `ret` is a compiler-generated node. Its
shape appends a persistent leaf slot `retval` of the method's return mode,
with the slot cloneable exactly when the return declaration is cloneable, to
captures for the live source bindings at the call site and any persistent
trees needed to support loan slots of the invocation frame. The call site
initialises `retval` with a fresh cloneable nullary `%Unset` placeholder,
changed with `fix` first when the return mode is `shares`; source code never
observes the placeholder. Each call-site continuation receives its own symbol,
consistent with its shape and resumption code, so a method's return jump can
select the compiled continuation case. This is what makes a method-signature
slot such as `self : borrows+mutates` well formed: the omitted lender is
`ret`, and the supporting persistent path starts at `ret` and continues inside
the return continuation to the receiver's persistent tree.

## Dynamic world

Execution manipulates heap nodes through an active mutator, exactly as in the
continuation calculus.

- An **object value** is a node whose symbol is an object name `C` and whose
  slots realize the capture shape of `C`.
- An **invocation frame** is a persistent node whose symbol is a method
  symbol and whose slots are the method signature: `ret`, `self`, and the
  parameters. It exists to enter the method, and after a pivot it becomes the
  active mutator. Its `ret` slot points persistently to a return-continuation
  node.
- A **ground computation** is deferred; the first version has no scalar
  payloads or built-in arithmetic.

The active mutator owns a local lending forest of named values. Evaluating a
term transforms that lending forest and the heap while preserving H1–H5 and
the three continuation cloneability invariants. The source language does not
expose the active mutator as a first-class value.

### Evaluation order

Evaluation is call-by-value and left-to-right. The compiler does not leave
the order of effects to run time: every effectful expression is flattened
into explicit continuation steps, and the result of each completed step is a
named binding in the next continuation's context. Earlier results that are
still needed remain live while later subexpressions are checked. Thus a
later effect that would consume the support of an earlier loan, make a needed
pointer non-leaf, or acquire incompatible overlapping access simply fails the
loan-checker rule for the next generated continuation. No separate alias
analysis over unsequenced expression trees is needed.

For a `let`, the initialiser is evaluated completely before the body is
checked in the extended context. For an object construction
`C(e₁, ..., eₙ)`, the operands are evaluated in listed order; at
construction the resulting bindings must identify a disjoint union of whole
capture trees, so a loan capture is not moved without its lender. The selected
trees move into the fresh object node as one composite step.

For a method call `e₀.M(e₁, ..., eₙ)`, the compiler selects the method
symbol from the receiver's known object symbol, then evaluation proceeds
receiver
`e₀` first, followed by the arguments `e₁, ..., eₙ` from left to right,
preserving the bindings needed for the call. Generated intermediate
continuations retain the receiver and every already evaluated argument with
their exact modes and lending relations. A later argument that conflicts with
one of those retained values is rejected while that intermediate continuation
is checked. Only after all operands have succeeded does the compiler build the
return continuation and persistent method frame, pivot into the frame, and
dispatch with a jump. No temporary binding is silently duplicated or cloned
for dispatch.

For `match e as x`, evaluate `e` once and bind `x` to the resulting object
without changing its mode or identity. Inspect the object symbol and enter
the matching arm. The arm accesses capture slots through `x.name`; it does
not clone the object or move its captures into separate binders.

For `guess x is C; term`, the compiler emits a symbol observation on the
existing binding `x`, whose symbol is not already known; it creates no edge
and changes no mode, lender, or identity. On success, the rest of the term is
checked with `x` known to have symbol `C`; failure gets stuck.

### Slot swaps

Source-level mutation is performed only through a `borrows+mutates` loan. A
`mutates` binding can be lent in that mode with the explicit `borrow` form,
while a `shares` binding cannot; there is no implicit mode upgrade. The
expression `swap e₀ at s with e₁` is evaluated as follows.

1. Evaluate `e₀` to a leaf `borrows+mutates` binding `y` pointing to a node
   `u`. The source checker must know `u`'s object symbol so that it can inspect
   the corresponding capture shape; otherwise it rejects the swap rather than
   adding a run-time shape guard. Slot `s` must be a persistent leaf slot of
   that shape, with mode μ. Persistent leaf means both that `s` is persistent
   and that no declared loan capture has `s` as an indirect lender, so the
   whole tree rooted at `s` is the single edge `u.s`.
2. Evaluate `e₁` to a leaf persistent binding `z` of mode μ. During this
   evaluation `y` and all earlier live results remain in the intermediate
   continuation context, so any conflicting side-effect of `e₁` is rejected.
3. Atomically replace the persistent edge `u.s` by the edge represented by
   `z` and return the displaced tree in a fresh binding `x` of mode μ. The
   binding `y` is unchanged and remains a leaf; the replacement `z` is
   consumed. No empty-slot state is visible at the source level.

The checker applies the continuation cloneability rule to the swap: if slot
`s` is cloneable or `y` is flagged cloneable, then `z` must be flagged
cloneable; the displaced binding `x` is flagged under the same condition.
The compiler lowers the atomic step directly to the continuation-calculus
`swap`, which in turn is a whole-tree `take` followed by a whole-tree `give`.
Because both moved trees are single edges, this is a constant number of
pointer operations and does not depend on the size of the containing object.

### Calls and returns

At a call of method `M` with signature `(self : μ_s, p₁ : μ₁, ...,
pₙ : μₙ) : ρ`, optionally with a `[cloneable]` return marker, let `m` be
the method symbol for that `(M, signature)` pair. The compiler gives the
call-frame shape the symbol `m` and produces the equivalent shape

    shape m {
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
the mode declared by the method. A following `jump m.self` annotates the
frame with `m` and dispatches on the receiver's object symbol `C`, selecting
the case `case m.self is C` compiled from object `C`'s implementation of that
signature. The method body may refer to `self`, its parameters, and
`self.name` capture selections with exactly the declared modes. Method
dispatch never clones or replaces the receiver.

On `return e`, the compiler first evaluates `e` to a leaf persistent binding
of the method's return mode `ρ`, then discards or drops every other method
binding, including all loans supported by `ret`. This leaves only `ret` and
the result, so in particular `ret` is a leaf. It then emits
`jump %Return_m.ret`, where `%Return_m` is a compiler-generated shape whose
slots are `ret : mutates` and `result : ρ`, with `result` a cloneable slot
exactly when the method's return declaration is cloneable, using the
realization that names the result `result`. The jump dispatches on the return
continuation's symbol and annotates `ret` with that symbol.

For each call site, the compiler generates a case for this jump. After the
jump, the case executes `borrow borrows+mutates from ret`, obtaining an output
loan `out` to the return continuation that inherits `ret`'s symbol annotation,
and then executes `swap out at retval with result`. Because the annotation is
known, the shape check and swap are statically checked. The swap stores the
result in the caller's `retval` slot and returns the `%Unset` placeholder; the
case drops the placeholder and discards `out`. It then pivots through `ret`
into the return continuation, using a compiler-generated empty shape for the
old method frame, drops the fresh reverse binding, and continues with the call
site's continuation. The continuation's captures and `retval` are now bindings
of the new mutator, and the result has retained its node identity and mode.
The caller's `retval` binding is flagged cloneable exactly when the return
declaration is cloneable, so the method's declared cloneability is available
to the resumed caller context.

The return continuation is always uniquely owned: `ret : mutates` makes it the
target of the only persistent incoming edge by H2, H1 and H3 preclude loans to
it from other nodes, and the leaf rule requires any local loan supported by
`ret` to be discarded before `ret` is used. Creating `out` only after that
cleanup makes it the sole mutable loan to the continuation during the swap.
The dedicated `retval` slot is a persistent leaf and is not the lender of any
continuation capture, so the swap changes no caller capture or loan support.

## Compilation sketch

A straight-line or branching term compiles to a continuation command that
constructs nodes, performs heap operations, and eventually jumps. The
compiler-generated continuations have the following roles:

- **Effect continuation:** after any side-effecting or multi-operand
  subexpression, retain its result and all still-live earlier results, then
  continue with the next operand or instruction. The continuation's shape
  records the exact modes and lender links of those retained bindings.
- **Argument continuation:** after evaluating one argument, save the already
  evaluated receiver and arguments, evaluate the next, and finally construct
  the method frame.
- **Return continuation:** stand for the continuation of a method call. It
  captures the live source bindings at the call site, including the persistent
  trees that support loan slots of the method frame, and carries a persistent
  `retval` slot initially holding an `%Unset` placeholder and marked cloneable
  when the method's return declaration is cloneable. Its symbol selects the
  call-site resumption case for the return jump.
- **Case continuation:** stand for the branches of a `match`, selecting the
  object symbol before any destructive step while preserving the discriminant.
- **Method case:** compiles the body of a declared method into
  `case m.self is C`, where `m` is the method symbol, with `self` and the
  parameters bound by the method signature and capture access lowered to
  ordinary dereferences.
- **Top-level halt continuation:** the final consumer of the program result.

The compilation is structured as follows:

1. Resolve every source mode and lender to a slot of a continuation shape or
   to a binding in the current Δ. A method's `ret` lender resolves to the
   invocation frame's `ret` slot.
2. Give each object declaration `C` its capture shape, each distinct
   `(M, signature)` pair its method symbol and invocation-frame shape (with
   return cloneability included in the signature), and each effectful
   expression the generated continuations needed to evaluate operands left to
   right and retain their intermediate results.
3. Compile object construction as a composite step that moves whole capture
   trees into a fresh node of symbol `C` and discards temporary access loans.
4. Compile `swap e₀ at s with e₁` by evaluating the receiver and replacement
   in that order, checking the resulting leaf bindings, emitting the atomic
   continuation-level `swap`, and continuing with the displaced value.
5. Compile method calls by evaluating receiver and arguments, constructing the
   return continuation with its `retval` placeholder and cloneability, and a
   persistent frame of the selected method symbol, pivoting
   into the frame, disposing the unused reverse binding, and executing
   `jump m.self`. The receiver is retained with its declared mode and is never
   cloned merely for dispatch.
6. Compile `return e` by evaluating `e` to a persistent leaf, cleaning up every
   other method binding, checking the result's cloneability flag when the
   return declaration is cloneable, emitting `jump %Return_m.ret`, and in the
   selected call-site case borrowing `ret` as `borrows+mutates`, swapping the
   result into `retval`, dropping the placeholder and loan, and pivoting into
   the return continuation.
7. Compile `match` by preserving the discriminant, dispatching on its object
   symbol, and lowering each arm's `x.name` access to dereferences of the
   preserved object.
8. Compile `guess x is C; term` to a continuation-level symbol observation on
   `x` and compile `term` with `x` annotated `@ C`.
9. Dispose of the remaining bindings in each command by the continuation
   calculus cleanup procedure before jumping to the next continuation.

## Mode-checking goals

The source-mode checker must establish all of the following:

1. Every mode, lender, and cloneability annotation in an object capture shape,
   method signature, invocation-frame shape, or compiler-generated
   continuation shape agrees with its declaration and satisfies the heap
   lender rules.
2. Every loan capture is supported within its object by its declared lender
   tree. Every loan in a method signature is supported by `ret` or an earlier
   frame slot, and no loan outlives its supporting persistent tree. Every
   method return is persistent and discharges all call-local loans before the
   return jump.
3. Affine bindings are consumed at most once. Copying is permitted only for
   `borrows` and `borrows+shares`, through implicit use-copy or explicit
   `clone` and `share` where required.
4. Object construction moves a disjoint union of whole capture trees. A
   method call requires a known receiver signature and constructs exactly the
   corresponding method-symbol frame with a persistent `ret` slot, `self`,
   and the parameters, together with a return continuation whose persistent
   `retval` slot of the return mode holds an `%Unset` placeholder; a `match`
   binds its discriminant without cloning or moving captures. A swap requires
   a leaf `borrows+mutates` receiver with a known object symbol, a persistent
   leaf slot of that object's capture shape, and a leaf replacement of the
   slot's mode; it consumes the replacement, returns the displaced value, and
   leaves the receiver binding usable. Retaining a shared or borrowed value
   does not require ownership of that value. A return case swaps the
   persistent result only into the return continuation's persistent leaf
   `retval` slot, using a `borrows+mutates` loan derived from `ret` after the
   return jump.
5. Every operation whose heap primitive requires a leaf, mutably-clear target,
   or cloneable value has that requirement checked statically, using known
   symbol shapes where target structure is needed. Only the symbol check in
   a source `guess` and the case lookup at a `match` jump remain run-time
   checks; a failed guess or unmatched object case gets stuck. Accepted
   method calls have a statically selected implementation case. In particular,
   sequencing continuations check every operand result and loan conflict before
   the next side-effect is evaluated. A method's declared return cloneability
   is enforced at its return jump and exposed as the caller's result flag; a
   `shares` return is cloneable automatically.
6. The compiled continuation program is well-moded and preserves the
   continuation invariants, including I1–I3.

## Proof obligations

The compilation correspondence, mode-checker soundness, and allocation and
cleanup safety proofs are given in [`compiler.md`](compiler.md). In summary,
they establish that a well-moded source term and context compile to a
continuation command and Δ preserving object symbols, capture slots, method
symbols and frame shapes, modes, lenders, cloneability flags including declared
method-return cloneability, known-symbol annotations, path hints, and
left-to-right intermediate binding contexts; that every source reduction step
corresponds to permitted continuation steps and preserves the continuation
invariants; and that composite operations, including object construction,
method-frame and return-continuation construction, return swaps, and slot
swaps, cannot fail after their source-side preconditions have been checked. In
particular, a return jump annotates `ret`, the derived output loan inherits
that annotation, and the subsequent swap and pivot need no additional run-time
shape check.

## Open questions

- How should a future type checker resolve a source method name to one of its
  method symbols, and how should it represent method availability and match
  exhaustiveness?
- Which symbol facts should a future type checker infer, so that explicit
  `guess` operations can be eliminated or reduced?
- How should ground values, arithmetic, and payload types be introduced
  without disturbing the explicit mode and lender discipline?
- Can return lowering be simplified further while retaining the same ownership
  and borrowing guarantees?
