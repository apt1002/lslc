from __future__ import annotations

import textwrap

import pytest

from lslc import (
    Compilation,
    SourceCheckError,
    check_continuation_program,
    compile_source,
)
from lslc.model import ModeKind


def compile_ok(source: str) -> Compilation:
    compilation = compile_source(textwrap.dedent(source))
    check_continuation_program(compilation.continuation)
    return compilation


def compile_error(source: str, fragment: str) -> None:
    with pytest.raises(SourceCheckError, match=fragment):
        compile_source(textwrap.dedent(source))


def method_symbol_for(
    compilation: Compilation,
    name: str,
    modes: tuple[ModeKind, ...],
    return_mode: ModeKind,
) -> str:
    matches = [
        symbol
        for signature, symbol in compilation.method_symbols.items()
        if signature.name == name
        and signature.modes == modes
        and signature.return_mode is return_mode
    ]
    assert len(matches) == 1
    return matches[0]


def method_case_targets(compilation: Compilation, symbol: str) -> set[str]:
    return {
        case.target_symbol
        for case in compilation.continuation.cases
        if case.mutator_symbol == symbol and case.selector_slot == "self"
    }


BASE = "object Nil () { }\n"


def test_minimal_program_and_compiler_artifacts() -> None:
    compilation = compile_ok(
        BASE
        + """
        let *x = Nil();
        let $y = fix Nil();
        x
        """
    )
    symbols = {shape.symbol for shape in compilation.continuation.shapes}
    assert {"Nil", "%Empty", "%Unset"} <= symbols
    formatted = compilation.format()
    assert formatted
    assert "~t" in formatted
    assert "$t" not in formatted
    assert "$retval" not in formatted
    assert compilation.source.objects[0].name == "Nil"


def test_borrow_copy_reborrow_and_drop_forms() -> None:
    compile_ok(
        BASE
        + """
        object Box (*x) { }
        let *b = Box(Nil());
        let &q from b = &b;
        let &q2 from b = q;
        let &q3 from q = &q;
        drop q3;
        b
        """
    )
    compile_ok(
        BASE
        + """
        object Box (*x) { }
        let *b = Box(Nil());
        let &p from b = &b;
        let &q from p = &p;
        drop p;
        let &q2 from b = q;
        b
        """
    )
    compile_ok(
        BASE
        + """
        object Box (*x) { }
        let *b = Box(Nil());
        drop b.x;
        Nil()
        """
    )
    compile_ok(
        BASE
        + """
        object Box (*x) { }
        let *b = Box(Nil());
        let &q from b = &b;
        drop q;
        drop b;
        Nil()
        """
    )


def test_fix_and_share() -> None:
    compile_ok(
        BASE
        + """
        object Box (*x) { }
        let *b = Box(Nil());
        let $s = fix b;
        let &$q from s = &$s;
        let $s2 = $q;
        drop q;
        drop s;
        let &r from s2 = &s2;
        drop r;
        s2
        """
    )


def test_swap_forms_and_displaced_value() -> None:
    compile_ok(
        """
        object Nil () { }
        object Inner (*g) { }
        object Outer (*f) {
          fn *bump(&*self) {
            let &*y from self = &*self.f;
            guess y is Inner;
            let *old = swap y at g with Nil();
            drop old;
            return Nil()
          }
        }
        let *i = Inner(Nil());
        let *o = Outer(i);
        let *r = (&*o).*bump();
        r
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Inner (*g) { }
        let *i = Inner(Nil());
        let *old = swap i at g with Nil();
        drop old;
        i
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Inner (*g) { }
        object Holder ($h) { }
        let $inner = fix Inner(Nil());
        let *h = Holder(inner);
        let $old = swap h at h with fix Nil();
        drop old;
        let $hs = fix h;
        hs
        """
    )


