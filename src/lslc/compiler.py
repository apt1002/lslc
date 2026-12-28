from __future__ import annotations

from dataclasses import dataclass

from .checker import MethodSignature, check_source
from .continuation import ContProgram, format_cont_program
from .model import Program
from .parser import parse_program


@dataclass(frozen=True)
class Compilation:
    source: Program
    continuation: ContProgram
    method_symbols: dict[MethodSignature, str]

    def format(self) -> str:
        return format_cont_program(self.continuation)


def compile_program(program: Program) -> Compilation:
    lowered = check_source(program)
    return Compilation(
        program,
        lowered.program,
        lowered.method_symbols,
    )


def compile_source(source: str) -> Compilation:
    return compile_program(parse_program(source))
