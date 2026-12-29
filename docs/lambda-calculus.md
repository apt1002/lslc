# Lightly-Soiled Lambda Calculus

Status: design draft. The source checker, compiler, and correspondence proofs
are in [`compiler.md`](compiler.md). The overall goals are in
[`../README.md`](../README.md), the heap model is in [`heap.md`](heap.md),
recursive clone and drop are in [`clone-drop.md`](clone-drop.md), and the
compilation target is [`continuations.md`](continuations.md). Cloning is not a
built-in operation of this language: it is supplied by ordinary methods or by
a higher level, as a `Clone` trait would be.

## Role

Subroutines are primitive in the lambda calculus. A source program is checked
for mode correctness and then compiled to the continuation calculus. The five
source modes have the same names and meanings as the continuation modes, which
in turn map to the five pointer modes of the heap model. In source syntax the
modes are abbreviated to prefix markers on binders, as described below; the
continuation calculus retains its explicit mode names.

The first version is deliberately small. It defines a call-by-value,
explicitly annotated core with object declarations, object construction,
method calls, case selection, local bindings, and primitive ownership
operations. Slot mutation is an atomic `swap`, so updating a persistent slot
does not require a separate store instruction or a copy of the containing
object. An object declaration packages capture slots with named methods. An
object node's symbol therefore selects both its capture shape and the
implementations of its methods. Method calls compile to persistent invocation
frames and jumps, and returns compile to jumps to an explicit return
continuation.

## Design commitments

1. **No mode or lender inference.** Every source binding, capture slot, method
   receiver, method parameter, and invocation-frame slot states its mode. A
   loan binder also states its lender, except that a method signature always
   borrows from the invocation frame's return continuation and omits the
   `from` clause.
2. **Objects unify data and code.** An object declaration `object C (...)` has
   explicit capture slots and named methods. An object value is a heap node
   whose symbol is `C` and whose slots are its captures.
3. **Methods have no hidden captures.** A method body can use only `self`, its
   declared parameters, local bindings, and capture slots reached as
   `self.name`. A capture slot is not copied into a separate local binding.
4. **Loans are always explicit.** A loan capture is supported by another
   capture in the same object, and every loan in a method signature is
   supported directly by the invocation frame's return-continuation slot.
   Method-call operands are not auto-borrowed: each must already have the
   exact mode declared for the receiver or corresponding parameter, and a
   borrowed receiver is parenthesized as in `(&*x).*M(...)`.
5. **Calls retain identities without copying.** A method call constructs a
   persistent invocation frame whose symbol is the method symbol for the
   selected source method and signature. The frame has a persistent
   slot pointing to the return continuation, followed by slots for `self` and
   the declared parameters. Entering the frame pivots into it and jumps on
   `self`, dispatching on the receiver's object symbol. A shared or borrowed
   receiver keeps its identity and is not copied for dispatch.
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

The five modes are written as prefix markers on binders:

    *x      mutates
    $x      shares
    &x      borrows
    &*x     borrows+mutates
    &$x     borrows+shares

The first two modes are persistent and have no lender. The final three are
loans. When a binder's lender is explicit, it is written after the binder:
`&x from lender`, `&*x from lender`, or `&$x from lender`. In a method
signature, each loan binder must omit the `from lender` clause and instead
borrows from the invocation frame's compiler-generated return-continuation
slot, called `ret` in this document. Thus `&x`, `&*x`, and `&$x` in a method
signature have that single implicit lender. A method signature cannot name a
different lender, such as `self` or another parameter. Elsewhere a loan binder
must name its lender explicitly.

In an object's capture list, a loan's lender must be an earlier capture slot in
the same list, as in `object C (*field; &view from field)`. In a method
signature, the implicit invocation-frame order is `ret`, then `self`, then the
declared parameters, and every loan slot borrows directly from `ret`. Here
`ret` is explanatory notation for the return-continuation slot, not a reserved
source identifier; a local binding may still be named `ret`.

A local binding's lender may be any earlier binding in scope.

A **binding context** maps local names to modes and lenders. It is the source
analogue of the continuation calculus context Δ. A loan binding contributes a
loan in the context; a persistent binding contributes a persistent edge.

