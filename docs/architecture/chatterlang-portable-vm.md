# ChatterLang Portable Virtual Machine — experimental architecture contract

**Status:** Experimental v1 subset implemented and differentially tested in
`experiments/chatterlang-vm` on branch `feat/chatterlang-portable-vm-m4`.
Not integrated into TalkPipe. The binary layout is not a production-stable
protocol. Maven 4.0.0-rc-7 preview builds the parent reactor
(`chatterlang-vm-parent`, `tpvm`, `tpvm-maven-plugin`). The plugin validates
and runs already-compiled `.tpvm` files. It does not compile ChatterLang
source. RC-7 is not GA and is not production-safe.

**Scope:** Isolated experiment in the user's TalkPipe fork. Preserve the native
Python compiler, parser, plugin registry, and runtime behavior.

## Design invariant

ChatterLang source compiles through the existing parser AST into a versioned,
typed, deterministic intermediate representation. Independent Python and Java 21
VMs execute exactly the same bytecode. Maven 4 manages build, testing, dependencies
and artifact publication; Maven is not the VM.

Unsupported components, loops, forks, dynamic Python expressions, network I/O,
and untyped plugin calls must fail closed. Do not silently skip unsupported
operations or claim full ChatterLang compatibility.

## First conformance fixture

Existing TalkPipe compiler source:

    INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]

Native output independently verified on Butcher on 2026-11-12:

    [0, 2, 4, 6, 8]

The first milestone MUST use the existing TalkPipe parser AST to compile this
exact input and assert equal observed results across native Python TalkPipe,
the independent Python TPVM interpreter and the Java TPVM interpreter.

## Experimental TPVM v1 binary format — subset verified, not production-stable

- Four-byte ASCII magic: TPVM.
- One-byte format version: 0x01.
- Unsigned big-endian 16-bit instruction count.
- All numeric operands: signed big-endian 32-bit integers.
- Opcode 0x10 RANGE: lower inclusive, upper exclusive; emit integer stream.
- Opcode 0x20 SCALE: signed multiplier; multiply each stream element.
- Opcode 0x30 EMIT: expose stream values in source order.
- Opcode 0xFF HALT: terminate.
- Version 1: one RANGE, zero or more SCALE, one EMIT, one final HALT.
- Fail closed on unknown version or opcode, invalid instruction order, truncated
  or extra bytes, invalid bounds, overflow and excessive item count
  (initial proposed maximum: 100,000).
- Deterministic serialization required: same AST and v1 rules, same bytes.
- Values are signed int32; overflow must reject, not wrap.
- The binary layout above is what the experiment encodes and runs. It is a
  versioned experiment, not a frozen production contract. A later version may
  change it. Call it stable only after a published compatibility statement
  and tests beyond this subset.

Future versions may add typed strings, streams, state, branches and structured
concurrency only with a formally versioned compatibility contract.

## Maven 4 architecture

The Java VM compiles and runs without Maven using javac/java 21. That path
is what the differential tests use. Maven is an outer build/distribution
layer, not the VM.

`experiments/chatterlang-vm/pom.xml` is a Maven 4 model 4.1.0 parent with
`root="true"` and packaging `pom` (`org.talkpipe:chatterlang-vm-parent:0.1.0`).
JDK 21 is `maven.compiler.release`. Default lifecycle plugin versions are
pinned in `pluginManagement` (clean 3.5.0, resources 3.5.0, compiler 3.16.0,
surefire 3.6.0, jar 3.5.1, install 3.2.0). The parent does not list `<modules>` or
`<subprojects>`. Maven 4 automatic discovery includes only immediate child
POMs: `java/` (jar `tpvm`) and `maven-plugin/` (`tpvm-maven-plugin`). That
discovery is Maven 4-specific. Maven 3 will not assemble this reactor without
an explicit module list. Child POMs name the parent with
`<relativePath>../pom.xml</relativePath>` only. Model 4.1.0 rejects repeating
parent coordinates next to `relativePath`.

`tpvm-maven-plugin` depends on `org.talkpipe:tpvm` and on the classic Maven
Plugin API 3.9.9 plus plugin annotations 3.16.0, both `provided`. The classic
API is deliberate so the plugin is designed for Maven 3.9+ compatibility.
It has only been run under Maven 4.0.0-rc-7; Maven 3 execution remains
unverified. There is no Maven 4-only plugin API, no custom
packaging, and no lifecycle extension. `maven-plugin-plugin` 3.16.0 sets
`goalPrefix` `tpvm`.

Goals operate on compiled `.tpvm` artifacts:

- `tpvm:validate` is bound to the validate phase by its `defaultPhase`. It
  parses each regular `.tpvm` file via `Tpvm.validate` and does not execute.
- `tpvm:run` is explicit (`-Dtpvm.program`, optional `-Dtpvm.outputFile`)
  and calls `Tpvm.execute`. Output is the CLI JSON integer array.

ChatterLang source compilation remains the Python parser plus
`tpvm_compiler.py`. `.tpvm` is the cross-language artifact. Maven is not the
VM. The fixture `fixtures/maven-consumer/` is outside the reactor (not an
immediate child POM) and sets its own `root="true"` so a direct `-f` build is
a separate Maven root. It declares the plugin, binds `validate`, and ships one
compiler-produced `.tpvm` program. Plugin execution does not invoke Python.

