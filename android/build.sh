#!/usr/bin/env bash
# LanFile APK 无 Gradle 构建脚本（aapt2 + javac + d8 + zipalign + apksigner）
# 需要：JDK 11+、Android SDK build-tools 34、platform android-34
#
# 用法：
#   ./build.sh
#   ANDROID_HOME=/path/to/sdk BUILD_TOOLS=$ANDROID_HOME/build-tools/34.0.0 ./build.sh
set -euo pipefail

cd "$(dirname "$0")"

: "${ANDROID_HOME:=${ANDROID_SDK_ROOT:-}}"
if [ -z "${ANDROID_HOME}" ]; then
  echo "请设置 ANDROID_HOME 指向 Android SDK 根目录"; exit 1
fi

: "${BUILD_TOOLS:=${ANDROID_HOME}/build-tools/34.0.0}"
ANDROID_JAR="${ANDROID_HOME}/platforms/android-34/android.jar"
AAPT2="${BUILD_TOOLS}/aapt2"
D8="${BUILD_TOOLS}/d8"
ZIPALIGN="${BUILD_TOOLS}/zipalign"
APKSIGNER="${BUILD_TOOLS}/apksigner"

[ -f "$ANDROID_JAR" ] || { echo "缺少 android.jar：$ANDROID_JAR"; exit 1; }
for f in "$AAPT2" "$D8" "$ZIPALIGN" "$APKSIGNER"; do
  [ -x "$f" ] || { echo "缺少工具：$f"; exit 1; }
done

KS="keystore/lanfile.jks"
KS_PASS="LanFile2026!"
KS_ALIAS="lanfile"

OUT="build"
rm -rf "$OUT"
mkdir -p "$OUT/gen" "$OUT/classes" "$OUT/dex"

echo "==> 1/7 编译资源"
"$AAPT2" compile --dir res -o "$OUT/res.zip"

echo "==> 2/7 链接资源 + Manifest"
"$AAPT2" link \
  -o "$OUT/unsigned.apk" \
  -I "$ANDROID_JAR" \
  --manifest AndroidManifest.xml \
  -R "$OUT/res.zip" \
  --auto-add-overlay \
  --java "$OUT/gen" \
  --min-sdk-version 24 \
  --target-sdk-version 34 \
  --version-code 17 --version-name 1.0.4

echo "==> 3/7 编译 Java"
SRC_LIST=$(mktemp)
find src "$OUT/gen" -name "*.java" > "$SRC_LIST"
javac -encoding UTF-8 --release 11 -nowarn \
  -cp "$ANDROID_JAR" \
  -d "$OUT/classes" \
  @"$SRC_LIST"
rm -f "$SRC_LIST"

echo "==> 4/7 dex"
find "$OUT/classes" -name "*.class" > "$OUT/classes.list"
"$D8" --release --min-api 24 --lib "$ANDROID_JAR" \
  --output "$OUT/dex" $(cat "$OUT/classes.list")

echo "==> 5/7 打包 dex"
cd "$OUT"
zip -q -j unsigned.apk dex/classes.dex
cd ..

echo "==> 6/7 对齐"
"$ZIPALIGN" -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"

echo "==> 7/7 签名"
if [ ! -f "$KS" ]; then
  mkdir -p "$(dirname "$KS")"
  keytool -genkeypair -v -keystore "$KS" -alias "$KS_ALIAS" \
    -keyalg RSA -keysize 2048 -validity 36500 \
    -storepass "$KS_PASS" -keypass "$KS_PASS" \
    -dname "CN=LanFile, OU=LanFile, O=LanFile, L=Local, ST=Local, C=CN" >/dev/null 2>&1
  echo "    已生成签名库 $KS"
fi

"$APKSIGNER" sign \
  --ks "$KS" --ks-key-alias "$KS_ALIAS" \
  --ks-pass "pass:$KS_PASS" --key-pass "pass:$KS_PASS" \
  --min-sdk-version 24 --max-sdk-version 34 \
  --out "$OUT/CZXLanFile-1.0.4.apk" \
  "$OUT/aligned.apk"

"$APKSIGNER" verify --min-sdk-version 24 "$OUT/CZXLanFile-1.0.4.apk" && echo "    签名校验通过"

echo
echo "完成：$(pwd)/$OUT/CZXLanFile-1.0.4.apk"
ls -lh "$OUT/CZXLanFile-1.0.4.apk"