### Objects and methods

An object declaration has the form

    object C ( capture-decl; ... ) {
        fn return-prefix M ( self-binder, parameter-decl, ... ) { term }
        ...
    }

Here `C` is an object name, `M` is a method name, and each `capture-decl` and
`parameter-decl` is a binder. The receiver `self` and ordinary parameters are
separated by commas. For example, a schematic declaration is

    object C ( *field; &view from field ) {
        fn *method(&self,
                   *x,
                   &y) { ... }
    }

The capture slots declare the shape of every `C` node. Their modes and lender
links form the node's slot lending forest. Construction and pattern matching
use the object name `C` as a data tag, while methods use the capture slots
through `self`.

Each method declaration has an explicit receiver `self`, explicit parameters,
and a persistent return marker on its name: `fn *M` returns a `mutates` value
and `fn $M` returns a `shares` value. Loans acquired during a call are
discharged before the call returns, so a loan cannot be a result. The return
mode is the mode of the value placed in the return continuation's `retval`
slot. A method body does not have a separate capture list: its free data must
come from `self`, its parameters, or local bindings, and the captures of
`self` are accessed as `self.name`.

The compiler assigns a distinct **method symbol** to every distinct
`(M, signature)` pair, where `M` is a source method name and the signature is
the ordered list of modes for `self` and the parameters, together with the
return mode. Every loan in a method signature borrows from the same `ret`
slot, so no lender position needs to appear in the signature. Different
objects may therefore reuse the same source method name with different
signatures; their invocation frames use different method symbols. An object
still declares at most one method with a given source name. Parameter names
are local to each method body; the compiler maps them onto canonical
invocation-frame slots.

The compiler must select a method symbol before constructing an invocation
frame. Without a type checker, the current receiver must carry a known object
symbol, established by construction, case dispatch, or an explicit `guess`
(and preserved by operations that copy a known value); this determines the
applicable declaration and method symbol. If `m` is the selected method
symbol for object `C`'s declaration of `M`, compilation generates the dispatch
case `case m.self is C`. The compiler rejects a call whose receiver symbol
does not declare `M`, so every accepted method call has a matching case; a
missing case at a jump can arise only from a non-exhaustive `match`. Removing
lender positions from signatures makes an invocation-frame shape depend only
on the ordered modes of `self` and the arguments and the return mode. The
return mode is also stated explicitly at each call site. The current checker
still consults the receiver symbol to find the declaration, verify the stated
return mode, and choose `m`; dynamic dispatch will remove that requirement.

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

    method-decl ::= fn return-prefix M ( self-binder ,
                                       parameter-decl , ... ) { term }

    term ::= let binder = expr ; term
           | drop expr ; term
           | return expr
           | match expr as x { arm; ... }
           | guess x is C ; term
           | expr

    arm ::= C -> term

    expr ::= x
           | C ( expr , ... , expr )
           | expr . return-prefix M ( expr , ... , expr )
           | expr . s
           | fix expr
           | $expr
           | &expr | &*expr | &$expr
           | swap expr at s with expr
           | ( expr )

In the grammar, `C` ranges over object names, `M` over method names, `s` over
capture-slot names, and `x` over source names. A `capture-decl`,
`parameter-decl`, or `self-binder` is a binder. A `binder` has one of the five
prefix forms above; a loan binder outside a method signature also includes its
`from lender` clause. A method signature's receiver and parameter binders omit
`from lender`, while its `return-prefix` is `*` or `$`. Capture declarations
are separated by semicolons and method parameters by commas. A method call is
receiver-first and repeats the selected method's return prefix after the dot:
`receiver.*M(arg₁, ..., argₙ)` returns a `mutates` value, while
`receiver.$M(arg₁, ..., argₙ)` returns a `shares` value. The return prefix
must agree with the selected method declaration. A slot selection `object.s`
borrows from the receiver as required by the heap rules and dereferences its
capture slot `s`. Thus inside a method body a capture is accessed as
`self.name`, and inside a `match` arm the selected object's captures are
accessed as `x.name`, where `x` is the arm's fresh discriminant binder.

