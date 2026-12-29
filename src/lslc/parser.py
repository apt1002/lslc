from __future__ import annotations

from dataclasses import dataclass

from .model import (
    Arm,
    Borrow,
    CaptureDecl,
    Construct,
    DropThen,
    Expr,
    ExprTerm,
    Fix,
    Guess,
    Let,
    Match,
    MethodCall,
    MethodDecl,
    Mode,
    ModeKind,
    ObjectDecl,
    ParamDecl,
    Program,
    ReturnDecl,
    ReturnTerm,
    Share,
    SlotAccess,
    Swap,
    Term,
    Var,
)


class ParseError(ValueError):
    pass


@dataclass(frozen=True)
class Token:
    kind: str
    text: str
    line: int
    column: int


_PUNCTUATION = set("(){}[];:,=.")
_MODE_PREFIXES = {
    "*": ModeKind.MUTATES,
    "$": ModeKind.SHARES,
    "&": ModeKind.BORROWS,
    "&*": ModeKind.BORROWS_MUTATES,
    "&$": ModeKind.BORROWS_SHARES,
}
_RESERVED = {
    "object",
    "fn",
    "let",
    "return",
    "match",
    "as",
    "guess",
    "is",
    "drop",
    "fix",
    "swap",
    "at",
    "with",
    "from",
    "self",
}


def _is_word_start(ch: str) -> bool:
    return ch.isalpha() or ch == "_"