def test_match_forms_preserve_identity_and_paths() -> None:
    compile_ok(
        """
        object Nil () { }
        object Box (*x) { }
        let *b = Box(Nil());
        let &q from b = &b;
        match q as v {
          Box -> let &y from v = &v;
                 drop y;
                 Nil();
          Nil -> Nil()
        }
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Box (*x) {
          fn *choose(&*self) {
            match self.x as v {
              Box -> return Nil();
              Nil -> return Nil()
            }
          }
        }
        let *b = Box(Box(Nil()));
        let *d = (&*b).*choose();
        match d as v {
          Box -> let &y from v = &v;
                 drop y;
                 Nil();
          Nil -> Nil()
        }
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Box (*x) { }
        let *b = Box(Box(Nil()));
        let &q from b = &b;
        match q.x as v {
          Box -> match v.x as w {
            Box -> let &z from w = &w;
                   drop z;
                   Nil();
            Nil -> Nil()
          };
          Nil -> Nil()
        }
        """
    )
    compile_ok(BASE + "let *b = Nil(); match b as v { }")


def test_method_calls_returns_and_dispatch() -> None:
    compilation = compile_ok(
        BASE
        + """
        object Box (*x) {
          fn *id(&*self) {
            return Nil()
          }
          fn *rec(&*self) {
            return self.*id()
          }
        }
        let *b = Box(Nil());
        let &q from b = &b;
        drop q;
        let *r = (&*b).*rec();
        match r as v {
          Box -> (&*v).*id();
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
          fn $make(&$self) {
            return $&$self
          }
        }
        let *b = Box();
        let $s = fix b;
        let $a = (&$s).$make();
        let $c = (&$s).$make();
        c
        """
    )
    compile_ok(
        BASE
        + """
        object Unflag (*x) { }
        object Box () {
          fn *make(&*self) {
            return Unflag(Nil())
          }
          fn $shared(&*self) {
            return fix Nil()
          }
        }
        let *b = Box();
        let *r = (&*b).*make();
        let $s = (&*b).$shared();
        drop r;
        s
        """
    )


def test_method_call_uses_exact_mode_signature() -> None:
    compilation = compile_ok(
        BASE
        + """
        object Box (*x) {
          fn *m(&*self) {
            return Nil()
          }
          fn *n(*self,
                 &p) {
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *r = (&*b).*m();
        let *s = b.*n(&c);
        drop r;
        s
        """
    )
    m_symbol = method_symbol_for(
        compilation,
        "m",
        (ModeKind.BORROWS_MUTATES,),
        ModeKind.MUTATES,
    )
    n_symbol = method_symbol_for(
        compilation,
        "n",
        (ModeKind.MUTATES, ModeKind.BORROWS),
        ModeKind.MUTATES,
    )
    assert method_case_targets(compilation, m_symbol) == {"Box"}
    assert method_case_targets(compilation, n_symbol) == {"Box"}


@pytest.mark.parametrize(
    ("source", "name", "modes", "return_mode"),
    [
        (
            """
            object Box (*x) {
              fn *m(&*self) { return Nil() }
            }
            let *b = Box(Nil());
            let $r = (&*b).$m();
            r
            """,
            "m",
            (ModeKind.BORROWS_MUTATES,),
            ModeKind.SHARES,
        ),
        (
            """
            object Box (*x) {
              fn $m(&*self) { return fix Nil() }
            }
            let *b = Box(Nil());
            let *r = (&*b).*m();
            r
            """,
            "m",
            (ModeKind.BORROWS_MUTATES,),
            ModeKind.MUTATES,
        ),
        (
            """
            object Box (*x) {
              fn *m(&*self) { return Nil() }
            }
            let *b = Box(Nil());
            let *r = b.*m();
            r
            """,
            "m",
            (ModeKind.MUTATES,),
            ModeKind.MUTATES,
        ),
        (
            """
            object Box (*x) {
              fn *m(*self, &p) { return Nil() }
            }
            let *b = Box(Nil());
            let *c = Box(Nil());
            let *r = b.*m(c);
            r
            """,
            "m",
            (ModeKind.MUTATES, ModeKind.MUTATES),
            ModeKind.MUTATES,
        ),
        (
            """
            let *x = Nil();
            let *r = x.*missing();
            r
            """,
            "missing",
            (ModeKind.MUTATES,),
            ModeKind.MUTATES,
        ),
        (
            """
            object Box (*x) {
              fn *m(*self) { return Nil() }
            }
            let *b = Box(Nil());
            let *r = b.*m(Nil());
            r
            """,
            "m",
            (ModeKind.MUTATES, ModeKind.MUTATES),
            ModeKind.MUTATES,
        ),
    ],
)
def test_unmatched_method_signatures_have_no_cases(
    source: str,
    name: str,
    modes: tuple[ModeKind, ...],
    return_mode: ModeKind,
) -> None:
    compilation = compile_ok(BASE + source)
    symbol = method_symbol_for(compilation, name, modes, return_mode)
    assert method_case_targets(compilation, symbol) == set()


