package org.talkpipe.tpvm.maven;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

import org.apache.maven.plugin.AbstractMojo;
import org.apache.maven.plugin.MojoExecutionException;
import org.apache.maven.plugin.MojoFailureException;
import org.apache.maven.plugins.annotations.Mojo;
import org.apache.maven.plugins.annotations.Parameter;
import org.talkpipe.tpvm.Tpvm;

/**
 * Execute one already-compiled {@code .tpvm} program. Does not compile ChatterLang source.
 * Invoked explicitly; it is not bound to a lifecycle phase.
 */
@Mojo(name = "run", threadSafe = true)
public class RunBytecodeMojo extends AbstractMojo {
    @Parameter(property = "tpvm.program", required = true)
    private File program;

    @Parameter(property = "tpvm.outputFile")
    private File outputFile;

    @Override
    public void execute() throws MojoExecutionException, MojoFailureException {
        if (program == null) {
            throw new MojoFailureException("tpvm.program is required");
        }
        byte[] data;
        try {
            data = Files.readAllBytes(program.toPath());
        } catch (IOException ex) {
            throw new MojoExecutionException("Failed to read TPVM program " + program, ex);
        }
        int[] values;
        try {
            values = Tpvm.execute(data);
        } catch (IllegalArgumentException ex) {
            throw new MojoFailureException("Invalid TPVM bytecode " + program + ": " + reason(ex));
        }
        String json = Tpvm.toJson(values);
        if (outputFile != null) {
            try {
                File parent = outputFile.getParentFile();
                if (parent != null) {
                    Files.createDirectories(parent.toPath());
                }
                Files.writeString(outputFile.toPath(), json, StandardCharsets.UTF_8);
            } catch (IOException ex) {
                throw new MojoExecutionException("Failed to write TPVM output " + outputFile, ex);
            }
        }
        getLog().info(json.stripTrailing());
    }

    private static String reason(Throwable ex) {
        String message = ex.getMessage();
        if (message == null || message.isEmpty()) {
            return ex.getClass().getSimpleName();
        }
        return message;
    }
}
