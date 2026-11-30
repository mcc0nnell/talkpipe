"""Compiler and Python VM tests for the TPVM range/scale subset."""

from __future__ import annotations

import io
import json
import unittest

from bytecode import BytecodeError, parse, serialize
from python_vm import VMError, main, run
from talkpipe.chatterlang.compiler import compile as compile_native
from talkpipe.chatterlang.parsers import script_parser
from tpvm_compiler import PortableCompileError, compile_source

FIXTURE = "INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]"


def _native(source: str) -> list[int]:
    return list(compile_native(source)())


class CompilerVmTests(unittest.TestCase):
    def test_fixture_matches_native_and_parser_ast(self):
        parsed = script_parser.parse(FIXTURE)
        self.assertEqual(len(parsed.pipelines), 1)
        self.assertEqual(parsed.pipelines[0].input_node.source.name, "range")
        self.assertEqual(
            parsed.pipelines[0].transforms[0].operation.name, "scale"
        )
        blob = compile_source(FIXTURE)
        self.assertEqual(run(blob), _native(FIXTURE))
        self.assertEqual(run(blob), [0, 2, 4, 6, 8])

    def test_bytecode_is_deterministic(self):
        first = compile_source(FIXTURE)
        second = compile_source(FIXTURE)
        self.assertEqual(first, second)
        self.assertEqual(
            parse(first),
            (("RANGE", 0, 5), ("SCALE", 2), ("EMIT",), ("HALT",)),
        )

    def test_multiple_scale_matches_native(self):
        source = (
            "INPUT FROM range[lower=1, upper=4] | "
            "scale[multiplier=3] | scale[multiplier=-2]"
        )
        blob = compile_source(source)
        expected = _native(source)
        self.assertEqual(run(blob), expected)
        self.assertEqual(expected, [-6, -12, -18])
        self.assertEqual(parse(blob)[1:3], (("SCALE", 3), ("SCALE", -2)))

    def test_zero_scales(self):
        source = "INPUT FROM range[lower=-2, upper=2]"
        self.assertEqual(run(compile_source(source)), _native(source))

    def test_unsupported_constructs(self):
        samples = [
            "CONST n = 1; INPUT FROM range[lower=0, upper=1]",
            "LOOP 2 TIMES { INPUT FROM range[lower=0, upper=1] }",
            "INPUT FROM range[lower=0, upper=1] | fork(scale[multiplier=2])",
            "INPUT FROM range[lower=0, upper=1] | @data",
            "INPUT FROM range[lower=0, upper=1]; INPUT FROM range[lower=0, upper=1]",
            "INPUT FROM range[lower=0, upper=1] | print",
            "INPUT FROM range",
            "INPUT FROM range[lower=0, upper=1] | scale",
            "INPUT FROM range[lower=0, upper=1.5]",
            "INPUT FROM range[lower=0, upper=1] | scale[multiplier=2, extra=1]",
            "INPUT FROM @data",
            "NOT CHATTER",
        ]
        for source in samples:
            with self.subTest(source=source):
                with self.assertRaises(PortableCompileError):
                    compile_source(source)

    def test_malformed_bytecode(self):
        with self.assertRaises(BytecodeError):
            run(b"nope")
        with self.assertRaises(BytecodeError):
            run(serialize((("RANGE", 0, 1), ("EMIT",), ("HALT",))) + b"\x00")

    def test_overflow_rejected(self):
        program = (
            ("RANGE", 2, 3),
            ("SCALE", 2_000_000_000),
            ("EMIT",),
            ("HALT",),
        )
        with self.assertRaises(VMError):
            run(serialize(program))
        chained = (
            "INPUT FROM range[lower=100000, upper=100001] | "
            "scale[multiplier=100000] | scale[multiplier=100000]"
        )
        with self.assertRaises(VMError):
            run(compile_source(chained))

    def test_cli_json(self):
        import tempfile
        from pathlib import Path

        blob = compile_source(FIXTURE)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prog.tpvm"
            path.write_bytes(blob)
            buf = io.StringIO()
            old = sys_stdout(buf)
            try:
                main([str(path)])
            finally:
                sys_stdout(old)
        self.assertEqual(json.loads(buf.getvalue()), [0, 2, 4, 6, 8])


def sys_stdout(new):
    import sys

    old = sys.stdout
    sys.stdout = new
    return old


if __name__ == "__main__":
    unittest.main()
