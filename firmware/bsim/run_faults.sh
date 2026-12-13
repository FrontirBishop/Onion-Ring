#!/usr/bin/env bash
# Fault-injection runs in BabbleSim. Each scenario builds the ring with a fault plan
# (CONFIG_ONION_FAULTS, read by the chip emulators) and the phone with matching
# expectations, runs the full end-to-end session, then checks the ring log for the
# recovery messages. A scenario passes only if the phone's checks pass AND the ring
# logged the expected recovery.
#
#   bsim/run_faults.sh            # all scenarios
#   bsim/run_faults.sh S2 S4      # some
#
# Results: $OUT/summary.md and one log pair per scenario.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${OUT:-/tmp/onion_faults}
mkdir -p "$OUT"

declare -A DESC RING CENTRAL EXPECT ABSENT SIMLEN
DESC[S1]="Bus glitches: accelerometer NAKs 30-40 s, skin sensor NAKs 90-110 s, one 100 ms AFE SPI failure at 70 s"
RING[S1]='-DCONFIG_ONION_FAULTS="accel_nak:30-40,skin_nak:90-110,afe_spi:70-70.1"'
CENTRAL[S1]="-DHR_MISSING_OK=2 -DLINGER_S=40"
EXPECT[S1]="accelerometer (heart rate continues without motion input)|accelerometer answering again|skin temperature sensor not answering|skin temperature unavailable|skin temperature sensor answering again|no samples lost"

DESC[S2]="Optical front end silent for 3 s (80-83 s): driver must restart it and heart rate must come back"
RING[S2]='-DCONFIG_ONION_FAULTS="afe_spi:80-83"'
CENTRAL[S2]="-DHR_MISSING_OK=8"
EXPECT[S2]="restarting it|optical front end answering again"

DESC[S3]="Shell temperature sensor dead from boot: ring must boot, report it in GET_INFO, and keep everything else working"
RING[S3]='-DCONFIG_ONION_FAULTS="shell_nak:0"'
CENTRAL[S3]="-DEXPECT_HEALTH=8"
EXPECT[S3]="starting with parts down, health 0x08|shell temperature unavailable"

DESC[S4]="Bluetooth link dropped at 25 kB of a 51 kB firmware update: phone reconnects and resumes from the ring's offset"
RING[S4]=''
CENTRAL[S4]="-DDFU_DROP_AT=25000"
EXPECT[S4]="update image verified by hash"

DESC[S5]="One bit flipped in the firmware image during upload: ring must detect it and refuse to install"
RING[S5]=''
CENTRAL[S5]="-DDFU_CORRUPT_AT=20000"
EXPECT[S5]="update image corrupt"

DESC[S6]="Battery thermistor reads 47.5 C from 20 to 40 s on the dock, then the ring leaves the dock at 60 s"
RING[S6]='-DCONFIG_ONION_FAULTS="batt_hot:20-40,off_dock:60"'
CENTRAL[S6]=""
EXPECT[S6]="charging enabled: 3945 mV|charging disabled: too hot|off the dock"

DESC[S7]="Cell at 3.45 V: a haptic alert must be refused (motor start could trip the protector or reset the ring)"
RING[S7]='-DCONFIG_ONION_FAULTS="batt_low:0"'
CENTRAL[S7]=""
EXPECT[S7]="haptic refused: battery too low"
ABSENT[S7]="haptic pattern 2 done"

DESC[S8]="Battery thermistor open from 20 to 40 s, then the charge-current register reads back wrong from 50 s"
RING[S8]='-DCONFIG_ONION_FAULTS="ntc_open:20-40,pmic_cfg:50"'
CENTRAL[S8]=""
EXPECT[S8]="charging disabled: no thermistor reading|charging disabled: charger settings do not match"