Every method-call operand must already have the exact mode declared for the
receiver or the corresponding parameter; no implicit borrow is inserted. A
persistent value passed to a loan parameter is therefore wrapped in an explicit
loan form, as in `b.*M(&x)`. Because a prefix loan form extends over a following
postfix expression, a borrowed receiver is parenthesized: `(&*x).*M()` borrows
`x` before making the call, rather than borrowing the call's result. The
grouping form `( expr )` otherwise has no effect on mode, identity, or heap
state.

The source has no separate `copy` form. A use of an affine binding moves it
and removes every source alias. A use of a `borrows` or `borrows+shares` loan
in a position that consumes its value is lowered to a `copy` and returns the
fresh co-borrower; the original source binding remains in scope. Thus explicit
`$q` acts on a copy of a copyable loan `q`, leaving `q` available.
`drop expr; term` is a term, not a value-producing expression. It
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
- A method call `expr.*M(expr, ...)` or `expr.$M(expr, ...)` states its
  persistent return mode. It must match the selected method declaration, and
  every operand must have exactly the mode declared for the receiver or its
  corresponding parameter. It uses the receiver's known object symbol to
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
  `x`'s identity, mode, and lender; if the symbol is `C`, the checker knows it
  throughout `term`, and otherwise execution gets stuck. It
  supplies symbol knowledge for capture access, `swap`, and method calls when
  construction or case dispatch has not done so.
- `drop`, `fix`, and `$` expose the corresponding heap ownership changes;
  `drop` is a sequencing term rather than a value-producing expression.
- `&`, `&*`, and `&$` introduce explicit loans of the corresponding modes.
- `swap e at s with e′` replaces a persistent capture slot of the object
  selected by `e` with the persistent value supplied by `e′`, and returns the
  displaced value. The receiver must be a leaf `borrows+mutates` binding and
  the replacement a leaf persistent binding of the slot's mode; the receiver
  and its captures are not copied.
- `return` sends a persistent result to the current return continuation after
  all call-local loans have been discharged.

The call result is the call-site continuation's `retval` binding. It has the
declared return mode, but no symbol annotation: the swap into
`retval` does not preserve the returned node's symbol as static metadata. A
caller that needs the result's symbol must therefore use `guess` or `match`
before capture access, `swap`, or a further method call.

`drop`, `fix`, `$`, the loan prefixes, and `swap` are primitive operations in
this core. `drop` could later move into a library built from lower-level
operations.
There is no built-in `clone` operation: a program may define an ordinary method
named `clone`, and a higher-level language may enforce a uniform `Clone` trait
above this calculus. The intended way to invoke such a trait method when the
receiver's symbol is not statically known is indirect dispatch; the current
checker still requires a known receiver symbol for method calls.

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
forest realizes that capture shape. Capture slots use the modes and lender
links of the continuation calculus.

Every distinct `(M, signature)` pair determines one method symbol and one
invocation-frame shape. Its slots, in order, are `ret`, `self`, and the
declared parameters. Persistent slots use their declared modes, and every loan
slot borrows directly from `ret`. A method frame's symbol is that method
symbol. The compiler generates one implementation case `case m.self is C` for
each object `C` declaring a method with that signature, where `m` is the
method symbol.

The return continuation pointed to by `ret` is a compiler-generated node. Its
shape appends a persistent leaf slot `retval` of the method's return mode,
to captures for the live source bindings at the call site and the persistent
trees needed to support loan slots of the invocation frame. The call site
initialises `retval` with a fresh nullary `%Unset` placeholder, changed with
`fix` first when the return mode is `shares`; source code never observes the
placeholder. Each call-site continuation receives its own symbol,
consistent with its shape and resumption code, so a method's return jump can
select the compiled continuation case. This is what makes a method-signature
parameter such as `&*self` well formed: its lender is `ret`, and
the supporting persistent path starts at `ret` and continues inside the
return continuation to the receiver's persistent tree.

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
the continuation invariants. The source language does not expose the active
mutator as a first-class value.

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

