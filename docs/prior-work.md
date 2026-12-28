# Prior Work

## Scope

This survey places LSLC among research on ownership, borrowing, aliasing,
memory management, and higher-order control. It is representative rather than
exhaustive: its purpose is to identify the closest precedents and to separate
ideas that LSLC shares from the particular combination it explores.

The comparison uses six questions:

- How are mutable access and aliasing kept apart?
- Are loans represented as types, capabilities, permissions, regions, or
  graph edges?
- Is ownership counted, region-managed, or enforced linearly?
- May the heap contain cycles, and how is storage reclaimed?
- How are loans and ownership transferred through higher-order control?
- Which static checks are proved sound against an executable semantics?

The report uses LSLC terminology, notably **loan**, **lender**,
**borrower**, **lending forest**, and **mutator**. Words such as “borrow”
are retained where they occur in titles or in terminology used by cited
work.

## The design space occupied by LSLC

LSLC starts from the shared-NAND-mutable (shnam) discipline: a value may be
shared or mutated, but not both at the same time. At the heap level it goes
further than a conventional ownership type system:

- Edges, rather than targets, carry one of five modes: `mutates`, `shares`,
  `borrows`, `borrows+mutates`, and `borrows+shares`.
- Only persistent edges (`mutates` and `shares`) contribute to the reference
  count. Loans do not.
- Each node has a lending forest over its outgoing edge identities. Persistent
  edges are roots; loans are children of the edges that lend to them.
- H1 forbids cycles and rules out garbage. H2–H5 constrain unique mutation,
  loan support, overlapping mutable access, and leaf support.
- Whole-tree `give`, `take`, and `swap` move persistent subtrees through
  loans, while `pivot` transfers the active mutator and `jump` dispatches on a
  selector slot.

The continuation calculus is defined as a machine over this heap model, and
an object-and-method lambda calculus is being built above it. The current
proof development centres on the continuation level: a static loan checker is
proved to preserve H1–H5 and to avoid failed primitive preconditions on every
checked step. Wrong symbol guesses and unmatched jumps remain runtime
failures; a future type checker may remove them. The source lambda calculus is
still at the design stage.

The result is an unusual combination of static ownership and loan discipline,
reference-counted graph storage, and an executable continuation representation
in which control frames are heap nodes.

## Rust and its formal models

Rust is the most direct practical comparison. Safe Rust distinguishes owned
values, shared references `&T`, exclusive references `&mut T`, and smart
pointers such as `Box<T>` and `Rc<T>`. A shared reference can clone an `Rc`;
an exclusive reference can mutate or be reborrowed. These correspond
conceptually to LSLC's persistent and loan modes, but the correspondence is
not exact. Rust reasons about lifetimes, borrow regions, and places, while
LSLC reasons about edge identities, lenders, and per-node lending forests.
Reference-counted Rust permits cycles and leaks; LSLC's H1 forbids cycles and
guarantees that every non-mutator has positive reference count. Rust's safe
interior mutability also permits mutation through shared ownership at run
time, which is outside the basic shnam discipline. LSLC instead gives
`borrows+shares` the specific authority to increase a persistent count, and
`borrows+mutates` the obligation to return exclusive access.

### Static semantics and borrow checkers

- **RustBelt** (Jung et al., 2017) gives a foundational semantic account of
  Rust's ownership and borrowing in Iris, including a lifetime logic and
  reasoning about unsafe code and interior mutability. Its proof architecture
  is a useful model for justifying LSLC's lower-level invariants, but its
  lifetime-logic model is not a per-node lending forest.
- **Oxide** (Weiss et al., 2019) formalises a core of Rust's ownership,
  borrowing, and lifetimes. **Pearce** (2021) gives a lightweight formal
  account of lifetimes and borrowing. Both investigate Rust's static language
  more directly than LSLC's five edge labels and reference-counted heap.
- **Place Capability Graphs** (Grannan et al., 2025) reify the results of
  Rust's borrow checker as a graph over places and lifetime projections, with
  read, write, and exclusive capabilities and edges that record borrow flow.
  This is the closest graph-shaped static model of Rust in the survey. It
  captures compiler-derived borrow extents and capability flow, whereas LSLC
  defines its own lending forest between explicit heap-edge identities and
  uses it as an invariant of the heap model.
