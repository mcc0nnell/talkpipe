"""Independent TPVM v1 interpreter. Integer math only. No eval.

Each value is a signed int32 after every stage. Multiplication that leaves
that range is rejected. RANGE span limits come from bytecode.parse.
"""

from __future__ import annotations

import json
import sys

from bytecode import INT32_MAX, INT32_MIN, parse


class VMError(ValueError):
    """Execution rejected, including signed int32 overflow."""


def run(bytecode_bytes: bytes) -> list[int]:
    """Execute canonical TPVM bytes and return the emitted integers."""
    program = parse(bytecode_bytes)
    lower = program[0][1]
    upper = program[0][2]
    if not isinstance(lower, int) or not isinstance(upper, int):
        raise VMError("RANGE bounds must be ints")
    values = list(range(lower, upper))
    for instr in program[1:-2]:
        factor = instr[1]
        if isinstance(factor, bool) or not isinstance(factor, int):
            raise VMError("SCALE factor must be an int")
        values = [_mul_int32(item, factor) for item in values]
    return values


def _mul_int32(left: int, right: int) -> int:
    product = left * right
    if product < INT32_MIN or product > INT32_MAX:
        raise VMError("signed int32 overflow")
    return product


def main(argv: list[str] | None = None) -> None:
    """Read a bytecode file and print a deterministic JSON array."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        raise SystemExit("usage: python_vm.py <bytecode-file>")
    with open(args[0], "rb") as handle:
        data = handle.read()
    json.dump(run(data), sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
