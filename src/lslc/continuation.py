from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from .model import Mode, ModeKind


class ContinuationError(ValueError):
    pass


EMPTY_BRANCH = ""


@dataclass(frozen=True)
class SlotDecl:
    name: str
    mode: Mode


@dataclass(frozen=True)
class Shape:
    symbol: str
    slots: tuple[SlotDecl, ...]

    @property
    def slot_map(self) -> dict[str, SlotDecl]:
        return {slot.name: slot for slot in self.slots}


@dataclass(frozen=True)
class Binding:
    mode: Mode
    symbol: str | None = None
    branch: str | None = None


@dataclass(frozen=True)
class ConstructOp:
    result: str
    symbol: str
    slots: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class BorrowOp:
    result: str
    kind: ModeKind
    lender: str


@dataclass(frozen=True)
class CopyOp:
    result: str
    source: str


@dataclass(frozen=True)
class DerefOp:
    result: str
    source: str
    slot: str
    kind: ModeKind


@dataclass(frozen=True)
class SwapOp:
    result: str
    receiver: str
    slot: str
    replacement: str


@dataclass(frozen=True)
class DemoteOp:
    name: str


@dataclass(frozen=True)
class FixOp:
    name: str


@dataclass(frozen=True)
class ShareOp:
    name: str


@dataclass(frozen=True)
class GuessOp:
    name: str
    symbol: str


@dataclass(frozen=True)
class PivotOp:
    source: str
    result: str
    symbol: str


@dataclass(frozen=True)
class DiscardOp:
    name: str


@dataclass(frozen=True)
class DropOp:
    name: str


Op = (
    ConstructOp
    | BorrowOp
    | CopyOp
    | DerefOp
    | SwapOp
    | DemoteOp
    | FixOp
    | ShareOp
    | GuessOp
    | PivotOp
    | DiscardOp
    | DropOp
)


class Command:
    pass


@dataclass(frozen=True)
class Sequence(Command):
    op: Op
    rest: Command


@dataclass(frozen=True)
class Jump(Command):
    symbol: str
    slot: str


@dataclass(frozen=True)
class Halt(Command):
    pass


@dataclass(frozen=True)
class Case:
    mutator_symbol: str
    selector_slot: str
    target_symbol: str
    command: Command


@dataclass(frozen=True)
class ContProgram:
    shapes: tuple[Shape, ...]
    cases: tuple[Case, ...]
    entry: Command

    def shape_map(self) -> dict[str, Shape]:
        return {shape.symbol: shape for shape in self.shapes}


def prepend_ops(ops: Iterable[Op], command: Command) -> Command:
    result = command
    for op in reversed(tuple(ops)):
        result = Sequence(op, result)
    return result


def validate_shape(shape: Shape) -> None:
    known: dict[str, SlotDecl] = {}
    for slot in shape.slots:
        if not slot.name:
            raise ContinuationError(f"shape {shape.symbol} has an empty slot name")
        if slot.name in known:
            raise ContinuationError(
                f"shape {shape.symbol} declares slot {slot.name!r} twice"
            )
        if slot.mode.is_persistent:
            if slot.mode.lender is not None:
                raise ContinuationError(
                    f"persistent slot {shape.symbol}.{slot.name} has a lender"
                )
        else:
            if slot.mode.lender is None:
                raise ContinuationError(
                    f"loan slot {shape.symbol}.{slot.name} has no lender"
                )
            if slot.mode.lender not in known:
                raise ContinuationError(
                    f"loan slot {shape.symbol}.{slot.name} borrows from "
                    f"non-earlier slot {slot.mode.lender!r}"
                )
            if slot.mode.kind is ModeKind.BORROWS_MUTATES:
                ancestor: str | None = slot.mode.lender
                while ancestor is not None:
                    ancestor_slot = known[ancestor]
                    if ancestor_slot.mode.kind not in (
                        ModeKind.MUTATES,
                        ModeKind.BORROWS_MUTATES,
                    ):
                        raise ContinuationError(
                            f"mutable loan {shape.symbol}.{slot.name} has "
                            f"non-mutable indirect lender {ancestor!r}"
                        )
                    ancestor = ancestor_slot.mode.lender
        known[slot.name] = slot


