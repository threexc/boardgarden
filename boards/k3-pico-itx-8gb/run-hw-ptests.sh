#!/bin/bash
# Flash each downloaded k3-pico-itx-mainline ptest build (ptest_image_<tune>)
# to the board, in random order, as board.yaml's mainline variant does, boot it
# and run board-tests/test_ptest_hw.py on it, writing logs/<tune>/ and the run
# order to logs/order.txt. EXTRA_DIR holds the files that variant needs which
# aren't build output (vendor-u-boot.itb, esos-blank.bin).
# Used by the ptest-tune-hw-bench workflow, with the board already reserved
# and locked (LG_TOKEN); PTEST_TIMEOUT etc. pass through to the test.
set -uo pipefail

IMAGES=${IMAGES:-/home/labgrid/images}
EXTRA_DIR=${EXTRA_DIR:-/home/labgrid/fastboot-extra}
# The mainline variant's fastboot.image_dir in board.yaml
IMAGE_DIR=${IMAGE_DIR:-/home/labgrid/k3-pico-itx-mainline-fastboot}

mkdir -p logs
for d in "$IMAGES"/ptest_image_*/; do
  [ -d "$d" ] && basename "$d" | sed 's/^ptest_image_//'
done | shuf > logs/order.txt
echo "run order: $(paste -sd' ' logs/order.txt)"

failed=0
mapfile -t order < logs/order.txt
for tune in "${order[@]}"; do
  out="logs/${tune}"
  mkdir -p "$out"
  echo "::group::${tune}"
  # Never flash a mix of two builds.
  rm -rf "$IMAGE_DIR"
  mv "${IMAGES}/ptest_image_${tune}" "$IMAGE_DIR"
  # Partition layouts aren't build output; they live in the board dir.
  cp boards/k3-pico-itx-8gb/*.json "$EXTRA_DIR"/* "$IMAGE_DIR/"

  # Boot (serial) and ptest output, live in the job log.
  tail -q -F -n +1 "$out/console_main" "$out/ptest.log" 2>/dev/null &
  tail_pid=$!
  # -x: no point timing ptests on an image that isn't this tune's.
  TUNE="$tune" PTEST_LOG="$out/ptest.log" uv run pytest -vv -x \
    --lg-env boards/k3-pico-itx-8gb/client-mainline.yaml \
    --lg-log "$out" \
    --junitxml "$out/junit.xml" \
    board-tests/test_ptest_hw.py 2>&1 | tee "$out/pytest.log" || failed=1
  kill "$tail_pid" 2>/dev/null
  echo "::endgroup::"
done
exit $failed
