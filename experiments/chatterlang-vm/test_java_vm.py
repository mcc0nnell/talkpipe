"""Differential tests: native TalkPipe, Python TPVM, and the Java 21 TPVM."""

from __future__ import annotations

import json
import random
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from bytecode import BytecodeError, serialize
from python_vm import VMError, run
from talkpipe.chatterlang.compiler import compile as compile_native
from tpvm_compiler import compile_source

FIXTURE = "INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]"
REGRESSION_SEED = 20261112
INT32_MIN = -2147483648
INT32_MAX = 2147483647
JAVA_SOURCE = (
    Path(__file__).resolve().parent
    / "java"
    / "src"
    / "main"
    / "java"
    / "org"
    / "talkpipe"
    / "tpvm"
    / "Tpvm.java"
)


def _native(source: str) -> list[int]:
    return list(compile_native(source)())


def _pack(instructions: list[tuple]) -> bytes:
    body = bytearray()
    for opcode, *operands in instructions:
        body.append(opcode)
        for value in operands:
            body += struct.pack(">i", value)
    return b"TPVM" + bytes([1]) + struct.pack(">H", len(instructions)) + bytes(body)


class JavaVmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.class_dir = Path(cls._tmp.name) / "classes"
        cls.class_dir.mkdir()
        compiled = subprocess.run(
            [
                "javac",
                "--release",
                "21",
                "-encoding",
                "UTF-8",
                "-d",
                str(cls.class_dir),
                str(JAVA_SOURCE),
            ],
            capture_output=True,
            check=False,
        )
        if compiled.returncode != 0:
            raise RuntimeError(
                "javac failed\n"
                + compiled.stdout.decode()
                + compiled.stderr.decode()
            )

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def _java(self, blob: bytes) -> subprocess.CompletedProcess[bytes]:
        path = Path(self._tmp.name) / "program.tpvm"
        path.write_bytes(blob)
        return subprocess.run(
            [
                "java",
                "-cp",
                str(self.class_dir),
                "org.talkpipe.tpvm.Tpvm",
                str(path),
            ],
            capture_output=True,
            check=False,
            timeout=60,
        )

    def _assert_agrees(self, source: str) -> None:
        blob = compile_source(source)
        expected = _native(source)
        self.assertEqual(run(blob), expected)
        proc = self._java(blob)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode())
        text = proc.stdout.decode()
        self.assertEqual(text, json.dumps(expected, separators=(",", ":")) + "\n")
        self.assertEqual(json.loads(text), expected)

    def test_fixture_matches_native_python_and_java(self):
        self._assert_agrees(FIXTURE)
        self.assertEqual(_native(FIXTURE), [0, 2, 4, 6, 8])

    def test_multiple_scale_matches_native_python_and_java(self):
        source = (
            "INPUT FROM range[lower=1, upper=4] | "
            "scale[multiplier=3] | scale[multiplier=-2]"
        )
        self._assert_agrees(source)
        self.assertEqual(_native(source), [-6, -12, -18])

    def test_zero_scales_match_native_python_and_java(self):
        self._assert_agrees("INPUT FROM range[lower=-2, upper=2]")
        self.assertEqual(_native("INPUT FROM range[lower=-2, upper=2]"), [-2, -1, 0, 1])

    def _assert_rejected(self, blob: bytes) -> None:
        proc = self._java(blob)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, b"")
        self.assertTrue(proc.stderr.strip())

    def test_corrupted_header_rejected(self):
        blob = bytearray(compile_source(FIXTURE))
        blob[0:4] = b"XXXX"
        self._assert_rejected(bytes(blob))

    def test_bad_version_rejected(self):
        blob = bytearray(compile_source(FIXTURE))
        blob[4] = 2
        self._assert_rejected(bytes(blob))

    def test_bad_opcode_rejected(self):
        blob = bytearray(compile_source(FIXTURE))
        blob[7] = 0x11
        self._assert_rejected(bytes(blob))

    def test_truncated_rejected(self):
        blob = compile_source(FIXTURE)
        self._assert_rejected(blob[:6])
        self._assert_rejected(blob[:-1])
        self._assert_rejected(b"")

    def test_trailing_garbage_rejected(self):
        self._assert_rejected(compile_source(FIXTURE) + b"\x00")

    def test_invalid_order_rejected(self):
        blob = _pack(
            [
                (0x20, 1),
                (0x10, 0, 1),
                (0x30,),
                (0xFF,),
            ]
        )
        self._assert_rejected(blob)

    def test_arithmetic_overflow_rejected(self):
        wide = serialize(
            (
                ("RANGE", 2, 3),
                ("SCALE", 2_000_000_000),
                ("EMIT",),
                ("HALT",),
            )
        )
        self._assert_rejected(wide)
        chained = compile_source(
            "INPUT FROM range[lower=100000, upper=100001] | "
            "scale[multiplier=1000] | scale[multiplier=100000]"
        )
        # 100000 * 1000 fits in int32; the second multiply does not.
        self.assertEqual(run(compile_source(
            "INPUT FROM range[lower=100000, upper=100001] | scale[multiplier=1000]"
        )), [100_000_000])
        self._assert_rejected(chained)
        self._assert_rejected(
            serialize(
                (
                    ("RANGE", -2147483648, -2147483647),
                    ("SCALE", -1),
                    ("EMIT",),
                    ("HALT",),
                )
            )
        )

    def test_random_valid_programs_match_native_python_and_java(self):
        """30 small RANGE/SCALE programs, seed 20261112. One shared JVM class."""
        sources = _random_sources(30, REGRESSION_SEED)
        self.assertEqual(len(sources), 30)
        for index, source in enumerate(sources):
            with self.subTest(index=index, source=source):
                self._assert_agrees(source)

    def test_corrupted_fixture_python_and_java_agree(self):
        """75 mutations of the reference fixture. A still-valid blob may be accepted."""
        base = compile_source(FIXTURE)
        variants = _corrupted_variants(base, 75, REGRESSION_SEED)
        self.assertEqual(len(variants), 75)
        for index, blob in enumerate(variants):
            with self.subTest(index=index, length=len(blob)):
                self._assert_python_java_agree(blob)

    def _assert_python_java_agree(self, blob: bytes) -> None:
        try:
            py_values = run(blob)
        except (BytecodeError, VMError):
            py_values = None
        proc = self._java(blob)
        java_accept = proc.returncode == 0
        self.assertEqual(
            py_values is not None,
            java_accept,
            "acceptance mismatch "
            f"python={py_values!r} rc={proc.returncode} "
            f"stdout={proc.stdout!r} stderr={proc.stderr!r}",
        )
        if py_values is None:
            self.assertEqual(proc.stdout, b"")
            self.assertTrue(proc.stderr.strip())
            return
        text = proc.stdout.decode()
        self.assertEqual(text, json.dumps(py_values, separators=(",", ":")) + "\n")
        self.assertEqual(json.loads(text), py_values)