def validate_context(ctx: Mapping[str, Binding]) -> None:
    for name, binding in ctx.items():
        if binding.mode.is_persistent and binding.branch is not None:
            raise ContinuationError(
                f"persistent binding {name!r} has a branch label"
            )
        if binding.mode.is_loan:
            lender = binding.mode.lender
            if lender is None:
                raise ContinuationError(f"loan binding {name!r} has no lender")
            if lender == name:
                raise ContinuationError(f"binding {name!r} borrows from itself")
            if lender not in ctx:
                raise ContinuationError(
                    f"binding {name!r} borrows from missing binding {lender!r}"
                )
        seen: set[str] = set()
        cursor: str | None = name
        while cursor is not None:
            if cursor in seen:
                raise ContinuationError("binding lender cycle")
            seen.add(cursor)
            cursor = ctx[cursor].mode.lender
            if cursor is not None and cursor not in ctx:
                raise ContinuationError(
                    f"binding {name!r} has missing indirect lender {cursor!r}"
                )
        if binding.mode.kind is ModeKind.BORROWS_MUTATES:
            ancestor = binding.mode.lender
            while ancestor is not None:
                ancestor_binding = ctx[ancestor]
                if ancestor_binding.mode.kind not in (
                    ModeKind.MUTATES,
                    ModeKind.BORROWS_MUTATES,
                ):
                    raise ContinuationError(
                        f"mutable loan {name!r} has non-mutable ancestor "
                        f"{ancestor!r}"
                    )
                ancestor = ancestor_binding.mode.lender


def root_of(ctx: Mapping[str, Binding], name: str) -> str:
    cursor = name
    while ctx[cursor].mode.lender is not None:
        cursor = ctx[cursor].mode.lender or ""
    return cursor


def descendants(
    ctx: Mapping[str, Binding], root: str, *, include_self: bool = False
) -> set[str]:
    result: set[str] = set()
    frontier = {root}
    while frontier:
        next_frontier: set[str] = set()
        for name, binding in ctx.items():
            if name not in result and binding.mode.lender in frontier:
                result.add(name)
                next_frontier.add(name)
        frontier = next_frontier
    if include_self:
        result.add(root)
    return result


def is_leaf(ctx: Mapping[str, Binding], name: str) -> bool:
    return all(binding.mode.lender != name for binding in ctx.values())


def is_mutably_clear(ctx: Mapping[str, Binding], name: str) -> bool:
    for descendant in descendants(ctx, name):
        if ctx[descendant].mode.kind is ModeKind.BORROWS_MUTATES:
            return False
    return True


def resolved_branch(
    ctx: Mapping[str, Binding], ancestor: str, descendant: str
) -> str | None:
    branches: list[str | None] = []
    cursor = descendant
    while cursor != ancestor:
        branches.append(ctx[cursor].branch)
        parent = ctx[cursor].mode.lender
        if parent is None:
            raise ContinuationError(
                f"binding {descendant!r} is not a borrower of {ancestor!r}"
            )
        cursor = parent
    for branch in reversed(branches):
        if branch is None:
            return None
        if branch != EMPTY_BRANCH:
            return branch
    return EMPTY_BRANCH


def is_branch_clear(ctx: Mapping[str, Binding], name: str, slot: str) -> bool:
    for descendant in descendants(ctx, name):
        branch = resolved_branch(ctx, name, descendant)
        if branch is None or branch in (EMPTY_BRANCH, slot):
            return False
    return True


def is_branch_mutably_clear(
    ctx: Mapping[str, Binding], name: str, slot: str
) -> bool:
    for descendant in descendants(ctx, name):
        if ctx[descendant].mode.kind is not ModeKind.BORROWS_MUTATES:
            continue
        branch = resolved_branch(ctx, name, descendant)
        if branch is None or branch in (EMPTY_BRANCH, slot):
            return False
    return True


