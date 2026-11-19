# Lightly-Soiled Lambda Calculus

The goal of this project is to develop the type theory of a toy language in which values can be shared or mutated but never both at the same time. I coin the adjective "shnam" to abbreviate this property; it is an abbreviation of "shared NAND mutable". The toy language is called the Lightly-Soiled Lambda Calculus (LSLC).


## Overview

LSLC illustrates one aspect of a programming language, with unnecessary features suppressed. My intention is that a real shnam programming language can claim to have a borrow-checker "like LSLC", and that will be good enough to roughly specify that aspect of the language.

I have written a [blog post](https://www.minworks.co.uk/blog/shnam/index.html) about shnam languages, which includes some motivation, some general ideas, some notation, and some examples of existing shnam languages. In the terminology of that post LSLC explores the "three modes" statically-checked design, with the  restriction that the lifetime of a loan is always a function call. The ideas in the blog post might be a little confused in places; the goal of this project is to weed out the mistakes and build a sound theoretical foundation.

### Comparison to Rust

The archetypical shnam language is [Rust](https://rust-lang.org/). Besides being a toy language that omits unnecessary features, LSLC has three pertinent differences from Rust:

- LSLC has no mutable loans. Where a Rust function would take parameter that is a mutable loan, the LSLC function takes an owned value and returns it. In Rust there is an understanding that a mutable loan will not move in memory during its lifetime; in LSLC there is no such guarantee (or concept).

- LSLC builds reference-counting into the language as a mode, whereas Rust's `Rc<T>` is a type defined in the standard library. In particular, LSLC does not distinguish `&T` from `&Rc<T>`, nor `Rc<T>` from `Rc<Rc<T>>`, as Rust does.

- LSLC has no lifetimes. The lifetime of a loan is always a function call. Where a Rust function would return a loan, an LSLC function must pass it to a callback.


## Deliverables

Define the syntax of LSLC.

Define a by-value operational semantics. Use an eager evaluation order (i.e. the arguments to a function call are evaluated before they are passed to the function). It is a textbook result that the evaluation order does not change the result, but we define one anyway. Recapitulating the textbook is not our goal.

Define a by-reference operational semantics that represents the execution of a program by a sequence of mutations of a heap. Prove that it computes the same result as the by-value semantics. Prove that garbage collection is sound.

Add reference counts to the heap. Prove that garbage collection using reference counting is sound and complete. This might involve finding sufficent and necessary conditions that must be obeyed by built-in functions and functions represented by free variables.

Split each reference count into a share count and a borrow count. Prove that the share count plus the borrow count equals the reference count. Prove that the share count never reaches zero while the borrow count is non-zero. This shows that the borrow count is superfluous, i.e. that only shares need to be counted.

TODO

## Notation

Where possible we use notation that is familiar from the Simply-Typed Lambda Calculus (STLC). We use lambda to define a function. `x`, `y`, `z` range over names and `t`, `u`, `v` range over types.

Often in Lambda Calculus a function of multiple arguments is written as a function of one argument that returns another a function: a technique known as [Currying](https://en.wikipedia.org/wiki/Currying). Currying does not always work in LSLC. We therefore define functions to take multiple (zero or more) arguments. We use tuple notation `(_, ...)` to group the arguments in function definitions and function calls; the brackets are compulsory. There is plenty of precedent for this notation.

The novelties follow.

### Modes

In STLC, the notation `x: t` is used to mean a name `x` with static type `t`. This notation is used for the binding occurence of `x` in a lambda expression. It is also used in a typing environment to describe the free name `x`.

In LSLC, we have to add a mode `m` in both contexts. We use the notation `m x: t`.

There are three possible modes:

- `*`, pronounced "owned". This indicates that `x` refers to a value that is known to have a reference count of exactly one, and which can therefore be mutated.

- `$`, pronounced "shared". This indicates that `x` refers to a value that will never again be mutated, and which might therefore have a reference count larger than one.

- `&`, pronounced "loaned". This indicates that the reference `x` must not outlive the current function, so that the caller can then resume using the value with its original mode.

TODO
