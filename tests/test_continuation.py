from __future__ import annotations

import pytest

from lslc.continuation import (
    EMPTY_BRANCH,
    Binding,
    BorrowOp,
    Case,
    ConstructOp,
    ContProgram,
    ContinuationError,
    CopyOp,
    DemoteOp,
    DerefOp,
    DiscardOp,
    DropOp,
    FixOp,
    GuessOp,
    Halt,
    Jump,
    PivotOp,
    Sequence,
    Shape,
    ShareOp,
    SlotDecl,
    SwapOp,
    apply_op,
    borrow_allows,
    check_continuation_program,
    check_command,
    format_cont_program,
    is_leaf,
    is_branch_clear,
    is_branch_mutably_clear,
    is_mutably_clear,
    prepend_ops,
    realize,
    resolved_branch,
    shape_context,
    validate_context,
    validate_shape,
)
from lslc.model import Mode, ModeKind


M = ModeKind.MUTATES
S = ModeKind.SHARES
B = ModeKind.BORROWS
BM = ModeKind.BORROWS_MUTATES
BS = ModeKind.BORROWS_SHARES


def mutates() -> Mode:
    return Mode(M)


def shares() -> Mode:
    return Mode(S)


def borrows(lender: str) -> Mode:
    return Mode(B, lender)


def borrows_mutates(lender: str) -> Mode:
    return Mode(BM, lender)


def borrows_shares(lender: str) -> Mode:
    return Mode(BS, lender)


def binding(
    mode: Mode,
    symbol: str | None = None,
    branch: str | None = None,
) -> Binding:
    return Binding(mode, symbol, branch)


def shapes(*items: Shape) -> dict[str, Shape]:
    return {shape.symbol: shape for shape in items}


LEAF = Shape("%Leaf", ())
ONE = Shape("%One", (SlotDecl("v", mutates()),))
PAIR = Shape(
    "%Pair",
    (
        SlotDecl("a", mutates()),
        SlotDecl("b", mutates()),
    ),
)
SHARED_ONE = Shape("%SharedOne", (SlotDecl("v", shares()),))
WRAP = Shape(
    "%Wrap",
    (
        SlotDecl("base", mutates()),
        SlotDecl("part", borrows("base")),
    ),
)
WRAP_DEEP = Shape(
    "%WrapDeep",
    (
        SlotDecl("base", mutates()),
        SlotDecl("part", borrows("base")),
        SlotDecl("deep", borrows("part")),
    ),
)


def test_validate_shape_rejects_bad_declarations() -> None:
    validate_shape(PAIR)
    validate_shape(WRAP)
    with pytest.raises(ContinuationError, match="twice"):
        validate_shape(Shape("%Dup", (SlotDecl("a", mutates()), SlotDecl("a", shares()))))
    with pytest.raises(ContinuationError, match="empty slot"):
        validate_shape(Shape("%EmptySlot", (SlotDecl("", mutates()),)))
    with pytest.raises(ContinuationError, match="has no lender"):
        validate_shape(Shape("%NoLender", (SlotDecl("a", Mode(B)),)))
    with pytest.raises(ContinuationError, match="non-earlier slot"):
        validate_shape(
            Shape(
                "%Later",
                (
                    SlotDecl("a", borrows("b")),
                    SlotDecl("b", mutates()),
                ),
            )
        )
    with pytest.raises(ContinuationError, match="non-mutable indirect lender"):
        validate_shape(
            Shape(
                "%BadMutable",
                (
                    SlotDecl("root", shares()),
                    SlotDecl("mid", borrows("root")),
                    SlotDecl("bad", borrows_mutates("mid")),
                ),
            )
        )


def test_validate_context_rules() -> None:
    validate_context(
        {
            "r": binding(mutates(), "%Leaf"),
            "b": binding(borrows("r"), "%Leaf"),
            "s": binding(shares(), "%Leaf"),
            "bs": binding(borrows_shares("s"), "%Leaf"),
        }
    )
    with pytest.raises(ContinuationError, match="no lender"):
        validate_context({"x": binding(Mode(B))})
    with pytest.raises(ContinuationError, match="borrows from itself"):
        validate_context({"x": binding(borrows("x"))})
    with pytest.raises(ContinuationError, match="missing binding"):
        validate_context({"x": binding(borrows("missing"))})
    with pytest.raises(ContinuationError, match="lender cycle"):
        validate_context(
            {
                "x": binding(borrows("y")),
                "y": binding(borrows("x")),
            }
        )
    validate_context({"s": binding(shares(), None)})
    with pytest.raises(ContinuationError, match="branch label"):
        validate_context(
            {"r": binding(mutates(), None, EMPTY_BRANCH)}
        )
    with pytest.raises(ContinuationError, match="non-mutable ancestor"):
        validate_context(
            {
                "s": binding(shares(), None),
                "b": binding(borrows("s")),
                "m": binding(borrows_mutates("b")),
            }
        )