def shape_descendants(shape: Shape, root: str) -> set[str]:
    result: set[str] = set()
    changed = True
    while changed:
        changed = False
        for slot in shape.slots:
            if (
                slot.name not in result
                and slot.mode.lender is not None
                and (slot.mode.lender == root or slot.mode.lender in result)
            ):
                result.add(slot.name)
                changed = True
    return result


def slot_is_leaf(shape: Shape, name: str) -> bool:
    return all(slot.mode.lender != name for slot in shape.slots)


def slot_is_mutably_clear(shape: Shape, name: str) -> bool:
    for descendant in shape_descendants(shape, name):
        if shape.slot_map[descendant].mode.kind is ModeKind.BORROWS_MUTATES:
            return False
    return True


def slot_support_root(shape: Shape, name: str) -> str:
    cursor = name
    while not shape.slot_map[cursor].mode.is_persistent:
        lender = shape.slot_map[cursor].mode.lender
        if lender is None:
            raise AssertionError("validated loan slot has no lender")
        cursor = lender
    return cursor


def shape_context(
    shape: Shape,
    *,
    selector: str | None = None,
    target_symbol: str | None = None,
) -> dict[str, Binding]:
    ctx: dict[str, Binding] = {}
    for slot in shape.slots:
        symbol = target_symbol if selector is not None and slot.name == selector else None
        ctx[slot.name] = Binding(slot.mode, symbol, None)
    validate_context(ctx)
    return ctx


def find_realization(
    ctx: Mapping[str, Binding], shape: Shape
) -> dict[str, str] | None:
    if len(ctx) != len(shape.slots):
        return None
    candidates = sorted(ctx)
    mapping: dict[str, str] = {}
    used: set[str] = set()

    def search(index: int) -> bool:
        if index == len(shape.slots):
            return True
        slot = shape.slots[index]
        for name in candidates:
            if name in used:
                continue
            binding = ctx[name]
            if binding.mode.kind is not slot.mode.kind:
                continue
            if slot.mode.is_persistent:
                if binding.mode.lender is not None:
                    continue
            else:
                assert slot.mode.lender is not None
                parent = mapping.get(slot.mode.lender)
                if parent is None or binding.mode.lender != parent:
                    continue
            mapping[slot.name] = name
            used.add(name)
            if search(index + 1):
                return True
            used.remove(name)
            del mapping[slot.name]
        return False

    return mapping if search(0) else None


def realize(ctx: Mapping[str, Binding], shape: Shape) -> dict[str, str]:
    mapping = find_realization(ctx, shape)
    if mapping is None:
        raise ContinuationError(
            f"context does not realize shape {shape.symbol}"
        )
    return mapping


def _require_binding(ctx: Mapping[str, Binding], name: str, op: str) -> Binding:
    binding = ctx.get(name)
    if binding is None:
        raise ContinuationError(f"{op}: binding {name!r} does not exist")
    return binding


def _require_fresh(ctx: Mapping[str, Binding], name: str) -> None:
    if name in ctx:
        raise ContinuationError(f"binding {name!r} is not fresh")


def _require_leaf(ctx: Mapping[str, Binding], name: str, op: str) -> None:
    if not is_leaf(ctx, name):
        raise ContinuationError(f"{op}: binding {name!r} is not a leaf")


def borrow_allows(lender_kind: ModeKind, result_kind: ModeKind) -> bool:
    if lender_kind is ModeKind.MUTATES:
        return result_kind in (ModeKind.BORROWS, ModeKind.BORROWS_MUTATES)
    if lender_kind is ModeKind.SHARES:
        return result_kind in (ModeKind.BORROWS, ModeKind.BORROWS_SHARES)
    if lender_kind is ModeKind.BORROWS:
        return result_kind is ModeKind.BORROWS
    if lender_kind is ModeKind.BORROWS_MUTATES:
        return result_kind in (ModeKind.BORROWS, ModeKind.BORROWS_MUTATES)
    if lender_kind is ModeKind.BORROWS_SHARES:
        return result_kind in (ModeKind.BORROWS, ModeKind.BORROWS_SHARES)
    return False


