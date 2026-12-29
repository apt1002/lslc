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
            a : mutates;
            b : borrows from a
        ) {
            fn M (
                self : borrows,
                x : mutates,
                y : borrows from self,
            ) : shares {
                let q : borrows from self = borrow borrows from self;
                drop q;
                guess x is C;
                match y as z {
                    C -> return self;
                    D -> C(z)
                }
            }
        }
        swap x at b with share y;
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
    assert method.self_mode.kind is ModeKind.BORROWS
    assert method.self_mode.lender is None
    assert method.params[1].mode.lender == "self"
    assert method.return_decl.mode.kind is ModeKind.SHARES

    body = method.body
    assert isinstance(body, Let)
    assert isinstance(body.expr, Borrow)
    assert body.expr.kind is ModeKind.BORROWS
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
        let a : mutates = fix Box(Nil());
        let b : shares = share borrow borrows+shares from a;
        let c : mutates = a.f.g(borrow borrows from a).h;
        drop a.g;
        drop c;
        c
        """
    )
    first = program.term
    assert isinstance(first, Let)
    assert isinstance(first.expr, Fix)
    second = first.body
    assert isinstance(second, Let)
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
    assert len(call.args) == 1
    assert isinstance(call.args[0], Borrow)
    assert isinstance(third.body, DropThen)
    assert isinstance(third.body.source, SlotAccess)
    assert isinstance(third.body.body, DropThen)
    assert isinstance(third.body.body.source, Var)


def test_clone_is_an_ordinary_method_name() -> None:
    program = parse(
        """
        object C (x : mutates) {
            fn clone(self : borrows+mutates) : mutates { C(self.x) }
        }
        C(Nil()).clone()
        """
    )
    method = program.objects[0].methods[0]
    assert method.name == "clone"
    term = program.term
    assert isinstance(term, ExprTerm)
    assert isinstance(term.expr, MethodCall)
    assert term.expr.method == "clone"


@pytest.mark.parametrize(
    ("source", "fragment"),
    [
        ("object C (x : mutates) {", "expected '}'"),
        ("object C (x : borrows) { }", "requires a 'from <lender>' clause"),
        ("object C () { fn M(self : mutates) : borrows { return Nil() } }", "requires a 'from <lender>' clause"),
        ("object C () { } borrow bogus from x", "unknown loan mode"),
        ("object C () { } borrow mutates from x", "requires a loan mode"),
        ("let x : mutates = @; x", "unexpected character"),
        ("let x mutates = Nil(); x", "expected ':'"),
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
