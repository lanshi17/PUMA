#!/usr/bin/env bash
# End-to-end v2 pipeline: smoke -> train 3 seeds -> candidate dumps -> gate table -> 2D (L, tau) calibration.
#
# Uses analysis/refreeze/split-v2.json (seed puma-refreeze-v2b:, digest 89381e5f...).
# Nothing existing is touched: split.json (v1) and runs/seed-{a,b,c}/ stay reproducible.
# Requires the GPU (/dev/nvidia* visible): ~20 min per seed on the RTX 5060 Ti, ~1 h total.
# On CPU the same run costs ~14 h per seed, so do not launch this without CUDA.
set -u
cd "$(dirname "$0")/../.." || exit 1
PY="code/pipeline/.venv/bin/python"
SPLIT="analysis/refreeze/split-v2.json"
LOG="analysis/refreeze/runs"

echo "=== $(date +%H:%M:%S) smoke test (3 epochs) ==="
"$PY" analysis/refreeze/train_frozen.py --split-json "$SPLIT" --tag v2-smoke --seed 0 --quick \
    > "$LOG/log-v2-smoke.txt" 2>&1
rc=$?; echo "=== smoke exit=$rc ==="
if [ $rc -ne 0 ]; then tail -20 "$LOG/log-v2-smoke.txt"; exit 1; fi

for spec in "v2-seed-a 20260909" "v2-seed-b 20260910" "v2-seed-c 20260911"; do
  set -- $spec
  tag=$1; seed=$2
  echo "=== $(date +%H:%M:%S) training $tag (seed $seed) ==="
  "$PY" analysis/refreeze/train_frozen.py --split-json "$SPLIT" --tag "$tag" \
      --seed "$seed" --epochs 40 --occlude --rim-weight 3.0 > "$LOG/log-$tag.txt" 2>&1
  echo "=== $(date +%H:%M:%S) $tag exit=$? ==="
done

for tag in v2-seed-a v2-seed-b v2-seed-c; do
  for part in calibration frozen_test; do
    echo "=== $(date +%H:%M:%S) dump $tag/$part ==="
    "$PY" analysis/refreeze/eval_tool.py --split-json "$SPLIT" --tag "$tag" --partition "$part" \
        >> "$LOG/log-$tag.txt" 2>&1
  done
  echo "=== $(date +%H:%M:%S) freeze analysis $tag ==="
  "$PY" analysis/refreeze/freeze_analysis.py --split-json "$SPLIT" --tag "$tag" \
      >> "$LOG/log-$tag.txt" 2>&1
done

echo "=== $(date +%H:%M:%S) joint (L, tau) calibration ==="
"$PY" analysis/refreeze/calibrate_2d.py v2-seed-a v2-seed-b v2-seed-c > "$LOG/log-v2-2d.txt" 2>&1
cat "$LOG/log-v2-2d.txt"
echo "=== v2 pipeline done $(date +%H:%M:%S) ==="
