"""Защита веб-версии от старого кэша браузера (запускается в CI после экспорта).

Использование: python3 .github/scripts/cache_bust.py <папка сборки> <версия>

1. index.js, index.pck и index.wasm получают метку ?v=<версия>, чтобы каждая версия качалась заново.
2. Рядом кладётся version.txt с этой же версией.
3. Сам index.html GitHub Pages разрешает кэшировать ~10 минут, и браузер мог открыть старую
   страницу (а с ней и старую игру). Поэтому в начало страницы встраивается проверка:
   она скачивает version.txt мимо кэша и, если версия на сервере новее, перезагружает страницу
   с ?v=<новая версия> в адресе — такого адреса в кэше нет, браузер берёт свежую страницу.
"""
import os
import sys

out_dir, v = sys.argv[1:3]
path = os.path.join(out_dir, "index.html")
s = open(path, encoding="utf-8").read()

tag = '<script src="index.js"></script>'
assert tag in s, "index.js script tag not found"
fetch_patch = (
    "<script>(function(){var v='%s';var f=window.fetch;window.fetch=function(u,o){"
    "if(typeof u==='string'&&/\\.(pck|wasm)$/.test(u)){u+='?v='+v;}return f.call(this,u,o);};})();</script>\n" % v
)
s = s.replace(tag, fetch_patch + '<script src="index.js?v=%s"></script>' % v, 1)

fresh_check = (
    "<script>(function(){var v='%s';"
    "fetch('version.txt?t='+Date.now(),{cache:'no-store'})"
    ".then(function(r){return r.ok?r.text():'';})"
    ".then(function(t){t=(t||'').trim();if(!t||t===v)return;"
    "var u=new URL(location.href);if(u.searchParams.get('v')===t)return;"  # уже пробовали — не зацикливаемся
    "u.searchParams.set('v',t);location.replace(u.toString());})"
    ".catch(function(){});})();</script>\n" % v
)
head = "<head>"
assert head in s, "<head> not found"
s = s.replace(head, head + "\n" + fresh_check, 1)

open(path, "w", encoding="utf-8").write(s)
open(os.path.join(out_dir, "version.txt"), "w", encoding="utf-8").write(v + "\n")
print("cache-bust", v)
