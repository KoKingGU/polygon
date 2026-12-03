"""Метка версии для публикации (запускается в CI из build_site.sh).

Использование: python3 .github/scripts/stamp_version.py <папка сайта> <версия>

1. В index.html вместо __VERSION__ подставляется версия (видна в левом нижнем углу игры).
2. Ко всем адресам скриптов (импорты в src/*.js, importmap и main.js в index.html)
   добавляется ?v=<версия>, чтобы браузер не взял старые файлы из кэша.
   data/level.json и модели получают метку в main.js (функция bust).
3. Рядом кладётся version.txt — index.html сверяет его и перезагружается, если вышла новая версия.
"""
import os
import re
import sys
from urllib.parse import quote

out_dir, v = sys.argv[1:3]
q = "?v=" + quote(v)

path = os.path.join(out_dir, "index.html")
s = open(path, encoding="utf-8").read()
assert "__VERSION__" in s, "__VERSION__ not found"
s = s.replace("__VERSION__", v.replace("'", ""))
s = s.replace('three.module.min.js"', 'three.module.min.js%s"' % q, 1)
s = s.replace('src="src/main.js"', 'src="src/main.js%s"' % q, 1)
open(path, "w", encoding="utf-8").write(s)

# import ... from './x.js'  /  import './x.js'  →  './x.js?v=...'
rel = re.compile(r"""((?:from|import)\s*['"])(\.{1,2}/[^'"?]+\.js)(['"])""")
n = 0
for root, _, files in os.walk(os.path.join(out_dir, "src")):
    for name in files:
        if name.endswith(".js"):
            p = os.path.join(root, name)
            t = open(p, encoding="utf-8").read()
            t, k = rel.subn(lambda m: m.group(1) + m.group(2) + q + m.group(3), t)
            n += k
            open(p, "w", encoding="utf-8").write(t)
assert n > 0, "no relative imports stamped"

open(os.path.join(out_dir, "version.txt"), "w", encoding="utf-8").write(v + "\n")
print("stamped", v, "imports:", n)