def test_context_helpers() -> None:
    ctx = {
        "r": binding(mutates(), "%Leaf"),
        "p": binding(borrows("r"), None),
        "m": binding(borrows_mutates("p"), None),
    }
    assert is_leaf(ctx, "m")
    assert not is_leaf(ctx, "r")
    assert not is_mutably_clear(ctx, "r")
    assert not is_mutably_clear(ctx, "p")
    assert is_mutably_clear(ctx, "m")
    clear = {
        "r": binding(mutates()),
        "p": binding(borrows("r")),
    }
    assert is_mutably_clear(clear, "r")
    assert not is_leaf(clear, "r")

    branched = {
        "p": binding(borrows("r"), None, EMPTY_BRANCH),
        "left": binding(borrows_mutates("p"), None, "left"),
        "deep": binding(borrows("left"), None, "tail"),
        "right": binding(borrows("p"), None, "right"),
    }
    assert resolved_branch(branched, "p", "left") == "left"
    assert resolved_branch(branched, "p", "deep") == "left"
    assert resolved_branch(branched, "p", "right") == "right"
    assert not is_branch_clear(branched, "p", "left")
    assert is_branch_clear(branched, "p", "other")
    assert not is_branch_mutably_clear(branched, "p", "left")
    assert is_branch_mutably_clear(branched, "p", "other")
    unknown = {"p": binding(borrows("r")), "q": binding(borrows("p"))}
    assert resolved_branch(unknown, "p", "q") is None
    assert not is_branch_clear(unknown, "p", "left")


def test_shape_context_and_realization() -> None:
    shape = Shape(
        "%Node",
        (
            SlotDecl("root", mutates()),
            SlotDecl("view", borrows("root")),
            SlotDecl("shared", shares()),
        ),
    )
    ctx = shape_context(shape, selector="view", target_symbol="%Leaf")
    assert ctx["view"].symbol == "%Leaf"
    assert ctx["root"].symbol is None

    reordered = {
        "q": binding(shares(), None),
        "p": binding(borrows("r"), None),
        "r": binding(mutates(), None),
    }
    mapping = realize(reordered, shape)
    assert mapping == {"root": "r", "view": "p", "shared": "q"}
    assert mapping["view"] == "p"
    assert mapping["shared"] == "q"
    assert mapping["root"] == "r"

    with pytest.raises(ContinuationError, match="does not realize"):
        realize({"r": binding(shares(), None),
                 "p": binding(borrows("r"), None),
                 "q": binding(shares(), None)}, shape)
    with pytest.raises(ContinuationError, match="does not realize"):
        realize({"r": binding(mutates(), None),
                 "p": binding(borrows("other"), None),
                 "q": binding(shares(), None)}, shape)
    with pytest.raises(ContinuationError, match="does not realize"):
        realize({"r": binding(mutates(), None)}, shape)


def test_borrow_mode_table() -> None:
    assert borrow_allows(M, B)
    assert borrow_allows(M, BM)
    assert not borrow_allows(M, S)
    assert not borrow_allows(M, BS)
    assert borrow_allows(S, B)
    assert borrow_allows(S, BS)
    assert not borrow_allows(S, BM)
    assert borrow_allows(B, B)
    assert not borrow_allows(B, BM)
    assert not borrow_allows(B, BS)
    assert borrow_allows(BM, B)
    assert borrow_allows(BM, BM)
    assert borrow_allows(BS, B)
    assert borrow_allows(BS, BS)