DESC[S9]="Cell reads 4.42 V on the dock from 20 s (charger or gauge fault): charging must stop"
RING[S9]='-DCONFIG_ONION_FAULTS="batt_over:20"'
CENTRAL[S9]=""
EXPECT[S9]="charging disabled: cell over-voltage"

DESC[S10]="PMIC stops answering from 1.5 s: no battery reading, so the charger stays as is and haptics are refused"
RING[S10]='-DCONFIG_ONION_FAULTS="pmic_nak:1.5"'
CENTRAL[S10]=""
EXPECT[S10]="PMIC not answering|haptic refused: no fresh battery reading"
ABSENT[S10]="haptic pattern 2 done"

DESC[S11]="Off the dock from 15 s, skin sensor reads 44 C from 20 to 70 s (hot spot): warn, try to trip the protector, clear afterwards"
RING[S11]='-DCONFIG_ONION_FAULTS="off_dock:15,skin_hot:20-70"'
CENTRAL[S11]=""
EXPECT[S11]="over-temperature off the dock: skin 44.00 C|protector trip attempt 1 of 3|protector trip attempt 3 of 3|over-temperature cleared"
ABSENT[S11]="protector trip attempt 4"

DESC[S12]="Phone starts scanning 70 s after the ring boots: ring must be on 2 s advertising with the optics paused by the balanced profile, then connect and restart the optics for the live stream"
RING[S12]=''
CENTRAL[S12]="-DSTART_DELAY_S=70 -DHR_MISSING_OK=60"
SIMLEN[S12]=300
EXPECT[S12]="advertising every 2 s|optics paused by the profile duty cycle|connected|optical front end restarted"

LIST=${*:-S1 S2 S3 S4 S5 S6 S7 S8 S9 S10 S11 S12}
{
  echo "# Firmware fault-injection results"
  echo
  echo "| Scenario | Fault | Phone checks | Ring recovery log | Result |"
  echo "|---|---|---|---|---|"
} > "$OUT/summary.md"
fails=0
for s in $LIST; do
  echo "=== $s: ${DESC[$s]}"
  SIM_S="${SIMLEN[$s]:-200}" BUILD="$OUT/$s" RING_ARGS="${RING[$s]}" CENTRAL_ARGS="${CENTRAL[$s]}" SKIP_RING_GREPS=1 \
    bash "$HERE/run_e2e.sh" > "$OUT/$s.out" 2>&1
  rc=$?
  phone=$(grep -o "PASS: [0-9]* check(s) failed\|FAIL: [0-9]* check(s) failed" "$OUT/$s.out" | tail -1)
  nok=$(grep -c "ok: " "$OUT/$s.central.run.log" 2>/dev/null)
  missing=()
  IFS='|' read -ra pats <<< "${EXPECT[$s]}"
  for p in "${pats[@]}"; do
    grep -qF "$p" "$OUT/$s.ring.run.log" 2>/dev/null || missing+=("$p")
  done
  if [ -n "${ABSENT[$s]:-}" ] && grep -qF "${ABSENT[$s]}" "$OUT/$s.ring.run.log" 2>/dev/null; then
    missing+=("must not appear: ${ABSENT[$s]}")
  fi
  case "$phone" in PASS*) ;; *) rc=1 ;; esac      # the phone must reach its verdict
  if [ $rc -eq 0 ] && [ ${#missing[@]} -eq 0 ]; then res=PASS; else res=FAIL; fails=$((fails+1)); fi
  if [ ${#missing[@]} -eq 0 ]; then
    rl="all ${#pats[@]} expected messages"
  else
    rl="missing: ${missing[*]}"
  fi
  echo "$s $res (phone: ${phone:-no result}, $nok ok checks; ring: $rl)"
  echo "| $s | ${DESC[$s]} | ${phone:-no result} ($nok ok) | $rl | $res |" >> "$OUT/summary.md"
done
echo >> "$OUT/summary.md"
echo "$fails scenario(s) failed" | tee -a "$OUT/summary.md"
exit $((fails > 0))
