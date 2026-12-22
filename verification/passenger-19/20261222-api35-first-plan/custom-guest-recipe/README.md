# PassengerCount #19: executable, separate custom API35 guest candidate

**Scope:** collect real custom-guest first-plan inputs; do not merge, release,
change GPS criteria, mistake the custom result for stock acceptance, or claim a live result yet.

## What is verified

* GitHub's existing stock lane ran on hosted ubuntu-24.04 with usable KVM on
  December 19 (run 50482411899, job 155767135542). It used stock
  `system-images;android-35;google_apis;x86_64`. Its checkout was synthetic PR
  merge `d8a2d4e7a4521527937a21163cccf5869ce28c55` of
  `08611419d180dc87f3f7cc5fecc18e5614219459` into
  `77fcc7685ceb4652c6089c14360fc166ebbe778d`. Original and independent startup
  probes reported automatic restart denied and returned 1. Both evidence
  artifacts remain available. See stock-run-excerpt.txt.
* The exact-PR harness adapter verifies input SHA-256 and changes only guest
  setup, diagnostics path, and timeout cleanup in a copy. From APK installation
  onward the original body is byte-identical. It retains the exact same journal
  installation, process-death conditions, independent-FGS fixture and GPS
  verification calls; these diagnostic-only calls do not replace stock
  recovery/GPS-before-reattachment acceptance.
* Tested local CLI syntax, refusal of a changed underlying harness, hold without
  hardware acceleration, and end-to-end host decode of both captured lanes using
  synthetic Java fixtures. No emulator, guest, or full Android build was available.
  Dot Cloud has about 1.3 GiB free in workspace, no /dev/kvm, no Android SDK,
  and no other connected build computer. Google's full AOSP build guidance is
  400 GB free, not a suitable job for the known standard small KVM Actions worker.

## Execute on dedicated Linux x86-64 build+KVM machine

Use a fresh disposable checkout on a sufficiently provisioned machine; this
script applies a locally reviewed patch to that checkout. Do not use a personal
phone, a shared local source tree, or a production device. Install repo, Git,
Java JDK, Node, zip/unzip, and the Android SDK's platform 35, build-tools 35.0.0,
cmdline-tools, platform-tools and emulator. Keep port 5556 unused and expose real
KVM to the current account. Set ANDROID_HOME and RUNNER_TEMP. Quote paths.

```bash
mkdir pc19-aosp
cd pc19-aosp
repo init -u https://android.googlesource.com/platform/manifest -b android-15.0.0_r1
repo sync -c
cd ..
# Prepare a clean PassengerCount checkout at commit:
# 08611419d180dc87f3f7cc5fecc18e5614219459
mkdir pc19-custom-evidence
bash /path/to/bundle/build-and-analyze.sh pc19-aosp /path/to/PassengerCount pc19-custom-evidence
```

The script records the pinned source manifest and patch, verifies exact API35
AOSP source hash, builds `sdk_phone64_x86_64-trunk_staging-userdebug`, and
records source, system, base userdata and framework digests. Goldfish declares
the product at the pinned tag; envsetup names trunk_staging as the default
release, but no SDK lunch, full target build or boot was attempted here. The host
runner must establish working build provenance before assuming compatibility.

The stock app and test APKs are freshly built from the exact PR commit with
stock scripts/ephemeral signing. Android Emulator launches the custom build
output without a stock AVD, with independent disposable data/cache directories
for the triggered and no-trigger trials. The precise command-line arguments
remain an executable candidate pending boot on the dedicated machine. No
scripts or files are substituted in the original app checkout. The guest must
report API 35, userdebug, and the exact patched framework JAR digest, and
must acknowledge `debug.pc19.firstplan=true` before APK install or fixtures.
Pinned AOSP contexts show debug.* as debug_prop, and shell.te grants
set_prop(shell, debug_prop). Runtime verification fails closed if unavailable.

Review `first-plan.json`, both harness exit-code receipts, guest fingerprints,
and captured logs, not just successful script exit. Both log lanes are
decoded independently. A no-trigger scheduling row does not itself prove the
paired timing/control or foreground recovery; read the original race receipts.
Repeat separate guest pairs if deviations require it. No claim of clock
equivalence to stock; the modified guest copies a bounded queue and logs inside
the scheduler. Different Google services/platform builds remain a confound.

Do not assume which historical 20-second plan occurred from a synthetic result
or infer why foreground promotion failed after restart. The separate follow-up
is to run the unmodified stock Google APIs lifecycle/GPS lane and require the
whole existing gate. A repeat with the exact workflow must report the checked
merge-tree identity and the actual required CI result.

References:
* https://source.android.com/docs/setup/start/requirements
* https://source.android.com/docs/setup/test/avd
* https://developer.android.com/studio/run/emulator-commandline
* https://android.googlesource.com/device/generic/goldfish/+/refs/tags/android-15.0.0_r1/AndroidProducts.mk
* https://android.googlesource.com/platform/build/+/refs/tags/android-15.0.0_r1/envsetup.sh
* https://android.googlesource.com/platform/system/sepolicy/+/refs/tags/android-15.0.0_r1/private/property_contexts
* https://android.googlesource.com/platform/system/sepolicy/+/refs/tags/android-15.0.0_r1/private/shell.te
