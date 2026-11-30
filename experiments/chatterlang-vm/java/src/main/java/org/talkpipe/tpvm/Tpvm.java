package org.talkpipe.tpvm;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

/**
 * Independent TPVM v1 interpreter. Integer math only.
 *
 * Binary layout: magic {@code TPVM}, version u8 = 1, big-endian instruction
 * count u16, then instructions. RANGE 0x10 (two signed int32), SCALE 0x20
 * (one signed int32), EMIT 0x30, HALT 0xff. A program is one RANGE, zero or
 * more SCALE, EMIT, HALT. Each SCALE multiplies every value and must stay
 * inside signed int32.
 */
public final class Tpvm {
    static final int VERSION = 1;
    static final int OP_RANGE = 0x10;
    static final int OP_SCALE = 0x20;
    static final int OP_EMIT = 0x30;
    static final int OP_HALT = 0xff;
    static final int INT32_MIN = -2147483648;
    static final int INT32_MAX = 2147483647;
    static final int MAX_SPAN = 100_000;

    private static final byte[] MAGIC = {'T', 'P', 'V', 'M'};

    private Tpvm() {}

    public static void main(String[] args) {
        if (args.length != 1) {
            System.err.println("usage: Tpvm <bytecode-file>");
            System.exit(2);
        }
        try {
            byte[] data = Files.readAllBytes(Path.of(args[0]));
            int[] values = execute(data);
            System.out.print(toJson(values));
        } catch (TpvmException | IOException ex) {
            String msg = ex.getMessage();
            if (msg == null || msg.isEmpty()) {
                msg = ex.getClass().getSimpleName();
            }
            System.err.println(msg);
            System.exit(1);
        }
    }

    /**
     * Parse canonical TPVM bytes and reject malformed programs.
     * Does not execute the instruction stream.
     */
    public static void validate(byte[] data) {
        parse(data);
    }

    /** Execute canonical TPVM bytes. Values are the inclusive-exclusive range after each SCALE. */
    public static int[] execute(byte[] data) {
        Program program = parse(data);
        int lower = program.rangeLower;
        int upper = program.rangeUpper;
        long span = (long) upper - (long) lower;
        int[] values = new int[(int) span];
        for (int i = 0; i < values.length; i++) {
            values[i] = (int) ((long) lower + i);
        }
        for (int factor : program.scales) {
            for (int i = 0; i < values.length; i++) {
                values[i] = mulInt32(values[i], factor);
            }
        }
        return values;
    }

    static int mulInt32(int left, int right) {
        long product = (long) left * (long) right;
        if (product < INT32_MIN || product > INT32_MAX) {
            throw new TpvmException("signed int32 overflow");
        }
        return (int) product;
    }

    /** Compact JSON integer array plus a trailing newline, matching the CLI. */
    public static String toJson(int[] values) {
        StringBuilder out = new StringBuilder(values.length * 4 + 2);
        out.append('[');
        for (int i = 0; i < values.length; i++) {
            if (i > 0) {
                out.append(',');
            }
            out.append(values[i]);
        }
        out.append(']');
        out.append('\n');
        return out.toString();
    }

    static Program parse(byte[] data) {
        if (data == null) {
            throw new TpvmException("bytecode must be bytes");
        }
        if (data.length < 7) {
            throw new TpvmException("malformed header");
        }
        if (!Arrays.equals(data, 0, 4, MAGIC, 0, 4)) {
            throw new TpvmException("bad magic");
        }
        int version = data[4] & 0xff;
        if (version != VERSION) {
            throw new TpvmException("unsupported version " + version);
        }
        int count = u16(data, 5);
        int offset = 7;
        int[] opcodes = new int[count];
        int[][] operands = new int[count][];
        for (int n = 0; n < count; n++) {
            if (offset >= data.length) {
                throw new TpvmException("truncated input");
            }
            int opcode = data[offset] & 0xff;
            offset += 1;
            int arity = arity(opcode);
            int need = arity * 4;
            if (offset + need > data.length) {
                throw new TpvmException("truncated input");
            }
            int[] args = new int[arity];
            for (int a = 0; a < arity; a++) {
                args[a] = i32(data, offset);
                offset += 4;
            }
            opcodes[n] = opcode;
            operands[n] = args;
        }
        if (offset != data.length) {
            throw new TpvmException("trailing garbage");
        }
        return validate(opcodes, operands);
    }

    private static int arity(int opcode) {
        return switch (opcode) {
            case OP_RANGE -> 2;
            case OP_SCALE -> 1;
            case OP_EMIT, OP_HALT -> 0;
            default -> throw new TpvmException(String.format("unknown opcode 0x%02x", opcode));
        };
    }

    private static Program validate(int[] opcodes, int[][] operands) {
        if (opcodes.length < 3) {
            throw new TpvmException("missing required opcode");
        }
        int rangeCount = 0;
        int emitCount = 0;
        int haltCount = 0;
        for (int opcode : opcodes) {
            if (opcode == OP_RANGE) {
                rangeCount++;
            } else if (opcode == OP_EMIT) {
                emitCount++;
            } else if (opcode == OP_HALT) {
                haltCount++;
            }
        }
        if (rangeCount != 1 || emitCount != 1 || haltCount != 1) {
            throw new TpvmException("duplicate or missing opcode");
        }
        if (opcodes[0] != OP_RANGE || opcodes[opcodes.length - 2] != OP_EMIT
                || opcodes[opcodes.length - 1] != OP_HALT) {
            throw new TpvmException("invalid instruction order");
        }
        for (int i = 1; i < opcodes.length - 2; i++) {
            if (opcodes[i] != OP_SCALE) {
                throw new TpvmException("invalid instruction order");
            }
        }
        int lower = operands[0][0];
        int upper = operands[0][1];
        long span = (long) upper - (long) lower;
        if (span < 0 || span > MAX_SPAN) {
            throw new TpvmException("invalid range");
        }
        int[] scales = new int[opcodes.length - 3];
        for (int i = 0; i < scales.length; i++) {
            scales[i] = operands[i + 1][0];
        }
        return new Program(lower, upper, scales);
    }

    private static int u16(byte[] data, int offset) {
        return ((data[offset] & 0xff) << 8) | (data[offset + 1] & 0xff);
    }

    private static int i32(byte[] data, int offset) {
        return ((data[offset] & 0xff) << 24)
                | ((data[offset + 1] & 0xff) << 16)
                | ((data[offset + 2] & 0xff) << 8)
                | (data[offset + 3] & 0xff);
    }

    static final class Program {
        final int rangeLower;
        final int rangeUpper;
        final int[] scales;

        Program(int rangeLower, int rangeUpper, int[] scales) {
            this.rangeLower = rangeLower;
            this.rangeUpper = rangeUpper;
            this.scales = scales;
        }
    }

    static final class TpvmException extends IllegalArgumentException {
        TpvmException(String message) {
            super(message);
        }
    }
}
