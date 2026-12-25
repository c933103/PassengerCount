#!/usr/bin/env bash
set -euo pipefail
# Never run this on a local or production device. Only the workflow's fresh
# disposable userdebug AVD, reserved serial and exact stock input are allowed.
[[ ${CI:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] || exit 2
ADB=${1:?}; SERIAL=${2:?}; API=${3:?}; MODE=${4:?}; OUT=${5:?}; SRC=${6:?}
[[ "$SERIAL" == emulator-5556 && "$API" =~ ^(35|36)$ && "$MODE" =~ ^(repack|candidate)$ ]] || exit 2
mkdir "$OUT/framework-transform"
E="$OUT/framework-transform"
adb() { timeout 50 "$ADB" -s "$SERIAL" "$@"; }
wait_boot() {
  timeout 90 "$ADB" -s "$SERIAL" wait-for-device
  for i in $(seq 1 180); do
    if [[ "$(timeout 6 "$ADB" -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]]; then return 0; fi
    sleep 1
  done
  return 1
}
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
test "$(adb shell getprop ro.build.type | tr -d '\r')" = userdebug
test "$(adb shell getprop ro.debuggable | tr -d '\r')" = 1
test "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" = "$API"
for pkg in app.passengercount.stickyprobe app.passengercount.stickyhelper app.passengercount; do
  if adb shell pm path "$pkg" | grep -q '^package:'; then echo "Unexpected existing package"; exit 2; fi
done
adb shell getprop ro.build.fingerprint > "$E/fingerprint-before.txt"
adb shell cat /proc/sys/kernel/random/boot_id > "$E/boot-before.txt"
adb shell sha256sum /system/framework/services.jar > "$E/stock-device-sha.txt"
adb pull /system/framework/services.jar "$E/original.jar" > "$E/pull.txt"
test "$(sha256sum "$E/original.jar" | awk '{print $1}')" = "$(awk '{print $1}' "$E/stock-device-sha.txt")"
mkdir "$E/lib"
fetch() { curl -fLsS --retry 2 --max-time 45 "$1" -o "$E/lib/$2"; printf '%s  %s\n' "$3" "$E/lib/$2" | sha256sum -c -; }
fetch https://dl.google.com/dl/android/maven2/com/android/tools/smali/smali-dexlib2/3.0.10/smali-dexlib2-3.0.10.jar smali-dexlib2.jar 688dee6a46962a4dd1774b64be926534b0b6504bfd5d5c9f89c0f5af284f50c1
fetch https://repo.maven.apache.org/maven2/com/google/guava/guava/31.1-android/guava-31.1-android.jar guava.jar 32ac2ed709d96d278b5d2e3e5cea178fa4939939c525fb647532f013308db309
fetch https://repo.maven.apache.org/maven2/com/google/code/findbugs/jsr305/3.0.2/jsr305-3.0.2.jar jsr305.jar 766ad2a0783f2687962c8ad74ceecc38a28b9f72a2d085ee438b7813e928d0c7
# The Java operator refuses any new source binary; the packer refuses any DEX
# result not identical to the locally audited full-class disassembly.
java -Xmx2g -cp "$E/lib/*" "$SRC/PatchAbsentTracker.java" "$API" "$E/original.jar" "$E/modified.dex" "$MODE" > "$E/dex-transform.txt"
python3 "$SRC/pack-verified.py" "$API" "$MODE" "$E/original.jar" "$E/modified.dex" "$E/modified.jar" > "$E/pack.json"
new_sha=$(sha256sum "$E/modified.jar" | awk '{print $1}')
# This is an officially supported writable-system *test emulator* path, not a
# permission or integrity change on any real device. Discard the whole AVD.
adb root > "$E/adb-root.txt" 2>&1
timeout 60 "$ADB" -s "$SERIAL" wait-for-device
test "$(adb shell id -u | tr -d '\r')" = 0
# A successful automatic remount reboot disconnects adbd (observed exit
# 255). Do not treat a transport disconnect as success without both the
# explicit overlayfs/reboot receipt and a new boot ID.
pre_remount_boot=$(tr -d '\r\n' < "$E/boot-before.txt")
remount_rc=0
adb remount -R > "$E/remount-reboot.txt" 2>&1 || remount_rc=$?
printf '%s\n' "$remount_rc" > "$E/remount-reboot-exit.txt"
if grep -Fq 'Rebooting device for new settings to take effect' "$E/remount-reboot.txt"; then
  [[ "$remount_rc" == 0 || "$remount_rc" == 255 ]] || exit 2
  grep -Fq 'Verity disabled; overlayfs enabled.' "$E/remount-reboot.txt" || exit 2
  changed=false
  for i in $(seq 1 180); do
    b=$(timeout 6 "$ADB" -s "$SERIAL" shell cat /proc/sys/kernel/random/boot_id 2>/dev/null | tr -d '\r\n' || true)
    if [[ "$b" =~ ^[0-9a-f-]{36}$ && "$b" != "$pre_remount_boot" ]]; then
      printf '%s\n' "$b" > "$E/boot-after-remount.txt"; changed=true; break
    fi
    sleep 1
  done
  $changed || exit 2
else
  test "$remount_rc" = 0 || exit 2
fi
wait_boot
adb root >> "$E/adb-root.txt" 2>&1
timeout 60 "$ADB" -s "$SERIAL" wait-for-device
test "$(adb shell id -u | tr -d '\r')" = 0
adb remount > "$E/remount.txt" 2>&1
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
test "$(adb shell getprop ro.build.fingerprint | tr -d '\r')" = "$(tr -d '\r\n' < "$E/fingerprint-before.txt")"
adb shell ls -lZ /system/framework/services.jar > "$E/original-label.txt"
test "$(adb shell sha256sum /system/framework/services.jar | awk '{print $1}')" = "$(awk '{print $1}' "$E/stock-device-sha.txt")"
adb push "$E/modified.jar" /data/local/tmp/diagnostic-services.jar > "$E/push.txt"
test "$(adb shell sha256sum /data/local/tmp/diagnostic-services.jar | awk '{print $1}')" = "$new_sha"
# Atomic replacement: never truncate a live mapped file in place.
adb shell 'cp /data/local/tmp/diagnostic-services.jar /system/framework/services.jar.diagnostic && chown root:root /system/framework/services.jar.diagnostic && chmod 0644 /system/framework/services.jar.diagnostic && mv /system/framework/services.jar.diagnostic /system/framework/services.jar && restorecon /system/framework/services.jar'
test "$(adb shell sha256sum /system/framework/services.jar | awk '{print $1}')" = "$new_sha"
adb shell ls -lZ /system/framework/services.jar > "$E/modified-label.txt"
adb shell cat /proc/sys/kernel/random/boot_id > "$E/boot-before-patched-reboot.txt"
old_patch_boot=$(tr -d '\r\n' < "$E/boot-before-patched-reboot.txt")
reboot_rc=0; adb reboot > "$E/patched-reboot.txt" 2>&1 || reboot_rc=$?
printf '%s\n' "$reboot_rc" > "$E/patched-reboot-exit.txt"
[[ "$reboot_rc" == 0 || "$reboot_rc" == 255 ]] || exit 2
changed=false
for i in $(seq 1 180); do
  b=$(timeout 6 "$ADB" -s "$SERIAL" shell cat /proc/sys/kernel/random/boot_id 2>/dev/null | tr -d '\r\n' || true)
  if [[ "$b" =~ ^[0-9a-f-]{36}$ && "$b" != "$old_patch_boot" ]]; then changed=true; break; fi
  sleep 1
done
$changed || exit 2
wait_boot
adb shell cat /proc/sys/kernel/random/boot_id > "$E/boot-after-patch.txt"
! cmp -s "$E/boot-before-patched-reboot.txt" "$E/boot-after-patch.txt"
adb root >> "$E/adb-root.txt" 2>&1
timeout 60 "$ADB" -s "$SERIAL" wait-for-device
test "$(adb shell id -u | tr -d '\r')" = 0
adb shell getprop ro.build.fingerprint > "$E/fingerprint-after.txt"
cmp "$E/fingerprint-before.txt" "$E/fingerprint-after.txt"
adb shell sha256sum /system/framework/services.jar > "$E/booted-device-sha.txt"
test "$(awk '{print $1}' "$E/booted-device-sha.txt")" = "$new_sha"
pid=$(adb shell pidof system_server | tr -d '\r')
[[ "$pid" =~ ^[0-9]+$ ]]
adb shell cat "/proc/$pid/maps" | grep -E 'services\.(jar|odex|vdex)|system@framework@services|dalvik-cache' > "$E/system-server-mappings.txt" || true
adb logcat -d -v threadtime | grep -Ei 'services\.(jar|odex|vdex)|DexFile|dex2oat|checksum mismatch|oat file|system_server' | tail -1500 > "$E/boot-art.txt" || true
# Restore the normal adb shell identity before the unchanged test harness.
adb unroot > "$E/adb-unroot.txt" 2>&1
timeout 60 "$ADB" -s "$SERIAL" wait-for-device
test "$(adb shell id -u | tr -d '\r')" = 2000
adb shell sha256sum /system/framework/services.jar > "$E/unrooted-device-sha.txt"
test "$(awk '{print $1}' "$E/unrooted-device-sha.txt")" = "$new_sha"
# Do not retain reproducible Google binaries in CI artifact; receipts suffice.
rm "$E/original.jar" "$E/modified.jar" "$E/modified.dex"; rm -r "$E/lib"
printf '%s\n' 'booted-identity-verified; runtime mapping evidence must be examined' > "$E/status.txt"
