from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .continuation import (
    Binding,
    BorrowOp,
    Case,
    CloneOp,
    Command,
    ConstructOp,
    ContProgram,
    ContinuationError,
    CopyOp,
    DerefOp,
    DiscardOp,
    DropOp,
    FixOp,
    GuessOp,
    Halt,
    Jump,
    Op,
    PivotOp,
    Shape,
    ShareOp,
    SlotDecl,
    SwapOp,
    apply_op,
    borrow_allows,
    check_continuation_program,
    descendants,
    prepend_ops,
    root_of,
    shape_context,
    validate_shape,
)
from .model import (
    Arm,
    Borrow,
    CaptureDecl,
    Clone,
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
    Program,
    ReturnDecl,
    ReturnTerm,
    Share,
    SlotAccess,
    Swap,
    Term,
    Var,
)


class SourceCheckError(ValueError):
    pass


@dataclass(frozen=True)
class Expected:
    kind: ModeKind | None = None
    lender: str | None = None
    check_lender: bool = False
    persistent_only: bool = False
    allow_auto_borrow: bool = False


@dataclass(frozen=True)
class PathStep:
    slot: str
    source_symbol: str | None


@dataclass(frozen=True)
class LiveBinding:
    binding: Binding
    path: tuple[PathStep, ...] | None = None


@dataclass
class State:
    bindings: dict[str, LiveBinding]
    env: dict[str, str]

    def clone(self) -> State:
        return State(dict(self.bindings), dict(self.env))

    def prune_env(self) -> None:
        self.env = {
            name: runtime
            for name, runtime in self.env.items()
            if runtime in self.bindings
        }

    def ir_ctx(self) -> dict[str, Binding]:
        return {name: live.binding for name, live in self.bindings.items()}


@dataclass(frozen=True)
class Value:
    name: str
    live: LiveBinding


@dataclass(frozen=True)
class MethodSignature:
    name: str
    slots: tuple[tuple[ModeKind, int | None, bool], ...]
    return_mode: ModeKind
    return_cloneable: bool


@dataclass(frozen=True)
class MethodInfo:
    object_name: str
    decl: MethodDecl
    signature: MethodSignature
    symbol: str
    frame_shape: Shape
    return_shape: Shape
    param_runtime_names: tuple[str, ...]


@dataclass(frozen=True)
class Boundary:
    method: MethodInfo | None


@dataclass(frozen=True)
class LoweredSource:
    program: ContProgram
    method_symbols: dict[MethodSignature, str]


Finish = Callable[[Value, State], Command]


