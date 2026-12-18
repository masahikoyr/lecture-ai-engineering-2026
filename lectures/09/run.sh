#!/usr/bin/env bash
# 既存の講座用 Codespace で、UI を立ち上げずに demo-api を使う。
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
work="$PWD/.cache/lec09"
mkdir -p "$work"
exec 9>"$work/lock"
flock -n 9 || { echo '別の測定が動いています。'; exit 1; }
if [[ -z "${GEMINI_API_KEY:-}" ]]; then
    echo '講座リポジトリの Codespaces secret GEMINI_API_KEY を確認し、停止・再開してください。'
    exit 1
fi
python3 "$here/compare.py" prepare
rev=88206147a73e37035c9e6450423b03b5d17ca4cb
src="$work/open-quri"
if [[ ! -d "$src/.git" ]]; then
    git init -q "$src"
fi
if ! git -C "$src" cat-file -e "$rev^{commit}" 2>/dev/null; then
    git -C "$src" fetch -q --depth=1 https://github.com/matsuolab/open-quri.git "$rev"
fi
git -C "$src" checkout -q --detach "$rev"
git -C "$src" diff --quiet HEAD -- || { echo 'open-quri の追跡ファイルに変更があります。'; exit 1; }
cd "$src"
unset VIRTUAL_ENV UV_PROJECT_ENVIRONMENT
uvcmd=(uv)
if [[ $(printf '%s\n' 0.12.10 "$(uv --version | cut -d' ' -f2)" | sort -V | head -1) != 0.12.10 ]]; then
    uvcmd=(uvx --from uv==0.12.10 uv)
fi
"${uvcmd[@]}" run --frozen --package quri-demo-api python -u "$here/compare.py" run