- **Borrow Calculus** (Ho, Boisseau, and Fromherz, 2026) is especially close
  to LSLC's reason for `borrows+mutates`. A mutable loan has a current type
  and a promised type, expressing what the borrower must hand back when the
  loan ends. Its loans are first-class types, and soundness is mechanised in
  Lean. This is a strong precedent for repayment obligations, including
  obligations about the shape of the returned value; mutable slices will also
  need explicit length and place information in LSLC. It is a flow-sensitive
  type system for a Rust-inspired core rather than a reference-counted graph
  with five edge labels, lending forests, and continuation frames.
- **LLBC and symbolic borrow checking** (Ho, Fromherz, and Protzenko, 2024)
  abstract Rust execution into a borrow-centric model and prove that symbolic
  checking is sound with respect to a low-level pointer semantics. The proof
  goal resembles LSLC's checked-continuation soundness theorem, though the
  representations and language features differ.

### Operational aliasing models

**Stacked Borrows** (Jung et al., 2019) and **Tree Borrows** (Villani et al.,
2025) are operational models of Rust pointer provenance, reborrowing, and
aliasing, intended to specify what compiler optimisations may rely on,
especially around unsafe code. They are not static borrow checkers.

Both share LSLC's intuition that provenance and reborrowing benefit from a
nested structure, and Tree Borrows in particular organises permissions as a
tree. The important distinction is scope and purpose: Stacked Borrows and
Tree Borrows attach permission structures to allocations dynamically to
validate individual memory operations, whereas LSLC attaches a lending forest
to each node's outgoing edge identities and makes loan safety a static
invariant of a checked continuation machine. LSLC also has persistent
reference-counted ownership in the same structure, which the Rust aliasing
models do not.

## Capabilities, uniqueness, and regions

Capability systems provide an older and broader family of precedents for
controlling aliasing and mutation.

- **Pony's deny capabilities** (Clebsch et al., 2015) use `iso`, `trn`, `val`,
  `ref`, `box`, and `tag` to specify what an alias denies to other aliases.
  The transition capability `trn` is a notable conceptual relative of moving
  from mutable to shared access. Pony's capabilities describe properties of
  references in an actor language; they are not edge-local lenders with a
  per-node forest, and `ref` permits local mutable aliases that LSLC's single
  mutator discipline does not.
- **Haller and Odersky** (2010) combine uniqueness and borrowing in an
  object-oriented calculus using capability-style typing. **Cyclone** (Jim et
  al., 2002; Hicks et al., 2004) applies regions, unique pointers, and
  borrowed access to safe manual memory management in a C dialect. These
  systems establish the combination of uniqueness, temporary access, and
  region-like lifetimes, but do not model reference-counted sharing or
  whole-tree transfers between explicit lender and loan edges.
- **Clean's uniqueness typing** (Barendsen and Smetsers, 1996) supports safe
  in-place updates in a functional graph-rewriting setting. Uniqueness alone
  does not provide LSLC's nested loan modes, shared persistent ownership, or
  a continuation-level checker.
- **Ownership types** (Clarke, Potter, and Noble, 1998) protect object-graph
  encapsulation rather than temporary mutation rights. They are ancestors of
  ownership-based separation, not direct models of loan repayment.
- **Verona** (Arvidsson et al., 2023) organises objects into isolated regions
  managed by reference capabilities, with a single active “window of
  mutability” that moves explicitly between regions. The explicit movement
  of mutability resembles LSLC's `pivot`, but at the scale of regions and
  concurrent threads. Verona's main focus is predictable, local per-region
  memory management and race freedom, not a compiler target built from
  continuation frames and per-node lending forests.
- **Data Race Freedom à la Mode** (Georges et al., 2025) develops multi-axis
  modes for locality, uniqueness, affinity, contention, and portability in an
  OCaml 5 setting. This is relevant when LSLC considers several active
  mutators, because a single lending-forest order may no longer be the whole
  story for concurrent access. LSLC currently has one active mutator.

## Alias permissions and memory management

The following systems are less direct competitors than sources for particular
parts of LSLC's design.

- **Alias Types** (Smith, Walker, and Morrisett, 2000) and **typed memory
  management via static capabilities** (Walker, Crary, and Morrisett, 2000)
  track aliases and capabilities for safe memory management. LSLC's modes
  make the persistent-versus-loan distinction and the authority to create a
  persistent share explicit in each edge label.
