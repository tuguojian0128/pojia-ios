#!/usr/bin/env bash
# 志鹏破甲器 · macOS 打包脚本
#
#   bash build_mac.sh              # 打包成 .app + 打 zip
#   bash build_mac.sh --no-zip     # 只打包 .app
#   bash build_mac.sh --smoke      # 额外做一次「启动 GUI 3 秒」冒烟
#
# 产物：
#   dist/志鹏破甲器.app                                  双击即用
#   dist/志鹏破甲器.app/Contents/MacOS/志鹏破甲器        命令行入口（--status 等）
#   dist/zhipeng-pojia-macos-arm64-v1.0.4.zip                       分发用（已 ad-hoc 签名）
set -euo pipefail
cd "$(dirname "$0")"

APP_NAME="志鹏破甲器"
APP_VER="1.0.4"
BUNDLE_ID="com.pojia.haishui"
MIN_MACOS="11.0"
PY="${PYTHON:-.venv/bin/python}"
DO_ZIP=1
DO_SMOKE=0

for a in "$@"; do
  case "$a" in
    --no-zip) DO_ZIP=0 ;;
    --smoke)  DO_SMOKE=1 ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
  esac
done

[ -x "$PY" ] || { echo "✗ 找不到 $PY —— 先跑：bash setup_mac.sh"; exit 1; }
"$PY" -c "import PyInstaller" 2>/dev/null || {
  echo "✗ 缺 PyInstaller —— 先跑：bash setup_mac.sh"; exit 1; }

# PyInstaller 默认把缓存写到 ~/Library 下，沙箱/只读环境下会失败，统一挪进仓库
export PYINSTALLER_CONFIG_DIR="$PWD/.pyi-cache"
mkdir -p .pyi-cache

ICON_ARGS=()
[ -f assets/icon.icns ] && ICON_ARGS=(--icon assets/icon.icns)

echo "▶ 清理旧产物"
rm -rf "build/$APP_NAME" "dist/$APP_NAME.app" "dist/$APP_NAME"
# 系统有时会在 dist 留下「志鹏破甲器 2.app」这类副本，构建前后都清一次
rm -rf dist/"$APP_NAME "[0-9]*.app

echo "▶ PyInstaller 打包（$(uname -m)）"
"$PY" -m PyInstaller \
  --noconfirm --clean --windowed \
  --name "$APP_NAME" \
  --osx-bundle-identifier "$BUNDLE_ID" \
  "${ICON_ARGS[@]}" \
  --add-data "src/payloads:payloads" \
  --add-data "src/assets:assets" \
  --add-data "src/clients.json:." \
  --add-data "src/library_seed.json:." \
  --paths src \
  --hidden-import pojia_engine \
  --hidden-import pojia_ui \
  --hidden-import pojia_workbench \
  --hidden-import pojia_workspace \
  --hidden-import pojia_library \
  --hidden-import workbench_test \
  --hidden-import wbp \
  --hidden-import uitest \
  --hidden-import tkpump \
  src/main.py

APP="dist/$APP_NAME.app"
PLIST="$APP/Contents/Info.plist"

echo "▶ 修正 Info.plist"
PB=/usr/libexec/PlistBuddy
$PB -c "Set :CFBundleShortVersionString $APP_VER" "$PLIST" 2>/dev/null \
  || $PB -c "Add :CFBundleShortVersionString string $APP_VER" "$PLIST"
$PB -c "Add :CFBundleVersion string $APP_VER" "$PLIST" 2>/dev/null \
  || $PB -c "Set :CFBundleVersion $APP_VER" "$PLIST"
$PB -c "Add :LSMinimumSystemVersion string $MIN_MACOS" "$PLIST" 2>/dev/null \
  || $PB -c "Set :LSMinimumSystemVersion $MIN_MACOS" "$PLIST"
$PB -c "Add :NSHighResolutionCapable bool true" "$PLIST" 2>/dev/null || true
$PB -c "Add :CFBundleGetInfoString string $APP_NAME macOS 版 v$APP_VER" "$PLIST" 2>/dev/null || true
# 纯本地、不联网：不申请任何隐私权限，也不需要 App Sandbox
$PB -c "Add :LSApplicationCategoryType string public.app-category.developer-tools" "$PLIST" 2>/dev/null || true

echo "▶ ad-hoc 签名（arm64 必须至少 ad-hoc，否则直接起不来）"
codesign --force --deep --timestamp=none -s - "$APP" 2>/dev/null

echo "▶ 校验签名"
codesign --verify --deep --strict "$APP" && echo "  ✓ 签名有效"

