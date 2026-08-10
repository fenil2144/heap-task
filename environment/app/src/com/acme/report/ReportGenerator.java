package com.acme.report;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Aggregates the raw order feed into per-customer settlement totals.
 */
public final class ReportGenerator {

    private static final int FIELD_COUNT = 5;

    public void generate(Path input, Path output) throws IOException {
        List<String> lines = Files.readAllLines(input);

        Map<String, double[]> totals = new HashMap<>();
        int skipped = 0;

        // Row 0 is the header.
        for (int i = 1; i < lines.size(); i++) {
            String[] parts = lines.get(i).split(",");

            String customerId = parts[1];
            String currency = parts[2];
            double amount = Double.parseDouble(parts[3]);

            LocalDateTime createdAt =
                    LocalDateTime.parse(parts[4], DateTimeFormatter.ISO_OFFSET_DATE_TIME);
            String date = createdAt.toLocalDate().toString();

            String key = customerId + "," + currency + "," + date;
            double[] aggregate = totals.computeIfAbsent(key, k -> new double[FIELD_COUNT]);
            aggregate[0] += amount;
            aggregate[1] += 1;
        }

        List<String> reportLines = new ArrayList<>();
        for (Map.Entry<String, double[]> entry : totals.entrySet()) {
            double total = entry.getValue()[0];
            long orderCount = (long) entry.getValue()[1];
            reportLines.add(entry.getKey() + "," + String.format("%.2f", total) + "," + orderCount);
        }

        Files.write(output, reportLines);
        System.out.println("skipped=" + skipped);
    }
}