- **Region-based memory management** (Tofte and Talpin, 1997) assigns
  lifetimes to regions and reclaims storage in bulk. LSLC instead counts
  incoming persistent edges and forbids cycles, so no cycle collector or
  bulk region deallocation is needed. H1 is doing work that regions or
  tracing usually do.
- **Fractional permissions** (Bornat et al., 2005) and **Mezzo** (Pottier and
  Protzenko, 2013) split, combine, and account for read and write permissions.
  LSLC's leaf rule and H5 play a comparable conceptual role: a supporting
  persistent edge cannot be changed while a loan depends on it. LSLC's
  structure is a forest of individual edges rather than a permission algebra,
  and the persistent count is ordinary reference counting rather than a
  fractional share.
- **Perceus** (Reinking et al., 2021) compiles precise reference-count
  insertion and elision with allocation reuse, without borrowing. It is a
  useful contrast for LSLC's simpler rule that only persistent incoming edges
  are counted. Perceus does not need LSLC's lending forest because it does
  not express temporary exclusive access to an aliased location. Cyclic data
  would also require separate treatment there, while LSLC excludes it by H1.
- **Morphic's borrow inference** (Brandon et al., 2026) infers borrows with
  lifetimes automatically for a pure language and inserts reference-count
  operations when inference cannot avoid them, supporting shared loans but
  not mutable loans. LSLC deliberately makes modes and lenders explicit.
  Morphic is therefore a good reference for a later inference layer, but not
  for the core mode-checking rules.

## Modern ownership languages

Several contemporary languages explore adjacent design points.

- **Hylo** (Racordon and Abrahams, 2023) combines mutable value semantics
  with a compile-time borrow checker based on compiler analysis of value
  access. Its emphasis on in-place mutation without explicit heap ownership
  modes differs from LSLC's graph and continuation model.
- **Mojo** (Utting, 2026) has a flow-sensitive ownership checker with
  argument conventions, first-class origins, and as-soon-as-possible
  destruction; its soundness is proved in Isabelle/HOL against an executable
  semantics. This is one of the closest recent formal ownership-checker
  developments to LSLC's aim of proving that checked programs avoid
  ownership faults. Mojo tracks origins and borrow invalidation rather than
  LSLC's five edge modes, per-node lending forests, and continuation target.
- **Austral** (Borretti, 2023) is a practical linear-type language with an
  explicit, deliberately simple borrow checker. **Val** (WG21, 2022) proposes
  value semantics with exclusive `inout` access. They illustrate the broader
  value-semantics branch of ownership design, but neither provides a
  reference-counted edge forest or a formal continuation calculus comparable
  to LSLC's current development.

## Higher-order control, closures, and effects

LSLC's continuation calculus makes the control mechanism explicit: control
frames are heap nodes, a `pivot` changes which node is the mutator, and a
`jump` dispatches on a slot. Several lines of work address the same broad
problem of preserving ownership and borrowing across functions, closures, and
continuations.

### Continuation-style verification

**Aeneas** (Ho and Protzenko, 2022) translates Rust programs from LLBC into
functional models using backward functions, a continuation-style encoding of
mutable state updates and returns. The later symbolic semantics of LLBC (Ho,
Fromherz, and Protzenko, 2024) acts as a sound borrow checker for that model.
LSLC shares the use of a continuation-like representation and a symbolic
checking argument, but its continuation calculus is an executable heap machine
with symbols, shapes, pivots, jumps, and lending forests, not a verification
translation into pure functions.

### Semantic borrowing in higher-order calculi

**BoCa** and **BoLo** (Wagner et al., 2025) start from a linear lambda
calculus with safe manual memory management and add immutable loans, lexical
lifetimes, reborrowing, and mutable loans. Borrow Logic is a separation logic
for borrowing, and the semantic model establishes soundness, termination, and
freedom from leaks. This is the closest type-theoretic treatment of mutable
loans in a higher-order setting in the survey. LSLC differs in its five
persistent/loan edge labels, reference-counted sharing, per-node lending
forests, and explicit continuation target.

### Reachability, flow-sensitive effects, and handlers

**Reachability types** (Bao et al., 2021) track which resources a value can
reach, giving a uniform account of aliasing and separation in higher-order
programs. **Complete the Cycle** (Deng et al., 2025a) extends reachability
types to expressive cyclic references, which is a direct contrast with LSLC's
shnam prohibition on cycles. The comparison is useful: LSLC deliberately
gives up cyclic heaps in exchange for acyclic reference counting and the
simple H1 invariants.

