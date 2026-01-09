#!/bin/bash
set -euo pipefail

APP_PATH="dist/Shortcut.app"
SIGN_ID="Developer ID Application: YOUR_NAME (YOUR_ID)"
FRAMEWORK_DIR="$APP_PATH/Contents/Frameworks"

if [[ ! -d "$FRAMEWORK_DIR" ]]; then
  echo "找不到 $FRAMEWORK_DIR"
  exit 1
fi

# 清理潜在的杂文件
find "$FRAMEWORK_DIR" -name ".DS_Store" -delete

echo "== 签名 Frameworks 内部文件 =="
find "$FRAMEWORK_DIR" -type f \( -perm +111 -o -name "*.dylib" -o -name "*.so" \) | while read -r file; do
  echo "Signing file: $file"
  codesign --force --timestamp --options runtime \
    --sign "$SIGN_ID" \
    "$file"
done

echo "== 签名每个 .framework 目录 =="
find "$FRAMEWORK_DIR" -maxdepth 1 -type d -name "*.framework" | while read -r fw; do
  echo "Signing framework: $fw"
  codesign --force --timestamp --options runtime \
    --sign "$SIGN_ID" \
    "$fw"
done

echo "Frameworks 签名完成"
