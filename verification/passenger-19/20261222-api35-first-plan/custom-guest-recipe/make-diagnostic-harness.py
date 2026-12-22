"""Transform the exact PR's installed harness into a disposable custom-guest copy."""
import hashlib
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
source = p.read_bytes()
expected = '530b6913623a9c56e838cbe8c2c411801ac4d33e5a50835c1daf1d0bd9f52136'
if hashlib.sha256(source).hexdigest() != expected:
    raise SystemExit("source must be the exact PassengerCount #19 installed harness")
s = source.decode()
def replace(old,new):
    global s
    if s.count(old) != 1:
        raise SystemExit("diagnostic adapter anchor must occur exactly once: " + old[:90])
    s=s.replace(old,new,1)

replace('IMAGE=\'system-images;android-35;google_apis;x86_64\'', '''# CUSTOM AOSP API35 DIAGNOSTIC; NOT STOCK ACCEPTANCE.
[[ "${PASSENGER_RESTART_RACE_ONLY:-0}:${PASSENGER_RESTART_RACE:-0}" == 1:1 ]] || {
  echo 'CUSTOM_GUEST_DIAGNOSTIC_OPT_IN_REQUIRED'; exit 2;
}
: "${ANDROID_BUILD_TOP:?source and lunch the matching AOSP build first}"
: "${ANDROID_PRODUCT_OUT:?AOSP build output must be set}"
: "${PC19_SERVICES_SHA256:?expected custom build services.jar hash}"
[[ "$PC19_SERVICES_SHA256" =~ ^[0-9a-f]{64}$ ]] || exit 2
[[ -s "$ANDROID_PRODUCT_OUT/system.img" && -s "$ANDROID_PRODUCT_OUT/userdata.img" ]] || {
  echo 'CUSTOM_GUEST_INCOMPLETE_IMAGE'; exit 2;
}''')
replace('OUT="$ROOT/android/build/restart-race-evidence"', 'OUT="$ROOT/android/build/custom-aosp-api35-diagnostic-evidence"')
replace('--sdk-image-dir "$ANDROID_HOME/system-images/android-35/google_apis/x86_64"', '--sdk-image-dir "$ANDROID_PRODUCT_OUT"')
start=s.index('# An SDK ZIP can be truncated')
end=s.index('if ! "$EMULATOR" -version',start)
s=s[:start]+'''# Never download or use a stock SDK image in a custom-guest diagnostic.
printf '%s\\n' "$ANDROID_PRODUCT_OUT" > "$OUT/custom-product-out.txt"
'''+s[end:]
replace('''printf 'no\\n' | "$AVDMANAGER" create avd -n "$NAME" -k "$IMAGE" -p "$TEMP/device" > "$OUT/avd-create.txt" 2>&1
"$EMULATOR" -avd "$NAME" -port 5556 -no-window -no-audio -no-boot-anim -no-snapshot \\
  -gpu swiftshader_indirect -accel on > "$OUT/emulator.txt" 2>&1 & EMU_PID=$!''',
'''# Android Emulator's in-tree product launch: no stock AVD metadata/partitions.
# A fresh private data/cache location prevents booting an earlier test session.
mkdir "$TEMP/guest-data"
(
  cd "$ANDROID_BUILD_TOP"
  exec "$EMULATOR" -sysdir "$ANDROID_PRODUCT_OUT" -datadir "$TEMP/guest-data" \\
    -initdata "$ANDROID_PRODUCT_OUT/userdata.img" -data "$TEMP/guest-data/userdata-qemu.img" \\
    -cache "$TEMP/guest-data/cache.img" -port 5556 -no-window -no-audio -no-boot-anim \\
    -no-snapshot -gpu swiftshader_indirect -accel on
) > "$OUT/emulator.txt" 2>&1 & EMU_PID=$!''')
replace('''[[ "$(adb shell getprop ro.build.version.sdk | tr -d '\\r')" == 35 ]]''', '''[[ "$(adb shell getprop ro.build.version.sdk | tr -d '\\r')" == 35 ]]
[[ "$(adb shell getprop ro.debuggable | tr -d '\\r')" == 1 ]] || {
  echo 'CUSTOM_GUEST_REFUSES_NON_DEBUGGABLE_IMAGE'; exit 2;
}
adb shell sha256sum /system/framework/services.jar > "$OUT/custom-services-sha256.txt"
read -r guest_sha guest_path < <(tr -d '\\r' < "$OUT/custom-services-sha256.txt")
[[ "$guest_sha" == "$PC19_SERVICES_SHA256" && "$guest_path" == /system/framework/services.jar ]] || {
  echo 'CUSTOM_GUEST_FRAMEWORK_DIGEST_MISMATCH'; exit 2;
}
adb shell setprop debug.pc19.firstplan true
[[ "$(adb shell getprop debug.pc19.firstplan | tr -d '\\r')" == true ]] || {
  echo 'CUSTOM_GUEST_TRACE_PROPERTY_UNSET'; exit 2;
}
printf 'not acceptance; custom instrumented AOSP API35\\n' > "$OUT/custom-guest-not-acceptance.txt"''')
replace("""if [[ "${PASSENGER_RESTART_NO_TRIGGER:-0}" == 1 ]]; then
  trap 'exit 124' TERM
fi""", """trap 'exit 124' TERM""")
replace("""if [[ -n "$EMU_PID" && !( "${PASSENGER_RESTART_NO_TRIGGER:-0}" == 1 && "$code" == 124 ) ]]; then""",
        """if [[ -n "$EMU_PID" && "$code" != 124 ]]; then""")
sys.stdout.write(s)