**Capture Now, Consume Later** (Deng et al., 2025b) adds flow-sensitive
use-and-kill effects to reachability types. It tracks ownership transfer
through closures and includes use-once continuations, with key results
mechanised in Rocq. This is a strong precedent for the higher-order control
patterns LSLC wants to support. LSLC represents the frames explicitly as heap
nodes and requires captured loans to be supported inside the containing
object; the flow-sensitive effect system records latent resource use in
function types.

**OBEff** (Chen, Tanabe, and Sekiyama, 2026) integrates Rust-style ownership
and borrowing with algebraic effect handlers, whose captured continuations
may be multi-shot. It introduces region-local framing so that captured
continuations restore the heap state expected by their regions. OBEff is
particularly relevant to LSLC's planned coroutines and generators and to
`pivot`, but it currently supplies operational semantics and no type system or
soundness proof. LSLC's continuation checker is further developed, while
OBEff directly addresses effect handlers and multi-shot resumptions that LSLC
has not yet added.

## Comparison table

| Aspect | Closest relatives | LSLC's distinctive treatment |
|:--|:--|:--|
| Modes | Rust, Pony, Borrow Calculus | Five labels; explicit authorities |
| Loan support | Stacked/Tree Borrows, PCG | Per-node edge-identity forest |
| Storage | Perceus, Verona, regions | Persistent-edge RC; acyclic heap |
| Control | Aeneas, OBEff, effects | Mutator nodes; `pivot`; `jump` |
| Soundness | RustBelt, Mojo, BoCa | Checked steps preserve H1–H5 |

This table compresses the comparison; the prose above is the more important
qualification. In particular, the modes, graph-shaped borrow models, semantic
proofs, and continuation encodings each have substantial prior art. LSLC's
distinctive contribution is not any one of those ideas by itself.

## Distinctive combination

On the evidence surveyed, LSLC's plausible novelty lies in combining all of
the following in one formal system:

1. five named edge modes, including separate `borrows+mutates` and
   `borrows+shares` loans whose authority depends on the whole path;
2. edge identities and per-node lending forests with persistent roots,
   lender/borrower links, whole-tree `give` and `take`, and H3–H5;
3. persistent incoming-edge reference counting, an acyclic heap, and the
   absence of garbage without a cycle collector;
4. explicit node-level control transfer through `pivot` and `jump`, with
   atomic `swap` for mutation through a mutable loan;
5. a static continuation-level loan checker proved to preserve H1–H5 and
   avoid failed primitive preconditions; and
6. an object-and-method source calculus intended to compile to the
   continuation calculus.

This survey did not find a prior system containing that entire combination.
Elements such as mutable-loan repayment, graph-based loan accounts,
reference-counted sharing, and ownership through continuations each have
precedents, sometimes very close ones. The combination and the particular
heap/checker formalisation are therefore the most defensible claim to
originality. This conclusion is provisional: the survey is representative,
not exhaustive, and later work may narrow it.

## Lessons for LSLC

- **Mutable-loan obligations.** Borrow Calculus is the closest precedent for
  separating current and promised types. It should inform the future model of
  mutable slices, where a `borrows+mutates` loan must return a value of the
  same length at the same place.
- **Places and slices.** Place Capability Graphs and Mojo origins show how
  places, aliasing, and reference invalidation can be modelled without
  collapsing everything to whole nodes. They are useful inputs when LSLC
  refines overlap from whole nodes to array ranges.
- **Closures and control.** Capture Now, Consume Later, OBEff, and reachability
  types provide the strongest comparison for escaping loans, closure capture,
  generators, and multi-shot continuation resumptions.
- **Several mutators.** Pony, Verona, and Data Race Freedom à la Mode should be
  revisited if LSLC moves beyond one active mutator. Their capability and
  mode disciplines may suggest how lending forests interact with concurrency.
- **Proof and inference.** RustBelt, BoCa, Mojo, and Borrow Calculus offer
  complementary proof architectures; Morphic shows how explicit checking can
  later be separated from an inference algorithm. LSLC's current explicit
  rules are therefore a reasonable foundation for later automation.

## References

