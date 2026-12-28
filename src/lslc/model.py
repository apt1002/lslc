from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ModeKind(str, Enum):
    MUTATES = "mutates"
    SHARES = "shares"
    BORROWS = "borrows"
    BORROWS_MUTATES = "borrows+mutates"
    BORROWS_SHARES = "borrows+shares"

    @property
    def is_persistent(self) -> bool:
        return self in (ModeKind.MUTATES, ModeKind.SHARES)

    @property
    def is_loan(self) -> bool:
        return not self.is_persistent

    @property
    def is_cloneable_mode(self) -> bool:
        return self in (ModeKind.SHARES, ModeKind.BORROWS_SHARES)


@dataclass(frozen=True)
class Mode:
    kind: ModeKind
    lender: str | None = None

    def __post_init__(self) -> None:
        if self.kind.is_persistent and self.lender is not None:
            raise ValueError("persistent modes do not have a lender")

    @property
    def is_persistent(self) -> bool:
        return self.kind.is_persistent

    @property
    def is_loan(self) -> bool:
        return self.kind.is_loan

    def __str__(self) -> str:
        if self.lender is None:
            return self.kind.value
        return f"{self.kind.value} from {self.lender}"


@dataclass(frozen=True)
class CaptureDecl:
    name: str
    mode: Mode
    cloneable_marker: bool = False


@dataclass(frozen=True)
class ParamDecl:
    name: str
    mode: Mode
    cloneable_marker: bool = False


@dataclass(frozen=True)
class ReturnDecl:
    mode: Mode
    cloneable_marker: bool = False

    def __post_init__(self) -> None:
        if not self.mode.is_persistent:
            raise ValueError("method return modes must be persistent")

    @property
    def cloneable(self) -> bool:
        return self.cloneable_marker or self.mode.kind.is_cloneable_mode


class Expr:
    pass


@dataclass(frozen=True)
class Var(Expr):
    name: str


@dataclass(frozen=True)
class Construct(Expr):
    object_name: str
    args: tuple[Expr, ...]


@dataclass(frozen=True)
class MethodCall(Expr):
    receiver: Expr
    method: str
    args: tuple[Expr, ...]


@dataclass(frozen=True)
class SlotAccess(Expr):
    receiver: Expr
    slot: str


@dataclass(frozen=True)
class Clone(Expr):
    source: Expr


@dataclass(frozen=True)
class Fix(Expr):
    source: Expr


@dataclass(frozen=True)
class Share(Expr):
    source: Expr


@dataclass(frozen=True)
class Borrow(Expr):
    kind: ModeKind
    lender: Expr


@dataclass(frozen=True)
class Swap(Expr):
    receiver: Expr
    slot: str
    replacement: Expr


class Term:
    pass


@dataclass(frozen=True)
class Let(Term):
    name: str
    mode: Mode
    expr: Expr
    body: Term


@dataclass(frozen=True)
class DropThen(Term):
    source: Expr
    body: Term


@dataclass(frozen=True)
class ReturnTerm(Term):
    expr: Expr


@dataclass(frozen=True)
class Arm:
    tag: str
    body: Term


@dataclass(frozen=True)
class Match(Term):
    scrutinee: Expr
    binder: str
    arms: tuple[Arm, ...]


@dataclass(frozen=True)
class Guess(Term):
    name: str
    symbol: str
    body: Term


@dataclass(frozen=True)
class ExprTerm(Term):
    expr: Expr


@dataclass(frozen=True)
class MethodDecl:
    name: str
    self_mode: Mode
    params: tuple[ParamDecl, ...]
    return_decl: ReturnDecl
    body: Term
    self_cloneable_marker: bool = False


@dataclass(frozen=True)
class ObjectDecl:
    name: str
    captures: tuple[CaptureDecl, ...]
    methods: tuple[MethodDecl, ...]


@dataclass(frozen=True)
class Program:
    objects: tuple[ObjectDecl, ...]
    term: Term
