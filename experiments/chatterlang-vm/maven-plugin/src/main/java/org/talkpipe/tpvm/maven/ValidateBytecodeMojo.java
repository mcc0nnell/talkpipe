package org.talkpipe.tpvm.maven;

import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.List;
import java.util.stream.Stream;

import org.apache.maven.plugin.AbstractMojo;
import org.apache.maven.plugin.MojoExecutionException;
import org.apache.maven.plugin.MojoFailureException;
import org.apache.maven.plugins.annotations.LifecyclePhase;
import org.apache.maven.plugins.annotations.Mojo;
import org.apache.maven.plugins.annotations.Parameter;
import org.talkpipe.tpvm.Tpvm;

/**
 * Validate already-compiled {@code .tpvm} files. Does not compile ChatterLang source.
 */
@Mojo(name = "validate", defaultPhase = LifecyclePhase.VALIDATE, threadSafe = true)
public class ValidateBytecodeMojo extends AbstractMojo {
    @Parameter(defaultValue = "${project.basedir}/src/main/tpvm")
    private File bytecodeDirectory;

    @Override
    public void execute() throws MojoExecutionException, MojoFailureException {
        if (bytecodeDirectory == null || !bytecodeDirectory.exists()) {
            getLog().info("TPVM bytecode directory absent; skipping validate: " + bytecodeDirectory);
            return;
        }
        if (!bytecodeDirectory.isDirectory()) {
            throw new MojoFailureException(
                    "TPVM bytecode directory is not a directory: " + bytecodeDirectory);
        }
        Path root = bytecodeDirectory.toPath().toAbsolutePath().normalize();
        List<Path> files;
        try (Stream<Path> walk = Files.walk(root)) {
            files = walk.filter(Files::isRegularFile)
                    .filter(path -> path.getFileName().toString().endsWith(".tpvm"))
                    .sorted(Comparator.comparing(path -> root.relativize(path).toString()))
                    .toList();
        } catch (IOException ex) {
            throw new MojoExecutionException("Failed to list TPVM bytecode in " + root, ex);
        }
        for (Path path : files) {
            String relative = root.relativize(path).toString();
            try {
                Tpvm.validate(Files.readAllBytes(path));
            } catch (IllegalArgumentException ex) {
                throw new MojoFailureException(
                        "Invalid TPVM bytecode " + relative + ": " + reason(ex));
            } catch (IOException ex) {
                throw new MojoExecutionException("Failed to read TPVM bytecode " + relative, ex);
            }
        }
        getLog().info("Validated " + files.size() + " TPVM file(s) in " + root);
    }

    private static String reason(Throwable ex) {
        String message = ex.getMessage();
        if (message == null || message.isEmpty()) {
            return ex.getClass().getSimpleName();
        }
        return message;
    }
}