For a method call `e₀.*M(e₁, ..., eₙ)` or `e₀.$M(e₁, ..., eₙ)`, the compiler
selects the method symbol from the receiver's known object symbol and verifies
that the call's return prefix matches the selected declaration. Evaluation then
proceeds receiver `e₀` first, followed by the arguments `e₁, ..., eₙ` from left
to right, preserving the bindings needed for the call. The receiver must have
exactly the declared `self` mode, and each argument must have exactly its
declared parameter mode; no automatic loan is inserted. Generated intermediate
continuations retain the receiver and every already evaluated argument with
their exact modes and lending relations. A later argument that conflicts with
one of those retained values is rejected while that intermediate continuation
is checked. Only after all operands have succeeded does the compiler build the
return continuation and persistent method frame, pivot into the frame, and
dispatch with a jump. No temporary binding is silently duplicated or copied for
dispatch.

For `match e as x`, evaluate `e` once and bind `x` to the resulting object
without changing its mode or identity. Inspect the object symbol and enter
the matching arm. The arm accesses capture slots through `x.name`; it does
not copy the object or move its captures into separate binders.

For `guess x is C; term`, the compiler emits a symbol observation on the
existing binding `x`, whose symbol is not already known; it creates no edge
and changes no mode, lender, or identity. On success, the rest of the term is
checked with `x` known to have symbol `C`; failure gets stuck.

### Slot swaps

Source-level mutation is performed only through a `borrows+mutates` loan. A
`mutates` binding can be lent in that mode with the explicit `&*` form,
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

The compiler lowers the atomic step directly to the continuation-calculus
`swap`, which in turn is a whole-tree `take` followed by a whole-tree `give`.
Because both moved trees are single edges, this is a constant number of
pointer operations and does not depend on the size of the containing object.

### Calls and returns

At a call of method `M` with receiver mode `μ_s`, parameter modes `μ₁`, ...,
`μₙ`, and return mode `ρ`, let `m` be the method symbol for that
`(M, signature)` pair. The compiler gives the call-frame shape the symbol `m`
and gives its first slot the prefix form `*ret`, pointing persistently to the
compiler-generated return continuation. The remaining slots are the method
parameters, including `self`, written with their declared mode prefixes and
with `from ret` on every loan slot. No slot borrows from `self`, another
parameter, or a slot inside a parameter's tree. Across a method signature, a
loan binder is written without a `from` clause and borrows from `ret`; the
compiler records that lender in the invocation shape. A loan slot whose mode
is `borrows+mutates` is affine.

Before the pivot, the source-level call must supply a receiver and arguments
with exactly the modes recorded for `self` and the parameters. Persistent slots
therefore receive persistent bindings directly. A loan slot receives an
existing loan binding or an explicit `&`, `&*`, or `&$` expression, as in
`b.*M(&x)` or `(&*x).*M()`; no call operand is automatically borrowed. The
operand's target becomes the target of the frame loan, and its supporting
persistent tree is captured in the return continuation. In particular, a
receiver borrowed as `self` remains the same node whose supporting persistent
tree is captured by the return continuation; it is not copied. Call setup
rebuilds each frame loan by borrowing `ret` and dereferencing the corresponding
captured support slot. Because `ret` can be borrowed mutably only once, a call
cannot construct more than one loan slot when any one of them is
`borrows+mutates`.

The compiler pivots explicitly into the invocation frame and drops the unused
reverse binding. Its slots become the new bindings `ret`, `self`, and the
parameters, while the target of `self` remains the receiver object with exactly
the mode declared by the method. A following `jump m.self` annotates the
frame with `m` and dispatches on the receiver's object symbol `C`, selecting
the case `case m.self is C` compiled from object `C`'s implementation of that
signature. The method body may refer to `self`, its parameters, and
`self.name` capture selections with exactly the declared modes. Method
dispatch never copies or replaces the receiver.

On `return e`, the compiler first evaluates `e` to a leaf persistent binding
of the method's return mode `ρ`, then discards or drops every other method
binding, including all loans supported by `ret`. This leaves only `ret` and
the result, so in particular `ret` is a leaf. It then emits
`jump %Return_m.ret`, where `%Return_m` is a compiler-generated shape whose
first slot is `*ret` and whose second slot is `result` with mode `ρ`, using
the realization that names the result `result`. The jump dispatches on the
return continuation's symbol and annotates `ret` with that symbol.