def _is_word_part(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def lex(source: str) -> list[Token]:
    tokens: list[Token] = []
    index = 0
    line = 1
    column = 1

    def advance(count: int = 1) -> str:
        nonlocal index, line, column
        text = source[index : index + count]
        for ch in text:
            if ch == "\n":
                line += 1
                column = 1
            else:
                column += 1
        index += count
        return text

    while index < len(source):
        ch = source[index]
        if ch.isspace():
            advance()
            continue
        if source.startswith("//", index):
            while index < len(source) and source[index] != "\n":
                advance()
            continue
        if source.startswith("->", index):
            tokens.append(Token("->", "->", line, column))
            advance(2)
            continue
        if ch in _PUNCTUATION:
            tokens.append(Token(ch, ch, line, column))
            advance()
            continue
        if ch in "*$&":
            start_line = line
            start_column = column
            if (
                ch == "&"
                and index + 1 < len(source)
                and source[index + 1] in "*$"
            ):
                text = advance(2)
            else:
                text = advance()
            tokens.append(Token(text, text, start_line, start_column))
            continue
        if _is_word_start(ch):
            start = index
            start_line = line
            start_column = column
            while index < len(source) and _is_word_part(source[index]):
                advance()
            text = source[start:index]
            tokens.append(Token("word", text, start_line, start_column))
            continue
        raise ParseError(
            f"unexpected character {ch!r} at line {line}, column {column}"
        )

    tokens.append(Token("eof", "", line, column))
    return tokens


class Parser:
    def __init__(self, tokens: list[Token]) -> None:
        self.tokens = tokens
        self.index = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.index]

    def error(self, message: str) -> ParseError:
        token = self.current
        return ParseError(
            f"{message} at line {token.line}, column {token.column}"
        )

    def peek_text(self, text: str) -> bool:
        return self.current.text == text

    def accept_text(self, text: str) -> bool:
        if self.peek_text(text):
            self.index += 1
            return True
        return False

    def expect_text(self, text: str) -> None:
        if not self.accept_text(text):
            raise self.error(f"expected {text!r}")

    def expect_word(self, text: str | None = None) -> str:
        token = self.current
        if token.kind != "word" or (
            text is not None and token.text != text
        ):
            expectation = "an identifier" if text is None else repr(text)
            raise self.error(f"expected {expectation}")
        self.index += 1
        return token.text

    def expect_ident(self) -> str:
        token = self.current
        if token.kind != "word" or token.text in _RESERVED:
            raise self.error("expected a user identifier")
        self.index += 1
        return token.text

    def expect_name(self) -> str:
        token = self.current
        if token.kind != "word":
            raise self.error("expected a name")
        self.index += 1
        return token.text

    def parse_mode_prefix(self) -> ModeKind:
        token = self.current
        kind = _MODE_PREFIXES.get(token.text)
        if kind is None:
            raise self.error("expected a mode prefix")
        self.index += 1
        return kind

    def finish_binder(
        self, kind: ModeKind, *, allow_omitted_lender: bool
    ) -> Mode:
        if kind.is_persistent:
            return Mode(kind)
        if self.accept_text("from"):
            lender = (
                "self" if self.accept_text("self") else self.expect_ident()
            )
            return Mode(kind, lender)
        if allow_omitted_lender:
            return Mode(kind)
        raise self.error(
            f"loan mode {kind.value!r} requires a 'from <lender>' clause"
        )

    def parse_binder(self, *, allow_omitted_lender: bool) -> tuple[str, Mode]:
        kind = self.parse_mode_prefix()
        name = self.expect_ident()
        mode = self.finish_binder(
            kind, allow_omitted_lender=allow_omitted_lender
        )
        return name, mode

    def parse_program(self) -> Program:
        objects: list[ObjectDecl] = []
        while self.peek_text("object"):
            objects.append(self.parse_object())
        term = self.parse_term()
        self.accept_text(";")
        if self.current.kind != "eof":
            raise self.error("expected end of program")
        return Program(tuple(objects), term)

    def parse_object(self) -> ObjectDecl:
        self.expect_word("object")
        name = self.expect_ident()
        self.expect_text("(")
        captures: list[CaptureDecl] = []
        if not self.peek_text(")"):
            while True:
                capture_name, mode = self.parse_binder(
                    allow_omitted_lender=False
                )
                captures.append(CaptureDecl(capture_name, mode))
                if not self.accept_text(";"):
                    break
                if self.peek_text(")"):
                    break
        self.expect_text(")")
        self.expect_text("{")
        methods: list[MethodDecl] = []
        while self.peek_text("fn"):
            methods.append(self.parse_method())
        self.expect_text("}")
        return ObjectDecl(name, tuple(captures), tuple(methods))

    def parse_method(self) -> MethodDecl:
        self.expect_word("fn")
        return_kind = self.parse_mode_prefix()
        if not return_kind.is_persistent:
            raise self.error("method return mode must be persistent")
        name = self.expect_ident()
        self.expect_text("(")
        self_kind = self.parse_mode_prefix()
        self.expect_word("self")
        self_mode = self.finish_binder(
            self_kind, allow_omitted_lender=True
        )
        params: list[ParamDecl] = []
        while self.accept_text(","):
            if self.peek_text(")"):
                break
            param_name, mode = self.parse_binder(allow_omitted_lender=True)
            params.append(ParamDecl(param_name, mode))
        self.expect_text(")")
        self.expect_text("{")
        body = self.parse_term()
        self.expect_text("}")
        return MethodDecl(
            name,
            self_mode,
            tuple(params),
            ReturnDecl(Mode(return_kind)),
            body,
        )

    def parse_term(self) -> Term:
        if self.peek_text("let"):
            self.expect_word("let")
            name, mode = self.parse_binder(allow_omitted_lender=False)
            self.expect_text("=")
            expr = self.parse_expr()
            self.expect_text(";")
            body = self.parse_term()
            return Let(name, mode, expr, body)
        if self.peek_text("drop"):
            self.expect_word("drop")
            source = self.parse_expr()
            self.expect_text(";")
            return DropThen(source, self.parse_term())
        if self.peek_text("return"):
            self.expect_word("return")
            return ReturnTerm(self.parse_expr())
        if self.peek_text("match"):
            self.expect_word("match")
            scrutinee = self.parse_expr()
            self.expect_word("as")
            binder = self.expect_ident()
            self.expect_text("{")
            arms: list[Arm] = []
            if not self.peek_text("}"):
                while True:
                    tag = self.expect_ident()
                    self.expect_text("->")
                    body = self.parse_term()
                    arms.append(Arm(tag, body))
                    if not self.accept_text(";"):
                        break
                    if self.peek_text("}"):
                        break
            self.expect_text("}")
            return Match(scrutinee, binder, tuple(arms))
        if self.peek_text("guess"):
            self.expect_word("guess")
            name = self.expect_ident()
            self.expect_word("is")
            symbol = self.expect_ident()
            self.expect_text(";")
            return Guess(name, symbol, self.parse_term())
        return ExprTerm(self.parse_expr())

    def parse_expr(self) -> Expr:
        if self.peek_text("fix"):
            self.expect_word("fix")
            return Fix(self.parse_expr())
        if self.peek_text("$"):
            self.index += 1
            return Share(self.parse_expr())
        if self.current.text in ("&", "&*", "&$"):
            kind = self.parse_mode_prefix()
            return Borrow(kind, self.parse_expr())
        if self.peek_text("swap"):
            self.expect_word("swap")
            receiver = self.parse_expr()
            self.expect_word("at")
            slot = self.expect_ident()
            self.expect_word("with")
            replacement = self.parse_expr()
            return Swap(receiver, slot, replacement)
        return self.parse_postfix()

    def parse_postfix(self) -> Expr:
        expr = self.parse_primary()
        while self.accept_text("."):
            if self.current.text in _MODE_PREFIXES:
                return_kind = self.parse_mode_prefix()
                if not return_kind.is_persistent:
                    raise self.error(
                        "method call return mode must be persistent"
                    )
                name = self.expect_ident()
                self.expect_text("(")
                args = self.parse_arg_list_after_open()
                expr = MethodCall(expr, name, return_kind, args)
            else:
                name = self.expect_ident()
                if self.peek_text("("):
                    raise self.error(
                        "method call requires a return mode prefix"
                    )
                expr = SlotAccess(expr, name)
        return expr

    def parse_primary(self) -> Expr:
        if self.accept_text("("):
            expr = self.parse_expr()
            self.expect_text(")")
            return expr
        if self.current.kind == "word":
            if (
                self.current.text in _RESERVED
                and self.current.text != "self"
            ):
                raise self.error("expected a user identifier")
            name = self.expect_name()
            if self.accept_text("("):
                args = self.parse_arg_list_after_open()
                return Construct(name, args)
            return Var(name)
        raise self.error("expected an expression")

    def parse_arg_list_after_open(self) -> tuple[Expr, ...]:
        args: list[Expr] = []
        if not self.peek_text(")"):
            while True:
                args.append(self.parse_expr())
                if not self.accept_text(","):
                    break
        self.expect_text(")")
        return tuple(args)


def parse_program(source: str) -> Program:
    return Parser(lex(source)).parse_program()
