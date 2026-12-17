#!/bin/bash
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "首次运行，正在创建 Python 虚拟环境并安装依赖..."
  python3 -m venv .venv
  ./.venv/bin/pip install -r requirements.txt
fi

PORT=8765
URL="http://127.0.0.1:${PORT}"

# Open browser after a short delay
(sleep 1 && open "$URL") &

echo "正在启动 PDF 压缩工具: $URL"
echo "按 Ctrl+C 可停止服务"
./.venv/bin/python server.py
