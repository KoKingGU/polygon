// Скриншоты просмотрщика экспорта (Three.js) с точек обзора + статистика кадра.
// Запуск из корня репозитория:  node location_ember_vale/scripts/viewer_shots.mjs [точки...]
// Сервер не нужен: файлы репозитория отдаются браузеру напрямую с диска (page.route).
// Требует playwright (в облачной среде уже установлен). Без GPU рисует программный WebGL — медленно, но честно.
import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const OUT = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../renders/stage5_threejs');
const REPO = path.resolve(path.dirname(new URL(import.meta.url).pathname), '../..');
const HOST = 'http://ember.local/';
const URL_ = process.env.VIEWER_URL || HOST + 'location_ember_vale/viewer/index.html';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.glb': 'model/gltf-binary',
  '.bin': 'application/octet-stream', '.jpg': 'image/jpeg', '.png': 'image/png' };
const want = process.argv.slice(2);

fs.mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
await page.route(HOST + '**', (route) => {
  const rel = decodeURIComponent(new URL(route.request().url()).pathname).replace(/^\/+/, '');
  const f = path.resolve(REPO, rel);
  if (!f.startsWith(REPO) || !fs.existsSync(f)) return route.fulfill({ status: 404, body: 'not found' });
  route.fulfill({ status: 200, body: fs.readFileSync(f), contentType: MIME[path.extname(f)] || 'application/octet-stream' });
});
const errors = [];
page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(m.type() + ': ' + m.text()); });
page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
await page.goto(URL_ + '?shot=05', { waitUntil: 'load' });
await page.waitForFunction(() => window.__ready || window.__error, null, { timeout: 600000 });
const err = await page.evaluate(() => window.__error);
if (err) { console.error('viewer error:', err); console.error(errors.join('\n')); process.exit(1); }
const names = (await page.evaluate(() => window.__shots)).filter((n) => !want.length || want.some((w) => n.startsWith(w)));
const stats = {};
for (const n of names) {
  await page.evaluate((s) => window.__goto(s), n);
  // несколько кадров: раскладка экземпляров, тени, bloom
  await page.waitForFunction((s) => window.__stats && window.__stats.shot === s, n, { timeout: 120000 });
  await page.waitForTimeout(2500);
  const st = await page.evaluate(() => window.__stats);
  await page.screenshot({ path: path.join(OUT, n + '.png') });
  stats[n] = st;
  console.log(n, JSON.stringify(st));
}
fs.writeFileSync(path.join(OUT, 'stats.json'), JSON.stringify({ stats, console: errors.slice(0, 50) }, null, 1));
await browser.close();
