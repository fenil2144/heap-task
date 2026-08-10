"""
Hidden tests for the settlement report job at /app.

The job is compiled and launched by these tests, so the heap cap and the entry point are fixed
here rather than taken from anything the agent can edit.
"""

import os
import pathlib
import subprocess
from decimal import Decimal, ROUND_HALF_UP

import pytest

SRC_DIR = pathlib.Path("/app/src")
MAIN_CLASS = "com.acme.report.Main"
HEAP = "-Xmx64m"
RUN_TZ = "Asia/Kolkata"


@pytest.fixture(scope="session")
def classes_dir(tmp_path_factory):
    """Compiles /app/src with plain javac; fails the suite if the project does not build."""
    out_dir = tmp_path_factory.mktemp("classes")
    sources = sorted(str(p) for p in SRC_DIR.rglob("*.java"))
    assert sources, f"no .java sources found under {SRC_DIR}"

    result = subprocess.run(
        ["javac", "-d", str(out_dir), *sources],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, f"javac failed:\n{result.stdout}\n{result.stderr}"
    return out_dir


def run_job(classes_dir, input_path, output_path, timeout=420):
    env = dict(os.environ)
    env["TZ"] = RUN_TZ
    return subprocess.run(
        [
            "java",
            HEAP,
            "-cp",
            str(classes_dir),
            MAIN_CLASS,
            str(input_path),
            str(output_path),
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
    )


def fmt2(value):
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def expected_report(rows):
    """rows: iterable of (customer_id, currency, utc_date, Decimal amount)."""
    groups = {}
    for customer, currency, utc_date, amount in rows:
        key = (customer, currency, utc_date)
        total, count = groups.get(key, (Decimal("0"), 0))
        groups[key] = (total + amount, count + 1)
    return [
        f"{c},{cur},{d},{fmt2(total)},{count}"
        for (c, cur, d), (total, count) in sorted(groups.items())
    ]


def read_report(path):
    text = pathlib.Path(path).read_text()
    return [line for line in text.split("\n") if line.strip()]


def skipped_count(stdout):
    lines = [line.strip() for line in stdout.split("\n") if line.strip()]
    assert lines, f"expected a skipped= line on stdout, got: {stdout!r}"
    last = lines[-1]
    assert last.startswith("skipped="), f"last stdout line should be skipped=<n>, got: {last!r}"
    return int(last.split("=", 1)[1])


def write_feed(path, rows):
    """rows: iterable of raw CSV line strings (without the header)."""
    with open(path, "w") as handle:
        handle.write("order_id,customer_id,currency,amount,created_at\n")
        for row in rows:
            handle.write(row + "\n")


def test_basic_aggregation_and_line_format(classes_dir, tmp_path):
    """Groups, totals (including refunds) and counts are correct for a small clean feed."""
    feed = tmp_path / "orders.csv"
    out = tmp_path / "report.csv"
    write_feed(
        feed,
        [
            "A1,C001,USD,120.50,2024-05-02T09:15:00+00:00",
            "A2,C001,USD,80.25,2024-05-02T11:42:00+00:00",
            "A3,C001,EUR,64.00,2024-05-02T12:05:00+00:00",
            "A4,C002,USD,15.75,2024-05-02T08:30:00+00:00",
            "A5,C002,USD,-40.05,2024-05-02T16:20:00+00:00",
            "A6,C001,USD,10.00,2024-05-03T01:00:00+00:00",
        ],
    )

    result = run_job(classes_dir, feed, out)
    assert result.returncode == 0, f"job failed:\n{result.stdout}\n{result.stderr}"

    assert read_report(out) == expected_report(
        [
            ("C001", "USD", "2024-05-02", Decimal("120.50")),
            ("C001", "USD", "2024-05-02", Decimal("80.25")),
            ("C001", "EUR", "2024-05-02", Decimal("64.00")),
            ("C002", "USD", "2024-05-02", Decimal("15.75")),
            ("C002", "USD", "2024-05-02", Decimal("-40.05")),
            ("C001", "USD", "2024-05-03", Decimal("10.00")),
        ]
    )
    assert skipped_count(result.stdout) == 0


def test_buckets_by_utc_date_not_by_local_or_written_date(classes_dir, tmp_path):
    """Rows are dated by their UTC instant, across several offsets shifting the date both ways."""
    feed = tmp_path / "orders.csv"
    out = tmp_path / "report.csv"
    write_feed(
        feed,
        [
            # written 03-16 in +05:30 -> 2024-03-15T21:00Z
            "A1,C001,USD,10.00,2024-03-16T02:30:00+05:30",
            # written 03-15 in -05:00 -> 2024-03-16T01:00Z
            "A2,C001,USD,20.00,2024-03-15T20:00:00-05:00",
            # written 03-16 in +09:00 -> 2024-03-15T22:30Z
            "A3,C001,USD,30.00,2024-03-16T07:30:00+09:00",
            # written 03-15 in -03:00 -> 2024-03-16T02:15Z
            "A4,C001,USD,40.00,2024-03-15T23:15:00-03:00",
            # already UTC, no shift
            "A5,C001,USD,50.00,2024-03-15T12:00:00+00:00",
        ],
    )

    result = run_job(classes_dir, feed, out)
    assert result.returncode == 0, f"job failed:\n{result.stdout}\n{result.stderr}"

    assert read_report(out) == expected_report(
        [
            ("C001", "USD", "2024-03-15", Decimal("10.00")),
            ("C001", "USD", "2024-03-16", Decimal("20.00")),
            ("C001", "USD", "2024-03-15", Decimal("30.00")),
            ("C001", "USD", "2024-03-16", Decimal("40.00")),
            ("C001", "USD", "2024-03-15", Decimal("50.00")),
        ]
    )
    assert skipped_count(result.stdout) == 0


def test_malformed_rows_are_skipped_counted_and_non_fatal(classes_dir, tmp_path):
    """Damaged rows are skipped and counted, blank lines are ignored, and valid rows still total."""
    feed = tmp_path / "orders.csv"
    out = tmp_path / "report.csv"
    write_feed(
        feed,
        [
            "A1,C001,USD,10.00,2024-07-01T10:00:00+00:00",
            "A2,C001,USD",                                          # too few fields
            "A3,C001,USD,20.00,2024-07-01T11:00:00+00:00,extra",    # too many fields
            "A4,C001,USD,abc,2024-07-01T12:00:00+00:00",            # amount not a number
            "",                                                      # blank, ignored
            "A5,C001,USD,30.00,not-a-timestamp",                    # unparseable timestamp
            "   ",                                                   # whitespace only, ignored
            "A6,C001,USD,40.00,2024-07-01T13:00:00",                # no offset
            "A7,,USD,50.00,2024-07-01T14:00:00+00:00",              # empty customer_id
            "A8,C001,,60.00,2024-07-01T15:00:00+00:00",             # empty currency
            "A9,C001,USD,70.00,2024-07-01T16:00:00+00:00",
        ],
    )

    result = run_job(classes_dir, feed, out)
    assert result.returncode == 0, f"job failed:\n{result.stdout}\n{result.stderr}"

    assert read_report(out) == expected_report(
        [
            ("C001", "USD", "2024-07-01", Decimal("10.00")),
            ("C001", "USD", "2024-07-01", Decimal("70.00")),
        ]
    )
    assert skipped_count(result.stdout) == 7


def test_output_is_sorted_and_run_to_run_stable(classes_dir, tmp_path):
    """Report lines come out in sorted order and are byte-identical across repeated runs."""
    feed = tmp_path / "orders.csv"
    rows = []
    expected_rows = []
    customers = ["C300", "C010", "C002", "C125", "C077", "C199", "C044"]
    currencies = ["USD", "EUR", "GBP"]
    dates = ["2024-01-05", "2024-01-06"]
    for i, customer in enumerate(customers):
        for j, currency in enumerate(currencies):
            for k, date in enumerate(dates):
                amount = Decimal(f"{10 + i * 3 + j * 7 + k}.{(i + j + k) % 100:02d}")
                rows.append(f"B{i}{j}{k},{customer},{currency},{amount},{date}T12:00:00+00:00")
                expected_rows.append((customer, currency, date, amount))
    write_feed(feed, rows)

    first_out = tmp_path / "report1.csv"
    second_out = tmp_path / "report2.csv"
    first = run_job(classes_dir, feed, first_out)
    second = run_job(classes_dir, feed, second_out)
    assert first.returncode == 0, f"job failed:\n{first.stdout}\n{first.stderr}"
    assert second.returncode == 0, f"job failed:\n{second.stdout}\n{second.stderr}"

    expected = expected_report(expected_rows)
    assert read_report(first_out) == expected
    assert read_report(second_out) == expected


def test_header_only_feed_produces_empty_report(classes_dir, tmp_path):
    """A feed with only a header yields an existing but empty report and skipped=0."""
    feed = tmp_path / "orders.csv"
    out = tmp_path / "report.csv"
    write_feed(feed, [])

    result = run_job(classes_dir, feed, out)
    assert result.returncode == 0, f"job failed:\n{result.stdout}\n{result.stderr}"

    assert out.exists(), "report file should be created even with no valid orders"
    assert read_report(out) == []
    assert skipped_count(result.stdout) == 0


def test_large_feed_fits_in_heap_and_cents_stay_exact(classes_dir, tmp_path):
    """A feed far larger than the 64 MB heap completes, with cents exact over ~125k orders/group."""
    feed = tmp_path / "large_orders.csv"
    out = tmp_path / "report.csv"

    n_rows = 1_500_000
    customers = ["C001", "C002", "C003"]
    currencies = ["USD", "EUR"]
    # Both stamps are written as 2024-06-11 local, but land on different UTC dates.
    stamps = [
        ("2024-06-11T02:30:00+05:30", "2024-06-10"),
        ("2024-06-11T10:30:00+05:30", "2024-06-11"),
    ]
    amounts = [Decimal("99999.99"), Decimal("88888.88"), Decimal("77777.77")]

    groups = {}
    with open(feed, "w") as handle:
        handle.write("order_id,customer_id,currency,amount,created_at\n")
        buffer = []
        for i in range(n_rows):
            customer = customers[i % 3]
            currency = currencies[i % 2]
            stamp, utc_date = stamps[(i // 2) % 2]
            amount = amounts[i % 3]

            buffer.append(f"A{i},{customer},{currency},{amount},{stamp}\n")
            key = (customer, currency, utc_date)
            total, count = groups.get(key, (Decimal("0"), 0))
            groups[key] = (total + amount, count + 1)

            if len(buffer) >= 50_000:
                handle.writelines(buffer)
                buffer = []
        handle.writelines(buffer)

    result = run_job(classes_dir, feed, out)
    assert result.returncode == 0, (
        f"job did not complete within {HEAP} on a feed larger than the heap:\n"
        f"{result.stdout}\n{result.stderr}"
    )

    expected = [
        f"{c},{cur},{d},{fmt2(total)},{count}"
        for (c, cur, d), (total, count) in sorted(groups.items())
    ]
    assert read_report(out) == expected
    assert skipped_count(result.stdout) == 0
