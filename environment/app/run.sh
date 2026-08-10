#!/bin/bash
# Runs the report job the same way the nightly scheduler does.
# The 64 MB heap cap mirrors the production container and is not adjustable.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: run.sh <input.csv> <output.csv>" >&2
  exit 2
fi

java -Xmx64m -cp /app/out com.acme.report.Main "$1" "$2"
