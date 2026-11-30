# ChatterLang TPVM experiment

Isolated experiment under `experiments/chatterlang-vm`. It is not imported by the TalkPipe package, not registered as a plugin, and not a production runtime. The bytecode layout is an experimental v1 subset. It is not a stable protocol.

## What has been run

The compiler accepts only one script shape: `INPUT FROM range` with explicit integer `lower` and `upper`, then zero or more `scale` segments with an explicit integer `multiplier`. The TalkPipe parser builds the AST. `tpvm_compiler.py` walks that AST. Anything else — constants, loops, forks, other sources or segments, omitted fields, non-integer literals — is rejected. There is no networking. There is no TalkPipe pipeline component or plugin execution, and no arbitrary ChatterLang pipeline execution. The Maven goals `tpvm:validate` and `tpvm:run` are implemented and run compiled `.tpvm` files only.

Checked v1 bytes:

- Magic `TPVM`, version `1` (u8), big-endian instruction count (u16).
- One `RANGE` `0x10` (signed int32 lower, signed int32 upper), then zero or more `SCALE` `0x20` (signed int32 multiplier), then `EMIT` `0x30`, then `HALT` `0xff`.
- Range length is `upper - lower`, from 0 through 100000. The upper bound is exclusive.
- Each multiplication must stay inside signed int32. Overflow fails that stage.

The Python interpreter (`python_vm.py`) and the Java 21 interpreter (`Tpvm.java`) are separate programs. They share no generated code and do not call each other. Each prints a compact JSON array and a newline on success. On rejection, the Java main writes a diagnostic to stderr, exits non-zero, and leaves stdout empty. The JVM process is not a sandbox and this tree does not claim isolation for untrusted programs.

Verified agreement, on this worktree, for that subset only:

- Reference script `INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]` yields `[0, 2, 4, 6, 8]` from native `talkpipe.chatterlang.compiler.compile`, from `python_vm.run`, and from the Java interpreter.
- Additional fixed cases: a negative second scale, and a range with no scale.
- Header, version, opcode, truncation, trailing-byte, order, and int32-overflow blobs are rejected by the Java interpreter (and the overflow cases by the Python interpreter).
- `JavaVmTests` also draws 30 small valid programs and 75 mutations of the reference blob with `random.Random(20261112)`. The random programs require native, Python VM, and Java JSON to match. Each mutation must be accepted or rejected together; if both accept, the JSON arrays must match. A mutation that is still valid bytecode is allowed to succeed.

This is not evidence that arbitrary ChatterLang source compiles or runs.

## Modules

- `bytecode.py` — encode and decode.
- `tpvm_compiler.py` — one `range | scale*` script to those bytes, using the real TalkPipe parser.
- `python_vm.py` — Python interpreter.
- `java/src/main/java/org/talkpipe/tpvm/Tpvm.java` — Java 21 interpreter. It does not call Python. `Tpvm.validate` parses without executing. `Tpvm.execute` is unchanged.
- `maven-plugin/` — Maven plugin goals `tpvm:validate` and `tpvm:run` for compiled `.tpvm` files. It does not compile ChatterLang source.

## Run the Java class with javac

From this directory, with a JDK 21 `javac` and `java` on `PATH`:

```bash
javac --release 21 -d /tmp/tpvm-classes \
  java/src/main/java/org/talkpipe/tpvm/Tpvm.java
java -cp /tmp/tpvm-classes org.talkpipe.tpvm.Tpvm path/to/program.tpvm
```

`test_java_vm.py` compiles that source once per test class with the installed `javac` into a temporary directory. Later cases reuse those class files. They compare the JVM result with `talkpipe.chatterlang.compiler.compile` and `python_vm.run` on bytecode from `tpvm_compiler.compile_source`.

## Tests

