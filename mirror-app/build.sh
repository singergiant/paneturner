#!/usr/bin/env bash
# Builds and signs build/paneturner.apk using JDK 17+ and Android SDK (no Gradle).
# Requires: sdkmanager "platforms;android-23" "build-tools;35.0.0" and ANDROID_HOME set.
# Signing: set PANETURNER_KEYSTORE + PANETURNER_KEYSTORE_PASS_FILE, or a new key is generated in build/.
# Keep your signing key: Android requires the same key for in-place upgrades.
set -euo pipefail
cd "$(dirname "$0")"
: "${ANDROID_HOME:?set ANDROID_HOME to your Android SDK folder}"
tools="$ANDROID_HOME/build-tools/35.0.0"
android="$ANDROID_HOME/platforms/android-23/android.jar"
mkdir -p build
keystore="${PANETURNER_KEYSTORE:-build/own.jks}"
pass="${PANETURNER_KEYSTORE_PASS_FILE:-build/own.pass}"
if [ ! -f "$keystore" ]; then
  (
    umask 077
    if [ ! -f "$pass" ]; then
      head -c 24 /dev/urandom | base64 | tr -d '\n' > "$pass"
    fi
    keytool -genkeypair -keystore "$keystore" -alias paneturner -keyalg RSA -keysize 3072 -validity 10000 \
      -dname CN=paneturner -storetype PKCS12 -storepass:file "$pass"
  )
fi
rm -rf build/apk
mkdir -p build/apk/classes
javac -Xlint:-options --release 8 -cp "$android" -d build/apk/classes src/io/github/singergiant/paneturner/*.java
# shellcheck disable=SC2046
java -cp "$tools/lib/d8.jar" com.android.tools.r8.D8 --release --min-api 23 --lib "$android" --output build/apk \
  $(find build/apk/classes -name '*.class')
"$tools/aapt2" link -I "$android" --manifest AndroidManifest.xml -o build/apk/plain.apk
(cd build/apk && jar uf plain.apk classes.dex)
"$tools/zipalign" -f 4 build/apk/plain.apk build/apk/aligned.apk
java -jar "$tools/lib/apksigner.jar" sign --ks "$keystore" --ks-pass "file:$pass" --out build/paneturner.apk build/apk/aligned.apk
java -jar "$tools/lib/apksigner.jar" verify build/paneturner.apk
echo "built mirror-app/build/paneturner.apk"