def apply_op(
    ctx: Mapping[str, Binding],
    op: Op,
    shapes: Mapping[str, Shape],
) -> dict[str, Binding]:
    new = dict(ctx)
    if isinstance(op, ConstructOp):
        shape = shapes.get(op.symbol)
        if shape is None:
            raise ContinuationError(
                f"constructor: shape {op.symbol!r} does not exist"
            )
        _require_fresh(new, op.result)
        selected: dict[str, str] = {}
        for slot_name, binding_name in op.slots:
            if slot_name in selected:
                raise ContinuationError(
                    f"constructor: slot {slot_name!r} supplied twice"
                )
            selected[slot_name] = binding_name
        shape_slots = shape.slot_map
        if set(selected) != set(shape_slots):
            raise ContinuationError(
                f"constructor: slots do not match shape {op.symbol}"
            )
        binding_names = list(selected.values())
        if len(set(binding_names)) != len(binding_names):
            raise ContinuationError("constructor: selected bindings are not distinct")
        for slot_name, binding_name in selected.items():
            binding = _require_binding(new, binding_name, "constructor")
            slot = shape_slots[slot_name]
            if binding.mode.kind is not slot.mode.kind:
                raise ContinuationError(
                    f"constructor: binding {binding_name!r} has wrong mode for "
                    f"slot {slot_name!r}"
                )
            if slot.mode.is_loan:
                assert slot.mode.lender is not None
                parent = selected[slot.mode.lender]
                if binding.mode.lender != parent:
                    raise ContinuationError(
                        f"constructor: binding {binding_name!r} does not borrow "
                        f"from binding {parent!r}"
                    )
            elif binding.mode.lender is not None:
                raise ContinuationError(
                    f"constructor: persistent slot {slot_name!r} names a loan"
                )
        selected_set = set(binding_names)
        roots: set[str] = set()
        for name in selected_set:
            root = root_of(new, name)
            if root not in selected_set:
                raise ContinuationError(
                    f"constructor: binding {name!r} moves a partial tree"
                )
            roots.add(root)
        for root in roots:
            tree = descendants(new, root, include_self=True)
            if not tree <= selected_set:
                raise ContinuationError(
                    f"constructor: whole tree rooted at {root!r} is not selected"
                )
        for name in selected_set:
            del new[name]
        new[op.result] = Binding(Mode(ModeKind.MUTATES), op.symbol, None)
    elif isinstance(op, BorrowOp):
        if not op.kind.is_loan:
            raise ContinuationError("borrow: result mode must be a loan mode")
        _require_fresh(new, op.result)
        lender = _require_binding(new, op.lender, "borrow")
        _require_leaf(new, op.lender, "borrow")
        if not borrow_allows(lender.mode.kind, op.kind):
            raise ContinuationError(
                f"borrow: cannot borrow {op.kind.value} from "
                f"{lender.mode.kind.value}"
            )
        new[op.result] = Binding(
            Mode(op.kind, op.lender),
            lender.symbol,
            EMPTY_BRANCH,
        )
    elif isinstance(op, CopyOp):
        _require_fresh(new, op.result)
        source = _require_binding(new, op.source, "copy")
        _require_leaf(new, op.source, "copy")
        if source.mode.kind not in (ModeKind.BORROWS, ModeKind.BORROWS_SHARES):
            raise ContinuationError("copy: source must be a copyable loan")
        new[op.result] = Binding(source.mode, source.symbol, source.branch)
    elif isinstance(op, DerefOp):
        _require_fresh(new, op.result)
        source = _require_binding(new, op.source, "deref")
        if not source.mode.is_loan:
            raise ContinuationError("deref: source must be a loan")
        if source.symbol is None:
            raise ContinuationError("deref: source has no known symbol")
        shape = shapes.get(source.symbol)
        if shape is None:
            raise ContinuationError(
                f"deref: shape {source.symbol!r} does not exist"
            )
        slot = shape.slot_map.get(op.slot)
        if slot is None:
            raise ContinuationError(
                f"deref: shape {source.symbol!r} has no slot {op.slot!r}"
            )
        branch = slot_support_root(shape, op.slot)
        if op.kind in (ModeKind.BORROWS, ModeKind.BORROWS_SHARES):
            if not is_branch_mutably_clear(new, op.source, branch):
                raise ContinuationError(
                    "deref: source is not mutably clear in the selected branch"
                )
            if not slot_is_mutably_clear(shape, op.slot):
                raise ContinuationError("deref: target slot is not mutably clear")
            if (
                op.kind is ModeKind.BORROWS_SHARES
                and slot.mode.kind not in (ModeKind.SHARES, ModeKind.BORROWS_SHARES)
            ):
                raise ContinuationError(
                    "deref: borrows+shares requires a shared slot"
                )
        elif op.kind is ModeKind.BORROWS_MUTATES:
            if not is_branch_clear(new, op.source, branch):
                raise ContinuationError(
                    "deref: source is not clear in the selected branch"
                )
            if source.mode.kind is not ModeKind.BORROWS_MUTATES:
                raise ContinuationError(
                    "deref: mutable dereference requires a mutable loan"
                )
            if not slot_is_leaf(shape, op.slot):
                raise ContinuationError(
                    "deref: mutable dereference requires a leaf target slot"
                )
            if slot.mode.kind not in (ModeKind.MUTATES, ModeKind.BORROWS_MUTATES):
                raise ContinuationError(
                    "deref: mutable dereference requires a mutable slot"
                )
        else:
            raise ContinuationError("deref: invalid loan mode")
        new[op.result] = Binding(Mode(op.kind, op.source), None, branch)
    elif isinstance(op, SwapOp):
        _require_fresh(new, op.result)
        receiver = _require_binding(new, op.receiver, "swap")
        if receiver.mode.kind is not ModeKind.BORROWS_MUTATES:
            raise ContinuationError(
                "swap: receiver must be a borrows+mutates loan"
            )
        if receiver.symbol is None:
            raise ContinuationError("swap: receiver has no known symbol")
        shape = shapes.get(receiver.symbol)
        if shape is None:
            raise ContinuationError(
                f"swap: shape {receiver.symbol!r} does not exist"
            )
        slot = shape.slot_map.get(op.slot)
        if slot is None:
            raise ContinuationError(
                f"swap: shape {receiver.symbol!r} has no slot {op.slot!r}"
            )
        if not slot.mode.is_persistent:
            raise ContinuationError("swap: target slot must be persistent")
        if not slot_is_leaf(shape, op.slot):
            raise ContinuationError("swap: target slot must be a leaf")
        if not is_branch_clear(new, op.receiver, op.slot):
            raise ContinuationError(
                "swap: receiver is not clear in the selected branch"
            )
        replacement = _require_binding(new, op.replacement, "swap")
        _require_leaf(new, op.replacement, "swap")
        if replacement.mode.kind is not slot.mode.kind:
            raise ContinuationError("swap: replacement has the wrong mode")
        del new[op.replacement]
        new[op.result] = Binding(Mode(slot.mode.kind), None, None)
    elif isinstance(op, DemoteOp):
        binding = _require_binding(new, op.name, "demote")
        _require_leaf(new, op.name, "demote")
        if binding.mode.kind not in (
            ModeKind.BORROWS_MUTATES,
            ModeKind.BORROWS_SHARES,
        ):
            raise ContinuationError("demote: requires a strong loan")
        new[op.name] = Binding(
            Mode(ModeKind.BORROWS, binding.mode.lender),
            binding.symbol,
            binding.branch,
        )
    elif isinstance(op, FixOp):
        binding = _require_binding(new, op.name, "fix")
        _require_leaf(new, op.name, "fix")
        if binding.mode.kind is not ModeKind.MUTATES:
            raise ContinuationError("fix: requires a mutates binding")
        new[op.name] = Binding(Mode(ModeKind.SHARES), binding.symbol, None)
    elif isinstance(op, ShareOp):
        binding = _require_binding(new, op.name, "share")
        _require_leaf(new, op.name, "share")
        if binding.mode.kind is not ModeKind.BORROWS_SHARES:
            raise ContinuationError("share: requires a borrows+shares loan")
        new[op.name] = Binding(Mode(ModeKind.SHARES), binding.symbol, None)
    elif isinstance(op, GuessOp):
        binding = _require_binding(new, op.name, "guess")
        if binding.symbol is not None:
            raise ContinuationError("guess: binding already has a symbol")
        new[op.name] = Binding(binding.mode, op.symbol, binding.branch)
    elif isinstance(op, PivotOp):
        source = _require_binding(new, op.source, "pivot")
        _require_leaf(new, op.source, "pivot")
        if source.mode.kind is not ModeKind.MUTATES:
            raise ContinuationError("pivot: source must be persistent mutates")
        if source.symbol is None:
            raise ContinuationError("pivot: source has no known symbol")
        source_shape = shapes.get(source.symbol)
        if source_shape is None:
            raise ContinuationError(
                f"pivot: shape {source.symbol!r} does not exist"
            )
        new_shape = shapes.get(op.symbol)
        if new_shape is None:
            raise ContinuationError(f"pivot: shape {op.symbol!r} does not exist")
        _require_fresh(new, op.result)
        if op.result in source_shape.slot_map:
            raise ContinuationError(
                "pivot: fresh reverse binding collides with a target slot"
            )
        remaining = dict(new)
        del remaining[op.source]
        realize(remaining, new_shape)
        new = shape_context(source_shape)
        new[op.result] = Binding(Mode(ModeKind.MUTATES), op.symbol, None)
    elif isinstance(op, DiscardOp):
        binding = _require_binding(new, op.name, "discard")
        if not binding.mode.is_loan:
            raise ContinuationError("discard: binding is not a loan")
        del new[op.name]
        parent = binding.mode.lender
        for name, borrower in list(new.items()):
            if borrower.mode.lender == op.name:
                if binding.branch == EMPTY_BRANCH:
                    branch = borrower.branch
                else:
                    branch = binding.branch
                new[name] = Binding(
                    Mode(borrower.mode.kind, parent),
                    borrower.symbol,
                    branch,
                )
    elif isinstance(op, DropOp):
        binding = _require_binding(new, op.name, "drop")
        _require_leaf(new, op.name, "drop")
        if not binding.mode.is_persistent:
            raise ContinuationError("drop: binding is not persistent")
        del new[op.name]
    else:
        raise AssertionError(f"unhandled operation {op!r}")
    validate_context(new)
    return new


