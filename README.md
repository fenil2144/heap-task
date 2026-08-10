# fenil2144/task-2

A terminal task in the **processing** category.

## The problem

`/app` holds a Java 17 batch job that turns a raw order feed into a settlement report,
aggregated per `(customer_id, currency, utc_date)`. It works on the small sample committed to the
image, but it breaks against the production feed in four independent ways:

| Symptom | Cause in the starting state |
| --- | --- |
| Job dies partway through | `Files.readAllLines` pulls the whole feed into a 64 MB heap |
| Totals off by a few cents | `double` accumulation drifts once a group has ~100k orders |
| Rows land under the wrong date | The UTC offset is dropped, so the written wall-clock date is used |
| A damaged row aborts the run | Parse failures propagate instead of being skipped and counted |
| Report lines shuffle between runs | `HashMap` iteration order, never sorted |

The agent has to stream the feed, keep money exact, bucket by UTC date, tolerate malformed rows,
and emit deterministic sorted output.

## Layout

- `instruction.md` — the brief the agent sees
- `environment/` — Dockerfile plus the broken Java project copied to `/app`
- `solution/solve.sh` — reference fix (streaming + `BigDecimal` + `ZoneOffset.UTC`)
- `tests/test_outputs.py` — hidden tests

## Grading contract

The tests compile `/app/src` themselves and launch the job directly:

```
javac -d <dir> $(find /app/src -name '*.java')
java -Xmx64m -cp <dir> com.acme.report.Main <input.csv> <output.csv>
```

The heap cap therefore cannot be raised by editing `run.sh`, and the entry point cannot drift.
Tests run with `TZ=Asia/Kolkata` so a solution that leans on the machine's default time zone fails.

## Validation

```bash
harbor run -p . --agent oracle
harbor run -p . --agent claude-code --model claude-opus-4-8 --n-attempts 5
```
