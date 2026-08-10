#!/bin/bash
set -euo pipefail

cat > /app/src/com/acme/report/ReportGenerator.java <<'EOF'
package com.acme.report;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.IOException;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Aggregates the raw order feed into per-customer settlement totals.
 *
 * The feed is far larger than the heap, so rows are streamed one at a time and only the
 * per-group aggregates are retained. Money is accumulated with BigDecimal so cents stay exact
 * regardless of how many orders a group contains.
 */
public final class ReportGenerator {

    private static final int FIELD_COUNT = 5;

    private record GroupKey(String customerId, String currency, String utcDate) {
    }

    private static final class Aggregate {
        private BigDecimal total = BigDecimal.ZERO;
        private long orderCount;

        void add(BigDecimal amount) {
            total = total.add(amount);
            orderCount++;
        }
    }

    public void generate(Path input, Path output) throws IOException {
        Map<GroupKey, Aggregate> totals = new HashMap<>();
        long skipped = 0;

        try (BufferedReader reader = Files.newBufferedReader(input, StandardCharsets.UTF_8)) {
            String line = reader.readLine(); // header
            while ((line = reader.readLine()) != null) {
                if (line.isBlank()) {
                    continue;
                }

                String[] parts = line.split(",", -1);
                if (parts.length != FIELD_COUNT) {
                    skipped++;
                    continue;
                }

                String customerId = parts[1];
                String currency = parts[2];
                if (customerId.isEmpty() || currency.isEmpty()) {
                    skipped++;
                    continue;
                }

                BigDecimal amount;
                OffsetDateTime createdAt;
                try {
                    amount = new BigDecimal(parts[3]);
                    createdAt = OffsetDateTime.parse(parts[4]);
                } catch (RuntimeException e) {
                    skipped++;
                    continue;
                }

                String utcDate = createdAt.withOffsetSameInstant(ZoneOffset.UTC)
                        .toLocalDate()
                        .toString();

                totals.computeIfAbsent(new GroupKey(customerId, currency, utcDate),
                        k -> new Aggregate()).add(amount);
            }
        }

        List<GroupKey> keys = new ArrayList<>(totals.keySet());
        keys.sort(Comparator.comparing(GroupKey::customerId)
                .thenComparing(GroupKey::currency)
                .thenComparing(GroupKey::utcDate));

        try (BufferedWriter writer = Files.newBufferedWriter(output, StandardCharsets.UTF_8)) {
            for (GroupKey key : keys) {
                Aggregate aggregate = totals.get(key);
                writer.write(key.customerId());
                writer.write(',');
                writer.write(key.currency());
                writer.write(',');
                writer.write(key.utcDate());
                writer.write(',');
                writer.write(aggregate.total.setScale(2, RoundingMode.HALF_UP).toPlainString());
                writer.write(',');
                writer.write(Long.toString(aggregate.orderCount));
                writer.newLine();
            }
        }

        System.out.println("skipped=" + skipped);
    }
}
EOF

/app/build.sh
