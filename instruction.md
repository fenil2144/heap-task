The nightly settlement report job lives at `/app`. It reads the raw order feed and writes one
aggregated line per customer, currency and day.

It works on `/app/sample/orders_sample.csv`, but it is failing in production against the real feed:
the job dies partway through, and on the days it does finish, finance reports that the totals are
off by a few cents and that rows land under the wrong date.

Fix the job so it meets the specification below.

## How it is built and run

The grader compiles your sources and runs the job itself, with exactly this:

```
javac -d <dir> $(find /app/src -name '*.java')
java -Xmx64m -cp <dir> com.acme.report.Main <input.csv> <output.csv>
```

So:

- Keep the sources under `/app/src`, and keep the main class `com.acme.report.Main` taking
  `<input.csv> <output.csv>` in that order.
- Everything must compile with plain `javac` using only the JDK standard library. There is no
  Maven/Gradle build and no network access — do not add third-party dependencies.
- The 64 MB heap cap is fixed. The grader sets it, so raising `-Xmx` in `/app/run.sh` will not
  change how your code is graded.

`/app/build.sh` and `/app/run.sh` are provided for your own convenience and mirror the above.

## Input

A CSV file with a header line, then one order per line:

```
order_id,customer_id,currency,amount,created_at
A1001,C001,USD,120.50,2024-03-15T09:15:00+00:00
```

- `amount` is a decimal number with at most 2 decimal places. It may be negative (refunds).
- `created_at` is an ISO-8601 timestamp that always carries an explicit UTC offset, for example
  `2024-03-15T23:45:00+05:30`. Different rows may carry different offsets.
- Fields never contain commas, quotes or escapes.
- The real feed is far larger than the 64 MB heap the job is given — it must be processed without
  holding the whole file in memory.

## Output

Write one line per `(customer_id, currency, utc_date)` group, with no header:

```
customer_id,currency,utc_date,total,order_count
```

- `utc_date` is the date the order falls on **in UTC**, formatted `YYYY-MM-DD`. Convert using the
  row's own offset — the machine's local time zone must not affect the result.
- `total` is the exact sum of the group's amounts, written with exactly 2 decimal places, in plain
  decimal notation (no scientific notation, no thousands separators, no currency symbol). Cents
  must be exact no matter how many orders a group contains.
- `order_count` is the number of valid orders in the group.
- Lines are sorted ascending by `customer_id`, then `currency`, then `utc_date`, compared as
  strings.
- The output file is always created, even when no valid orders were found.

## Malformed rows

The real feed contains damaged rows. A malformed row must never abort the run: skip it, keep
going, and count it. A row is malformed if any of these hold:

- it does not have exactly 5 fields
- `amount` is not a valid decimal number
- `created_at` cannot be parsed as an ISO-8601 timestamp with an offset
- `customer_id` or `currency` is empty

Lines that are empty or contain only whitespace are ignored entirely and are **not** counted as
malformed.

After a successful run, print exactly one line to stdout:

```
skipped=<number of malformed rows>
```
