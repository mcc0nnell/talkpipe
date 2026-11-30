"""Compile a closed ChatterLang subset to TPVM v1 bytecode.

Uses talkpipe.chatterlang.parsers.script_parser only. No plugin imports,
no eval, and no synthetic grammar. Unknown or non-literal structure raises
PortableCompileError.
"""

from __future__ import annotations

from parsy import ParseError

from talkpipe.chatterlang.parsers import (
    ForkNode,
    Identifier,
    InputNode,
    ParsedLoop,
    ParsedPipeline,
    ParsedScript,
    SegmentNode,
    VariableName,
    script_parser,
)

from bytecode import BytecodeError, serialize

# Decorator defaults on talkpipe.pipe.math (range lower=0/upper=10, scale
# multiplier=2) were read from source, but this module must not import that
# plugin. Omitting a field is therefore rejected so behavior cannot drift
# from an unverified default.


class PortableCompileError(ValueError):
    """Source is outside the portable range/scale subset."""


def compile_source(source: str) -> bytes:
    """Compile one range | scale* pipeline to canonical TPVM bytes."""
    if not isinstance(source, str):
        raise PortableCompileError("source must be a string")
    try:
        parsed = script_parser.parse(source)
    except ParseError as exc:
        raise PortableCompileError(f"malformed ChatterLang: {exc}") from None
    program = _program_from_script(parsed)
    try:
        return serialize(program)
    except BytecodeError as exc:
        raise PortableCompileError(str(exc)) from None


def _program_from_script(parsed: object) -> tuple:
    if not isinstance(parsed, ParsedScript):
        raise PortableCompileError("parser did not return a script")
    if parsed.constants:
        raise PortableCompileError("constants are not supported")
    if len(parsed.pipelines) != 1:
        raise PortableCompileError("exactly one pipeline is required")
    pipeline = parsed.pipelines[0]
    if isinstance(pipeline, ParsedLoop) or not isinstance(pipeline, ParsedPipeline):
        raise PortableCompileError("loops are not supported")
    if pipeline.fork_source is not None or pipeline.fork_target is not None:
        raise PortableCompileError("forks are not supported")
    lower, upper = _range_bounds(pipeline.input_node)
    factors = [_scale_factor(node) for node in pipeline.transforms]
    return (
        ("RANGE", lower, upper),
        *((("SCALE", factor) for factor in factors)),
        ("EMIT",),
        ("HALT",),
    )


def _range_bounds(node: object) -> tuple[int, int]:
    if not isinstance(node, InputNode):
        raise PortableCompileError("pipeline requires an input")
    source = node.source
    if isinstance(source, VariableName) or not isinstance(source, Identifier):
        raise PortableCompileError("input must be the range identifier")
    if source.name != "range":
        raise PortableCompileError("only the range source is supported")
    params = _exact_params(node.params, ("lower", "upper"))
    return params["lower"], params["upper"]


def _scale_factor(node: object) -> int:
    if isinstance(node, (ForkNode, VariableName)) or not isinstance(node, SegmentNode):
        raise PortableCompileError("only scale segments are supported")
    operation = node.operation
    if not isinstance(operation, Identifier) or operation.name != "scale":
        raise PortableCompileError("only the scale segment is supported")
    params = _exact_params(node.params, ("multiplier",))
    return params["multiplier"]


def _exact_params(params: object, required: tuple[str, ...]) -> dict[str, int]:
    if not isinstance(params, dict):
        raise PortableCompileError("parameters must be a dict")
    if set(params.keys()) != set(required):
        raise PortableCompileError(
            "parameters must be exactly " + ", ".join(required)
        )
    out: dict[str, int] = {}
    for key in required:
        if not isinstance(key, str):
            raise PortableCompileError("parameter names must be strings")
        value = params[key]
        if isinstance(value, bool) or not isinstance(value, int):
            raise PortableCompileError(f"{key} must be a strict integer literal")
        out[key] = value
    return out
