#!/usr/bin/env bash
# Сборка сайта для GitHub Pages: копирует файлы игры в папку и ставит метку версии.
# Использование: .github/scripts/build_site.sh <папка> <версия>
# Движок (Three.js) лежит в vendor/ — ничего не компилируется, проверяется только синтаксис.
set -euo pipefail
OUT="$1"
V="$2"
for f in $(find src -name '*.js'); do node --check "$f"; done
python3 -c "import json,sys; json.load(open('data/level.json'))"
mkdir -p "$OUT"
cp -r index.html src data assets vendor "$OUT/"
python3 .github/scripts/stamp_version.py "$OUT" "$V"
