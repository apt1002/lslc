from __future__ import annotations

import textwrap

import pytest

from lslc import (
    Compilation,
    SourceCheckError,
    check_continuation_program,
    compile_source,
)


def compile_ok(source: str) -> Compilation:
    compilation = compile_source(textwrap.dedent(source))
    check_continuation_program(compilation.continuation)
    return compilation


def compile_error(source: str, fragment: str) -> None:
    with pytest.raises(SourceCheckError, match=fragment):
        compile_source(textwrap.dedent(source))


BASE = "object Nil () { }\n"


def test_minimal_program_and_compiler_artifacts() -> None:
    compilation = compile_ok(
        BASE
        + """
        let x : mutates = Nil();
        let y : shares = fix Nil();
        x
        """
    )
    symbols = {shape.symbol for shape in compilation.continuation.shapes}
    assert {"Nil", "%Empty", "%Unset"} <= symbols
    assert compilation.format()
    assert compilation.source.objects[0].name == "Nil"


def test_borrow_copy_reborrow_clone_and_drop_forms() -> None:
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        let q : borrows from b = borrow borrows from b;
        let q2 : borrows from b = q;
        let c1 : mutates = clone q;
        let c2 : mutates = clone q2;
        let q3 : borrows from q = borrow borrows from q;
        drop q3;
        c2
        """
    )
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        let p : borrows from b = borrow borrows from b;
        let q : borrows from p = borrow borrows from p;
        drop p;
        let c : mutates = clone q;
        c
        """
    )
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        drop b.x;
        Nil()
        """
    )
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        let q : borrows from b = borrow borrows from b;
        drop q;
        drop b;
        Nil()
        """
    )


def test_fix_share_and_shared_clone() -> None:
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        let s : shares = fix b;
        let q : borrows+shares from s = borrow borrows+shares from s;
        let s2 : shares = share q;
        drop q;
        drop s;
        let r : borrows from s2 = borrow borrows from s2;
        let c : mutates = clone r;
        c
        """
    )


def test_swap_forms_and_displaced_value() -> None:
    compile_ok(
        """
        object Nil () { }
        object Inner (g : mutates [cloneable]) { }
        object Outer (f : mutates [cloneable]) {
          fn bump(self : borrows+mutates) : mutates [cloneable] {
            let y : borrows+mutates from self = borrow borrows+mutates from self.f;
            guess y is Inner;
            let old : mutates = swap y at g with Nil();
            drop old;
            return Nil()
          }
        }
        let i : mutates = Inner(Nil());
        let o : mutates = Outer(i);
        let r : mutates = o.bump();
        r
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Inner (g : mutates [cloneable]) { }
        let i : mutates = Inner(Nil());
        let old : mutates = swap i at g with Nil();
        drop old;
        i
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Inner (g : mutates [cloneable]) { }
        object Holder (h : shares [cloneable]) { }
        let inner : shares = fix Inner(Nil());
        let h : mutates = Holder(inner);
        let old : shares = swap h at h with fix Nil();
        drop old;
        let hs : shares = fix h;
        hs
        """
    )


def test_match_forms_preserve_identity_and_paths() -> None:
    compile_ok(
        """
        object Nil () { }
        object Box (x : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        let q : borrows from b = borrow borrows from b;
        match q as v {
          Box -> let y : borrows from v = borrow borrows from v; clone y;
          Nil -> Nil()
        }
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Box (x : mutates [cloneable]) {
          fn id(self : borrows+mutates) : mutates [cloneable] {
            return clone self.x
          }
          fn choose(self : borrows+mutates) : mutates [cloneable] {
            match clone self.x as v {
              Box -> return clone v.x;
              Nil -> return Nil()
            }
          }
        }
        let b : mutates = Box(Box(Nil()));
        let d : mutates = b.choose();
        match d as v {
          Box -> clone v.x;
          Nil -> Nil()
        }
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Box (x : mutates [cloneable]) { }
        let b : mutates = Box(Box(Nil()));
        let q : borrows from b = borrow borrows from b;
        match clone q.x as v {
          Box -> match clone v.x as w {
            Box -> clone w.x;
            Nil -> Nil()
          };
          Nil -> Nil()
        }
        """
    )
    compile_ok(BASE + "let b : mutates = Nil(); match b as v { }")


def test_method_calls_returns_and_dispatch() -> None:
    compilation = compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn id(self : borrows+mutates) : mutates [cloneable] {
            return clone self.x
          }
          fn rec(self : borrows+mutates) : mutates [cloneable] {
            return self.id()
          }
        }
        let b : mutates = Box(Nil());
        let q : borrows from b = borrow borrows from b;
        drop q;
        let r : mutates = b.rec();
        match r as v {
          Box -> v.id();
          Nil -> Nil()
        }
        """
    )
    assert any(
        signature.name == "id"
        for signature in compilation.method_symbols
    )
    compile_ok(
        BASE
        + """
        object Box () {
          fn make(self : borrows+shares [cloneable]) : shares [cloneable] {
            return share borrow borrows+shares from self
          }
        }
        let b : mutates = Box();
        let s : shares = fix b;
        let a : shares = s.make();
        let c : shares = s.make();
        c
        """
    )
    compile_ok(
        BASE
        + """
        object Unflag (x : mutates) { }
        object Box () {
          fn make(self : borrows+mutates) : mutates {
            return Unflag(Nil())
          }
          fn shared(self : borrows+mutates) : shares {
            return fix Nil()
          }
        }
        let b : mutates = Box();
        let r : mutates = b.make();
        let s : shares = b.shared();
        drop r;
        s
        """
    )


