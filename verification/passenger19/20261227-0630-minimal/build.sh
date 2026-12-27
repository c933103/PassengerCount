#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sdk="${ANDROID_HOME:?}"
bt="$sdk/build-tools/35.0.0"
jar="$sdk/platforms/android-35/android.jar"
"$sdk/cmdline-tools/latest/bin/sdkmanager" --install "platforms;android-35" "build-tools;35.0.0"
mkdir -p apks tmp
pass="$(python3 -c 'import secrets; print(secrets.token_hex(16))')"
keytool -genkeypair -storetype PKCS12 -keystore tmp/test.p12 -storepass "$pass" -keypass "$pass" -alias diagnostic -keyalg RSA -keysize 2048 -validity 7 -dname "CN=Disposable FGS diagnostic" >/dev/null 2>&1
for pkg in target helper; do
  mkdir -p "tmp/$pkg/classes" "tmp/$pkg/dex"
  if [[ "$pkg" == target ]]; then files=(Target.java Start.java); else files=(Helper.java Warm.java); fi
  javac -source 8 -target 8 -classpath "$jar" -d "tmp/$pkg/classes" "${files[@]}"
  "$bt/d8" --lib "$jar" --min-api 35 --output "tmp/$pkg/dex" $(find "tmp/$pkg/classes" -name '*.class')
  "$bt/aapt2" link -I "$jar" --manifest "$pkg.xml" -o "tmp/$pkg/unsigned.apk"
  (cd "tmp/$pkg/dex"; zip -q -j ../unsigned.apk classes.dex)
  "$bt/zipalign" -f 4 "tmp/$pkg/unsigned.apk" "tmp/$pkg/aligned.apk"
  "$bt/apksigner" sign --ks tmp/test.p12 --ks-pass "pass:$pass" --key-pass "pass:$pass" --out "apks/$pkg.apk" "tmp/$pkg/aligned.apk"
  "$bt/apksigner" verify --verbose "apks/$pkg.apk"
done
rm -f tmp/test.p12
(cd apks; sha256sum target.apk helper.apk > SHA256SUMS)
