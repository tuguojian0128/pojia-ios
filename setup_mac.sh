#!/usr/bin/env bash
# 一次性准备 python 打包环境（macOS）
#
# 用哪个 python 都行（3.9+，需自带 tkinter），默认用当前 python3。
#   bash setup_mac.sh                 # 用 PATH 里的 python3
#   PYTHON=/path/to/python3 bash setup_mac.sh
#
# 注意：只需要 Python 自带的 tkinter 在打包时可用；产物 .app 自带解释器。
set -euo pipefail
cd "$(dirname "$0")"

PYBIN="${PYTHON:-$(command -v python3 || true)}"
[ -n "$PYBIN" ] || { echo "✗ 找不到 python3。装一个：brew install python-tk@3.12"; exit 1; }
echo "▶ 用 $PYBIN（$("$PYBIN" -V 2>&1)）"

"$PYBIN" -c "import tkinter; print('  ✓ tkinter', tkinter.TkVersion)" || {
  echo "✗ 这个 python 没有 tkinter。macOS 建议：brew install python-tk@3.12"; exit 1; }

echo "▶ 建 venv：.venv"
rm -rf .venv
"$PYBIN" -m venv .venv

echo "▶ 装 PyInstaller（清华源，失败的会自动回落官方源）"
.venv/bin/python -m pip install -q --upgrade pip 2>/dev/null || true
.venv/bin/python -m pip install -q -i https://pypi.tuna.tsinghua.edu.cn/simple pyinstaller \
  || .venv/bin/python -m pip install -q pyinstaller

.venv/bin/python -m PyInstaller --version
echo
echo "✓ 就绪。接着跑： bash build_mac.sh --smoke"
echo "  自测（不需要打包）： .venv/bin/python tests/test_port.py"