def test_same_method_name_with_distinct_signatures_uses_distinct_symbols() -> None:
    compilation = compile_ok(
        BASE
        + """
        object A () {
          fn m(self : mutates) : mutates {
            return Nil()
          }
        }
        object B () {
          fn m(self : mutates, x : mutates) : mutates {
            return x
          }
        }
        let a : mutates = A();
        let b : mutates = B();
        let r : mutates = b.m(Nil());
        let s : mutates = a.m();
        drop r;
        s
        """
    )
    assert len(
        [signature for signature in compilation.method_symbols if signature.name == "m"]
    ) == 2


def test_parameter_forwarding_and_move_semantics() -> None:
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn take(self : borrows+mutates,
                  other : mutates [cloneable]) : mutates [cloneable] {
            return other
          }
        }
        let b : mutates = Box(Nil());
        let c : mutates = Box(Nil());
        let r : mutates = b.take(c);
        r
        """
    )
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn m(self : mutates,
               p : borrows from self) : mutates [cloneable] {
            return Nil()
          }
        }
        let b : mutates = Box(Nil());
        let r : mutates = b.m(b);
        r
        """
    )
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn use(self : borrows+mutates,
                 x : borrows from self,
                 y : borrows from self) : mutates [cloneable] {
            return Nil()
          }
        }
        let bx : mutates = Box(Nil());
        let q : borrows from bx = borrow borrows from bx;
        let r : mutates = bx.use(q, q);
        bx
        """
    )


def test_return_supported_reconstruction_paths() -> None:
    compile_ok(
        """
        object Nil () { }
        object Box (f : mutates [cloneable]; other : mutates [cloneable]) {
          fn use(self : borrows+mutates,
                 target : borrows+mutates from self) : mutates [cloneable] {
            let y : borrows+mutates from target = borrow borrows+mutates from target;
            drop y;
            return Nil()
          }
        }
        object Driver (root : mutates [cloneable]) {
          fn go(self : borrows+mutates) : mutates [cloneable] {
            let r : borrows+mutates from self = borrow borrows+mutates from self;
            let box : borrows+mutates from r = borrow borrows+mutates from r.root;
            guess box is Box;
            let target : borrows+mutates from box = borrow borrows+mutates from box.f;
            return box.use(target)
          }
        }
        let box : mutates = Box(Nil(), Nil());
        let driver : mutates = Driver(box);
        let res : mutates = driver.go();
        res
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Box (a : mutates [cloneable]; b : mutates [cloneable]) {
          fn use(self : borrows+mutates,
                 x : borrows from self,
                 y : borrows from self) : mutates [cloneable] {
            return Nil()
          }
        }
        let bx : mutates = Box(Nil(), Nil());
        let q1 : borrows from bx = borrow borrows from bx;
        let q2 : borrows from q1 = borrow borrows from q1;
        let r : mutates = bx.use(q1, q2);
        bx
        """
    )
    compile_ok(
        """
        object Nil () { }
        object S (f : shares [cloneable]) {
          fn m(self : borrows+shares [cloneable],
               other : borrows+shares from self [cloneable]) : shares [cloneable] {
            return share other
          }
        }
        let inner : shares = fix Nil();
        let s0 : mutates = S(inner);
        let s : shares = fix s0;
        let q : borrows+shares from s = borrow borrows+shares from s;
        let r : shares = s.m(q);
        r
        """
    )
    compile_ok(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn m(self : borrows+mutates,
               a : borrows+mutates from self,
               b : borrows+mutates from a) : mutates [cloneable] {
            return Nil()
          }
        }
        let bx : mutates = Box(Nil());
        let q1 : borrows+mutates from bx = borrow borrows+mutates from bx;
        let q2 : borrows+mutates from q1 = borrow borrows+mutates from q1;
        let r : mutates = bx.m(q1, q2);
        r
        """
    )