class SourceChecker:
    def __init__(self) -> None:
        self.shapes: dict[str, Shape] = {}
        self.cases: list[Case] = []
        self.counter = 0
        self.object_decls: dict[str, ObjectDecl] = {}
        self.object_shapes: dict[str, Shape] = {}
        self.method_infos: list[MethodInfo] = []
        self.methods_by_object: dict[str, dict[str, MethodInfo]] = {}
        self.method_symbols: dict[MethodSignature, str] = {}

    def fail(self, message: str) -> SourceCheckError:
        return SourceCheckError(message)

    def fresh_name(self, prefix: str = "$t") -> str:
        self.counter += 1
        return f"{prefix}{self.counter}"

    def fresh_symbol(self, prefix: str = "%K") -> str:
        self.counter += 1
        return f"{prefix}{self.counter}"

    def add_shape(self, shape: Shape) -> Shape:
        if shape.symbol in self.shapes:
            raise self.fail(f"generated shape {shape.symbol!r} already exists")
        try:
            validate_shape(shape)
        except ContinuationError as exc:
            raise self.fail(str(exc)) from exc
        self.shapes[shape.symbol] = shape
        return shape

    def add_case(self, case: Case) -> None:
        self.cases.append(case)

    def _apply(
        self,
        state: State,
        op: Op,
        *,
        paths: dict[str, tuple[PathStep, ...] | None] | None = None,
        context: str = "lowering",
    ) -> State:
        old = state.bindings
        try:
            new_ctx = apply_op(state.ir_ctx(), op, self.shapes)
        except ContinuationError as exc:
            raise self.fail(f"{context}: {exc}") from exc
        new_bindings: dict[str, LiveBinding] = {}
        for name, binding in new_ctx.items():
            if isinstance(op, PivotOp):
                path = None
            elif name in old:
                path = old[name].path
                if binding.mode.is_persistent:
                    path = None
            elif paths is not None:
                path = paths.get(name)
            else:
                path = None
            new_bindings[name] = LiveBinding(binding, path)
        if isinstance(op, DiscardOp):
            parent_path = old[op.name].path
            for original_name, original_live in old.items():
                if (
                    original_live.binding.mode.lender == op.name
                    and original_name in new_bindings
                ):
                    binding = new_bindings[original_name].binding
                    if parent_path is not None and original_live.path is not None:
                        path = parent_path + original_live.path
                    else:
                        path = None
                    new_bindings[original_name] = LiveBinding(binding, path)
        result = State(new_bindings, dict(state.env))
        result.prune_env()
        return result

    def _emit(
        self,
        state: State,
        ops: list[Op],
        op: Op,
        *,
        paths: dict[str, tuple[PathStep, ...] | None] | None = None,
        context: str = "lowering",
    ) -> State:
        result = self._apply(state, op, paths=paths, context=context)
        ops.append(op)
        return result

    def _check_expected(
        self, value: Value, expected: Expected, description: str
    ) -> None:
        actual = value.live.binding.mode.kind
        if expected.kind is not None and actual is not expected.kind:
            auto_ok = (
                expected.allow_auto_borrow
                and expected.kind.is_loan
                and actual.is_persistent
                and borrow_allows(actual, expected.kind)
            )
            if not auto_ok:
                raise self.fail(
                    f"{description}: expected mode {expected.kind.value}, "
                    f"found {actual.value}"
                )
        if expected.persistent_only and not actual.is_persistent:
            raise self.fail(f"{description}: expected a persistent value")
        if expected.check_lender:
            if expected.kind is not None and expected.kind.is_loan:
                if value.live.binding.mode.lender != expected.lender:
                    raise self.fail(
                        f"{description}: value must borrow from the expected lender"
                    )
            elif value.live.binding.mode.lender is not None:
                raise self.fail(
                    f"{description}: persistent value must not have a lender"
                )

    def _expected_for_binder(self, mode: Mode, state: State) -> Expected:
        if mode.is_persistent:
            return Expected(kind=mode.kind, check_lender=True)
        if mode.lender is None:
            raise self.fail("local loan binding requires an explicit lender")
        if mode.lender not in state.env:
            raise self.fail(f"unknown lender {mode.lender!r}")
        runtime_lender = state.env[mode.lender]
        if runtime_lender not in state.bindings:
            raise self.fail(f"lender {mode.lender!r} is no longer available")
        return Expected(
            kind=mode.kind,
            lender=runtime_lender,
            check_lender=True,
        )

    def _recover_symbols(
        self,
        state: State,
        symbols: dict[str, str | None],
        *,
        skip: set[str] | None = None,
    ) -> tuple[State, list[Op]]:
        ops: list[Op] = []
        excluded = skip or set()
        for name in list(state.bindings):
            if name in excluded or name not in symbols:
                continue
            wanted = symbols[name]
            if wanted is None:
                continue
            current = state.bindings[name].binding
            if current.symbol is not None:
                if current.symbol != wanted:
                    raise self.fail(
                        f"symbol recovery expected {wanted!r} "
                        f"for {name!r}, found {current.symbol!r}"
                    )
                continue
            op = GuessOp(name, wanted)
            state = self._emit(
                state,
                ops,
                op,
                context="symbol recovery",
            )
        return state, ops

    def _sort_lender_first(
        self, names: list[str], bindings: dict[str, LiveBinding]
    ) -> list[str]:
        remaining = list(names)
        result: list[str] = []
        name_set = set(names)
        while remaining:
            progressed = False
            for name in list(remaining):
                lender = bindings[name].binding.mode.lender
                if lender is None or lender not in name_set or lender in result:
                    result.append(name)
                    remaining.remove(name)
                    progressed = True
            if not progressed:
                raise self.fail("lender cycle while generating a shape")
        return result

    def _shape_from_bindings(
        self,
        symbol: str,
        names: list[str],
        bindings: dict[str, LiveBinding],
        *,
        extra_slots: tuple[SlotDecl, ...] = (),
    ) -> Shape:
        ordered = self._sort_lender_first(names, bindings)
        slots = tuple(
            SlotDecl(
                name,
                bindings[name].binding.mode,
                bindings[name].binding.cloneable,
            )
            for name in ordered
        ) + extra_slots
        return self.add_shape(Shape(symbol, slots))

    def _build_declarations(self, program: Program) -> None:
        empty = self.add_shape(Shape("%Empty", ()))
        del empty
        self.add_shape(Shape("%Unset", ()))
        for obj in program.objects:
            if obj.name in self.object_decls:
                raise self.fail(f"object {obj.name!r} is declared twice")
            self.object_decls[obj.name] = obj
            shape = self._build_object_shape(obj)
            self.object_shapes[obj.name] = shape
            self.methods_by_object[obj.name] = {}
        for obj in program.objects:
            seen_methods: set[str] = set()
            for decl in obj.methods:
                if decl.name in seen_methods:
                    raise self.fail(
                        f"object {obj.name!r} declares method "
                        f"{decl.name!r} twice"
                    )
                seen_methods.add(decl.name)
                signature, resolved_modes, param_names = self._resolve_method(
                    obj, decl
                )
                if signature in self.method_symbols:
                    symbol = self.method_symbols[signature]
                    info = self._make_method_info(
                        obj, decl, signature, symbol, resolved_modes, param_names
                    )
                else:
                    symbol = self.fresh_symbol("%M")
                    frame_shape = self._register_method_shapes(
                        symbol, signature, decl, resolved_modes
                    )
                    self.method_symbols[signature] = symbol
                    info = MethodInfo(
                        obj.name,
                        decl,
                        signature,
                        symbol,
                        frame_shape,
                        self.shapes[f"%Return{symbol}"],
                        param_names,
                    )
                self.method_infos.append(info)
                self.methods_by_object[obj.name][decl.name] = info
    def _build_object_shape(self, obj: ObjectDecl) -> Shape:
        seen: dict[str, int] = {}
        slots: list[SlotDecl] = []
        for index, capture in enumerate(obj.captures):
            if capture.name == "self":
                raise self.fail(
                    f"object {obj.name!r} uses reserved capture name 'self'"
                )
            if capture.name in seen:
                raise self.fail(
                    f"object {obj.name!r} declares capture "
                    f"{capture.name!r} twice"
                )
            seen[capture.name] = index
            if capture.mode.is_loan:
                lender = capture.mode.lender
                if lender is None or lender not in seen:
                    raise self.fail(
                        f"capture {obj.name}.{capture.name} must borrow "
                        f"from an earlier capture"
                    )
                if seen[lender] >= index:
                    raise self.fail(
                        f"capture {obj.name}.{capture.name} has a non-earlier lender"
                    )
            mode = Mode(capture.mode.kind, capture.mode.lender)
            slots.append(SlotDecl(capture.name, mode, capture.cloneable_marker))
        return self.add_shape(Shape(obj.name, tuple(slots)))

    def _resolve_method(
        self, obj: ObjectDecl, decl: MethodDecl
    ) -> tuple[MethodSignature, tuple[Mode, ...], tuple[str, ...]]:
        if not decl.return_decl.mode.is_persistent:
            raise self.fail(
                f"{obj.name}.{decl.name}: return mode must be persistent"
            )
        resolved: list[Mode] = []
        positions: list[int | None] = []
        slot_cloneability: list[bool] = []

        if decl.self_mode.is_persistent:
            resolved.append(Mode(decl.self_mode.kind))
            positions.append(None)
        else:
            if decl.self_mode.lender is not None:
                raise self.fail(
                    f"{obj.name}.{decl.name}: self cannot name an earlier "
                    f"lender explicitly"
                )
            resolved.append(Mode(decl.self_mode.kind, "ret"))
            positions.append(-1)
        slot_cloneability.append(
            decl.self_mode.kind.is_cloneable_mode
            or decl.self_cloneable_marker
        )

        param_names: list[str] = []
        param_runtime: list[str] = []
        for index, param in enumerate(decl.params):
            if param.name == "self":
                raise self.fail(
                    f"{obj.name}.{decl.name}: parameter cannot be named 'self'"
                )
            if param.name in param_names:
                raise self.fail(
                    f"{obj.name}.{decl.name}: duplicate parameter "
                    f"{param.name!r}"
                )
            runtime_name = f"arg{index}"
            if param.mode.is_persistent:
                resolved.append(Mode(param.mode.kind))
                positions.append(None)
            else:
                lender = param.mode.lender
                if lender is None:
                    position = -1
                    canonical = "ret"
                elif lender == "self":
                    position = 0
                    canonical = "self"
                else:
                    if lender not in param_names:
                        raise self.fail(
                            f"{obj.name}.{decl.name}: parameter {param.name!r} "
                            f"borrows from non-earlier parameter {lender!r}"
                        )
                    prior = param_names.index(lender)
                    position = prior + 1
                    canonical = f"arg{prior}"
                resolved.append(Mode(param.mode.kind, canonical))
                positions.append(position)
            param_names.append(param.name)
            param_runtime.append(runtime_name)
            slot_cloneability.append(
                param.mode.kind.is_cloneable_mode or param.cloneable_marker
            )

        return_cloneable = decl.return_decl.cloneable
        signature = MethodSignature(
            decl.name,
            tuple(
                (mode.kind, position, cloneable)
                for mode, position, cloneable in zip(
                    resolved, positions, slot_cloneability
                )
            ),
            decl.return_decl.mode.kind,
            return_cloneable,
        )
        return signature, tuple(resolved), tuple(param_runtime)

    def _register_method_shapes(
        self,
        symbol: str,
        signature: MethodSignature,
        decl: MethodDecl,
        resolved: tuple[Mode, ...],
    ) -> Shape:
        slots = [SlotDecl("ret", Mode(ModeKind.MUTATES))]
        del decl
        for index, mode in enumerate(resolved):
            name = "self" if index == 0 else f"arg{index - 1}"
            cloneable = signature.slots[index][2]
            marker = cloneable and not mode.kind.is_cloneable_mode
            slots.append(SlotDecl(name, mode, marker))
        frame_shape = self.add_shape(Shape(symbol, tuple(slots)))
        result_marker = (
            signature.return_cloneable
            and not signature.return_mode.is_cloneable_mode
        )
        return_shape = Shape(
            f"%Return{symbol}",
            (
                SlotDecl("ret", Mode(ModeKind.MUTATES)),
                SlotDecl(
                    "result",
                    Mode(signature.return_mode),
                    result_marker,
                ),
            ),
        )
        self.add_shape(return_shape)
        return frame_shape

    def _make_method_info(
        self,
        obj: ObjectDecl,
        decl: MethodDecl,
        signature: MethodSignature,
        symbol: str,
        resolved: tuple[Mode, ...],
        param_names: tuple[str, ...],
    ) -> MethodInfo:
        del resolved
        frame_shape = self.shapes[symbol]
        return_shape = self.shapes[f"%Return{symbol}"]
        return MethodInfo(
            obj.name,
            decl,
            signature,
            symbol,
            frame_shape,
            return_shape,
            param_names,
        )

    def _compile_program(self, program: Program) -> LoweredSource:
        self._build_declarations(program)
        for info in self.method_infos:
            state = self._method_initial_state(info)
            command = self._compile_term(
                info.decl.body,
                state,
                Boundary(info),
                description=f"{info.object_name}.{info.decl.name}",
            )
            self.add_case(
                Case(
                    info.symbol,
                    "self",
                    info.object_name,
                    command,
                )
            )
        entry_state = State({}, {})
        entry = self._compile_term(
            program.term,
            entry_state,
            Boundary(None),
            description="program entry",
        )
        cont_program = ContProgram(
            tuple(self.shapes.values()),
            tuple(self.cases),
            entry,
        )
        try:
            check_continuation_program(cont_program)
        except ContinuationError as exc:
            raise self.fail(f"generated continuation rejected: {exc}") from exc
        return LoweredSource(cont_program, dict(self.method_symbols))

    def _method_initial_state(self, info: MethodInfo) -> State:
        ctx = shape_context(
            info.frame_shape,
            selector="self",
            target_symbol=info.object_name,
        )
        bindings = {
            name: LiveBinding(binding, None)
            for name, binding in ctx.items()
        }
        env = {"self": "self"}
        for index, param in enumerate(info.decl.params):
            env[param.name] = f"arg{index}"
        return State(bindings, env)

    def _compile_term(
        self,
        term: Term,
        state: State,
        boundary: Boundary,
        *,
        description: str,
    ) -> Command:
        if isinstance(term, Let):
            if term.name in state.env:
                raise self.fail(f"{description}: binding {term.name!r} is not fresh")
            expected = self._expected_for_binder(term.mode, state)

            def after_expr(value: Value, next_state: State) -> Command:
                next_state = next_state.clone()
                next_state.env[term.name] = value.name
                return self._compile_term(
                    term.body,
                    next_state,
                    boundary,
                    description=description,
                )

            return self._eval_expr(
                term.expr,
                state,
                expected,
                consume=True,
                finish=after_expr,
                description=f"initializer for {term.name}",
            )
        if isinstance(term, DropThen):
            if isinstance(term.source, Var):
                if term.source.name not in state.env:
                    raise self.fail(
                        f"{description}: unknown variable "
                        f"{term.source.name!r}"
                    )
                runtime = state.env[term.source.name]
                live = state.bindings[runtime]
                ops: list[Op] = []
                next_state = self._emit(
                    state,
                    ops,
                    (
                        DiscardOp(runtime)
                        if live.binding.mode.is_loan
                        else DropOp(runtime)
                    ),
                    context="drop statement",
                )
                next_state.env = {
                    name: target
                    for name, target in next_state.env.items()
                    if target != runtime
                }
                body = self._compile_term(
                    term.body,
                    next_state,
                    boundary,
                    description=description,
                )
                return prepend_ops(ops, body)

            def after_drop(value: Value, next_state: State) -> Command:
                ops: list[Op] = []
                if value.live.binding.mode.is_loan:
                    op: Op = DiscardOp(value.name)
                else:
                    op = DropOp(value.name)
                next_state = self._emit(
                    next_state,
                    ops,
                    op,
                    context="drop statement",
                )
                body = self._compile_term(
                    term.body,
                    next_state,
                    boundary,
                    description=description,
                )
                return prepend_ops(ops, body)

            return self._eval_expr(
                term.source,
                state,
                Expected(),
                consume=True,
                finish=after_drop,
                description="drop operand",
            )
        if isinstance(term, ReturnTerm):
            if boundary.method is None:
                return self._eval_expr(
                    term.expr,
                    state,
                    Expected(persistent_only=True),
                    consume=True,
                    finish=lambda value, next_state: self._finish_program(
                        next_state, ops=[]
                    ),
                    description="program return",
                )
            info = boundary.method
            result_slot = info.return_shape.slot_map["result"]
            return self._eval_expr(
                term.expr,
                state,
                Expected(kind=result_slot.mode.kind, check_lender=True),
                consume=True,
                finish=lambda value, next_state: self._finish_method_return(
                    value, next_state, info
                ),
                description=f"return from {info.object_name}.{info.decl.name}",
            )
        if isinstance(term, Match):
            return self._compile_match(term, state, boundary, description)
        if isinstance(term, Guess):
            if term.name not in state.env:
                raise self.fail(f"{description}: guess target {term.name!r} is unknown")
            if term.symbol not in self.object_shapes:
                raise self.fail(
                    f"{description}: guess names unknown object symbol "
                    f"{term.symbol!r}"
                )
            runtime = state.env[term.name]
            binding = state.bindings[runtime].binding
            if binding.symbol is not None:
                raise self.fail(
                    f"{description}: binding {term.name!r} already has a symbol"
                )
            ops: list[Op] = []
            next_state = self._emit(
                state,
                ops,
                GuessOp(runtime, term.symbol),
                context="guess",
            )
            body = self._compile_term(
                term.body,
                next_state,
                boundary,
                description=description,
            )
            return prepend_ops(ops, body)
        if isinstance(term, ExprTerm):
            if boundary.method is None:
                return self._eval_expr(
                    term.expr,
                    state,
                    Expected(persistent_only=True),
                    consume=True,
                    finish=lambda value, next_state: self._finish_program(
                        next_state, ops=[]
                    ),
                    description="program expression",
                )
            info = boundary.method
            result_slot = info.return_shape.slot_map["result"]
            return self._eval_expr(
                term.expr,
                state,
                Expected(kind=result_slot.mode.kind, check_lender=True),
                consume=True,
                finish=lambda value, next_state: self._finish_method_return(
                    value, next_state, info
                ),
                description=f"implicit return from {info.object_name}.{info.decl.name}",
            )
        raise self.fail(f"{description}: unhandled term {term!r}")

    def _compile_match(
        self,
        term: Match,
        state: State,
        boundary: Boundary,
        description: str,
    ) -> Command:
        if term.binder in state.env:
            raise self.fail(f"{description}: match binder {term.binder!r} is not fresh")
        tags: set[str] = set()
        for arm in term.arms:
            if arm.tag not in self.object_shapes:
                raise self.fail(
                    f"{description}: match arm names unknown object symbol "
                    f"{arm.tag!r}"
                )
            if arm.tag in tags:
                raise self.fail(f"{description}: duplicate match arm {arm.tag!r}")
            tags.add(arm.tag)

        def after_scrutinee(value: Value, next_state: State) -> Command:
            captured_symbols = {
                name: live.binding.symbol
                for name, live in next_state.bindings.items()
            }
            captured_paths = {
                name: live.path for name, live in next_state.bindings.items()
            }
            env = dict(next_state.env)
            env[term.binder] = value.name
            frame_symbol = self.fresh_symbol("%Match")
            all_names = list(next_state.bindings)
            frame_shape = self._shape_from_bindings(
                frame_symbol,
                all_names,
                next_state.bindings,
            )
            ops: list[Op] = []
            frame_name = self.fresh_name()
            mapping = tuple((slot.name, slot.name) for slot in frame_shape.slots)
            next_state = self._emit(
                next_state,
                ops,
                ConstructOp(frame_name, frame_symbol, mapping),
                context="match frame construction",
            )
            old_name = self.fresh_name()
            next_state = self._emit(
                next_state,
                ops,
                PivotOp(frame_name, old_name, "%Empty"),
                context="match pivot",
            )
            next_state = self._emit(
                next_state,
                ops,
                DropOp(old_name),
                context="match reverse binding cleanup",
            )
            for name, path in captured_paths.items():
                if name not in next_state.bindings:
                    continue
                binding = next_state.bindings[name].binding
                if binding.mode.is_persistent:
                    path = None
                next_state.bindings[name] = LiveBinding(binding, path)
            next_state.env = env
            for arm in term.arms:
                arm_state = next_state.clone()
                selector_live = arm_state.bindings[value.name]
                selector = selector_live.binding
                arm_state.bindings[value.name] = LiveBinding(
                    Binding(selector.mode, arm.tag, selector.cloneable),
                    selector_live.path,
                )
                arm_state, recovery_ops = self._recover_symbols(
                    arm_state,
                    captured_symbols,
                    skip={value.name},
                )
                arm_command = prepend_ops(
                    recovery_ops,
                    self._compile_term(
                        arm.body,
                        arm_state,
                        boundary,
                        description=f"{description} arm {arm.tag}",
                    ),
                )
                self.add_case(
                    Case(frame_symbol, value.name, arm.tag, arm_command)
                )
            return prepend_ops(ops, Jump(frame_symbol, value.name))

        return self._eval_expr(
            term.scrutinee,
            state,
            Expected(),
            consume=True,
            finish=after_scrutinee,
            description="match scrutinee",
        )

    def _eval_expr(
        self,
        expr: Expr,
        state: State,
        expected: Expected,
        *,
        consume: bool,
        finish: Finish,
        description: str,
    ) -> Command:
        if isinstance(expr, Var):
            if expr.name not in state.env:
                raise self.fail(f"{description}: unknown variable {expr.name!r}")
            runtime = state.env[expr.name]
            next_state = state.clone()
            live = next_state.bindings[runtime]
            ops: list[Op] = []
            copyable = live.binding.mode.kind in (
                ModeKind.BORROWS,
                ModeKind.BORROWS_SHARES,
            )
            if consume and copyable and runtime in state.env.values():
                result = self.fresh_name()
                next_state = self._emit(
                    next_state,
                    ops,
                    CopyOp(result, runtime),
                    paths={result: live.path},
                    context=f"{description}: copy copyable loan",
                )
                value = Value(result, next_state.bindings[result])
            else:
                value = Value(runtime, live)
            self._check_expected(value, expected, description)
            if consume and value.name == runtime:
                next_state.env = {
                    name: target
                    for name, target in next_state.env.items()
                    if target != runtime
                }
            return prepend_ops(ops, finish(value, next_state))
        if isinstance(expr, Construct):
            return self._eval_construct(
                expr, state, expected, finish, description
            )
        if isinstance(expr, MethodCall):
            return self._eval_method_call(
                expr, state, expected, finish, description
            )
        if isinstance(expr, SlotAccess):
            return self._eval_slot_access(
                expr, state, expected, finish, description
            )
        if isinstance(expr, Clone):
            return self._eval_clone(expr, state, expected, finish, description)
        if isinstance(expr, Borrow):
            return self._eval_borrow(expr, state, expected, finish, description)
        if isinstance(expr, Fix):
            return self._eval_fix(expr, state, expected, finish, description)
        if isinstance(expr, Share):
            return self._eval_share(expr, state, expected, finish, description)
        if isinstance(expr, Swap):
            return self._eval_swap(expr, state, expected, finish, description)
        raise self.fail(f"{description}: unhandled expression {expr!r}")

    def _eval_construct(
        self,
        expr: Construct,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        shape = self.object_shapes.get(expr.object_name)
        if shape is None:
            raise self.fail(f"{description}: unknown object {expr.object_name!r}")
        if len(expr.args) != len(shape.slots):
            raise self.fail(
                f"{description}: object {expr.object_name!r} expects "
                f"{len(shape.slots)} arguments, found {len(expr.args)}"
            )
        slot_index = {slot.name: index for index, slot in enumerate(shape.slots)}

        def step(
            index: int, current: State, values: tuple[Value, ...]
        ) -> Command:
            if index == len(expr.args):
                for pos, value in enumerate(values):
                    if value.name not in current.bindings:
                        raise self.fail(
                            f"{description}: argument {pos} was consumed "
                            f"while evaluating a later argument"
                        )
                result_name = self.fresh_name()
                mapping = tuple(
                    (slot.name, values[pos].name)
                    for pos, slot in enumerate(shape.slots)
                )
                ops: list[Op] = []
                op = ConstructOp(result_name, expr.object_name, mapping)
                next_state = self._emit(
                    current,
                    ops,
                    op,
                    context="construction",
                )
                value = Value(
                    result_name,
                    next_state.bindings[result_name],
                )
                self._check_expected(value, expected, description)
                return prepend_ops(ops, finish(value, next_state))
            slot = shape.slots[index]
            expected_arg = Expected(kind=slot.mode.kind)
            if slot.mode.is_loan:
                assert slot.mode.lender is not None
                lender_index = slot_index[slot.mode.lender]
                expected_arg = Expected(
                    kind=slot.mode.kind,
                    lender=values[lender_index].name,
                    check_lender=True,
                )
            return self._eval_expr(
                expr.args[index],
                current,
                expected_arg,
                consume=False,
                finish=lambda value, next_state: step(
                    index + 1, next_state, values + (value,)
                ),
                description=f"{description} argument {index}",
            )

        return step(0, state, ())

    def _reconcile_operand(
        self,
        value: Value,
        state: State,
        target_kind: ModeKind,
        description: str,
    ) -> tuple[State, Value, list[Op]]:
        actual = value.live.binding.mode.kind
        if actual is target_kind:
            return state, value, []
        if (
            actual.is_persistent
            and target_kind.is_loan
            and borrow_allows(actual, target_kind)
        ):
            ops: list[Op] = []
            temp = self.fresh_name()
            next_state = self._emit(
                state,
                ops,
                BorrowOp(temp, target_kind, value.name),
                paths={temp: ()},
                context=f"{description} automatic borrow",
            )
            return next_state, Value(temp, next_state.bindings[temp]), ops
        raise self.fail(
            f"{description}: cannot supply mode {actual.value} where "
            f"{target_kind.value} is required"
        )

    def _eval_method_call(
        self,
        expr: MethodCall,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        def after_receiver(value: Value, next_state: State) -> Command:
            symbol = value.live.binding.symbol
            if symbol is None:
                raise self.fail(
                    f"{description}: receiver symbol must be known before call"
                )
            info = self.methods_by_object.get(symbol, {}).get(expr.method)
            if info is None:
                raise self.fail(
                    f"{description}: object {symbol!r} has no method "
                    f"{expr.method!r}"
                )
            if len(expr.args) != len(info.decl.params):
                raise self.fail(
                    f"{description}: method {symbol}.{expr.method} expects "
                    f"{len(info.decl.params)} arguments, found {len(expr.args)}"
                )
            self_slot = info.frame_shape.slot_map["self"]
            if not self._can_supply(value, self_slot.mode.kind):
                raise self.fail(
                    f"{description}: receiver mode "
                    f"{value.live.binding.mode.kind.value} cannot supply "
                    f"self slot mode {self_slot.mode.kind.value}"
                )
            operands: tuple[Value, ...] = (value,)

            def eval_args(
                index: int,
                current: State,
                values: tuple[Value, ...],
            ) -> Command:
                if index == len(expr.args):
                    return self._finish_call(
                        info,
                        values,
                        current,
                        expected,
                        finish,
                        description,
                    )
                slot = info.frame_shape.slots[index + 2]
                expected_arg = Expected(
                    kind=slot.mode.kind,
                    allow_auto_borrow=slot.mode.is_loan,
                )

                def after_arg(arg_value: Value, after_state: State) -> Command:
                    if not self._can_supply(arg_value, slot.mode.kind):
                        raise self.fail(
                            f"{description}: argument {index} mode "
                            f"{arg_value.live.binding.mode.kind.value} cannot "
                            f"supply slot mode {slot.mode.kind.value}"
                        )
                    return eval_args(
                        index + 1,
                        after_state,
                        values + (arg_value,),
                    )

                return self._eval_expr(
                    expr.args[index],
                    current,
                    expected_arg,
                    consume=False,
                    finish=after_arg,
                    description=f"{description} argument {index}",
                )

            return eval_args(0, next_state, operands)

        return self._eval_expr(
            expr.receiver,
            state,
            Expected(),
            consume=False,
            finish=after_receiver,
            description=f"{description} receiver",
        )

    def _can_supply(self, value: Value, target_kind: ModeKind) -> bool:
        actual = value.live.binding.mode.kind
        if actual is target_kind:
            return True
        return (
            target_kind.is_loan
            and actual.is_persistent
            and borrow_allows(actual, target_kind)
        )

    def _loan_origin(
        self, shape: Shape, slot_name: str
    ) -> tuple[str, str | None]:
        slot = shape.slot_map[slot_name]
        if slot.mode.is_persistent:
            return ("persistent", slot_name)
        cursor = slot
        while cursor.mode.is_loan:
            assert cursor.mode.lender is not None
            lender_name = cursor.mode.lender
            if lender_name == "ret":
                return ("ret", "ret")
            lender = shape.slot_map[lender_name]
            if lender.mode.is_persistent:
                return ("persistent", lender_name)
            cursor = lender
        return ("persistent", None)

    def _replay_path(
        self,
        state: State,
        ops: list[Op],
        parent_loan: str,
        path: tuple[PathStep, ...],
        final_kind: ModeKind,
        description: str,
    ) -> tuple[State, str]:
        current = state
        source = parent_loan
        for index, step in enumerate(path):
            binding = current.bindings[source].binding
            if step.source_symbol is None:
                raise self.fail(
                    f"{description}: replay path step at {step.slot!r} has "
                    f"no source symbol"
                )
            if binding.symbol is None:
                current = self._emit(
                    current,
                    ops,
                    GuessOp(source, step.source_symbol),
                    context=f"{description}: replay path symbol",
                )
            elif binding.symbol != step.source_symbol:
                raise self.fail(
                    f"{description}: replay path expected symbol "
                    f"{step.source_symbol!r}, found {binding.symbol!r}"
                )
            is_last = index == len(path) - 1
            deref_kind = (
                final_kind
                if is_last
                else (
                    ModeKind.BORROWS_MUTATES
                    if final_kind is ModeKind.BORROWS_MUTATES
                    else ModeKind.BORROWS
                )
            )
            result = self.fresh_name()
            current = self._emit(
                current,
                ops,
                DerefOp(result, source, step.slot, deref_kind),
                paths={
                    result: (PathStep(step.slot, step.source_symbol),),
                },
                context=f"{description}: replay path at {step.slot}",
            )
            if source != parent_loan:
                current = self._emit(
                    current,
                    ops,
                    DiscardOp(source),
                    context=f"{description}: splice replayed loan",
                )
            source = result
        return current, source

    def _loan_chain_to(
        self,
        state: State,
        parent: Value,
        child: Value,
        description: str,
    ) -> tuple[tuple[PathStep, ...], list[Value]]:
        if child.name == parent.name:
            return (), []
        chunks: list[tuple[PathStep, ...]] = []
        intermediates: list[Value] = []
        seen: set[str] = set()
        cursor = child.name
        while cursor != parent.name:
            if cursor in seen:
                raise self.fail(
                    f"{description}: lender cycle while reconstructing a loan"
                )
            seen.add(cursor)
            if cursor not in state.bindings:
                raise self.fail(
                    f"{description}: source lender {cursor!r} is missing"
                )
            live = state.bindings[cursor]
            if not live.binding.mode.is_loan:
                raise self.fail(
                    f"{description}: loan cannot be derived from parent "
                    f"through persistent binding {cursor!r}"
                )
            if live.path is None:
                raise self.fail(
                    f"{description}: cannot replay the path through loan "
                    f"{cursor!r}"
                )
            chunks.append(live.path)
            intermediates.append(Value(cursor, live))
            assert live.binding.mode.lender is not None
            cursor = live.binding.mode.lender
        path: list[PathStep] = []
        for chunk in reversed(chunks):
            path.extend(chunk)
        return tuple(path), intermediates

    def _finish_call(
        self,
        info: MethodInfo,
        operands: tuple[Value, ...],
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        frame_shape = info.frame_shape
        frame_slots = list(frame_shape.slots)
        if len(operands) != len(frame_slots) - 1:
            raise self.fail("internal error: call operand count mismatch")
        for index, operand in enumerate(operands):
            if operand.name not in state.bindings:
                raise self.fail(
                    f"{description}: operand {index} was consumed while "
                    f"evaluating a later operand"
                )
        slot_index = {slot.name: index for index, slot in enumerate(frame_slots)}
        operands_list = list(operands)

        def slot_operand(slot_name: str) -> Value:
            return operands_list[slot_index[slot_name] - 1]

        for index, slot in enumerate(frame_slots[1:]):
            value = operands_list[index]
            if not self._can_supply(value, slot.mode.kind):
                raise self.fail(
                    f"{description}: operand mode "
                    f"{value.live.binding.mode.kind.value} cannot supply "
                    f"frame slot {slot.name!r} of mode "
                    f"{slot.mode.kind.value}"
                )

        setup_ops: list[Op] = []
        current = state.clone()

        persistent_loan_slots = [
            slot.name
            for slot in frame_slots[1:]
            if slot.mode.is_loan
            and self._loan_origin(frame_shape, slot.name)[0] == "persistent"
        ]
        for slot_name in persistent_loan_slots:
            index = slot_index[slot_name] - 1
            current, adjusted, borrow_ops = self._reconcile_operand(
                operands_list[index],
                current,
                frame_shape.slot_map[slot_name].mode.kind,
                f"{description}: argument {index}",
            )
            operands_list[index] = adjusted
            setup_ops.extend(borrow_ops)
        operands = tuple(operands_list)
        for index, slot in enumerate(frame_slots[1:]):
            if slot.cloneable and not operands[index].live.binding.cloneable:
                raise self.fail(
                    f"{description}: frame slot {slot.name!r} requires a "
                    f"flagged cloneable operand"
                )

        persistent_slot_names = [
            slot.name for slot in frame_slots[1:] if slot.mode.is_persistent
        ]
        frame_source_names: set[str] = set()
        persistent_trees: set[str] = set()
        root_names: set[str] = set()
        ctx = current.ir_ctx()
        for slot_name in persistent_slot_names:
            slot = frame_shape.slot_map[slot_name]
            value = slot_operand(slot_name)
            if (
                not value.live.binding.mode.is_persistent
                or value.live.binding.mode.kind is not slot.mode.kind
            ):
                raise self.fail(
                    f"{description}: persistent frame slot {slot_name!r} "
                    f"must receive a matching persistent value"
                )
            if value.name in root_names:
                raise self.fail(
                    f"{description}: one binding cannot fill two persistent "
                    f"frame slots"
                )
            root_names.add(value.name)
            tree = descendants(ctx, value.name, include_self=True)
            persistent_trees.update(tree)
            frame_source_names.add(value.name)

        for slot_name in persistent_loan_slots:
            slot = frame_shape.slot_map[slot_name]
            assert slot.mode.lender is not None
            parent_slot = frame_shape.slot_map[slot.mode.lender]
            value = slot_operand(slot_name)
            parent_value = slot_operand(parent_slot.name)
            if (
                not value.live.binding.mode.is_loan
                or value.live.binding.mode.lender != parent_value.name
            ):
                raise self.fail(
                    f"{description}: loan argument for {slot_name!r} must "
                    f"borrow from the corresponding earlier argument"
                )
            frame_source_names.add(value.name)

        if persistent_trees != frame_source_names:
            raise self.fail(
                f"{description}: persistent call operands do not form a "
                f"disjoint union of whole trees"
            )

        ret_slots = [
            slot.name
            for slot in frame_slots[1:]
            if slot.mode.is_loan
            and self._loan_origin(frame_shape, slot.name)[0] == "ret"
        ]
        ret_operands = {
            slot_name: slot_operand(slot_name) for slot_name in ret_slots
        }
        ret_children: dict[str, list[str]] = {}
        for slot_name in ret_slots:
            lender = frame_shape.slot_map[slot_name].mode.lender
            assert lender is not None
            ret_children.setdefault(lender, []).append(slot_name)

        for slot_name, operand in ret_operands.items():
            if operand.name in persistent_trees:
                raise self.fail(
                    f"{description}: return loan {slot_name!r} overlaps a "
                    f"persistent call operand"
                )

        relative_paths: dict[str, tuple[PathStep, ...]] = {}
        reconstruct_sources: dict[str, Value] = {}
        replayed_bindings: set[str] = set()
        mutable_root_names = [
            name
            for name in ret_children.get("ret", [])
            if frame_shape.slot_map[name].mode.kind
            is ModeKind.BORROWS_MUTATES
        ]
        if len(ret_children.get("ret", [])) > 1 and mutable_root_names:
            raise self.fail(
                f"{description}: multiple return-supported frame loans "
                f"cannot include an affine mutable loan"
            )
        mutable_root_value = (
            ret_operands[mutable_root_names[0]]
            if mutable_root_names
            else None
        )
        path_state = current
        for slot_name in ret_slots:
            slot = frame_shape.slot_map[slot_name]
            assert slot.mode.lender is not None
            parent_name = slot.mode.lender
            if parent_name == "ret":
                continue
            parent_value = ret_operands[parent_name]
            child_value = ret_operands[slot_name]
            if child_value.name == parent_value.name:
                if not self._can_supply(child_value, slot.mode.kind):
                    raise self.fail(
                        f"{description}: repeated operand cannot supply loan "
                        f"slot {slot_name!r}"
                    )
                relative_paths[slot_name] = ()
                continue
            if not child_value.live.binding.mode.is_loan:
                raise self.fail(
                    f"{description}: loan argument for {slot_name!r} must be "
                    f"a loan supported by its parent operand"
                )
            if child_value.live.binding.mode.kind is not slot.mode.kind:
                raise self.fail(
                    f"{description}: loan argument for {slot_name!r} has the "
                    f"wrong mode"
                )
            path, intermediates = self._loan_chain_to(
                path_state,
                parent_value,
                child_value,
                description,
            )
            relative_paths[slot_name] = path
            replayed_bindings.update(value.name for value in intermediates)
            for value in intermediates:
                if value.name in persistent_trees:
                    raise self.fail(
                        f"{description}: reconstructed loan overlaps a "
                        f"persistent call operand"
                    )
                keep_copyable_source = (
                    value.live.binding.mode.kind
                    in (ModeKind.BORROWS, ModeKind.BORROWS_SHARES)
                    and value.name in state.env.values()
                )
                if not keep_copyable_source:
                    reconstruct_sources[value.name] = value

        if mutable_root_value is not None:
            if mutable_root_value.name not in path_state.bindings:
                raise self.fail(
                    f"{description}: mutable return-supported operand is "
                    f"missing from the binding context"
                )
            mutable_tree = descendants(
                path_state.ir_ctx(),
                mutable_root_value.name,
            )
            extras = mutable_tree - replayed_bindings
            if extras:
                listed = ", ".join(sorted(extras))
                raise self.fail(
                    f"{description}: mutable return-supported loan overlaps "
                    f"existing loans ({listed}); drop them before the call"
                )
            for name in mutable_tree:
                live = path_state.bindings[name]
                reconstruct_sources[name] = Value(name, live)

        for name in reconstruct_sources:
            if name in persistent_trees or name in frame_source_names:
                raise self.fail(
                    f"{description}: inconsistent reconstructed loan set"
                )
            if name not in current.bindings:
                raise self.fail(
                    f"{description}: reconstructed loan {name!r} is missing"
                )
            current = self._emit(
                current,
                setup_ops,
                DiscardOp(name),
                context=f"{description}: consume reconstructed loan",
            )

        unset_name = self.fresh_name()
        current = self._emit(
            current,
            setup_ops,
            ConstructOp(unset_name, "%Unset", ()),
            context=f"{description}: placeholder allocation",
        )
        if info.return_shape.slot_map["result"].mode.kind is ModeKind.SHARES:
            current = self._emit(
                current,
                setup_ops,
                FixOp(unset_name),
                context=f"{description}: placeholder fix",
            )

        captured_names = [
            name
            for name in current.bindings
            if name not in persistent_trees and name != unset_name
        ]
        end_env = {
            name: runtime
            for name, runtime in state.env.items()
            if runtime in captured_names
        }
        captured_paths = {
            name: current.bindings[name].path for name in captured_names
        }
        captured_symbols = {
            name: current.bindings[name].binding.symbol
            for name in captured_names
        }
        call_symbol = self.fresh_symbol("%Call")
        retval_name = self.fresh_name("$retval")
        captured_shape = self._shape_from_bindings(
            call_symbol,
            captured_names,
            current.bindings,
            extra_slots=(
                SlotDecl(
                    retval_name,
                    Mode(info.return_shape.slot_map["result"].mode.kind),
                    info.return_shape.slot_map["result"].cloneable,
                ),
            ),
        )
        ret_name = self.fresh_name()
        k_mapping = tuple(
            [
                (slot.name, slot.name)
                for slot in captured_shape.slots
                if slot.name != retval_name
            ]
            + [(retval_name, unset_name)]
        )
        current = self._emit(
            current,
            setup_ops,
            ConstructOp(ret_name, call_symbol, k_mapping),
            context=f"{description}: return continuation construction",
        )
        expected_keys = {ret_name} | persistent_trees
        if set(current.bindings) != expected_keys:
            raise self.fail(
                f"{description}: call setup left unexpected bindings"
            )

        frame_mapping: dict[str, str] = {"ret": ret_name}
        for slot_name in persistent_slot_names:
            frame_mapping[slot_name] = slot_operand(slot_name).name
        for slot_name in persistent_loan_slots:
            frame_mapping[slot_name] = slot_operand(slot_name).name

        def emit(
            op: Op,
            *,
            paths: dict[str, tuple[PathStep, ...] | None] | None = None,
            context: str,
        ) -> None:
            nonlocal current
            current = self._emit(
                current,
                setup_ops,
                op,
                paths=paths,
                context=f"{description}: {context}",
            )

        def attach_children(
            parent_slot: str,
            parent_loan: str,
            parent_kind: ModeKind,
        ) -> None:
            nonlocal current
            children = ret_children.get(parent_slot, [])
            if not children:
                return
            if len(children) == 1:
                child_slot_name = children[0]
                child_kind = frame_shape.slot_map[child_slot_name].mode.kind
                path = relative_paths[child_slot_name]
                if path == ():
                    child_loan = self.fresh_name()
                    emit(
                        BorrowOp(child_loan, child_kind, parent_loan),
                        paths={child_loan: ()},
                        context=f"frame loan for {child_slot_name}",
                    )
                else:
                    current, child_loan = self._replay_path(
                        current,
                        setup_ops,
                        parent_loan,
                        path,
                        child_kind,
                        description,
                    )
                frame_mapping[child_slot_name] = child_loan
                attach_children(child_slot_name, child_loan, child_kind)
                return

            if any(
                frame_shape.slot_map[name].mode.kind
                is ModeKind.BORROWS_MUTATES
                for name in children
            ):
                raise self.fail(
                    f"{description}: frame loan slot {parent_slot!r} has "
                    f"multiple children including an affine mutable loan"
                )
            base_kind = (
                ModeKind.BORROWS_SHARES
                if parent_kind is ModeKind.BORROWS_SHARES
                else ModeKind.BORROWS
            )
            base0 = self.fresh_name()
            emit(
                BorrowOp(base0, base_kind, parent_loan),
                paths={base0: ()},
                context=f"frame access for children of {parent_slot}",
            )
            bases = [base0]
            for _ in range(1, len(children)):
                base = self.fresh_name()
                emit(
                    CopyOp(base, base0),
                    paths={base: ()},
                    context=f"frame access copy for {parent_slot}",
                )
                bases.append(base)

            for child_slot_name, base in zip(children, bases):
                child_kind = frame_shape.slot_map[child_slot_name].mode.kind
                path = relative_paths[child_slot_name]
                if path == ():
                    if child_kind is base_kind:
                        child_loan = base
                    elif (
                        base_kind is ModeKind.BORROWS_SHARES
                        and child_kind is ModeKind.BORROWS
                    ):
                        child_loan = self.fresh_name()
                        emit(
                            BorrowOp(child_loan, child_kind, base),
                            paths={child_loan: ()},
                            context=f"frame loan for {child_slot_name}",
                        )
                        emit(
                            DiscardOp(base),
                            context=f"splice frame loan {child_slot_name}",
                        )
                    else:
                        raise self.fail(
                            f"{description}: frame loan slot "
                            f"{child_slot_name!r} cannot reborrow from "
                            f"{parent_slot!r} in mode {child_kind.value}"
                        )
                else:
                    current, child_loan = self._replay_path(
                        current,
                        setup_ops,
                        base,
                        path,
                        child_kind,
                        description,
                    )
                    emit(
                        DiscardOp(base),
                        context=f"splice frame loan {child_slot_name}",
                    )
                frame_mapping[child_slot_name] = child_loan
                attach_children(child_slot_name, child_loan, child_kind)

        roots = ret_children.get("ret", [])
        if roots:
            if len(roots) == 1:
                root_slot_name = roots[0]
                root_slot = frame_shape.slot_map[root_slot_name]
                root_value = ret_operands[root_slot_name]
                if root_value.name not in captured_shape.slot_map:
                    raise self.fail(
                        f"{description}: return-loan support was not captured"
                    )
                base_kind = (
                    ModeKind.BORROWS_MUTATES
                    if root_slot.mode.kind is ModeKind.BORROWS_MUTATES
                    else ModeKind.BORROWS
                )
                base = self.fresh_name()
                emit(
                    BorrowOp(base, base_kind, ret_name),
                    paths={base: ()},
                    context="return support loan",
                )
                root_loan = self.fresh_name()
                emit(
                    DerefOp(
                        root_loan,
                        base,
                        root_value.name,
                        root_slot.mode.kind,
                    ),
                    context=f"frame loan for {root_slot_name}",
                )
                emit(
                    DiscardOp(base),
                    context=f"splice frame loan {root_slot_name} onto ret",
                )
                frame_mapping[root_slot_name] = root_loan
                attach_children(root_slot_name, root_loan, root_slot.mode.kind)
            else:
                base0 = self.fresh_name()
                emit(
                    BorrowOp(base0, ModeKind.BORROWS, ret_name),
                    paths={base0: ()},
                    context="return access loan",
                )
                bases = [base0]
                for _ in range(1, len(roots)):
                    base = self.fresh_name()
                    emit(
                        CopyOp(base, base0),
                        paths={base: ()},
                        context="return access loan copy",
                    )
                    bases.append(base)
                for root_slot_name, base in zip(roots, bases):
                    root_slot = frame_shape.slot_map[root_slot_name]
                    root_value = ret_operands[root_slot_name]
                    if root_value.name not in captured_shape.slot_map:
                        raise self.fail(
                            f"{description}: return-loan support was not "
                            f"captured"
                        )
                    root_loan = self.fresh_name()
                    emit(
                        DerefOp(
                            root_loan,
                            base,
                            root_value.name,
                            root_slot.mode.kind,
                        ),
                        context=f"frame loan for {root_slot_name}",
                    )
                    emit(
                        DiscardOp(base),
                        context=f"splice frame loan {root_slot_name} onto ret",
                    )
                    frame_mapping[root_slot_name] = root_loan
                    attach_children(
                        root_slot_name,
                        root_loan,
                        root_slot.mode.kind,
                    )

        if set(frame_mapping) != set(frame_shape.slot_map):
            raise self.fail(
                f"{description}: internal error: incomplete invocation frame"
            )
        if set(current.bindings) != set(frame_mapping.values()):
            raise self.fail(
                f"{description}: invocation frame setup has unexpected or "
                f"missing bindings"
            )

        frame_name = self.fresh_name()
        frame_mapping_tuple = tuple(
            (slot.name, frame_mapping[slot.name]) for slot in frame_shape.slots
        )
        current = self._emit(
            current,
            setup_ops,
            ConstructOp(frame_name, info.symbol, frame_mapping_tuple),
            context=f"{description}: invocation frame construction",
        )
        if set(current.bindings) != {frame_name}:
            raise self.fail(
                f"{description}: invocation frame setup left unexpected bindings"
            )
        old_frame = self.fresh_name()
        current = self._emit(
            current,
            setup_ops,
            PivotOp(frame_name, old_frame, "%Empty"),
            context=f"{description}: invocation pivot",
        )
        current = self._emit(
            current,
            setup_ops,
            DropOp(old_frame),
            context=f"{description}: invocation reverse cleanup",
        )
        setup_command = prepend_ops(
            setup_ops,
            Jump(info.symbol, "self"),
        )

        resume_ops: list[Op] = []
        return_ctx = shape_context(
            info.return_shape,
            selector="ret",
            target_symbol=call_symbol,
        )
        resume_state = State(
            {
                name: LiveBinding(binding, None)
                for name, binding in return_ctx.items()
            },
            {},
        )
        out_name = self.fresh_name()
        resume_state = self._emit(
            resume_state,
            resume_ops,
            BorrowOp(out_name, ModeKind.BORROWS_MUTATES, "ret"),
            paths={out_name: ()},
            context=f"{description}: return output loan",
        )
        displaced = self.fresh_name()
        resume_state = self._emit(
            resume_state,
            resume_ops,
            SwapOp(displaced, out_name, retval_name, "result"),
            context=f"{description}: return value swap",
        )
        resume_state = self._emit(
            resume_state,
            resume_ops,
            DropOp(displaced),
            context=f"{description}: return placeholder drop",
        )
        resume_state = self._emit(
            resume_state,
            resume_ops,
            DiscardOp(out_name),
            context=f"{description}: return output loan discard",
        )
        old_return_frame = self.fresh_name()
        resume_state = self._emit(
            resume_state,
            resume_ops,
            PivotOp("ret", old_return_frame, "%Empty"),
            context=f"{description}: return continuation pivot",
        )
        resume_state = self._emit(
            resume_state,
            resume_ops,
            DropOp(old_return_frame),
            context=f"{description}: return reverse cleanup",
        )
        for name, path in captured_paths.items():
            if name not in resume_state.bindings:
                continue
            binding = resume_state.bindings[name].binding
            if binding.mode.is_persistent:
                path = None
            resume_state.bindings[name] = LiveBinding(binding, path)

        kept_values = set(end_env.values())
        for operand in ret_operands.values():
            if (
                operand.live.binding.mode.is_loan
                and operand.name in resume_state.bindings
                and operand.name not in kept_values
            ):
                resume_state = self._emit(
                    resume_state,
                    resume_ops,
                    DiscardOp(operand.name),
                    context=f"{description}: consumed loan cleanup",
                )
        resume_state, recovery_ops = self._recover_symbols(
            resume_state,
            captured_symbols,
        )
        resume_ops.extend(recovery_ops)
        resume_state.env = dict(end_env)
        resume_state.prune_env()
        if retval_name not in resume_state.bindings:
            raise self.fail("internal error: call result slot is missing")
        result_value = Value(
            retval_name,
            resume_state.bindings[retval_name],
        )
        self._check_expected(result_value, expected, description)
        resumed = finish(result_value, resume_state)
        resume_command = prepend_ops(resume_ops, resumed)
        self.add_case(
            Case(
                info.return_shape.symbol,
                "ret",
                call_symbol,
                resume_command,
            )
        )
        return setup_command

    def _eval_slot_access(
        self,
        expr: SlotAccess,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        if expected.kind is None:
            expected = Expected(kind=ModeKind.BORROWS)
        elif expected.kind.is_persistent:
            raise self.fail(
                f"{description}: slot selection needs an expected loan mode"
            )

        def after_receiver(value: Value, next_state: State) -> Command:
            symbol = value.live.binding.symbol
            if symbol is None:
                raise self.fail(
                    f"{description}: receiver symbol must be known for slot access"
                )
            shape = self.object_shapes.get(symbol)
            if shape is None:
                raise self.fail(
                    f"{description}: shape {symbol!r} is not an object shape"
                )
            if expr.slot not in shape.slot_map:
                raise self.fail(
                    f"{description}: object {symbol!r} has no capture {expr.slot!r}"
                )
            ops: list[Op] = []
            current = next_state
            if value.live.binding.mode.is_loan:
                result = self.fresh_name()
                current = self._emit(
                    current,
                    ops,
                    DerefOp(result, value.name, expr.slot, expected.kind),
                    paths={
                        result: (PathStep(expr.slot, symbol),),
                    },
                    context=description,
                )
                if value.name not in next_state.env.values():
                    current = self._emit(
                        current,
                        ops,
                        DiscardOp(value.name),
                        context=f"{description}: splice receiver loan",
                    )
            else:
                temp = self.fresh_name()
                temp_mode = (
                    ModeKind.BORROWS_MUTATES
                    if expected.kind is ModeKind.BORROWS_MUTATES
                    else ModeKind.BORROWS
                )
                current = self._emit(
                    current,
                    ops,
                    BorrowOp(temp, temp_mode, value.name),
                    paths={temp: ()},
                    context=f"{description}: receiver loan",
                )
                result = self.fresh_name()
                current = self._emit(
                    current,
                    ops,
                    DerefOp(result, temp, expr.slot, expected.kind),
                    paths={
                        result: (PathStep(expr.slot, symbol),),
                    },
                    context=description,
                )
                current = self._emit(
                    current,
                    ops,
                    DiscardOp(temp),
                    context=f"{description}: splice receiver loan",
                )
            result_value = Value(result, current.bindings[result])
            self._check_expected(result_value, expected, description)
            return prepend_ops(ops, finish(result_value, current))

        receiver_expected = (
            Expected(
                kind=ModeKind.BORROWS_MUTATES,
                allow_auto_borrow=True,
            )
            if expected.kind is ModeKind.BORROWS_MUTATES
            else Expected()
        )
        return self._eval_expr(
            expr.receiver,
            state,
            receiver_expected,
            consume=False,
            finish=after_receiver,
            description=f"{description} receiver",
        )

    def _eval_clone(
        self,
        expr: Clone,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        if expected.kind is not None and expected.kind is not ModeKind.MUTATES:
            raise self.fail(f"{description}: clone produces mutates")

        def after_source(value: Value, next_state: State) -> Command:
            referenced = value.name in next_state.env.values()
            ops: list[Op] = []
            current = next_state
            actual = value.live.binding.mode.kind
            clone_source = value.name
            temporary_borrow: str | None = None
            if actual is not ModeKind.BORROWS:
                if not borrow_allows(actual, ModeKind.BORROWS):
                    raise self.fail(
                        f"{description}: mode {actual.value} cannot supply a "
                        f"read-only loan for clone"
                    )
                temporary_borrow = self.fresh_name()
                current = self._emit(
                    current,
                    ops,
                    BorrowOp(temporary_borrow, ModeKind.BORROWS, value.name),
                    paths={temporary_borrow: ()},
                    context=f"{description}: clone source loan",
                )
                clone_source = temporary_borrow
            result_name = self.fresh_name()
            current = self._emit(
                current,
                ops,
                CloneOp(result_name, clone_source),
                context="clone",
            )
            if temporary_borrow is not None:
                current = self._emit(
                    current,
                    ops,
                    DiscardOp(temporary_borrow),
                    context="clone temporary loan cleanup",
                )
            if not referenced and value.name in current.bindings:
                source_binding = current.bindings[value.name].binding
                if source_binding.mode.is_loan:
                    current = self._emit(
                        current,
                        ops,
                        DiscardOp(value.name),
                        context="clone temporary cleanup",
                    )
                elif not descendants(current.ir_ctx(), value.name):
                    current = self._emit(
                        current,
                        ops,
                        DropOp(value.name),
                        context="clone temporary cleanup",
                    )
            result_value = Value(result_name, current.bindings[result_name])
            self._check_expected(result_value, expected, description)
            return prepend_ops(ops, finish(result_value, current))

        return self._eval_expr(
            expr.source,
            state,
            Expected(),
            consume=False,
            finish=after_source,
            description=f"{description} clone operand",
        )

    def _eval_borrow(
        self,
        expr: Borrow,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        if not expr.kind.is_loan:
            raise self.fail("borrow requires a loan mode")
        if expected.kind is not None and expected.kind is not expr.kind:
            raise self.fail(
                f"{description}: borrow mode {expr.kind.value} does not match "
                f"expected {expected.kind.value}"
            )

        def after_lender(value: Value, next_state: State) -> Command:
            ops: list[Op] = []
            result = self.fresh_name()
            current = self._emit(
                next_state,
                ops,
                BorrowOp(result, expr.kind, value.name),
                paths={result: ()},
                context="borrow",
            )
            if (
                value.live.binding.mode.is_loan
                and value.name not in next_state.env.values()
            ):
                current = self._emit(
                    current,
                    ops,
                    DiscardOp(value.name),
                    context="borrow temporary lender cleanup",
                )
            result_value = Value(result, current.bindings[result])
            self._check_expected(result_value, expected, description)
            return prepend_ops(ops, finish(result_value, current))

        lender_expected = (
            Expected(kind=expr.kind)
            if isinstance(expr.lender, SlotAccess)
            else Expected()
        )
        return self._eval_expr(
            expr.lender,
            state,
            lender_expected,
            consume=False,
            finish=after_lender,
            description=f"{description} lender",
        )

    def _eval_fix(
        self,
        expr: Fix,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        if expected.kind is not None and expected.kind is not ModeKind.SHARES:
            raise self.fail(f"{description}: fix produces shares")

        def after_source(value: Value, next_state: State) -> Command:
            ops: list[Op] = []
            current = self._emit(
                next_state,
                ops,
                FixOp(value.name),
                context="fix",
            )
            result_value = Value(value.name, current.bindings[value.name])
            self._check_expected(result_value, expected, description)
            return prepend_ops(ops, finish(result_value, current))

        return self._eval_expr(
            expr.source,
            state,
            Expected(kind=ModeKind.MUTATES, check_lender=True),
            consume=True,
            finish=after_source,
            description=f"{description} fix operand",
        )

    def _eval_share(
        self,
        expr: Share,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        if expected.kind is not None and expected.kind is not ModeKind.SHARES:
            raise self.fail(f"{description}: share produces shares")

        def after_source(value: Value, next_state: State) -> Command:
            ops: list[Op] = []
            current = self._emit(
                next_state,
                ops,
                ShareOp(value.name),
                context="share",
            )
            result_value = Value(value.name, current.bindings[value.name])
            self._check_expected(result_value, expected, description)
            return prepend_ops(ops, finish(result_value, current))

        return self._eval_expr(
            expr.source,
            state,
            Expected(kind=ModeKind.BORROWS_SHARES),
            consume=True,
            finish=after_source,
            description=f"{description} share operand",
        )

    def _eval_swap(
        self,
        expr: Swap,
        state: State,
        expected: Expected,
        finish: Finish,
        description: str,
    ) -> Command:
        def after_receiver(value: Value, next_state: State) -> Command:
            symbol = value.live.binding.symbol
            if symbol is None:
                raise self.fail(
                    f"{description}: swap receiver symbol must be known"
                )
            shape = self.object_shapes.get(symbol)
            if shape is None:
                raise self.fail(
                    f"{description}: swap receiver shape {symbol!r} is unknown"
                )
            slot = shape.slot_map.get(expr.slot)
            if slot is None:
                raise self.fail(
                    f"{description}: object {symbol!r} has no capture {expr.slot!r}"
                )
            if not slot.mode.is_persistent:
                raise self.fail(
                    f"{description}: swap target {expr.slot!r} must be persistent"
                )
            if not all(
                other.mode.lender != expr.slot for other in shape.slots
            ):
                raise self.fail(
                    f"{description}: swap target {expr.slot!r} is not a leaf"
                )
            expected_result = Expected(
                kind=slot.mode.kind,
                check_lender=True,
            )
            next_state, value, reconcile_ops = self._reconcile_operand(
                value,
                next_state,
                ModeKind.BORROWS_MUTATES,
                f"{description} receiver",
            )

            def after_replacement(
                replacement: Value, after_state: State
            ) -> Command:
                if value.name not in after_state.bindings:
                    raise self.fail(
                        f"{description}: swap receiver was consumed while "
                        f"evaluating the replacement"
                    )
                ops: list[Op] = []
                current = after_state
                result_name = self.fresh_name()
                current = self._emit(
                    current,
                    ops,
                    SwapOp(
                        result_name,
                        value.name,
                        expr.slot,
                        replacement.name,
                    ),
                    context="swap",
                )
                if (
                    value.live.binding.mode.is_loan
                    and value.name not in current.env.values()
                ):
                    current = self._emit(
                        current,
                        ops,
                        DiscardOp(value.name),
                        context="swap temporary receiver cleanup",
                    )
                result_value = Value(result_name, current.bindings[result_name])
                self._check_expected(result_value, expected, description)
                return prepend_ops(ops, finish(result_value, current))

            command = self._eval_expr(
                expr.replacement,
                next_state,
                expected_result,
                consume=True,
                finish=after_replacement,
                description=f"{description} replacement",
            )
            return prepend_ops(reconcile_ops, command)

        return self._eval_expr(
            expr.receiver,
            state,
            Expected(
                kind=ModeKind.BORROWS_MUTATES,
                allow_auto_borrow=True,
            ),
            consume=False,
            finish=after_receiver,
            description=f"{description} receiver",
        )

    def _cleanup_to(
        self, state: State, keep: set[str]
    ) -> tuple[list[Op], State]:
        ops: list[Op] = []
        current = state
        while True:
            loan_name = next(
                (
                    name
                    for name, live in current.bindings.items()
                    if name not in keep and live.binding.mode.is_loan
                ),
                None,
            )
            if loan_name is None:
                break
            current = self._emit(
                current,
                ops,
                DiscardOp(loan_name),
                context="cleanup",
            )
        for name in list(current.bindings):
            if name in keep:
                continue
            current = self._emit(
                current,
                ops,
                DropOp(name),
                context="cleanup",
            )
        if set(current.bindings) != keep:
            raise self.fail("cleanup did not leave the expected bindings")
        return ops, current

    def _finish_method_return(
        self,
        value: Value,
        state: State,
        info: MethodInfo,
    ) -> Command:
        result_slot = info.return_shape.slot_map["result"]
        if value.live.binding.mode.kind is not result_slot.mode.kind:
            raise self.fail("return value mode does not match method declaration")
        if result_slot.cloneable and not value.live.binding.cloneable:
            raise self.fail(
                "cloneable method return requires a flagged cloneable value"
            )
        if "ret" not in state.bindings:
            raise self.fail("internal error: method return continuation is missing")
        if value.name == "ret":
            raise self.fail("internal error: return value aliases ret")
        return_ops, _ = self._cleanup_to(state, {"ret", value.name})
        return prepend_ops(
            return_ops,
            Jump(info.return_shape.symbol, "ret"),
        )

    def _finish_program(self, state: State, *, ops: list[Op]) -> Command:
        del ops
        cleanup_ops, _ = self._cleanup_to(state, set())
        return prepend_ops(cleanup_ops, Halt())


def check_source(program: Program) -> LoweredSource:
    return SourceChecker()._compile_program(program)