def test_same_method_name_with_distinct_signatures_uses_distinct_symbols() -> None:
    compilation = compile_ok(
        BASE
        + """
        object A () {
          fn *m(*self) {
            return Nil()
          }
        }
        object B () {
          fn *m(*self, *x) {
            return x
          }
        }
        let *a = A();
        let *b = B();
        let *r = b.*m(Nil());
        let *s = a.*m();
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
        object Box (*x) {
          fn *take(&*self,
                   *other) {
            return other
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *r = (&*b).*take(c);
        r
        """
    )
    compile_ok(
        BASE
        + """
        object Box (*x) {
          fn *m(*self,
                &p) {
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *r = b.*m(&c);
        r
        """
    )
    compile_ok(
        BASE
        + """
        object Box (*x) {
          fn *use(&self,
                  &x,
                  &y) {
            return Nil()
          }
        }
        let *bx = Box(Nil());
        let &q from bx = &bx;
        let *r = q.*use(q, q);
        bx
        """
    )


def test_direct_return_supported_loan_reconstruction() -> None:
    compile_ok(
        """
        object Nil () { }
        object Box (*f; *other) { }
        object Driver () {
          fn *use(*self,
                  &*target) {
            let &*y from target = &*target;
            drop y;
            return Nil()
          }
        }
        let *box = Box(Nil(), Nil());
        let &*q1 from box = &*box.f;
        let &*q2 from q1 = &*q1;
        let *driver = Driver();
        let *r = driver.*use(q2);
        r
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Box (*a; *b) {
          fn *use(&self,
                  &x,
                  &y) {
            return Nil()
          }
        }
        let *bx = Box(Nil(), Nil());
        let &q1 from bx = &bx;
        let &q2 from q1 = &q1;
        let *r = q1.*use(q1, q2);
        bx
        """
    )
    compile_ok(
        """
        object Nil () { }
        object S ($f) {
          fn $m(&$self,
                &$other) {
            return $other
          }
        }
        let $inner = fix Nil();
        let *s0 = S(inner);
        let $s = fix s0;
        let &$q from s = &$s;
        let $r = q.$m(q);
        r
        """
    )


def test_method_dispatch_does_not_require_receiver_symbol() -> None:
    prefix = BASE + """
        object Box (*x) {
          fn *id(&*self) {
            return Nil()
          }
          fn *wrap(*self) {
            return self
          }
        }
        let *b = Box(Nil());
    """
    compilation = compile_ok(
        prefix
        + """
        let *r = b.*wrap();
        let *z = (&*r).*id();
        z
        """
    )
    id_symbol = method_symbol_for(
        compilation,
        "id",
        (ModeKind.BORROWS_MUTATES,),
        ModeKind.MUTATES,
    )
    assert method_case_targets(compilation, id_symbol) == {"Box"}
    compile_ok(
        prefix
        + """
        let *r = b.*wrap();
        guess r is Box;
        let *z = (&*r).*id();
        z
        """
    )
    compile_ok(
        prefix
        + """
        match b.*wrap() as v {
          Box -> (&*v).*id();
          Nil -> Nil()
        }
        """
    )