def test_method_result_symbol_requires_guess_or_match() -> None:
    prefix = BASE + """
        object Box (x : mutates [cloneable]) {
          fn id(self : borrows+mutates) : mutates [cloneable] {
            return clone self.x
          }
          fn wrap(self : borrows+mutates [cloneable]) : mutates [cloneable] {
            return clone self
          }
        }
        let b : mutates = Box(Nil());
    """
    compile_error(
        prefix
        + """
        let r : mutates = b.wrap().id();
        r
        """,
        "receiver symbol must be known before call",
    )
    compile_ok(
        prefix
        + """
        let r : mutates = b.wrap();
        guess r is Box;
        let z : mutates = r.id();
        z
        """
    )
    compile_ok(
        prefix
        + """
        match b.wrap() as v {
          Box -> v.id();
          Nil -> Nil()
        }
        """
    )


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        (BASE + "object A () { }\nobject A () { }\nNil()", "declared twice"),
        (
            BASE + "object A (x : mutates; x : mutates) { }\nNil()",
            "declares capture",
        ),
        (
            BASE + "object A (x : borrows from y; y : mutates) { }\nNil()",
            "earlier capture",
        ),
        (
            BASE
            + "object A () { fn m(self : mutates) : mutates { return Nil() }"
            + " fn m(self : mutates) : mutates { return Nil() } }\nNil()",
            "declares method",
        ),
        (
            BASE
            + "object A () { fn m(self : borrows from self) : mutates"
            + " { return Nil() } }\nNil()",
            "self cannot name",
        ),
        (
            BASE
            + "object A () { fn m(self : mutates, x : mutates, x : mutates)"
            + " : mutates { return Nil() } }\nNil()",
            "duplicate parameter",
        ),
        (
            BASE
            + "object A () { fn m(self : mutates, x : borrows from y,"
            + " y : mutates) : mutates { return Nil() } }\nNil()",
            "non-earlier parameter",
        ),
        (BASE + "Nope()", "unknown object"),
        (BASE + "x", "unknown variable"),
        (
            BASE + "let x : mutates = Nil(); let x : mutates = Nil(); x",
            "not fresh",
        ),
        (BASE + "let x : borrows from y = borrow borrows from y; x", "unknown lender"),
    ],
)
def test_declaration_and_name_errors(source: str, fragment: str) -> None:
    compile_error(source, fragment)


