# Build OCEAN.apk (no Gradle): aapt2 -> javac -> d8 -> zipalign -> apksigner.
# Usage (Git Bash):  bash build_apk.sh <versionCode> <versionName>      e.g.  bash build_apk.sh 1 1.0
# Needs: Android SDK (build-tools 36.x + platform android-36), JDK 17+, Python.
# First run creates YOUR OWN signing key (ocean.keystore + keystore.txt, both git-ignored). Keep them: Android only
# updates the app when the same key signs it.
set -e
cd "$(dirname "$0")"
SDK="${ANDROID_HOME:-$LOCALAPPDATA/Android/Sdk}"
BT="$(ls -d "$SDK"/build-tools/* | sort -V | tail -1)"; AJ="$(ls -d "$SDK"/platforms/android-* | sort -V | tail -1)/android.jar"
if [ ! -f ocean.keystore ]; then
  python -c "import secrets;print(secrets.token_urlsafe(18))" > keystore.txt
  keytool -genkeypair -keystore ocean.keystore -alias ocean -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass "$(cat keystore.txt)" -keypass "$(cat keystore.txt)" -dname "CN=OCEAN, O=OCEAN, C=US"
fi
KSP=$(cat keystore.txt)
rm -rf build && mkdir -p build/gen build/classes build/dex
"$BT/aapt2.exe" compile --dir res -o build/res.zip
"$BT/aapt2.exe" link -I "$AJ" --manifest AndroidManifest.xml -A assets --java build/gen -o build/base.apk build/res.zip \
  --min-sdk-version 24 --target-sdk-version 36 --version-code $1 --version-name $2
javac --release 11 -nowarn -classpath "$AJ" -d build/classes build/gen/ai/ocean/remote/R.java src/ai/ocean/remote/*.java
cmd //c "$BT\d8.bat" --lib "$AJ" --min-api 24 --output build/dex $(find build/classes -name "*.class")
python -c "
import zipfile, shutil
shutil.copy('build/base.apk','build/unsigned.apk')
with zipfile.ZipFile('build/unsigned.apk','a',zipfile.ZIP_DEFLATED) as z: z.write('build/dex/classes.dex','classes.dex')"
"$BT/zipalign.exe" -f -p 4 build/unsigned.apk build/aligned.apk
cmd //c "$BT\apksigner.bat" sign --ks ocean.keystore --ks-pass pass:$KSP --key-pass pass:$KSP --out OCEAN.apk build/aligned.apk 2>/dev/null
cmd //c "$BT\apksigner.bat" verify OCEAN.apk 2>/dev/null && echo "BUILT OCEAN.apk v$2"
