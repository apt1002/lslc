from __future__ import annotations

import textwrap

import pytest

from lslc.model import (
    Borrow,
    Construct,
    DropThen,
    ExprTerm,
    Fix,
    Guess,
    Let,
    Match,
    MethodCall,
    ModeKind,
    ReturnTerm,
    Share,
    SlotAccess,
    Swap,
    Var,
)
from lslc.parser import ParseError, parse_program


def parse(source: str):
    return parse_program(textwrap.dedent(source))


def test_parse_complete_object_and_term_forms() -> None:
    program = parse(
        """
        // A comment is ignored by the lexer.
        object C (
            *a;
            &b from a
        ) {
            fn $M (
                &*self,
                *x,
                &y,
            ) {
                let &q from self = &self;
                drop q;
                guess x is C;
                match y as z {
                    C -> return self;
                    D -> C(z)
                }
            }
        }
        swap x at b with $y;
        """
    )
    assert len(program.objects) == 1
    obj = program.objects[0]
    assert obj.name == "C"
    assert [capture.name for capture in obj.captures] == ["a", "b"]
    assert obj.captures[1].mode == obj.captures[1].mode.__class__(
        ModeKind.BORROWS, "a"
    )

    method = obj.methods[0]
    assert method.name == "M"
    assert method.self_mode.kind is ModeKind.BORROWS_MUTATES
    assert method.self_mode.lender is None
    assert method.params[0].mode.kind is ModeKind.MUTATES
    assert method.params[1].mode.lender is None
    assert method.return_decl.mode.kind is ModeKind.SHARES

    body = method.body
    assert isinstance(body, Let)
    assert isinstance(body.expr, Borrow)
    assert body.expr.kind is ModeKind.BORROWS
    assert body.mode.kind is ModeKind.BORROWS
    assert body.mode.lender == "self"
    assert isinstance(body.body, DropThen)
    assert isinstance(body.body.body, Guess)
    assert isinstance(body.body.body.body, Match)
    match = body.body.body.body
    assert match.binder == "z"
    assert [arm.tag for arm in match.arms] == ["C", "D"]
    assert isinstance(match.arms[0].body, ReturnTerm)
    assert isinstance(match.arms[0].body.expr, Var)
    assert isinstance(match.arms[1].body, ExprTerm)
    assert isinstance(match.arms[1].body.expr, Construct)

    term = program.term
    assert isinstance(term, ExprTerm)
    assert isinstance(term.expr, Swap)
    assert isinstance(term.expr.receiver, Var)
    assert term.expr.slot == "b"
    assert isinstance(term.expr.replacement, Share)


def test_parse_prefix_and_postfix_expressions() -> None:
    program = parse(
        """
        let *a = fix Box(Nil());
        let $b = $&$a;
        let *c = a.f.*g(&a).h;
        drop a.g;
        drop c;
        c
        """
    )
    first = program.term
    assert isinstance(first, Let)
    assert first.mode.kind is ModeKind.MUTATES
    assert isinstance(first.expr, Fix)
    second = first.body
    assert isinstance(second, Let)
    assert second.mode.kind is ModeKind.SHARES
    assert isinstance(second.expr, Share)
    borrow = second.expr.source
    assert isinstance(borrow, Borrow)
    assert borrow.kind is ModeKind.BORROWS_SHARES
    third = second.body
    assert isinstance(third, Let)
    field = third.expr
    assert isinstance(field, SlotAccess)
    assert field.slot == "h"
    call = field.receiver
    assert isinstance(call, MethodCall)
    assert isinstance(call.receiver, SlotAccess)
    assert isinstance(call.receiver.receiver, Var)
    assert call.return_kind is ModeKind.MUTATES
    assert len(call.args) == 1
    assert isinstance(call.args[0], Borrow)
    assert isinstance(third.body, DropThen)
    assert isinstance(third.body.source, SlotAccess)
    assert isinstance(third.body.body, DropThen)
    assert isinstance(third.body.body.source, Var)