def test_affine_liveness_and_operand_consumption_errors() -> None:
    compile_error(
        BASE
        + """
        let a : mutates = Nil();
        let b : mutates = a;
        a
        """,
        "unknown variable 'a'",
    )
    compile_error(
        """
        object Nil () { }
        object Box (x : mutates [cloneable]) {
          fn eat(self : borrows+mutates,
                 other : mutates [cloneable]) : mutates [cloneable] {
            drop other;
            return Nil()
          }
          fn use(self : borrows+mutates,
                 other : mutates [cloneable]) : mutates [cloneable] {
            return other
          }
        }
        let b : mutates = Box(Nil());
        let c : mutates = Box(Nil());
        let r : mutates = b.use(c.eat(b));
        r
        """,
        "operand 0 was consumed",
    )
    compile_error(
        """
        object Nil () { }
        object Pair (a : mutates [cloneable];
                     b : mutates [cloneable]) { }
        object Box (x : mutates [cloneable]) {
          fn eat(self : borrows+mutates,
                 other : mutates [cloneable]) : mutates [cloneable] {
            drop other;
            return Nil()
          }
        }
        let b : mutates = Box(Nil());
        let c : mutates = Box(Nil());
        let r : mutates = Pair(b, c.eat(b));
        r
        """,
        "argument 0 was consumed",
    )
    compile_error(
        """
        object Nil () { }
        object Box (f : mutates [cloneable]) {
          fn eat(self : borrows+mutates,
                 other : mutates [cloneable]) : mutates [cloneable] {
            drop other;
            return Nil()
          }
        }
        let b : mutates = Box(Nil());
        let c : mutates = Box(Nil());
        let old : mutates = swap b at f with c.eat(b);
        old
        """,
        "persistent call operands do not form a disjoint union of whole trees",
    )


def test_loan_mode_and_lender_errors() -> None:
    compile_error(
        BASE + "let x : borrows from y = Nil(); x",
        "unknown lender",
    )
    compile_error(
        BASE
        + "let b : mutates = Nil();"
        + " let x : borrows from b = Nil(); x",
        "expected mode borrows, found mutates",
    )
    compile_error(
        """
        object Nil () { }
        object Wrap (base : mutates [cloneable];
                     part : borrows from base [cloneable]) { }
        let base : mutates = Nil();
        let w : mutates = Wrap(base, Nil());
        w
        """,
        "expected mode borrows, found mutates",
    )
    compile_error(
        BASE
        + """
        let b : mutates = Nil();
        let q : borrows from b = borrow borrows from b;
        let r : borrows from b = borrow borrows from b;
        r
        """,
        "not a leaf",
    )
    compile_error(
        BASE
        + """
        let b : mutates = Nil();
        let q : borrows from b = borrow borrows from b;
        let bad : borrows+mutates from q = borrow borrows+mutates from q;
        bad
        """,
        "cannot borrow borrows\\+mutates",
    )
    compile_error(
        BASE
        + """
        let b : mutates = Nil();
        let q : borrows from b = borrow borrows from b;
        drop b;
        Nil()
        """,
        "not a leaf",
    )