def test_dynamic_dispatch_uses_one_symbol_across_objects() -> None:
    compilation = compile_ok(
        BASE
        + """
        object A () {
          fn *m(*self) { return Nil() }
        }
        object B () {
          fn *m(*self) { return Nil() }
        }
        object C () {
          fn *m(*self) { return Nil() }
          fn *unwrap(*self) { return self }
        }
        let *c = C();
        let *r = c.*unwrap();
        let *z = r.*m();
        z
        """
    )
    symbol = method_symbol_for(
        compilation,
        "m",
        (ModeKind.MUTATES,),
        ModeKind.MUTATES,
    )
    assert method_case_targets(compilation, symbol) == {"A", "B", "C"}


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        (BASE + "object A () { }\nobject A () { }\nNil()", "declared twice"),
        (
            BASE + "object A (*x; *x) { }\nNil()",
            "declares capture",
        ),
        (
            BASE + "object A (&x from y; *y) { }\nNil()",
            "earlier capture",
        ),
        (
            BASE
            + "object A () { fn *m(*self) { return Nil() }"
            + " fn *m(*self) { return Nil() } }\nNil()",
            "declares method",
        ),
        (
            BASE
            + "object A () { fn *m(&self from self)"
            + " { return Nil() } }\nNil()",
            "method loans must borrow from the return continuation",
        ),
        (
            BASE
            + "object A () { fn *m(*self, *x, *x)"
            + " { return Nil() } }\nNil()",
            "duplicate parameter",
        ),
        (
            BASE
            + "object A () { fn *m(*self, &x from self)"
            + " { return Nil() } }\nNil()",
            "method loans must borrow from the return continuation",
        ),
        (BASE + "Nope()", "unknown object"),
        (BASE + "x", "unknown variable"),
        (
            BASE + "let *x = Nil(); let *x = Nil(); x",
            "not fresh",
        ),
        (BASE + "let &x from y = &y; x", "unknown lender"),
    ],
)
def test_declaration_and_name_errors(source: str, fragment: str) -> None:
    compile_error(source, fragment)


def test_affine_liveness_and_operand_consumption_errors() -> None:
    compile_error(
        BASE
        + """
        let *a = Nil();
        let *b = a;
        a
        """,
        "unknown variable 'a'",
    )
    compile_error(
        """
        object Nil () { }
        object Box (*x) {
          fn *eat(*self,
                  *other) {
            drop other;
            return Nil()
          }
          fn *use(*self,
                  *other) {
            return other
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *r = b.*use(c.*eat(b));
        r
        """,
        "operand 0 was consumed",
    )
    compile_error(
        """
        object Nil () { }
        object Pair (*a;
                     *b) { }
        object Box (*x) {
          fn *eat(&*self,
                  *other) {
            drop other;
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *r = Pair(b, (&*c).*eat(b));
        r
        """,
        "argument 0 was consumed",
    )
    compile_error(
        """
        object Nil () { }
        object Box (*f) {
          fn *eat(&*self,
                  *other) {
            drop other;
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *old = swap b at f with (&*c).*eat(b);
        old
        """,
        "persistent call operands do not form a disjoint union of whole trees",
    )


def test_loan_mode_and_lender_errors() -> None:
    compile_error(
        BASE + "let &x from y = Nil(); x",
        "unknown lender",
    )
    compile_error(
        BASE
        + "let *b = Nil();"
        + " let &x from b = Nil(); x",
        "expected mode borrows, found mutates",
    )
    compile_error(
        """
        object Nil () { }
        object Wrap (*base;
                     &part from base) { }
        let *base = Nil();
        let *w = Wrap(base, Nil());
        w
        """,
        "expected mode borrows, found mutates",
    )
    compile_error(
        BASE
        + """
        let *b = Nil();
        let &q from b = &b;
        let &r from b = &b;
        r
        """,
        "not a leaf",
    )
    compile_error(
        BASE
        + """
        let *b = Nil();
        let &q from b = &b;
        let &*bad from q = &*q;
        bad
        """,
        "cannot borrow borrows\\+mutates",
    )
    compile_error(
        BASE
        + """
        let *b = Nil();
        let &q from b = &b;
        drop b;
        Nil()
        """,
        "not a leaf",
    )


def test_return_errors_and_user_defined_clone() -> None:
    compile_error(
        BASE
        + """
        let *x = Nil();
        let &q from x = &x;
        q
        """,
        "expected a persistent value",
    )
    compile_error(
        BASE
        + """
        let *x = Nil();
        let &q from x = &x;
        return q
        """,
        "expected a persistent value",
    )
    compile_ok(
        BASE
        + """
        object Bad (*f; &g from f) { }
        let *f = Nil();
        let &g from f = &f;
        let *b = Bad(f, g);
        fix b
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Box (*x) {
          fn *clone(&*self) {
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *c = (&*b).*clone();
        c
        """
    )
    compile_ok(
        """
        object Nil () { }
        object Inner (*x) { }
        object Bad (*f;
                    &*g from f) { }
        let *x = Inner(Nil());
        let &*g from x = &*x;
        let *b = Bad(x, g);
        fix b
        """
    )