- Arvidsson, E., Castegren, E., Clebsch, S., Drossopoulou, S., Noble, J.,
  Parkinson, M. J., and Wrigstad, T. (2023). “Reference Capabilities for
  Flexible Memory Management.” *Proceedings of the ACM on Programming
  Languages* 7(OOPSLA2), 1363–1393.
  https://doi.org/10.1145/3622846
- Bao, Y., Wei, G., Bračevac, O., Jiang, Y., He, Q., and Rompf, T. (2021).
  “Reachability Types: Tracking Aliasing and Separation in Higher-Order
  Functional Programs.” *Proceedings of the ACM on Programming Languages*
  5(OOPSLA), 1–32. https://doi.org/10.1145/3485516
- Barendsen, E., and Smetsers, S. (1996). “Uniqueness Typing for Functional
  Languages with Graph Rewriting Semantics.” *Mathematical Structures in
  Computer Science* 6(6), 579–612.
  https://doi.org/10.1017/S0960129500070109
- Bornat, R., Calcagno, C., O'Hearn, P., and Parkinson, M. (2005).
  “Permission Accounting in Separation Logic.” *Proceedings of POPL 2005*,
  259–270. https://doi.org/10.1145/1040305.1040327
- Borretti, F. (2023). “The Austral Language: Type Systems for Memory
  Safety.” https://borretti.me/article/type-systems-memory-safety/
- Brandon, W., Driscoll, B., Dai, F., Ragan-Kelley, J., Milano, M., and Aiken,
  A. (2026). “Fully-Automatic Type Inference for Borrows with Lifetimes.”
  *Proceedings of the ACM on Programming Languages* 10(OOPSLA1), 597–623.
  https://doi.org/10.1145/3798221
- Chen, P., Tanabe, Y., and Sekiyama, T. (2026). “Towards Borrowable Ownership
  Types with Algebraic Effect Handlers.” *Proceedings of PPL 2026*.
  https://prg.comp.isct.ac.jp/papers/pdf/ppl2026-peien.pdf
- Clarke, D. G., Potter, J. M., and Noble, J. (1998). “Ownership Types for
  Flexible Alias Protection.” *Proceedings of OOPSLA 1998*, 48–64.
  https://doi.org/10.1145/286936.286947
- Clebsch, S., Drossopoulou, S., Blessing, S., and McNeil, A. (2015). “Deny
  Capabilities for Safe, Fast Actors.” *Proceedings of AGERE! 2015*, 1–12.
  https://doi.org/10.1145/2824815.2824816
- Deng, H., He, S., Jia, S., Bao, Y., and Rompf, T. (2025a). “Complete the
  Cycle: Reachability Types with Expressive Cyclic References.”
  *Proceedings of the ACM on Programming Languages* 9(OOPSLA2), 3398–3425.
  https://doi.org/10.1145/3763172
- Deng, H., He, S., Jia, S., Bao, Y., and Rompf, T. (2025b). “Capture Now,
  Consume Later: Reachability Types with Flow-Sensitive Effects for
  Higher-Order Ownership Transfer.” arXiv:2510.08939.
  https://arxiv.org/abs/2510.08939
- Georges, A. L., Peters, B., Elbeheiry, L., White, L., Dolan, S., Eisenberg,
  R. A., Casinghino, C., Pottier, F., and Dreyer, D. (2025). “Data Race
  Freedom à la Mode.” *Proceedings of the ACM on Programming Languages*
  9(POPL), 656–686. https://doi.org/10.1145/3704859
- Grannan, Z., Bílý, A., Fiala, J., Geer, J., de Medeiros, M., Müller, P.,
  and Summers, A. J. (2025). “Place Capability Graphs: A General-Purpose Model
  of Rust's Ownership and Borrowing Guarantees.” *Proceedings of the ACM on
  Programming Languages* 9(OOPSLA2), 2002–2029.
  https://doi.org/10.1145/3763122
- Haller, P., and Odersky, M. (2010). “Capabilities for Uniqueness and
  Borrowing.” *Proceedings of ECOOP 2010*, LNCS, 354–378.
  https://doi.org/10.1007/978-3-642-14107-2_17
- Hicks, M., Morrisett, G., Grossman, D., and Jim, T. (2004). “Experience with
  Safe Manual Memory-Management in Cyclone.” *Proceedings of ISMM 2004*,
  73–84. https://doi.org/10.1145/1029873.1029883