def test_cloneability_and_return_errors() -> None:
    compile_error(
        BASE
        + "object Box (x : mutates) { }"
        + " let b : mutates = Box(Nil());"
        + " let s : shares = fix b;"
        + " let q : borrows from s = borrow borrows from s;"
        + " clone q",
        "must be flagged cloneable",
    )
    compile_ok(
        BASE
        + "object Box () { }"
        + " let b : mutates = Box();"
        + " let s : shares = fix b;"
        + " let q : borrows from s = borrow borrows from s;"
        + " clone q"
    )
    compile_error(
        BASE
        + "object Box (x : mutates) { }"
        + " let b : mutates = Box(Nil());"
        + " let q : borrows from b = borrow borrows from b;"
        + " clone q",
        "must be flagged cloneable",
    )
    compile_error(
        """
        object Nil () { }
        object Unflag (x : mutates) { }
        object Box (x : mutates [cloneable]) {
          fn make(self : borrows+mutates) : mutates [cloneable] {
            return Unflag(Nil())
          }
        }
        let b : mutates = Box(Nil());
        let r : mutates = b.make();
        r
        """,
        "cloneable method return requires",
    )
    compile_error(
        BASE
        + """
        let x : mutates = Nil();
        let q : borrows from x = borrow borrows from x;
        q
        """,
        "expected a persistent value",
    )
    compile_error(
        BASE
        + """
        let x : mutates = Nil();
        let q : borrows from x = borrow borrows from x;
        return q
        """,
        "expected a persistent value",
    )
    compile_ok(
        BASE
        + """
        object Bad (f : mutates; g : borrows from f) { }
        let f : mutates = Nil();
        let g : borrows from f = borrow borrows from f;
        let b : mutates = Bad(f, g);
        fix b
        """
    )
    compile_error(
        """
        object Nil () { }
        object Unflag (x : mutates) { }
        object Box () {
          fn make(self : mutates) : mutates {
            return Unflag(Nil())
          }
        }
        let b : mutates = Box();
        let r : mutates = b.make();
        let q : borrows from r = borrow borrows from r;
        clone q
        """,
        "must be flagged cloneable",
    )
    compile_ok(
        """
        object Nil () { }
        object Val (x : mutates [cloneable]) { }
        object Box () {
          fn make(self : mutates) : mutates [cloneable] {
            return Val(Nil())
          }
        }
        let b : mutates = Box();
        let r : mutates = b.make();
        let q : borrows from r = borrow borrows from r;
        let c : mutates = clone q;
        c
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Inner (x : mutates [cloneable]) { }
        object Bad (f : mutates [cloneable];
                    g : borrows+mutates from f) { }
        let x : mutates = Inner(Nil());
        let g : borrows+mutates from x = borrow borrows+mutates from x;
        let b : mutates = Bad(x, g);
        fix b
        """
    )


def test_swap_errors() -> None:
    compile_error(
        """
        object Nil () { }
        object Box (f : mutates [cloneable];
                    g : borrows from f) { }
        let f : mutates = Nil();
        let g : borrows from f = borrow borrows from f;
        let b : mutates = Box(f, g);
        swap b at f with Nil()
        """,
        "is not a leaf",
    )
    compile_error(
        """
        object Nil () { }
        object Box (base : mutates [cloneable];
                    loan : borrows from base) { }
        let base : mutates = Nil();
        let loan : borrows from base = borrow borrows from base;
        let b : mutates = Box(base, loan);
        swap b at loan with Nil()
        """,
        "must be persistent",
    )
    compile_error(
        """
        object Nil () { }
        object Box (f : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        let x : mutates = Nil();
        let q : borrows from x = borrow borrows from x;
        swap b at f with q
        """,
        "expected mode mutates, found borrows",
    )
    compile_error(
        """
        object Nil () { }
        object Box (f : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        swap b at missing with Nil()
        """,
        "has no capture 'missing'",
    )
    compile_error(
        """
        object Nil () { }
        object Box (f : mutates [cloneable]) { }
        let b : shares = fix Box(Nil());
        swap b at f with Nil()
        """,
        "expected mode borrows\\+mutates, found shares",
    )
    compile_error(
        """
        object Nil () { }
        object Box (f : mutates [cloneable]) { }
        let b : mutates = Box(Nil());
        guess b is Box;
        swap b at f with Nil()
        """,
        "already has a symbol",
    )