def test_parse_all_mode_prefixes() -> None:
    program = parse(
        """
        object C (*a; $b; &c from a; &*d from a; &$e from a) {
            fn $M(&self, $x, &y, &*z, &$w) { Nil() }
        }
        let *a = Nil();
        let $b = fix a;
        let &c from a = &a;
        let &*d from a = &*a;
        let &$e from a = &$a;
        $a
        """
    )
    obj = program.objects[0]
    assert [
        (capture.name, capture.mode.kind, capture.mode.lender)
        for capture in obj.captures
    ] == [
        ("a", ModeKind.MUTATES, None),
        ("b", ModeKind.SHARES, None),
        ("c", ModeKind.BORROWS, "a"),
        ("d", ModeKind.BORROWS_MUTATES, "a"),
        ("e", ModeKind.BORROWS_SHARES, "a"),
    ]
    method = obj.methods[0]
    assert method.self_mode.kind is ModeKind.BORROWS
    assert [param.mode.kind for param in method.params] == [
        ModeKind.SHARES,
        ModeKind.BORROWS,
        ModeKind.BORROWS_MUTATES,
        ModeKind.BORROWS_SHARES,
    ]
    assert all(param.mode.lender is None for param in method.params)

    bindings = []
    term = program.term
    while isinstance(term, Let):
        expr_kind = None
        if isinstance(term.expr, Borrow):
            expr_kind = term.expr.kind
        bindings.append(
            (
                term.name,
                term.mode.kind,
                term.mode.lender,
                type(term.expr),
                expr_kind,
            )
        )
        term = term.body
    assert isinstance(term, ExprTerm)
    assert isinstance(term.expr, Share)
    assert isinstance(term.expr.source, Var)
    assert bindings == [
        ("a", ModeKind.MUTATES, None, Construct, None),
        ("b", ModeKind.SHARES, None, Fix, None),
        ("c", ModeKind.BORROWS, "a", Borrow, ModeKind.BORROWS),
        (
            "d",
            ModeKind.BORROWS_MUTATES,
            "a",
            Borrow,
            ModeKind.BORROWS_MUTATES,
        ),
        (
            "e",
            ModeKind.BORROWS_SHARES,
            "a",
            Borrow,
            ModeKind.BORROWS_SHARES,
        ),
    ]


def test_clone_is_an_ordinary_method_name() -> None:
    program = parse(
        """
        object C (*x) {
            fn *clone(&*self) { C(self.x) }
        }
        C(Nil()).*clone()
        """
    )
    method = program.objects[0].methods[0]
    assert method.name == "clone"
    term = program.term
    assert isinstance(term, ExprTerm)
    assert isinstance(term.expr, MethodCall)
    assert term.expr.method == "clone"
    assert term.expr.return_kind is ModeKind.MUTATES


def test_parse_method_call_return_prefixes() -> None:
    program = parse(
        """
        let *a = Nil().*make();
        let $b = Nil().$shared();
        a
        """
    )
    first = program.term
    assert isinstance(first, Let)
    first_call = first.expr
    assert isinstance(first_call, MethodCall)
    assert first_call.return_kind is ModeKind.MUTATES
    second = first.body
    assert isinstance(second, Let)
    second_call = second.expr
    assert isinstance(second_call, MethodCall)
    assert second_call.return_kind is ModeKind.SHARES


def test_parse_parenthesized_borrowed_receiver() -> None:
    program = parse(
        """
        let *x = Nil();
        let *y = (&*x).*M();
        y
        """
    )
    first = program.term
    assert isinstance(first, Let)
    second = first.body
    assert isinstance(second, Let)
    call = second.expr
    assert isinstance(call, MethodCall)
    assert isinstance(call.receiver, Borrow)
    assert call.receiver.kind is ModeKind.BORROWS_MUTATES
    assert isinstance(call.receiver.lender, Var)
    assert call.return_kind is ModeKind.MUTATES


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ("object C (*x) {", "expected '}'"),
        ("object C (&x) { }", "requires a 'from <lender>' clause"),
        (
            "object C () { fn &M() { return Nil() } }",
            "method return mode must be persistent",
        ),
        ("object C () { fn M(*self) { Nil() } }", "expected a mode prefix"),
        (
            "object C () { } Nil().m()",
            "method call requires a return mode prefix",
        ),
        (
            "object C () { } Nil().&m()",
            "method call return mode must be persistent",
        ),
        ("object C () { } &", "expected an expression"),
        ("object C () { } *x", "expected an expression"),
        ("let x : mutates = Nil(); x", "expected a mode prefix"),
        ("let *x = @; x", "unexpected character"),
        ("let *x = (Nil(); x", "expected '\\)'"),
        ("let *x Nil(); x", "expected '='"),
        ("match x as y { C return Nil() }", "expected '->'"),
        ("guess x C; x", "expected 'is'"),
        ("swap x at s x", "expected 'with'"),
    ],
)
def test_parse_errors(source: str, fragment: str) -> None:
    with pytest.raises(ParseError, match=fragment):
        parse(source)


def test_return_is_a_term_without_semicolon() -> None:
    program = parse("return Nil()")
    assert isinstance(program.term, ReturnTerm)
    assert isinstance(program.term.expr, Construct)


def test_reserved_words_are_not_user_identifiers() -> None:
    with pytest.raises(ParseError, match="expected a user identifier"):
        parse("object let () { } Nil()")