For each call site, the compiler generates a case for this jump. After the
jump, the case executes `let out = &*ret`, obtaining an output loan `out` to
the return continuation that inherits `ret`'s symbol annotation, and then
executes `swap out at retval with result`. Because the annotation is known,
the shape check and swap are statically checked. The swap stores the
result in the caller's `retval` slot and returns the `%Unset` placeholder; the
case drops the placeholder and discards `out`. It then pivots through `ret`
into the return continuation, using a compiler-generated empty shape for the
old method frame, drops the fresh reverse binding, and continues with the call
site's continuation. The continuation's captures and `retval` are now bindings
of the new mutator, and the result has retained its node identity and mode.

The return continuation is always uniquely owned: `*ret` makes it the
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
  `retval` slot initially holding an `%Unset` placeholder. Its symbol selects
  the call-site resumption case for the return jump.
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
   `(M, signature)` pair its method symbol and invocation-frame shape, and each
   effectful expression the generated continuations needed to evaluate
   operands left to right and retain their intermediate results.
3. Compile object construction as a composite step that moves whole capture
   trees into a fresh node of symbol `C` and discards temporary access loans.
4. Compile `swap e₀ at s with e₁` by evaluating the receiver and replacement
   in that order, checking the resulting leaf bindings, emitting the atomic
   continuation-level `swap`, and continuing with the displaced value.
5. Compile method calls by evaluating receiver and arguments, constructing the
   return continuation with its `retval` placeholder, and a persistent frame
   of the selected method symbol, pivoting
   into the frame, disposing the unused reverse binding, and executing
   `jump m.self`. The receiver is retained with its declared mode and is never
   copied merely for dispatch.
6. Compile `return e` by evaluating `e` to a persistent leaf, cleaning up every
   other method binding, emitting `jump %Return_m.ret`, and in the selected
   call-site case borrowing `ret` as `borrows+mutates`, swapping the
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

1. Every mode and lender annotation in an object capture shape, method
   signature, invocation-frame shape, or compiler-generated continuation
   shape agrees with its declaration and satisfies the heap lender rules.
2. Every loan capture is supported within its object by its declared lender
   tree. Every loan in a method signature is supported directly by `ret`, and
   no loan outlives its supporting persistent tree. Every method return is
   persistent and discharges all call-local loans before the return jump.
3. Affine bindings are consumed at most once. Copying is permitted only for
   `borrows` and `borrows+shares`, through implicit use-copy or explicit
   `$` where required.
4. Object construction moves a disjoint union of whole capture trees. A
   method call requires a known receiver symbol, a return prefix matching the
   selected declaration, and operands with exactly the modes of their
   invocation-frame slots, with no implicit borrowing. It constructs exactly
   the corresponding method-symbol frame with a persistent `ret` slot, `self`,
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
5. Every operation whose heap primitive requires a leaf or mutably-clear target
   has that requirement checked statically, using known symbol shapes where
   target structure is needed. Only the symbol check in a source `guess` and
   the case lookup at a `match` jump remain run-time checks; a failed guess or
   unmatched object case gets stuck. Accepted method calls have a statically
   selected implementation case. In particular, sequencing continuations check
   every operand result and loan conflict before the next side-effect is
   evaluated.
6. The compiled continuation program is well-moded and preserves the
   continuation invariants.

## Proof obligations

The compilation correspondence, mode-checker soundness, and allocation and
cleanup safety proofs are given in [`compiler.md`](compiler.md). In summary,
they establish that a well-moded source term and context compile to a
continuation command and Δ preserving object symbols, capture slots, method
symbols and frame shapes, modes, lenders, known-symbol annotations, path
hints, and left-to-right intermediate binding contexts; that every source
reduction step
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
- Now that method-signature loans all borrow from `ret` and each call states
  its return mode and exact operand modes explicitly, what is the smallest
  continuation-level dispatch protocol that selects a method implementation
  from the receiver's run-time symbol without requiring that symbol
  statically at the source call?
- Which symbol facts should a future type checker infer, so that explicit
  `guess` operations can be eliminated or reduced?
- How should ground values, arithmetic, and payload types be introduced
  without disturbing the explicit mode and lender discipline?
- Can return lowering be simplified further while retaining the same ownership
  and borrowing guarantees?