def test_construct_moves_whole_trees() -> None:
    leaf = binding(mutates(), "%Leaf")
    root = binding(mutates(), "%Leaf")
    view = binding(borrows("root"), None)
    deep = binding(borrows("view"), None)
    ctx = {"root": root, "view": view, "deep": deep}
    mapping = shapes(LEAF, WRAP_DEEP)
    result = apply_op(
        ctx,
        ConstructOp(
            "node",
            "%WrapDeep",
            (("base", "root"), ("part", "view"), ("deep", "deep")),
        ),
        mapping,
    )
    assert set(result) == {"node"}
    assert result["node"] == binding(mutates(), "%WrapDeep")

    unwrapped = apply_op(
        {"a": leaf},
        ConstructOp("leaf", "%Leaf", ()),
        mapping,
    )
    assert unwrapped["leaf"].mode.kind is M
    assert unwrapped["leaf"].symbol == "%Leaf"


@pytest.mark.parametrize(
    ("ctx", "op", "message"),
    [
        ({}, ConstructOp("x", "%Missing", ()), "does not exist"),
        ({"x": binding(mutates())}, ConstructOp("x", "%Leaf", ()), "not fresh"),
        (
            {"a": binding(mutates()), "b": binding(mutates())},
            ConstructOp("x", "%Pair", (("a", "a"), ("a", "b"))),
            "supplied twice",
        ),
        (
            {"a": binding(mutates())},
            ConstructOp("x", "%Pair", (("a", "a"),)),
            "slots do not match",
        ),
        (
            {"a": binding(mutates()), "b": binding(mutates())},
            ConstructOp("x", "%Pair", (("a", "a"), ("b", "a"))),
            "not distinct",
        ),
        (
            {"a": binding(shares()), "b": binding(mutates())},
            ConstructOp("x", "%Pair", (("a", "a"), ("b", "b"))),
            "wrong mode",
        ),
        (
            {"base": binding(mutates(), None),
             "part": binding(borrows("other"), None)},
            ConstructOp("x", "%Wrap", (("base", "base"), ("part", "part"))),
            "does not borrow from",
        ),
        (
            {"root": binding(mutates(), "%Leaf"),
             "view": binding(borrows("root"), None)},
            ConstructOp("x", "%One", (("v", "root"),)),
            "whole tree",
        ),
    ],
)
def test_construct_rejections(ctx, op, message) -> None:
    with pytest.raises(ContinuationError, match=message):
        apply_op(ctx, op, shapes(LEAF, PAIR, WRAP, ONE))


def test_borrow_positive_cases() -> None:
    mapping = shapes()
    ctx = {
        "m": binding(mutates(), "%Leaf"),
        "s": binding(shares(), "%Leaf"),
    }
    got = apply_op(ctx, BorrowOp("r", B, "m"), mapping)
    assert got["r"] == binding(borrows("m"), "%Leaf", EMPTY_BRANCH)
    got = apply_op(ctx, BorrowOp("r", BM, "m"), mapping)
    assert got["r"].mode == borrows_mutates("m")
    assert got["r"].branch == EMPTY_BRANCH
    got = apply_op(ctx, BorrowOp("r", BS, "s"), mapping)
    assert got["r"] == binding(borrows_shares("s"), "%Leaf", EMPTY_BRANCH)
    got = apply_op(ctx, BorrowOp("r", B, "s"), mapping)
    assert got["r"] == binding(borrows("s"), "%Leaf", EMPTY_BRANCH)

    reborrow = {
        "root": binding(mutates(), None),
        "bm": binding(borrows_mutates("root"), "%Leaf"),
    }
    assert apply_op(reborrow, BorrowOp("r", BM, "bm"), mapping)["r"].mode == borrows_mutates("bm")
    assert apply_op(reborrow, BorrowOp("r", BM, "bm"), mapping)["r"].branch == EMPTY_BRANCH
    assert apply_op(reborrow, BorrowOp("r", B, "bm"), mapping)["r"].mode == borrows("bm")
    shared_reborrow = {
        "root": binding(shares(), None),
        "bs": binding(borrows_shares("root"), "%Leaf"),
    }
    assert apply_op(shared_reborrow, BorrowOp("r", BS, "bs"), mapping)["r"].mode == borrows_shares("bs")
    assert apply_op(shared_reborrow, BorrowOp("r", B, "bs"), mapping)["r"].mode == borrows("bs")


