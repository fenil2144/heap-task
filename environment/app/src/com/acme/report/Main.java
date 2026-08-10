package com.acme.report;

import java.nio.file.Path;

/**
 * Entry point for the nightly settlement report job.
 */
public final class Main {

    public static void main(String[] args) throws Exception {
        if (args.length != 2) {
            System.err.println("usage: com.acme.report.Main <input.csv> <output.csv>");
            System.exit(2);
        }

        ReportGenerator generator = new ReportGenerator();
        generator.generate(Path.of(args[0]), Path.of(args[1]));
    }
}
