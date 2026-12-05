"""Запекает текстуры тяжёлого меча: открывает tools/greatsword/bake.html в Chrome и сохраняет картинки
в assets/textures/greatsword/. Запуск из корня проекта: python3 tools/greatsword/bake.py
(нужны Python, Playwright и Chrome)."""
import asyncio, base64, http.server, os, threading, functools
from playwright.async_api import async_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'assets', 'textures', 'greatsword')

def serve():
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    h.log_message = lambda *a: None
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s

async def main():
    s = serve()
    os.makedirs(OUT, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'))
        pg = await b.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(f'http://127.0.0.1:{s.server_address[1]}/tools/greatsword/bake.html')
        await pg.wait_for_function('window.out || window.__err', timeout=600000)
        if errs: raise SystemExit('ошибка: ' + '; '.join(errs))
        out = await pg.evaluate('window.out')
        for name, url in out.items():
            data = base64.b64decode(url.split(',', 1)[1])
            open(os.path.join(OUT, name), 'wb').write(data)
            print(f'{name:22s} {len(data)//1024:5d} КБ')
        await b.close()
    s.shutdown()

asyncio.run(main())