No Java unit tests are configured in Maven. RC-7 is preview software, not GA.
Goals named `chatter:compile`, `chatter:test`, `chatter:verify`, and
`chatter:package` remain unimplemented.

Published artifacts eventually require a runtime contract, component versions,
capability manifest, content digest, provenance and conformance evidence.

## Security and acceptance gates

The JVM is not a security sandbox. Isolation for untrusted programs must use
separate processes/containers, bounded execution and explicit capability grants.

Claim milestone completion only after all of the following:

1. A test first fails for the missing VM, then passes after implementation.
2. Real parser AST emits deterministic TPVM bytes from the native fixture.
3. Separate Python and Java interpreters run exactly the same byte file.
4. Automated differential assertion compares both VMs against native TalkPipe,
   including output order, numbers, failures and termination.
5. Negative tests cover unknown, malformed, truncated, trailing and overflow
   bytecode and all unsupported source constructs.
6. Exact executed commands, pass counts and unresolved limitations are reported.
7. Maven 4.0.0-rc-7 preview builds the parent reactor and the `tpvm` plugin
   (`clean verify` / `install`, isolated local repo). The consumer fixture
   runs `validate` and explicit `tpvm:run` on a compiled `.tpvm` file. No
   custom packaging or lifecycle extension. No Maven Java unit tests. RC-7
   is not production-safe.
8. Existing main branch and runtime are unchanged; no upstream push/PR by default.

## Verified local evidence — 2026-11-12

- Original fork baseline: 1b40f4c73a27a6ffb72f4715f5768c7cb12f3ffd
- Worktree branch: feat/chatterlang-portable-vm-m4
- Existing .venv symlink points to prepared TalkPipe Python environment.
- Native reference: `INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]`
  yields `[0, 2, 4, 6, 8]` from `talkpipe.chatterlang.compiler.compile`.
- The same bytes from `tpvm_compiler.compile_source` produce that list from
  `python_vm.run` and from `org.talkpipe.tpvm.Tpvm` (javac/java 21, one class
  directory per test class). An earlier pass of the unit tests reported 31
  tests ok. An orchestrator pass of 30 random programs and 75 corrupted
  blobs (seed 20261112) reported zero differential mismatches before those
  cases were added to `JavaVmTests`. Re-run the unittest command below after
  edits; do not treat this paragraph as a substitute for that run.
- Final independent post-implementation test run: 39 tests, 0 failures/errors
  in 9.554 seconds (`PYTHONPATH=src .venv/bin/python -m unittest discover -s
  experiments/chatterlang-vm -p 'test_*.py' -v`). That is 33 VM tests plus 6
  Maven plugin source-contract tests, including 30 deterministic
  native/Python/Java programs and 75 corrupted bytecode cases. An initial
  pre-implementation failing red-phase test was not captured; that process
  gate remains unverified.
- Java/Javac available: OpenJDK 21.0.12.1.
- Maven 4.0.0-rc-7 preview (not GA, not production-safe): orchestrator
  re-ran after `maven-install-plugin` 3.2.0 was pinned and the consumer POM
  set `root="true"`. Isolated repo
  `-Dmaven.repo.local=/tmp/tpvm-maven4-rc7/repository` because
  `/home/commander/.m2` is unwritable. All four POM files parse. Maven 4
  auto-discovered two child POMs. Parent `clean verify` succeeded
  warning-free for `chatterlang-vm-parent`, `tpvm`, and
  `tpvm-maven-plugin`. `install` succeeded warning-free with install plugin
  3.2.0. Separate consumer `validate` succeeded warning-free and validated
  1 file. Explicit `tpvm:run` wrote exactly `[0,2,4,6,8]`. A temporary
  malformed `invalid.tpvm` made consumer `validate` fail nonzero and report
  `Invalid TPVM bytecode invalid.tpvm: malformed header`; the temporary file
  was removed. The plugin is designed against the classic Maven Plugin API
  3.9.9 for Maven 3.9+ compatibility, and has only been executed under
  Maven 4.0.0-rc-7; Maven 3 execution remains unverified. It operates on
  already compiled bytecode and does not compile ChatterLang source. No
  custom packaging and no lifecycle extension. No Java tests under Maven.
  The Python suite still differentially tests the VMs.
- No TalkPipe production integration. No networking. No TalkPipe pipeline
  component or plugin execution, and no arbitrary ChatterLang pipeline
  execution. The two TPVM Maven goals `tpvm:validate` and `tpvm:run` are
  implemented and were executed on compiled `.tpvm` files. The JVM is not
  an untrusted-program sandbox. Unsupported ChatterLang constructs fail
  closed in the experimental compiler. General language compatibility is
  not claimed. The v1 byte layout is not production-stable.

Remaining limits: only explicit `range` plus up to the encoded `scale`
chain; signed int32 only; span at most 100000; no strings, forks, loops,
I/O, or dynamic expressions; Python and Java binaries stay hand-maintained
twins; Maven 4 parent and `tpvm:validate` / `tpvm:run` are a preview RC-7
build layer over compiled `.tpvm` files only.

Native reference reproduction from this worktree:

    PYTHONPATH=src .venv/bin/python -c 'from talkpipe.chatterlang.compiler import compile; print(list(compile("INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]")()))'