def _random_sources(count: int, seed: int) -> list[str]:
    """RANGE with explicit bounds and 0..3 explicit SCALE factors.

    Spans and factors stay small so every product fits in signed int32.
    Native TalkPipe, the Python VM, and the Java VM can then all return
    the same list. The generator does not call javac.
    """
    rng = random.Random(seed)
    sources: list[str] = []
    for _ in range(count):
        lower = rng.randint(-30, 30)
        upper = lower + rng.randint(0, 8)
        factors = [rng.randint(-4, 4) for _ in range(rng.randint(0, 3))]
        values = list(range(lower, upper))
        for factor in factors:
            values = [_checked_mul(item, factor) for item in values]
        parts = [f"INPUT FROM range[lower={lower}, upper={upper}]"]
        parts.extend(f"scale[multiplier={factor}]" for factor in factors)
        sources.append(" | ".join(parts))
    return sources


def _checked_mul(left: int, right: int) -> int:
    product = left * right
    if product < INT32_MIN or product > INT32_MAX:
        raise AssertionError(f"generator produced int32 overflow: {left} * {right}")
    return product


def _corrupted_variants(base: bytes, count: int, seed: int) -> list[bytes]:
    """Deterministic edits of one valid blob. Some edits remain valid TPVM."""
    rng = random.Random(seed)
    variants: list[bytes] = []
    for _ in range(count):
        blob = bytearray(base)
        kind = rng.randrange(8)
        if kind == 0 and blob:
            blob[rng.randrange(len(blob))] ^= 1 << rng.randrange(8)
        elif kind == 1 and blob:
            blob[rng.randrange(len(blob))] = rng.randrange(256)
        elif kind == 2:
            blob = blob[: rng.randrange(0, len(blob) + 1)]
        elif kind == 3:
            extra = bytes(rng.randrange(256) for _ in range(rng.randint(1, 4)))
            blob.extend(extra)
        elif kind == 4:
            index = rng.randrange(len(blob) + 1)
            blob[index:index] = bytes([rng.randrange(256)])
        elif kind == 5 and blob:
            del blob[rng.randrange(len(blob))]
        elif kind == 6 and len(blob) >= 12:
            # Shift one byte inside the operand region. The result can still
            # be a legal program (in-range RANGE/SCALE) or a rejection.
            index = rng.randrange(8, len(blob))
            blob[index] = (blob[index] + rng.choice((-2, -1, 1, 2, 7, 16))) & 0xFF
        elif len(blob) >= 7:
            blob[5] = rng.randrange(256)
            blob[6] = rng.randrange(256)
        variants.append(bytes(blob))
    return variants


if __name__ == "__main__":
    unittest.main()
