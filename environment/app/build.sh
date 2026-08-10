#!/bin/bash
# Compiles the report job into /app/out using only the JDK.
set -euo pipefail

cd /app
rm -rf out
mkdir -p out
find src -name '*.java' -print0 | xargs -0 javac -d out
echo "built -> /app/out"