From the repository root:

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s experiments/chatterlang-vm -p 'test_*.py' -v
```

Independent verification on Butcher (2026-11-12), after the Maven warning fixes: 39 tests, 0 failures, 0 errors, 9.554 seconds, using the command above. That is 33 VM tests plus 6 Maven plugin source-contract tests. The initial test-first red phase was not recorded.

No network and no extra installs.

## Maven

`experiments/chatterlang-vm/pom.xml` is the Maven 4 parent (`modelVersion` 4.1.0, `root="true"`, packaging `pom`, `org.talkpipe:chatterlang-vm-parent:0.1.0`). It sets JDK 21 with `maven.compiler.release` and pins default lifecycle plugins in `pluginManagement`: clean 3.5.0, resources 3.5.0, compiler 3.16.0, surefire 3.6.0, jar 3.5.1, install 3.2.0.

There is no `<modules>` or `<subprojects>` list. Maven 4, when the root POM sets `root="true"`, discovers immediate child directories that contain a POM. That picks up `java/` (`org.talkpipe:tpvm`) and `maven-plugin/` (`org.talkpipe:tpvm-maven-plugin`). Automatic subproject discovery is a Maven 4 behavior. Maven 3 requires an explicit module list and will not build this reactor the same way. Child POMs point at the parent with only `<relativePath>../pom.xml</relativePath>`. Model 4.1.0 warns if that element also repeats `groupId` / `artifactId` / `version`; those coordinates are read from the parent file. The consumer fixture lives at `fixtures/maven-consumer/`, which is not an immediate child POM, so it stays outside the reactor.

Maven is the build and lifecycle tool. It is not the VM. These goals do not compile ChatterLang source. Source compilation still goes through the Python TalkPipe parser and `tpvm_compiler.py`. The cross-language artifact is a compiled `.tpvm` file.

The plugin is packaged as `maven-plugin` and exposes:

- `tpvm:validate` — default phase `validate`. Reads regular `.tpvm` files under `src/main/tpvm` (override with the `bytecodeDirectory` parameter) in sorted relative-path order and calls `Tpvm.validate` (parse only, no execute). A missing directory is an INFO skip. An invalid file fails the build with the relative path and reason.
- `tpvm:run` — not bound to a phase. Requires `-Dtpvm.program=<file>`. Optional `-Dtpvm.outputFile=<file>` receives the same compact JSON integer array plus newline that the CLI prints. The result is also logged.

The plugin is compiled against the classic Maven Plugin API 3.9.9 and plugin annotations 3.16.0 (`provided`), plus `org.talkpipe:tpvm`. That API is the Maven 3.9+ plugin contract the plugin is designed against. It has only been run under Maven 4.0.0-rc-7; Maven 3 execution remains unverified. This stage does not use a Maven 4-only plugin API, a custom packaging type, or a lifecycle extension. `maven-plugin-plugin` 3.16.0 sets `goalPrefix` to `tpvm`.

`fixtures/maven-consumer/` is a separate POM (`root="true"`) so Maven 4 treats it as its own build root when that file is the `-f` project. It is not an immediate child of the parent, so parent discovery does not include it. It declares the installed plugin and binds `validate` to the validate phase. `src/main/tpvm/range-scale.tpvm` is the real compiler output for `INPUT FROM range[lower=0, upper=5] | scale[multiplier=2]`.

Orchestrator re-ran Maven 4.0.0-rc-7 after consumer `root="true"` and the install 3.2.0 pin. Automatic discovery built three projects: `chatterlang-vm-parent`, `tpvm`, and `tpvm-maven-plugin`. All four POM files parse. Parent `clean verify` succeeded warning-free. `install` succeeded warning-free with `maven-install-plugin` 3.2.0. Separate consumer `validate` succeeded warning-free and validated 1 `.tpvm` file. Explicit `tpvm:run` wrote a file containing exactly `[0,2,4,6,8]`. A temporary malformed `invalid.tpvm` made consumer `validate` fail nonzero and report `Invalid TPVM bytecode invalid.tpvm: malformed header`; the temporary file was removed. XML parsing of the four POMs succeeded. `git diff --check` was clean on that run.

Maven 4.0.0-rc-7 (preview, not GA, not production-safe) is invoked with an isolated local repository because `/home/commander/.m2` is not writable:

```bash
mvn -f experiments/chatterlang-vm/pom.xml -B -ntp \
  -Dmaven.repo.local=/tmp/tpvm-maven4-rc7/repository \
  clean verify
mvn -f experiments/chatterlang-vm/pom.xml -B -ntp \
  -Dmaven.repo.local=/tmp/tpvm-maven4-rc7/repository \
  install
mvn -f experiments/chatterlang-vm/fixtures/maven-consumer/pom.xml -B -ntp \
  -Dmaven.repo.local=/tmp/tpvm-maven4-rc7/repository \
  validate
mvn -f experiments/chatterlang-vm/fixtures/maven-consumer/pom.xml -B -ntp \
  -Dmaven.repo.local=/tmp/tpvm-maven4-rc7/repository \
  -Dtpvm.program=src/main/tpvm/range-scale.tpvm \
  -Dtpvm.outputFile=/tmp/tpvm-maven-consumer-out.json \
  tpvm:run
```

No Java unit tests are configured in Maven. Maven does not compile ChatterLang source. `test_java_vm.py` still compiles `Tpvm.java` with `javac`. `test_maven_plugin.py` checks POM and source contracts and the fixture bytes (6 tests in the 39-test suite). It does not invoke Maven. The two TPVM goals do not call Python. The JVM is not a sandbox.

## Recovery verification (2026-11-30)

The unpublished source and Maven experiment were recovered from the local JVM worktree onto a separate branch based on the current fork main. No runtime package or dependency-lock changes. The existing Python environment and cached Maven 4.0.0-rc-7 repository were reused. Fresh checks on Butcher: 39/39 Python/Java/native comparison and Maven source-contract tests; offline reactor clean verify and install; separate consumer validate (one file); explicit run returned exactly `[0,2,4,6,8]`; a temporary wrong-magic file caused a nonzero validation failure with `bad magic`. The temporary file was removed. No Maven 3 execution, clean dependency install or full TalkPipe test suite was performed. Repository-wide Ruff lint/format and mypy commands were attempted but those executables are absent; the quality gate remains outstanding. This is a draft recovery, not a release or production runtime.