def check_command(
    program: ContProgram,
    ctx: Mapping[str, Binding],
    command: Command,
) -> None:
    shapes = program.shape_map()
    current = dict(ctx)
    cursor = command
    while isinstance(cursor, Sequence):
        current = apply_op(current, cursor.op, shapes)
        cursor = cursor.rest
    if isinstance(cursor, Jump):
        shape = shapes.get(cursor.symbol)
        if shape is None:
            raise ContinuationError(
                f"jump: shape {cursor.symbol!r} does not exist"
            )
        if cursor.slot not in shape.slot_map:
            raise ContinuationError(
                f"jump: shape {cursor.symbol!r} has no slot {cursor.slot!r}"
            )
        realize(current, shape)
        return
    if isinstance(cursor, Halt):
        if current:
            raise ContinuationError("halt: binding context must be empty")
        return
    raise ContinuationError("command does not end in jump or halt")


def check_continuation_program(program: ContProgram) -> None:
    shapes: dict[str, Shape] = {}
    for shape in program.shapes:
        if shape.symbol in shapes:
            raise ContinuationError(
                f"shape {shape.symbol!r} is declared more than once"
            )
        validate_shape(shape)
        shapes[shape.symbol] = shape
    triples: set[tuple[str, str, str]] = set()
    for case in program.cases:
        triple = (case.mutator_symbol, case.selector_slot, case.target_symbol)
        if triple in triples:
            raise ContinuationError(
                f"duplicate case {case.mutator_symbol}.{case.selector_slot} "
                f"is {case.target_symbol}"
            )
        triples.add(triple)
        shape = shapes.get(case.mutator_symbol)
        if shape is None:
            raise ContinuationError(
                f"case {case.mutator_symbol}.{case.selector_slot}: unknown shape"
            )
        if case.selector_slot not in shape.slot_map:
            raise ContinuationError(
                f"case {case.mutator_symbol}.{case.selector_slot}: unknown slot"
            )
        initial = shape_context(
            shape,
            selector=case.selector_slot,
            target_symbol=case.target_symbol,
        )
        check_command(program, initial, case.command)
    check_command(program, {}, program.entry)


