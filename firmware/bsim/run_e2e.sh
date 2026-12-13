#!/usr/bin/env bash
# End-to-end BabbleSim run: ring firmware + simulated phone on a simulated 2.4 GHz channel.
# Needs ZEPHYR_BASE, BSIM_OUT_PATH and BSIM_COMPONENTS_PATH (see firmware/README.md).
set -euo pipefail
HERE=$(cd "$(dirname "$0")/.." && pwd)
BUILD=${BUILD:-/tmp/onion_bsim}
BOARD=nrf54lm20bsim/nrf54lm20a/cpuapp
SIM_ID=onion_e2e_$$
export ZEPHYR_TOOLCHAIN_VARIANT=host

if [ "${SKIP_BUILD:-0}" != 1 ]; then
  mkdir -p "$BUILD"
  # Image the phone uploads: DFU_IMAGE=path/to/zephyr.signed.bin for the real ring image,
  # otherwise a test payload signed with MCUboot's development key.
  python3 "$HERE/tools/gen_dfu_image.py" "$BUILD/dfu_image.h" ${DFU_IMAGE:-}
  west build -p -b $BOARD "$HERE/ring" -d "$BUILD/ring" ${RING_ARGS:+-- $RING_ARGS} > "$BUILD.ring.log" 2>&1 || { tail -30 "$BUILD.ring.log"; exit 1; }
  west build -p -b $BOARD "$HERE/central" -d "$BUILD/central" -- -DDFU_IMAGE_H="$BUILD/dfu_image.h" ${CENTRAL_ARGS:-} \
    > "$BUILD.central.log" 2>&1 || { tail -30 "$BUILD.central.log"; exit 1; }
fi

cd "$BSIM_OUT_PATH/bin"
# 140 s of simulated time
./bs_2G4_phy_v1 -s=$SIM_ID -D=2 -sim_length=${SIM_S:-200}e6 > "$BUILD.phy.log" 2>&1 &
"$BUILD/ring/zephyr/zephyr.exe" -s=$SIM_ID -d=0 -RealEncryption=1 > "$BUILD.ring.run.log" 2>&1 &
set +e
"$BUILD/central/zephyr/zephyr.exe" -s=$SIM_ID -d=1 -RealEncryption=1 2>&1 | tee "$BUILD.central.run.log"
rc=${PIPESTATUS[0]}
wait
echo "ring log: $BUILD.ring.run.log"
[ "${SKIP_RING_GREPS:-0}" = 1 ] && exit $rc
if grep -q "halo LEDs lit: R-B" "$BUILD.ring.run.log"; then
  echo "ok: halo drove the nPM1304 red and blue sinks (seen in the PMIC emulator)"
else
  echo "FAIL: halo command did not reach the PMIC LED sinks"; rc=1
fi
if grep -q "haptic pattern 2 done: 650 ms, motor on 500 ms" "$BUILD.ring.run.log"; then
  echo "ok: haptic double tap passed the battery gate and switched the motor regulator (500 ms on)"
else
  echo "FAIL: haptic command did not play"; rc=1
fi
if grep -q "charging enabled: 3945 mV, 27.0 C" "$BUILD.ring.run.log" && grep -q "halo LEDs lit: ---" "$BUILD.ring.run.log"; then
  echo "ok: charger enabled by firmware after its checks; halo switched off for the motor"
else
  echo "FAIL: charger not enabled on the dock, or halo left on during the haptic"; rc=1
fi
if grep -q "minute stored: skin 33" "$BUILD.ring.run.log"; then
  echo "ok: skin temperature read through the MAX30208 driver"
else
  echo "FAIL: no skin temperature in minute records"; rc=1
fi
exit $rc