@pytest.mark.parametrize(
    ("ctx", "op", "message"),
    [
        ({"m": binding(mutates())}, BorrowOp("m", B, "m"), "not fresh"),
        ({}, BorrowOp("r", B, "missing"), "does not exist"),
        (
            {"m": binding(mutates()), "r": binding(borrows("m"))},
            BorrowOp("q", B, "m"),
            "not a leaf",
        ),
        ({"s": binding(shares())}, BorrowOp("r", BM, "s"), "cannot borrow"),
        ({"m": binding(mutates())}, BorrowOp("r", BS, "m"), "cannot borrow"),
        ({"b": binding(borrows("root"))}, BorrowOp("r", BM, "b"), "cannot borrow"),
        ({"m": binding(mutates())}, BorrowOp("r", M, "m"), "loan mode"),
    ],
)
def test_borrow_rejections(ctx, op, message) -> None:
    with pytest.raises(ContinuationError, match=message):
        apply_op(ctx, op, shapes())


def test_copy_rules() -> None:
    mapping = shapes()
    ctx = {
        "m": binding(mutates()),
        "r": binding(borrows("m"), "%Leaf"),
        "s": binding(shares(), None),
        "bs": binding(borrows_shares("s"), "%Leaf"),
    }
    got = apply_op(ctx, CopyOp("r2", "r"), mapping)
    assert got["r2"] == binding(borrows("m"), "%Leaf")
    assert got["r"] == ctx["r"]
    got = apply_op(ctx, CopyOp("bs2", "bs"), mapping)
    assert got["bs2"] == binding(borrows_shares("s"), "%Leaf")
    branched = {"m": binding(mutates()),
                "r": binding(borrows("m"), "%Leaf", "left")}
    assert apply_op(branched, CopyOp("r2", "r"), mapping)["r2"].branch == "left"

    with pytest.raises(ContinuationError, match="copyable loan"):
        apply_op({"m": binding(mutates())}, CopyOp("c", "m"), mapping)
    with pytest.raises(ContinuationError, match="copyable loan"):
        apply_op({"bm": binding(borrows_mutates("m"))}, CopyOp("c", "bm"), mapping)
    with pytest.raises(ContinuationError, match="not a leaf"):
        apply_op(
            {"m": binding(mutates()), "r": binding(borrows("m")),
             "q": binding(borrows("r"))},
            CopyOp("c", "r"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="not fresh"):
        apply_op(ctx, CopyOp("r", "r"), mapping)


DEREF_SHAPE = Shape(
    "%DerefShape",
    (
        SlotDecl("m", mutates()),
        SlotDecl("s", shares()),
        SlotDecl("b", borrows("m")),
        SlotDecl("bs", borrows_shares("s")),
    ),
)
DIRTY_SHAPE = Shape(
    "%DirtyShape",
    (
        SlotDecl("m", mutates()),
        SlotDecl("bm", borrows_mutates("m")),
    ),
)
MUTABLE_LEAF_SHAPE = Shape("%MutableLeafShape", (SlotDecl("leaf", mutates()),))
SHARES_LEAF_SHAPE = Shape("%SharesLeafShape", (SlotDecl("s", shares()),))


def test_deref_rules() -> None:
    mapping = shapes(
        DEREF_SHAPE,
        DIRTY_SHAPE,
        MUTABLE_LEAF_SHAPE,
        SHARES_LEAF_SHAPE,
        PAIR,
    )
    root = binding(mutates(), "%DerefShape")
    source = binding(borrows("root"), "%DerefShape")
    ctx = {"root": root, "src": source}
    got = apply_op(ctx, DerefOp("x", "src", "m", B), mapping)
    assert got["x"] == binding(borrows("src"), None, "m")
    got = apply_op(ctx, DerefOp("x", "src", "bs", B), mapping)
    assert got["x"].mode == borrows("src")
    got = apply_op(ctx, DerefOp("x", "src", "s", BS), mapping)
    assert got["x"] == binding(borrows_shares("src"), None, "s")
    got = apply_op(ctx, DerefOp("x", "src", "bs", BS), mapping)
    assert got["x"].mode.kind is BS

    mutable_source = {"root": root, "src": binding(borrows_mutates("root"), "%MutableLeafShape")}
    got = apply_op(mutable_source, DerefOp("x", "src", "leaf", BM), mapping)
    assert got["x"].mode == borrows_mutates("src")

    nonleaf_source = {
        "root": root,
        "src": binding(borrows("root"), "%DerefShape"),
        "copy": binding(borrows("src"), None),
    }
    got = apply_op(nonleaf_source, DerefOp("x", "src", "m", B), mapping)
    assert got["x"].mode == borrows("src")

    disjoint = {
        "root": root,
        "src": binding(borrows_mutates("root"), "%Pair", EMPTY_BRANCH),
        "left": binding(borrows_mutates("src"), None, "a"),
    }
    got = apply_op(disjoint, DerefOp("x", "src", "b", BM), mapping)
    assert got["x"] == binding(borrows_mutates("src"), None, "b")
    with pytest.raises(ContinuationError, match="not clear in the selected branch"):
        apply_op(disjoint, DerefOp("x", "src", "a", BM), mapping)
    read_other = apply_op(disjoint, DerefOp("x", "src", "b", B), mapping)
    assert read_other["x"] == binding(borrows("src"), None, "b")

    deeper = {
        "root": root,
        "src": binding(borrows_mutates("root"), "%Pair", EMPTY_BRANCH),
        "left": binding(borrows_mutates("src"), "%Pair", "a"),
        "deep": binding(borrows_mutates("left"), None, "a"),
    }
    got = apply_op(deeper, DerefOp("x", "left", "b", BM), mapping)
    assert got["x"] == binding(borrows_mutates("left"), None, "b")

    dirty_source = {
        "root": root,
        "src": binding(borrows("root"), "%DirtyShape"),
        "mutable": binding(borrows_mutates("src"), None),
    }
    with pytest.raises(ContinuationError, match="source is not mutably clear"):
        apply_op(dirty_source, DerefOp("x", "src", "m", B), mapping)

    with pytest.raises(ContinuationError, match="target slot is not mutably clear"):
        apply_op(
            {"root": root, "src": binding(borrows("root"), "%DirtyShape")},
            DerefOp("x", "src", "m", B),
            mapping,
        )
    with pytest.raises(ContinuationError, match="requires a shared slot"):
        apply_op(ctx, DerefOp("x", "src", "m", BS), mapping)
    with pytest.raises(ContinuationError, match="requires a mutable loan"):
        apply_op(ctx, DerefOp("x", "src", "m", BM), mapping)
    with pytest.raises(ContinuationError, match="not clear in the selected branch"):
        apply_op(
            {"root": root, "src": binding(borrows_mutates("root"), "%DerefShape"),
             "read": binding(borrows("src"))},
            DerefOp("x", "src", "m", BM),
            mapping,
        )
    with pytest.raises(ContinuationError, match="leaf target slot"):
        apply_op(
            {"root": root, "src": binding(borrows_mutates("root"), "%DirtyShape")},
            DerefOp("x", "src", "m", BM),
            mapping,
        )
    with pytest.raises(ContinuationError, match="mutable slot"):
        apply_op(
            {"root": root,
             "src": binding(borrows_mutates("root"), "%SharesLeafShape")},
            DerefOp("x", "src", "s", BM),
            mapping,
        )


@pytest.mark.parametrize(
    ("ctx", "op", "message"),
    [
        ({}, DerefOp("x", "missing", "m", B), "does not exist"),
        ({"p": binding(mutates())}, DerefOp("x", "p", "m", B), "source must be a loan"),
        ({"p": binding(borrows("root"))}, DerefOp("x", "p", "m", B), "no known symbol"),
        (
            {"p": binding(borrows("root"), "%Nope")},
            DerefOp("x", "p", "m", B),
            "shape .* does not exist",
        ),
        (
            {"p": binding(borrows("root"), "%DerefShape")},
            DerefOp("x", "p", "missing", B),
            "has no slot",
        ),
        (
            {"p": binding(borrows("root"), "%DerefShape")},
            DerefOp("x", "p", "m", M),
            "invalid loan mode",
        ),
    ],
)
def test_deref_rejections(ctx, op, message) -> None:
    with pytest.raises(ContinuationError, match=message):
        apply_op(ctx, op, shapes(DEREF_SHAPE))


SWAP_LEAF = Shape(
    "%SwapLeaf",
    (
        SlotDecl("a", mutates()),
        SlotDecl("b", shares()),
    ),
)
SWAP_NONLEAF = Shape(
    "%SwapNonleaf",
    (
        SlotDecl("a", mutates()),
        SlotDecl("view", borrows("a")),
    ),
)


def test_swap_rules() -> None:
    mapping = shapes(SWAP_LEAF, SWAP_NONLEAF)
    root = binding(mutates(), "%SwapLeaf")
    receiver = binding(borrows_mutates("root"), "%SwapLeaf")
    replacement = binding(mutates(), "%Leaf")
    ctx = {"root": root, "recv": receiver, "repl": replacement}
    got = apply_op(ctx, SwapOp("old", "recv", "a", "repl"), mapping)
    assert set(got) == {"root", "recv", "old"}
    assert got["recv"] == receiver
    assert got["root"] == root
    assert got["old"] == binding(mutates(), None)

    shared_replacement = binding(shares(), "%Leaf")
    got = apply_op(
        {"root": root, "recv": receiver, "repl": shared_replacement},
        SwapOp("old", "recv", "b", "repl"),
        mapping,
    )
    assert got["old"] == binding(shares(), None)
    with pytest.raises(ContinuationError, match="receiver must be a borrows\\+mutates"):
        apply_op(
            {"root": root, "recv": binding(borrows("root")),
             "repl": replacement},
            SwapOp("old", "recv", "a", "repl"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="not clear in the selected branch"):
        apply_op(
            {"root": root, "recv": receiver, "repl": replacement,
             "extra": binding(borrows("recv"))},
            SwapOp("old", "recv", "a", "repl"),
            mapping,
        )
    got = apply_op(
        {"root": root, "recv": receiver, "repl": replacement,
         "extra": binding(borrows("recv"), None, "b")},
        SwapOp("old", "recv", "a", "repl"),
        mapping,
    )
    assert set(got) == {"root", "recv", "extra", "old"}
    with pytest.raises(ContinuationError, match="receiver has no known symbol"):
        apply_op(
            {"root": root, "recv": binding(borrows_mutates("root")),
             "repl": replacement},
            SwapOp("old", "recv", "a", "repl"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="target slot must be persistent"):
        apply_op(
            {"root": root, "recv": binding(borrows_mutates("root"), "%SwapNonleaf"),
             "repl": binding(mutates(), None)},
            SwapOp("old", "recv", "view", "repl"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="target slot must be a leaf"):
        apply_op(
            {"root": root,
             "recv": binding(borrows_mutates("root"), "%SwapNonleaf"),
             "repl": replacement},
            SwapOp("old", "recv", "a", "repl"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="not a leaf"):
        apply_op(
            {"root": root, "recv": receiver,
             "repl": replacement, "q": binding(borrows("repl"))},
            SwapOp("old", "recv", "a", "repl"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="wrong mode"):
        apply_op(
            {"root": root, "recv": receiver, "repl": shared_replacement},
            SwapOp("old", "recv", "a", "repl"),
            mapping,
        )


def test_demote_fix_and_share_rules() -> None:
    mapping = shapes()
    ctx = {
        "m": binding(mutates(), "%Leaf"),
        "bm": binding(borrows_mutates("m"), "%Leaf"),
        "s": binding(shares(), None),
        "bs": binding(borrows_shares("s"), "%Leaf"),
    }
    got = apply_op(ctx, DemoteOp("bm"), mapping)
    assert got["bm"] == binding(borrows("m"), "%Leaf")
    got = apply_op(ctx, DemoteOp("bs"), mapping)
    assert got["bs"] == binding(borrows("s"), "%Leaf")
    got = apply_op({"m": binding(mutates(), "%Leaf")}, FixOp("m"), mapping)
    assert got["m"] == binding(shares(), "%Leaf")
    got = apply_op(
        {"s": binding(shares(), None),
         "bs": binding(borrows_shares("s"), None)},
        ShareOp("bs"),
        mapping,
    )
    assert got["bs"] == binding(shares(), None)

    with pytest.raises(ContinuationError, match="requires a strong loan"):
        apply_op({"r": binding(borrows("m"))}, DemoteOp("r"), mapping)
    with pytest.raises(ContinuationError, match="not a leaf"):
        apply_op(
            {"bm": binding(borrows_mutates("m")),
             "q": binding(borrows("bm"))},
            DemoteOp("bm"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="requires a mutates binding"):
        apply_op({"x": binding(shares(), None)}, FixOp("x"), mapping)
    with pytest.raises(ContinuationError, match="requires a borrows\\+shares"):
        apply_op({"x": binding(borrows("m"))}, ShareOp("x"), mapping)


def test_discard_splices_branch_labels() -> None:
    ctx = {
        "root": binding(mutates(), "%Pair"),
        "p": binding(borrows_mutates("root"), "%Pair", EMPTY_BRANCH),
        "middle": binding(borrows_mutates("p"), "%Pair", "a"),
        "deep": binding(borrows_mutates("middle"), None, "b"),
    }
    got = apply_op(ctx, DiscardOp("middle"), shapes(PAIR))
    assert got["deep"].mode == borrows_mutates("p")
    assert got["deep"].branch == "a"

    same_target = {
        "root": binding(mutates(), "%Pair"),
        "p": binding(borrows_mutates("root"), "%Pair", EMPTY_BRANCH),
        "middle": binding(borrows("p"), "%Pair", EMPTY_BRANCH),
        "deep": binding(borrows("middle"), None, "b"),
    }
    got = apply_op(same_target, DiscardOp("middle"), shapes(PAIR))
    assert got["deep"].mode == borrows("p")
    assert got["deep"].branch == "b"


def test_guess_rules() -> None:
    mapping = shapes()
    ctx = {
        "root": binding(mutates()),
        "x": binding(borrows("root"), None),
    }
    got = apply_op(ctx, GuessOp("x", "%Leaf"), mapping)
    assert got["x"] == binding(borrows("root"), "%Leaf")
    with pytest.raises(ContinuationError, match="already has a symbol"):
        apply_op(got, GuessOp("x", "%Leaf"), mapping)
    with pytest.raises(ContinuationError, match="does not exist"):
        apply_op(ctx, GuessOp("missing", "%Leaf"), mapping)


def test_pivot_rules() -> None:
    node_a = Shape(
        "%NodeA",
        (
            SlotDecl("a", mutates()),
            SlotDecl("p", borrows("a")),
        ),
    )
    node_b = Shape("%NodeB", (SlotDecl("b", mutates()),))
    mapping = shapes(node_a, node_b, LEAF)
    ctx = {
        "u": binding(mutates(), "%NodeA"),
        "b": binding(mutates(), "%Leaf"),
    }
    got = apply_op(ctx, PivotOp("u", "old", "%NodeB"), mapping)
    assert got["a"] == binding(mutates(), None)
    assert got["p"] == binding(borrows("a"), None)
    assert got["old"] == binding(mutates(), "%NodeB")
    assert "u" not in got and "b" not in got

    back = apply_op(
        {"a": binding(mutates()), "p": binding(borrows("a")),
         "old": binding(mutates(), "%NodeB")},
        PivotOp("old", "again", "%NodeA"),
        mapping,
    )
    assert back["b"] == binding(mutates(), None)
    assert back["again"] == binding(mutates(), "%NodeA")

    with pytest.raises(ContinuationError, match="source must be persistent mutates"):
        apply_op({"u": binding(borrows_mutates("r"))}, PivotOp("u", "old", "%NodeB"), mapping)
    with pytest.raises(ContinuationError, match="not a leaf"):
        apply_op(
            {"u": binding(mutates(), "%NodeA"),
             "b": binding(mutates(), "%Leaf"),
             "q": binding(borrows("u"))},
            PivotOp("u", "old", "%NodeB"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="no known symbol"):
        apply_op(
            {"u": binding(mutates()), "b": binding(mutates(), None)},
            PivotOp("u", "old", "%NodeB"),
            mapping,
        )
    with pytest.raises(ContinuationError, match="collides with a target slot"):
        apply_op(ctx, PivotOp("u", "a", "%NodeB"), mapping)
    with pytest.raises(ContinuationError, match="does not realize shape"):
        apply_op(
            {"u": binding(mutates(), "%NodeA")},
            PivotOp("u", "old", "%NodeB"),
            mapping,
        )
def test_discard_and_drop_rules() -> None:
    mapping = shapes()
    ctx = {
        "root": binding(mutates()),
        "p": binding(borrows_mutates("root"), "%Leaf"),
        "q": binding(borrows_mutates("p"), "%Leaf"),
    }
    got = apply_op(ctx, DiscardOp("p"), mapping)
    assert "p" not in got
    assert got["q"] == binding(borrows_mutates("root"), "%Leaf")
    got = apply_op(ctx, DiscardOp("q"), mapping)
    assert "q" not in got
    with pytest.raises(ContinuationError, match="not a loan"):
        apply_op(ctx, DiscardOp("root"), mapping)

    got = apply_op(
        {"m": binding(mutates()), "s": binding(shares(), None)},
        DropOp("m"),
        mapping,
    )
    assert set(got) == {"s"}
    got = apply_op(
        {"m": binding(mutates()), "s": binding(shares(), None)},
        DropOp("s"),
        mapping,
    )
    assert set(got) == {"m"}
    with pytest.raises(ContinuationError, match="not persistent"):
        apply_op({"r": binding(borrows("m"))}, DropOp("r"), mapping)
    with pytest.raises(ContinuationError, match="not a leaf"):
        apply_op(
            {"m": binding(mutates()), "q": binding(borrows("m"))},
            DropOp("m"),
            mapping,
        )


def test_command_checking_and_program_validation() -> None:
    first = ConstructOp("x", "%Leaf", ())
    second = ConstructOp("n", "%One", (("v", "x"),))
    command = prepend_ops((first, second), Jump("%One", "v"))
    program = ContProgram((LEAF, ONE), (), command)
    check_continuation_program(program)
    assert "jump %One.v" in format_cont_program(program)

    with pytest.raises(ContinuationError, match="binding context must be empty"):
        check_command(ContProgram((LEAF,), (), Halt()), {"x": binding(mutates())}, Halt())
    with pytest.raises(ContinuationError, match="does not exist"):
        check_command(ContProgram((LEAF,), (), Halt()), {}, Jump("%Missing", "v"))
    with pytest.raises(ContinuationError, match="has no slot"):
        check_command(
            ContProgram((LEAF,), (), Halt()),
            {"x": binding(mutates())},
            Jump("%Leaf", "v"),
        )
    with pytest.raises(ContinuationError, match="does not realize"):
        check_command(
            ContProgram((ONE,), (), Halt()),
            {"x": binding(shares(), None)},
            Jump("%One", "v"),
        )
    with pytest.raises(ContinuationError, match="does not end"):
        check_command(
            ContProgram((LEAF,), (), Halt()),
            {},
            Sequence(first, object()),
        )

    with pytest.raises(ContinuationError, match="declared more than once"):
        check_continuation_program(ContProgram((LEAF, LEAF), (), Halt()))
    case = Case("%One", "v", "%Leaf", Sequence(DropOp("v"), Halt()))
    valid = ContProgram((LEAF, ONE), (case,), Halt())
    check_continuation_program(valid)
    assert "case %One.v is %Leaf" in format_cont_program(valid)
    with pytest.raises(ContinuationError, match="duplicate case"):
        check_continuation_program(ContProgram((LEAF, ONE), (case, case), Halt()))
    with pytest.raises(ContinuationError, match="unknown shape"):
        check_continuation_program(
            ContProgram((LEAF,), (Case("%Missing", "v", "%Leaf", Halt()),), Halt())
        )
    with pytest.raises(ContinuationError, match="unknown slot"):
        check_continuation_program(
            ContProgram((LEAF, ONE), (Case("%One", "missing", "%Leaf", Halt()),), Halt())
        )


def test_all_program_op_formatters_are_supported() -> None:
    shape = Shape(
        "%All",
        (
            SlotDecl("a", mutates()),
            SlotDecl("b", shares()),
            SlotDecl("p", borrows("a")),
            SlotDecl("m", borrows_mutates("a")),
            SlotDecl("s", borrows_shares("b")),
        ),
    )
    ops = (
        BorrowOp("r", B, "a"),
        BorrowOp("r_mut", BM, "a"),
        BorrowOp("r_share", BS, "b"),
        CopyOp("r2", "r"),
        DerefOp("d", "r", "p", B),
        DerefOp("d_mut", "r_mut", "m", BM),
        DerefOp("d_share", "r_share", "s", BS),
        SwapOp("old", "r", "a", "r2"),
        DemoteOp("p"),
        FixOp("a"),
        ShareOp("s"),
        GuessOp("r", "%Leaf"),
        PivotOp("r", "back", "%Leaf"),
        DiscardOp("p"),
        DropOp("b"),
    )
    text = format_cont_program(ContProgram((shape,), (), prepend_ops(ops, Halt())))
    for fragment in (
        "*a;",
        "$b;",
        "&p from a;",
        "&*m from a;",
        "&$s from b;",
        "let r = &a;",
        "let r_mut = &*a;",
        "let r_share = &$b;",
        "copy r",
        "let d = &r.p;",
        "let d_mut = &*r_mut.m;",
        "let d_share = &$r_share.s;",
        "swap r at a with r2",
        "demote p",
        "fix a",
        "$s;",
        "guess r is %Leaf",
        "pivot r as back is %Leaf",
        "discard p",
        "drop b",
    ):
        assert fragment in text
