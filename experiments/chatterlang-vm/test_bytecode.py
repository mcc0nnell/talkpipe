"""Unit tests for the TPVM v1 bytecode subset only.

Limited to RANGE, SCALE*, EMIT, HALT. No interpreter and no other opcodes.
"""

import struct
import unittest

from bytecode import BytecodeError, parse, serialize

# range(0, 5) | scale(2)  — four instructions, canonical big-endian layout.
FIXTURE = (
    ("RANGE", 0, 5),
    ("SCALE", 2),
    ("EMIT",),
    ("HALT",),
)
CANONICAL = bytes.fromhex(
    "5450564d"  # TPVM
    "01"  # version
    "0004"  # count
    "10" "00000000" "00000005"  # RANGE 0, 5
    "20" "00000002"  # SCALE 2
    "30"  # EMIT
    "ff"  # HALT
)


class BytecodeTests(unittest.TestCase):
    def test_deterministic_roundtrip_and_canonical_bytes(self):
        first = serialize(FIXTURE)
        second = serialize(FIXTURE)
        self.assertEqual(first, second)
        self.assertEqual(first, CANONICAL)
        self.assertEqual(parse(first), FIXTURE)
        self.assertEqual(parse(CANONICAL), FIXTURE)

    def test_scale_star_including_zero_scales(self):
        bare = (("RANGE", 0, 1), ("EMIT",), ("HALT",))
        parsed = parse(serialize(bare))
        self.assertEqual(parsed, bare)
        multi = (
            ("RANGE", -2, 2),
            ("SCALE", -3),
            ("SCALE", 0),
            ("SCALE", 2147483647),
            ("EMIT",),
            ("HALT",),
        )
        self.assertEqual(parse(serialize(multi)), multi)

    def test_bad_magic(self):
        blob = b"XXXX" + CANONICAL[4:]
        with self.assertRaises(BytecodeError):
            parse(blob)

    def test_bad_version(self):
        blob = bytearray(CANONICAL)
        blob[4] = 2
        with self.assertRaises(BytecodeError):
            parse(bytes(blob))

    def test_unknown_opcode(self):
        blob = bytearray(CANONICAL)
        blob[7] = 0x11
        with self.assertRaises(BytecodeError):
            parse(bytes(blob))

    def test_truncated(self):
        with self.assertRaises(BytecodeError):
            parse(CANONICAL[:6])
        with self.assertRaises(BytecodeError):
            parse(CANONICAL[:-1])
        with self.assertRaises(BytecodeError):
            parse(b"")

    def test_trailing_garbage(self):
        with self.assertRaises(BytecodeError):
            parse(CANONICAL + b"\x00")

    def test_order_duplicate_and_missing(self):
        bad = [
            (("SCALE", 2), ("RANGE", 0, 5), ("EMIT",), ("HALT",)),
            (("RANGE", 0, 5), ("EMIT",), ("SCALE", 2), ("HALT",)),
            (("RANGE", 0, 5), ("HALT",), ("EMIT",)),
            (("RANGE", 0, 5), ("EMIT",)),
            (("RANGE", 0, 5), ("RANGE", 1, 2), ("EMIT",), ("HALT",)),
            (("RANGE", 0, 5), ("SCALE", 1), ("EMIT",), ("EMIT",), ("HALT",)),
            (("RANGE", 0, 5), ("EMIT",), ("HALT",), ("HALT",)),
            (),
        ]
        for program in bad:
            with self.assertRaises(BytecodeError):
                serialize(program)

    def test_bounds(self):
        with self.assertRaises(BytecodeError):
            serialize((("RANGE", 5, 4), ("EMIT",), ("HALT",)))
        with self.assertRaises(BytecodeError):
            serialize((("RANGE", 0, 100001), ("EMIT",), ("HALT",)))
        ok = serialize((("RANGE", 0, 100000), ("EMIT",), ("HALT",)))
        self.assertEqual(parse(ok)[0], ("RANGE", 0, 100000))

    def test_overflow_and_bool_rejected(self):
        with self.assertRaises(BytecodeError):
            serialize((("RANGE", 0, 5), ("SCALE", 2147483648), ("EMIT",), ("HALT",)))
        with self.assertRaises(BytecodeError):
            serialize((("RANGE", -2147483649, 0), ("EMIT",), ("HALT",)))
        with self.assertRaises(BytecodeError):
            serialize((("RANGE", True, 2), ("EMIT",), ("HALT",)))
        with self.assertRaises(BytecodeError):
            serialize((("RANGE", 0, False), ("EMIT",), ("HALT",)))
        with self.assertRaises(BytecodeError):
            serialize((("RANGE", 0, 1), ("SCALE", True), ("EMIT",), ("HALT",)))

    def test_invalid_arity_and_types(self):
        bad = [
            (("RANGE", 0), ("EMIT",), ("HALT",)),
            (("RANGE", 0, 5, 1), ("EMIT",), ("HALT",)),
            (("SCALE",), ("EMIT",), ("HALT",)),
            (("RANGE", 0, 5), ("SCALE", 1, 2), ("EMIT",), ("HALT",)),
            (("RANGE", 0, 5), ("EMIT", 1), ("HALT",)),
            (("RANGE", 0, 5), ("EMIT",), ("HALT", 0)),
            (("RANGE", 1.5, 2), ("EMIT",), ("HALT",)),
            ["RANGE", 0, 5],
            b"TPVM",
        ]
        for program in bad:
            with self.assertRaises(BytecodeError):
                serialize(program)
        with self.assertRaises(BytecodeError):
            parse(bytearray(CANONICAL))

    def test_count_does_not_match_body_is_truncated_or_trailing(self):
        short = bytearray(CANONICAL)
        struct.pack_into(">H", short, 5, 5)
        with self.assertRaises(BytecodeError):
            parse(bytes(short))
        long = bytearray(CANONICAL)
        struct.pack_into(">H", long, 5, 3)
        with self.assertRaises(BytecodeError):
            parse(bytes(long))

    def test_instruction_count_overflow(self):
        scales = tuple(("SCALE", 1) for _ in range(65533))
        program = (("RANGE", 0, 1),) + scales + (("EMIT",), ("HALT",))
        self.assertEqual(len(program), 65536)
        with self.assertRaises(BytecodeError):
            serialize(program)


if __name__ == "__main__":
    unittest.main()
