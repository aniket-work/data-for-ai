#!/usr/bin/env bash
# Validate the Ossie model with the upstream Apache Ossie validator (cloned once into .runtime/).
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .runtime/ossie ] || git clone --depth 1 https://github.com/apache/ossie .runtime/ossie
python .runtime/ossie/validation/validate.py brain/ossie/quillfield_finance.ossie.yaml