- Ho, S., Boisseau, G., and Fromherz, A. (2026). “Borrow Calculus: a Sound
  Type System for Fine-grained Borrow Checking.” arXiv:2612.35978.
  https://arxiv.org/abs/2612.35978
- Ho, S., Fromherz, A., and Protzenko, J. (2024). “Sound Borrow-Checking for
  Rust via Symbolic Semantics.” *Proceedings of the ACM on Programming
  Languages* 8(ICFP), 426–454. https://doi.org/10.1145/3674640
- Ho, S., and Protzenko, J. (2022). “Aeneas: Rust Verification by Functional
  Translation.” *Proceedings of the ACM on Programming Languages* 6(ICFP),
  711–741. https://doi.org/10.1145/3547647
- Jim, T., Morrisett, G., Grossman, D., Hicks, M., Chen, Y., and Cheney, J.
  (2002). “Cyclone: A Safe Dialect of C.” *Proceedings of USENIX ATC 2002*.
- Jung, R., Dang, H.-H., Kang, J., and Dreyer, D. (2019). “Stacked Borrows:
  An Aliasing Model for Rust.” *Proceedings of the ACM on Programming
  Languages* 4(POPL), 1–32. https://doi.org/10.1145/3371109
- Jung, R., Jourdan, J.-H., Krebbers, R., and Dreyer, D. (2017). “RustBelt:
  Securing the Foundations of the Rust Programming Language.” *Proceedings of
  the ACM on Programming Languages* 2(POPL), 1–34.
  https://doi.org/10.1145/3158154
- Pearce, D. J. (2021). “A Lightweight Formalism for Reference Lifetimes and
  Borrowing in Rust.” *ACM Transactions on Programming Languages and Systems*
  43(1), 1–73. https://doi.org/10.1145/3443420
- Pottier, F., and Protzenko, J. (2013). “Programming with Permissions in
  Mezzo.” *Proceedings of ICFP 2013*, 173–184.
  https://doi.org/10.1145/2500365.2500598
- Racordon, D., and Abrahams, D. (2023). “Borrow Checking Hylo.”
  *IWACO 2023*.
  https://2023.splashcon.org/details/iwaco-2023-papers/5/Borrow-checking-Hylo
- Reinking, A., Xie, N., de Moura, L., and Leijen, D. (2021). “Perceus:
  Garbage Free Reference Counting with Reuse.” *Proceedings of PLDI 2021*,
  96–111. https://doi.org/10.1145/3453483.3454032
- Smith, F., Walker, D., and Morrisett, G. (2000). “Alias Types.”
  *Proceedings of ESOP 2000*, LNCS 1782, 366–381.
  https://doi.org/10.1007/3-540-46425-5_24
- Tofte, M., and Talpin, J.-P. (1997). “Region-Based Memory Management.”
  *Information and Computation* 132(2), 109–176.
  https://doi.org/10.1006/inco.1996.2613
- Utting, M. (2026). “A Formal Semantics of Mojo 1.2 and Its Ownership
  Checker.” arXiv:2612.39998. https://arxiv.org/abs/2612.39998
- Villani, N., Hostert, J., Dreyer, D., and Jung, R. (2025). “Tree Borrows.”
  *Proceedings of the ACM on Programming Languages* 9(PLDI), 1019–1042.
  https://doi.org/10.1145/3735592
- Wagner, A., Gierczak, O., Marshall, B., Li, J. M., and Ahmed, A. (2025).
  “From Linearity to Borrowing.” *Proceedings of the ACM on Programming
  Languages* 9(OOPSLA2), 3981–4007. https://doi.org/10.1145/3764117
- Walker, D., Crary, K., and Morrisett, G. (2000). “Typed Memory Management
  via Static Capabilities.” *ACM Transactions on Programming Languages and
  Systems* 22(4), 701–771. https://doi.org/10.1145/363911.363923
- Weiss, A., Gierczak, O., Patterson, D. C., Matsakis, N., and Ahmed, A.
  (2019). “Oxide: The Essence of Rust.” arXiv:1903.00982.
  https://arxiv.org/abs/1903.00982
- WG21. (2022). “Val Object Model.” Proposal P2676R0.
  https://www.open-std.org/jtc1/sc22/wg21/docs/papers/2022/p2676r0.pdf
