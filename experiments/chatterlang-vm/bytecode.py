"""TPVM v1 bytecode. Standard library only. Fail closed. No eval.

This module covers only the v1 subset: RANGE, zero or more SCALE, EMIT, HALT.
"""

from __future__ import annotations

import struct
from typing import Tuple

MAGIC = b"TPVM"
VERSION = 1

OP_RANGE = 0x10
OP_SCALE = 0x20
OP_EMIT = 0x30
OP_HALT = 0xFF

_NAME_TO_OP = {
    "RANGE": OP_RANGE,
    "SCALE": OP_SCALE,
    "EMIT": OP_EMIT,
    "HALT": OP_HALT,
}
_OP_TO_NAME = {op: name for name, op in _NAME_TO_OP.items()}
_ARITY = {
    "RANGE": 2,
    "SCALE": 1,
    "EMIT": 0,
    "HALT": 0,
}

INT32_MIN = -2147483648
INT32_MAX = 2147483647
MAX_SPAN = 100_000
MAX_INSTRUCTIONS = 65535

Instruction = Tuple[object, ...]
Program = Tuple[Instruction, ...]


class BytecodeError(ValueError):
    """Rejected TPVM v1 bytecode or program."""


def serialize(program: Program) -> bytes:
    """Encode a tuple of instruction tuples to canonical TPVM v1 bytes."""
    _validate_program(program)
    if len(program) > MAX_INSTRUCTIONS:
        raise BytecodeError("instruction count exceeds uint16")
    out = bytearray()
    out += MAGIC
    out.append(VERSION)
    out += struct.pack(">H", len(program))
    for instr in program:
        name = instr[0]
        out.append(_NAME_TO_OP[name])
        for operand in instr[1:]:
            out += struct.pack(">i", operand)
    return bytes(out)


def parse(data: bytes) -> Program:
    """Decode canonical TPVM v1 bytes to a tuple of instruction tuples."""
    if not isinstance(data, bytes):
        raise BytecodeError("bytecode must be bytes")
    if len(data) < 7:
        raise BytecodeError("malformed header")
    if data[:4] != MAGIC:
        raise BytecodeError("bad magic")
    version = data[4]
    if version != VERSION:
        raise BytecodeError(f"unsupported version {version}")
    count = struct.unpack_from(">H", data, 5)[0]
    offset = 7
    instructions = []
    for _ in range(count):
        if offset >= len(data):
            raise BytecodeError("truncated input")
        opcode = data[offset]
        offset += 1
        name = _OP_TO_NAME.get(opcode)
        if name is None:
            raise BytecodeError(f"unknown opcode 0x{opcode:02x}")
        arity = _ARITY[name]
        need = arity * 4
        if offset + need > len(data):
            raise BytecodeError("truncated input")
        operands = []
        for _op_i in range(arity):
            operands.append(struct.unpack_from(">i", data, offset)[0])
            offset += 4
        instructions.append((name, *operands))
    if offset != len(data):
        raise BytecodeError("trailing garbage")
    program = tuple(instructions)
    _validate_program(program)
    return program


def _require_int32(value: object, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BytecodeError(f"{what} must be a signed int32")
    if value < INT32_MIN or value > INT32_MAX:
        raise BytecodeError(f"{what} outside signed int32")
    return value


def _validate_program(program: object) -> None:
    if not isinstance(program, tuple):
        raise BytecodeError("program must be a tuple of instruction tuples")
    if len(program) > MAX_INSTRUCTIONS:
        raise BytecodeError("instruction count exceeds uint16")
    if len(program) < 3:
        raise BytecodeError("missing required opcode")

    for instr in program:
        if not isinstance(instr, tuple) or not instr:
            raise BytecodeError("instruction must be a non-empty tuple")
        name = instr[0]
        if not isinstance(name, str) or name not in _ARITY:
            raise BytecodeError("unknown opcode")
        expected = _ARITY[name]
        if len(instr) - 1 != expected:
            raise BytecodeError(f"{name} arity must be {expected}")
        if name == "RANGE":
            lower = _require_int32(instr[1], "RANGE lower")
            upper = _require_int32(instr[2], "RANGE upper")
            span = upper - lower
            if span < 0 or span > MAX_SPAN:
                raise BytecodeError("invalid range")
        elif name == "SCALE":
            _require_int32(instr[1], "SCALE factor")

    names = [instr[0] for instr in program]
    if names[0] != "RANGE":
        raise BytecodeError("invalid instruction order")
    if names[-2] != "EMIT" or names[-1] != "HALT":
        raise BytecodeError("invalid instruction order")
    middle = names[1:-2]
    if any(name != "SCALE" for name in middle):
        raise BytecodeError("invalid instruction order")
    if names.count("RANGE") != 1 or names.count("EMIT") != 1 or names.count("HALT") != 1:
        raise BytecodeError("duplicate or missing opcode")
