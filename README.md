# Lightly-Soiled Lambda Calculus

I'd like to add a borrow-checker to my programming language `Welly`. Having seen Rust's borrow-checker, I now feel this is a feature I don't want to live without.

I don't want to imitate Rust's borrow checker exactly. The most important feature is the "shared NAND mutable" (hereafter "shnam") property: values can be shared or they can be mutated but never both at the same time. The shnam property implies that there are no pointer cycles, which is also a desirable property.

To avoid the complexity of a realistic programming language, I would like to develop the borrow-checker for a toy language which I will call the Lightly-Soiled Lambda Calculus. My intention is that a real shnam programming language can claim to have a borrow-checker "like LSLC", and that will be good enough as an informal specification of that aspect of the language.

I have written a [blog post](https://www.minworks.co.uk/blog/shnam/index.html) about shnam languages, which includes some motivation, some general ideas, some notation, and some examples of existing shnam languages. In the terminology of that post LSLC explores the "five modes" statically-checked design, with the restriction that the lifetime of a loan is always a function call. The ideas in the blog post might be a little confused in places; the goal of this project is to weed out the mistakes and build a sound theoretical foundation.


## Strategy

I'd like to make a mathematical model of heap blocks connected by pointers. It is a directed acyclic graph. A subset of the nodes are "mutators", representing execution threads. Mutators have no incoming pointers. Other nodes with no incoming pointers are garbage collected using reference counting. The edges each have one of five labels: "mutates", "shares", "borrows", "borrows+mutates" or "borrows+shares". Nodes have boolean properties "clone", "drop" and "share". The shnam property, the reference counting discipline, the borrowing discipline, and limits on what the mutators can do, are defined in terms of this heap model. I'd like to prove that the properties are preserved during execution.

I'd like the next level up is a continuation calculus. Closures are primitive in this language. It is capable of representing the subroutine return stack, function closures, coroutines, generators, and similar. The operational semantics of the continutation calculus is defined as a machine satisfying the axioms of the heap model. Features not expressible in the continuation calculus are written directly in the heap model, and exposed as built-in primitives. The continuation calculus annotates values with shnam modes corresponding to the five pointer types of the heap model. Mode checking rules ensure the calculus respects the limits on what mutators can do in the heap model.

And finally, the highest level of interest is the Lightly Soiled Lambda calculus. Subroutines are primitive in this language. It compiles to the continuation calculus. Features not expressible in the lambda calculus itself are written directly in the continuation calculus, and exposed to the lambda calculus as built-in primitives. The lambda calculus annotates values with shnam modes, which map onto the corresponding modes of the continuation calculus. Mode checking ensures that compiled lambda calculus programs pass the mode checking rules of the continuation calculus.


## Deliverables

Define the heap model, its mode checking rules, its invariants, and its execution semantics. Prove that execution preserves the invariants.

Define the continuation calculus, its mode checking rules, and its execution semantics. Prove that it obeys the mode checking rules of the heap model.

Define the lambda calculus, its mode checking rules, and its execution semantics. Prove that it obeys the mode checking rules of the continuation calculus.

Explore high-level language features such as structs, algebraic types, funcitons, objects, coroutines, generators, threads, synchronisation primitives, and panicking. For each one, encode it at an appropriate level, and work out how to expose it as a built-in primitive at the higher levels. Work out how these features interact with mode checking.
