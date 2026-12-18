#!/usr/bin/env bash
# 提交前检查（Git Bash / WSL / Linux 用）：确保私钥、构建产物、本机数据不进仓库。
# 用法：在项目根目录右键 → Git Bash Here → ./git提交前检查.sh
set -u

cd "$(dirname "$0")" || exit 1
printf '============================================\n'
printf '  提交前检查：私钥 / 构建产物 / 本机数据\n'
printf '============================================\n\n'

if ! command -v git >/dev/null 2>&1; then
  echo "[错误] 没找到 git"
  exit 1
fi
if [ ! -f .gitignore ]; then
  echo "[错误] 当前目录没有 .gitignore，先把它放进来（$(pwd)）"
  exit 1
fi

if [ ! -d .git ]; then
  echo "[1/4] 初始化仓库..."
  git init -q
else
  echo "[1/4] 仓库已存在，跳过 init"
fi

echo
echo "[2/4] 清空暂存区，按 .gitignore 重新收集..."
git rm -r --cached . >/dev/null 2>&1
git add -A

echo
echo "[3/4] 扫描暂存区..."
BAD=$(git ls-files | grep -Ei 'dist/|/certs/|keystore|\.key$|\.crt$|__pycache__|\.idea/|存证/|phone_shares|\.apk$|\.zip$|\.rar$' || true)
if [ -n "$BAD" ]; then
  echo "$BAD" | sed 's/^/  [危险] /'
  echo
  echo "[4/4] 上面这些不该进仓库：私钥 / 构建产物 / 本机数据"
  echo "      多半是 .gitignore 没放在根目录，或路径写法不对。"
  exit 2
fi

echo "  没发现问题。"
echo
echo "[4/4] 干净。下一步（逐条执行）："
echo '  git commit -m "v1.0.6 首次提交"'
echo '  git branch -M main'
echo '  git remote add origin https://github.com/Wangzheguilai2099/CZXLanFile.git'
echo '  git push -u origin main'
echo
printf '暂存文件总数：%s\n' "$(git ls-files | wc -l | tr -d ' ')"
printf '合计体积：%s\n' "$(git ls-files -z | xargs -0 du -ch 2>/dev/null | tail -1 | cut -f1)"
#