def test_swap_errors() -> None:
    compile_error(
        """
        object Nil () { }
        object Box (*f;
                    &g from f) { }
        let *f = Nil();
        let &g from f = &f;
        let *b = Box(f, g);
        swap b at f with Nil()
        """,
        "is not a leaf",
    )
    compile_error(
        """
        object Nil () { }
        object Box (*base;
                    &loan from base) { }
        let *base = Nil();
        let &loan from base = &base;
        let *b = Box(base, loan);
        swap b at loan with Nil()
        """,
        "must be persistent",
    )
    compile_error(
        """
        object Nil () { }
        object Box (*f) { }
        let *b = Box(Nil());
        let *x = Nil();
        let &q from x = &x;
        swap b at f with q
        """,
        "expected mode mutates, found borrows",
    )
    compile_error(
        """
        object Nil () { }
        object Box (*f) { }
        let *b = Box(Nil());
        swap b at missing with Nil()
        """,
        "has no capture 'missing'",
    )
    compile_error(
        """
        object Nil () { }
        object Box (*f) { }
        let $b = fix Box(Nil());
        swap b at f with Nil()
        """,
        "expected mode borrows\\+mutates, found shares",
    )
    compile_error(
        """
        object Nil () { }
        object Box (*f) { }
        let *b = Box(Nil());
        guess b is Box;
        swap b at f with Nil()
        """,
        "already has a symbol",
    )


def test_call_and_return_supported_overlap_errors() -> None:
    compile_error(
        BASE
        + """
        object Box (*x) {
          fn *m(&*self) {
            return Nil()
          }
        }
        let *b = Box(Nil());
        let &*q from b = &*b;
        let &r from q = &q;
        let *res = q.*m();
        res
        """,
        "mutable return-supported loan overlaps existing loans",
    )
    compile_error(
        BASE
        + """
        object Box (*x) { }
        object Take (*y) {
          fn *take(&self,
                   *data,
                   &part) {
            return Nil()
          }
        }
        let *t = Take(Nil());
        let *data = Box(Nil());
        let &part from data = &data;
        let *r = (&t).*take(data, part);
        r
        """,
        "do not form a disjoint union of whole trees",
    )
    compile_error(
        BASE
        + """
        object Box (*x) {
          fn *m(*self,
                &p) {
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *r = b.*m(&b);
        r
        """,
        "do not form a disjoint union of whole trees",
    )


def test_multiple_return_supported_loans() -> None:
    compile_ok(
        BASE
        + """
        object Box (*x) {
          fn *m(&*self,
                &*p) {
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *r = (&*b).*m(&*c);
        r
        """
    )
    compile_ok(
        BASE
        + """
        object Box (*x) {
          fn *m(&*self,
                &p) {
            return Nil()
          }
        }
        let *b = Box(Nil());
        let *c = Box(Nil());
        let *r = (&*b).*m(&c);
        r
        """
    )


def test_mutable_loans_in_disjoint_branches() -> None:
    compile_ok(
        """
        object Nil () { }
        object Node (*left; *right) { }
        let *root = Node(Node(Nil(), Nil()), Node(Nil(), Nil()));
        let &*q from root = &*root;
        let &*l from q = &*q.left;
        let &*r from q = &*q.right;
        guess l is Node;
        guess r is Node;
        let *old_l = swap l at left with Nil();
        let *old_r = swap r at left with Nil();
        drop old_l;
        drop old_r;
        drop r;
        drop l;
        drop q;
        root
        """
    )


def test_guess_and_match_errors() -> None:
    compile_error(
        BASE + "guess x is Nil; Nil()",
        "unknown",
    )
    compile_error(
        BASE + "let *x = Nil(); guess x is Nil; x",
        "already has a symbol",
    )
    compile_error(
        BASE + "let *x = Nil(); guess x is Nope; x",
        "unknown object symbol",
    )
    compile_error(
        BASE
        + """
        let *x = Nil();
        match x as v {
          Nope -> Nil()
        }
        """,
        "unknown object symbol",
    )
    compile_error(
        BASE
        + """
        let *x = Nil();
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
        let *x = Nil();
        match x as x { Nil -> Nil() }
        """,
        "not fresh",
    )
