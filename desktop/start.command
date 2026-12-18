#!/usr/bin/env bash
# macOS / Linux 启动脚本
set -e
cd "$(dirname "$0")"

PY=python3
command -v $PY >/dev/null 2>&1 || PY=python

if ! $PY -c "import PySide6" >/dev/null 2>&1; then
  echo "首次运行，正在安装界面组件 PySide6……"
  $PY -m pip install --upgrade pip >/dev/null 2>&1 || true
  $PY -m pip install PySide6 || {
      echo
      echo "PySide6 安装失败，将以命令行模式启动（手机依然能访问）。"
      exec $PY main.py --headless
  }
fi

exec $PY main.py "$@"