echo "▶ 冒烟：命令行只读自检"
CLI="$APP/Contents/MacOS/$APP_NAME"
# 冒烟时把数据目录指到仓库内，避免在受限环境（沙箱/只读家目录）里写 ~/Library
SMOKE_HOME="$PWD/.build-home"
mkdir -p "$SMOKE_HOME"
POJIA_HOME="$SMOKE_HOME" "$CLI" --status >/tmp/pojia_build_status.json 2>/tmp/pojia_build_status.err || {
  echo "✗ CLI 启动失败："; cat /tmp/pojia_build_status.err; exit 1; }
n=$("$PY" - <<'EOF'
import json
try:
    print(len(json.load(open('/tmp/pojia_build_status.json', encoding='utf-8'))))
except Exception:
    print(0)
EOF
)
echo "  ✓ CLI 正常，读到 $n 个席位"

echo "▶ 冒烟：.app 内模拟点击开关"
if POJIA_HOME="$SMOKE_HOME" "$CLI" --ui-selftest >/tmp/pojia_build_uismoke.log 2>&1; then
  echo "  ✓ 开关点击链路正常"
else
  echo "✗ 界面自检失败："; tail -20 /tmp/pojia_build_uismoke.log; exit 1
fi

echo "▶ 冒烟：词库工作台完整操作链"
if POJIA_HOME="$SMOKE_HOME" "$CLI" --workbench-selftest >/tmp/pojia_workbench_uismoke.log 2>&1; then
  echo "  ✓ 词库编辑、预设组合、写入与还原链路正常"
else
  echo "✗ 工作台自检失败："; tail -30 /tmp/pojia_workbench_uismoke.log; exit 1
fi

if [ "$DO_SMOKE" = "1" ]; then
  echo "▶ 冒烟：启动 GUI 3 秒并正常退出"
  if POJIA_HOME="$SMOKE_HOME" POJIA_GUI_SMOKE_MS=3000 "$PY" - "$CLI" <<'PY'
import subprocess
import sys
with open('/tmp/pojia_build_gui.log', 'wb') as log:
    result = subprocess.run([sys.argv[1]], stdout=log, stderr=subprocess.STDOUT, timeout=15)
raise SystemExit(result.returncode)
PY
  then
    echo "  ✓ GUI 启动与窗口关闭链路正常"
  else
    echo "✗ GUI 起来了就退出，日志："; tail -20 /tmp/pojia_build_gui.log; exit 1
  fi
fi

# BUNDLE 之后 COLLECT 目录已并入 .app，清掉避免误以为有两份
rm -rf "dist/${APP_NAME}"

SIZE=$(du -sh "$APP" | cut -f1)
echo "✓ 打包完成：${APP}（${SIZE}）"

if [ "$DO_ZIP" = "1" ]; then
  ZIP="dist/zhipeng-pojia-macos-$(uname -m)-v${APP_VER}.zip"
  rm -f "$ZIP"
  # 使用独立暂存目录，把操作说明和改编声明一起放进分发包。
  # ditto 保留 .app 中的符号链接和签名封条。
  RELEASE_STAGE=$(mktemp -d "$PWD/.build-home/release.XXXXXX")
  trap 'rm -rf "$RELEASE_STAGE"' EXIT
  ditto "$APP" "$RELEASE_STAGE/$APP_NAME.app"
  cp 使用说明-mac.txt "$RELEASE_STAGE/使用说明.txt"
  cp README.md README-mac.md NOTICE.md "$RELEASE_STAGE/"
  cp LICENSE-workbench.txt "$RELEASE_STAGE/"
  ditto docs "$RELEASE_STAGE/docs"
  mkdir -p "$RELEASE_STAGE/tools/logo-src/official"
  cp tools/logo-src/official/README.md "$RELEASE_STAGE/tools/logo-src/official/README.md"
  cp tools/logo-src/official/LICENSE-octicons.txt "$RELEASE_STAGE/tools/logo-src/official/LICENSE-octicons.txt"
  ditto -c -k --sequesterRsrc "$RELEASE_STAGE" "$ZIP"
  rm -rf "$RELEASE_STAGE"
  trap - EXIT
  echo "✓ 分发包：${ZIP}（$(du -sh "$ZIP" | cut -f1)）"
fi

rm -rf dist/"$APP_NAME "[0-9]*.app

cp -f 使用说明-mac.txt "dist/使用说明.txt" 2>/dev/null || true
cp -f README-mac.md "dist/README-mac.md" 2>/dev/null || true
cp -f NOTICE.md "dist/NOTICE.md"

cat <<EOF

用法：
  双击 dist/${APP_NAME}.app
  或命令行： "dist/${APP_NAME}.app/Contents/MacOS/${APP_NAME}" --status
           "dist/${APP_NAME}.app/Contents/MacOS/${APP_NAME}" --help

数据目录：~/Library/Application Support/${APP_NAME}/
  state/   每席位验证标记 + 注入记录（还原靠它）
  logs/    pojia.log
  backups/ 六轨深度补丁的原文件备份

EOF