_MODE_PREFIXES = {
    ModeKind.MUTATES: "*",
    ModeKind.SHARES: "$",
    ModeKind.BORROWS: "&",
    ModeKind.BORROWS_MUTATES: "&*",
    ModeKind.BORROWS_SHARES: "&$",
}


def _format_slot(slot: SlotDecl) -> str:
    prefix = _MODE_PREFIXES[slot.mode.kind]
    if slot.mode.lender is None:
        return f"{prefix}{slot.name};"
    return f"{prefix}{slot.name} from {slot.mode.lender};"


def _format_op(op: Op) -> str:
    if isinstance(op, ConstructOp):
        body = "; ".join(f"{slot} = {name}" for slot, name in op.slots)
        return f"let {op.result} = {op.symbol} {{ {body} }};"
    if isinstance(op, BorrowOp):
        prefix = _MODE_PREFIXES[op.kind]
        return f"let {op.result} = {prefix}{op.lender};"
    if isinstance(op, CopyOp):
        return f"let {op.result} = copy {op.source};"
    if isinstance(op, DerefOp):
        prefix = _MODE_PREFIXES[op.kind]
        return f"let {op.result} = {prefix}{op.source}.{op.slot};"
    if isinstance(op, SwapOp):
        return (
            f"let {op.result} = swap {op.receiver} at {op.slot} "
            f"with {op.replacement};"
        )
    if isinstance(op, DemoteOp):
        return f"demote {op.name};"
    if isinstance(op, FixOp):
        return f"fix {op.name};"
    if isinstance(op, ShareOp):
        return f"${op.name};"
    if isinstance(op, GuessOp):
        return f"guess {op.name} is {op.symbol};"
    if isinstance(op, PivotOp):
        return f"pivot {op.source} as {op.result} is {op.symbol};"
    if isinstance(op, DiscardOp):
        return f"discard {op.name};"
    if isinstance(op, DropOp):
        return f"drop {op.name};"
    raise AssertionError(f"unhandled operation {op!r}")


def _format_command(command: Command, indent: str = "    ") -> list[str]:
    lines: list[str] = []
    cursor = command
    while isinstance(cursor, Sequence):
        lines.append(f"{indent}{_format_op(cursor.op)}")
        cursor = cursor.rest
    if isinstance(cursor, Jump):
        lines.append(f"{indent}jump {cursor.symbol}.{cursor.slot}")
    elif isinstance(cursor, Halt):
        lines.append(f"{indent}halt")
    else:
        raise AssertionError(f"unhandled command {cursor!r}")
    return lines


def format_cont_program(program: ContProgram) -> str:
    lines: list[str] = []
    for shape in program.shapes:
        lines.append(f"shape {shape.symbol} {{")
        for slot in shape.slots:
            lines.append(f"    {_format_slot(slot)}")
        lines.append("}")
    for case in program.cases:
        header = (
            f"case {case.mutator_symbol}.{case.selector_slot} "
            f"is {case.target_symbol} {{"
        )
        lines.append(header)
        lines.extend(_format_command(case.command))
        lines.append("}")
    lines.append("entry {")
    lines.extend(_format_command(program.entry))
    lines.append("}")
    return "\n".join(lines) + "\n"