def test_call_and_return_supported_overlap_errors() -> None:
    compile_error(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn m(self : borrows+mutates) : mutates [cloneable] {
            return Nil()
          }
        }
        let b : mutates = Box(Nil());
        let q : borrows from b = borrow borrows from b;
        let r : mutates = b.m();
        r
        """,
        "mutable return-supported loan overlaps existing loans",
    )
    compile_error(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn m(self : borrows+mutates,
               p : borrows+mutates) : mutates [cloneable] {
            return Nil()
          }
        }
        let b : mutates = Box(Nil());
        let c : mutates = Box(Nil());
        let r : mutates = b.m(c);
        r
        """,
        "multiple return-supported frame loans",
    )
    compile_error(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn m(self : borrows+mutates,
               a : borrows+mutates from self,
               b : borrows+mutates from self) : mutates [cloneable] {
            return Nil()
          }
        }
        let bx : mutates = Box(Nil());
        let q : borrows+mutates from bx = borrow borrows+mutates from bx;
        let r : mutates = bx.m(q, q);
        r
        """,
        "multiple children including an affine mutable loan",
    )
    compile_error(
        BASE
        + """
        object Box (x : mutates [cloneable]) { }
        object Take (y : mutates [cloneable]) {
          fn take(self : borrows+mutates,
                  data : mutates [cloneable],
                  part : borrows from data [cloneable]) : mutates [cloneable] {
            return clone part
          }
        }
        let t : mutates = Take(Nil());
        let data : mutates = Box(Nil());
        let part : borrows from data = borrow borrows from data;
        let extra : borrows from part = borrow borrows from part;
        let r : mutates = t.take(data, part);
        r
        """,
        "do not form a disjoint union of whole trees",
    )
    compile_error(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn inner(self : borrows+mutates,
                   a : borrows+mutates from self,
                   b : borrows+mutates from a) : mutates [cloneable] {
            return Nil()
          }
          fn outer(self : borrows+mutates,
                   a : borrows+mutates from self,
                   b : borrows+mutates from a) : mutates [cloneable] {
            return self.inner(a, b)
          }
        }
        let b : mutates = Box(Nil());
        let q1 : borrows+mutates from b = borrow borrows+mutates from b;
        let q2 : borrows+mutates from q1 = borrow borrows+mutates from q1;
        let r : mutates = b.outer(q1, q2);
        r
        """,
        "cannot replay the path through loan",
    )
    compile_error(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn m(self : mutates,
               a : borrows from self,
               b : borrows from self) : mutates [cloneable] {
            return Nil()
          }
        }
        let b : mutates = Box(Nil());
        let r : mutates = b.m(b, b);
        r
        """,
        "is not a leaf",
    )


def test_guess_match_and_method_lookup_errors() -> None:
    compile_error(
        BASE + "guess x is Nil; Nil()",
        "unknown",
    )
    compile_error(
        BASE + "let x : mutates = Nil(); guess x is Nil; x",
        "already has a symbol",
    )
    compile_error(
        BASE + "let x : mutates = Nil(); guess x is Nope; x",
        "unknown object symbol",
    )
    compile_error(
        BASE
        + """
        let x : mutates = Nil();
        match x as v {
          Nope -> Nil()
        }
        """,
        "unknown object symbol",
    )
    compile_error(
        BASE
        + """
        let x : mutates = Nil();
        match x as v {
          Nil -> Nil();
          Nil -> Nil()
        }
        """,
        "duplicate match arm",
    )
    compile_error(
        BASE
        + """
        let x : mutates = Nil();
        match x as x { Nil -> Nil() }
        """,
        "not fresh",
    )
    compile_error(
        BASE
        + """
        let x : mutates = Nil();
        let r : mutates = x.missing();
        r
        """,
        "has no method 'missing'",
    )
    compile_error(
        BASE
        + """
        object Box (x : mutates [cloneable]) {
          fn m(self : mutates) : mutates [cloneable] { return Nil() }
        }
        let b : mutates = Box(Nil());
        b.m(Nil())
        """,
        "expects 0 arguments",
    )
