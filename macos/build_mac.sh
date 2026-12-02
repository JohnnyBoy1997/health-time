#!/usr/bin/env bash
# 在 macOS 上把这个应用打包成 .app 和 .dmg。
#
# 用法：
#   ./build_mac.sh              # 打包 .app 和 .dmg
#   ./build_mac.sh app          # 只打包 .app
#
# 需要：Python 3.9+、pip。脚本会自建虚拟环境，不污染系统 Python。

set -euo pipefail

cd "$(dirname "$0")"

APP_NAME="Health Time"
APP_BUNDLE="HealthTime.app"
BUNDLE_ID="com.healthtime.island"
VERSION="1.0.0"

BLUE='\033[0;34m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
RED='\033[0;31m'
NC='\033[0m'

say()  { printf "${BLUE}==>${NC} %s\n" "$1"; }
ok()   { printf "${GREEN} ok${NC}  %s\n" "$1"; }
warn() { printf "${YELLOW}  !${NC}  %s\n" "$1"; }
die()  { printf "${RED}err${NC}  %s\n" "$1" >&2; exit 1; }

# --- 环境检查 ---------------------------------------------------------------
if [[ "$(uname -s)" != "Darwin" ]]; then
  die "这个脚本要在 macOS 上跑。Windows 版请用同目录外的 health_time.py。"
fi

say "检查 Python"
PY_BIN=""
for cand in python3.12 python3.11 python3.10 python3.9 python3; do
  if command -v "$cand" >/dev/null 2>&1; then
    PY_BIN="$cand"
    break
  fi
done
[[ -n "$PY_BIN" ]] || die "找不到 python3，请先装 Python 3.9+（brew install python）"
ok "$($PY_BIN --version)"

ARCH="$(uname -m)"
say "目标架构：$ARCH"

# --- 虚拟环境 ---------------------------------------------------------------
VENV=".venv"
if [[ ! -d "$VENV" ]]; then
  say "创建虚拟环境"
  "$PY_BIN" -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"

say "安装依赖"
python -m pip install --upgrade pip --quiet
if [[ -f requirements.txt ]]; then
  python -m pip install --quiet -r requirements.txt
else
  python -m pip install --quiet pillow numpy pyinstaller
fi
ok "Pillow $(python -c 'import PIL;print(PIL.__version__)') / numpy $(python -c 'import numpy;print(numpy.__version__)')"

# --- 图标 -------------------------------------------------------------------
ICON_SRC="icon.png"
ICON_ICNS="build/AppIcon.icns"
mkdir -p build

if [[ -f "$ICON_SRC" ]]; then
  say "生成 .icns 图标"
  ICONSET="build/AppIcon.iconset"
  rm -rf "$ICONSET"
  mkdir -p "$ICONSET"
  # macOS 要求这一整套尺寸
  for spec in "16:16x16" "32:16x16@2x" "32:32x32" "64:32x32@2x" \
              "128:128x128" "256:128x128@2x" "256:256x256" \
              "512:256x256@2x" "512:512x512" "1024:512x512@2x"; do
    px="${spec%%:*}"
    name="${spec##*:}"
    sips -z "$px" "$px" "$ICON_SRC" --out "$ICONSET/icon_${name}.png" >/dev/null 2>&1
  done
  iconutil -c icns "$ICONSET" -o "$ICON_ICNS"
  ok "$ICON_ICNS"
else
  warn "没找到 icon.png，用默认图标"
  ICON_ICNS=""
fi

# --- PyInstaller ------------------------------------------------------------
say "打包成 .app"
rm -rf build/dist "build/$APP_BUNDLE"
rm -rf dist

ICON_ARG=()
[[ -n "$ICON_ICNS" ]] && ICON_ARG=(--icon "$ICON_ICNS")

python -m PyInstaller \
  --noconfirm --clean --windowed --onedir \
  --name "$APP_NAME" \
  --osx-bundle-identifier "$BUNDLE_ID" \
  "${ICON_ARG[@]}" \
  --hidden-import PIL._tkinter_finder \
  --collect-submodules numpy \
  health_time_mac.py

APP_PATH="dist/${APP_NAME}.app"
[[ -d "$APP_PATH" ]] || die "打包失败：找不到 $APP_PATH"
ok "$APP_PATH"

# --- Info.plist 补充 --------------------------------------------------------
say "写入 Info.plist"
PLIST="$APP_PATH/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleName '${APP_NAME}'" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Add :CFBundleName string '${APP_NAME}'" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :CFBundleDisplayName '${APP_NAME}'" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Add :CFBundleDisplayName string '${APP_NAME}'" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString ${VERSION}" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Add :CFBundleShortVersionString string ${VERSION}" "$PLIST"
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion ${VERSION}" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Add :CFBundleVersion string ${VERSION}" "$PLIST"
# 不显示 Dock 图标，它只是一个桌面小挂件
/usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$PLIST" 2>/dev/null || \
  /usr/libexec/PlistBuddy -c "Set :LSUIElement true" "$PLIST"
/usr/libexec/PlistBuddy -c "Add :LSMinimumSystemVersion string 11.0" "$PLIST" 2>/dev/null || true
ok "Info.plist 已更新"

# --- 签名（可选）-----------------------------------------------------------
if command -v codesign >/dev/null 2>&1; then
  say "临时签名"
  codesign --force --deep --sign - "$APP_PATH" 2>/dev/null && \
    ok "已用 ad-hoc 签名（首次打开可能需要右键→打开）" || \
    warn "签名失败，不影响本机运行"
fi

# --- 只打包 .app 就结束 -----------------------------------------------------
if [[ "${1:-}" == "app" ]]; then
  say "完成"
  echo ""
  echo "  $APP_PATH"
  echo ""
  echo "  打开方式：open '$APP_PATH'"
  exit 0
fi

# --- 打 .dmg ---------------------------------------------------------------
say "打包 .dmg"
DMG_NAME="HealthTime-${VERSION}.dmg"
STAGE="build/dmg-stage"
rm -rf "$STAGE" "dist/$DMG_NAME"
mkdir -p "$STAGE"
cp -R "$APP_PATH" "$STAGE/"
ln -s /Applications "$STAGE/Applications"

hdiutil create \
  -volname "$APP_NAME" \
  -srcfolder "$STAGE" \
  -ov -format UDZO \
  "dist/$DMG_NAME" >/dev/null

ok "dist/$DMG_NAME"
ls -lh "dist/$DMG_NAME" | awk '{print "     大小：" $5}'

echo ""
echo "==================== 完成 ===================="
echo ""
echo "  App:  $APP_PATH"
echo "  DMG:  dist/$DMG_NAME"
echo ""
echo "  装到「应用程序」："
echo "    open 'dist/$DMG_NAME'"
echo ""
echo "  首次打开若提示「无法验证开发者」："
echo "    右键 App → 打开 → 再点「打开」"
echo "    或执行：xattr -dr com.apple.quarantine '$APP_PATH'"
echo ""
